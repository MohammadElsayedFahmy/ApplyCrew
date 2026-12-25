"""Search across what the app holds: applications, pool jobs, replies, follow-ups, friends, and the app's own pages.
Code only, no AI. Everything is read and searched in memory for each query: friends' data is decrypted by people.get
as on any page, and nothing is written to disk, so there is no index to leak. Results follow the profile switcher:
"you" sees only the owner's records, a friend only theirs, "all" everyone's. Never searched: .env, mail.env, passwords,
and quarantined emails (only the Email page's name is). Typos are tolerated in names and titles (difflib)."""
import difflib
import re

from . import agents as A, approvals as AP, followups as FU, onboard as OB, people as PP, pool as PL

GROUPS = (("applications", "Applications"), ("jobs", "Jobs in the pool"), ("replies", "Replies"), ("followups", "Follow-ups"),
          ("friends", "Friends"), ("pages", "Pages and help"))
STATES = {"waiting": "pending", "needs_you": "pending", "failed": "pending", "approved": "approved", "submitting": "approved",
          "applied": "sent", "to_them": "to_them", "expired": "closed", "rejected": "closed"}
PAGES = [("Today", "/", "home dashboard what needs you"), ("Approvals", "/approve", "approve reject applications waiting"),
         ("Friends and invitations", "/friends", "invite friend people"), ("Your resume", "/resume", "cv resume tailored"),
         ("Replies", "/replies", "emails employers interview rejection"), ("Email", "/mail", "mailbox quarantine blocked"),
         ("Follow-ups", "/followups", "follow up drafts"), ("Interviews", "/prep", "prep interview practice"),
         ("Study and questions", "/study", "learn interview questions"), ("Market report", "/market", "skills gaps market demand"),
         ("Study plan", "/market#plan", "learn skills plan"), ("Settings: agents", "/settings#agents", "claude codex gemini sign in"),
         ("Settings: pace and daily limit", "/settings#pace", "rounds inbox daily limit automatic approve pool"),
         ("Settings: market sources", "/settings#sources", "official sources skill words"), ("Boost", "/settings#boost", "boost faster"),
         ("Accounts", "/accounts", "gmail linkedin job sites sign in"), ("Setup", "/setup", "setup chat agent questions"),
         ("Activity", "/logs", "logs runs activity")] + [(f"Getting started: {t}", f"/start?step={k}", "help guide " + k) for k, t, _ in OB.STEPS]
LIMIT = 20


def _words(s):
    return re.findall(r"\w+", str(s or "").lower())


