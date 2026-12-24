"""The market report: what one person's jobs ask for, by code only (no AI), from the jobs the app already holds for
them: job pool matches, prepared and sent applications, pasted descriptions and jobs sent to them to apply themselves.
Each job counts once (company and title), over the last 90 days against the 90 before, split by target role and
region. Skills named under "required" count more than "nice to have". Experience, seniority, work mode, salary,
languages and certifications are read only where a post states them; the rest is "not stated", never a guess.
One person's report is built from their own jobs only."""
import datetime as dt
import json
import os
import re
import statistics

from . import agents as A

DAYS = 90
GAP = 20          # a skill in this share of the jobs or more, that they don't have, is a gap
TREND_MIN = 5     # jobs needed in both periods before a trend is shown
WEIGHT = {"required": 2, "other": 1, "nice": 0.5}

# More fields than tasks.SKILLS (data and cloud): the report and friends' "used X" confirmations use both lists.
EXTRA = {
    "Design": {"Figma": r"\bfigma\b", "Sketch": r"\bsketch\b(?! ?up)", "Adobe XD": r"adobe xd|\bxd\b",
               "Adobe Creative Suite": r"photoshop|illustrator|indesign|creative (suite|cloud)|after effects",
               "Prototyping": r"prototyp", "Wireframing": r"wireframe", "User research": r"user research|usability test|user interviews",
               "Design systems": r"design system", "Interaction design": r"interaction design", "Accessibility (WCAG)": r"accessib|\bwcag\b",
               "UX writing": r"ux writing|content design", "Motion design": r"motion design|animation", "HTML / CSS": r"\bhtml\b|\bcss\b"},
    "Product and project management": {"Product roadmaps": r"roadmap", "Jira": r"\bjira\b", "Confluence": r"\bconfluence\b",
                                       "Project planning": r"project plan|gantt|\bms project\b|microsoft project",
                                       "Risk management": r"risk management", "Budgeting": r"budget", "Kanban": r"\bkanban\b",
                                       "Requirements gathering": r"requirements? (gathering|elicitation|analysis)|user stories|\bbrd\b",
                                       "Product analytics": r"product analytics|mixpanel|amplitude|\bkpis?\b", "OKRs": r"\bokrs?\b"},
    "Marketing": {"SEO": r"\bseo\b", "SEM / paid ads": r"\bsem\b|google ads|paid (search|social|media)|\bppc\b",
                  "Social media": r"social media", "Content marketing": r"content (marketing|strategy|creation)",
                  "Email marketing": r"email marketing|mailchimp|hubspot", "Google Analytics": r"google analytics|\bga4\b",
                  "CRM": r"\bcrm\b|salesforce", "Copywriting": r"copywrit"},
    "Finance and accounting": {"Financial modelling": r"financial model", "IFRS / GAAP": r"\bifrs\b|\bgaap\b", "SAP": r"\bsap\b",
                               "Oracle Financials / ERP": r"\berp\b|oracle financials|netsuite|odoo", "Reconciliation": r"reconcil",
                               "Forecasting": r"forecast", "Audit": r"\baudit"},
    "People and HR": {"Recruitment": r"recruit|talent acquisition|sourcing", "Onboarding": r"onboarding",
                      "Payroll": r"payroll", "Employee relations": r"employee relations", "HRIS": r"\bhris\b|workday|bamboohr|successfactors",
                      "Labour law": r"labou?r law|employment law"},
    "More spoken languages": {"French": r"\bfrench\b", "Spanish": r"\bspanish\b", "Italian": r"\bitalian\b", "Turkish": r"\bturkish\b",
                              "Dutch": r"\bdutch\b", "Portuguese": r"\bportuguese\b"},
}
LANGS = ("English", "Arabic", "German", "French", "Spanish", "Italian", "Turkish", "Dutch", "Portuguese")
CERTS = {"PMP": r"\bpmp\b", "PRINCE2": r"prince ?2", "CAPM": r"\bcapm\b", "Scrum certification (CSM, PSM)": r"\bcsm\b|\bpsm\b|certified scrum",
         "AWS certification": r"aws certified|aws certification", "Azure certification": r"\b(az|dp|pl|ai)-\d{3}\b|azure certif",
         "Google Cloud certification": r"google cloud certif|professional (data|cloud) (engineer|architect)",
         "Google Data Analytics certificate": r"google data analytics", "Google UX Design certificate": r"google ux",
         "Tableau certification": r"tableau certif", "Power BI certification (PL-300)": r"pl-300|power bi certif",
         "CFA": r"\bcfa\b", "CPA": r"\bcpa\b", "ACCA": r"\bacca\b", "CMA": r"\bcma\b", "CIPD": r"\bcipd\b", "SHRM": r"\bshrm\b",
         "Six Sigma": r"six sigma", "ITIL": r"\bitil\b", "CISSP": r"\bcissp\b", "Security+": r"security\+"}

