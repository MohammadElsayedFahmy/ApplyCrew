"""ApplyCrew control panel: connect an agent, start setup, watch the dashboard, set the schedule."""
import asyncio
import base64
import datetime as dt
import json
import logging
import hashlib
import hmac
import os
import functools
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

from . import agents as A, approvals as AP, backup as BK, boost as BO, feedback as FB, followups as FU, market as MK, mailbox as MB, onboard as OB, search as SE, sources as SRC, people as PP, docx_export as DX, init, mailroom as MR, tasks as TK, xlsx_export as XL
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
            try:
                MB.tick()  # approval emails out, the owner's replies in
            except Exception:
                logging.getLogger("applycrew").exception("mailbox")
            try:
                PP.process()  # friends' emails the mailroom filed -> their profiles
                PP.weekly()  # each friend's weekly summary, only when something changed
                PP.daily()  # the end-of-day emails: each friend's, and the owner's covering everyone
            except Exception:
                logging.getLogger("applycrew").exception("people")
            if A.setup_complete():  # nothing automatic until the first-run guide's required steps are done
                try:
                    SRC.tick()  # the approved official sources, read at most once a week, in a thread
                    MK.weekly()  # the market report by email, weekly and only when it changed
                except Exception:
                    logging.getLogger("applycrew").exception("market")
                try:
                    FU.tick()  # follow-up drafts, hourly
                except Exception:
                    logging.getLogger("applycrew").exception("follow-ups")
                try:
                    AP.auto_approve()  # with it switched on: what fits goes without asking
                except Exception:
                    logging.getLogger("applycrew").exception("auto approve")
            kind = A.due()  # what the owner approved goes out once the setup chat is done; due() gates the rest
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
    PP.clear_runs()  # a friend's files decrypted for a run a restart cut short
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
T.env.globals["history_days"] = lambda h: history_days(h)
T.env.globals["feedback_new_count"] = lambda: sum(1 for f in PP.feedback_items() if f.get("status") == "new")
CHANNELS = {"linkedin-easy-apply": "LinkedIn Easy Apply", "company-site": "Company site", "company-portal": "Company portal"}
T.env.filters["channel"] = lambda v: CHANNELS.get(v or "", (v or "").replace("-", " ").capitalize())
STATES = {"applied": "No reply yet", "recruiter_reply": "Recruiter reply", "bounced": "Not delivered"}
T.env.filters["state"] = lambda v: STATES.get(v or "", (v or "").replace("_", " ").capitalize())
T.env.filters["mins"] = lambda n: "within a minute" if n < 1 else f"in {n} min" if n < 60 else f"in {n // 60} h" + (f" {n % 60} min" if n % 60 else "")
T.env.filters["safe_url"] = lambda u: u if isinstance(u, str) and re.match(r"(?i)^https?://", u) else ""


SESSION, SESSION_HOURS = "applycrew_session", 6  # after a login the browser is remembered this long, even once it forgets the password


def _session(exp):
    """A login that holds until exp (Unix time): signed with the password, so changing it logs everyone out."""
    return f"{exp}." + hmac.new(PASSWORD.encode(), f"applycrew-session:{exp}".encode(), hashlib.sha256).hexdigest()


def _session_ok(v):
    try:
        exp = int(v.split(".", 1)[0])
    except (AttributeError, ValueError):
        return False
    return exp > time.time() and secrets.compare_digest(v, _session(exp))


@app.middleware("http")
async def guard(request: Request, call_next):
    fresh = False
    if PASSWORD and not request.url.path.startswith(("/static", "/health")):
        ok = _session_ok(request.cookies.get(SESSION, ""))
        h = request.headers.get("authorization", "")
        if not ok and h.startswith("Basic "):
            try:
                ok = fresh = secrets.compare_digest(base64.b64decode(h[6:]).split(b":", 1)[1], PASSWORD.encode())  # any language
            except Exception:
                ok = False
        if not ok:
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="ApplyCrew", charset="UTF-8"'})
    if request.method == "POST":  # refuse form posts sent from other websites
        origin = request.headers.get("origin") or request.headers.get("referer") or ""
        if origin and urllib.parse.urlparse(origin).netloc != request.headers.get("host", ""):
            return Response("Cross-site request refused.", status_code=403)
    response = await call_next(request)
    if fresh:
        response.set_cookie(SESSION, _session(int(time.time()) + SESSION_HOURS * 3600), max_age=SESSION_HOURS * 3600,
                            httponly=True, samesite="strict", path="/")
    return response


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


ROUND = re.compile(r"Friend (round|submit) with (.+) finished \((.+)\)\.$")
EMPTY_ROUND = "This round: 0 from the job pool, 0 from new searches."