def records(who):
    """Every searchable record the view `who` may see. One person's records never reach another's view."""
    friends = {p["id"]: p for p in PP.everyone(include_removed=True)}
    mine = lambda person: who == "all" or person == ("owner" if who == "you" else who)
    out, seen = [], set()
    for r in A.applications():  # the owner's sent applications, from the tracker
        if mine("owner"):
            seen.add(PL.norm_url(r.get("url")))
            out.append(dict(kind="applications", title=f"{r['company']} · {r['title']}", sub=" · ".join(x for x in (r.get("location"), r.get("channel")) if x),
                            href=f"/application/{r['i']}", person="owner", status="sent", date=(r.get("at") or r.get("date") or "")[:10],
                            name=f"{r['company']} {r['title']}", text=f"{r.get('location')} {r.get('channel')}"))
    people = {}
    for r in AP.items():
        person = r.get("person") or "owner"
        people[r["id"]] = person
        if not mine(person) or (person == "owner" and r["status"] == "applied" and PL.norm_url(r.get("url")) in seen):
            continue
        f = friends.get(person)
        out.append(dict(kind="applications", title=f"{r.get('company')} · {r.get('title')}",
                        sub=" · ".join(x for x in ("You" if person == "owner" else (PP.label(f) if f else "Someone removed"), r.get("location"), r["status"].replace("_", " ")) if x),
                        href=f"/approve?open={r['id']}", person=person, status=STATES.get(r["status"], r["status"]),
                        date=str(r.get("date") or r.get("at") or "")[:10], name=f"{r.get('company')} {r.get('title')}", text=r.get("location")))
    for r in PL.jobs():  # the pool holds no personal data, so every view may see it
        out.append(dict(kind="jobs", title=f"{r['company']} · {r['title']}", sub=" · ".join(x for x in (r.get("location"), r.get("site")) if x),
                        href=r["url"], person="", status="", date=r.get("found") or "", name=f"{r['company']} {r['title']}",
                        text=f"{r.get('location')} {r.get('jd')}"))
    if mine("owner"):
        for r in A.replies():
            out.append(dict(kind="replies", title=f"{r.get('company') or 'Unknown company'} · {r.get('role') or r.get('subject')}",
                            sub=f"{r.get('outcome', '').replace('_', ' ')} · {r.get('subject')}", href=f"/replies?sel={r['i']}", person="owner",
                            status=r.get("outcome") or "", date=(r.get("at") or r.get("date") or "")[:10],
                            name=f"{r.get('company')} {r.get('role')}", text=r.get("subject")))
    for i, x in FU._load().items():
        person = people.get(i, "")  # whose it is unknown: only Everyone sees it, never "you"
        if isinstance(x, dict) and mine(person):
            out.append(dict(kind="followups", title=f"{x.get('company')} · {x.get('title')}", sub=f"{x.get('status')} · to {x.get('to')}",
                            href="/followups", person=person, status=x.get("status") or "", date=str(x.get("at") or "")[:10],
                            name=f"{x.get('company')} {x.get('title')}", text=x.get("subject")))
    for p in friends.values():
        if who == "all" or who == p["id"]:
            out.append(dict(kind="friends", title=PP.label(p), sub=f"{p['email']} · {p.get('state', '').replace('_', ' ')}", href=f"/people/{p['id']}",
                            person=p["id"], status=p.get("state") or "", date=str(p.get("joined") or p.get("at") or "")[:10],
                            name=f"{PP.label(p)} {p['email']}", text=str((p.get("answers") or {}).get("roles") or "")))
            out.append(dict(kind="pages", title=f"Market report: {PP.label(p)}", sub="Their skills against the jobs", href=f"/market?who={p['id']}",
                            person=p["id"], status="", date="", name=f"market report {PP.label(p)}", text="skills gaps"))
    out += [dict(kind="pages", title=t, sub=h, href=h, person="", status="", date="", name=t, text=w) for t, h, w in PAGES]
    return out


def search(q, who="you", person="", kind="", status="", since=""):
    """Groups of matching records, newest first: [(key, label, rows, total)]. Each query word must match, as part of any
    field, or, in names and titles, a word within a small typo (four letters or more)."""
    terms = _words(q)
    if not terms:
        return []
    rows = records(who)
    if who == "all" and person:
        rows = [r for r in rows if r["person"] in (person, "")]
    rows = [r for r in rows if (not kind or r["kind"] == kind) and (not status or r["status"] == status) and (not since or r["date"] >= since)]
    vocab = {w for r in rows for w in _words(r["name"])}
    near = {t: set(difflib.get_close_matches(t, vocab, n=8, cutoff=0.8)) if len(t) >= 4 else set() for t in terms}
    hits = []
    for r in rows:
        hay = f"{r['name']} {r['title']} {r['sub']} {r['text']}".lower()
        names = None
        for t in terms:
            if t in hay:
                continue
            names = names if names is not None else set(_words(r["name"]))
            if not near[t] & names:
                break
        else:
            hits.append(r)
    hits.sort(key=lambda r: r["date"], reverse=True)
    return [(k, label, [r for r in hits if r["kind"] == k][:LIMIT], sum(1 for r in hits if r["kind"] == k))
            for k, label in GROUPS if any(r["kind"] == k for r in hits)]