NICE = re.compile(r"(?i)nice[- ]to[- ]have|preferred|\bbonus\b|desirable|\ba plus\b|is a plus|good to have|would be (great|nice)|advantage|optional")
REQ = re.compile(r"(?i)requirement|required|must[- ]have|qualifications|what you(?:'ll)? (?:need|bring)|essential|minimum|you have|who you are|skills")
CURRENCY = r"(USD|EUR|GBP|EGP|AED|SAR|QAR|KWD|BHD|OMR|CHF|CAD|AUD|\$|€|£)"
NUM = r"(\d{1,3}(?:[,.]\d{3})+|\d+(?:\.\d+)?)\s*([kK])?"
SALARY = re.compile(CURRENCY + r"\s?" + NUM + r"(?:\s*(?:-|–|to)\s*" + CURRENCY + r"?\s?" + NUM + r")?"
                    r"|" + NUM + r"(?:\s*(?:-|–|to)\s*" + NUM + r")?\s*" + CURRENCY)
SYMBOL = {"$": "USD", "€": "EUR", "£": "GBP"}
PERIOD = re.compile(r"(?i)(per|a|/)\s*(month|mo|year|yr|annum|hour|hr)|monthly|annual|yearly|hourly")
YEARS = re.compile(r"(?i)(\d{1,2})\s*\+?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*)?\+?\s*years?")
LEVELS = (("Intern", r"\bintern"), ("Junior", r"\bjunior\b|\bjr\b|entry[- ]level|graduate"), ("Lead", r"\blead\b|principal|\bstaff\b|\bhead of"),
          ("Senior", r"\bsenior\b|\bsr\b"), ("Mid", r"\bmid\b|intermediate"))


def skills():
    """Every skill: {name: (family, pattern)}, the data list and the extra fields."""
    from .sources import pattern
    from .tasks import SKILLS
    out = {n: (g, rx.replace(" ", "[- ]")) for fam in (SKILLS, EXTRA) for g, d in fam.items() for n, rx in d.items()}
    for n, g in (A.state().get("skills_extra") or {}).items():  # words the owner approved: matched as written
        out.setdefault(n, (g, pattern(n)))
    return out


def _snippet(text, rx):
    """The sentence that names the skill, cut to the words around it."""
    for sent in re.split(r"(?<=[.;!?])\s+|\n", text):
        m = re.search(rx, sent)
        if m:
            sent = sent.strip()
            if len(sent) <= 140:
                return sent
            a, b = max(0, m.start() - 60), min(len(sent), m.end() + 60)
            return ("…" if a else "") + sent[a:b].strip() + ("…" if b < len(sent) else "")
    return ""


def _t(s):
    return " ".join(re.findall(r"[a-z0-9+#]+", str(s or "").lower()))


def parts(jd):
    """The post's text split into what it requires, what's only nice to have, and the rest."""
    out, mode = {"required": [], "nice": [], "other": []}, "other"
    for line in str(jd or "").splitlines():
        s = line.strip(" \t-*•#:")
        if not s:
            continue
        head, _, rest = s.partition(":")
        head = head if rest else s
        if len(head) <= 60 and len(head.split()) <= 8 and (NICE.search(head) or REQ.search(head)):
            mode = "nice" if NICE.search(head) else "required"  # a heading; "Must have: SQL" also carries its first items
            if rest.strip():
                out[mode].append(rest.strip().lower())
            continue
        out["nice" if NICE.search(s) else mode].append(s.lower())
    return {k: "\n".join(v) for k, v in out.items()}


