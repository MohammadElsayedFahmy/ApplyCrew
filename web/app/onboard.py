"""The first-run guide: one step per screen, built on the existing setup (agent sign-in, CV upload, Accounts, the setup chat).
Whether a step is done comes from the real state (a CV on disk, a filled preference, a signed-in agent), so a skipped step
is finished later just by doing it. Only which steps were skipped is stored. Answers go to config/preferences.md, the same
file the setup chat and the rounds read. A blank stays blank: nothing is guessed or pre-filled from anywhere else."""
import os
import re

from . import agents as A

PREFS = os.path.join("config", "preferences.md")
# key, title, required for automatic runs
STEPS = [("welcome", "Welcome", False), ("agent", "Your AI agent", True), ("resume", "Your resume", True),
         ("targets", "What you're looking for", True), ("sending", "How applications go out", True),
         ("sites", "Job sites", False), ("email", "Email connection", False), ("password", "App password", False),
         ("chat", "Questions with your agent", True), ("next", "What happens next", False)]
KEYS = [k for k, _, _ in STEPS]
# form field -> the preferences.md row it fills
FIELDS = {"roles": "Role families", "location": "Current location", "mode": "Work mode", "salary": "Salary expectation",
          "notice": "Availability / notice", "permit": "Residency / work permit"}
TEMPLATE = ('"negotiable" by default', "see config/")  # the blank file's own wording, which isn't an answer


def _read():
    try:
        with open(os.path.join(A.WS, PREFS), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _value(text, field):
    m = re.search(r"(?im)^\|\s*" + re.escape(field) + r"[^|]*\|([^|]*)\|", text)
    v = m.group(1).strip() if m else ""
    return "" if v.lower().startswith(TEMPLATE) else v


def _region(text):
    sec = text.split("## Region priority", 1)
    if len(sec) < 2:
        return []
    return [x.strip() for x in re.findall(r"(?m)^\d+\.[ \t]*(.*)$", sec[1].split("\n##", 1)[0]) if x.strip()]


def answers():
    """What preferences.md already holds, for the targets screen. Template wording counts as blank."""
    t = _read()
    return {**{k: _value(t, f) for k, f in FIELDS.items()}, "places": "\n".join(_region(t))}


def _clean(v):
    return re.sub(r"\s+", " ", str(v or "").replace("|", "/")).strip()[:300]


def save_targets(form):
    """Write the targets screen to preferences.md. Only what changed is touched: an empty box, or a box left as it was,
    leaves the file exactly as it is (other statuses, notes, every place)."""
    old = t = _read()
    for k, field in FIELDS.items():
        v = _clean(form.get(k))
        if not v or v == _clean(_value(t, field)):
            continue
        rx = re.compile(r"(?im)^(\|\s*" + re.escape(field) + r"[^|]*\|)[^|]*\|[^|\n]*\|?")
        if rx.search(t):
            t = rx.sub(lambda m: f"{m.group(1)} {v} | confirmed |", t, count=1)
            continue
        if not re.search(r"(?m)^\|", t):  # no table yet (a new or hand-written file): start one, keeping what's there
            t = "| Field | Value | Status |\n|---|---|---|\n" + ("\n" + t if t else "")
        lines = t.split("\n")  # a row the file lacks goes at the end of the first table
        lines.insert(max(i for i, x in enumerate(lines) if x.startswith("|")) + 1, f"| {field} | {v} | confirmed |")
        t = "\n".join(lines)
    places = [_clean(x) for x in str(form.get("places") or "").splitlines() if _clean(x)]
    if places and places != [_clean(x) for x in _region(t)]:
        listing = [f"{n}. {x}" for n, x in enumerate(places, 1)]
        if "## Region priority" in t:  # the numbered lines are replaced where they were; every other line stays
            head, rest = t.split("## Region priority", 1)
            title, _, body = rest.partition("\n")
            sec, sep, after = body.partition("\n##")
            lines = sec.split("\n")
            nums = [i for i, x in enumerate(lines) if re.match(r"\d+\.", x)]
            at = nums[0] if nums else len(lines) - next((i for i, x in enumerate(reversed(lines)) if x.strip()), len(lines))
            lines = [x for i, x in enumerate(lines) if i not in nums]
            lines[at:at] = listing  # nothing before nums[0] was removed, so `at` still points there
            t = head + "## Region priority" + title + "\n" + "\n".join(lines) + sep + after
        else:
            t = t.rstrip("\n") + "\n\n## Region priority (highest first)\n" + "\n".join(listing) + "\n"
    if t == old:
        return
    os.makedirs(os.path.dirname(os.path.join(A.WS, PREFS)), exist_ok=True)
    tmp = os.path.join(A.WS, PREFS + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(t)
    os.replace(tmp, os.path.join(A.WS, PREFS))


def _done(key, s, password, mail):
    if key == "agent":
        return any(A.signed_in(k) for k in A.AGENTS)
    if key == "resume":
        d = os.path.join(A.WS, "cv")
        return os.path.isdir(d) and any(n.lower().endswith(".pdf") for n in os.listdir(d))
    if key == "targets":
        a = answers()
        return bool(a["roles"] and (a["places"] or a["location"]))
    if key == "sending":  # the setup chat's Part 7 asked the same, so a finished chat counts
        return bool(s.get("onboard_sending")) or "SETUP COMPLETE" in A._setup_state()
    if key == "sites":
        acc = {} if s.get("browser") == "own" else A.accounts()
        return s.get("browser") == "own" or bool(acc.get("gmail") or acc.get("linkedin"))
    if key == "email":
        return bool(mail)
    if key == "password":
        return bool(password)
    if key == "chat":
        return "SETUP COMPLETE" in A._setup_state()
    return True  # welcome and next are just screens


def steps(password=False, mail=False):
    s = A.state()
    skipped = set(s.get("onboard_skipped") or [])
    return [dict(key=k, title=t, required=r, done=_done(k, s, password, mail), skipped=k in skipped) for k, t, r in STEPS]


def required_done():
    """What automatic runs wait for, besides the agent: a resume, targets, and the setup chat finished."""
    s = A.state()
    return all(_done(k, s, False, False) for k in ("resume", "targets", "chat"))


def left(st):
    """Steps still to do, for the banner: every required one, and optional ones the owner hasn't skipped."""
    return [x for x in st if not x["done"] and (x["required"] or not x["skipped"])]


def skip(key, undo=False):
    if key not in KEYS:
        return
    A.save_state(update=lambda s: s.update(onboard_skipped=sorted((set(s.get("onboard_skipped") or []) - {key}) | (set() if undo else {key}))))
