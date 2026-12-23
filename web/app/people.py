"""Friends' profiles. Each friend is one folder under /data/people, outside the crew's workspace, where no AI agent may read.
Everything in it is encrypted with a key the app makes once (/data/people.key), which backups leave out.

A friend joins by emailing the mailroom or replying to an invitation. The mailroom checks the email and files it; this
module turns what it filed into a profile: their resume, their numbered answers (read by code, never by an AI), and the
fixed words they may reply with (yes, no summary, pause, resume, stop). Nothing here acts on any other text in an email."""
import datetime as dt
import hashlib
import collections
import json
import logging
import os
import re
import secrets
import shutil
import threading

from cryptography.fernet import Fernet, InvalidToken

from . import agents as A, mailbox as MB, mailroom as MR

PEOPLE = os.path.join(A.DATA, "people")
KEY = os.path.join(A.DATA, "people.key")
_lock = threading.RLock()

# The numbered answers, in the order the invitation asks for them (mailbox.QUESTIONS).
FIELDS = ("name", "phone", "location", "roles", "places", "salary", "notice", "work_auth", "languages", "linkedin")
REQUIRED = FIELDS[:9]  # a LinkedIn link is welcome but not everyone has one
STATES = {"new": "Waiting for details", "waiting_yes": "Waiting for their yes", "active": "Active", "paused": "Paused by them",
          "stopped": "Stopped by them", "removed": "Removed"}
NEVER = ("This service never asks for passwords, verification codes, ID numbers or bank details. If an email asks you for any of "
         "them, it isn't from us: don't answer it.")


# ---------------------------------------------------------------- encryption
def _fernet():
    with _lock:
        if not os.path.exists(KEY):
            fd = os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        with open(KEY, "rb") as f:
            return Fernet(f.read().strip())


def key_bytes():
    """The key, for the owner to keep somewhere safe: backups leave it out."""
    _fernet()
    with open(KEY, "rb") as f:
        return f.read().strip()


def set_key(raw):
    """Put back a saved key after a restore. Refused if it can't open the friends' data that's here."""
    raw = raw.strip()
    try:
        f = Fernet(raw)
    except (ValueError, TypeError):
        return "That isn't a key saved by this app."
    for p in _ids():
        try:
            f.decrypt(open(os.path.join(PEOPLE, p, "profile.enc"), "rb").read())
        except (InvalidToken, OSError):
            return "That key doesn't open the friends' data in this app."
        break
    with _lock:
        tmp = KEY + "." + secrets.token_hex(4)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        os.replace(tmp, KEY)
    return ""


def _write_enc(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(_fernet().encrypt(data))
    os.replace(tmp, path)


def _read_enc(path):
    with open(path, "rb") as f:
        return _fernet().decrypt(f.read())


# ---------------------------------------------------------------- profiles
def pid(email):
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:12]


def _ids():
    return sorted(n for n in os.listdir(PEOPLE) if re.fullmatch(r"[0-9a-f]{12}", n)) if os.path.isdir(PEOPLE) else []


def get(i):
    if not re.fullmatch(r"[0-9a-f]{12}", str(i)):
        return None
    try:
        return json.loads(_read_enc(os.path.join(PEOPLE, i, "profile.enc")))
    except (OSError, ValueError, InvalidToken):
        return None


def everyone(include_removed=False):
    rows = [p for p in (get(i) for i in _ids()) if p and (include_removed or p.get("state") != "removed")]
    return sorted(rows, key=lambda p: (p.get("answers", {}).get("name") or p.get("display") or p["email"]).lower())


def save(p):
    with _lock:
        _write_enc(os.path.join(PEOPLE, p["id"], "profile.enc"), json.dumps(p, ensure_ascii=False).encode())


def label(p):
    return (p.get("answers", {}).get("name") or p.get("display") or p["email"]).strip()


def file_stem(p):
    """Their name for a file name: Latin letters only, else "Resume"."""
    return re.sub(r"[^A-Za-z]+", "_", label(p)).strip("_") or "Resume"


def missing(p):
    """What's still needed before they can be confirmed: the resume, and any required answer not given or not clear."""
    out = [] if p.get("cv") else ["Your resume, as a PDF or Word (.docx) file"]
    if p.get("cv") and not p.get("master"):
        out = ["Your resume as a Word (.docx) file: your PDF couldn't be turned into Word without changing it"]
    return out + [MB.QUESTIONS[FIELDS.index(k)] for k in REQUIRED if not p.get("answers", {}).get(k)]


def _log(p, what):
    p.setdefault("history", []).append({"at": A.now().isoformat(timespec="seconds"), "what": what})
    p["history"] = p["history"][-200:]


def put_file(p, name, data):
    stored = hashlib.sha256(data).hexdigest()[:16] + os.path.splitext(name)[1].lower()[:6]
    _write_enc(os.path.join(PEOPLE, p["id"], "files", stored + ".enc"), data)
    return stored


def read_file(p, stored):
    if not re.fullmatch(r"[0-9a-f]{16}\.(pdf|docx)", stored or ""):
        return None
    try:
        return _read_enc(os.path.join(PEOPLE, p["id"], "files", stored + ".enc"))
    except (OSError, InvalidToken):
        return None


# ---------------------------------------------------------------- the master resume: one Word file per person
SECTION = re.compile(r"(summary|profile|about|experience|employment|work history|education|skills|projects|certifications?|courses|"
                     r"languages|awards|publications|volunteering|interests|references|contact)\b", re.I)
BULLET = re.compile(r"^[\u2022\u25aa\u25cf\u25e6\u2023\u2043\u2219*\-–]\s*")


def _words(text):
    return sorted(w for w in re.findall(r"\w+", text.lower()))


def rebuild_docx(text):
    """A PDF's text as a one-column Word file, line for line: the same words in the same order, headings bold, bullets as
    bullets. Returns the file, or None if the words don't match the original exactly (nothing lost, nothing added)."""
    import io
    from docx import Document
    from docx.shared import Pt
    doc = Document()
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Calibri", Pt(10.5)
    first = True
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if first:
            r = doc.add_paragraph().add_run(line)
            r.bold, r.font.size, first = True, Pt(16), False
        elif len(line) <= 40 and (line.isupper() or SECTION.match(line)) and not line.endswith("."):
            doc.add_heading(line, level=2)
        elif BULLET.match(line):
            doc.add_paragraph(BULLET.sub("", line), style="List Bullet")
        else:
            doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    got = "\n".join(x.text for x in Document(io.BytesIO(buf.getvalue())).paragraphs)
    return buf.getvalue() if _words(got) == _words(BULLET.sub("", "\n".join(BULLET.sub("", x.strip()) for x in text.splitlines()))) and got.strip() else None