def history_days(hist):
    """A friend's history for their page: newest day first, one item per round (its lines under it),
    rounds in a row that found nothing folded into one line. Returns [(day label, [item])]; an item is
    {"time", "title", "lines", "bad"}."""
    tz, items = A.owner_tz(), []
    for h in hist or []:
        try:
            t = dt.datetime.fromisoformat(str(h.get("at", "")).replace("Z", "+00:00")).astimezone(tz)
        except ValueError:
            continue
        what, last = str(h.get("what", "")), items[-1] if items else None
        m = ROUND.match(what)
        if m:
            ok = m.group(3) == "ok"
            items.append({"t": t, "round": True, "title": ("Round" if m.group(1) == "round" else "Sending run") + (" with " + m.group(2) if ok else f" with {m.group(2)} failed ({m.group(3)})"),
                          "lines": [], "bad": not ok, "times": [t]})
        elif last and last.get("round") and (t - last["t"]).total_seconds() <= 120:  # the same round's results
            if what != EMPTY_ROUND:
                last["lines"].append(what)
        else:
            items.append({"t": t, "title": what, "lines": [], "bad": False})
    folded = []
    for it in items:
        empty = it.get("round") and not it["lines"] and not it["bad"]
        prev = folded[-1] if folded else None
        if empty and prev and prev.get("empty") and prev["t"].date() == it["t"].date():
            prev["times"].append(it["t"])
            prev["t"] = it["t"]
            continue
        it["empty"] = empty
        folded.append(it)
    days = []
    for it in reversed(folded):
        if it.get("empty"):
            n = len(it["times"])
            it["title"] = "Round found nothing new" if n == 1 else f"{n} rounds found nothing new: " + ", ".join(f"{x:%H:%M}" for x in it["times"])
        it["time"] = f"{it['t']:%H:%M}"
        label = when(it["t"].date().isoformat())
        if not days or days[-1][0] != label:
            days.append((label, []))
        days[-1][1].append(it)
    return days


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
    out = {"name": "", "version": "", "feedback": "", "updates": "", "download": "", "issues": ""}  # issues: "owner/repo" for friends' feedback
    for p in (os.path.join(HERE, "..", "edition.json"), os.path.join(HERE, "..", "..", "edition.json")):
        try:
            with open(p, encoding="utf-8") as f:
                return {**out, **{k: str(v) for k, v in json.load(f).items() if k in out}}
        except (OSError, ValueError, AttributeError):
            pass
    return out


EDITION = _edition()
T.env.globals["boost_of"] = lambda who: BO.get(who)
T.env.globals["boost_cost"] = lambda who: BO.cost(who)
T.env.globals["boost_days"] = BO.DAYS
T.env.globals["boost_results"] = lambda who: BO.results(who)
T.env.globals["linkedin_drafts"] = BO.linkedin_drafts
T.env.globals["boost_all"] = lambda: [("you" if w == "owner" else PP.label(PP.get(w) or {"email": "a friend"}), "/settings#boost" if w == "owner" else f"/people/{w}#boost", b)
                                      for w, b in BO.boosted()]
T.env.filters["they"] = lambda q: functools.reduce(lambda t, r: re.sub(r[0], r[1], t), (  # a question to a friend, said about them on your pages
    (r"\bYour\b", "Their"), (r"\byour\b", "their"), (r"\byou'd\b", "they'd"), (r"\byou're\b", "they're"), (r"\bYou\b", "They"), (r"\byou\b", "they")), str(q))
T.env.globals["market_skip"] = lambda: A.state().get("market_read_skip") or ""
T.env.globals["boost_note"] = lambda: (lambda n: n.get("text", "") if str(n.get("at", ""))[:10] == A.now().date().isoformat() else "")(A.state().get("boost_note") or {})
T.env.globals["auto_approve"] = lambda: bool(A.state().get("auto_approve"))  # "Send applications that fit without asking me"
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
    """The "Send feedback" form, or "" when this copy has nowhere to send it (no address, no GitHub): no dead end."""
    if not FB.target(EDITION)[0]:
        return ""
    return "/feedback/new?" + urllib.parse.urlencode({"from": request.url.path})


def _feedback_names():
    """Names to take out of the technical details: the owner's and every friend's."""
    names = [owner_name()]
    for p in PP.everyone(include_removed=True):
        names += [p.get("display") or "", p.get("answers", {}).get("name") or ""]
    return names


@app.get("/feedback/new", response_class=HTMLResponse)
def feedback_new(request: Request):
    if not FB.target(EDITION)[0]:
        return oops(404, "Feedback isn't set up in this copy", 'Go back to the <a href="/">start page</a>.')
    frm = request.query_params.get("from", "/")
    return page(request, "feedback_new", frm=frm if re.fullmatch(r"/[\w/.-]{0,100}", frm) else "/", types=FB.TYPES, how=FB.target(EDITION)[0],
                kind="problem", message="", tech=True, error="")


@app.post("/feedback/new", response_class=HTMLResponse)
def feedback_preview(request: Request, kind: str = Form("problem"), message: str = Form(""), tech: str = Form(""), width: str = Form(""),
                     frm: str = Form("/"), edit: str = Form("")):
    """Shows exactly what will be sent. Nothing leaves the app: Send opens a GitHub issue or an email they submit themselves."""
    how = FB.target(EDITION)[0]
    if not how:
        return oops(404, "Feedback isn't set up in this copy", 'Go back to the <a href="/">start page</a>.')
    frm = frm if re.fullmatch(r"/[\w/.-]{0,100}", frm) else "/"
    if edit or not message.strip():  # back to the form: to change it, or because the message is empty
        return page(request, "feedback_new", frm=frm, types=FB.TYPES, how=how, kind=kind, message=message[:FB.MAX_MESSAGE], tech=bool(tech),
                    error="" if edit else "Write a message first.")
    agent = A.AGENTS.get(A.current_agent() or "", {}).get("label", "")
    details = FB.details(EDITION, frm, agent, width, _feedback_names()) if tech else ""
    title, body, url = FB.compose(EDITION, kind, message, details)
    return page(request, "feedback_preview", how=how, title=title, body=body, url=url, frm=frm, kind=kind, message=message[:FB.MAX_MESSAGE], tech=bool(tech))


