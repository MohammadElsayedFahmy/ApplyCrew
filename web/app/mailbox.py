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
    body = (f"{len(rows)} application(s) are ready and wait for your approval:\n\n" + "\n\n".join(lines)
            + "\n\nTo decide, reply to this email with the word approve or reject and a number from this list, for example: approve N."
            " Approve one application per reply; reject can take several numbers. Approved ones are sent exactly as prepared."
            " To read the cover letters and answers, or to edit one, open {APP_URL}/approve")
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
        note = ["Nothing was approved: approve one application per reply, for example: approve 2. Reply again for the next one."] if several else []
        if done:
            note.append("Approved " + ", ".join(map(str, sorted(done))) + ". It goes out at the next free moment.")
        if gone:
            note.append("Rejected " + ", ".join(map(str, sorted(gone))) + ".")
        if skipped:
            note.append("Not changed (already decided or changed since): " + ", ".join(map(str, skipped)) + ".")
        send(x.get("from", ""), "ApplyCrew: your approval reply", "\n".join(note) or "No numbers from that email were found in your reply.",
             "confirm", in_reply_to=x.get("message_id", ""))
        did = did or bool(done)
    return did


# ---------------------------------------------------------------- invitations
QUESTIONS = ("Your full name, as you use it on applications", "Your phone number, with the country code", "Where you live now (city and country)",
             "The roles you're looking for", "Where you'd like to work, and whether remote, hybrid or on-site",
             "Your expected salary, and its currency", "Your notice period", "Your right to work in each country you'd like to work in",
             "The languages you speak, and how well", "Your LinkedIn link",
             "Your current salary, and whether it's negotiable (write none if you aren't working now)",
             "Your expected salary in the currency of the country you live in")
INVITE_LIMIT, INVITE_AGAIN, REMIND_AFTER, EXPIRE_AFTER = 10, dt.timedelta(days=30), dt.timedelta(days=3), dt.timedelta(days=14)


def ask_for_everything():
    """What the invitation and the welcome both ask for, so one reply is enough."""
    qs = "\n".join(f"   {n}. {q}" for n, q in enumerate(QUESTIONS, 1))
    return ("Please reply with:\n\n"
            "- Your resume, as a PDF or Word (.docx) file. This one is required.\n"
            "- Your portfolio, as a file or a link, if you have one.\n"
            "- A photo of you, as a JPG or PNG file, if you're happy for it to go on forms that ask for one.\n"
            f"- Answers to these, numbered the same way:\n{qs}\n"
            "- The word yes on a line of its own, to confirm your details and agree that applications are sent in your name.\n\n"
            "Reply stop at any time and everything ends.\n\n"
            "This service never asks for passwords, verification codes, ID numbers or bank details. If an email asks you for any of "
            "them, it isn't from us: don't answer it.")


def owner_name():
    try:
        with open(os.path.join(A.WS, "profile", "candidate_profile.md"), encoding="utf-8") as f:
            first = f.readline()
        name = first.split("—", 1)[1] if "—" in first else first.lstrip("#")
        name = name.strip()
        return "" if name.lower() in ("", "candidate profile", "profile") else name[:80]
    except OSError:
        return ""


def invitation(name, sender):
    subject = f"ApplyCrew: invitation for {name}"
    body = (f"Hi {name},\n\n{sender} uses ApplyCrew, a job-search assistant, and would like to help you find and apply for jobs.\n\n"
            "How it works: the app looks for jobs that fit you and prepares each application. "
            + ("An application goes out when it fits your resume well and every line in it is true to your resume; anything less waits "
               f"for {sender} to check. It goes out in your own name" if A.state().get("auto_approve") else
               f"{sender} checks and approves every one before it's sent, and it goes out in your own name") + ", so companies reply to you directly. It applies only through company "
            "forms that need no account.\n\n" + ask_for_everything())  # no sign-off: the owner's mailbox adds its own signature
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
                subject, body = invitation(r["name"], owner_name() or "Your friend")
                send(r["email"], "Re: " + subject, "Just a reminder, in case this got lost.\n\n" + body, "invite", r["id"],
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