def _money(v, k):
    try:
        x = float(v.replace(",", "")) if "," in v else float(v.replace(".", "")) if re.fullmatch(r"\d{1,3}(\.\d{3})+", v) else float(v)
    except ValueError:
        return None
    return x * 1000 if k else x


def salaries(jd):
    """Salary ranges a post states: [(currency, low, high, period)]. Only with a currency next to the number."""
    out = []
    text = str(jd or "")
    for m in SALARY.finditer(text):
        g = m.groups()
        if g[0]:
            cur, lo, hi = g[0], _money(g[1], g[2]), _money(g[4], g[5]) if g[4] else None
        else:
            cur, lo, hi = g[10], _money(g[6], g[7]), _money(g[8], g[9]) if g[8] else None
        cur = SYMBOL.get(cur, cur)
        if lo is None or lo < 100:  # "$5" or "3 years": not a salary
            continue
        near = PERIOD.search(text[m.end():m.end() + 25])
        p = (near.group(0).lower() if near else "")
        period = "month" if "mo" in p else "hour" if "h" in p and "month" not in p else "year" if p else "not stated"
        out.append((cur, lo, hi or lo, period))
    return out


def facts(jd, title, location):
    """What one post states: years asked, seniority, work mode, salaries, languages, certifications (None: not stated)."""
    low, head = str(jd or "").lower(), f"{title} {location}".lower()
    ys = [int(a) for a, _ in YEARS.findall(low) if 0 < int(a) <= 25]
    level = next((n for n, rx in LEVELS if re.search(rx, str(title).lower())), None) or next((n for n, rx in LEVELS if re.search(rx, low[:600])), None)
    mode = "Remote" if "remote" in head else "Hybrid" if "hybrid" in head or "hybrid" in low else \
        "On-site" if re.search(r"on[- ]?site|in[- ]office|office[- ]based", head + " " + low) else "Remote" if re.search(r"\bfully remote\b|\bremote[- ]first\b", low) else None
    langs = [n for n in LANGS if re.search(rf"\b{n.lower()}\b", low)]
    certs = [n for n, rx in CERTS.items() if re.search(rx, low)]
    return {"years": min(ys) if ys else None, "level": level, "mode": mode, "salary": salaries(jd), "langs": langs, "certs": certs}


def _fp(p):
    from . import pool
    return pool.friend_profile(p) if p else pool.owner_profile()


def gather(who):
    """Every job the app holds for this person: [{company, title, location, date, jd, score, answered, source}], each once."""
    from . import approvals, people, pool, tasks
    p = None if who == "owner" else people.get(who)
    if who != "owner" and not p:
        return []
    rows = []
    for r in approvals.pending().values():  # prepared (and sent) applications
        if (r.get("person") or "owner") == who and str(r.get("jd") or "").strip():
            rows.append({**r, "source": "prepared"})
    if who == "owner":
        answered = set()
        for a in A.match_replies(A.applications(), A.replies()):
            if any(x["outcome"] in ("interview", "assessment", "offer", "recruiter_reply") for x in a["replies"]):
                answered.add((_t(a["company"]), _t(a["title"])))
        for j in tasks.jobs():  # sent applications with a report, and descriptions the owner pasted
            jd = tasks._jd_text(j)
            if jd.strip():
                a = next((x for x in A.applications() if x.get("report") == j["source"]), {})
                rows.append({"company": j["company"], "title": j["role"], "location": a.get("location", ""), "date": a.get("date") or "",
                             "jd": jd, "source": "sent" if j["kind"] == "application" else "pasted"})
    else:
        answered = None  # their replies go to their own inbox
        held = {}
        for j in pool.jobs():
            for k in pool.keys(j):
                held[k] = j
        for x in people.self_apply(p):  # sent to them to apply themselves: the text, when the pool has it
            j = next((held[k] for k in pool.keys(x) if k in held), None)
            if j and j.get("jd"):
                rows.append({**x, "jd": j["jd"], "source": "self"})
    for j in pool.matches(who, _fp(p)):  # job pool matches, by code
        if j.get("jd"):
            rows.append({"company": j["company"], "title": j["title"], "location": j.get("location", ""), "date": j.get("found", ""),
                         "jd": j["jd"], "score": j["code_score"], "source": "pool"})
    out = {}
    for r in rows:
        k = (_t(r.get("company")), _t(r.get("title")))
        if not all(k):
            continue
        r = {"company": str(r.get("company") or "")[:120], "title": str(r.get("title") or "")[:160], "location": str(r.get("location") or "")[:120],
             "date": str(r.get("date") or "")[:10], "jd": str(r.get("jd") or "")[:8000], "score": r.get("score"), "source": r["source"],
             "answered": None if answered is None else k in answered}
        old = out.get(k)
        if not old or len(r["jd"]) > len(old["jd"]):  # one job, once: the fullest text, the latest date, the best score
            if old:
                r["date"] = max(r["date"], old["date"])
                r["score"] = r["score"] if isinstance(r["score"], (int, float)) else old["score"]
            out[k] = r
        else:
            old["date"] = max(r["date"], old["date"])
    return list(out.values())