@app.get("/feedback", response_class=HTMLResponse)
def feedback_page(request: Request, status: str = "", msg: str = ""):
    """What friends sent with "feedback:", with a status and a private note for each."""
    items = PP.feedback_items()
    counts = {k: sum(1 for f in items if f.get("status") == k) for k in FB.STATUSES}
    status = status if status in FB.STATUSES else ""
    return page(request, "feedback", items=[f for f in items if not status or f.get("status") == status], counts=counts, status=status,
                statuses=FB.STATUSES, types=FB.TYPES, version=EDITION["version"], msg=msg[:200],
                issues=bool(FB.issue_url(EDITION.get("issues", ""), {"text": "x"})))


@app.post("/feedback/{pid}/{fid}")
def feedback_save(pid: str, fid: str, status: str = Form("new"), note: str = Form(""), version: str = Form("")):
    if status not in FB.STATUSES or not PP.feedback_update(pid, fid, status=status, note=note.strip()[:1000],
                                                          version=re.sub(r"[^\w.-]", "", version)[:20] if status == "done" else ""):
        return back("/feedback?msg=" + urllib.parse.quote("That feedback wasn't found."))
    return back(f"/feedback#fb-{fid}")


@app.post("/feedback/{pid}/{fid}/issue")
def feedback_issue(pid: str, fid: str):
    """Opens a filled-in issue, labelled pending, in the owner's repo on GitHub. The owner submits it there; the app has no
    GitHub access and sends nothing itself."""
    f = next((x for x in PP.feedback_items() if x["pid"] == pid and x.get("id") == fid), None)
    url = FB.issue_url(EDITION.get("issues", ""), f) if f else ""
    if not url:
        return back("/feedback?msg=" + urllib.parse.quote("That feedback wasn't found."))
    PP.feedback_update(pid, fid, issue_at=A.now().isoformat(timespec="seconds"))
    return back(url)


@app.post("/feedback/{pid}/{fid}/thanks")
def feedback_thanks(pid: str, fid: str, text: str = Form("")):
    """Sends the thank-you exactly as the owner checked and edited it."""
    ok = PP.feedback_thanks(pid, fid, text)
    return back("/feedback?msg=" + urllib.parse.quote("Thank-you sent." if ok else "Not sent: write the message, and they mustn't have stopped.") + f"#fb-{fid}")


def showing(request):
    """Whose data is on screen: "you", "all", or a friend's id, as the switcher in the top bar last set it."""
    v = request.cookies.get("showing", "you")
    return v if v in ("you", "all") or PP.get(v) else "you"


@app.get("/show")
def show(who: str = "you", back_to: str = "/"):
    if who not in ("you", "all") and not PP.get(who):
        who = "you"
    dest = back_to if re.fullmatch(r"/[A-Za-z0-9_/?=&.%-]{0,200}", back_to) and not back_to.startswith("//") else "/"
    if who not in ("you", "all") and not dest.startswith("/approve"):
        dest = f"/people/{who}"  # only Approvals is shared; elsewhere a friend's own page stands in
    elif who in ("you", "all") and dest.startswith("/people/"):
        dest = "/" if who == "you" else "/friends"
    r = RedirectResponse(dest, status_code=303)
    r.set_cookie("showing", who, max_age=365 * 86400, httponly=True, samesite="strict")
    return r


