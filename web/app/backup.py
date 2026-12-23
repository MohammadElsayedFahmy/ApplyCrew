"""Backup and restore of the owner's files (CVs, profile, settings, results, added job boards) as one zip.
Sign-ins (the AI agents' and the websites') are never included: sign in again after restoring."""
import datetime as dt
import json
import os
import re
import tempfile
import zipfile

from . import agents as A, init

MARK = "APPLYCREW-BACKUP.json"  # a zip without this is not one of ours
# The program's own files: init rebuilds them, and a restore must never be able to plant them
SKIP = {".claude", ".gemini", ".codex", ".agents", ".mcp.json", "CLAUDE.md", "CONTAINER.md", "AGENTS.md", "GEMINI.md",
        "CLAUDE.local.md", "AGENTS.override.md", MARK}
MAX_FILES, MAX_BYTES = 20_000, 500_000_000
FRIENDS, FRIEND_FILE = "_friends/", re.compile(r"[0-9a-f]{12}/(profile|files/[0-9a-f]{16}\.(pdf|docx))\.enc")  # encrypted; the key stays out


def make():
    """The path of a temporary zip: the workspace's regular files (never links) plus the added job boards."""
    out = tempfile.NamedTemporaryFile(prefix="applycrew-backup-", suffix=".zip", delete=False)
    out.close()
    total = count = 0
    try:
        with zipfile.ZipFile(out.name, "w", zipfile.ZIP_DEFLATED) as z:
            boards = [{"label": b["label"], "url": b["url"]} for b in A.state().get("boards") or []]
            z.writestr(MARK, json.dumps({"app": "ApplyCrew", "made": dt.datetime.now().isoformat(timespec="seconds"), "boards": boards}))
            for root, dirs, files in os.walk(A.WS, followlinks=False):
                if root == A.WS:
                    dirs[:] = [d for d in dirs if d not in SKIP]
                    files = [f for f in files if f not in SKIP]
                dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
                for f in files:
                    p = os.path.join(root, f)
                    if os.path.islink(p) or not os.path.isfile(p):
                        continue
                    total, count = total + os.path.getsize(p), count + 1
                    if total > MAX_BYTES or count > MAX_FILES:
                        raise ValueError("Your files are too big for one backup (over 500 MB). Remove large files first.")
                    z.write(p, os.path.relpath(p, A.WS))
            people = os.path.join(A.DATA, "people")
            for root, dirs, files in os.walk(people, followlinks=False):  # friends' data, still encrypted: never the key
                for f in files:
                    rel = os.path.relpath(os.path.join(root, f), people)
                    if FRIEND_FILE.fullmatch(rel) and not os.path.islink(os.path.join(root, f)):
                        z.write(os.path.join(root, f), FRIENDS + rel)
    except BaseException:
        os.remove(out.name)
        raise
    return out.name


def _dest(name):
    """Where an entry goes, or None if its name could land outside the workspace or through a link."""
    parts = name.split("/")
    if (not name or "\\" in name or "\x00" in name or name.startswith("/") or any(p in ("", ".", "..") for p in parts) or
            len(name) > 400 or parts[0] in SKIP):
        return None
    cur = A.WS
    for part in parts[:-1]:
        cur = os.path.join(cur, part)
        if os.path.islink(cur):  # a link someone planted would send the file somewhere else
            return None
    dest = os.path.join(cur, parts[-1])
    return None if os.path.isdir(dest) and not os.path.islink(dest) else dest


def restore(fileobj):
    """Puts a backup's files back: files in the backup replace the ones here, other files stay. Returns a message for the owner."""
    st = A.state()
    if st.get("running") or any(v.get("status") == "running" for v in (st.get("tasks") or {}).values()):
        return "A run is in progress. Wait for it to finish (or stop it on the Logs page), then restore."
    if not A._lock.acquire(blocking=False):  # a round could start between the check above and the first file
        return "A run is in progress. Wait for it to finish, then restore."
    try:
        try:
            z = zipfile.ZipFile(fileobj)
        except zipfile.BadZipFile:
            return "That isn't a backup zip."
        infos = [i for i in z.infolist() if not i.is_dir()]
        if MARK not in z.namelist() or z.getinfo(MARK).file_size > 1_000_000:
            return "That zip wasn't made by ApplyCrew's Download backup."
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_BYTES:
            return "That backup is too big."
        try:
            meta = json.loads(z.read(MARK))
            assert meta.get("app") == "ApplyCrew"
        except Exception:
            return "That zip wasn't made by ApplyCrew's Download backup."
        todo = []
        for i in infos:
            if (i.external_attr >> 16) & 0o170000 == 0o120000:
                return "That backup contains a link, which is never restored. Nothing was changed."
            if i.filename == MARK or i.filename.split("/")[0] in SKIP:
                continue
            if i.filename.startswith(FRIENDS):
                rel = i.filename[len(FRIENDS):]
                if not FRIEND_FILE.fullmatch(rel):
                    return f"That backup has an entry that isn't allowed ({i.filename[:60]}). Nothing was changed."
                todo.append((i, os.path.join(A.DATA, "people", rel)))
                continue
            dest = _dest(i.filename)
            if dest is None:
                return f"That backup has an entry that isn't allowed ({i.filename[:60]}). Nothing was changed."
            todo.append((i, dest))
        copied = 0
        for i, dest in todo:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest), prefix=".restoring-")  # never a path a link could sit on
            with z.open(i) as src, os.fdopen(fd, "wb") as out:
                while chunk := src.read(1 << 20):
                    copied += len(chunk)
                    if copied > MAX_BYTES:  # the declared sizes can lie
                        out.close()
                        os.remove(tmp)
                        return "That backup is too big. It was stopped part-way: restore a good backup to finish."
                    out.write(chunk)
            os.replace(tmp, dest)
        added = 0
        for b in (meta.get("boards") or [])[:30]:  # checked again like any board typed in by hand
            if isinstance(b, dict) and isinstance(b.get("label"), str) and isinstance(b.get("url"), str):
                added += not A.add_board(b["label"], b["url"])
        init.restore_rules()
        A.write_boards()
        friends = any(i.filename.startswith(FRIENDS) for i, _ in todo)
        return (f"Restored {len(todo)} files" + (f" and {added} job boards" if added else "") + ". Sign in to your AI agent and websites again if you need to."
                + (" Friends' data is back, encrypted: if this is a new install, restore the friends' key under Backup and restore." if friends else ""))
    finally:
        A._lock.release()