def _group(job, prof):
    """(role, region) for one job, from their own target roles and places."""
    from . import pool
    title = pool._words(job["title"])
    role = max(((pool._role(r, title), r) for r in prof["roles"]), default=(0, ""))
    loc = job["location"].lower()
    if "remote" in loc or "remote" in job["title"].lower():
        region = "Remote"
    else:
        region = next((x for x in prof["places"] if x.lower() != "remote" and any(pool._at(y, loc) for y in pool._expand([x]))), "")
        region = region or (job["location"].split(",")[-1].strip() or "Place not stated")
    return (role[1] if role[0] else "Other roles") if prof["roles"] else "", region  # no target roles: by place only


def _have(who, p):
    """(resume text, confirmed skills) for Yes / Confirmed."""
    from . import people
    if who == "owner":
        d = os.path.join(A.WS, "profile", "cv_text")
        text = " ".join(open(os.path.join(d, n), encoding="utf-8", errors="replace").read()
                        for n in (os.listdir(d) if os.path.isdir(d) else []) if n.endswith(".txt"))
        return text.lower(), set((A.state().get("skills_confirmed") or {}).keys())
    return people.master_text(p).lower(), set((p.get("skills_confirmed") or {}).keys())


def report(who, group="", today=None):
    """The report for one person, for one role and region ("" for all their jobs)."""
    from . import people
    p = None if who == "owner" else people.get(who)
    prof = _fp(p) if (who == "owner" or p) else {"roles": [], "places": []}
    today = today or A.now().astimezone(A.owner_tz()).date()
    age = lambda j: (today - dt.date.fromisoformat(j["date"])).days if re.fullmatch(r"\d{4}-\d\d-\d\d", j["date"]) else 0  # noqa: E731  undated: now
    all_jobs = gather(who)
    for j in all_jobs:
        j["group"] = " · ".join(x for x in _group(j, prof) if x)
    groups = {}
    for j in all_jobs:
        if age(j) <= DAYS:
            groups[j["group"]] = groups.get(j["group"], 0) + 1
    pick = [j for j in all_jobs if not group or j["group"] == group]
    now = [j for j in pick if 0 <= age(j) <= DAYS]
    before = [j for j in pick if DAYS < age(j) <= 2 * DAYS]
    cv, conf = _have(who, p) if (who == "owner" or p) else ("", set())
    sk = skills()

    def seen(js):
        """Per skill: in how many jobs, and where in them (required, nice, other)."""
        out = {}
        for j in js:
            pt = j.setdefault("_parts", parts(j["jd"]))
            for name, (fam, rx) in sk.items():
                where = next((k for k in ("required", "other", "nice") if re.search(rx, pt[k])), None)
                if where:
                    x = out.setdefault(name, {"n": 0, "required": 0, "nice": 0, "other": 0, "titles": [], "lines": []})
                    x["n"] += 1
                    x[where] += 1
                    if len(x["titles"]) < 3 and j["title"] not in x["titles"]:
                        x["titles"].append(j["title"])
                    line = _snippet(pt[where], rx)
                    if line and len(x["lines"]) < 2 and line not in x["lines"]:
                        x["lines"].append(line)  # what the jobs ask, in their own words
        return out
    a, b = seen(now), seen(before)
    rows = []
    for name, x in a.items():
        fam, rx = sk[name]
        share = round(100 * x["n"] / len(now))
        prev = round(100 * b[name]["n"] / len(before)) if name in b and before else (0 if before else None)
        trend = None if len(now) < TREND_MIN or len(before) < TREND_MIN else share - prev
        have = "yes" if cv and re.search(rx, cv) else "confirmed" if name in conf else "no"
        rows.append({"skill": name, "family": fam, "n": x["n"], "share": share, "required": x["required"], "nice": x["nice"],
                     "weight": sum(WEIGHT[k] * x[k] for k in WEIGHT), "before": prev, "trend": trend, "have": have, "examples": x["titles"], "lines": x["lines"]})
    rows.sort(key=lambda r: (-r["weight"], -r["n"], r["skill"]))
    gaps = [r for r in rows if r["have"] == "no" and r["share"] >= GAP]

    def top(js):
        if not js:
            return []
        s = seen(js)
        return sorted(({"skill": k, "n": v["n"], "share": round(100 * v["n"] / len(js))} for k, v in s.items()), key=lambda r: (-r["n"], r["skill"]))[:8]
    good = [j for j in now if isinstance(j["score"], (int, float)) and j["score"] >= 70]
    answered = None if who != "owner" else [j for j in now if j["answered"]]
    return {"who": who, "jobs": len(now), "earlier": len(before), "group": group, "groups": sorted(groups.items(), key=lambda g: -g[1]),
            "skills": rows, "gaps": gaps, "good": {"n": len(good), "skills": top(good)},
            "answered": None if answered is None else {"n": len(answered), "skills": top(answered)}, "facts": summary(now),
            "sources": {k: sum(1 for j in now if j["source"] == k) for k in ("pool", "prepared", "sent", "pasted", "self")},
            "official": _official(prof["roles"])}


