"""ApplyCrew control panel: connect an agent, start setup, watch the dashboard, set the schedule."""
import asyncio
import base64
import datetime as dt
import json
import logging
import hashlib
import os
import re
import subprocess
import sys
import secrets
import threading
import time
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException

from starlette.background import BackgroundTask

from . import agents as A, backup as BK, docx_export as DX, init, tasks as TK, xlsx_export as XL
from .md import md

HERE = os.path.dirname(__file__)
PASSWORD = os.environ.get("APP_PASSWORD", "")
# The ports this computer uses to reach the terminals and the browser (change them in .env if one is taken)
TERMINAL_PORT, SIGNIN_PORT, SETUP_PORT, BROWSER_PORT = (os.environ.get(n) or d for n, d in (
    ("TERMINAL_PORT", "7681"), ("SIGNIN_PORT", "7682"), ("SETUP_PORT", "7683"), ("BROWSER_PORT", "6080")))


async def scheduler():
    while True:
        await asyncio.sleep(30)
        try:
            kind = A.due()
            if kind:
                A.start(kind, A.scheduled_agent())  # another tested agent stands in while the chosen one waits for its limit
        except Exception:  # one bad file or setting must not end automatic rounds until a restart
            logging.getLogger("applycrew").exception("scheduler")


@asynccontextmanager
async def lifespan(_):
    os.makedirs(A.DATA, exist_ok=True)
    if A.state().get("running"):  # a restart interrupted it
        A.save_state(running=None, last_msg="The last run was interrupted by a restart.")
    TK.interrupted()
    task = asyncio.create_task(scheduler())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
T = Jinja2Templates(directory=os.path.join(HERE, "templates"))
T.env.filters["blocks"] = TK.blocks
T.env.filters["md"] = md
T.env.filters["tick"] = TK.tick_key
T.env.filters["stage"] = lambda v: A.STAGES[A.PREP_STAGES.get((v or "").lower(), "interview")]  # a prep pack's stage, as the stages list names it
T.env.filters["when"] = lambda v: when(v)
CHANNELS = {"linkedin-easy-apply": "LinkedIn Easy Apply", "company-site": "Company site", "company-portal": "Company portal"}
T.env.filters["channel"] = lambda v: CHANNELS.get(v or "", (v or "").replace("-", " ").capitalize())
STATES = {"applied": "No reply yet", "recruiter_reply": "Recruiter reply", "bounced": "Not delivered"}
T.env.filters["state"] = lambda v: STATES.get(v or "", (v or "").replace("_", " ").capitalize())
T.env.filters["mins"] = lambda n: "within a minute" if n < 1 else f"in {n} min" if n < 60 else f"in {n // 60} h" + (f" {n % 60} min" if n % 60 else "")
T.env.filters["safe_url"] = lambda u: u if isinstance(u, str) and re.match(r"(?i)^https?://", u) else ""


@app.middleware("http")
async def guard(request: Request, call_next):
    if PASSWORD and not request.url.path.startswith(("/static", "/health")):
        h, ok = request.headers.get("authorization", ""), False
        if h.startswith("Basic "):
            try:
                ok = secrets.compare_digest(base64.b64decode(h[6:]).split(b":", 1)[1], PASSWORD.encode())  # any language
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="ApplyCrew", charset="UTF-8"'})
    if request.method == "POST":  # refuse form posts sent from other websites
        origin = request.headers.get("origin") or request.headers.get("referer") or ""
        if origin and urllib.parse.urlparse(origin).netloc != request.headers.get("host", ""):
            return Response("Cross-site request refused.", status_code=403)
    return await call_next(request)


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    """A friendly page instead of a bare 500; the details go to the container log (docker compose logs)."""
    import traceback
    logging.getLogger("applycrew").error("Unexpected error on %s\n%s", request.url.path, "".join(traceback.format_exception(exc)))
    return oops(500, "Something went wrong", "This page hit an unexpected error. Your data is safe. Try again, or go back to the "
                '<a href="/">start page</a>. The details are in the container log (<code>docker compose logs</code>).')


@app.exception_handler(HTTPException)
async def missing(request: Request, exc: HTTPException):
    if exc.status_code == 404 and not request.url.path.startswith(("/api", "/static")):
        return oops(404, "There's no page here", 'Go back to the <a href="/">start page</a>.')
    return await http_exception_handler(request, exc)


def when(v):
    """Dates as people say them: Today, Yesterday, Tomorrow, 3 Dec, 3 Dec 2025 (plus the time when there is one).
    A time with a zone ("...Z", "...+02:00") is shown in the owner's time zone; one without is shown as written."""
    v = str(v or "").strip()
    try:
        d = dt.date.fromisoformat(v[:10])
    except ValueError:
        return v
    tz = A.owner_tz()
    today = dt.datetime.now(tz).date()
    hm = re.match(r".{10}[T ](\d\d:\d\d)", v)
    hm = hm.group(1) if hm and not re.search(r"T00:00(:00)?Z$", v) else ""  # midnight UTC is a day without a time (LinkedIn)
    if hm and re.search(r"(Z|[+-]\d\d:?\d\d)$", v):
        try:
            t = dt.datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(tz)
            d, hm = t.date(), f"{t:%H:%M}"
        except ValueError:
            pass
    day = {0: "Today", 1: "Yesterday", -1: "Tomorrow"}.get((today - d).days) or f"{d.day} {d:%b}" + ("" if d.year == today.year else f" {d.year}")
    return day + (f", {hm}" if hm else "")


@app.post("/api/tz")
def set_tz(tz: str = Form(...)):
    """The browser says which time zone the owner is in, so times show in theirs and not the container's."""
    from zoneinfo import ZoneInfo
    try:
        ZoneInfo(tz)
    except Exception:
        return JSONResponse({"ok": False}, status_code=400)
    A.save_state(tz=tz)
    return {"ok": True, "tz": tz}


def oops(code, title, body):
    return HTMLResponse(status_code=code, content=(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{title} · ApplyCrew</title><link rel="stylesheet" href="/static/app.css"></head><body>'
        f'<main class="wrap stack" style="padding-top:64px;max-width:640px"><h1>{title}</h1><p class="body">{body}</p></main></body></html>'))


def _edition():
    """Which copy this is (edition.json next to the app in the image, or at the repository root): its name, version, where
    feedback goes and where the note saying the newest version is."""
    out = {"name": "", "version": "", "feedback": "", "updates": "", "download": ""}
    for p in (os.path.join(HERE, "..", "edition.json"), os.path.join(HERE, "..", "..", "edition.json")):
        try:
            with open(p, encoding="utf-8") as f:
                return {**out, **{k: str(v) for k, v in json.load(f).items() if k in out}}
        except (OSError, ValueError, AttributeError):
            pass
    return out