def make_master(p, name, data, text):
    """Their master resume, from the file they sent: a Word file as it is; a PDF rebuilt and checked word for word."""
    ext = os.path.splitext(name)[1].lower()
    docx = data if ext == ".docx" else rebuild_docx(text)
    if not docx:
        p.pop("master", None)
        _log(p, "Their PDF couldn't be rebuilt as Word word for word: asked for a Word file.")
        return False
    first_last = file_stem(p)
    p["master"] = {"stored": put_file(p, first_last + ".docx", docx), "name": f"{first_last}_Resume.docx", "from": ext[1:],
                   "at": A.now().isoformat(timespec="seconds"), "friend_ok": False, "owner_ok": False}
    _log(p, "Master resume made from their " + ("Word file, as it is." if ext == ".docx" else "PDF, rebuilt as Word and checked word for word."))
    return True


def confirm_master(i):
    """The owner saw it with their first approval: tailoring may use it once the friend confirmed it too."""
    with _lock:
        p = get(i)
        if p and p.get("master") and not p["master"].get("owner_ok"):
            p["master"]["owner_ok"] = True
            _log(p, "You confirmed their master resume.")
            save(p)


# ---------------------------------------------------------------- what they wrote
def parse_answers(text):
    """{field: answer} from lines such as "2. +20 100 123 4567". Only the reply itself counts, not the quoted email.
    An answer that's there but doesn't look right (a phone without its country code, a LinkedIn link that isn't one) is left out,
    so the follow-up asks for it again."""
    got, raw, cur = {}, {}, None
    for line in MR.new_part(text).splitlines():  # an answer goes on until a blank line or the next number: mail wraps long lines
        m = re.match(r"^\s*(\d{1,2})\s*[.):-]\s*(.*\S)\s*$", line)
        if m and 1 <= int(m[1]) <= len(FIELDS):
            cur = int(m[1])
            raw[cur] = m[2]
        elif cur and line.strip() and not YES.fullmatch(line):  # a yes under the last answer is the yes, not part of it
            raw[cur] += " " + line.strip()
        else:
            cur = None
    for n, v in raw.items():
        key, val = FIELDS[n - 1], re.sub(r"\s+", " ", v)[:500]
        if val.lower().strip(".") in ("", "-", "?", "n/a", "na", "tbd"):
            continue
        if key == "phone" and not re.fullmatch(r"\+\d[\d\s().-]{6,24}", val):
            continue
        if key == "linkedin" and not re.match(r"^(https://)?([a-z]{2,3}\.)?linkedin\.com/in/[^\s/]+/?$", val, re.I):
            continue
        got[key] = val
    return got


def resume_problem(text, sender, name):
    """"" if this looks like the sender's own resume, else why not: it must read like a resume, and name the sender, by
    their email address or their name."""
    low = re.sub(r"\s+", " ", text or "").lower()
    if len(low) < 150 or sum(w in low for w in ("experience", "education", "skills", "summary", "work", "employment", "projects")) < 2:
        return "the attachment doesn't look like a resume"
    tokens = [t for t in re.findall(r"[a-zà-ÿ]{2,}", (name or "").lower())]
    if sender.lower() in low or (len(tokens) >= 2 and all(t in low for t in tokens)):
        return ""
    return "the resume doesn't show the sender's name or email address"


# ---------------------------------------------------------------- emails to them (all through the mailroom's test mode)
def _summary(p):
    a = p.get("answers", {})
    lines = [f"   {n}. {q}: {a.get(k) or '(not given yet)'}" for n, (k, q) in enumerate(zip(FIELDS, MB.QUESTIONS), 1)]
    cv = f"   Resume: {p['cv']['name']}" if p.get("cv") else "   Resume: (not received yet)"
    if p.get("master"):
        cv += f"\n   Master resume: {p['master']['name']}, attached" + (" (rebuilt as Word from your PDF: check every line)" if p["master"]["from"] == "pdf" else "")
    return cv + "\n" + "\n".join(lines)


def _thread(p):
    """(subject, Message-ID) that answer in their own conversation: their latest email, else the invitation. ("", "") if none."""
    t = p.get("thread") or {}
    if t.get("id") and MR.subject_ok(t.get("subject")):
        return "Re: " + re.sub(r"(?i)^\s*((re|fwd?|aw|sv|tr|rv)\s*:\s*)+", "", t["subject"]).strip(), t["id"]
    if p.get("invite"):
        mid = next((k for k, v in MR.load("state.json", {}).get("sent", {}).items() if v.get("kind") == "invite" and v.get("ref") == p["invite"]), "")
        inv = next((r for r in MB.invites() if r.get("id") == p["invite"]), None)
        if mid and inv:
            return f"Re: ApplyCrew: invitation for {inv['name']}", mid
    return "", ""


def _mail(p, subject, body, attach=None):
    """To a friend, as a reply in their conversation, so everything stays in one thread in both mailboxes."""
    subj, mid = _thread(p)
    MB.send(p["email"], subj or "ApplyCrew: " + subject, f"Hi {label(p)},\n\n{body}\n\nReply stop at any time and everything ends.\n\n{NEVER}",
            "friend", p["id"], in_reply_to=mid, attach=attach)


def _welcome(p, first):
    need = missing(p)
    ask = ("Still needed, please reply with:\n" + "\n".join(f"   - {x}" for x in need) + "\n\nNumber your answers the same way as "
           "the list above, for example: 2. +20 100 123 4567") if need else \
        ("If everything above is right, reply yes on a line of its own: it confirms your details" + (" and the attached master resume" if p.get("master") else "")
         + ", and agrees that applications are sent in your name." + (" To change the resume, send a new one." if p.get("master") else ""))
    head = ("Welcome. Here is what we have for you so far:" if first else "Thanks, your details are updated. Here is what we have now:")
    m = p.get("master")
    att = (m["name"], read_file(p, m["stored"])) if m and not need else None
    _mail(p, "your details" if first else "your updated details", f"{head}\n\n{_summary(p)}\n\n{ask}", attach=att)


# ---------------------------------------------------------------- the mailroom's filed emails -> profiles
def _attachment(item):
    """(name, bytes, text) of the first resume file in an email, or None. The mailroom already scanned and read it."""
    for f in item.get("files") or []:
        ext = os.path.splitext(f.get("name", ""))[1].lower()
        src = os.path.join(MB.MAIL, "files", f.get("sha256", "") + ext)
        if ext in (".pdf", ".docx") and re.fullmatch(r"[0-9a-f]{64}", f.get("sha256", "")) and os.path.isfile(src):
            return f["name"], open(src, "rb").read(), f.get("text") or ""
    return None


