"""Boost: for a set time, more rounds and a wider search for one person (the owner or a friend), never a lower bar.
Only the owner switches it on; the crew proposes extra titles and places, and it starts once the owner approves that
list. It ends by itself, when the owner stops it, or when a friend pauses or stops. The owner's boost is kept in
panel.json, a friend's in their encrypted record."""
import datetime as dt
import json
import logging
import re
import threading

from . import agents as A

DAYS = (3, 7, 14)
MAX_ON = 2            # people boosted at once, the owner included, so their rounds don't crowd out everyone else's
CAP = 50              # most applications sent a day for anyone, boost or not
EXTRA_PER_DAY = 12    # boost rounds a day across everyone (normal rounds don't count), to spare the owner's usage
FAST, SLOW = 1, 3     # hours between boosted rounds; SLOW after SLOW_AFTER thin rounds in a row
THIN, SLOW_AFTER = 2, 3
GOOD = 70             # a "good match", the same bar as automatic approval
_proposing = set()


def _raw(who):
    if who == "owner":
        return A.state().get("boost")
    from . import people
    return (people.get(who) or {}).get("boost")


def _put(who, b, note=""):
    if who == "owner":
        A.save_state(boost=b)
        return
    from . import people
    with people._lock:
        p = people.get(who)
        if not p:
            return
        if b:
            p["boost"] = b
        else:
            p.pop("boost", None)
        if note:
            people._log(p, note)
        people.save(p)


def get(who):
    """This person's boost (waiting for the owner's approval, or on), or None. One past its end date ends here."""
    b = _raw(who)
    if not isinstance(b, dict):
        return None
    try:
        if b.get("until") and A.now() >= dt.datetime.fromisoformat(b["until"]):
            end(who, "Boost ended on its end date.")
            return None
    except ValueError:
        end(who, "Boost ended: its end date couldn't be read.")
        return None
    return b


def on(who):
    """The boost that's running (approved, before its end date), or None."""
    b = get(who)
    return b if b and b.get("until") else None


def boosted():
    """[(who, boost)] for everyone with a boost, waiting or on."""
    from . import people
    out = [("owner", b)] if (b := get("owner")) else []
    return out + [(p["id"], b) for p in people.everyone() if p.get("boost") and (b := get(p["id"]))]


def start(who, days, limit=None):
    """The owner asks for a boost. Returns "" or why not. The crew then proposes the wider search, in the background."""
    from . import people
    if days not in DAYS:
        return "Choose 3, 7 or 14 days."
    if who != "owner" and (people.get(who) or {}).get("state") != "active":
        return "Only an active friend can be boosted: not one who paused, stopped or hasn't said yes."
    if get(who):
        return "Boost is already on."
    if len(boosted()) >= MAX_ON:
        return f"At most {MAX_ON} people can be boosted at once. Stop one first."
    _put(who, {"days": days, "limit": min(limit, CAP) if limit else None, "asked": A.now().isoformat(timespec="seconds"),
               "titles": [], "places": [], "proposed": False}, "Boost asked for: the crew is proposing a wider search.")
    threading.Thread(target=propose, args=(who,), daemon=True).start()
    return ""


def _clean(xs, have):
    out, seen = [], {x.lower() for x in have}
    for x in xs if isinstance(xs, list) else []:
        x = " ".join(str(x).split())[:60]
        if re.fullmatch(r"[\w][\w ,&/().+'-]*", x) and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:8]


def _profile(who):
    from . import people, pool
    return pool.owner_profile() if who == "owner" else pool.friend_profile(people.get(who) or {})


def propose(who):
    """One no-tools AI call: related job titles and extra places, from the person's own roles and places."""
    if who in _proposing:
        return
    _proposing.add(who)
    try:
        from . import tailor
        prof = _profile(who)
        said = tailor.ask_ai(
            "Someone is looking for these jobs: " + "; ".join(prof["roles"]) + ". In these places: " + "; ".join(prof["places"])
            + ". Suggest up to 8 closely related job titles they could also do with the same experience, and up to 5 nearby or "
            "similar places they might accept. No seniority changes, no different kind of work. Reply with one JSON object and "
            'nothing else: {"titles": ["..."], "places": ["..."]}')
        m = re.search(r"\{.*\}", said or "", re.S)
        try:
            got = json.loads(m.group(0)) if m else {}
        except ValueError:
            got = {}
        b = get(who)
        if b and not b.get("until"):
            b.update(titles=_clean(got.get("titles"), prof["roles"]), places=_clean(got.get("places"), prof["places"]), proposed=True)
            _put(who, b)
    except Exception:
        logging.getLogger("applycrew").exception("boost proposal")
        if (b := get(who)) and not b.get("until"):
            _put(who, {**b, "proposed": True})  # the owner can still write the list themselves
    finally:
        _proposing.discard(who)