EDITION = _edition()
T.env.globals["asset_v"] = (EDITION.get("version") or "0") + "-" + hashlib.md5(b"".join(  # in style and script links: any change loads fresh copies
    open(os.path.join(HERE, "static", n), "rb").read() for n in sorted(os.listdir(os.path.join(HERE, "static"))) if n.endswith((".css", ".js")))).hexdigest()[:8]
# A line for the footer, a different one each day. Our own words, so nobody is misquoted.
QUOTES = ("Every application is one step closer.", "Small steps every day add up to big changes.",
          "Your next chapter is being written today.", "A no today makes room for the right yes.",
          "Keep going: the right door is still ahead.", "Progress, not perfection.", "You only need one yes.",
          "Do the work, then trust the process.", "Your skills are worth the wait.", "Be proud of how far you've come.")
_latest = {"at": 0.0, "version": ""}


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def _fetch_latest(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            d = json.loads(r.read(200_000))  # an update note {"version": "1.2"}, or GitHub's latest release {"tag_name": "v1.2"}
            v = str(d.get("version") or d.get("tag_name") or "").removeprefix("v")
        if re.fullmatch(r"\d+(\.\d+){0,3}", v):
            _latest["version"] = v
    except Exception:
        _latest["at"] = time.time() - 11 * 3600  # offline or a typo: try again in an hour


def newer_version():
    """A newer version than this one, or "". The note is read twice a day at most, in the background, so no page waits."""
    url = EDITION["updates"]
    if not url.startswith("https://"):
        return ""
    if time.time() - _latest["at"] > 12 * 3600:
        _latest["at"] = time.time()
        threading.Thread(target=_fetch_latest, args=(url,), daemon=True).start()
    return _latest["version"] if _ver(_latest["version"]) > _ver(EDITION["version"]) else ""


def feedback_link(request, s):
    """An email to the person who looks after this copy, with what helps them fix things already filled in.
    Nothing is sent by the app: the person's own email program opens, and they see every line before sending."""
    if "@" not in EDITION["feedback"]:
        return ""
    agent = A.AGENTS.get(s.get("agent") or "", {}).get("label", "not chosen")
    lines = [f"Version: {EDITION['name']} {EDITION['version']}", f"Page: {request.url.path}", f"Agent: {agent}"]
    if s.get("last_ok") is False and s.get("last_msg"):
        lines.append("Last problem: " + str(s["last_msg"])[:300])
    body = "Write your message here:\n\n\n\n---\nTo help fix it (delete any line you'd rather not send):\n" + "\n".join(lines)
    return "mailto:" + EDITION["feedback"] + "?" + urllib.parse.urlencode(
        {"subject": f"{EDITION['name']} feedback", "body": body}, quote_via=urllib.parse.quote)


def page(request, tpl, **ctx):
    s = {**A.state(), "agent": A.current_agent()}
    ctx.update(request=request, nav=tpl, s=s, wait=A.limit_wait(), stand_in=A.scheduled_agent() if A.limit_wait() else None, agents=A.AGENTS, setup_done=A.setup_complete(), agent_ok=A.signed_in(s["agent"]),
               writer_ok=A.signed_in(A.writing_agent()), next_due=A.next_due(), edition=EDITION, newer=newer_version(), owner_tz=str(A.owner_tz()), quote=QUOTES[dt.date.today().toordinal() % len(QUOTES)],
               feedback_url=feedback_link(request, s), terminal_url=service(request, TERMINAL_PORT),
               browser_url=service(request, BROWSER_PORT) + "/?show_control_bar=1&resize=remote")
    return T.TemplateResponse(request, f"{tpl}.html", ctx)


def service(request, port):
    host = request.url.hostname or "localhost"
    return f"http://{f'[{host}]' if ':' in host else host}:{port}"


def back(url):
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- home: connect, upload, start
@app.get("/", response_class=HTMLResponse)
def home(request: Request, msg: str = "", f: str = "all"):
    """Before setup: the four steps. After it: Today, what needs you first, then how the search is going and every application."""
    status = {k: A.signed_in(k) for k in A.AGENTS}
    own = own_chrome_on()
    acc = {} if own else A.accounts()
    cvs = cv_files()
    steps = dict(status=status, any_signed=any(status.values()), cvs=cvs, own=own, sites_in=bool(acc.get("gmail") or acc.get("linkedin")),
                 photos=photo_files(), msg=msg, photo_v=photo_version())
    if not A.setup_complete() and not A.applications():  # a first visit; someone starting setup over keeps Today
        return page(request, "home", **steps)
    o = overview(f)
    agent = A.current_agent()
    needs = []  # what only the owner can do, most urgent first: (text, link, link text)
    if not status.get(agent) or (A.state().get("checks") or {}).get(agent, {}).get("ok") is False:
        needs.append(("Your AI agent isn't working, so no round or inbox check can run.", "/settings#agents", "Fix it"))
    ends = A.state().get(f"signin_ends_{agent}")
    if ends:
        needs.append((f"Your AI agent's sign-in ends on {dt.date.fromisoformat(ends):%-d %b}. Sign in again before then, or rounds and inbox checks stop.", "/settings#agents", "Sign in"))
    if acc.get("gmail") is False:
        needs.append(("Gmail is signed out in the crew's browser, so inbox checks can't read your email.", "/accounts", "Sign in"))
    if not cvs:
        needs.append(("No CV uploaded, so the crew has nothing to apply with.", "#steps", "Upload one"))
    for w in o["waiting"][:3]:
        needs.append((f"{w['job']}: {w['reason']}", "/waiting", "Finish it"))
    if len(o["waiting"]) > 3:
        needs.append((f"{len(o['waiting']) - 3} more jobs only you can finish.", "/waiting", "See all"))
    for a in o["invited"]:
        if a["rounds"] and a["rounds"][-1]["result"] == "waiting":
            needs.append((f"How did {a['company']}'s {a['rounds'][-1]['label']} go?",
                          f"/replies?sel={a['replies'][0]['i']}#detail" if a.get("replies") else "/replies", "Change the status"))
    todo, unjudged = [], 0  # replies the inbox check judged to need the owner, one line each, newest first
    month = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)).strftime("%Y-%m-%d")
    for j in A.reply_jobs(A.replies()):
        if j["done"] or j["outcome"] not in POSITIVE + ("other",):
            continue
        if j["act"] and j["act"]["action"] not in ("none", "prepare"):  # booked interviews have their own line above
            todo.append((j["act"]["note"] or f"{j['company'] or 'A recruiter'} is waiting on you.",
                         f"/replies?sel={j['replies'][0]['i']}#detail", ACT_BUTTON.get(j["act"]["action"], "Open")))
        elif not j["act"] and j["outcome"] == "recruiter_reply" and (j["replies"][0]["date"] or "") >= month:
            unjudged += 1
    needs += todo[:4]
    if len(todo) > 4:
        needs.append((f"{len(todo) - 4} more messages need you.", "/replies", "See all"))
    if unjudged:
        needs.append((f"{unjudged} recruiter message{'' if unjudged == 1 else 's'} not checked yet: the next inbox check works out "
                      "whether you need to answer.", "/replies", "Open"))
    reps = A.replies()
    A.match_replies(A.applications(), reps)
    skills = TK.market_skills()
    shown = {A.company_key(a["company"]) for a in o["invited"]}  # already under Your interviews, with their stages
    good = past_asked([r for r in reps if r.get("outcome") in POSITIVE and r.get("outcome") != "recruiter_reply"  # recruiters: counted in what needs you
                       and not r.get("closed") and A.company_key(r.get("company") or "") not in shown][:3])
    return page(request, "dashboard", **o, needs=needs, good=good, market=skills, steps_fix=not cvs or not status.get(agent) or not A.setup_complete(), **steps)