def page(request, tpl, **ctx):
    s = {**A.state(), "agent": A.current_agent()}
    ctx.update(request=request, nav=tpl, s=s, wait=A.limit_wait(), stand_in=A.scheduled_agent() if A.limit_wait() else None, agents=A.AGENTS, setup_done=A.setup_complete(), agent_ok=A.signed_in(s["agent"]),
               writer_ok=A.signed_in(A.writing_agent()), to_approve=sum(1 for r in AP.items() if r["status"] in ("waiting", "needs_you")), quarantine_n=len(MB.quarantine()), friends_list=PP.everyone(), showing=showing(request), person_label=PP.label, next_due=A.next_due(), edition=EDITION, newer=newer_version(), owner_tz=str(A.owner_tz()), quote=QUOTES[dt.date.today().toordinal() % len(QUOTES)],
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
    if not A.setup_complete() and not A.applications():  # a first visit goes to the first-run guide; someone starting over keeps Today
        return back("/start" + ("?msg=" + urllib.parse.quote(msg) if msg else ""))
    o = overview(f)
    agent = A.current_agent()
    needs = []  # what only the owner can do, most urgent first: (text, link, link text)
    for p in PP.unseen():
        needs.append((f"New friend: {PP.label(p)} ({p['email']}) joined. Check their details, or remove them.", f"/people/{p['id']}", "Open"))
    fb_new = sum(1 for f in PP.feedback_items() if f.get("status") == "new")
    if fb_new:
        needs.append((f"{fb_new} new feedback message{'' if fb_new == 1 else 's'} from friends.", "/feedback", "Read"))
    drafts = [x for x in FU.items() if x["status"] in ("draft", "failed")]
    if drafts:
        needs.append((f"{len(drafts)} follow-up draft{'' if len(drafts) == 1 else 's'} ready: {drafts[0]['title']} at {drafts[0]['company']}"
                      + (" and more" if len(drafts) > 1 else "") + ".", "/followups", "Look"))
    for w, b in BO.boosted():
        if not b.get("until"):
            needs.append((f"Boost for {'you' if w == 'owner' else PP.label(PP.get(w) or {'email': 'a friend'})} waits for you to approve its search list.",
                          "/settings#boost" if w == "owner" else f"/people/{w}#boost", "Approve"))
    waiting = sum(1 for r in AP.items() if r["status"] in ("waiting", "needs_you"))
    if waiting:
        needs.append((f"{waiting} application{'' if waiting == 1 else 's'} wait{'s' if waiting == 1 else ''} for your approval.", "/approve", "Review"))
    held = MB.quarantine()
    if held:
        needs.append((f"{len(held)} email{'' if len(held) == 1 else 's'} held in quarantine: {held[0].get('reason', '')}", "/mail#quarantine", "Look"))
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
    return page(request, "dashboard", **o, ob_left=OB.left(OB.steps(bool(PASSWORD), MB.status().get("configured"))), needs=needs, good=good, market=skills, steps_fix=not cvs or not status.get(agent) or not A.setup_complete() or (A.state().get("checks") or {}).get(agent, {}).get("ok") is False, **steps)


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


def _home_or_resume(where, msg):
    """Back to the page the form was on: the first-run guide, Today's setup steps or Your resume, with a message."""
    if where == "/start":
        return back("/start?step=resume&msg=" + urllib.parse.quote(msg))
    return back(("/resume?msg=" if where == "/resume" else "/?msg=") + urllib.parse.quote(msg) + ("#cvs" if where == "/resume" else "#steps"))


@app.post("/remove")
def remove(kind: str = Form(...), name: str = Form(...), where: str = Form("/")):
    folder, allowed = ("profile", photo_files()) if kind == "photo" else ("cv", cv_files())
    if name not in allowed:  # only a file that is listed: no paths from the form
        return _home_or_resume(where, "That file isn't there any more.")
    os.remove(os.path.join(A.WS, folder, name))
    if folder == "cv":
        refresh_cv_text(name)
    return _home_or_resume(where, f"Removed {name}.")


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
async def upload(file: UploadFile = File(...), kind: str = Form("cv"), replace: str = Form(""), where: str = Form("/")):
    raw = await file.read(15_000_001)  # never read more than the largest file we accept
    name = os.path.basename(file.filename or "")
    if kind == "photo":
        ext = os.path.splitext(name)[1].lower()
        real = raw.startswith(b"\xff\xd8\xff") if ext in (".jpg", ".jpeg") else raw.startswith(b"\x89PNG\r\n\x1a\n")
        if ext not in (".jpg", ".jpeg", ".png") or not real or len(raw) > 8_000_000:
            return _home_or_resume(where, "Photos must be JPG or PNG under 8 MB.")
        dest = os.path.join(A.WS, "profile", "photo" + (".jpg" if ext == ".jpeg" else ext))
    else:
        made = ""
        if name.lower().endswith(".docx") and raw.startswith(b"PK") and len(raw) <= 15_000_000:
            # a Word CV: the mailroom's checks (no macros, embedded objects or password), then a PDF made without network
            bad, r = MR.docx_problem(raw), {}
            if not bad:
                try:
                    r = await asyncio.to_thread(MR.to_pdf, raw)
                except ConnectionError as e:
                    r = {"ok": False, "reason": str(e)}
            if bad or not r.get("ok"):
                return _home_or_resume(where, f"That Word file wasn't used: {bad or r['reason']}. Save it as PDF and upload that.")
            raw, name, made = base64.b64decode(r["pdf"]), name[:-5] + ".pdf", ", made from your Word file. Preview it and check it reads right"
        if not raw.startswith(b"%PDF") or len(raw) > 15_000_000:
            return _home_or_resume(where, "CVs must be PDF or Word files under 15 MB.")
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
        return _home_or_resume(where, f"Saved {saved}{made}.")
    return _home_or_resume(where, f"Saved {saved}.")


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


# ---------------------------------------------------------------- the owner approves each application before it is sent
APPROVE_GROUPS = (("Waiting for you", ("waiting", "needs_you")), ("Going out", ("approved", "submitting")), ("Not sent", ("failed",)),
                  ("Sent", ("applied",)), ("Sent to the friend to decide", ("to_them",)), ("Closed or rejected", ("expired", "rejected")))


@app.get("/approve", response_class=HTMLResponse)
def approve_page(request: Request, open: str = "", edit: str = "", msg: str = ""):
    who = showing(request)
    rows = [r for r in AP.items() if who == "all" or (r.get("person") or "owner") == ("owner" if who == "you" else who)]
    friends = {p["id"]: p for p in PP.everyone(include_removed=True)}
    for r in rows:
        f = friends.get(r.get("person"))
        r["for"] = "You" if (r.get("person") or "owner") == "owner" else (PP.label(f) if f else "Someone removed")
        r["master"] = (f or {}).get("master")
    groups = [(g, [r for r in rows if r["status"] in st][:50 if g in ("Waiting for you", "Going out", "Not sent") else 15]) for g, st in APPROVE_GROUPS]
    open_ = open or (edit if re.fullmatch(r"[0-9a-f]{12}", edit) else "")  # ?edit=<id> from older links
    shown = [r for _, rs in groups for r in rs]
    waiting = [r["id"] for r in groups[0][1]]
    cur = next((r for r in shown if r["id"] == open_), None) or (groups[0][1][0] if waiting else (shown[0] if shown else None))
    after = waiting[waiting.index(cur["id"]) + 1:] + waiting[:waiting.index(cur["id"])] if cur and cur["id"] in waiting else waiting
    return page(request, "approve", groups=groups, total=len(rows), reasons=AP.REASONS, locked=bool(PASSWORD), msg=msg, send_blocker=_send_blocker(),
                current=cur, next_id=(after or [""])[0],
                editing=cur if edit and cur and cur["status"] in ("waiting", "needs_you", "failed", "approved") else None)


def _next(nxt, msg=""):
    """Back to Approvals with the next application open."""
    q = {k: v for k, v in (("open", nxt if re.fullmatch(r"[0-9a-f]{12}", nxt or "") else ""), ("msg", msg)) if v}
    return back("/approve" + ("?" + urllib.parse.urlencode(q) if q else ""))


def _send_blocker():
    """Why approved applications can't go out right now, in plain words, or ""."""
    if A.state().get("paused"):
        return "Automatic work is paused, so it waits until you resume on Settings."
    if not A.chat_done():
        return "The setup chat isn't finished, so it waits until it is (Getting started, \"Questions with your agent\")."
    if not A.signed_in(A.current_agent()):
        return "No AI agent is signed in, so it waits until you sign one in on Settings."
    if not A.scheduled_agent():
        return f"Your AI agent is waiting for its usage limit to reset (until {when(A.limit_wait())}), so it goes out then."
    return ""


def _send_now():
    """Approved applications go out now if nothing is running, otherwise right after the current run."""
    if not A.state().get("running") and not A.state().get("paused") and A.chat_done() and A.signed_in(A.current_agent()) and A.scheduled_agent():
        A.start("submit", A.scheduled_agent())


def _need_password(where="/approve"):
    if not PASSWORD:
        return back(where + "?msg=" + urllib.parse.quote("Set a password for the app first (see the red box)."))


@app.post("/approve")
def approve_ids(id: list[str] = Form(default=[]), next: str = Form("")):
    if (r := _need_password()):
        return r
    ids = [i for i in id if re.fullmatch(r"[0-9a-f]{12}", i)]
    if len(set(ids)) != 1:  # every application is approved on its own: never several at once
        return back("/approve?msg=" + urllib.parse.quote("Nothing was approved. Approve one application at a time, with its own Approve button."))
    if (why := AP.approve(ids[:1])):
        return _next(ids[0], "Not approved: " + why + ".")
    _send_now()
    return _next(next, "Approved 1. " + (_send_blocker() or "It goes out now, or right after the run that's going. Watch it on Agent activity."))


@app.post("/approve/{i}/reject")
def approve_reject(i: str, reason: str = Form(""), note: str = Form(""), next: str = Form("")):
    if (r := _need_password()):
        return r
    if reason not in AP.REASONS:  # a reason is chosen every time, never assumed
        return _next(i, "Nothing was rejected: choose why first.")
    AP.reject(i, reason, note)
    return _next(next, "Rejected.")


@app.post("/approve/{i}/edit")
def approve_edit(i: str, cv: str = Form(""), cover_letter: str = Form(""), q: list[str] = Form(default=[]), a: list[str] = Form(default=[]),
                 then: str = Form("save"), next: str = Form("")):
    if (r := _need_password()):
        return r
    answers = [{"q": x, "a": y} for x, y in zip(q, a)]
    if not AP.edit(i, cv.strip()[:200], cover_letter[:8000], answers[:200]):
        return back("/approve?msg=" + urllib.parse.quote("That application is already being sent, so it can't be changed."))
    if then == "approve":
        if (why := AP.approve([i])):
            return _next(i, "Saved, but not approved: " + why + ".")
        _send_now()
        return _next(next, "Saved and approved.")
    return _next(i, "Saved. Approve it when you're ready.")


# ---------------------------------------------------------------- email: the mailroom's results, quarantine, blocked senders
@app.get("/mail", response_class=HTMLResponse)
def mail_page(request: Request, msg: str = ""):
    return page(request, "mail", st=MB.status(), quarantined=MB.quarantine(), accepted=MB.accepted(), blocked=MB.blocked(),
                log=MB.audit(), outgoing=MB.sent(), msg=msg, locked=bool(PASSWORD))


@app.post("/mail/block")
def mail_block(who: str = Form(""), drop: str = Form("")):
    if (r := _need_password("/mail")):
        return r
    if not MB.block(who) and not drop:
        return back("/mail?msg=" + urllib.parse.quote("Type an email address (name@example.com) or a domain (example.com) to block."))
    if drop:
        MB.drop_quarantined(drop)
    return back("/mail")


@app.post("/mail/unblock")
def mail_unblock(who: str = Form(...)):
    if (r := _need_password("/mail")):
        return r
    MB.unblock(who)
    return back("/mail")


@app.post("/mail/drop")
def mail_drop(name: str = Form(...)):
    if (r := _need_password("/mail")):
        return r
    MB.drop_quarantined(name)
    return back("/mail")


# ---------------------------------------------------------------- friends: invitations (profiles come next)
def _friends(request, msg="", preview=None, sender=""):
    rows = sorted(MB.invites(), key=lambda r: r.get("at", ""), reverse=True)
    gaps = [(p, PP.skills_report(p)) for p in PP.everyone() if p.get("state") in ("active", "paused")]
    return page(request, "friends", progress=PP.progress(), gaps=[(p, r) for p, r in gaps if r["jds"]], people=PP.everyone(include_removed=True), states=PP.STATES, missing=PP.missing, rows=rows, st=MB.status(), mail_ok=MB.ready(), locked=bool(PASSWORD), msg=msg, preview=preview,
                sender=sender or A.state().get("invite_sender") or MB.owner_name(), limit=MB.INVITE_LIMIT)


@app.get("/people/{i}", response_class=HTMLResponse)
def person(request: Request, i: str, msg: str = ""):
    p = PP.get(i)
    if not p:
        return back("/friends?msg=" + urllib.parse.quote("That person isn't here any more."))
    PP.mark_seen(i)
    apps = [r for r in AP.items() if r.get("person") == i]
    return page(request, "person", p=p, need=PP.missing(p), report=PP.skills_report(p), states=PP.STATES, fields=list(zip(PP.FIELDS, MB.QUESTIONS)), apps=apps,
                self_apply=PP.self_apply(p), stats=next((r for r in PP.progress() if r["id"] == i), None),
                locked=bool(PASSWORD), msg=msg)


@app.get("/people/{i}/resume")
def person_resume(i: str):
    p = PP.get(i)
    data = PP.read_file(p, (p or {}).get("cv", {}).get("stored")) if p else None
    if not data:
        return back(f"/people/{i}")
    kind = "application/pdf" if p["cv"]["stored"].endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=kind, headers={"Content-Disposition": "inline", "Cache-Control": "no-store"})