def approve(who, titles, places):
    """The owner approves the list (as edited): the boost runs from now for its days. Nothing beyond the list is searched."""
    b = get(who)
    if not b or b.get("until"):
        return "There's no boost waiting for approval."
    prof = _profile(who)
    b.update(titles=_clean(titles, prof["roles"]), places=_clean(places, prof["places"]), started=A.now().isoformat(timespec="seconds"),
             until=(A.now() + dt.timedelta(days=b["days"])).isoformat(timespec="seconds"), thin=0, slow=False)
    b.pop("good", None)
    _put(who, b, f"Boost on for {b['days']} days.")
    return ""


def end(who, why):
    b = _raw(who)
    if b:
        _put(who, None, why)
        if who == "owner":
            A.save_state(boost_note={"at": A.now().isoformat(timespec="seconds"), "text": why})
        if isinstance(b, dict) and b.get("started"):
            summary(who, b, why)


def results(who, b=None, end_at=None):
    """What boost brought: applications sent, replies, interviews and jobs sent to them to apply themselves, during boost
    and in the same number of days before. None where the app can't see it (a friend's replies go to their own inbox)."""
    import math
    from . import people
    b = b or on(who)
    if not b or not b.get("started"):
        return None
    tz = A.owner_tz()
    start = dt.datetime.fromisoformat(b["started"])
    end_at = end_at or A.now()
    n = max(1, math.ceil((end_at - start).total_seconds() / 86400))
    d0, d1 = start.astimezone(tz).date(), end_at.astimezone(tz).date()
    windows = {"during": (d0.isoformat(), d1.isoformat()), "before": ((d0 - dt.timedelta(days=n)).isoformat(), (d0 - dt.timedelta(days=1)).isoformat())}

    def count(days, lo, hi):
        return sum(1 for x in days if lo <= x[:10] <= hi)
    if who == "owner":
        sent = [r["at"] or r["date"] for r in A.applications() if r["status"] == "applied"]
        reps = A.replies()
        got, inter, mine = [r["date"] or r["at"] for r in reps], [r["date"] or r["at"] for r in reps if r["outcome"] in ("interview", "assessment", "offer")], None
    else:
        p = people.get(who) or {}
        sent = []
        for x in people._lines(p, "applied_log") if p else []:
            try:
                r = json.loads(x)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("status", "applied") == "applied":
                sent.append(str(r.get("date") or ""))
        got = inter = None
        mine = [str(x.get("date") or "") for x in people.self_apply(p)] if p else []
    return {"days": n, **{k: {"sent": count(sent, *w), "replies": None if got is None else count(got, *w),
                              "interviews": None if inter is None else count(inter, *w), "self": None if mine is None else count(mine, *w)}
                          for k, w in windows.items()}}


def results_text(r, friend=False):
    def line(label, k, missing):
        d, b = r["during"][k], r["before"][k]
        return f"- {label}: {missing}" if d is None else f"- {label}: {d} during {'the extra search' if friend else 'boost'}, {b} in the {r['days']} days before"
    gone = "not counted, as replies go to your own email" if friend else "not counted: their replies go to their own email"
    return "\n".join(x for x in (line("Applications sent", "sent", ""), line("Replies", "replies", gone), line("Interviews", "interviews", gone),
                                 line("Jobs sent to " + ("you" if friend else "them") + " to apply " + ("yourself" if friend else "themselves"), "self", ""))
                     if not x.endswith(": "))


def summary(who, b, why):
    """One email at the end of a boost: to the owner, and to the friend if they're active and want summaries."""
    from . import mailbox as MB, people
    r = results(who, b)
    if not r:
        return
    name = "you" if who == "owner" else people.label(people.get(who) or {"email": "a friend"})
    days = f"{r['days']} day{'' if r['days'] == 1 else 's'}"
    text = f"{why}\nOver {days} of boost, compared with the {days} before:\n\n" + results_text(r)
    owner = MB.status().get("owner")
    if owner:
        MB.send(owner, f"ApplyCrew: boost results for {name}", text, "alert")
    if who != "owner":
        with people._lock:
            p = people.get(who)
            if p and p.get("state") == "active" and p.get("summary", True):
                people._mail(p, "your boost results", f"The extra job search I ran for you has ended.\nHere are the results for {days}, compared with the {days} before:\n\n"
                             + results_text(r, friend=True))
                people.save(p)