def _forget_plain(item):
    """The mailroom's plain copies go once the encrypted one is kept."""
    for f in item.get("files") or []:
        ext = os.path.splitext(f.get("name", ""))[1].lower()
        if re.fullmatch(r"[0-9a-f]{64}", f.get("sha256", "")):
            try:
                os.remove(os.path.join(MB.MAIL, "files", f["sha256"] + ext))
            except OSError:
                pass
    try:
        os.remove(os.path.join(MB.MAIL, "inbox", item["file"]))
    except OSError:
        pass


def _hold(item, reason):
    """Held for the owner, like the mailroom's own quarantine, with the owner told by email."""
    MB._write(f"quarantine/{item.get('id', secrets.token_hex(8))}.json",
              {**{k: item.get(k) for k in ("id", "from", "name", "subject", "date", "message_id", "received")},
               "step": "profile", "reason": reason, "files": [f.get("name") for f in item.get("files") or []]})
    owner = MB.status().get("owner")
    if owner:
        MB.send(owner, "ApplyCrew: an email was held", f"An email from {item.get('from')} was held: {reason}.\n\nSee it on {MB.APP_URL}/mail", "alert")


def _command(p, word):
    st = p.get("state")
    if st == "stopped":
        return  # stop ended everything: nothing more goes to them
    if word == "stop":
        p["state"] = "stopped"
        _log(p, "They replied stop: all searching, applications and emails for them ended.")
        _mail(p, "stopped", "Everything has stopped: no more job searches, applications or emails. Thanks for trying it.")
    elif word == "pause" and st in ("active", "waiting_yes", "new"):
        p["paused_from"], p["state"] = st, "paused"
        _log(p, "They paused.")
        _mail(p, "paused", "Paused: no job searches or applications until you reply resume.")
    elif word == "resume" and st == "paused":
        p["state"] = p.pop("paused_from", "new")
        _log(p, "They resumed.")
        _mail(p, "resumed", "Resumed. " + ("The search continues." if p["state"] == "active" else "We still need a few details: see the last email."))
    elif word == "no_summary":
        p["summary"] = False
        _log(p, "They turned off the weekly summary.")
        _mail(p, "summary off", "No more weekly summaries. Everything else carries on.")
    elif word == "yes" and st in ("new", "waiting_yes"):
        if missing(p):
            _log(p, "They replied yes, but details are still missing.")
            _welcome(p, first=False)
        else:
            p["state"], p["confirmed"] = "active", A.now().isoformat(timespec="seconds")
            if p.get("master"):
                p["master"]["friend_ok"] = True
            _log(p, "They confirmed their details" + (" and master resume" if p.get("master") else "") + " with yes.")
            m = p.get("master")
            _mail(p, "confirmed", f"Thanks, you're all set. Here is what we have for you:\n\n{_summary(p)}\n\nThe search starts now. "
                  + ("An application goes out when it fits your resume well and every line in it is true to your resume; anything less is checked first."
                     if A.state().get("auto_approve") else "Every application is checked and approved before it's sent.")
                  + " At the end of each day with news, you get one email: the jobs applied to for you, with their links, and how your search is going."
                  " Reply no summary to stop it. To change a detail, reply with its number and the new answer.",
                  attach=(m["name"], read_file(p, m["stored"])) if m else None)


YES = re.compile(r"(?im)^\s*yes[.!]?\s*$")  # yes on a line of its own (fullmatch: one line is exactly that)


_failed = set()  # inbox items that raised, logged once


def process():
    """Turn what the mailroom filed from friends into profiles. Called by the scheduler; each email is used once."""
    changed = False
    for item in MB._items("inbox"):
        if item.get("kind") not in ("intake", "friend_reply"):
            continue
        try:
            sender = (item.get("from") or "").lower()
            with _lock:
                p = get(pid(sender))
                if p and p.get("state") == "removed":
                    _forget_plain(item)
                    continue
                text = item.get("text") or ""
                word = item.get("command") or MR.friend_command(text) if p else ""
                att = _attachment(item)
                answers = parse_answers(text)
                first = p is None
                if first:
                    if att:
                        why = resume_problem(att[2], sender, answers.get("name") or item.get("name"))
                        if why:
                            _hold(item, why)
                            _forget_plain(item)
                            continue
                    p = {"id": pid(sender), "email": sender, "display": (item.get("name") or "")[:100], "state": "new", "answers": {},
                         "joined": A.now().isoformat(timespec="seconds"), "summary": True, "seen": False, "invite": item.get("invite", "")}
                    _log(p, "Joined " + ("by replying to your invitation." if item.get("invite") else "by writing in."))
                if item.get("message_id") and MR.subject_ok(item.get("subject")):  # what we send next answers this email
                    p["thread"] = {"id": str(item["message_id"])[:400], "subject": re.sub(r"[\r\n]+", " ", str(item.get("subject") or ""))[:150]}
                if word and not first:
                    _command(p, word)
                elif not first and not att and not answers and USED.search(MR.new_part(text)):
                    _used(p, MR.new_part(text))
                else:
                    new_cv = False
                    if att:
                        why = resume_problem(att[2], sender, answers.get("name") or p.get("answers", {}).get("name") or p.get("display"))
                        if why and not first:
                            _log(p, f"A new file wasn't used: {why}.")
                        elif not why:
                            p["cv"] = {"name": att[0][:120], "stored": put_file(p, att[0], att[1]), "at": A.now().isoformat(timespec="seconds")}
                            p["cv_text"], new_cv = att[2][:60000], True
                            _log(p, f"Resume received: {att[0]}.")
                    if answers:
                        p.setdefault("answers", {}).update(answers)
                        _log(p, "Answers received: " + ", ".join(str(FIELDS.index(k) + 1) for k in answers) + ".")
                    if new_cv:  # after the answers, so the file carries the name they gave
                        make_master(p, att[0], att[1], att[2])
                    if p.get("state") in ("new", "waiting_yes", "active") and p.get("state") != "stopped":
                        if (answers or new_cv) and p.get("state") == "active":
                            p["state"] = "waiting_yes"  # changed details are confirmed again before they're used
                        elif p.get("state") == "new" and not missing(p):
                            p["state"] = "waiting_yes"
                        if p["state"] == "waiting_yes" and YES.search(MR.new_part(text)) and (p.get("master") or {}).get("from") != "pdf":
                            _command(p, "yes")  # the invitation asks for yes in the same reply; a resume rebuilt from a PDF they see first
                        else:
                            _welcome(p, first)
                        if not att and not p.get("cv"):
                            _log(p, "No resume yet: asked for it.")
                if first and item.get("invite"):
                    with MB._lock:  # the same lock as sending one from the Friends page, or that one is lost
                        rows = MB.invites()
                        for r in rows:
                            if r.get("id") == item["invite"]:
                                r["state"] = "joined"
                        MB._save_invites(rows)
                save(p)
                _forget_plain(item)
                changed = True
        except Exception:  # one email the app can't handle mustn't hold up the others: it stays, and is tried again
            if item.get("id") not in _failed:
                _failed.add(item.get("id"))
                logging.getLogger("applycrew").exception("friend email %s", item.get("id"))
    return changed