@app.post("/people/{i}/run")
def person_run(i: str):
    p = PP.get(i)
    if not p or p.get("state") != "active":
        return back(f"/people/{i}?msg=" + urllib.parse.quote("Rounds run only for friends who confirmed with yes."))
    threading.Thread(target=PP.run_round, args=(i,), daemon=True).start()
    return back(f"/people/{i}?msg=" + urllib.parse.quote("Round started. Their applications appear on Approvals as they're prepared."))


@app.post("/friends/run")
def friends_run():
    threading.Thread(target=PP.run_all, daemon=True).start()
    return back("/friends?msg=" + urllib.parse.quote("Rounds started for every active friend, one after another."))


@app.get("/people/{i}/files/{stored}")
def person_file(i: str, stored: str):
    """A resume made for one of their applications: only files their own applications name."""
    p = PP.get(i)
    if not p or stored not in {r.get("cv_file") for r in PP.pending_all().values() if r.get("person") == i}:
        return back(f"/people/{i}")
    data = PP.read_file(p, stored)
    if not data:
        return back(f"/people/{i}")
    kind = "application/pdf" if stored.endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=kind, headers={"Content-Disposition": "inline", "Cache-Control": "no-store"})


@app.get("/people/{i}/master")
def person_master(i: str):
    p = PP.get(i)
    m = (p or {}).get("master") or {}
    data = PP.read_file(p, m.get("stored")) if p else None
    if not data:
        return back(f"/people/{i}")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{m["name"]}"', "Cache-Control": "no-store"})


