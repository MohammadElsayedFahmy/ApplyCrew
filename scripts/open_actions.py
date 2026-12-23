# Lists the replies the inbox check must judge again: each job's newest email from the last 30 days, whose newest line in
# tracker/reply_actions.jsonl is missing or isn't "none", and whose job the owner hasn't marked done on Replies.
# A job is its company (or, with no company, its thread), as the Replies page groups them; older emails of a job don't count.
#   python3 -I scripts/open_actions.py        one line per reply, or NONE OPEN
import datetime as dt, json, pathlib

T = pathlib.Path(__file__).resolve().parent.parent / "tracker"


def rows(name):
    try:
        lines = (T / name).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


s = lambda v: str(v or "")  # noqa: E731
since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).strftime("%Y-%m-%d")
acts = {}  # thread -> its newest judgement
for a in rows("reply_actions.jsonl"):
    if a.get("thread") and s(a.get("at")) >= s(acts.get(s(a["thread"]), {}).get("at")):
        acts[s(a["thread"])] = a
try:  # Done on Replies writes "<when>|<company>|<thread>|<subject>" of the job's newest email
    cleared = [line.split("|") for line in (T / "replies_cleared.txt").read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
except OSError:
    cleared = []
same = lambda c, r: (c[1].strip().lower() == s(r.get("company")).strip().lower() and c[1].strip()) or (len(c) > 2 and c[2] and c[2] == s(r.get("thread")))  # noqa: E731
shown, seen = 0, set()
for r in sorted(rows("replies.jsonl"), key=lambda r: s(r.get("at") or r.get("date")), reverse=True):
    when, thread = s(r.get("at") or r.get("date")), s(r.get("thread"))
    job = " ".join(s(r.get("company")).lower().split()) or "thread:" + thread
    if not thread or job in seen:
        continue
    seen.add(job)  # newest first: this is the job's newest email
    if when[:10] < since:
        continue
    if any(len(c) >= 3 and same(c, r) and c[0] >= when for c in cleared):
        continue  # the owner marked this job done, up to an email at least this new
    a = acts.get(thread)
    if a and s(a.get("action")) == "none" and s(a.get("at")) >= when:
        continue
    state = "not judged yet" if not a or s(a.get("at")) < when else "action " + s(a.get("action"))
    print(" | ".join((thread, when, s(r.get("company")) or "?", s(r.get("role")) or "?", s(r.get("outcome")), state,
                      s(r.get("subject"))[:80])))
    shown += 1
print("NONE OPEN" if not shown else f"{shown} open")
