"""The owner approves every application before it is sent, or lets the app approve what fits (auto_approve, see below). The crew adds prepared applications to tracker/pending.jsonl;
the owner's decisions live in approvals.json beside the work folder, which only the app writes (the crew's tools are
denied it). A submit run sends only what scripts/approved.py confirms is exactly the approved version."""
import collections
import datetime as dt
import importlib.util
import json
import os
import pathlib
import threading

from . import agents as A

PATH = os.path.join(A.DATA, "approvals.json")
RESULTS = os.path.join(A.WS, "tracker", "submit_results.jsonl")
LESSONS = os.path.join(A.WS, "tracker", "rejections.md")
REASONS = {"role": "Not the kind of role I want", "seniority": "Wrong seniority", "location": "Location or remote terms",
           "company": "Not this company", "salary": "Pay", "match": "Weak match for my experience", "other": "Other"}
RESULT = {"applied", "expired", "failed", "needs_you"}  # what a submit run may report
PER_RUN, TRIES = 10, 3
AUTO_MIN = 70  # with auto_approve on: a match this good, and every line traced, goes without asking
_lock = threading.RLock()


_core = None


def core():
    """scripts/approved.py from the image, or beside this code in a checkout: never the workspace copy, which an agent could change."""
    global _core
    if _core is None:
        from . import init
        here = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "approved.py")
        spec = importlib.util.spec_from_file_location("approved", here if os.path.isfile(here) else os.path.join(init.TEMPLATE, "scripts", "approved.py"))
        _core = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_core)
    return _core


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)


def _now():
    return A.now().isoformat(timespec="seconds")