@app.post("/people/{i}/limit")
def person_limit(i: str, daily_limit: str = Form("")):
    p = PP.get(i)
    if not p:
        return back("/friends")
    p["daily_limit"] = _daily(daily_limit)
    PP.save(p)
    return back(f"/people/{i}?msg=" + urllib.parse.quote(f"At most {p['daily_limit']} a day." if p["daily_limit"] else f"At most {BO.CAP} a day, the most allowed."))


@app.post("/people/{i}/remove")
def person_remove(i: str, data: str = Form("keep"), block: str = Form("")):
    if (r := _need_password(f"/people/{i}")):
        return r
    if not PP.remove(i, delete_data=data == "delete", block=block == "yes"):
        return back("/friends")
    return back("/friends?msg=" + urllib.parse.quote(("Removed and blocked. " if block == "yes" else "Removed. ")
                                                     + ("Their data is deleted." if data == "delete" else "Their data is kept.")))


@app.get("/settings/people.key")
def people_key():
    if not PASSWORD:
        return back("/settings?note=" + urllib.parse.quote("Set a password for the app first.") + "#backup")
    return Response(PP.key_bytes(), media_type="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="applycrew-friends.key"', "Cache-Control": "no-store"})


@app.post("/settings/people.key")
async def people_key_put(file: UploadFile = File(...)):
    if (r := _need_password("/settings")):
        return r
    why = PP.set_key(await file.read(200))
    return back("/settings?note=" + urllib.parse.quote(why or "Key restored: friends' data can be read again.") + "#backup")


@app.get("/friends", response_class=HTMLResponse)
def friends(request: Request, msg: str = ""):
    return _friends(request, msg)


@app.post("/friends/preview", response_class=HTMLResponse)
def friends_preview(request: Request, name: str = Form(...), email: str = Form(...), sender: str = Form(...)):
    name, email, sender = " ".join(name.split())[:80], email.strip().lower()[:200], " ".join(sender.split())[:80]
    why = MB.can_invite(email) or ("" if name and sender else "Fill in every field.")
    if why:
        return _friends(request, why, sender=sender)
    subject, body = MB.invitation(name, sender)
    return _friends(request, preview={"name": name, "email": email, "sender": sender, "subject": subject, "body": body}, sender=sender)


@app.post("/friends/invite")
def friends_invite(name: str = Form(...), email: str = Form(...), sender: str = Form(...), how: str = Form("send")):
    if (r := _need_password("/friends")):
        return r
    if how == "send" and not MB.ready():
        return back("/friends?msg=" + urllib.parse.quote("Email isn't connected, so it can't be sent from your mailbox."))
    sender = " ".join(sender.split())[:80]
    A.save_state(invite_sender=sender)
    why = MB.invite(name, email, sender, by_me=how == "self")
    done = (f"Invitation to {email} queued: it goes out within 5 minutes." if how == "send" else
            f"Noted: the app now expects {email}'s reply. Send them the text you copied, with its subject.")
    return back("/friends?msg=" + urllib.parse.quote(why or done))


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


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", person: str = "", kind: str = "", status: str = "", since: str = ""):
    """Search, following the profile switcher: one person's data never shows under another's view."""
    who = showing(request)
    since = since if re.fullmatch(r"\d{4}-\d{2}-\d{2}", since) else ""
    kind = kind if kind in dict(SE.GROUPS) else ""
    status = status if status in ("pending", "approved", "sent", "closed") else ""
    person = person if who == "all" and (person == "owner" or PP.get(person)) else ""
    return page(request, "search", q=q[:200], results=SE.search(q[:200], who, person, kind, status, since), groups=SE.GROUPS,
                person=person, kind=kind, status=status, since=since, who=who)


@app.get("/start", response_class=HTMLResponse)
def start(request: Request, step: str = "", msg: str = ""):
    """The first-run guide: one step per screen. Each can be skipped and finished later; Today counts what's left."""
    st = OB.steps(bool(PASSWORD), MB.status().get("configured"))
    if step not in OB.KEYS:  # the first step not done yet, else the last screen
        step = next((x["key"] for x in st if not x["done"] and not x["skipped"]), "next")
    i = OB.KEYS.index(step)
    s = A.state()
    status = {k: A.signed_in(k) for k in A.AGENTS}
    part, _, chat_done = TK.setup_progress()
    return page(request, "start", st=st, step=step, i=i, cur=st[i], prev=OB.KEYS[i - 1] if i else "", nxt=OB.KEYS[i + 1] if i + 1 < len(st) else "",
                left=OB.left(st), a=OB.answers(), msg=msg, status=status, any_signed=any(status.values()),
                cvs=cv_files(), photos=photo_files(), photo_v=photo_version(), where="/start", own=own_chrome_on(),
                accounts={} if own_chrome_on() else A.accounts(), mail=MB.status(), part=part, parts=SETUP_PARTS, chat_done=chat_done,
                ready=A.setup_complete(), due=A.next_due(), auto=bool(s.get("auto")), auto_approve=bool(s.get("auto_approve")),
                daily_limit=s.get("daily_limit") or "")


def _after(step):
    i = OB.KEYS.index(step)
    return back("/start?step=" + OB.KEYS[min(i + 1, len(OB.KEYS) - 1)])


@app.post("/start/targets")
async def start_targets(request: Request):
    OB.save_targets(dict(await request.form()))
    OB.skip("targets", undo=True)
    return _after("targets")


@app.post("/start/sending")
def start_sending(auto: str = Form(""), auto_approve: str = Form(""), daily_limit: str = Form("")):
    """Only this screen's own settings: a partial save to /settings would switch off every box it doesn't send."""
    A.save_state(auto=bool(auto), auto_approve=bool(auto_approve), daily_limit=_daily(daily_limit), onboard_sending=A.now().isoformat(timespec="seconds"))
    OB.skip("sending", undo=True)
    return _after("sending")


@app.post("/start/skip")
def start_skip(step: str = Form(...)):
    if step not in OB.KEYS:
        return back("/start")
    OB.skip(step)
    return _after(step)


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
def resume(request: Request, msg: str = ""):
    jobs = TK.jobs()
    for j in jobs:
        j["ready"] = TK.tailored(j["slug"]) is not None
        j["task"] = TK.status("tailor:" + j["slug"])
    return page(request, "resume", cvs=cv_files(), photos=photo_files(), photo_v=photo_version(), where="/resume", step_no="", msg=msg, review=TK.review(), review_task=TK.status("review"), ticks=TK.ticks("review", "cv"), jobs=newest_first(one_per_role(jobs)))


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
                own_ready=own and A.own_chrome_ready(), phone=A.phone_status(), sources=SRC.approved(), read=SRC.stored(),
                words=A.state().get("skills_pending") or [], extra=A.state().get("skills_extra") or {})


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
                  reviewer: str = Form(""), linkedin_inbox: str = Form(""), auto_approve: str = Form(""),
                  pool_min: str = Form("50"), pool_share: str = Form(""), daily_limit: str = Form("")):
    browser = "own" if browser == "own" else "crew"
    if browser != A.state().get("browser", "crew"):
        init.set_browser(browser)  # rewires all three agents to the chosen browser
    A.save_state(agent=agent if agent in A.AGENTS else "claude", round_hours=max(0.5, min(round_hours, 48)),
                 inbox_minutes=max(10, min(inbox_minutes, 1440)), auto=bool(auto), browser=browser,
                 writing=writing if writing in A.AGENTS else "",
                 reviewer=reviewer if reviewer in A.AGENTS else "", linkedin_inbox=bool(linkedin_inbox), auto_approve=bool(auto_approve),
                 pool_min=max(0, min(int(pool_min), 100)) if pool_min.strip().isdigit() else 50, pool_share=bool(pool_share),
                 daily_limit=_daily(daily_limit))
    return back("/settings?saved=1")