@app.get("/dashboard")
def dashboard(f: str = "all"):
    """The dashboard is part of Today now."""
    return back("/" + (f"?f={urllib.parse.quote(f)}#apps" if f != "all" else ""))


PERSON = ("recruiter_reply", "interview", "assessment", "offer", "rejected", "on_hold")  # a person answered, not a robot's receipt


def performance(apps):
    """How far applications get, overall and per channel: a reply from a person, an interview or test, an offer.
    An application counts as interviewed if any of its replies ever invited the owner, even if a rejection came later."""
    def stats(group):
        outs = [{r.get("outcome") for r in a["replies"]} | {a["state"]} for a in group]
        n = len(group)
        return {"sent": n, "confirmed": sum(1 for o in outs if o - {"applied", "bounced"}),
                "replied": sum(1 for o in outs if o & set(PERSON)), "interviews": sum(1 for o in outs if o & {"interview", "assessment", "offer"}),
                "offers": sum(1 for o in outs if "offer" in o), "rejected": sum(1 for o in outs if "rejected" in o),
                "silent": sum(1 for o in outs if not o - {"applied", "received"})}
    by = {}
    for a in apps:
        by.setdefault(a.get("channel") or "", []).append(a)
    channels = sorted(({"channel": k} | stats(v) for k, v in by.items()), key=lambda c: (-c["sent"], c["channel"]))
    for c in channels:
        c["rate"] = round(c["replied"] / c["sent"] * 100) if c["sent"] else 0
    return {"all": stats(apps), "channels": channels}


def overview(f="all"):
    """How the search is going: every application, the last 14 days, interviews with their stages, counts per state."""
    apps, reps, wait = A.applications(), A.replies(), A.waiting()
    A.match_replies(apps, reps)
    shown = [a for a in apps if f == "all" or a["state"] == f]
    today = dt.datetime.now(A.owner_tz()).date()
    per = {}
    for a in apps:
        per[(a.get("date") or "")[:10]] = per.get((a.get("date") or "")[:10], 0) + 1
    bars = [((today - dt.timedelta(days=13 - i)).strftime("%d"), per.get((today - dt.timedelta(days=13 - i)).isoformat(), 0)) for i in range(14)]
    week = sum(n for d, n in per.items() if d >= (today - dt.timedelta(days=6)).isoformat())
    packs, studied = A.preps(), {j["slug"] for j in TK.jobs()}
    invited = [a | {"rounds": A.pipeline(a["company"], a["title"], a["replies"], packs, apps),
                    "href": f"/study/{TK.slug(a['company'], a['title'])}" if TK.slug(a["company"], a["title"]) in studied else f"/application/{a['i']}"}
               for a in apps if a["state"] in ("interview", "assessment", "offer")]
    counts = {}
    for a in apps:
        counts[a["state"]] = counts.get(a["state"], 0) + 1
    heard = sum(n for k, n in counts.items() if k not in ("applied", "received", "bounced"))
    recruiters = sum(1 for j in A.reply_jobs(reps) if j["outcome"] == "recruiter_reply" and not j["done"])  # per job, as Replies counts
    waiting = [w for w in wait if w["state"] == "WAITING"]
    return dict(perf=performance(apps), apps=shown, total=len(apps), week=week, heard=heard, invited=invited, counts=counts, recruiters=recruiters,
                waiting=waiting, waiting_n=len(waiting), bars=bars, bar_max=max([n for _, n in bars] + [1]), f=f)


def cv_files():
    return [n for n in A.files("cv") if n.lower().endswith(".pdf")]


def photo_files():
    return [n for n in A.files("profile") if n in ("photo.jpg", "photo.png")]


def photo_version():
    """Changes whenever the photo does, so a replaced photo never shows the old one from the browser's cache."""
    try:
        return int(max(os.path.getmtime(os.path.join(A.WS, "profile", n)) for n in photo_files()))
    except ValueError:
        return 0


