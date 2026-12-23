# Prints an application exactly as the owner approved it, or refuses. Nothing is sent without it.
#   python3 -I scripts/approved.py <id>                 the approved application, as JSON, or REFUSED: why
#   python3 -I scripts/approved.py <id> --site <url>    SITE OK if that page may receive it, else SITE NOT OK: why
# Prepared applications are lines in tracker/pending.jsonl, and a line's id is its fingerprint, so a changed line
# is a different application. The owner's decisions live in approvals.json beside the work folder, written only by the app.
import hashlib, json, pathlib, sys, urllib.parse

WS = pathlib.Path(__file__).resolve().parent.parent
FIELDS = ("person", "company", "title", "location", "url", "channel", "to", "cv", "cover_letter", "answers")
EDITABLE = ("cv", "cover_letter", "answers")  # what the owner can change on the approval page
SENDING = ("approved", "submitting")
# Hiring platforms that host forms for many employers: a job may move from the company's own site to one of these
PLATFORMS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com", "teamtailor.com", "recruitee.com",
             "breezy.hr", "dover.com", "myworkdayjobs.com", "icims.com", "bamboohr.com", "personio.com", "personio.de", "jobvite.com",
             "successfactors.com", "taleo.net", "oraclecloud.com", "linkedin.com", "indeed.com", "bayt.com", "wuzzuf.net",
             "gulftalent.com", "naukrigulf.com", "join.com", "pinpointhq.com", "rippling.com", "jazzhr.com", "applytojob.com",
             "mail.google.com")
# A friend applies only through forms that need no account: never through the owner's Gmail, LinkedIn or job-board sign-ins.
# Their application goes to the posting's own site or one of these, and never to a site below that needs an account.
NO_ACCOUNT = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com", "teamtailor.com", "recruitee.com",
              "breezy.hr", "dover.com", "bamboohr.com", "personio.com", "personio.de", "jobvite.com", "join.com", "pinpointhq.com",
              "rippling.com", "jazzhr.com", "applytojob.com")
ACCOUNT = ("linkedin.com", "indeed.com", "bayt.com", "wuzzuf.net", "gulftalent.com", "naukrigulf.com", "mail.google.com", "google.com",
           "myworkdayjobs.com", "icims.com", "successfactors.com", "taleo.net", "oraclecloud.com", "glassdoor.com", "monster.com",
           "naukri.com", "dice.com", "wellfound.com", "ziprecruiter.com", "xing.com", "stepstone.de", "reed.co.uk", "totaljobs.com")
ACCOUNT_CHANNEL = ("email", "linkedin", "indeed", "message", "easy-apply", "workday")


def rid(line):
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()[:12]


def pending(ws=WS):
    """Every prepared application, by id."""
    out = {}
    try:
        text = (ws / "tracker" / "pending.jsonl").read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out[rid(line)] = rec
    return out


def payload(rec, edits=None):
    """What gets sent: the prepared application with the owner's edits. A tailored resume's fingerprint is part of it, so
    a different file is a different application (only when there is one, so earlier approvals still hold)."""
    p = {k: rec.get(k, [] if k == "answers" else "") for k in FIELDS}
    if rec.get("cv_sha256"):
        p["cv_sha256"] = rec["cv_sha256"]
    p.update({k: v for k, v in (edits or {}).items() if k in EDITABLE})
    return p


def fingerprint(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def decisions(ws=WS):
    try:
        d = json.loads((ws.parent / "approvals.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def run_for(ws=WS):
    """Whose run this is: the app writes a friend's id beside a friend's work folder; the owner's has none."""
    try:
        return (ws.parent / "person").read_text(encoding="utf-8").strip() or "owner"
    except OSError:
        return "owner"


def on(h, sites):
    return any(h == d or h.endswith("." + d) for d in sites)


def friend_problem(p):
    """Why a friend's application can't go out, or "". The owner's own applications are never limited here."""
    if (p.get("person") or "owner") == "owner":
        return ""
    ch, h = str(p.get("channel") or "").lower(), host(p.get("url") or "")
    if any(w in ch for w in ACCOUNT_CHANNEL) or str(p.get("to") or "").strip():
        return f"a friend's application can't go by {ch or 'that channel'}: it would use the owner's email or sign-ins"
    if not h or on(h, ACCOUNT):
        return f"a friend's application can't go through {h or 'that link'}: it needs an account"
    return ""


def check(i, ws=WS):
    """(the approved application, "") or (None, why not)."""
    rec, d = pending(ws).get(i), decisions(ws).get(i) or {}
    if not rec:
        return None, "there is no prepared application with that id, or it was changed after it was prepared"
    if (rec.get("person") or "owner") != run_for(ws):
        return None, "it belongs to someone else: it is sent only in a run for that person"
    if friend_problem(rec):
        return None, friend_problem(rec)
    if d.get("status") not in SENDING:
        return None, "the owner hasn't approved it"
    p = payload(rec, d.get("edits"))
    if fingerprint(p) != d.get("fp"):
        return None, "it changed after the owner approved it"
    if p.get("cv_sha256"):
        f = ws / "applications" / i / str(p.get("cv") or "")
        try:
            ok = f.parent.name == i and not f.is_symlink() and hashlib.sha256(f.read_bytes()).hexdigest() == p["cv_sha256"]
        except OSError:
            ok = False
        if not ok:
            return None, f"the resume file applications/{i}/{p.get('cv')} isn't the one the owner approved"
    return p, ""


def host(u):
    h = (urllib.parse.urlparse(u if "//" in u else "https://" + u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def site_ok(p, page):
    """The page may receive the application if it is on the approved link's site or a known hiring platform."""
    h, mine = host(page), host(p.get("url") or "")
    if urllib.parse.urlparse(page).scheme != "https":
        return False, "the page isn't https"
    if (p.get("person") or "owner") != "owner" and on(h, ACCOUNT):
        return False, f"{h} needs an account, and a friend's application never uses one"
    if h and mine and (h == mine or h.endswith("." + mine) or mine.endswith("." + h)):
        return True, ""
    if on(h, NO_ACCOUNT if (p.get("person") or "owner") != "owner" else PLATFORMS):
        return True, ""
    return False, f"{h or 'that page'} is neither the approved link's site ({mine}) nor a known hiring platform"


def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--site"):
        print("usage: approved.py <id> [--site <url>]")
        return 2
    p, why = check(argv[1])
    if not p:
        print("REFUSED: " + why)
        return 1
    if len(argv) == 4:
        ok, why = site_ok(p, argv[3])
        print("SITE OK" if ok else "SITE NOT OK: " + why)
        return 0 if ok else 1
    print(json.dumps({"id": argv[1], **p, "jd": pending().get(argv[1], {}).get("jd", "")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