def _daily(v):
    """A daily limit from a form: a whole number from 1 to boost.CAP, or None (blank or 0) for the most allowed."""
    v = v.strip()
    return min(int(v), BO.CAP) if v.isdigit() and int(v) > 0 else None


def _boost_back(who, msg):
    q = urllib.parse.quote(msg)
    return f"/settings?note={q}#boost" if who == "owner" else f"/people/{who}?msg={q}#boost"


@app.post("/boost/{who}/start")
def boost_start(who: str, days: str = Form(""), limit: str = Form("")):
    if who != "owner" and not PP.get(who):
        return back("/friends")
    err = BO.start(who, int(days) if days.isdigit() else 0, _daily(limit))
    return back(_boost_back(who, err or "Boost asked for. The crew is proposing a wider search: approve it below."))


@app.post("/boost/{who}/approve")
def boost_approve(who: str, titles: str = Form(""), places: str = Form("")):
    split = lambda t: [x for x in re.split(r"[\n;]+", t) if x.strip()]  # noqa: E731
    err = BO.approve(who, split(titles), split(places))
    return back(_boost_back(who, err or "Boost is on."))


@app.get("/market", response_class=HTMLResponse)
def market_page(request: Request, who: str = "owner", g: str = "", msg: str = ""):
    p = None if who == "owner" else PP.get(who)
    if who != "owner" and not p:
        return back("/friends")
    r = MK.report(who, g[:200])
    return page(request, "market", r=r, plan=MK.plan(who, r), who=who, name=PP.label(p) if p else "you", msg=msg[:300])