def _ingest(d, lines=None, only=None):
    """Apply what submit runs reported, once per line, and only to applications being sent (in a friend's run, only theirs).
    A friend's that needs an answer only they can give goes to them, not the owner: returns those, for _hand_over."""
    import hashlib
    seen, closed, asks = set(d.get("_results", [])), [], []
    if lines is None:
        try:
            with open(RESULTS, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            return []
    for line in lines:
        key = hashlib.sha256(line.encode()).hexdigest()[:16]
        if not line.strip() or key in seen:
            continue
        seen.add(key)
        try:
            r = json.loads(line)
        except ValueError:
            continue
        x = d.get(str(r.get("id"))) if isinstance(r, dict) else None
        if only is not None and str(r.get("id")) not in only:
            continue
        if not x or x.get("status") != "submitting" or r.get("result") not in RESULT:
            continue
        x.update(status=r["result"], at=_now(), note=str(r.get("note") or "")[:500], question=str(r.get("question") or "")[:500])
        if r["result"] == "expired":
            closed.append(str(r["id"]))
        if r["result"] == "needs_you":
            asks.append(str(r["id"]))
    d["_results"] = sorted(seen)
    out = []
    if asks:
        from . import people
        recs = pending()
        for i in asks:
            rec, x = recs.get(i) or {}, d[i]
            if (rec.get("person") or "owner") == "owner" or (people.get(rec["person"]) or {}).get("state") != "active":
                continue  # the owner's, and a paused friend's, wait for the owner
            need = x["question"] or "something only you can give"
            x.update(status="to_them", note=f"Sent to them to decide and apply themselves: the form needs {need}"[:500])
            out.append({**rec, "missing": need, "reason": "the form needs something only you can give, so the crew stopped before sending"})
    if closed:  # a sending run found the job closed: it leaves the job pool
        from . import pool
        recs = pending()
        pool.close([str((recs.get(i) or {}).get("url") or "") for i in closed])
    return out


def _hand_over(recs):
    """Email each friend theirs to decide on. Called after the lock is let go: it takes people's lock and sends mail."""
    from . import people
    theirs = collections.defaultdict(list)
    for rec in recs:
        theirs[rec["person"]].append(rec)
    for who, rows in theirs.items():
        people.to_decide(who, rows)


def _score(v):
    try:
        return max(0, min(100, round(float(v))))
    except (TypeError, ValueError):
        return None


def pending():
    """Every prepared application, the owner's and each friend's, by id."""
    from . import people
    return {**core().pending(pathlib.Path(A.WS)), **people.pending_all()}


def items():
    """Every prepared application with the owner's decision, newest first."""
    c = core()
    with _lock:
        d = _load()
        asks = _ingest(d)
        _save(d)
    _hand_over(asks)
    from . import people
    out, auto_on, seen = [], A.state().get("auto_approve"), {}
    for i, rec in pending().items():
        x = d.get(i) or {}
        p = c.payload(rec, x.get("edits"))
        answers = [a for a in p["answers"] if isinstance(a, dict)] if isinstance(p["answers"], list) else []
        friend = (rec.get("person") or "owner") != "owner"
        out.append({**{k: str(rec.get(k) or "") for k in ("date", "why", "jd", "tailor_note", "cv_file")},
                    "tailor_changes": rec.get("tailor_changes") or {},
                    "truth": people.truth_problems(rec, x.get("edits"), seen) if friend and (x.get("status") or "waiting") in ("waiting", "needs_you", "failed") else [], **{k: str(p[k] or "") for k in c.FIELDS if k != "answers"},
                    "answers": [{"q": str(a.get("q") or ""), "a": str(a.get("a") or "")} for a in answers],
                    "score": _score(rec.get("score")), "id": i, "status": x.get("status") or "waiting", "note": x.get("note", ""),
                    "question": x.get("question", ""), "reason": REASONS.get(x.get("reason"), ""), "at": x.get("at", ""),
                    "edited": bool(x.get("edits")), "auto": bool(x.get("auto")), "person": str(rec.get("person") or "owner"),
                    "auto_why": auto_problem(rec) if auto_on and not x else ""})
    return sorted(out, key=lambda r: (r["date"], r["at"]), reverse=True)


def _owner_sources():
    """What the owner's applications may say: their resume text, profile and answers."""
    out = []
    for d in ("profile", "config"):
        for root, _, files in os.walk(os.path.join(A.WS, d), followlinks=False):
            for n in files:
                if n.endswith((".md", ".txt")):
                    try:
                        with open(os.path.join(root, n), encoding="utf-8", errors="replace") as f:
                            out.append(f.read(200000))
                    except OSError:
                        pass
    return "\n".join(out)


def auto_problem(rec, owner_text=None):
    """Why this application can't go without the owner's look, or "": a weak match, a sign-in site for a friend, or a line
    in the letter or answers that can't be traced to the resume and answers."""
    from . import people, tailor as T
    c = core()
    s = _score(rec.get("score"))
    if s is None or s < AUTO_MIN:
        return f"the match is {s if s is not None else 'not given'}%, below {AUTO_MIN}%"
    if why := c.friend_problem(c.payload(rec)):
        return why
    if (rec.get("person") or "owner") != "owner":
        bad = people.truth_problems(rec)
    else:
        bad = T.letter_problems({}, rec, _owner_sources() if owner_text is None else owner_text)
    return f"{len(bad)} line{'' if len(bad) == 1 else 's'} can't be traced to the resume" if bad else ""


def auto_approve():
    """With auto_approve on: approve, on the owner's behalf, each new application that fits. One the owner already decided,
    edited or rejected is left alone; one that doesn't fit waits for them. Returns the ids approved."""
    if not A.state().get("auto_approve"):
        return []
    from . import people
    c, recs, done, theirs = core(), pending(), [], collections.defaultdict(list)
    with _lock:
        d = _load()
        new = {i: r for i, r in recs.items() if i not in d}
        owner_text = _owner_sources() if any((r.get("person") or "owner") == "owner" for r in new.values()) else ""
        for i, rec in new.items():
            if why := auto_problem(rec, owner_text):
                if (rec.get("person") or "owner") != "owner":  # a friend's never waits for the owner: it goes to them to decide
                    if (people.get(rec["person"]) or {}).get("state") != "active":
                        continue  # not now: decided once they're back, so it isn't marked sent to no one
                    d[i] = {"status": "to_them", "at": _now(), "tries": 0, "question": "", "fp": "",
                            "note": f"Sent to them to decide and apply themselves: {why}."}
                    theirs[rec["person"]].append({**rec, "reason": why})
                continue
            d[i] = {"status": "approved", "fp": c.fingerprint(c.payload(rec)), "at": _now(), "tries": 0, "question": "", "auto": True,
                    "note": f"Approved by the app: match {_score(rec.get('score'))}%, every line traced to the resume."}
            done.append(i)
            if (rec.get("person") or "owner") != "owner":
                people.confirm_master(rec["person"])  # built word for word from their own resume
        _save(d)
    _hand_over([r for rows in theirs.values() for r in rows])
    return done


def count(status="waiting"):
    return sum(1 for r in items() if r["status"] == status)


def approve(ids):
    """Returns why an application can't be approved, or ""."""
    c, why = core(), ""
    recs = pending()
    with _lock:
        d = _load()
        for i in ids:
            x = d.setdefault(i, {})
            if i in recs and (why := c.friend_problem(c.payload(recs[i], x.get("edits")))):
                continue
            if i in recs and (recs[i].get("person") or "owner") != "owner":
                from . import people
                if bad := people.truth_problems(recs[i], x.get("edits")):
                    why = (f"{len(bad)} line{'' if len(bad) == 1 else 's'} can't be traced to their resume or confirmed answers. "
                           "Edit them first: your edits count as your own words")
                    continue
            if i in recs and x.get("status", "waiting") in ("waiting", "needs_you", "failed"):
                x.update(status="approved", fp=c.fingerprint(c.payload(recs[i], x.get("edits"))), at=_now(), tries=0, note="", question="")
                if (recs[i].get("person") or "owner") != "owner":  # their master resume was shown with it
                    from . import people
                    people.confirm_master(recs[i]["person"])
        _save(d)
    return why


def reject(i, reason, note=""):
    with _lock:
        d = _load()
        x = d.setdefault(i, {})
        if x.get("status", "waiting") in ("waiting", "needs_you", "approved", "failed"):
            x.update(status="rejected", reason=reason if reason in REASONS else "other", note=note.strip()[:300], at=_now(), fp="")
        _save(d)
    lessons()


def edit(i, cv, cover_letter, answers):
    """The owner's changes. Any earlier approval no longer holds: they approve the new version."""
    with _lock:
        d = _load()
        x = d.setdefault(i, {})
        if x.get("status", "waiting") in ("submitting", "applied", "expired"):
            return False
        x.update(edits={"cv": cv, "cover_letter": cover_letter, "answers": answers}, status="waiting", fp="", at=_now())
        _save(d)
    return True


COMPANY_MAX, COMPANY_DAYS = 2, 30  # applications to one company per person, boost or not
SIGNIN_MAX = 10  # the owner's applications a day through their signed-in sites (LinkedIn, Indeed...), boost or not


def limit(who):
    """The most applications sent for this person in one day (the owner's day): theirs, or boost's, never above boost.CAP."""
    from . import boost, people
    v = A.state().get("daily_limit") if who == "owner" else (people.get(who) or {}).get("daily_limit")
    return boost.limit(who, int(v) if v else None)


def _sent_before(who, d, recs):
    """(roles applied to in the last COMPANY_DAYS days by company, roles through signed-in sites today): from their
    application log and from what the app sent or is sending. A role is its title (the same job found on two sites, or
    logged with another link, is one), or its link when it has none."""
    from . import people, pool
    tz = A.owner_tz()
    today, since = A.now().astimezone(tz).date(), (A.now() - dt.timedelta(days=COMPANY_DAYS)).date().isoformat()
    by, signin = collections.defaultdict(set), set()

    def add(rec, day):
        key = pool._t(rec.get("title")) or pool.norm_url(rec.get("url"))
        if day >= since:
            by[pool._t(rec.get("company"))].add(key)
        if who == "owner" and day == today.isoformat() and pool.needs_signin(str(rec.get("url") or ""), rec.get("channel")):
            signin.add(key)
    if who == "owner":
        rows = pool._jsonl(os.path.join(A.WS, "tracker", "applied_log.jsonl"))
    else:
        p = people.get(who)
        rows = []
        for x in people._lines(p, "applied_log") if p else []:
            try:
                rows.append(json.loads(x))
            except ValueError:
                continue
    for r in rows:
        if isinstance(r, dict) and r.get("status", "applied") == "applied":
            add(r, str(r.get("date") or "")[:10])
    for i, x in d.items():
        rec = recs.get(i) or {}
        if isinstance(x, dict) and x.get("status") in ("applied", "submitting") and (rec.get("person") or "owner") == who:
            try:
                t = dt.datetime.fromisoformat(x.get("at") or "")
            except ValueError:
                continue
            add(rec, (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(tz).date().isoformat())
    return by, signin


def _sent_today(d, recs):
    """Applications sent or being sent today, by person."""
    tz, n = A.owner_tz(), collections.Counter()
    today = A.now().astimezone(tz).date()
    for i, x in d.items():
        if isinstance(x, dict) and x.get("status") in ("applied", "submitting"):
            try:
                t = dt.datetime.fromisoformat(x.get("at") or "")
            except ValueError:
                continue
            if (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(tz).date() == today:
                n[(recs.get(i) or {}).get("person") or "owner"] += 1
    return n


def _sendable(d, blocked=None):
    """The approved applications that can go now: each person's stop at their daily limit, and the owner's signed-in
    sites at SIGNIN_MAX; the rest wait for tomorrow. One that would be a third to the same company in COMPANY_DAYS days
    never goes: it's added to `blocked`."""
    from . import pool
    approved = [i for i, x in d.items() if isinstance(x, dict) and x.get("status") == "approved"]
    if not approved:
        return []
    recs = pending()
    n, caps, hist, out = _sent_today(d, recs), {}, {}, []
    for i in approved:
        rec = recs.get(i) or {}
        who = rec.get("person") or "owner"
        cap = caps[who] if who in caps else caps.setdefault(who, limit(who))
        by, signin = hist[who] if who in hist else hist.setdefault(who, _sent_before(who, d, recs))
        key, co = pool._t(rec.get("title")) or pool.norm_url(rec.get("url")), pool._t(rec.get("company"))
        if co and key not in by[co] and len(by[co]) >= COMPANY_MAX:
            if blocked is not None:
                blocked.append(i)
            continue
        via = who == "owner" and pool.needs_signin(str(rec.get("url") or ""), rec.get("channel"))
        if via and key not in signin and len(signin) >= SIGNIN_MAX:
            continue
        if cap is None or n[who] < cap:
            n[who] += 1
            by[co].add(key)
            if via:
                signin.add(key)
            out.append(i)
    return out


def full(who):
    """True when this person's daily limit is used up: a round for them would only add to the wait."""
    cap = limit(who)
    return cap is not None and _sent_today(_load(), pending())[who] >= cap


def claim():
    """The approved applications this submit run sends; none while another run is sending."""
    with _lock:
        d = _load()
        blocked = []
        ids = _sendable(d, blocked)[:PER_RUN]
        for i in blocked:
            d[i].update(status="failed", at=_now(), note=f"Not sent: already {COMPANY_MAX} applications to this company in the last {COMPANY_DAYS} days.")
        for i in ids:
            d[i].update(status="submitting", at=_now())
        _save(d)
    return ids


def fail(ids, note):
    with _lock:
        d = _load()
        for i in ids:
            if (d.get(i) or {}).get("status") == "submitting":
                d[i].update(status="failed", note=note[:500], at=_now())
        _save(d)


def release(ids, lines=None):
    """After a submit run: apply its reports; an application it didn't finish waits for the next run, up to 3 tries."""
    with _lock:
        d = _load()
        asks = _ingest(d, lines, set(ids) if lines is not None else None)
        for i in ids:
            x = d.get(i) or {}
            if x.get("status") == "submitting":
                x["tries"] = x.get("tries", 0) + 1
                x["status"] = "failed" if x["tries"] >= TRIES else "approved"
                if x["status"] == "failed":
                    x["note"] = "Three sending runs didn't finish it."
        _save(d)
    _hand_over(asks)


def due():
    blocked = []
    return bool(_sendable(_load(), blocked) or blocked)


def run(agent=None):
    """Send what was approved: the owner's in the owner's run, each friend's only in a run for that friend."""
    from . import people
    claimed, recs = claim(), pending()
    groups = collections.defaultdict(list)
    for i in claimed:
        groups[(recs.get(i) or {}).get("person") or "owner"].append(i)
    for who, ids in groups.items():
        if who != "owner":
            people.send_for(who, ids)
    ids = groups.get("owner")
    if not ids:
        return
    try:
        A.run("submit", agent, prompt="Read CONTAINER.md first. Then read AGENT_BRIEF.md fully and follow its section \"Sending approved "
              "applications\" for these approved applications, one after another: " + " ".join(ids) + ". Then write one short line.")
    finally:
        release(ids)


def lessons():
    """tracker/rejections.md: what the owner turned down and why, so the crew prepares fewer of those."""
    rows = [r for r in items() if r["status"] == "rejected"]
    if not rows:
        return
    counts = collections.Counter(r["reason"] for r in rows)
    text = ["# Applications the owner turned down", "", "Prepare fewer jobs like these. Written by the app: don't edit.", "",
            "## Reasons, most common first"] + [f"- {k}: {n}" for k, n in counts.most_common()] + ["", "## The latest 30"]
    for r in rows[:30]:
        text.append(f"- {r['company']} | {r['title']} | {r['location']} | {r['reason']}" + (f" | {r['note']}" if r["note"] else ""))
    A.safe_write(LESSONS, "\n".join(text) + "\n")