def _official(roles):
    """What the approved official sources say, for this person's roles, each line with its link and dates."""
    from . import sources
    got = sources.stored()
    return {"read_at": got.get("read_at", ""), "facts": sources.for_person(roles),
            "pages": [p for p in got.get("pages") or [] if not p["ok"] or p["asked"]]}


PLAN = 5          # the study plan covers the top gaps
RERANK = 30       # days between re-rankings


def plan(who, r):
    """The study plan from the top gaps: why (the job count), what the jobs ask in their own words, official pages from the
    approved sources that name the skill, and the study pages that cover it. Re-ranked monthly, with what moved. Only
    facts from the jobs and the approved sources; never a course or a link from elsewhere."""
    from . import people, sources
    p = None if who == "owner" else people.get(who)
    if who != "owner" and not p:
        return None
    gaps = {g["skill"]: g for g in (report(who) if r["group"] else r)["gaps"]}  # the plan is for all their jobs, not one group
    rank = (A.state().get("study_rank") if who == "owner" else p.get("study_rank")) or {}
    today = A.now().date()
    try:
        stale = (today - dt.date.fromisoformat(rank.get("at") or "")).days >= RERANK
    except ValueError:
        stale = True
    if stale:
        rank = {"at": today.isoformat(), "order": list(gaps)[:PLAN], "prev": rank.get("order")}
        if who == "owner":
            A.save_state(study_rank=rank)
        else:
            with people._lock:
                q = people.get(who)
                q["study_rank"] = rank
                people.save(q)
    order = [k for k in rank["order"] if k in gaps]  # a gap that's been closed drops out until the next re-ranking
    prev = rank.get("prev")
    pages = [x for x in sources.stored().get("pages") or [] if x.get("ok")]
    done = (A.state().get("study_done") or {}) if who == "owner" else {}
    study = _study_links() if who == "owner" else {}
    items = []
    for i, k in enumerate(order):
        g = gaps[k]
        rx = skills().get(k, ("", ""))[1]
        moved = "" if prev is None else "new" if k not in prev else (prev.index(k) - i) or ""
        items.append({**g, "moved": moved, "studied": done.get(k, ""),
                      "pages": [x for x in pages if k in (x.get("skills") or [])][:2],
                      "study": [(t, h) for t, h, text in study.get("all", []) if rx and re.search(rx, text)][:2]})
    gone = [k for k in prev or [] if k not in rank["order"]]
    return {"at": rank["at"], "steps": items, "gone": gone, "first": prev is None}


