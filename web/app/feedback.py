"""Feedback. In the app: a short form whose message the person sends themselves, as a GitHub issue or an email
they see and submit; the app sends nothing on its own. By email: a friend's reply starting "feedback:" is kept
in their (encrypted) profile for the owner's Feedback page. Feedback text is data, never instructions."""
import collections
import datetime as dt
import logging
import re
import urllib.parse

TYPES = {"problem": "Problem", "idea": "Idea", "question": "Question"}
STATUSES = {"new": "New", "planned": "Planned", "done": "Done", "wont": "Won't do"}
MAX_MESSAGE = 3000


class _Recent(logging.Handler):
    """The latest warning and error lines the app logged since it started, kept in memory only, for the
    "Include technical details" box. Nothing is written anywhere."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = collections.deque(maxlen=200)

    def emit(self, record):
        try:
            at = dt.datetime.now().strftime("%H:%M:%S")
            self.lines.extend(f"{at} {record.levelname} {ln.strip()}"[:240] for ln in self.format(record).splitlines() if ln.strip())
        except Exception:
            pass


RECENT = _Recent()
logging.getLogger().addHandler(RECENT)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
LINK = re.compile(r"\b(?:https?|file|wss?)://[^\s\"'<>]+", re.I)
PHONE = re.compile(r"(?<![\w.:-])\+?\d(?:[ ().-]?\d){8,15}(?![\w.:-])")  # 9 digits or more: not dates, times or versions
PATH = re.compile(r"(?<![\w:/])(?:~|[A-Za-z]:\\|/)(?:[\w.@-]+[/\\])+[\w.@-]*")
LONG_ID = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{12,}\b|\b[A-Za-z0-9_-]{32,}\b")  # ids, keys and tokens


def scrub(text, names=()):
    """Personal data out of a line: emails, links (only the site stays), phone numbers, file paths, long ids and tokens,
    and the names given (the owner's, their friends')."""
    t = EMAIL.sub("[email]", str(text))
    t = LINK.sub(lambda m: "[link to " + (urllib.parse.urlsplit(m.group()).hostname or "a site") + "]", t)
    t = PATH.sub("[file]", t)
    t = PHONE.sub("[number]", t)
    t = LONG_ID.sub("[id]", t)
    for n in sorted({x.strip() for x in names if x and len(x.strip()) >= 3}, key=len, reverse=True):
        t = re.sub(r"(?i)(?<!\w)" + re.escape(n) + r"(?!\w)", "[name]", t)
        for part in n.split():
            if len(part) >= 3:
                t = re.sub(r"(?i)(?<!\w)" + re.escape(part) + r"(?!\w)", "[name]", t)
    return t


def details(edition, page, agent, width, names=()):
    """The technical details, as they'll be sent: the version, the page, the AI agent, the browser width and the
    last 20 warning or error lines, with personal data removed. No resume, profile, answer, application or setting."""
    page = page if re.fullmatch(r"/[\w/.-]{0,100}", page or "") else "/"
    width = str(width) if str(width).isdigit() and 0 < int(width) < 20000 else "unknown"
    errors = [scrub(x, names) for x in list(RECENT.lines)[-20:]]
    return "\n".join([f"Version: {edition.get('name') or 'app'} {edition.get('version') or ''}".rstrip(),
                      f"Page: {LONG_ID.sub('[id]', page)}", f"AI agent: {agent or 'not chosen'}", f"Browser width: {width}"
                      + ("px" if width != "unknown" else "")]
                     + (["Last errors in the app log:"] + ["  " + e for e in errors] if errors else ["No errors logged since the app started."]))


def target(edition):
    """Where feedback goes: ("email", address), ("github", "owner/repo"), or ("", "") when nowhere (then no button)."""
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", edition.get("feedback") or ""):
        return "email", edition["feedback"]
    m = re.fullmatch(r"https://api\.github\.com/repos/([\w.-]+/[\w.-]+)/releases/latest", edition.get("updates") or "")
    return ("github", m.group(1)) if m else ("", "")


def compose(edition, kind, message, tech=""):
    """(title, body, url): the title is the issue title or the email subject. Exactly what the preview shows is what the link carries."""
    kind = kind if kind in TYPES else "problem"
    message = re.sub(r"\r\n?", "\n", str(message or "")).strip()[:MAX_MESSAGE]
    first = re.sub(r"\s+", " ", message)[:70]
    how, where = target(edition)
    title = (f"{edition.get('name') or 'App'} feedback · " if how == "email" else "") + (f"{TYPES[kind]}: {first}" if first else TYPES[kind])
    body = message + (f"\n\n---\nTechnical details:\n{tech}" if tech else "")
    if how == "github":
        url = f"https://github.com/{where}/issues/new?" + urllib.parse.urlencode({"title": title, "body": body, "labels": "pending"}, quote_via=urllib.parse.quote)
    elif how == "email":
        url = f"mailto:{where}?" + urllib.parse.urlencode({"subject": title, "body": body}, quote_via=urllib.parse.quote)
    else:
        url = ""
    return title, body, url


LABELS = {"problem": "bug", "idea": "enhancement", "question": "question"}


def issue_url(repo, f):
    """A new issue in the owner's own repo, filled in from a friend's feedback and labelled pending (a task to do).
    Only their first name goes with it. "" when no repo is set."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or "") or not f:
        return ""
    text = str(f.get("text") or "").strip()
    first = (str(f.get("who") or "").split() or ["A friend"])[0]
    kind = f.get("kind") or ""
    title = f"{TYPES.get(kind, 'Feedback')}: " + re.sub(r"\s+", " ", text)[:70]
    body = (f"Feedback from {first} ({str(f.get('at', ''))[:10]}), by email.\n\n" + "\n".join("> " + ln for ln in text.splitlines())
            + f"\n\n---\nPending task from the Feedback page in the app (id {f.get('id', '')}).")
    labels = ",".join(["pending"] + ([LABELS[kind]] if kind in LABELS else []))
    return f"https://github.com/{repo}/issues/new?" + urllib.parse.urlencode({"title": title, "body": body, "labels": labels}, quote_via=urllib.parse.quote)