@app.post("/market/study")
def market_study(skill: str = Form(""), action: str = Form(""), where: str = Form("")):
    if action == "confirm" and (r := _need_password("/market")):
        return r
    err = MK.studied(skill, action, where) if action in ("studied", "undo", "confirm") else "Unknown action."
    ok = {"studied": f"{skill}: marked as studied. Confirm where you used it to count it as yours.", "undo": f"{skill}: unmarked.",
          "confirm": f"{skill}: confirmed. It now counts as yours, and applications may mention it."}.get(action, "")
    return back("/market?msg=" + urllib.parse.quote(err or ok) + "#plan")


@app.post("/market/sources")
def market_sources(url: str = Form(""), label: str = Form(""), action: str = Form("add")):
    if (r := _need_password("/settings")):
        return r
    if action == "remove":
        SRC.remove(url)
        err = None
    else:
        err = SRC.add(url, label)
    return back("/settings?note=" + urllib.parse.quote(err or ("Source removed." if action == "remove" else "Source added. It's read at the next weekly reading.")) + "#sources")


@app.post("/market/words")
def market_words(name: str = Form(""), action: str = Form("")):
    if (r := _need_password("/settings")):
        return r
    if action in ("approve", "dismiss", "remove"):
        SRC.decide(name, action)
    return back("/settings?note=" + urllib.parse.quote({"approve": f"Skill word approved: {name} now counts in the market report.", "dismiss": f"Skill word dismissed: {name} won't be suggested again.",
                                                         "remove": f"Skill word removed: {name} no longer counts."}.get(action, "")) + "#sources")


@app.post("/people/{i}/note")
def person_note(i: str, n: int = Form(-1)):
    with PP._lock:
        p = PP.get(i)
        if not p:
            return back("/friends")
        notes = p.get("notes") or []
        if 0 <= n < len(notes):
            PP._log(p, f"You removed their preference: \"{notes.pop(n)['text']}\".")
            p["notes"] = notes
            PP.save(p)
    return back(f"/people/{i}?msg=" + urllib.parse.quote("Preference removed.") + "#details")


@app.post("/people/{i}/market")
def person_market(i: str, on: str = Form("")):
    p = PP.get(i)
    if not p:
        return back("/friends")
    p["market"] = on == "1"
    PP.save(p)
    return back(f"/people/{i}?msg=" + urllib.parse.quote("Weekly market report emails on." if p["market"] else "Weekly market report emails off.") + "#skills")


@app.get("/followups", response_class=HTMLResponse)
def followups_page(request: Request, msg: str = ""):
    return page(request, "followups", rows=FU.items(), msg=msg)


@app.post("/followups/{i}/{action}")
def followup_decide(i: str, action: str, body: str = Form("")):
    if action == "approve" and (r := _need_password("/followups")):
        return r
    ok = FU.decide(i, action, body)
    msg = {"approve": "Approved: the crew sends it from your Gmail in its next run.", "dismiss": "Dismissed.",
           "sent": "Marked as sent by you."}.get(action, "") if ok else "That follow-up can't be changed now."
    return back("/followups?msg=" + urllib.parse.quote(msg))


@app.post("/boost/{who}/stop")
def boost_stop(who: str):
    BO.end(who, "Boost stopped by you.")
    return back(_boost_back(who, "Boost stopped."))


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


RUN_KINDS = {"round": "Application round", "boost-round": "Boost round", "followup": "Sending follow-up emails", "inbox": "Inbox check", "submit": "Sending approved applications", "task-questions": "Interview study guide", "task-stage": "Study guide for one round", "task-plan": "Learning plan",
             "task-coach": "Coach questions", "task-review": "CV review", "task-tailor": "CV tailoring", "task-prep": "Interview prep"}
RUN_SHOW = {"all": None, "round": ("round", "boost-round"), "inbox": ("inbox",), "other": (), "problems": ()}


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
             or (f == "other" and r["kind"] not in ("round", "boost-round", "inbox")) or r["kind"] in (RUN_SHOW[f] or ())]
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
