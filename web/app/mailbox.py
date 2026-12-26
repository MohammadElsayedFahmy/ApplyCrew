"""The app's side of email: what the mailroom container filed, what goes out, and the owner's replies to approval emails.
The mailroom holds the password and does every check (mailroom.py). The app only reads its results and queues emails
in /mail/outbox, which the mailroom sends to the owner, or to people who already wrote in and passed every check."""
import datetime as dt
import json
import os
import re
import secrets
import threading
import time

from . import agents as A, approvals as AP

MAIL = os.environ.get("MAIL_DIR", "/mail")
DIGESTS = os.path.join(A.DATA, "mail_digests.json")  # which number in which approval email is which application
DIGEST_EVERY, DIGEST_HOURS = dt.timedelta(hours=4), range(8, 22)  # at most every 4 hours, 8:00 to 22:00 the owner's time
APP_URL = os.environ.get("APP_URL", "http://localhost:" + os.environ.get("APP_PORT", "8080"))
_lock = threading.Lock()


def _read(rel, default):
    try:
        with open(os.path.join(MAIL, rel), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def _write(rel, data):
    p = os.path.join(MAIL, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def status():
    """The mailroom's last check: configured, ok, error, address, test_only, and whether it's running at all."""
    s = _read("status.json", {})
    try:
        s["alive"] = A.now() - dt.datetime.fromisoformat(s["at"]) < dt.timedelta(minutes=20)
    except (KeyError, TypeError, ValueError):
        s["alive"] = False
    return s


def ready():
    s = status()
    return bool(s.get("alive") and s.get("configured"))


def send(to, subject, body, kind, ref="", in_reply_to="", attach=None, to_name=""):
    """Queue an email. attach: (file name, Word file bytes), handed to the mailroom in attach/ and deleted once sent.
    Names for the From and To lines: the owner's, from their profile, and to_name (a friend's own name, never a guess);
    the mailroom shows a bare address when a name is blank."""
    me = owner_name()
    if not to_name and me and str(to).lower() == str(status().get("owner") or "").lower():
        to_name = me  # an email to the owner
    o = {"to": to, "subject": subject, "body": body, "kind": kind, "ref": ref, "in_reply_to": in_reply_to, "from_name": me, "to_name": to_name}
    if attach and attach[1]:
        stored = secrets.token_hex(8) + ".docx"
        os.makedirs(os.path.join(MAIL, "attach"), exist_ok=True)
        with open(os.path.join(MAIL, "attach", stored), "wb") as f:
            f.write(attach[1])
        o.update(attach=stored, attach_name=re.sub(r"[^A-Za-z0-9_.-]", "_", attach[0])[:80])
    _write(f"outbox/{time.time_ns()}-{secrets.token_hex(4)}-{kind}.json", o)  # sent in the order queued


def _items(folder):
    d = os.path.join(MAIL, folder)
    out = []
    for n in sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []:
        if n.endswith(".json") and not n.startswith("."):
            x = _read(f"{folder}/{n}", {})
            if x:
                out.append({**x, "file": n})
    return out


def quarantine():
    return sorted(_items("quarantine"), key=lambda x: x.get("received", ""), reverse=True)


def accepted():
    return [x for x in sorted(_items("inbox"), key=lambda x: x.get("received", ""), reverse=True) if x.get("kind") != "owner_command"]


def sent(limit=30):
    return sorted(_items("sent"), key=lambda x: x.get("done", ""), reverse=True)[:limit]


def audit(limit=100):
    try:
        with open(os.path.join(MAIL, "audit.jsonl"), encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def blocked():
    return _read("blocked.json", [])


def block(who):
    who = who.strip().lower()
    if who and ("@" in who or "." in who) and len(who) < 200 and not re.search(r"\s", who):
        with _lock:
            _write("blocked.json", sorted(set(blocked()) | {who}))
        return True
    return False


def unblock(who):
    with _lock:
        _write("blocked.json", [b for b in blocked() if b != who.strip().lower()])


def drop_quarantined(name):
    p = os.path.join(MAIL, "quarantine", os.path.basename(name))
    if name.endswith(".json") and os.path.isfile(p):
        os.remove(p)


# ---------------------------------------------------------------- approval emails and the owner's replies
def _digests():
    try:
        with open(DIGESTS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_digests(d):
    tmp = DIGESTS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DIGESTS)


def digest_due():
    """An approval email when applications wait that no earlier email listed, at most every 4 hours, in the owner's daytime."""
    d = _digests()
    waiting = [r for r in AP.items() if r["status"] == "waiting"]
    listed = {i for x in d.get("sent", {}).values() for i in x.get("ids", [])}
    if not waiting or all(r["id"] in listed for r in waiting):
        return None
    try:
        if A.now() - dt.datetime.fromisoformat(d.get("last", "")) < DIGEST_EVERY:
            return None
    except (TypeError, ValueError):
        pass
    if A.now().astimezone(A.owner_tz()).hour not in DIGEST_HOURS:
        return None
    return waiting[:30]


def send_digest(rows, owner):
    ref = secrets.token_hex(6)
    lines = []
    for n, r in enumerate(rows, 1):
        who = f" (for {r['person']})" if r.get("person") not in ("", "owner") else ""
        score = f", match {r['score']}%" if r.get("score") is not None else ""
        lines.append(f"{n}. {r['title']} at {r['company']}{who}, {r['location'] or 'location not given'}{score}\n   {r['url']}")
    body = (f"{len(rows)} application(s) wait for you:\n\n" + "\n\n".join(lines)
            + "\n\nTo decide, reply with approve or reject and a number, for example: approve N."
            "\nApprove one per reply. Reject can take several numbers."
            "\nApproved ones go out exactly as they are."
            f"\nTo read or edit one first: {APP_URL}/approve")
    send(owner, f"ApplyCrew: {len(rows)} application(s) waiting for your approval", body, "digest", ref)
    with _lock:
        d = _digests()
        d.setdefault("sent", {})[ref] = {"ids": [r["id"] for r in rows], "at": A.now().isoformat(timespec="seconds")}
        d["last"] = A.now().isoformat(timespec="seconds")
        _save_digests(d)


def apply_owner_commands():
    """The owner's "approve 1, 3" / "reject 2" replies, which the mailroom accepted only from the owner's own account and
    only in reply to an approval email. Each reply is applied once, and the owner gets a short note of what happened."""
    did = False
    for x in _items("inbox"):
        if x.get("kind") != "owner_command":
            continue
        os.remove(os.path.join(MAIL, "inbox", x["file"]))
        listed = _digests().get("sent", {}).get(x.get("ref", ""), {}).get("ids", [])
        pick = lambda nums: listed[:] if "all" in nums else [listed[n - 1] for n in nums if isinstance(n, int) and 0 < n <= len(listed)]  # noqa: E731
        ok, no = pick(x.get("approve") or []), pick(x.get("reject") or [])
        several = "all" in (x.get("approve") or []) or len(set(ok)) > 1  # one approval per reply, never several at once
        if several:
            ok = []
        before = {r["id"]: r["status"] for r in AP.items()}
        AP.approve([i for i in ok if i not in no])
        for i in no:
            AP.reject(i, "other", "Rejected by email")
        after = {r["id"]: r["status"] for r in AP.items()}
        num = {i: n for n, i in enumerate(listed, 1)}
        done = [num[i] for i in ok if after.get(i) == "approved" and before.get(i) != "approved"]
        gone = [num[i] for i in no if after.get(i) == "rejected" and before.get(i) != "rejected"]
        skipped = sorted(set(num[i] for i in ok + no) - set(done) - set(gone))
        note = ["Nothing approved. Approve one per reply, for example: approve 2."] if several else []
        if done:
            note.append("Approved: " + ", ".join(map(str, sorted(done))) + ". It goes out soon.")
        if gone:
            note.append("Rejected: " + ", ".join(map(str, sorted(gone))) + ".")
        if skipped:
            note.append("Not changed, already decided or changed: " + ", ".join(map(str, skipped)) + ".")
        send(x.get("from", ""), "ApplyCrew: your approval reply", "\n".join(note) or "I found no numbers from that email in your reply.",
             "confirm", in_reply_to=x.get("message_id", ""))
        did = did or bool(done)
    return did


# ---------------------------------------------------------------- invitations
QUESTIONS = ("Your full name", "Your phone number, with country code", "Your city and country", "The jobs you want",
             "Where you want to work, and if you want remote, hybrid or office", "The salary you want, and the currency",
             "How soon you can start a new job", "The countries where you are allowed to work", "The languages you speak, and how well",
             "Your LinkedIn link", 'Your salary now, and if it can change (write "none" if you don\'t work now)',
             "The salary you want, in your country's money")  # the numbers are what the reply parser reads: keep the order
INVITE_LIMIT, INVITE_AGAIN, REMIND_AFTER, EXPIRE_AFTER = 10, dt.timedelta(days=30), dt.timedelta(days=3), dt.timedelta(days=14)


SAFE = "I will never ask for passwords, codes, ID numbers or bank details.\nIf an email asks for these, it is not from me."
STOP = 'To stop at any time, reply "stop".'


def first_name(name):
    """The first word of a name, or "" when there's no name (an email address isn't one)."""
    w = str(name or "").split()
    return "" if not w or "@" in w[0] else w[0][:40]


def hi(name):
    return f"Hi {f}," if (f := first_name(name)) else "Hi,"


def sign(name=""):
    """The owner's first name under an email, or nothing when it isn't known."""
    return f"\n\n{f}" if (f := first_name(name or owner_name())) else ""


def ask_for_everything():
    """What the invitation asks for, so one reply is enough."""
    qs = "\n".join(f"   {n}. {q}" for n, q in enumerate(QUESTIONS, 1))
    return ("To join, reply to this email with:\n\n"
            "1. Your CV (PDF or Word file). You must send this.\n"
            "2. If you want: your portfolio (file or link) and a photo (JPG or PNG).\n"
            f"3. Your answers to these questions. Please keep the numbers:\n{qs}\n"
            '4. The word "yes" on its own line. This means you agree that the app applies in your name.\n\n'
            f"{STOP}\n\n{SAFE}")


def owner_name():
    try:
        with open(os.path.join(A.WS, "profile", "candidate_profile.md"), encoding="utf-8") as f:
            first = f.readline()
        name = first.split("—", 1)[1] if "—" in first else first.lstrip("#")
        name = name.strip()
        return "" if name.lower() in ("", "candidate profile", "profile") else name[:80]
    except OSError:
        return ""


def invitation(name, sender, reminder=False):
    """The approved invitation. sender: the owner's name as typed on the Friends page, for the sign-off."""
    subject = f"ApplyCrew: invitation for {name}"
    body = (hi(name) + "\n\n" + ("I am writing again in case you missed my earlier email.\n\n" if reminder else "")
            + "I use an app that finds jobs for you and applies for you, in your name.\n"
            "Companies will reply to you directly.\n"
            "The app only uses company forms that don't need an account.\n"
            + ("If a job is not a good match, I send it to you to decide." if A.state().get("auto_approve") else "I check every application first.")
            + "\n\n" + ask_for_everything() + sign(sender))
    return subject, body


def invites():
    return _read("invites.json", [])


def _save_invites(rows):
    _write("invites.json", rows)


def forget_invite(email):
    """Their invitation record goes with their deleted data, so the Friends list doesn't show them as invited."""
    with _lock:
        _save_invites([r for r in invites() if r.get("email") != email.strip().lower()])


def can_invite(to):
    """"" when this address may be invited now, else why not."""
    to = to.strip().lower()
    if not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[a-z]{2,}", to):
        return "That doesn't look like an email address."
    if to == status().get("owner") or to == status().get("address"):
        return "That's your own address."
    if to in blocked() or to.rsplit("@", 1)[-1] in blocked():
        return "That address is on your blocked list."
    rows, now = invites(), A.now()
    if any(r["email"] == to and now - dt.datetime.fromisoformat(r["at"]) < INVITE_AGAIN for r in rows):
        return "You invited this address in the last 30 days."
    if sum(1 for r in rows if now - dt.datetime.fromisoformat(r["at"]) < dt.timedelta(days=1)) >= INVITE_LIMIT:
        return f"That's {INVITE_LIMIT} invitations in the last day, the most allowed. Try again tomorrow."
    return ""


def invite(name, to, sender, by_me=False):
    """Record the invitation and, unless the owner sends it themselves, queue it from the mailbox. "" or why not."""
    name, to = re.sub(r"\s+", " ", name).strip()[:80], to.strip().lower()
    why = "" if name else "Add their name."
    why = why or can_invite(to)
    if why:
        return why
    ref = secrets.token_hex(6)
    subject, body = invitation(name, sender)
    with _lock:
        rows = invites()
        rows.append({"id": ref, "name": name, "email": to, "at": A.now().isoformat(timespec="seconds"), "state": "sent",
                     "by": "you" if by_me else "mailbox", "reminded": ""})
        _save_invites(rows)
    if not by_me:
        send(to, subject, body, "invite", ref)
    return ""


def _sent_ids(kind):
    """ref -> Message-ID of what the mailroom sent, by kind."""
    return {o.get("ref"): o.get("message_id") for o in _items("sent") if o.get("kind") == kind and o.get("message_id")}


def update_invites():
    """Replies mark an invitation replied; one reminder after 3 days without one; expired after 14."""
    with _lock:
        rows, now, changed = invites(), A.now(), False
        got = {}
        for x in _items("inbox"):
            if x.get("kind") in ("intake", "friend_reply"):
                got.setdefault(x.get("from"), []).append(x.get("received", ""))
        sent = _sent_ids("invite")
        for r in rows:
            age = now - dt.datetime.fromisoformat(r["at"])
            if r["state"] == "sent" and any(t >= r["at"] for t in got.get(r["email"], [])):
                r["state"], changed = "replied", True
            elif r["state"] == "sent" and age >= EXPIRE_AFTER:
                r["state"], changed = "expired", True
            elif r["state"] == "sent" and age >= REMIND_AFTER and not r.get("reminded") and r.get("by") == "mailbox":
                subject, body = invitation(r["name"], owner_name(), reminder=True)
                send(r["email"], "Re: " + subject, body, "invite", r["id"],
                     in_reply_to=sent.get(r["id"], ""))
                r["reminded"], changed = now.isoformat(timespec="seconds"), True
        if changed:
            _save_invites(rows)


def tick():
    """Called by the app's scheduler every 30 seconds."""
    if not ready():
        return
    owner = status().get("owner", "")
    update_invites()
    if apply_owner_commands():
        s = A.state()
        if not s.get("running") and not s.get("paused") and A.chat_done() and A.signed_in(A.current_agent()) and A.scheduled_agent():
            A.start("submit", A.scheduled_agent())
    rows = digest_due()
    if rows and owner:
        send_digest(rows, owner)