def refresh_cv_text(name):
    """The agent reads the text copy of a CV, so it must never outlive or lag behind the PDF."""
    txt = os.path.join(A.WS, "profile", "cv_text", os.path.splitext(name)[0] + ".txt")
    if os.path.lexists(txt):  # a dangling link too
        os.remove(txt)
    if os.path.exists(os.path.join(A.WS, "cv", name)):
        script = os.path.join(init.TEMPLATE, "scripts", "extract_pdf_text.py")  # the image's copy: agents can't edit it
        try:  # if this fails the agent extracts the text itself, as in setup
            subprocess.run([sys.executable, "-I", script, "cv", "profile/cv_text"], cwd=A.WS,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass


@app.post("/remove")
def remove(kind: str = Form(...), name: str = Form(...)):
    folder, allowed = ("profile", photo_files()) if kind == "photo" else ("cv", cv_files())
    if name not in allowed:  # only a file that is listed: no paths from the form
        return back("/?msg=" + urllib.parse.quote("That file isn't there any more.") + "#steps")
    os.remove(os.path.join(A.WS, folder, name))
    if folder == "cv":
        refresh_cv_text(name)
    return back("/?msg=" + urllib.parse.quote(f"Removed {name}.") + "#steps")


@app.get("/signin/{agent}", response_class=HTMLResponse)
def signin(request: Request, agent: str):
    if agent not in A.AGENTS:
        return back("/")
    if A.signed_in(agent):
        return back("/?msg=" + urllib.parse.quote(f"Signed in to {A.AGENTS[agent]['label']}.") + "#steps")
    return page(request, "signin", agent=agent, a=A.AGENTS[agent], signin_url=f"{service(request, SIGNIN_PORT)}/?arg={agent}")


@app.post("/agents/{agent}/signout")
def signout(agent: str):
    """Forget the saved sign-in, so the owner can sign in again (expired token, other account)."""
    if agent not in A.AGENTS:
        return back("/")
    for rel in A.AGENTS[agent]["creds"]:
        try:
            os.remove(os.path.join(A.HOME, rel))
        except FileNotFoundError:
            pass
    A.save_state(update=lambda s: s.get("checks", {}).pop(agent, None))
    return back(f"/signin/{agent}")


@app.get("/api/signed-in/{agent}")
def signed_in(agent: str):
    return {"ok": agent in A.AGENTS and A.signed_in(agent)}


@app.get("/accounts", response_class=HTMLResponse)
def accounts(request: Request, msg: str = "", err: str = ""):
    own = own_chrome_on()
    return page(request, "accounts", sites=A.sites(), state={} if own else A.accounts(), msg=msg, err=err, own=own,
                own_ready=own and A.own_chrome_ready())


def own_chrome_on():
    return A.state().get("browser") == "own"


@app.post("/accounts/add")
def board_add(label: str = Form(""), url: str = Form("")):
    problem = A.add_board(label, url)
    return back("/accounts?" + urllib.parse.urlencode({"err": problem} if problem else {"msg": f"Added {' '.join(label.split())}."}))


@app.post("/accounts/remove/{site}")
def board_remove(site: str):
    A.remove_board(site)
    return back("/accounts?msg=" + urllib.parse.quote("Job board removed."))


@app.get("/api/own-chrome")
def own_chrome():
    return {"ok": A.own_chrome_ready()}


@app.get("/accounts/signin/{site}", response_class=HTMLResponse)
def account_signin(request: Request, site: str):
    s = A.sites().get(site)
    if not s:
        return back("/accounts")
    A.open_in_browser(s["url"])
    already = A.accounts().get(site) is True  # don't bounce straight back someone who came to use the site
    return page(request, "account_signin", key=site, site=s, already=already, auto=bool(s["check"]) and not already)


@app.post("/accounts/mark/{site}")
def account_mark(site: str):
    """For sites that can't be checked automatically, remember that the owner signed in."""
    found = A.sites().get(site)
    if not found or found["check"]:
        return back("/accounts")
    A.save_state(update=lambda s: s.setdefault("manual", {}).__setitem__(site, True))
    return back("/accounts?msg=" + urllib.parse.quote(f"Noted: you signed in to {found['label']}."))


@app.get("/api/browser")
def browser_state():
    return A.browser_up()


@app.get("/api/account/{site}")
def account_state(site: str):
    return {"ok": A.accounts().get(site) is True}


@app.post("/browser/type")
def browser_type(text: str = Form(""), enter: str = Form("")):
    return {"ok": A.type_text(text, enter=bool(enter))}


@app.post("/upload")
async def upload(file: UploadFile = File(...), kind: str = Form("cv"), replace: str = Form("")):
    raw = await file.read(15_000_001)  # never read more than the largest file we accept
    name = os.path.basename(file.filename or "")
    if kind == "photo":
        ext = os.path.splitext(name)[1].lower()
        real = raw.startswith(b"\xff\xd8\xff") if ext in (".jpg", ".jpeg") else raw.startswith(b"\x89PNG\r\n\x1a\n")
        if ext not in (".jpg", ".jpeg", ".png") or not real or len(raw) > 8_000_000:
            return back("/?msg=" + urllib.parse.quote("Photos must be JPG or PNG under 8 MB.") + "#steps")
        dest = os.path.join(A.WS, "profile", "photo" + (".jpg" if ext == ".jpeg" else ext))
    else:
        if not raw.startswith(b"%PDF") or len(raw) > 15_000_000:
            return back("/?msg=" + urllib.parse.quote("CVs must be PDF files under 15 MB.") + "#steps")
        stem = name[:-4] if name.lower().endswith(".pdf") else name
        stem = re.sub(r"[^\w .()-]", "_", stem).strip(" .")[:60] or "cv"  # \w keeps Arabic and other letters
        dest = os.path.join(A.WS, "cv", stem + ".pdf")
        if replace in cv_files():  # keep the old name: the owner's settings refer to CVs by file name
            dest = os.path.join(A.WS, "cv", replace)
    A.safe_write(dest, raw)
    saved = os.path.basename(dest)
    if kind == "photo":
        for other in photo_files():
            if other != saved:  # one photo only: a new PNG replaces an old JPG
                os.remove(os.path.join(A.WS, "profile", other))
    else:
        await asyncio.to_thread(refresh_cv_text, saved)
    return back("/?msg=" + urllib.parse.quote(f"Saved {saved}.") + "#steps")


# ---------------------------------------------------------------- dashboard pages
POSITIVE = ("interview", "assessment", "offer", "recruiter_reply")
ACT_BUTTON = {"reply": "Answer", "call": "Call back", "schedule": "Pick a time", "send": "Send it"}


def past_interviews():
    """Companies whose interview date (from its prep pack) has passed, with that date."""
    return {A.company_key(p["company"]): p["deadline"] for p in A.preps() if p["status"] == "past"}


def past_asked(rows):
    """Good news whose interview has already happened says so, so the owner records how it went."""
    past = past_interviews()
    return [r | {"was": past.get(A.company_key(r["company"]), "")} if r.get("outcome") in ("interview", "assessment") else r for r in rows]


@app.get("/application/{i}", response_class=HTMLResponse)
def application(request: Request, i: int):
    a = next((x for x in A.match_replies(A.applications(), A.replies()) if x["i"] == i), None)  # same rule as the dashboard
    if not a:
        return back("/")
    return page(request, "application", a=a, report=A.read_report(a.get("report", "")), reps=a["replies"])


@app.post("/mark")
def mark(company: str = Form(""), role: str = Form(""), outcome: str = Form(...), note: str = Form(""), thread: str = Form(""),
         stage: str = Form(""), when: str = Form(""), tz: str = Form(""), to: str = Form("/replies")):
    A.mark(company, role, outcome, note, thread, stage, when, tz)
    return back(to if re.fullmatch(r"/[\w/?=&#.-]*", to) and not to.startswith("//") else "/replies")


@app.get("/replies", response_class=HTMLResponse)
def replies(request: Request, sel: int = -1):
    """Rows are split into what needs the owner, decisions, and automatic confirmations. Rejections and jobs the owner
    marked done are cleared from the list until a newer email comes; a link to one still opens it."""
    rows = A.replies()
    jobs = A.reply_jobs(rows)
    groups, cleared = {"needs": [], "fyi": [], "decisions": [], "received": []}, 0
    for j in jobs:
        j["cleared"] = j["outcome"] in ("rejected", "on_hold") or j["done"]
        if j["cleared"]:
            cleared += 1
            continue
        if j["outcome"] in POSITIVE + ("other",):  # the inbox check said nothing is needed: kept, out of the way
            groups["fyi" if j["act"] and j["act"]["action"] == "none" else "needs"].append(j)
        else:
            groups["decisions" if j["outcome"] == "bounced" else "received"].append(j)
    cur = next((j for j in jobs if any(r["i"] == sel for r in j["replies"])), None)
    cur = cur or next(iter(groups["needs"] + groups["fyi"] + groups["decisions"] + groups["received"]), None)
    if cur and cur["outcome"] in ("interview", "assessment", "offer", "rejected", "on_hold"):
        cur["rounds"] = A.pipeline(cur["company"], cur["role"], cur["replies"], A.preps(), A.applications())
    return page(request, "replies", groups=groups, cur=cur, total=len(rows), cleared=cleared)


@app.post("/replies/clear")
def replies_clear(sel: int = Form(...)):
    job = next((j for j in A.reply_jobs(A.replies()) if any(r["i"] == sel for r in j["replies"])), None)
    if job:
        A.clear_reply(job["replies"][0])
    return back("/replies")


@app.get("/waiting", response_class=HTMLResponse)
def waiting(request: Request):
    rows = A.waiting()  # finished and skipped rows are cleared from the page; the file keeps them for the crew
    return page(request, "waiting", rows=[w for w in rows if w["state"] in ("WAITING", "QUEUED")],
                cleared=sum(1 for w in rows if w["state"] in ("DONE", "SKIPPED")))


@app.post("/waiting/resolve")
def waiting_resolve(date: str = Form(...), job: str = Form(...), state: str = Form(...)):
    A.resolve_waiting(date, job, state)
    return back("/waiting")


@app.get("/prep", response_class=HTMLResponse)
def prep(request: Request, slug: str = ""):
    """A prep pack lives on its job's page under Interviews; this page only shows packs that match no job there."""
    rows = A.preps()
    p = next((x for x in rows if x["slug"] == slug), rows[0] if rows else None)
    if p:
        apps = A.applications()
        j = next((j for j in TK.jobs() if A.pack_fits(p, j["company"], j["role"], apps)), None)
        if j:
            return back(f"/study/{j['slug']}?show={urllib.parse.quote(p['slug'])}")
    return page(request, "prep", rows=rows, p=p, ticks=TK.ticks("prep", p["slug"]) if p else {})


def job_rounds(j, reps, apps, packs):
    """A job's interview rounds: its application's replies (or, with no application, its company's), and its prep packs.
    apps must have been through A.match_replies."""
    key = lambda co, role: (" ".join(co.lower().split()), " ".join((role or "").lower().split()))
    a = next((a for a in apps if key(a["company"], a["title"]) == key(j["company"], j["role"])), None)
    jr = a["replies"] if a else [r for r in reps if A.company_key(r["company"]) == A.company_key(j["company"])]
    return A.pipeline(j["company"], j["role"], jr, packs, apps)


@app.get("/prep/{slug}/export.docx")
def prep_word(slug: str):
    p = next((x for x in A.preps() if x["slug"] == slug), None)
    if not p:
        return back("/prep")
    return word(DX.prep_docx(p, TK.ticks("prep", slug), owner_name()), f"Interview-prep-{p['company']}-{p['role']}")


@app.post("/progress/{kind}/{slug}")
def progress_tick(kind: str, slug: str, key: str = Form(...), done: str = Form("")):
    """A tick on a question page or a prep pack: saved here, so it follows the owner to any browser and into Word."""
    known = TK.job(slug) if kind == "questions" else any(x["slug"] == slug for x in A.preps()) if kind in ("prep", "stage") else \
        (slug == "cv" and TK.review() is not None) if kind == "review" else None
    if not known:
        return JSONResponse({"ok": False}, status_code=404)
    TK.set_tick(kind, slug, key, bool(done))
    return {"ok": True}


# ---------------------------------------------------------------- guided setup
SETUP_PARTS = ["CVs and photo", "What to know first", "Questions about you", "Connect your tools", "Your dashboard",
               "First 3 applications together", "Going automatic", "First full round"]


@app.get("/setup", response_class=HTMLResponse)
def setup(request: Request):
    part, step, done = TK.setup_progress()
    s = A.state()
    agent = s.get("agent") if A.signed_in(s.get("agent", "")) else next((k for k in A.AGENTS if A.signed_in(k)), None)
    return page(request, "setup", parts=SETUP_PARTS, part=part, step=step, done=done, agent=agent,
                status={k: A.signed_in(k) for k in A.AGENTS}, cvs=A.files("cv"),
                own=own_chrome_on(), accounts={} if own_chrome_on() else A.accounts(),
                chat_url=f"{service(request, SETUP_PORT)}/?arg={agent}" if agent else "")


@app.post("/setup/reset")
def setup_reset():
    TK.reset_setup()
    return back("/setup")


@app.get("/api/setup")
def setup_state():
    part, step, done = TK.setup_progress()
    return {"part": part, "step": step, "done": done}


# ---------------------------------------------------------------- study: interview questions and learning plan
def one_per_role(jobs):
    """The same job pasted by hand and found in an application shows once: the one that has a result, else the pasted one."""
    best = {}
    for j in jobs:
        key = (" ".join(j["company"].lower().split()), " ".join((j["role"] or "").lower().split()))
        rank = (bool(j.get("ready")) or j.get("task", {}).get("status") == "running", j["kind"] == "pasted")
        if key not in best or rank > best[key][0]:
            best[key] = (rank, j)
    keep = {id(j) for _, j in best.values()}
    return [j for j in jobs if id(j) in keep]


def newest_first(jobs):
    """Pages show six jobs and fold the rest away: finished or running ones come first, then pasted ones."""
    return sorted(jobs, key=lambda j: 0 if j["ready"] or j["task"].get("status") == "running" else 1 if j["kind"] == "pasted" else 2)


@app.get("/study", response_class=HTMLResponse)
def study(request: Request, msg: str = ""):
    jobs = TK.jobs()
    for j in jobs:
        j["ready"] = TK.has_questions(j["slug"])
        j["task"] = TK.status("questions:" + j["slug"])
    key = lambda co, role: (" ".join(co.lower().split()), " ".join((role or "").lower().split()))
    states, reps = {}, A.replies()
    by_company = A.decisions(reps)  # pasted jobs and recruiter roles have no application: their company's latest answer
    apps, packs = A.match_replies(A.applications(), reps), A.preps()
    for a in apps:  # newest application first
        states.setdefault(key(a["company"], a["title"]), a["state"])
    groups = {"next": [], "open": [], "archive": []}
    for j in newest_first(one_per_role(jobs)):
        s = states.get(key(j["company"], j["role"])) or by_company.get(A.company_key(j["company"]), "")
        # only invited jobs, ones pasted by hand, and ones with an assessment already made: a bare application isn't worth practising for yet
        kept = j["kind"] == "pasted" or j["ready"] or j["task"].get("status") == "running"
        g = "next" if s in ("interview", "assessment", "offer") else "archive" if s in ("rejected", "bounced", "on_hold") else "open" if kept else ""
        if g in ("next", "archive"):
            j = j | {"rounds": job_rounds(j, reps, apps, packs)}
        if g:
            groups[g].append(j | {"state": s})
    loose = [p for p in packs if not any(A.pack_fits(p, j["company"], j["role"], apps) for j in jobs)]  # no job to hang them on
    return page(request, "study", jobs=groups["next"] + groups["open"], invited=len(groups["next"]), loose=loose, archive=groups["archive"], plan=TK.plan(), plan_task=TK.status("plan"), progress=TK.plan_progress(), msg=msg,
                review=TK.review(), review_task=TK.status("review"), coach=TK.coach(), coach_task=TK.status("coach"),
                answers=(TK.coach_answers().get("answers") or {}), cvs=A.files("cv"))


@app.post("/study/jd")
def study_jd(company: str = Form(...), role: str = Form(""), text: str = Form(...)):
    if not company.strip() or len(text.strip()) < 200:
        return back("/study?msg=" + urllib.parse.quote("Add the company, and paste the whole job description (at least a few paragraphs)."))
    k = TK.save_pasted_jd(company.strip(), role.strip(), text)
    j = TK.job(k)
    TK.start("questions:" + k, f"study/questions/{k}.json", TK.prompt_questions(j), timeout=3600)
    return back(f"/study/{k}")


def owner_name():
    """First line 'Name on applications: ...' of the profile, if setup has filled it."""
    try:
        with open(os.path.join(A.WS, "profile", "candidate_profile.md"), encoding="utf-8", errors="replace") as f:
            m = re.search(r"Name on applications:[ \t]*([^\n(]*)", f.read())  # a blank stays blank
        return m.group(1).strip()[:80] if m else ""
    except OSError:
        return ""


def word(data, name):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")[:100] or "applycrew"
    full = urllib.parse.quote(re.sub(r"[^\w.-]+", "-", name).strip("-")[:100] or "applycrew")  # keeps Arabic names
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename=\"{safe}.docx\"; filename*=UTF-8''{full}.docx"})