def _study_links():
    """The owner's study pages: the learning plan and practice packs, with their text, to link a gap to them."""
    from . import tasks
    out = []
    pl = tasks.plan()
    if pl:
        out.append(("Your career learning plan", "/study#plan", json.dumps(pl).lower()))
    for j in tasks.jobs():
        if tasks.has_questions(j["slug"]):
            out.append((f"Practice for {j['role']} at {j['company']}", f"/study/{j['slug']}", tasks._jd_text(j).lower()))
    return {"all": out}


def studied(skill, action, where=""):
    """The owner's checklist: studied, undo, or confirm where they used it. Only a confirmed skill counts as theirs, and only
    then is it written to their answers (profile/qa_bank.md) for applications and resumes. None, or why not."""
    if skill not in skills():
        return "That skill isn't on the list."
    now = A.now().isoformat(timespec="seconds")
    if action == "studied":
        A.save_state(update=lambda s: s.__setitem__("study_done", {**(s.get("study_done") or {}), skill: now[:10]}))
    elif action == "undo":
        A.save_state(update=lambda s: s.__setitem__("study_done", {k: v for k, v in (s.get("study_done") or {}).items() if k != skill}))
    elif action == "confirm":
        where = re.sub(r"\s+", " ", where).strip()[:200]
        if len(where) < 3:
            return "Say where you used it (a job, a project or a course with a project) before it counts."
        A.save_state(update=lambda s: s.__setitem__("skills_confirmed", {**(s.get("skills_confirmed") or {}), skill: {"where": where, "at": now}}))
        _qa_row(skill, where, now[:10])
    return None


def _qa_row(skill, where, day):
    """A row in the owner's answer bank, which the crew reads: their own words, marked as from the app."""
    path = os.path.join(A.WS, "profile", "qa_bank.md")
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        text = ""
    head = "\n## Skills you confirmed in the app\n\n| Skill | Where you used it | Source |\n|---|---|---|\n"
    clean = lambda v: v.replace("|", "/").replace("\n", " ")  # noqa: E731  one table cell
    row = f"| {clean(skill)} | {clean(where)} | you in the app, {day} |\n"
    text = "\n".join(ln for ln in text.split("\n") if not ln.startswith(f"| {clean(skill)} |") or "you in the app" not in ln)
    if head.strip() not in text:
        text = text.rstrip("\n") + "\n" + head
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text.rstrip("\n") + "\n" + row)
    os.replace(path + ".tmp", path)


def summary(js):
    """What the posts state, with how many stated it; the rest is "not stated"."""
    fs = [facts(j["jd"], j["title"], j["location"]) for j in js]
    n = len(fs)
    count = lambda key: {k: sum(1 for f in fs if f[key] == k) for k in sorted({f[key] for f in fs if f[key]})}  # noqa: E731
    ys = sorted(f["years"] for f in fs if f["years"] is not None)
    pay = {}
    for f in fs:
        for cur, lo, hi, period in f["salary"]:
            x = pay.setdefault((cur, period), {"currency": cur, "period": period, "low": lo, "high": hi, "posts": 0})
            x["low"], x["high"], x["posts"] = min(x["low"], lo), max(x["high"], hi), x["posts"] + 1
    return {"posts": n,
            "years": {"stated": len(ys), "min": ys[0], "max": ys[-1], "median": statistics.median(ys)} if ys else {"stated": 0},
            "level": {"stated": sum(1 for f in fs if f["level"]), "by": count("level")},
            "mode": {"stated": sum(1 for f in fs if f["mode"]), "by": count("mode")},
            "salary": {"stated": sum(1 for f in fs if f["salary"]), "ranges": sorted(pay.values(), key=lambda x: -x["posts"])},
            "langs": {"stated": sum(1 for f in fs if f["langs"]), "by": _tally(f["langs"] for f in fs)},
            "certs": {"stated": sum(1 for f in fs if f["certs"]), "by": _tally(f["certs"] for f in fs)}}