def linkedin_drafts():
    """For the owner's top 5 matches prepared during boost: a short LinkedIn message to send themselves. The name is left
    for them to fill in; the app never sends it."""
    from . import approvals, followups
    b = on("owner")
    if not b:
        return []
    since = b["started"][:10]
    recs = [r for r in approvals.pending().values() if (r.get("person") or "owner") == "owner" and str(r.get("date") or "") >= since]
    recs.sort(key=lambda r: -_num(r.get("score")))
    name = followups.owner_name()
    return [{"company": r.get("company"), "title": r.get("title"), "score": r.get("score"),
             "text": f"Hi [name], I'm applying for the {r.get('title')} role at {r.get('company')} and wanted to introduce myself. "
                     "I'd welcome a short chat about the team and what you're looking for. Thank you" + (f", {name}" if name else ".")}
            for r in recs[:5]]


def limit(who, normal):
    """The most applications sent a day: their own limit (no limit means CAP), doubled during boost, never above CAP."""
    base = min(normal or CAP, CAP)
    b = on(who)
    return min(b.get("limit") or base * 2, CAP) if b else base


def hours(who, normal):
    """Hours between this person's rounds."""
    b = on(who)
    return min(normal, SLOW if b.get("slow") else FAST) if b and usage_ok() else normal


def usage_ok():
    """Boost rounds stop for a day after any usage limit was hit, and after EXTRA_PER_DAY boost rounds today."""
    s = A.state()
    try:
        if A.now() - dt.datetime.fromisoformat(s.get("limit_hit_at") or "") < dt.timedelta(days=1):
            return False
    except ValueError:
        pass
    return (s.get("boost_rounds") or {}).get(_today(), 0) < EXTRA_PER_DAY


def _today():
    return A.now().astimezone(A.owner_tz()).date().isoformat()


def note_skip():
    """Today's note when boost rounds wait to spare the owner's usage (once a day)."""
    s = A.state()
    if (s.get("boost_note") or {}).get("at", "")[:10] == A.now().date().isoformat() and "spare" in s["boost_note"].get("text", ""):
        return
    hit = not usage_ok() and (s.get("boost_rounds") or {}).get(_today(), 0) < EXTRA_PER_DAY
    A.save_state(boost_note={"at": A.now().isoformat(timespec="seconds"), "text": (
        "Boost rounds paused for a day to spare your usage: a usage limit was hit. Normal rounds go on." if hit else
        f"Boost rounds paused until tomorrow to spare your usage: {EXTRA_PER_DAY} done today. Normal rounds go on.")})


def counted(who):
    """A boost round starts: count it for today, and see whether the last one found enough."""
    day = _today()
    A.save_state(update=lambda s: s.update(boost_rounds={day: (s.get("boost_rounds") or {}).get(day, 0) + 1}))
    tick(who)


def tick(who):
    """How many new good matches the last boosted round found; SLOW_AFTER thin ones in a row slow boost down."""
    b = on(who)
    if not b:
        return
    from . import approvals
    good = sum(1 for r in approvals.pending().values() if (r.get("person") or "owner") == who and _num(r.get("score")) >= GOOD)
    if "good" in b:
        b["thin"] = b.get("thin", 0) + 1 if good - b["good"] < THIN else 0
        if b["thin"] >= SLOW_AFTER and not b.get("slow"):
            b["slow"] = True
            _put(who, {**b, "good": good}, "Boost slowed down: few new jobs.")
            if who == "owner":
                A.save_state(boost_note={"at": A.now().isoformat(timespec="seconds"), "text": "Boost slowed down: few new jobs."})
            return
    b["good"] = good
    _put(who, b)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0


def widen(who, prof):
    """The person's profile for matching and searching, with the approved extra titles and places while boost is on."""
    b = on(who)
    if not b:
        return prof
    return {**prof, "roles": prof["roles"] + b.get("titles", []), "places": prof["places"] + b.get("places", [])}


def count_run(who):
    """One AI run for this person today, for the cost line. Kept for 60 days."""
    day = _today()

    def upd(s):
        runs = s.setdefault("runs", {})
        mine = runs.setdefault(who, {})
        mine[day] = mine.get(day, 0) + 1
        for k in sorted(mine)[:-60]:
            mine.pop(k)
    A.save_state(update=upd)


def cost(who):
    """(AI runs during boost, the same number of days before it, the first day counted) for the person's page."""
    b = on(who)
    if not b:
        return None
    runs = (A.state().get("runs") or {}).get(who) or {}
    start = dt.datetime.fromisoformat(b["started"]).astimezone(A.owner_tz()).date()
    n = max(1, (dt.date.fromisoformat(_today()) - start).days + 1)
    during = sum(v for k, v in runs.items() if k >= start.isoformat())
    before = sum(v for k, v in runs.items() if (start - dt.timedelta(days=n)).isoformat() <= k < start.isoformat())
    first = (start - dt.timedelta(days=n)).isoformat()
    return {"during": during, "before": before, "days": n, "since": min(runs) if runs else "", "partial": not runs or min(runs) > first}