# ---------------------------------------------------------------- the skills-gap report
GAP = 20  # a skill asked for in this share of their jobs or more, and not in their resume, is a gap
USED = re.compile(r"^\s*used\s+(.{1,40}?)\s*:\s*(.{3,200})$", re.I | re.M)


def _jobs(p):
    """Every job found for them: (date, title, description)."""
    out = []
    for line in _lines(p, "pending"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and str(r.get("jd") or "").strip():
            out.append((str(r.get("date") or ""), str(r.get("title") or ""), str(r["jd"])))
    return out


def skills_report(p, today=None):
    """What their jobs ask for: each skill's share, whether their resume names it (yes), they told us they used it
    (confirmed) or neither (no); the gaps with counts and example titles; the last 30 days against the 30 before; and up
    to 5 suggestions, made only from these numbers (never a course or a link)."""
    from .tasks import SKILLS, skill_table
    jobs = _jobs(p)
    t = skill_table([j[2] for j in jobs], master_text(p))
    conf = p.get("skills_confirmed") or {}
    today = today or A.now().date()
    recent = lambda days, upto: [j for j in jobs if j[0] and upto < (today - dt.date.fromisoformat(j[0][:10])).days <= days]  # noqa: E731
    now30, before30 = recent(30, -1), recent(60, 30)
    pats = {n: rx.replace(" ", "[- ]") for g in SKILLS.values() for n, rx in g.items()}
    share = lambda js, n: round(100 * sum(1 for j in js if re.search(pats[n], j[2].lower())) / len(js)) if js else None  # noqa: E731
    for x in t["skills"]:
        x["have"] = "yes" if x["in_cv"] else ("confirmed" if x["skill"] in conf else "no")
        x["examples"] = [j[1] for j in jobs if re.search(pats[x["skill"]], j[2].lower())][:3]
        x["now"], x["before"] = share(now30, x["skill"]), share(before30, x["skill"])
    gaps = [x for x in t["skills"] if x["have"] == "no" and x["share"] >= GAP]
    tips = [f"{x['skill']} is asked for in {x['n']} of their {t['jds']} jobs ({x['share']}%), and their resume doesn't name it. If they've "
            f"used it, they can reply \"used {x['skill']}: where\", and it's added to their confirmed skills." for x in gaps[:5]]
    return {**t, "gaps": gaps, "tips": tips, "recent": len(now30), "earlier": len(before30)}


def _used(p, text):
    """"used Kafka: at Example Co, 2023": a skill they confirm, by code, only for skills on the list. Returns what was added."""
    from .tasks import SKILLS
    names = {n.lower(): n for g in SKILLS.values() for n in g}
    added = []
    for raw, where in USED.findall(text):
        name = names.get(raw.strip().lower())
        if name:
            p.setdefault("skills_confirmed", {})[name] = {"where": where.strip()[:200], "at": A.now().isoformat(timespec="seconds")}
            added.append(name)
    if added:
        _log(p, "They confirmed: " + ", ".join(added) + ".")
        _mail(p, "skills confirmed", "Thanks. Added to your confirmed skills: " + ", ".join(added) + ". Applications may now mention "
              "them, and your resume can be tailored with them. Nothing else in your resume changes.")
    return added


DAILY_HOUR = 20  # the end-of-day emails go from 20:00 the owner's time


def _sent_on(p, day):
    """Their applications sent on `day` (YYYY-MM-DD), from their own log."""
    out = []
    for x in _lines(p, "applied_log"):
        try:
            r = json.loads(x)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("status", "applied") == "applied" and str(r.get("date") or "")[:10] == day:
            out.append(r)
    return out


def _day_report(p, day, items, rows):
    """What happened for one friend on `day`, and where their search stands. None on a day with no news.
    items, rows: approvals.items() and progress() by id, worked out once for everyone."""
    sent = _sent_on(p, day)
    links = [x for x in self_apply(p) if str(x.get("date") or "")[:10] == day]
    asks = [r for r in items if r.get("person") == p["id"] and r["status"] == "needs_you" and r.get("question")]
    if not sent and not links:
        return None
    row = rows.get(p["id"], {})
    return {"sent": sent, "links": links, "asks": asks, "total": row.get("sent", 0), "week": row.get("week", 0),
            "waiting": row.get("waiting", 0), "going": row.get("going", 0)}


def _job(r):
    return f"   {str(r.get('title') or '')[:120]} at {str(r.get('company') or '')[:120]}" + (f"\n   {r['url']}" if str(r.get("url") or "").startswith("https://") else "")


def daily():
    """The end-of-day emails: one to each active friend who wants summaries, confirming what was applied for them that
    day, and one to the owner covering everyone. Nothing on a day with no news, and each goes once a day."""
    local = A.now().astimezone(A.owner_tz())
    if local.hour < DAILY_HOUR:
        return
    try:  # ponytail: looked at every 15 minutes, not every 30 seconds; news in the day.s last minutes misses that day.s email
        if A.now() - dt.datetime.fromisoformat(A.state().get("daily_check") or "") < dt.timedelta(minutes=15):
            return
    except ValueError:
        pass
    A.save_state(daily_check=A.now().isoformat(timespec="seconds"))
    day = local.date().isoformat()
    owner_rows = []
    from . import approvals
    items, rows = approvals.items(), {r["id"]: r for r in progress()}
    for p in everyone():
        if p.get("state") != "active":
            continue
        rep = _day_report(p, day, items, rows)
        if rep:
            owner_rows.append((p, rep))
        if not rep or not p.get("summary") or p.get("daily_on") == day:
            continue
        parts = []
        if rep["sent"]:
            parts.append(f"Today we applied to {len(rep['sent'])} job{'' if len(rep['sent']) == 1 else 's'} for you:\n\n" + "\n\n".join(map(_job, rep["sent"])))
        if rep["links"]:
            parts.append(f"Sent to you today to apply yourself, as they need your own sign-in: {len(rep['links'])}. The links are in today's earlier email.")
        if rep["asks"]:
            parts.append("Questions waiting for you:\n" + "\n".join(f"   {r['company']}: {r['question']}" for r in rep["asks"]))
        parts.append(f"Your search so far: {rep['total']} application{'' if rep['total'] == 1 else 's'} sent, {rep['week']} in the last 7 days"
                     + (f", {rep['going']} going out now" if rep["going"] else "") + (f", {rep['waiting']} being checked" if rep["waiting"] else "") + ".")
        _mail(p, "your day", "\n\n".join(parts) + "\n\nReply no summary to stop these emails.")
        with _lock:
            q = get(p["id"])
            q["daily_on"] = day
            _log(q, "End-of-day summary sent.")
            save(q)
    s = A.state()
    if s.get("owner_daily_on") == day:
        return
    owner = MB.status().get("owner", "")
    mine = []
    try:
        with open(os.path.join(A.WS, "tracker", "applied_log.jsonl"), encoding="utf-8", errors="replace") as f:
            for x in f:
                try:
                    r = json.loads(x)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("status", "applied") == "applied" and str(r.get("date") or "")[:10] == day:
                    mine.append(r)
    except OSError:
        pass
    if owner and MB.ready() and (mine or owner_rows):
        parts = [f"You: {len(mine)} application{'' if len(mine) == 1 else 's'} sent today." + ("\n\n" + "\n\n".join(map(_job, mine)) if mine else "")]
        for p, rep in owner_rows:
            gaps = [x["skill"] for x in skills_report(p)["gaps"][:3]]
            parts.append(f"{label(p)}: {len(rep['sent'])} sent today, {len(rep['links'])} emailed to apply themselves; "
                         f"{rep['total']} sent in all, {rep['waiting']} waiting for you."
                         + (f" Questions for them: {len(rep['asks'])}." if rep["asks"] else "")
                         + (f" Their jobs often ask for: {', '.join(gaps)}, not in their resume." if gaps else ""))
        MB.send(owner, f"ApplyCrew: your day, {day}", "\n\n".join(parts) + "\n\nEverything is on the app's Today and Friends pages.", "summary")
        A.save_state(owner_daily_on=day)  # only once it's queued: with the mailbox down, or no news yet, it's checked again later


def weekly():
    """A summary each week for every active friend who wants one, and only when their report changed."""
    changed = False
    for p in everyone():
        if p.get("state") != "active" or not p.get("summary"):
            continue
        try:
            if A.now() - dt.datetime.fromisoformat(p.get("summary_at") or "") < dt.timedelta(days=7):
                continue
        except ValueError:
            pass
        r = skills_report(p)
        snap = [[x["skill"], x["share"], x["have"]] for x in r["skills"][:10]]
        if not r["jds"] or snap == p.get("summary_snap"):
            with _lock:
                q = get(p["id"])
                q["summary_at"] = A.now().isoformat(timespec="seconds")
                save(q)
            continue
        top = "\n".join(f"   {x['skill']}: {x['share']}% of your jobs" + {"yes": ", in your resume", "confirmed": ", you confirmed it",
                                                                           "no": ", not in your resume"}[x["have"]] for x in r["skills"][:10])
        ask = "\n".join(f"   Have you used {x['skill']}? If yes, reply: used {x['skill']}: where" for x in r["gaps"][:5])
        _mail(p, "your weekly summary", f"This week we looked at {r['jds']} jobs for you. What they ask for most:\n\n{top}"
              + (f"\n\nSkills many of them ask for that your resume doesn't name:\n{ask}\n\nOnly what you confirm is used, and "
                 "nothing is added to your resume without it." if ask else "") + "\n\nReply no summary to stop these weekly emails.")
        with _lock:
            q = get(p["id"])
            q.update(summary_at=A.now().isoformat(timespec="seconds"), summary_snap=snap)
            _log(q, "Weekly summary sent.")
            save(q)
        changed = True
    return changed


# ---------------------------------------------------------------- the owner's actions
def remove(i, delete_data, block=False):
    """Remove: nothing more happens for them, and their data is kept or deleted. Their address is blocked only when the
    owner ticks the box: the app never blocks anyone by itself."""
    with _lock:
        p = get(i)
        if not p:
            return False
        if block:
            MB.block(p["email"])
        if delete_data:
            shutil.rmtree(os.path.join(PEOPLE, i), ignore_errors=True)
            return True
        p["state"], p["blocked"] = "removed", bool(block)
        _log(p, "You removed them" + (" and blocked their address" if block else "") + ". Their data is kept.")
        save(p)
        return True


# ---------------------------------------------------------------- friend runs
# A friend's round or sending run happens in a folder made for that run only: their profile, resume and records,
# decrypted, and nobody else's. The crew there has Claude Code with a fresh browser that has no sign-ins, no Gmail or
# other connectors, and may not read the owner's work folder. The folder and browser are deleted when the run ends.
RUNS = os.path.join(A.DATA, "runs")
PORT = 9223
TOOLS = ("Read,Write,Edit,Glob,Grep,TodoWrite,WebSearch,mcp__playwright,Bash(date:*),Bash(ls:*),Bash(echo:*),Bash(mkdir:*),"
         + ",".join(f"Bash(python3 -I {n}:*)" for n in ("scripts/approved.py", "scripts/log_append.py")))
DENIED = (A.SHARED_DENIED + ",Read(//data/workspace/**),Edit(//data/workspace/**),Read(//data/*.json),Read(//mail/**),"
          "Read(~/.claude/projects/**),Read(//data/logs/**),Edit(//data/runs/*/person),Edit(//data/runs/*/approvals.json),Edit(//data/runs/*/mcp.json),Read(//data/runs/*/browser/**),"
          "WebFetch,Agent,mcp__claude_ai_Gmail,mcp__claude_ai_Speko")
_LOGS = ("pending", "applied_log", "self_apply")  # self_apply: jobs they apply for themselves (they need a sign-in)


def clear_runs():
    """At start: a run a crash interrupted may have left a friend's files decrypted."""
    shutil.rmtree(RUNS, ignore_errors=True)


def _lines(p, name):
    try:
        return _read_enc(os.path.join(PEOPLE, p["id"], name + ".enc")).decode().splitlines()
    except (OSError, InvalidToken):
        return []


def pending_all():
    """Every friend's prepared applications, by the same id scripts/approved.py gives them."""
    from . import approvals
    c, out = approvals.core(), {}
    for p in everyone(include_removed=True):
        for line in _lines(p, "pending"):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("person") == p["id"]:
                out[c.rid(line)] = rec
    return out


def _profile_md(p):
    a = p.get("answers", {})
    rows = [f"- {MB.QUESTIONS[FIELDS.index(k)]}: {a[k]}" for k in FIELDS if a.get(k)]
    return ("# " + label(p) + "\n\nEmail: " + p["email"] + "\n\n## Their answers, word for word\n" + "\n".join(rows)
            + "\n\n## Their resume, as text\n" + (p.get("cv_text") or "") + "\n")


def _materialize(p, ids=(), todo_text=None, links=()):
    """The run's folder: only this person's data, and for a round the job pool's to-do list and sign-in jobs. Returns
    (base, work folder)."""
    from . import approvals, init
    clear_runs()
    base = os.path.join(RUNS, p["id"])
    ws = os.path.join(base, "ws")
    for d in ("tracker", "profile", "applications"):
        os.makedirs(os.path.join(ws, d))
    for d in ("scripts", "templates"):
        shutil.copytree(os.path.join(init.TEMPLATE, d), os.path.join(ws, d))
    shutil.copyfile(os.path.join(init.TEMPLATE, "FRIEND_BRIEF.md"), os.path.join(ws, "FRIEND_BRIEF.md"))
    with open(os.path.join(base, "person"), "w") as f:
        f.write(p["id"])
    with open(os.path.join(ws, "profile", "profile.md"), "w", encoding="utf-8") as f:
        f.write(_profile_md(p))
    src = p.get("master") or p.get("cv") or {}  # the master resume once there is one
    data = read_file(p, src.get("stored"))
    if data:
        ext = os.path.splitext(src["stored"])[1].lower() or ".pdf"
        name = file_stem(p)
        with open(os.path.join(ws, "profile", f"{name}_Resume{ext}"), "wb") as f:
            f.write(data)
    for n in _LOGS:
        with open(os.path.join(ws, "tracker", n + ".jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(x + "\n" for x in _lines(p, n)))
            if n == "self_apply":  # the pool's sign-in jobs ride in this round's one email (see _harvest)
                f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in links))
    if todo_text is not None:
        with open(os.path.join(ws, "tracker", "todo.md"), "w", encoding="utf-8") as f:
            f.write(todo_text)
    recs = pending_all() if ids else {}
    for i in ids:
        rec = recs.get(i) or {}
        data = read_file(p, rec.get("cv_file"))
        if data and re.fullmatch(r"[0-9a-f]{12}", i):
            os.makedirs(os.path.join(ws, "applications", i))
            with open(os.path.join(ws, "applications", i, os.path.basename(str(rec.get("cv") or "resume"))), "wb") as f:
                f.write(data)
    d = approvals._load()
    with open(os.path.join(base, "approvals.json"), "w", encoding="utf-8") as f:
        json.dump({i: d[i] for i in ids if i in d}, f)
    with open(os.path.join(base, "mcp.json"), "w") as f:
        json.dump({"mcpServers": {"playwright": {"command": "playwright-mcp", "args": ["--cdp-endpoint", f"http://127.0.0.1:{PORT}"]}}}, f)
    return base, ws


def _browser(base):
    """A fresh browser for this run: its own empty profile, so none of the owner's sign-ins."""
    import subprocess, time, urllib.request
    b = subprocess.Popen(["chromium", *os.environ.get("SANDBOX", "").split(), "--headless=new", "--no-first-run", "--no-default-browser-check",
                          "--lang=en-US", "--remote-debugging-address=127.0.0.1", f"--remote-debugging-port={PORT}",
                          f"--user-data-dir={os.path.join(base, 'browser')}", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(30):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2).read()
            break
        except OSError:
            time.sleep(1)
    return b


def command(base, prompt):
    # --no-session-persistence: no transcript of their data is left behind
    return ["claude", "-p", prompt, "--no-session-persistence", "--strict-mcp-config", "--mcp-config", os.path.join(base, "mcp.json"),
            "--allowedTools", TOOLS, "--disallowedTools", DENIED]


APP_KEYS = ("cv_sha256", "cv_file", "tailor_note", "tailor_changes")  # set by the app only, never taken from a run


def _link(rec):
    """A job for them to apply for themselves, cleaned, or None: an https posting link and short plain fields only."""
    url = str(rec.get("url") or "").strip()
    if not re.fullmatch(r"https://[^\s\"'<>]{4,500}", url):
        return None
    score = rec.get("score")
    line = lambda k, n: " ".join(str(rec.get(k) or "").split())[:n]  # noqa: E731  one line each: these go into their emails
    return {"date": line("date", 10), "company": line("company", 80), "title": line("title", 120), "location": line("location", 80),
            "url": url, "score": score if isinstance(score, (int, float)) else None, "why": line("why", 200)}


def _harvest(p, ws):
    """Keep what the run wrote, as this person's: prepared applications that may go out, their log and reports.
    Returns (the newly prepared applications, which still need their resume (see prepare); the new jobs for them to
    apply for themselves, which need a sign-in the app never uses for a friend)."""
    from . import approvals
    c = approvals.core()
    keep = {n: [] for n in _LOGS}
    known, new, links = set(_lines(p, "pending")), [], []
    seen = {json.loads(x).get("url") for x in _lines(p, "self_apply")}
    from . import pool  # one job, one person: what's already someone else's isn't kept, unless the owner allows it
    held = pool.holders()
    mine = held.get(p["id"], set())  # theirs already stays theirs, even if it was shared while that was allowed
    taken = set() if A.state().get("pool_share") else set().union(*(v for k, v in held.items() if k != p["id"])) - mine

    def add_link(rec):
        x = _link(rec)
        if x and x["url"] not in seen and not pool.keys(x) & taken:
            seen.add(x["url"])
            links.append(x)
            keep["self_apply"].append(json.dumps(x, ensure_ascii=False))
    for n in _LOGS:
        try:
            with open(os.path.join(ws, "tracker", n + ".jsonl"), encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            rec["person"] = p["id"]
            if n == "pending" and pool.keys(rec) & taken:
                _log(p, f"Not kept: {str(rec.get('company'))[:60]} was already prepared for someone else.")
                continue
            if n == "pending" and (why := c.friend_problem(rec)):
                _log(p, f"Not kept for approval: {str(rec.get('company'))[:60]}, because {why}. Sent to them to apply themselves.")
                add_link(rec)
                continue
            if n == "self_apply":
                x = _link(rec)
                line = json.dumps(x, ensure_ascii=False) if x else ""
                if x and x["url"] in seen and line not in keep[n]:
                    keep[n].append(line)  # one already sent: kept as it was
                elif x:
                    add_link(rec)
                continue
            line = json.dumps(rec, ensure_ascii=False)
            if n == "pending" and line not in known:  # new, or changed by the run: prepared again from the crew's part only
                new.append({k: v for k, v in rec.items() if k not in APP_KEYS})
            elif line not in keep[n]:
                keep[n].append(line)
        _write_enc(os.path.join(PEOPLE, p["id"], n + ".enc"), "\n".join(keep[n]).encode())
    for root, _, files in os.walk(os.path.join(ws, "applications"), followlinks=False):
        for name in files:
            src = os.path.join(root, name)
            if name == "report.md" and not os.path.islink(src) and os.path.getsize(src) < 200000:
                with open(src, "rb") as f:
                    _write_enc(os.path.join(PEOPLE, p["id"], "reports", os.path.basename(root)[:120] + ".md.enc"), f.read())
    return new, links


def self_apply(p):
    """The jobs emailed to them to apply for themselves, newest first."""
    out = []
    for x in _lines(p, "self_apply"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out[::-1]


def progress():
    """One row per friend and per invited address that hasn't joined: invitation, state, and how their search is going."""
    import datetime as dt
    from . import approvals
    week = (A.now() - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    apps = collections.defaultdict(list)
    for r in approvals.items():
        if (r.get("person") or "owner") != "owner":
            apps[r["person"]].append(r)
    invites = {r["email"]: r for r in MB.invites()}
    rows = []
    for p in everyone(include_removed=True):
        sent = []
        for x in _lines(p, "applied_log"):
            try:
                rec = json.loads(x)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("status", "applied") == "applied":
                sent.append(str(rec.get("date") or ""))
        mine, inv = apps.get(p["id"], []), invites.get(p["email"])
        rows.append({"id": p["id"], "name": label(p), "email": p["email"], "state": p.get("state"), "joined": p.get("joined", ""),
                     "invite": inv["state"] if inv else "", "invited": inv["at"] if inv else "",
                     "sent": len(sent), "week": sum(1 for d in sent if d >= week),
                     "waiting": sum(1 for r in mine if r["status"] in ("waiting", "needs_you")),
                     "going": sum(1 for r in mine if r["status"] in ("approved", "submitting")),
                     "self": len(_lines(p, "self_apply")), "pool": (p.get("pool_stats") or {}).get("pool", 0),
                     "searched": (p.get("pool_stats") or {}).get("new", 0), "missing": len(missing(p)) if p.get("state") in ("new", "waiting_yes") else 0,
                     "last": max([h.get("at", "") for h in p.get("history", [])] + [p.get("joined", "")])})
    known = {r["email"] for r in rows}
    for e, inv in invites.items():
        if e not in known:
            rows.append({"id": "", "name": inv["name"], "email": e, "state": "", "joined": "", "invite": inv["state"], "invited": inv["at"],
                         "sent": 0, "week": 0, "waiting": 0, "going": 0, "self": 0, "pool": 0, "searched": 0, "missing": 0, "last": inv.get("reminded") or inv["at"]})
    rows.sort(key=lambda r: r["last"], reverse=True)
    return rows


def _send_links(p, links):
    """One email with the jobs they apply for themselves. Only while they're active."""
    if not links or p.get("state") != "active":
        return
    rows = "\n\n".join(f"{x['title']} at {x['company']}" + (f", {x['location']}" if x["location"] else "")
                        + (f" (match {round(x['score'])}%)" if x["score"] is not None else "") + (f"\n{x['why']}" if x["why"] else "")
                        + f"\n{x['url']}" for x in links)
    _mail(p, f"{len(links)} job{'' if len(links) == 1 else 's'} to apply for yourself",
          "These fit you, but they need you to sign in (for example to LinkedIn) or to apply by email, which the app never "
          "does for you. Apply yourself if you like them:\n\n" + rows)
    _log(p, f"Emailed them {len(links)} job{'' if len(links) == 1 else 's'} to apply for themselves.")


def _answers_text(p):
    lines = [f"{MB.QUESTIONS[FIELDS.index(k)]}: {v}" for k, v in p.get("answers", {}).items() if k in FIELDS]
    lines += [f"Skill they confirmed by email: {k} (used: {v['where']})" for k, v in (p.get("skills_confirmed") or {}).items()]
    return "\n".join(lines)


def master_text(p):
    m = (p or {}).get("master")
    data = read_file(p, m["stored"]) if m else None
    if data:
        from . import tailor as T
        try:
            return "\n".join(t for _, t, _ in T.paragraphs(data))
        except Exception:  # a Word file python-docx can't open: their resume's text as the mailroom read it
            pass
    return (p or {}).get("cv_text") or ""


def _confirmed_text(p):
    return "\n".join(f"{k}: {v['where']}" for k, v in (p.get("skills_confirmed") or {}).items())


def truth_problems(rec, edits=None, seen=None):
    """The cover letter and form answers lines that can't be traced to their resume or confirmed answers. A line the owner
    edited is the owner's own words, so it no longer counts. seen: a dict kept across one listing, so each person's
    profile and resume are read once, not once per application."""
    from . import tailor as T
    who = rec.get("person") or ""
    if seen is None or who not in seen:
        p = get(who)
        src = (p, master_text(p) + "\n" + _confirmed_text(p)) if p else (None, "")
        if seen is not None:
            seen[who] = src
    p, text = src if seen is None else seen[who]
    if not p:
        return []
    out = T.letter_problems(p, rec, text)
    edits = edits or {}
    if "cover_letter" in edits and edits["cover_letter"] != rec.get("cover_letter"):
        mine = T._norm(str(edits["cover_letter"] or ""))
        out = [x for x in out if x["where"] != "Cover letter" or T._norm(x["line"]) in mine]
    if "answers" in edits:
        orig = {str(a.get("q")): str(a.get("a")) for a in rec.get("answers") or [] if isinstance(a, dict)}
        new = {str(a.get("q")): str(a.get("a")) for a in edits["answers"] or [] if isinstance(a, dict)}
        out = [x for x in out if x["where"] == "Cover letter" or new.get(x["where"], orig.get(x["where"])) == orig.get(x["where"])]
    return out


def prepare(i, rec):
    """The resume an application goes with: tailored for this job when the match is 70% or more and both the friend and the
    owner confirmed the master; otherwise the master itself. Its fingerprint goes into the application, so the owner
    approves that exact file. Slow (an AI call and a PDF), so it runs outside the profile lock."""
    from . import tailor as T
    p = get(i)
    m = (p or {}).get("master")
    master = read_file(p, m["stored"]) if m else None
    if not master:
        return rec
    rec.update(cv=m["name"], cv_sha256=T.sha(master), cv_file=m["stored"])
    if not (m.get("friend_ok") and m.get("owner_ok")):
        rec["tailor_note"] = "The master resume goes as it is: tailoring starts once you and they have both confirmed it."
        return rec
    if not m.get("pages"):
        from . import mailroom as MR
        try:
            m["pages"] = MR.to_pdf(master).get("pages") or 0
        except ConnectionError:  # the reader isn't up: tailor now, and the page check uses the next good count
            m["pages"] = 0
        with _lock:
            q = get(i)
            if q and q.get("master", {}).get("stored") == m["stored"]:
                q["master"]["pages"] = m["pages"]
                save(q)
    docx, pdf, note, changes = T.tailor(master, m["pages"], rec, _answers_text(p))
    rec["tailor_note"] = note
    if pdf:
        name = file_stem(p) + "_Resume.pdf"
        rec.update(cv=name, cv_sha256=T.sha(pdf), cv_file=put_file(p, name, pdf), tailor_changes=changes)
    return rec


def _prepare_safe(i, rec):
    """prepare, but a failure never loses the application: it keeps the master resume and says why."""
    try:
        return prepare(i, dict(rec))
    except Exception as e:
        from . import tailor as T
        m = (get(i) or {}).get("master")
        master = read_file(get(i), m["stored"]) if m else None
        if master:
            rec.update(cv=m["name"], cv_sha256=T.sha(master), cv_file=m["stored"])
        rec["tailor_note"] = f"Tailoring failed ({type(e).__name__}): the master resume goes instead."
        return rec


_one = threading.Lock()  # one friend run at a time: each starts by clearing the runs folder


def _friend_run(i, kind, prompt, ids=()):
    """One run for one friend. Returns the run's message."""
    if not _one.acquire(blocking=False):
        return "Another run is still going."
    try:
        return _friend_run_locked(i, kind, prompt, ids)
    finally:
        _one.release()


def _add_links(p, links):
    """The pool's sign-in jobs onto their self_apply list and into one email, with no AI run. Inside _lock."""
    have = {json.loads(x).get("url") for x in _lines(p, "self_apply")}
    links = [x for x in links if x["url"] not in have]
    if links:
        _write_enc(os.path.join(PEOPLE, p["id"], "self_apply.enc"),
                   "\n".join(_lines(p, "self_apply") + [json.dumps(x, ensure_ascii=False) for x in links]).encode())
        _send_links(p, links)
    return links


def _pool_note(p, n_pool, n_new):
    from . import pool
    line = pool.saving(n_pool, n_new)
    st = p.setdefault("pool_stats", {"pool": 0, "new": 0})
    st["pool"], st["new"] = st.get("pool", 0) + n_pool, st.get("new", 0) + n_new
    _log(p, "This round: " + line)
    return line


def _friend_run_locked(i, kind, prompt, ids):
    from . import pool
    with _lock:
        p = get(i)
        if not p or p.get("state") != "active":
            return f"{label(p) if p else 'They'} aren't active, so nothing was run for them."
        todo_text, links, routed = None, [], set()
        if kind == "friend-round":  # the job pool first, by code: no AI for what it already has
            try:
                todo, found_links, search = pool.plan_friend(p)
            except Exception:  # a pool problem never stops their round: it runs as before, with a search
                logging.getLogger("applycrew").exception("job pool")
                todo, found_links, search = [], [], ([], [])
            links = [pool.as_link(j) for j in found_links]
            routed = set().union(*(pool.keys(j) for j in todo + found_links)) if todo or found_links else set()
            if not todo and not search:  # nothing for the crew to prepare or search: no AI run at all
                sent = _add_links(p, links)
                msg = "Job pool only, no AI run: " + _pool_note(p, len(sent), 0)
                save(p)
                return msg
            todo_text = pool.todo_md(todo, search)
        if not A.signed_in("claude"):
            if links:
                _pool_note(p, len(_add_links(p, links)), 0)
                save(p)
            return "Runs for friends use Claude Code, which isn't signed in."
        if A.state().get("running"):
            return "Another run is still going."
        base, ws = _materialize(p, ids, todo_text, links)
    b = None
    try:
        b = _browser(base)
        msg = A.run(kind, "claude", prompt=prompt, cmd=command(base, prompt), cwd=ws)
        with _lock:
            p = get(i) or p  # as it is now: they may have paused while the run went on
            new, links = _harvest(p, ws)
            _log(p, msg)
            _send_links(p, links)
            if kind == "friend-round":
                try:  # every job the run read goes to the pool, cleaned of anything about them
                    terms = pool.friend_terms(p)
                    pool.add(pool.read_lines(os.path.join(ws, "tracker", "jobs.jsonl")) + pool.from_pending(new), "friend", terms)
                    line = _pool_note(p, *pool.counted(routed, new + links))
                    msg += " " + line
                    A.append_log(line)
                except Exception:
                    logging.getLogger("applycrew").exception("job pool")
            save(p)
        results = None
        if kind == "friend-submit":
            try:
                with open(os.path.join(ws, "tracker", "submit_results.jsonl"), encoding="utf-8", errors="replace") as f:
                    results = f.read().splitlines()
            except OSError:
                results = []
    finally:
        if b:
            os.killpg(b.pid, 9) if b.poll() is None else None
        clear_runs()  # before the slow tailoring, so their decrypted files never wait on disk
    if results is not None:
        from . import approvals
        approvals.release(list(ids), results)
    done = [json.dumps(_prepare_safe(i, rec), ensure_ascii=False) for rec in new]
    if done:
        with _lock:
            p = get(i) or p
            _write_enc(os.path.join(PEOPLE, i, "pending.enc"), "\n".join(_lines(p, "pending") + done).encode())
            _log(p, f"{len(done)} application{'' if len(done) == 1 else 's'} prepared for your approval.")
            save(p)
    return msg


def run_round(i):
    return _friend_run(i, "friend-round", "Read FRIEND_BRIEF.md fully, then do one round for the person in profile/profile.md: follow its "
                       "section \"Preparing applications\". Then write one short line.")


def send_for(i, ids):
    """Send a friend's approved applications, in a run for them only. If they paused or stopped, nothing goes."""
    from . import approvals
    p = get(i)
    if not p or p.get("state") != "active":
        approvals.fail(ids, f"Not sent: {label(p) if p else 'they'} paused, stopped or was removed.")
        return
    msg = _friend_run(i, "friend-submit", "Read FRIEND_BRIEF.md fully, then follow its section \"Sending approved applications\" for "
                      "these approved applications, one after another: " + " ".join(ids) + ". Then write one short line.", ids)
    if msg.startswith(("Another run", "Runs for friends")):
        approvals.release(ids)


def run_all():
    """A round for every active friend, one after another."""
    return [run_round(p["id"]) for p in everyone() if p.get("state") == "active"]


def mark_seen(i):
    with _lock:
        p = get(i)
        if p and not p.get("seen"):
            p["seen"] = True
            save(p)


def unseen():
    return [p for p in everyone() if not p.get("seen")]


def demo():
    """Self-check of the code that reads emails: numbered answers and the resume check."""
    got = parse_answers("1. Sam Friend\n2) +20 100 123 4567\n3. Cairo\n4 - n/a\n10. https://www.linkedin.com/in/sam\n\nOn Mon x wrote:\n> 5. Paris")
    assert got == {"name": "Sam Friend", "phone": "+20 100 123 4567", "location": "Cairo", "linkedin": "https://www.linkedin.com/in/sam"}, got
    assert "phone" not in parse_answers("2. 0100 123 4567") and "linkedin" not in parse_answers("10. linkedin.com/company/x")
    cv = "Sam Friend sam@ex.com Summary data analyst. Experience: Example Co 2021 to 2026, SQL dashboards. Skills: SQL, Python. " * 2
    assert resume_problem(cv, "sam@ex.com", "") == "" and resume_problem(cv, "other@ex.com", "Sam Friend") == ""
    assert "doesn't show" in resume_problem(cv, "kim@ex.com", "Kim Lee") and "doesn't look" in resume_problem("hello", "sam@ex.com", "")