@app.get("/study/plan/export.docx")
def study_plan_word():
    plan = TK.plan()
    if not plan:
        return back("/study#plan")
    return word(DX.plan_docx(plan, TK.review(), TK.coach(), TK.coach_answers(), TK.plan_progress(), owner_name()), "Career-learning-plan")


@app.get("/study/plan/tracker.xlsx")
def study_plan_excel():
    plan = TK.plan()
    if not plan:
        return back("/study#plan")
    return Response(XL.plan_xlsx(plan, TK.review(), owner_name()),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="Learning-plan-tracker.xlsx"'})


@app.get("/study/{k}/export.docx")
def study_word(k: str):
    j, q = TK.job(k), TK.questions(k)
    if not (j and q and q["sections"]):
        return back(f"/study/{k}")
    return word(DX.questions_docx(q, j, owner_name(), TK.ticks("questions", k)), f"{j['company']}_{j['role']}_Interview_Guide")


@app.post("/study/coach")
def study_coach():
    ask = lambda: TK.start("coach", "study/coach.json", TK.prompt_coach_questions())
    if not TK.review():  # the coach starts from the resume review: review first, then the questions
        TK.start("review", "resume/review.json", TK.prompt_review(), then=ask)
    else:
        ask()
    return back("/study#plan")


@app.post("/study/coach/answers")
async def study_coach_answers(request: Request):
    form = await request.form()
    qs = (TK.coach() or {}).get("questions") or []
    answers = {}
    for x in qs:
        if isinstance(x, dict) and x.get("id"):
            v = str(form.get(f"a_{x['id']}") or "").strip() or str(form.get(f"o_{x['id']}") or "").strip()
            answers[x["id"]] = v[:600]
    TK.save_coach_answers(answers)
    return back("/study#plan")


@app.post("/study/{k}/generate")
def study_generate(k: str):
    j = TK.job(k)
    if j:
        TK.start("questions:" + k, f"study/questions/{k}.json", TK.prompt_questions(j), timeout=3600)
    return back(f"/study/{k}")


def job_packs(j, apps):
    """A job's prep packs, one per round, in date order."""
    return sorted((p for p in A.preps() if A.pack_fits(p, j["company"], j["role"], apps)), key=lambda p: p["deadline"] or "9")


@app.get("/study/{k}", response_class=HTMLResponse)
def study_job(request: Request, k: str, show: str = ""):
    """One job, one tab per round: that round's scope, its prep pack and a study guide written for it alone.
    show=all (or a job with no rounds) gives the study guide for the whole job description. Each keeps its own ticks."""
    j = TK.job(k)
    if not j:
        return back("/study")
    reps = A.replies()
    apps = A.match_replies(A.applications(), reps)
    packs = job_packs(j, apps)
    whole = TK.questions(k)
    pack = None if show == "all" else (next((p for p in packs if p["slug"] == show), None) or
                                       next((p for p in packs if p["status"] == "upcoming"), None) or (packs[-1] if packs else None))
    if pack:  # one round: its own guide, ticks, task and buttons
        guide = dict(q=TK.stage_guide(pack, j), task=TK.status("stage:" + pack["slug"]), ticks=TK.ticks("stage", pack["slug"]),
                     base=f"/study/{k}/stage/{pack['slug']}", tick_url=f"/progress/stage/{pack['slug']}")
    else:
        guide = dict(q=whole, task=TK.status("questions:" + k), ticks=TK.ticks("questions", k),
                     base=f"/study/{k}", tick_url=f"/progress/questions/{k}")
    return page(request, "questions", j=j, packs=packs, p=pack, whole=whole is not None, task_name=("stage:" + pack["slug"]) if pack else "questions:" + k,
                rounds=job_rounds(j, reps, apps, A.preps()), pticks=TK.ticks("prep", pack["slug"]) if pack else {}, **guide)


@app.post("/study/{k}/stage/{s}/generate")
def stage_generate(k: str, s: str):
    j = TK.job(k)
    p = next((p for p in job_packs(j, A.match_replies(A.applications(), A.replies())) if p["slug"] == s), None) if j else None
    if p:
        TK.start("stage:" + s, f"study/stages/{s}.json", TK.prompt_questions(j, p), timeout=3600)
    return back(f"/study/{k}?show={urllib.parse.quote(s)}")


@app.get("/study/{k}/stage/{s}/export.docx")
def stage_word(k: str, s: str):
    j = TK.job(k)
    p = next((p for p in A.preps() if p["slug"] == s), None)
    q = TK.stage_guide(p, j) if j and p else None
    if not (q and q["sections"]):
        return back(f"/study/{k}")
    label = A.STAGES[A.PREP_STAGES.get(p["stage"].lower(), "interview")]
    return word(DX.questions_docx(q, j, owner_name(), TK.ticks("stage", s)), f"{j['company']}_{j['role']}_{label}_Interview_Guide")


@app.post("/study/plan")
def study_plan(weeks: int = Form(12), hours: int = Form(10), focus: str = Form("")):
    TK.start("plan", "study/plan.json", TK.prompt_plan(max(1, min(weeks, 52)), max(1, min(hours, 40)), focus.strip()), timeout=3600)
    return back("/study#plan")


@app.post("/study/plan/progress")
def study_plan_progress(key: str = Form(...), done: str = Form("")):
    TK.set_plan_progress(key[:20], bool(done))
    return {"ok": True}


@app.get("/api/task/{name}")
def task_state(name: str):
    return TK.status(name)


# ---------------------------------------------------------------- resume: review and tailored versions
@app.get("/resume", response_class=HTMLResponse)
def resume(request: Request):
    jobs = TK.jobs()
    for j in jobs:
        j["ready"] = TK.tailored(j["slug"]) is not None
        j["task"] = TK.status("tailor:" + j["slug"])
    return page(request, "resume", cvs=A.files("cv"), review=TK.review(), review_task=TK.status("review"), ticks=TK.ticks("review", "cv"), jobs=newest_first(one_per_role(jobs)))


@app.post("/resume/review")
def resume_review():
    TK.start("review", "resume/review.json", TK.prompt_review())
    return back("/resume")


@app.post("/resume/{k}/tailor")
def resume_tailor(k: str):
    j = TK.job(k)
    if j:
        TK.start("tailor:" + k, f"resume/tailored/{k}.json", TK.prompt_tailor(j))
    return back(f"/resume/{k}")


@app.get("/resume/{k}", response_class=HTMLResponse)
def resume_job(request: Request, k: str):
    j = TK.job(k)
    if not j:
        return back("/resume")
    return page(request, "tailored", j=j, r=TK.tailored(k), task=TK.status("tailor:" + k))


@app.get("/resume/{k}/print", response_class=HTMLResponse)
def resume_print(request: Request, k: str):
    r = TK.tailored(k)
    if not r:
        return back(f"/resume/{k}")
    return T.TemplateResponse(request, "resume_print.html", {"request": request, "r": r})


@app.get("/photo/{name}")
def photo_file(name: str):
    """The profile photo, for the preview on Home. Only the one photo the upload accepted (checked as a real JPG or PNG)."""
    if name not in photo_files():
        return PlainTextResponse("not found", status_code=404)
    return FileResponse(os.path.join(A.WS, "profile", name), media_type="image/png" if name.endswith(".png") else "image/jpeg")


@app.get("/cv/{name}")
def cv_file(name: str):
    if name not in A.files("cv"):
        return PlainTextResponse("not found", status_code=404)
    return FileResponse(os.path.join(A.WS, "cv", name), media_type="application/pdf")


# ---------------------------------------------------------------- settings, runs, logs
@app.get("/settings", response_class=HTMLResponse)
def settings(request: Request, saved: int = 0, note: str = ""):
    own = own_chrome_on()
    return page(request, "settings", saved=saved, note=note[:300], status={k: A.signed_in(k) for k in A.AGENTS}, own=own,
                own_ready=own and A.own_chrome_ready(), phone=A.phone_status())


@app.get("/backup.zip")
def backup_download():
    try:
        path = BK.make()
    except ValueError as e:
        return back("/settings?note=" + urllib.parse.quote(str(e)) + "#backup")
    return FileResponse(path, media_type="application/zip", filename=f"applycrew-backup-{dt.date.today()}.zip",
                        background=BackgroundTask(os.remove, path))


@app.post("/backup/restore")
async def backup_restore(file: UploadFile = File(...)):
    msg = await asyncio.to_thread(BK.restore, file.file)
    return back("/settings?note=" + urllib.parse.quote(msg) + "#backup")


@app.get("/api/phone")
def phone_check():
    return A.phone_connector()


# ---------------------------------------------------------------- Assistant: ask about your own search
ASK_FILE = os.path.join("ask", "history.json")
_asking = threading.Lock()  # one answer at a time; held from the question until its answer is saved
SUGGESTIONS = ("What needs me today?", "How is my search going this week?", "Help me prepare for my next interview.",
               "Which of my CVs gets the most replies?")


def ask_history():
    try:
        with open(os.path.join(A.WS, ASK_FILE), encoding="utf-8") as f:
            h = json.load(f)
        return [m for m in h if isinstance(m, dict) and m.get("role") in ("you", "assistant")] if isinstance(h, list) else []
    except (OSError, ValueError):
        return []


def ask_save(h):
    path = os.path.join(A.WS, ASK_FILE)
    A.safe_write(path, json.dumps(h[-60:], ensure_ascii=False))


def _answer():
    try:
        h = ask_history()
        agent, model, by = A.ask_choice()
        if not agent:
            text = "Sign in to Claude Code or OpenAI Codex first (Setup, CVs and AI sign-in, on Today): the assistant uses one of them, and only reads your files."
        else:
            said = "\n".join(("Owner: " if m["role"] == "you" else "Assistant: ") + str(m.get("text", ""))[:3000] for m in h[-12:])
            text = A.ask(agent, A.ASK_BRIEF + "\n\nThe conversation so far (the last line is the new question):\n" + said, model=model)
        h = ask_history()
        h.append({"role": "assistant", "text": text[:20000], "at": A.now().isoformat(), "by": by})
        ask_save(h)
    except Exception:
        logging.getLogger("applycrew").exception("assistant")
    finally:
        _asking.release()


@app.get("/ask", response_class=HTMLResponse)
def ask_page(request: Request, msg: str = ""):
    agent, _, by = A.ask_choice()
    models = {k: (name, a is None or A.signed_in(a)) for k, (name, a, _) in A.ASK_MODELS.items()}
    return page(request, "ask", history=ask_history(), busy=_asking.locked(), ask_agent=by if agent else "",
                suggestions=SUGGESTIONS, msg=msg, models=models, model=A.state().get("ask_model") or "auto")


@app.post("/ask")
def ask_post(q: str = Form(""), model: str = Form("")):
    if model in A.ASK_MODELS:  # the owner's pick is kept for later questions
        A.save_state(ask_model=model)
    q = q.strip()[:2000]
    if not q:
        return back("/ask")
    if not _asking.acquire(blocking=False):
        return back("/ask?msg=" + urllib.parse.quote("Still answering your last question. Ask again in a moment."))
    try:
        h = ask_history()
        h.append({"role": "you", "text": q, "at": A.now().isoformat()})
        ask_save(h)
        threading.Thread(target=_answer, daemon=True).start()  # it releases the lock when the answer is saved
    except BaseException:
        _asking.release()
        raise
    return back("/ask#last")


@app.post("/ask/clear")
def ask_clear():
    if not _asking.locked():
        ask_save([])
    return back("/ask")


@app.get("/api/ask")
def ask_state():
    return {"busy": _asking.locked(), "n": len(ask_history())}


@app.post("/settings")
def settings_save(agent: str = Form("claude"), round_hours: float = Form(3), inbox_minutes: float = Form(30), auto: str = Form(""),
                  browser: str = Form("crew"), writing: str = Form(""),
                  reviewer: str = Form(""), linkedin_inbox: str = Form("")):
    browser = "own" if browser == "own" else "crew"
    if browser != A.state().get("browser", "crew"):
        init.set_browser(browser)  # rewires all three agents to the chosen browser
    A.save_state(agent=agent if agent in A.AGENTS else "claude", round_hours=max(0.5, min(round_hours, 48)),
                 inbox_minutes=max(10, min(inbox_minutes, 1440)), auto=bool(auto), browser=browser,
                 writing=writing if writing in A.AGENTS else "",
                 reviewer=reviewer if reviewer in A.AGENTS else "", linkedin_inbox=bool(linkedin_inbox))
    return back("/settings?saved=1")


@app.post("/agents/{agent}/test")
def agent_test(agent: str):
    if agent in A.AGENTS:
        A.check(agent)
    return back("/settings#agents")


@app.post("/pause")
def pause(request: Request):
    A.save_state(update=lambda s: s.__setitem__("paused", not s.get("paused")))
    ref = urllib.parse.urlparse(request.headers.get("referer", ""))  # go back to the page the button was on
    return back(ref.path if ref.netloc == request.headers.get("host") and ref.path.startswith("/") else "/")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(os.path.join(HERE, "static", "favicon.svg"), media_type="image/svg+xml")


@app.post("/run/stop")
def run_stop():
    A.stop()
    return back("/logs")


@app.post("/run/{kind}")
def run_now(kind: str):
    if not A.signed_in(A.current_agent()):
        return back("/?msg=" + urllib.parse.quote("Sign in to an AI agent first, then run a round."))
    if not A.setup_complete():  # a round before setup would apply with no rules, exclusions or approvals
        return back("/?msg=" + urllib.parse.quote("Finish setup first, then run a round."))
    if kind in A.PROMPTS:
        A.start(kind)
    return back("/logs")


RUN_KINDS = {"round": "Application round", "inbox": "Inbox check", "task-questions": "Interview study guide", "task-stage": "Study guide for one round", "task-plan": "Learning plan",
             "task-coach": "Coach questions", "task-review": "CV review", "task-tailor": "CV tailoring", "task-prep": "Interview prep"}
RUN_SHOW = {"all": None, "round": ("round",), "inbox": ("inbox",), "other": (), "problems": ()}


def run_info(name, running):
    """One run's log as a row: what it was, when, how it ended, and its first line, which is the agent's own summary."""
    m = re.fullmatch(r"(\d{8})-(\d{6})-(.+)-([a-z]+)\.log", name)
    if not m:
        return None
    path = os.path.join(A.LOGS, name)
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()[-60000:]
    body, end = text.split(" UTC\n", 1)[-1], ""
    if "\n[finished: " in body:
        body, end = body.rsplit("\n[finished: ", 1)
        end = end.split("]")[0]
    body = body.strip()
    status = ("running" if name == running else "done" if end == "0" else "stopped" if end == "stopped by you"
              else "failed" if end else "unfinished")
    if status == "failed":
        line = A.why(body)
    else:
        lines = (re.sub(r"[*`]", "", x).strip(" -#") for x in body.splitlines() if x.strip() and not x.lstrip().startswith("#"))
        line = re.split(r"(?<=[.!?])\s", next(lines, ""), maxsplit=1)[0]
    at = dt.datetime.strptime(m[1] + m[2], "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)
    kind = m[3]
    return {"name": name, "at": at.astimezone(A.owner_tz()).isoformat(), "kind": kind, "agent": m[4], "body": body, "status": status,
            "label": RUN_KINDS.get(kind) or kind.replace("task-check-", "Second opinion: ").replace("task-", "").replace("-", " ").capitalize(),
            "line": line[:200] or {"running": "Running now…", "unfinished": "Stopped before it finished, for example when the app restarted."}.get(status, "No output."),
            "mins": max(0, round((os.path.getmtime(path) - at.timestamp()) / 60))}


@app.get("/logs", response_class=HTMLResponse)
def logs(request: Request, name: str = "", f: str = "all", more: int = 0):
    """Runs newest first, a day at a time, each with how it ended and its summary; the chosen one in full.
    ponytail: reads every log it lists on each visit; they're a few KB each, so a cache only if this gets slow"""
    names = sorted((n for n in os.listdir(A.LOGS) if os.path.isfile(os.path.join(A.LOGS, n))), reverse=True) if os.path.isdir(A.LOGS) else []
    running = (A.state().get("running") or {}).get("log", "")
    runs = [r for r in (run_info(n, running) for n in names[:400]) if r]
    f = f if f in RUN_SHOW else "all"
    shown = [r for r in runs if f == "all" or (f == "problems" and r["status"] in ("failed", "unfinished"))
             or (f == "other" and r["kind"] not in ("round", "inbox")) or r["kind"] in (RUN_SHOW[f] or ())]
    cur = next((r for r in runs if r["name"] == name), None) or next(iter(shown), None)
    week = (dt.datetime.now(A.owner_tz()) - dt.timedelta(days=7)).isoformat()
    last = {k: next((r for r in runs if r["kind"] == k and r["status"] != "running"), None) for k in ("round", "inbox")}
    return page(request, "logs", runs=shown[:None if more else 30], hidden=max(0, len(shown) - 30) if not more else 0, cur=cur, f=f,
                last=last, problems=sum(1 for r in runs if r["status"] in ("failed", "unfinished") and r["at"] >= week))


@app.get("/logs/raw/{name}", response_class=PlainTextResponse)
def log_raw(name: str):
    names = os.listdir(A.LOGS) if os.path.isdir(A.LOGS) else []
    if name not in names or not os.path.isfile(os.path.join(A.LOGS, name)):
        return PlainTextResponse("not found", status_code=404)
    with open(os.path.join(A.LOGS, name), encoding="utf-8", errors="replace") as fh:
        return fh.read()[-200000:]


@app.get("/health")
def health():
    return {"ok": True}