def _tally(lists):
    out = {}
    for xs in lists:
        for x in xs:
            out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def text(r, name):
    """The report as an email."""
    lines = [f"What {name} job market asks for, from {r['jobs']} job{'' if r['jobs'] == 1 else 's'} in the last {DAYS} days "
             f"(each counted once):", ""]
    for x in r["skills"][:10]:
        t = "" if x["trend"] is None else f", {'+' if x['trend'] >= 0 else ''}{x['trend']} points against the {DAYS} days before"
        lines.append(f"- {x['skill']}: {x['n']} job{'' if x['n'] == 1 else 's'} ({x['share']}%), {x['required']} as required{t}. "
                     + {"yes": "On the resume.", "confirmed": "Confirmed.", "no": "Not on the resume."}[x["have"]])
    if r["gaps"]:
        lines += ["", "Gaps, most wanted first:"] + [f"- {x['skill']}: {x['n']} jobs, for example {', '.join(x['examples'][:2])}" for x in r["gaps"][:5]]
    f = r["facts"]
    if f["years"]["stated"]:
        lines += ["", f"Experience asked: {f['years']['min']} to {f['years']['max']} years ({f['years']['stated']} of {f['posts']} posts said)."]
    for s in f["salary"]["ranges"][:3]:
        lines.append(f"Salary seen: {s['currency']} {s['low']:,.0f} to {s['high']:,.0f}" + ("" if s["period"] == "not stated" else f" a {s['period']}")
                     + f" ({s['posts']} post{'' if s['posts'] == 1 else 's'}).")
    if r["official"]["facts"]:
        lines += ["", "What the official sources say:"] + [
            f"- {x['fact']} In its words: \"{x['quote']}\" (\"{x['title']}\", {x['url']}, " + (f"dated {x['date']}" if x["date"] else "date not stated")
            + (", older" if x["older"] else "") + f", read {x['read']})" + (" Sources differ on this." if x["differs"] else "")
            for x in r["official"]["facts"][:6]]
    return "\n".join(lines)


def _snap(r):
    return json.dumps([[x["skill"], x["share"], x["have"]] for x in r["skills"][:10]] + [[g["skill"] for g in r["gaps"][:5]]])


def weekly():
    """Once a week, the report by email if it changed: to the owner; to a friend only if the owner switched it on for them
    and they want summaries."""
    from . import mailbox as MB, people
    s = A.state()
    try:
        if A.now() - dt.datetime.fromisoformat(s.get("market_at") or "") < dt.timedelta(days=7):
            return
    except ValueError:
        pass
    A.save_state(market_at=A.now().isoformat(timespec="seconds"))
    owner = MB.status().get("owner")
    r = report("owner")
    if owner and r["jobs"] and _snap(r) != s.get("market_snap"):
        MB.send(owner, "ApplyCrew: your market report", text(r, "your") + f"\n\nThe full report: {MB.APP_URL}/market", "alert")
        A.save_state(market_snap=_snap(r))
    for p in people.everyone():
        if p.get("state") != "active" or not p.get("market") or not p.get("summary"):
            continue
        r = report(p["id"])
        if r["jobs"] and _snap(r) != p.get("market_snap"):
            with people._lock:
                q = people.get(p["id"])
                people._mail(q, "your market report", text(r, "your") + "\n\nIf you've used a skill listed as a gap, reply \"used <skill>: where\", "
                             "and it's added to your confirmed skills.")
                q["market_snap"] = _snap(r)
                people.save(q)
