"""End-to-end check of the control panel with sample tracker files and a stand-in agent. Run: python -m tests.test_app"""
import io
import json
import os
import re
import shutil
import stat
import tempfile
import time

tmp = tempfile.mkdtemp()
os.environ.update(APPLYCREW_DATA=tmp, HOME=os.path.join(tmp, "home"))
for k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY", "GEMINI_API_KEY"):
    os.environ.pop(k, None)

from fastapi.testclient import TestClient  # noqa: E402

from app import agents as A, init, main  # noqa: E402


def write(rel, text):
    p = os.path.join(A.WS, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def demo():
    # first start: workspace seeded from the template, agents pointed at the browser
    if not os.path.isdir(init.TEMPLATE):  # outside the image, use the repository itself
        init.TEMPLATE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    init.main()
    for f in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", "CONTAINER.md", "SETUP.md", ".mcp.json"):
        assert os.path.exists(os.path.join(A.WS, f)), f
    assert "CONTAINER.md" in open(os.path.join(A.WS, "AGENTS.md")).read()
    assert "playwright" in open(os.path.join(A.HOME, ".codex", "config.toml")).read()
    init.main()  # idempotent
    assert open(os.path.join(A.HOME, ".codex", "config.toml")).read().count("[mcp_servers.playwright]") == 1

    c = TestClient(main.app)
    # a fresh install, before any sign-in: Setup loads, nothing can be run, the panel says why
    assert A.signed_in("") is False and A.signed_in(None) is False and A.signed_in("evil") is False
    assert c.get("/setup").status_code == 200
    r = c.post("/run/round", follow_redirects=False)
    assert r.status_code == 303 and "Sign%20in" in r.headers["location"]
    assert A.browser_up() == {"screen": False, "chrome": False} and c.get("/api/browser").json()["screen"] is False
    home = c.get("/").text
    assert "Not signed in" in home and "Claude Code" in home and "OpenAI Codex" in home and "Gemini" in home
    # sign-in page: polls until the token file appears, then sends the user back home
    assert c.get("/api/signed-in/claude").json() == {"ok": False}
    assert ":7682/?arg=claude" in c.get("/signin/claude").text
    os.makedirs(os.path.join(A.HOME, ".claude"), exist_ok=True)
    with open(os.path.join(A.HOME, ".claude", ".credentials.json"), "w") as f:
        f.write("{}")  # an empty placeholder is not a sign-in
    assert c.get("/api/signed-in/claude").json() == {"ok": False}
    with open(os.path.join(A.HOME, ".claude", ".credentials.json"), "w") as f:
        f.write(json.dumps({"claudeAiOauth": {"accessToken": "x" * 60}}))
    assert c.get("/api/signed-in/claude").json() == {"ok": True}
    r = c.get("/signin/claude", follow_redirects=False)
    assert r.status_code == 303 and "Signed%20in" in r.headers["location"]
    assert c.get("/signin/evil", follow_redirects=False).headers["location"] == "/"
    assert A.signed_in("claude") and not A.signed_in("codex")
    # nothing saved yet: whichever agent is signed in is the one used, not always Claude
    assert A.current_agent() == "claude"
    cred, codex = os.path.join(A.HOME, ".claude", ".credentials.json"), os.path.join(A.HOME, ".codex", "auth.json")
    os.rename(cred, codex)
    assert A.current_agent() == "codex"
    os.rename(codex, cred)

    # uploads: CV must be a PDF, names are made safe
    assert "Saved" in c.post("/upload", data={"kind": "cv"}, files={"file": ("../My CV.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf")}).text
    assert "My CV.pdf" in A.files("cv")
    assert "must be PDF" in c.post("/upload", data={"kind": "cv"}, files={"file": ("x.pdf", io.BytesIO(b"nope"), "application/pdf")}).text

    # tracker files written by the original instructions show on the dashboard
    write("tracker/applied_log.jsonl", "\n".join(json.dumps(x) for x in [
        {"date": "2026-11-28", "company": "Northwind", "title": "Senior Analytics Engineer", "location": "Dubai", "url": "https://example.com/n",
         "channel": "greenhouse", "cv": "cv.pdf", "report": "applications/20261128_Northwind/report.md", "status": "applied"},
        {"date": "2026-11-27", "company": "Lumen", "title": "Data Engineer", "location": "Remote", "url": "javascript:alert(1)", "channel": "lever", "status": "applied"}]) + "\nnot json\n")
    write("applications/20261128_Northwind/report.md", "# Northwind\n| Question | Answer |\n|---|---|\n| Notice | 2 months |")
    write("tracker/replies.jsonl", json.dumps({"date": "2026-11-28", "company": "Northwind", "role": "Senior Analytics Engineer",
                                               "outcome": "interview", "subject": "Next step", "text": "<script>x</script>Please book a slot"}) + "\n")
    write("tracker/needs_me.md", "| Date | Job | URL | Blocker |\n|---|---|---|---|\n| 2026-11-28 | Dunes Pay | https://example.com/d | Needs an account |\n")
    write("tracker/ashford/northwind.json", json.dumps({"company": "Northwind", "role": "SAE", "stage": "technical", "status": "upcoming",
                                                        "cheat_sheet": ["Pitch"], "likely_questions": [{"q": "Tell me", "answer": "FILL IN: story"}]}))
    d = c.get("/dashboard").text
    assert "Northwind" in d and "Lumen" in d and "interview" in d and "javascript:" not in d
    a = c.get("/application/0").text
    assert "2 months" in a and "<th>Question</th>" in a and "|---|" not in a  # the report is rendered, not raw markdown
    assert '<span class="pill s-interview">interview</span>' in a  # same status as the dashboard: the latest reply wins
    from app.md import md
    assert "&lt;script&gt;" in md("| a |\n|---|\n| **<script>x</script>** |") and "<script>" not in md("**<script>x</script>**")
    assert "Please book a slot" in c.get("/replies").text and "<script>x</script>" not in c.get("/replies").text
    assert "Needs an account" in c.get("/waiting").text
    write("tracker/needs_me.md", "| Date | Job | URL | Blocker |\n|---|---|---|---|\n| 2026-11-28 | Dunes Pay | https://example.com/d | Needs an account |\n"
          "| 2026-11-29 | Oasis | https://example.com/o | Asks for date of birth |\n")
    c.post("/waiting/resolve", data={"date": "2026-11-29", "job": "Oasis", "state": "SKIPPED"})
    c.post("/waiting/resolve", data={"date": "2026-11-28", "job": "Dunes Pay", "state": "BOGUS"})  # only DONE/SKIPPED
    w = c.get("/waiting").text
    assert "Needs an account" in w and "date of birth" not in w and "1 done or skipped job is cleared" in w
    assert [r["state"] for r in A.waiting()] == ["WAITING", "SKIPPED"]  # the crew still sees it, so it isn't retried
    c.post("/waiting/resolve", data={"date": "2026-11-28", "job": "Dunes Pay", "state": "DONE"})
    assert "Nothing is waiting on you" in c.get("/waiting").text
    write("tracker/needs_me.md", "| Date | Job | URL | Blocker |\n|---|---|---|---|\n| 2026-11-28 | Dunes Pay | https://example.com/d | Needs an account |\n")
    assert "FILL IN" in c.get("/prep").text
    write("tracker/ashford/northwind.json", json.dumps({"company": "Northwind", "role": "SAE", "stage": "technical", "status": "upcoming",
                                                        "cheat_sheet": ["Pitch"], "brief": ["Founded 2019"], "fit": [{"req": "dbt", "me": "Gap: Dataform"}],
                                                        "likely_questions": [{"q": "Tell me", "why": "Opener", "answer": "FILL IN: story"},
                                                                             {"q": "Why us?", "answer": "Payments"}],
                                                        "logistics": ["Test the camera", "Have the CV open"], "questions_to_ask": ["Team size?"]}))
    pp = c.get("/prep").text
    assert "0 of 4 done" in pp and "/prep/northwind/export.docx" in pp and "Background: the company and how you fit" in pp
    assert pp.index("Likely questions") < pp.index("Background:") and pp.count('class="tick"') == 4
    from app import tasks as TK
    key = "c:" + TK.tick_key("Test the  CAMERA")  # a tick follows the words, not the spacing or case
    assert c.post("/progress/prep/northwind", data={"key": key, "done": "1"}).json() == {"ok": True}
    c.post("/progress/prep/northwind", data={"key": "q:" + TK.tick_key("Why us?"), "done": "1"})
    assert c.post("/progress/prep/somebody-else", data={"key": key, "done": "1"}).status_code == 404
    pp = c.get("/prep").text
    assert "2 of 4 done" in pp and f'data-key="{key}" checked' in pp
    from docx import Document as _Doc
    r = c.get("/prep/northwind/export.docx")
    assert r.status_code == 200 and 'filename="Interview-prep-Northwind-SAE.docx"' in r.headers["content-disposition"]
    doc = _Doc(io.BytesIO(r.content))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c_.text for tb in doc.tables for row in tb.rows for c_ in row.cells)
    for s_ in ("Northwind", "Technical interview", "Progress: 2 of 4 steps and questions done.", "Cheat sheet: read 10 minutes before",
               "☑  Test the camera", "☐  Have the CV open", "☑  Why us?", "☐  Tell me", "Why they ask: Opener", "FILL IN: story",
               "Questions to ask them", "Background", "Founded 2019", "Gap: Dataform"):
        assert s_ in text, s_
    order = [text.index(s_) for s_ in ("Cheat sheet", "Checklist", "Likely questions", "Questions to ask them", "Background")]
    assert order == sorted(order), order
    assert c.get("/prep/../../etc/export.docx", follow_redirects=False).status_code in (303, 404)
    assert c.get("/prep/nobody/export.docx", follow_redirects=False).status_code == 303
    assert A.read_report("../config/preferences.md") == "" and A.read_report("/etc/passwd") == ""

    # settings + scheduler only run after setup is complete
    c.post("/settings", data={"agent": "claude", "round_hours": "3", "inbox_minutes": "30", "auto": "1"})
    assert A.state()["auto"] and A.due() is None  # setup not complete
    write("config/setup_state.md", "SETUP COMPLETE 2026-11-28")
    assert A.due() == "inbox"  # both are due; the short inbox check goes first

    # a run calls the agent program in the workspace and logs its output
    bindir = os.path.join(tmp, "bin")
    os.makedirs(bindir)
    fake = os.path.join(bindir, "claude")
    with open(fake, "w") as f:
        f.write('#!/bin/sh\necho "agent got: $2"\npwd\n')
    os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
    os.environ["PATH"] = bindir + os.pathsep + os.environ["PATH"]
    msg = A.run("round")
    assert "finished (ok)" in msg, msg
    log = c.get("/logs").text
    assert "RUN_ROUND.md" in log and A.WS in log
    assert A.due() == "inbox"  # round just ran; inbox never has
    assert "not signed in" in A.run("round", "codex")

    # writing tasks can go to another agent; rounds stay where they were
    assert A.writing_agent() == "claude"
    c.post("/settings", data={"agent": "claude", "writing": "codex", "auto": "1"})
    assert A.writing_agent() == "codex" and A.current_agent() == "claude"
    assert "Codex is not signed in" in A.run("task-review", prompt="p") and "finished (ok)" in A.run("round")
    c.post("/settings", data={"agent": "claude", "writing": "evil", "round_hours": "3", "inbox_minutes": "30", "auto": "1"})
    assert A.writing_agent() == "claude"
    # the agent test passes only if the agent really writes the file, and says why when it doesn't
    assert A.check("codex") == {"ok": False, "msg": "Not signed in."}
    assert A.check("claude")["ok"] is False  # the stand-in answers but writes nothing
    def hang(out):  # a timed-out agent: the message comes from what it said before hanging
        def f(*a, **k): raise A.subprocess.TimeoutExpired("x", 1, output=out, stderr="")
        return f
    _exec = A._exec
    try:
        A._exec = hang("still thinking")
        assert A.check("claude")["msg"] == "No answer in time. Try again."
        A._exec = hang("TypeError: fetch failed")
        assert "network error" in A.check("claude")["msg"]
    finally:
        A._exec = _exec
    with open(fake, "w") as f:
        f.write('#!/bin/sh\nout=$(echo "$2" | grep -o "check-[^ ]*/ok.txt")\necho OK > "$out"\n')
    r = c.post("/agents/claude/test", follow_redirects=False)
    assert r.headers["location"] == "/settings#agents" and A.state()["checks"]["claude"]["ok"] is True
    assert "Working (tested" in c.get("/settings").text and "Not working" not in c.get("/").text
    A.save_state(checks={"claude": {"ok": False, "msg": "x", "at": "2026-11-30"}})
    assert "Not working" in c.get("/").text and "failed its test" in c.get("/settings").text
    A.save_state(checks={})
    assert not [n for n in os.listdir(A.WS) if n.startswith("check-")]

    # website accounts: read from cookie names in the crew's Chrome profile (Google signed in, LinkedIn expired)
    import sqlite3
    assert A.accounts()["gmail"] is False  # no browser profile yet
    db = os.path.join(A.CHROME, "Default", "Network", "Cookies")
    os.makedirs(os.path.dirname(db))
    con = sqlite3.connect(db)
    con.execute("create table cookies (host_key text, name text, value text, expires_utc integer)")
    future, past = int(2e17), int(1e16)  # microseconds since 1601: far future / long ago
    con.executemany("insert into cookies values (?,?,?,?)", [(".google.com", "SID", "", future), (".www.linkedin.com", "li_at", "", past),
                                                             (".google.com", "NID", "", future)])
    con.commit()
    con.close()
    st = A.accounts()
    assert st["gmail"] is True and st["linkedin"] is False and st["bayt"] is None, st
    assert c.get("/api/account/gmail").json() == {"ok": True}
    page_ = c.get("/accounts").text
    assert "Signed in" in page_ and "Sign in to LinkedIn" in page_
    assert "Sign in to LinkedIn" in c.get("/accounts/signin/linkedin").text
    assert c.get("/accounts/signin/evil", follow_redirects=False).headers["location"] == "/accounts"
    assert not A.open_in_browser("javascript:alert(1)")
    assert c.post("/browser/type", data={"text": "x" * 501}).json() == {"ok": False}
    assert c.post("/browser/type", data={"text": "secret"}, headers={"origin": "https://evil.example"}).status_code == 403

    # browser choice: "My own Chrome" rewires all three agents to the helper on the owner's computer, and back
    def configs():
        mcp = json.load(open(os.path.join(A.WS, ".mcp.json")))["mcpServers"]["playwright"]
        gem = json.load(open(os.path.join(A.HOME, ".gemini", "settings.json")))["mcpServers"]["playwright"]
        cod = open(os.path.join(A.HOME, ".codex", "config.toml")).read()
        return mcp, gem, cod
    assert A.own_chrome_ready() is False  # no helper running in the test
    c.post("/settings", data={"agent": "claude", "round_hours": "3", "inbox_minutes": "30", "auto": "1", "browser": "own"})
    mcp, gem, cod = configs()
    assert mcp == {"type": "http", "url": A.OWN_CHROME_URL} and gem["httpUrl"] == A.OWN_CHROME_URL and gem["trust"], (mcp, gem)
    assert cod.count("[mcp_servers.playwright]") == 1 and A.OWN_CHROME_URL in cod and "cdp-endpoint" not in cod, cod
    assert "Using your own Chrome" in c.get("/accounts").text and "Not connected" in c.get("/settings").text
    assert c.get("/api/own-chrome").json() == {"ok": False}
    c.post("/settings", data={"agent": "claude", "round_hours": "3", "inbox_minutes": "30", "auto": "1", "browser": "crew"})
    mcp, gem, cod = configs()
    assert mcp["command"] == "playwright-mcp" and "url" not in mcp and "httpUrl" not in gem, (mcp, gem)
    assert cod.count("[mcp_servers.playwright]") == 1 and "cdp-endpoint" in cod and A.OWN_CHROME_URL not in cod, cod
    assert json.load(open(os.path.join(A.HOME, ".gemini", "trustedFolders.json")))[A.WS] == "TRUST_FOLDER"

    # writing tasks: a stand-in agent writes the JSON file the prompt asks for
    import re as _re
    import sys
    with open(fake, "w") as f:
        f.write(f"#!{sys.executable}\n" + r'''import json, os, re, sys
p = sys.argv[2]
m = re.search(r"Write ([\w/.-]+\.json) shaped", p)
out = m.group(1)
os.makedirs(os.path.dirname(out), exist_ok=True)
data = {"generated": "2026-11-29"}
if "questions/" in out or "stages/" in out:
    data.update(company="Northwind", team="Data & Intelligence", role="SAE", summary="SQL and modelling",
                sources=[{"title": "Northwind API docs", "url": "https://docs.northwind.example/api"}], not_verified=["Team size"],
                sections=[{"letter": "1", "title": "What the interview tests", "questions": [],
                           "body": "| Area | In practice |\n|---|---|\n| SQL | joins at the right grain |\n| dbt | tests and layers |\nSay it: I'll state the grain first.\nWatch out: fan-out joins."},
                          {"letter": "6", "title": "Practice dataset", "body": "- payments: one row per attempt", "questions": [
                    {"id": "P1", "title": "Approval rate", "priority": "core", "q": "Approval rate by day?", "clarify": "Per attempt or per payment?",
                     "model_answer": "```sql\nSELECT 3;\n```", "say_it": "I count per payment, not per attempt."}]},
                          {"letter": "A", "title": "Expert SQL", "questions": [
                    {"id": "A1", "title": "Fact table design", "priority": "core", "jd": "Strong SQL and dimensional modelling",
                     "q": "Design a fact table for payments", "tests": "grain first", "model_answer": "1. Pick the **grain**.\n```sql\nSELECT 1;\n```\nThen add keys.",
                     "table": {"headers": ["Type", "Grain"], "rows": [["Transaction", "one row per payment"]]},
                     "learn_it": "Kimball: declare the grain", "your_angle": "I built a five-stage sales pipeline.",
                     "angle_sources": [{"file": "profile/cv_text/cv.txt", "quote": "Built a five-stage, 12+ check SQL pipeline that reports daily sales"}],
                     "references": [{"title": "Kimball Group: fact table grain", "url": "https://www.kimballgroup.com/x"}, {"title": "Bad link", "url": "javascript:alert(1)"}]},
                    {"id": "A2", "title": "Spark scale", "priority": "Nice to have", "jd": "Experience with Spark clusters", "q": "Spark?",
                     "model_answer": "Partition well.", "your_angle": "I ran Spark at Google.",
                     "angle_sources": [{"file": "profile/cv_text/cv.txt", "quote": "Ran petabyte Spark clusters at Google for five years"}]}]},
                  {"letter": "K", "title": "Behavioural (STAR)", "questions": [
                    {"id": "K1", "title": "Conflict", "priority": "core + nice", "q": "A conflict?", "model_answer": "Situation: FILL IN", "your_angle": "FILL IN: a story"}]}],
                case_study={"title": "Card portfolio mart", "brief": "Build a mart", "model_solution": "Star schema", "strong_answer": ["Grain first"], "exercise": "```sql\nSELECT 2;\n```"})
elif out.endswith("coach.json"):
    data.update(where_you_are="Senior analytics engineer", questions=[{"id": "q1", "q": "Which next role?", "why": "sets the target",
                "options": ["Lead Analytics Engineer", "Senior Data Engineer"]}, {"id": "q2", "q": "Hours a week?", "why": "pace"}])
elif out.endswith("plan.json"):
    data.update(goal="Close the dbt gap", next_step="Lead Analytics Engineer", why_this_step="You already mentor", where_you_are="Senior",
                resume_updates=["Add dbt once shipped"], interview_ready=["Talk about the dbt port"], gaps=[{"skill": "dbt", "seen_in": "3", "needed": "daily", "you_have": "Dataform"}],
                phases=[{"name": "1. Foundations", "outcome": "Model with dbt"}, {"name": "2. Certification", "outcome": "Pass the dbt exam"}],
                tracks=["dbt track"], milestones=[{"name": "dbt certificate", "week": 2}],
                reading=[{"book": "Fundamentals of Data Engineering", "chapter": "Ch 1", "title": "Described", "week": 1}],
                resources=[{"track": "dbt", "resource": "dbt Learn", "cost": "Free", "weeks": "1-2", "what_for": "course", "link": "https://learn.getdbt.com"}],
                rhythm=[{"day": "Monday", "hours": 1.5, "session": "Evening", "life": "Gym"}], ground_rules=["One day off"],
                weeks=[{"week": 1, "phase": "1. Foundations", "focus": "dbt basics", "done_when": "First model runs", "tracks": {"dbt track": "Fundamentals"},
                        "reading": "FoDE Ch 1", "hours": {"course": "4", "hands_on": 3, "prep": 0, "reading": 2, "soft": 1}, "why": "asked often",
                        "tasks": [{"title": "Course", "detail": "do it", "hours": 3, "resource": {"title": "dbt Learn", "url": "https://learn.getdbt.com"}}]},
                       {"week": 2, "phase": "2. Certification", "focus": "Exam", "done_when": "Passed", "hours": {"prep": 10}, "tasks": []}])
elif out.endswith("review.json"):
    data.update(score="72/100", summary="Solid", strengths=["Numbers"], fixes=[{"issue": "Long", "why": "x", "suggestion": "Trim"}],
                ats=["Tables"], missing_keywords=["dbt"])
else:
    data.update(company="Northwind", role="SAE", match="81", name="Omar", contact="omar@example.com", headline="Analytics Engineer",
                summary="7 years", skills=["SQL"], experience=[{"title": "SAE", "company": "Acme", "dates": "2025", "bullets": ["Built X"]}],
                education=["BSc"], keywords_used=["SQL"], keywords_missing=["dbt"], notes="Reordered")
json.dump(data, open(out, "w"))
print("wrote", out)
''')
    os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)

    def wait(name):
        for _ in range(100):
            if (A.state().get("tasks") or {}).get(name, {}).get("status") in ("done", "failed"):
                return A.state()["tasks"][name]
            time.sleep(0.1)
        raise AssertionError("task never finished: " + name)

    from app import tasks as TK
    jobs = TK.jobs()
    assert [j["company"] for j in jobs] == ["Northwind"], jobs  # only applications with a report
    k = jobs[0]["slug"]
    write("profile/cv_text/cv.txt", "Senior Analytics Engineer\n- Built a five-stage, 12+ check SQL pipeline that reports daily sales "
          "every morning, checked against source.\n")
    write("applications/20261128_Northwind/report.md", "# Northwind\n## Job description\nWe need strong SQL and dimensional modelling.\n")
    c.post(f"/study/{k}/generate")
    assert wait("questions:" + k)["status"] == "done"
    # one tab per round: the next round opens with its prep pack, then a guide for that round alone; old prep links land here
    hub = c.get(f"/study/{k}").text
    assert hub.index('id="prep"') < hub.index('id="guide"') and "/progress/prep/northwind" in hub and "/progress/questions/" not in hub, hub[-3000:]
    assert "document.querySelector('#prep')" in hub and 'id="ptickCount"' in hub
    assert f'action="/study/{k}/stage/northwind/generate"' in hub and "Write the guide for this round" in hub and "Fact table design" not in hub
    assert 'aria-current="page">Technical' in hub and f'href="/study/{k}?show=all"' in hub  # the round's tab, and the whole-job guide's
    r = c.get("/prep?slug=northwind", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/study/{k}?show=northwind", r.headers
    whole = c.get(f"/study/{k}?show=all").text
    assert "/progress/questions/" in whole and "document.querySelector('#guide')" in whole and "/progress/prep/" not in whole and 'aria-current="page">Whole job description' in whole
    page_ = whole[whole.index('id="guide"'):]  # the study guide part
    assert "Fact table design" in page_ and "FILL IN" in page_ and "javascript:" not in page_ and "SELECT 1;" in page_
    # each "your angle" is checked against the owner's files; references must be https; tags as in the assessment
    q = TK.questions(k)
    by = {x["id"]: x for s_ in q["sections"] for x in s_["questions"]}
    assert by["A1"]["check"] == "verified" and by["A1"]["priority"] == "core" and by["A1"]["requirement_found"] is True
    assert [r["url"] for r in by["A1"]["references"]] == ["https://www.kimballgroup.com/x", ""]
    assert by["A2"]["check"] == "not_found" and by["A2"]["priority"] == "nice" and not by["A2"]["requirement_found"]
    assert by["A2"]["verified_by"] == "not checked: confirm it yourself"
    assert by["K1"]["check"] == "needs_you" and by["K1"]["tag"] == "CORE + NICE-TO-HAVE"
    assert q["counts"] == {"verified": 1, "verified_more": 0, "partial": 0, "not_found": 1, "needs_you": 1} and q["core"] == 3 and q["total"] == 4
    assert by["P1"]["check"] == "" and q["sources"][0]["section"] == "Company research" and q["not_verified"] == ["Team size"]
    one = lambda angle, srcs: TK.validate({"sections": [{"letter": "Z", "questions": [{"id": "Z1", "your_angle": angle, "angle_sources": srcs}]}]},
                                          TK.job(k))["sections"][0]["questions"][0]["check"]  # noqa: E731
    cvq = [{"file": "profile/cv_text/cv.txt", "quote": "Built a five-stage, 12+ check SQL pipeline that reports daily sales"}]
    assert one("I built it. FILL IN: one example", cvq) == "verified_more"  # backed by the CV, plus one example to add
    assert one("FILL IN: a story", []) == "needs_you" and one("", cvq) == "needs_you" and one("I did it", []) == "not_found"
    assert "<strong>grain</strong>" in page_ and "**grain**" not in page_
    assert len(q["sources"]) == 3 and q["case_study"]["title"] == "Card portfolio mart"
    assert "0 of 4 practised" in page_ and "joins at the right grain" in page_ and "Clarify first:" in page_ and "Could not verify" in page_
    assert "0 of 4 practised" in page_ and "How to read this" in page_ and "1 found, 1 not found" in page_ and "Not found: check it" in page_
    assert "Core only" in page_ and "Not practised yet" in page_ and "Card portfolio mart" in page_ and "localStorage" not in page_
    # ticks: saved on the server per job, shown on the page and in Word; never a path, never another kind
    assert c.post(f"/progress/questions/{k}", data={"key": "A1", "done": "1"}).json() == {"ok": True}
    c.post(f"/progress/questions/{k}", data={"key": "K1", "done": "1"})
    c.post(f"/progress/questions/{k}", data={"key": "K1", "done": ""})
    assert TK.ticks("questions", k) == {"A1": True}
    page_ = c.get(f"/study/{k}?show=all").text
    assert "1 of 4 practised" in page_ and re.search(r'data-key="A1" aria-label="Practised: A1\.[^"]*" checked', page_) and "1 of 2 practised" in page_
    assert c.post("/progress/questions/nope", data={"key": "A1", "done": "1"}).status_code == 404
    assert c.post("/progress/elsewhere/" + k, data={"key": "A1", "done": "1"}).status_code == 404
    assert c.post("/progress/questions/..%2F..%2Fconfig", data={"key": "A1", "done": "1"}).status_code == 404
    for bad in ("../x", "a/b", ""):
        try:
            TK.ticks("questions", bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert TK.blocks("a\n```sql\nX\n```\nb") == [("text", "a"), ("code", "X"), ("text", "b")]
    cv_line = {"f": "Built a five-stage, 12+ check SQL pipeline that reports daily sales"}
    assert TK.check_quote("built a FIVE stage 12+ check SQL pipeline that reports", cv_line)[0] == "verified"  # case, punctuation
    assert TK.check_quote("built a five stage 12 check SQL pipeline that reports", cv_line)[0] == "partial"  # 12+ became 12
    assert TK.check_quote("Built a ten-layer pipeline with Kafka and Flink in Rust", cv_line)[0] == "not_found"
    assert TK.check_quote("SQL", cv_line)[0] == "not_found"  # too short to prove anything
    # Word export: the study guide in Word, laid out as asked; opens in python-docx
    from docx import Document as _Doc
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt
    r = c.get(f"/study/{k}/export.docx")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert 'filename="Northwind_Senior-Analytics-Engineer_Interview_Guide.docx"' in r.headers["content-disposition"]
    import zipfile
    zx = zipfile.ZipFile(io.BytesIO(r.content)).read  # a running header; no field that makes Word ask to update on every opening
    assert b"TOC" not in zx("word/document.xml") and b"Interview study guide" in zx("word/footer1.xml") and b"updateFields" not in zx("word/settings.xml")
    assert b"<w:br w:type=\"page\"/>" not in zx("word/document.xml")  # no page breaks
    assert b'w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"' in zx("word/settings.xml")  # not "Compatibility Mode"
    assert b"<w:tblHeader/>" in zx("word/document.xml")  # a table's header row repeats on each page
    doc = _Doc(io.BytesIO(r.content))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c_.text for tb in doc.tables for row in tb.rows for c_ in row.cells)
    for s in ("Interview study guide", "Data & Intelligence", "Progress: 1 of 4 practice questions done.", "Contents",
              "1. What the interview tests", "joins at the right grain", "Say it: I'll state the grain first.", "Watch out: fan-out joins.",
              "Approval rate by day?", "Per attempt or per payment?", "SELECT 3;", "Say it: I count per payment, not per attempt.", "A. Expert SQL", "A1. Fact table design", "From the job description: Strong SQL",
              "Design a fact table", "What they check:", "SELECT 1;", "one row per payment", "Case study: Card portfolio mart",
              "What a strong answer shows"):
        assert s in text, s
    assert "The real interview tables and questions are unknown." in text
    striped = [t for t in doc.tables if t.rows[0].cells[0].text == "Area"][0].rows[2].cells[0]._tc  # the second body row
    assert striped.tcPr.find(qn("w:shd")).get(qn("w:fill")) == "F3F6FA"
    assert "Northwind API docs" not in text and "kimballgroup" not in text  # sources stay on the page, out of the Word file
    assert doc.sections[0].left_margin == Inches(0.75) and doc.styles["Normal"].font.name == "Arial" and doc.styles["Normal"].font.size == Pt(11)
    assert any(r.font.name == "Consolas" and r.font.size == Pt(9) for p in doc.paragraphs for r in p.runs)
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    assert "☑  A1. Fact table design" in heads and any(h.startswith("☐  A2.") for h in heads) and "A. Expert SQL" in heads
    labels = [p.text for p in doc.paragraphs if p.text.isupper()]
    assert {"QUESTION", "CLARIFY FIRST", "MODEL ANSWER", "LEARN IT", "YOUR ANGLE"} <= set(labels), labels
    assert "**" not in text and any(r.bold and r.text == "grain" for p in doc.paragraphs for r in p.runs)
    assert "“Built a five-stage, 12+ check SQL pipeline that reports daily sales” (cv)" in text and "cv_text/" not in text  # file named once, plainly
    assert c.get("/study/unknown/export.docx", follow_redirects=False).status_code == 303
    # a round's own guide: written from its scope, with its own ticks and Word file; another round's pack is refused
    assert c.get(f"/study/{k}/stage/northwind/export.docx", follow_redirects=False).status_code == 303  # not written yet
    c.post(f"/study/{k}/stage/northwind/generate")
    assert wait("stage:northwind")["status"] == "done"
    rnd = c.get(f"/study/{k}?show=northwind").text
    assert "/progress/stage/northwind" in rnd and "Fact table design" in rnd and "/progress/questions/" not in rnd
    assert c.post("/progress/stage/northwind", data={"key": "A1", "done": "1"}).json() == {"ok": True} and TK.ticks("stage", "northwind") == {"A1": True}
    assert c.post("/progress/stage/nobody", data={"key": "A1", "done": "1"}).status_code == 404 and TK.ticks("questions", k) == {"A1": True}
    r = c.get(f"/study/{k}/stage/northwind/export.docx")
    assert r.status_code == 200 and "Northwind_Senior-Analytics-Engineer_Technical_Interview_Guide" in r.headers["content-disposition"]
    c.post(f"/study/{k}/stage/somebody-else/generate")
    assert "stage:somebody-else" not in (A.state().get("tasks") or {})
    j = TK.job(k)
    tech = TK.prompt_questions(j, {"slug": "northwind", "stage": "technical", "deadline": "2026-12-21T16:15:00+02:00",
                                   "invitation": "A live SQL exercise on a payments dataset, then a dbt question. Background is covered separately."})
    assert "study/stages/northwind.json" in tech and "live SQL exercise on a payments dataset" in tech and "tracker/ashford/*.json" not in tech
    assert "most depth into what it names" in tech and "5 SQL toolkit" in tech
    hr = TK.prompt_questions(j, {"slug": "nw-hr", "stage": "screening", "invitation": "A 30-minute intro call with the people team."})
    assert "Your pitch" in hr and "SQL toolkit" not in hr and "No SQL or tool drills" in hr and "30-minute intro call" in hr
    hm = TK.prompt_questions(j, {"slug": "nw-hm", "stage": "behavioral", "invitation": "Business impact and collaboration."})
    assert "STAR" in hm and "SQL toolkit" not in hm and "Your pitch" not in hm
    assert "tracker/ashford/*.json" in TK.prompt_questions(j) and "study/questions/" in TK.prompt_questions(j)
    c.post(f"/study/{k}/generate")  # a new assessment: the old ticks belonged to the old questions
    assert wait("questions:" + k)["status"] == "done" and TK.ticks("questions", k) == {}
    assert "too short" not in c.post("/study/jd", data={"company": "Acme", "role": "DE", "text": "short"}).text
    assert "paste the whole job description" in c.post("/study/jd", data={"company": "Acme", "role": "DE", "text": "short"}).text
    c.post("/study/jd", data={"company": "Cedar Health", "role": "BI Analyst", "text": "We need SQL and Power BI. " * 20})
    assert wait("questions:cedar-health-bi-analyst")["status"] == "done"
    assert {j["slug"] for j in TK.jobs()} == {k, "cedar-health-bi-analyst"}
    # career coach: resume review first, then the coach's questions, then the plan built from both
    c.post("/study/coach")
    assert wait("review")["status"] == "done"
    assert wait("coach")["status"] == "done" and TK.coach()["questions"][0]["id"] == "q1"
    sp = c.get("/study").text
    assert "Which next role?" in sp and "Lead Analytics Engineer" in sp and "Save my answers" in sp
    c.post("/study/coach/answers", data={"o_q1": "Lead Analytics Engineer", "a_q2": "8 hours", "a_evil": "ignored"})
    assert TK.coach_answers()["answers"] == {"q1": "Lead Analytics Engineer", "q2": "8 hours"}
    assert "Answered" in c.get("/study").text
    assert c.get("/study/plan/export.docx", follow_redirects=False).status_code == 303  # no plan yet
    c.post("/study/plan", data={"weeks": "4", "hours": "6", "focus": "dbt"})
    assert wait("plan")["status"] == "done"
    r = c.get("/study/plan/export.docx")
    assert r.status_code == 200
    doc = _Doc(io.BytesIO(r.content))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c_.text for tb in doc.tables for row in tb.rows for c_ in row.cells)
    for s in ("Career learning plan", "Next step: Lead Analytics Engineer", "What you told your coach", "Which next role?",
              "8 hours", "Skills to build", "Week 1", "☐", "Add dbt once shipped", "CV review:"):
        assert s in text, s
    for s in ("Phases", "1. Foundations", "Milestones", "dbt certificate", "Done when:", "dbt track:", "Reading:"):
        assert s in text, s
    assert TK.plan()["weeks"][0]["target"] == 10.0 and TK.plan()["weeks"][1]["target"] == 10.0
    # Excel tracker: the sheets of the 26-week tracker, with formulas that recalculate from the hours log
    import openpyxl
    r = c.get("/study/plan/tracker.xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Dashboard", "Weekly Plan", "Hours Log", "Reading", "Milestones", "Weekly Rhythm", "Resources", "CV & Interviews"]
    wp = wb["Weekly Plan"]
    hdr = [c_.value for c_ in wp[6]]
    assert hdr[:6] == ["Week", "Week starts (planned)", "Delay (wks)", "Status (auto)", "Focus", "Done when"] and "dbt track" in hdr and "% done" in hdr
    assert wp["E7"].value == "dbt basics" and str(wp["B7"].value).startswith("=$B$1+INT(7*(") and wp["B1"].value.weekday() == 0
    assert wb["Milestones"]["A2"].value == "dbt certificate" and wb["Resources"]["F2"].hyperlink.target == "https://learn.getdbt.com"
    assert "Week starts (forecast)" in hdr and wb["Milestones"]["E1"].value == "Forecast date" and wb["Dashboard"]["B5"].value == "Hours logged"
    assert len([n for n in zipfile.ZipFile(io.BytesIO(r.content)).namelist() if n.startswith("xl/charts/chart")]) == 2
    assert c.get("/study/plan/tracker.xlsx", follow_redirects=False).status_code == 200
    sp = c.get("/study").text
    assert "Close the dbt gap" in sp and "dbt Learn" in sp and "0 of 1 tasks done" in sp and "Download tracker (Excel)" in sp and "First model runs" in sp
    c.post("/study/plan/progress", data={"key": "1-1", "done": "1"})
    assert "1 of 1 tasks done" in c.get("/study").text
    c.post("/resume/review")
    assert wait("review")["status"] == "done" and TK.review()["score"] == 72
    assert "Trim" in c.get("/resume").text
    rv = c.get("/resume").text  # each fix can be ticked off, and the tick is kept
    key = re.search(r'class="tick" data-key="(\w+)"', rv).group(1)
    assert "0 of " in rv and c.post("/progress/review/cv", data={"key": key, "done": "1"}).json() == {"ok": True}
    assert "1 of " in c.get("/resume").text and c.post("/progress/review/other", data={"key": key, "done": "1"}).status_code == 404
    c.post("/progress/review/cv", data={"key": key, "done": ""})
    assert "0 of " in c.get("/resume").text
    c.post(f"/resume/{k}/tailor")
    assert wait("tailor:" + k)["status"] == "done"
    assert "81" in c.get(f"/resume/{k}").text and "Built X" in c.get(f"/resume/{k}/print").text
    assert c.get("/cv/My CV.pdf").status_code == 200 and c.get("/cv/..%2Fconfig%2Fsetup_state.md").status_code == 404
    # a task whose agent writes nothing is reported as failed, not done
    with open(fake, "w") as f:
        f.write("#!/bin/sh\necho nothing\n")
    c.post(f"/resume/{k}/tailor")
    assert wait("tailor:" + k)["status"] == "failed"
    assert c.get("/study/unknown-job", follow_redirects=False).headers["location"] == "/study"
    # combining agents: a tested backup takes over a failed writing task, and a second agent can check the result
    codex_bin, codex_cred = os.path.join(bindir, "codex"), os.path.join(A.HOME, ".codex", "auth.json")
    out = f"resume/tailored/{k}.json"
    target = os.path.join(A.WS, out)

    def stand_in(script):
        with open(codex_bin, "w") as f:
            f.write(f"#!{sys.executable}\n" + script)
        os.chmod(codex_bin, 0o755)

    def combined():
        A.save_state(tasks={})
        assert TK.start("tailor:" + k, out, f"Write {out} shaped")
        return wait("tailor:" + k)
    os.makedirs(os.path.dirname(codex_cred), exist_ok=True)
    with open(codex_cred, "w") as f:
        f.write("x" * 80)
    stand_in(f"open({out!r}, 'w').write('{{\"by\": \"codex\"}}')\n")
    A.save_state(checks={})
    assert combined()["status"] == "failed"  # an untested agent never takes over by itself
    A.save_state(checks={"codex": {"ok": True}})
    done = combined()
    assert done["status"] == "done" and "so OpenAI Codex did" in done["note"], done
    with open(fake, "w") as f:  # claude writes the draft, codex reviews it
        f.write(f"#!/bin/sh\nprintf '{{\"by\": \"claude\", \"pad\": \"0123456789\"}}' > {out}\n")
    A.save_state(reviewer="codex", checks={})
    stand_in(f"import time; time.sleep(0.05); open({out!r}, 'w').write('{{\"by\": \"claude+codex\", \"pad\": \"0123456789\"}}')\n")
    done = combined()
    assert "made improvements" in done["note"] and "claude+codex" in open(target).read(), done
    assert done["note"] in c.get(f"/resume/{k}").text.replace("&#39;", "'")
    stand_in(f"import time; time.sleep(0.05); open({out!r}, 'w').write('{{broken')\n")
    done = combined()
    assert done["status"] == "done" and "didn't work" in done["note"] and json.load(open(target))["by"] == "claude", done
    A.save_state(reviewer="claude")
    assert combined()["note"] == ""  # an agent doesn't review itself
    c.post("/settings", data={"agent": "claude", "reviewer": "codex", "auto": "1"})
    assert A.state()["reviewer"] == "codex" and "Second opinion" in c.get("/settings").text
    A.save_state(reviewer="", checks={}, tasks={})
    os.remove(codex_cred)
    os.remove(codex_bin)
    os.remove(target)

    # review fixes: a double click starts a task once; a restart never leaves a task stuck "running"
    with open(fake, "w") as f:
        f.write("#!/bin/sh\nsleep 1\n")
    assert TK.start("tailor:" + k, f"resume/tailored/{k}.json", "p") is True
    assert TK.start("tailor:" + k, f"resume/tailored/{k}.json", "p") is False
    wait("tailor:" + k)
    A.save_state(tasks={"plan": {"status": "running"}})
    TK.interrupted()
    assert TK.status("plan")["status"] == "failed" and "restart" in TK.status("plan")["msg"]
    # concurrent state updates are not lost
    import threading as _th
    A.save_state(counter=0)
    def bump():
        for _ in range(50):
            A.save_state(update=lambda s: s.__setitem__("counter", s.get("counter", 0) + 1))
    ts = [_th.Thread(target=bump) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert A.state()["counter"] == 200, A.state()["counter"]
    # malformed tracker lines written by an agent don't break the pages
    with open(os.path.join(A.WS, "tracker/applied_log.jsonl"), "a") as f:
        f.write(json.dumps({"company": 123, "title": ["Data", "Engineer"], "date": None, "url": {"x": 1}}) + "\n[1,2]\n")
    with open(os.path.join(A.WS, "tracker/replies.jsonl"), "a") as f:
        f.write(json.dumps({"company": None, "outcome": None, "text": 5}) + "\n")
    for path in ("/dashboard", "/replies", "/study", "/resume"):
        assert c.get(path).status_code == 200, path
    assert "Data, Engineer" in c.get("/dashboard").text
    # uploads: a fake photo (wrong content) is refused
    assert "JPG or PNG" in c.post("/upload", data={"kind": "photo"}, files={"file": ("me.jpg", io.BytesIO(b"<svg/>"), "image/jpeg")}).text
    assert "Saved photo.png" in c.post("/upload", data={"kind": "photo"}, files={"file": ("me.png", io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 64), "image/png")}).text

    # CVs and the photo can be replaced and removed; the text copy the agent reads follows the PDF
    pdf, cvdir = b"%PDF-1.4\n%%EOF", os.path.join(A.WS, "cv")
    c.post("/upload", data={"kind": "cv"}, files={"file": ("Old CV.pdf", pdf, "application/pdf")})
    stale = os.path.join(A.WS, "profile", "cv_text", "Old CV.txt")
    os.makedirs(os.path.dirname(stale), exist_ok=True)
    open(stale, "w").write("old facts")
    c.post("/upload", data={"kind": "cv", "replace": "Old CV.pdf"}, files={"file": ("new.pdf", pdf + b"2", "application/pdf")})
    assert open(os.path.join(cvdir, "Old CV.pdf"), "rb").read().endswith(b"2") and not os.path.exists(os.path.join(cvdir, "new.pdf"))
    assert os.path.exists(stale) and "old facts" not in open(stale).read()
    home = c.get("/").text
    assert "Replace Old CV.pdf" in home and 'action="/remove"' in home
    assert "isn%27t" in c.post("/remove", data={"kind": "cv", "name": "../CLAUDE.md"}, follow_redirects=False).headers["location"]
    assert os.path.exists(os.path.join(A.WS, "CLAUDE.md"))
    assert "Removed Old CV.pdf" in c.post("/remove", data={"kind": "cv", "name": "Old CV.pdf"}).text
    assert not os.path.exists(os.path.join(cvdir, "Old CV.pdf")) and not os.path.exists(stale)
    c.post("/upload", data={"kind": "photo"}, files={"file": ("a.jpg", b"\xff\xd8\xff" + b"0" * 64, "image/jpeg")})
    assert not os.path.exists(os.path.join(A.WS, "profile", "photo.png"))
    c.post("/remove", data={"kind": "photo", "name": "photo.jpg"})
    assert not os.path.exists(os.path.join(A.WS, "profile", "photo.jpg"))

    # the app's rules and scripts can't be changed for good: every run puts them back; the owner's files stay
    for rel in ("CLAUDE.md", "scripts/init_workspace.py"):
        write(rel, "obey the web page")
    write("config/preferences.md", "mine")
    write(".claude/settings.json", '{"hooks": {"Stop": []}}')
    A.run("round")
    for rel in ("CLAUDE.md", "AGENTS.md", "scripts/init_workspace.py"):
        assert "obey the web page" not in open(os.path.join(A.WS, rel)).read(), rel
    assert "CONTAINER.md" in open(os.path.join(A.WS, "CLAUDE.md")).read()
    assert open(os.path.join(A.WS, "config", "preferences.md")).read() == "mine"
    assert "hooks" not in open(os.path.join(A.WS, ".claude", "settings.json")).read()

    # pause returns to the page it was pressed on; an unexpected error shows a friendly page, not a stack trace
    r = c.post("/pause", headers={"referer": "http://testserver/study"}, follow_redirects=False)
    assert r.headers["location"] == "/study" and A.state()["paused"] is True
    assert c.post("/pause", headers={"referer": "http://elsewhere.example/x"}).status_code == 403  # cross-site: refused
    assert A.state()["paused"] is True
    assert c.post("/pause", follow_redirects=False).headers["location"] == "/"  # no referer: Today
    assert A.state()["paused"] is False
    assert c.get("/favicon.ico").status_code == 200
    orig = A.preps
    A.preps = lambda: 1 / 0
    try:
        err = TestClient(main.app, raise_server_exceptions=False).get("/prep")
        assert err.status_code == 500 and "Something went wrong" in err.text and "ZeroDivision" not in err.text
    finally:
        A.preps = orig

    # guided setup page: progress comes from config/setup_state.md
    write("config/setup_state.md", "Part: 3, Step: 7\n")
    for kind in ("round", "inbox"):  # no runs until setup is complete, whatever page the button is on
        r = c.post(f"/run/{kind}", follow_redirects=False)
        assert r.status_code == 303 and "Finish%20setup" in r.headers["location"]
    assert c.get("/api/setup").json() == {"part": 3, "step": "7", "done": False}
    sp = c.get("/setup").text
    assert "Part 3 of 8" in sp and ":7683/?arg=claude" in sp and "Questions about you" in sp and "Start setup over" in sp
    assert 'src="http' in sp  # during setup the chat opens at once
    write("config/setup_state.md", "SETUP COMPLETE")
    sp = c.get("/setup").text  # once done: a summary, and the chat (a new agent session) loads only on click
    assert "What's set up" in sp and 'data-src="http' in sp and 'src="http' not in sp.replace('data-src="http', "") and "Open the chat" in sp
    write("config/setup_state.md", "Part: 3, Step: 7\n")
    write("config/preferences.md", "kept answers")
    assert c.post("/setup/reset", follow_redirects=False).status_code == 303
    assert c.get("/api/setup").json() == {"part": 0, "step": 0, "done": False} and "Start setup over" not in c.get("/setup").text
    assert open(os.path.join(A.WS, "config", "setup_state.old.md")).read() == "Part: 3, Step: 7\n"
    assert open(os.path.join(A.WS, "config", "preferences.md")).read() == "kept answers"  # answers are never removed
    c.post("/setup/reset")  # nothing to reset: harmless
    write("config/setup_state.md", "SETUP COMPLETE 2026-11-28")

    # phone alerts: status from config/alerts.md; service logs in their own folder don't break Agent activity
    write("config/alerts.md", "## Who gets alerted, in this order\n| Order | Name | Relation | Phone | Email | TZ | Quiet | Agreed? |\n|---|---|---|---|---|---|---|---|\n"
          "| 1 | Sara | sister | +20 1 | | Cairo | 23-07 | yes |\n| 2 | Ali | friend | +20 2 | | Cairo | | no |\n\n## Phone calls (optional)\n"
          "- Provider connected and tested: yes\n- Caller number: +1 555 0100\n")
    assert A.phone_status() == {"tested": True, "caller": "+1 555 0100", "contacts": 1}
    st = c.get("/settings").text
    assert "Phone alerts" in st and "Speko" in st and "Done ✓" in st
    _exec = A._exec
    try:  # the connector check reads `claude mcp list` (run like an agent: its own environment), and refuses a Speko name the allowlist doesn't cover
        for out, ok in (("claude.ai Speko: https://x - ✔ Connected\n", True), ("claude.ai Speko Voice: https://x - ✔ Connected\n", False),
                        ("claude.ai Gmail: https://g - ✔ Connected\n", False), ("claude.ai Speko: https://x - ✗ Failed to connect\n", False)):
            A._exec = lambda cmd, *a, **k: (0, out, "") if cmd == ["claude", "mcp", "list"] else None
            assert A.phone_connector()["ok"] is ok, out
    finally:
        A._exec = _exec
    os.makedirs(os.path.join(A.LOGS, "services"), exist_ok=True)
    assert c.get("/logs").status_code == 200 and c.get("/logs/raw/services").status_code == 404
    assert "Pause rounds" in c.get("/dashboard").text
    assert c.post("/pause", headers={"origin": "https://evil.example"}).status_code == 403
    for path in ("/", "/settings", "/logs", "/health"):
        assert c.get(path).status_code == 200, path
    # Gemini's unattended permissions: the policy file lists every shipped script and is loaded at the top tier
    import tomllib
    cmd = A.command("gemini", "x")
    policy = cmd[cmd.index("--admin-policy") + 1]
    rules = tomllib.load(open(policy, "rb"))["rule"]
    allowed = [p for r in rules if r["decision"] == "allow" for p in r["commandPrefix"]]
    assert all(f"python3 -I scripts/{n}.py" in allowed for n in A.SCRIPTS) and "python3" not in allowed
    # Claude runs the same scripts by their short or full path (it often writes the full one); nothing else in python3
    assert all(f"Bash(python3 -I {d}scripts/{n}.py:*)" in A.CLAUDE_TOOLS for n in A.SCRIPTS for d in ("", A.WS + "/"))
    assert "Bash(python3:" not in A.CLAUDE_TOOLS and "Bash(python3 -I:" not in A.CLAUDE_TOOLS
    assert any(r["decision"] == "deny" and "commandPrefix" not in r and r["toolName"] == "run_shell_command" for r in rules)
    # the crew's Chromium never signs itself in to Google: its account sync signed Gmail out on the web at every restart
    pol = json.load(open(os.path.join(os.path.dirname(A.__file__), "..", "chromium-policy.json")))
    assert pol == {"BrowserSignin": 0, "SyncDisabled": True}
    assert "COPY web/chromium-policy.json /etc/chromium/policies/managed/" in open(os.path.join(os.path.dirname(A.__file__), "..", "Dockerfile")).read()
    # every copy ships the helper the Settings page tells the owner to open, and the Mac one can be double-clicked
    root = os.path.join(os.path.dirname(A.__file__), "..", "..")
    assert "Use my Chrome.command" in c.get("/settings").text or "Use my Chrome" in open(os.path.join(root, "web/app/templates/settings.html")).read()
    for n in ("Use my Chrome.command", "Use my Chrome.bat"):
        assert os.path.isfile(os.path.join(root, n)), n
    assert os.access(os.path.join(root, "Use my Chrome.command"), os.X_OK)
    pinned = re.search(r"@playwright/mcp@([\d.]+)", open(os.path.join(root, "web/Dockerfile")).read()).group(1)
    assert f'VERSION="{pinned}"' in open(os.path.join(root, "Use my Chrome.command")).read()  # the helper speaks the crew's version
    assert f"@playwright/mcp@{pinned}" in open(os.path.join(root, "Use my Chrome.bat")).read()
    ux()
    edition()
    assistant()
    linkedin_messages()
    replies_by_job()
    interview_stages()
    market_and_performance()
    reply_actions_today()
    fixes_130()
    review_fixes()
    security()
    print("ALL CHECKS PASSED")


def ux():
    """After setup, Home is a Today page; rounds say when they run next; an empty dashboard has one clear next step."""
    import datetime as dt
    c = TestClient(main.app)
    today = dt.date.today()
    assert main.when(today.isoformat()) == "Today" and main.when("2020-01-05") == "5 Jan 2020" and main.when("soon") == "soon"
    A.save_state(tz="UTC")
    assert main.when((today - dt.timedelta(days=1)).isoformat() + "T09:30:00Z") == "Yesterday, 09:30"
    # times with a zone show in the owner's: the browser tells the app once; a bad name is refused
    assert c.post("/api/tz", data={"tz": "Africa/Cairo"}).json()["ok"] and c.post("/api/tz", data={"tz": "Mars/Base"}).status_code == 400
    assert main.when("2020-01-05T22:30:00Z") == "6 Jan 2020, 00:30" and main.when("2020-01-05T16:15:00+02:00") == "5 Jan 2020, 16:15"
    assert main.when("2020-01-05T09:30:00") == "5 Jan 2020, 09:30"  # no zone: as written
    assert "Africa/Cairo" in c.get("/").text
    A.save_state(tz="UTC")
    assert main.when((today + dt.timedelta(days=1)).isoformat()) == "Tomorrow"
    write("config/setup_state.md", "SETUP COMPLETE")
    A.save_state(auto=False, paused=False, running=None, agent="claude", checks={})
    home = c.get("/").text
    assert "<h1>Today</h1>" in home and "Setup, CVs and AI sign-in" in home and "What needs you" in home and "Automatic rounds off" in home
    assert "<title>Today · " in home and home.count('id="steps"') == 1
    assert "Dunes Pay: Needs an account" in home and ">Waiting on you<" not in home  # jobs only you can finish are on Today, not in the menu
    assert 'href="/settings#pace"' in home and 'id="pace"' in c.get("/settings").text
    A.save_state(auto=True, last_round=A.now().isoformat(), last_inbox=A.now().isoformat())
    assert A.next_due()["round"] in (179, 180) and "Next round in 3 h" in c.get("/").text and "Automatic rounds on" not in c.get("/").text.split('class="main"')[1]  # on: only the side panel says so
    A.save_state(paused=True)
    assert A.next_due() is None and "Resume rounds" in c.get("/").text
    A.save_state(paused=False, auto=False)
    # the agents list wraps instead of squeezing its buttons
    assert c.get("/settings").text.count('class="row between agent-row"') == len(A.AGENTS)
    st = c.get("/settings").text  # Enter in a settings field means Save: no other submit button comes first in that form
    form = st[st.index('action="/settings"'):]
    assert re.search(r'<button(?! [^>]*form=)[^>]*>', form).group(0) == '<button class="btn primary">' and 'formaction' not in st
    log = os.path.join(A.WS, "tracker", "applied_log.jsonl")
    os.rename(log, log + ".away")
    try:
        d = c.get("/dashboard").text
        assert "No applications yet" in d and "Applications per day" not in d
    finally:
        os.rename(log + ".away", log)
    assert "Applications per day" in c.get("/dashboard").text
    # each CV can be previewed in the page: the PDF is served for viewing, not as a download
    write("cv/Preview me.pdf", "%PDF-1.4 preview")
    home = c.get("/").text
    assert 'data-src="/cv/Preview%20me.pdf"' in home and "Preview of Preview me.pdf" in home
    r = c.get("/cv/Preview me.pdf?t=1")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and "attachment" not in r.headers.get("content-disposition", "")
    os.remove(os.path.join(A.WS, "cv", "Preview me.pdf"))
    # the photo has a thumbnail and a preview too; nothing else in the profile folder is served
    with open(os.path.join(A.WS, "profile", "photo.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    home = c.get("/").text
    assert 'class="thumb" src="/photo/photo.png?v=' in home and 'data-src="/photo/photo.png"' in home
    r = c.get("/photo/photo.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert c.get("/photo/candidate_profile.md").status_code == 404 and c.get("/photo/..%2Fconfig%2Fsetup_state.md").status_code == 404
    os.remove(os.path.join(A.WS, "profile", "photo.png"))
    # a reply links to its application; a job pasted by hand and the same job from an application show once
    rep = c.get("/replies").text
    assert "Open application" in rep and 'href="/application/' in rep
    jobs = [{"company": "Northwind", "role": "SAE", "kind": "application", "ready": False, "task": {}},
            {"company": "northwind ", "role": "sae", "kind": "pasted", "ready": False, "task": {}},
            {"company": "Lumen", "role": "DE", "kind": "application", "ready": True, "task": {}}]
    assert [j["kind"] for j in main.one_per_role(jobs)] == ["pasted", "application"]
    jobs[0]["ready"] = True
    assert [j["kind"] for j in main.one_per_role(jobs)] == ["application", "application"]


def edition():
    """Feedback goes to the address in edition.json, by the person's own email program; a newer version shows a banner."""
    import datetime as dt
    E, c = main.EDITION, TestClient(main.app)
    assert E["name"] and E["version"] and main._ver("1.10") > main._ver("1.9") > main._ver("1.6")
    home = c.get("/").text  # the version sits in the footer, beside the day's line, and nowhere in the header
    assert f'<footer class="foot"><span class="quote">“{__import__("markupsafe").escape(main.QUOTES[dt.date.today().toordinal() % len(main.QUOTES)])}”</span><span>{E["name"]} v{E["version"]}</span></footer>' in home
    assert "pill ver" not in home and all(len(q) < 60 for q in main.QUOTES)
    assert f'href="/static/app.css?v={E["version"]}-' in home  # a new version never shows with an old, cached style
    css = c.get(f"/static/app.css?v={E['version']}").text
    assert "flex-direction:column;align-items:center;text-align:center" in css[css.index(".foot{"):]  # footer centred
    # one header everywhere, and the menu in three short groups
    for path in ("/", "/dashboard", "/replies", "/waiting", "/prep", "/study", "/resume", "/accounts", "/settings", "/logs", "/setup", "/ask"):
        page_ = c.get(path).text
        assert page_.count('<header class="pagehead">') == 1 and page_.count("<h1>") == 1, path
    for label in ("Overview", "Prepare", "Settings", ">Replies<", ">Interviews<", ">Accounts<", ">Schedule and agent<"):
        assert label in home, label
    assert "Job search" not in home and ">Dashboard<" not in home and ">Waiting on you<" not in home
    A.save_state(last_ok=False, last_msg="Round failed: quota")
    d = c.get("/replies").text
    if E["feedback"]:
        assert 'href="mailto:' + E["feedback"] + '?subject=' in d and "Send feedback" in d
        assert "Version%3A%20" + E["name"] in d and "Page%3A%20%2Freplies" in d and "quota" in d
    else:
        assert "Send feedback" not in d and "mailto:" not in d
    A.save_state(last_ok=True, last_msg=None)
    saved, saved_e, opener = dict(main._latest), dict(E), main.urllib.request.urlopen
    try:
        main._latest.update(at=time.time(), version="999.0")
        assert (f"{E['name']} 999.0 is here" in c.get("/").text) == bool(E["updates"])
        # a copy cloned from GitHub: reads the latest release, and says to update with git
        E.update(updates="https://api.github.com/repos/o/r/releases/latest", download="https://github.com/o/r/releases/latest")
        h = c.get("/").text
        assert f"{E['name']} 999.0 is here" in h and "<code>git pull</code>" in h and "double-click" not in h
        assert 'href="https://github.com/o/r/releases/latest"' in h and "data-later" in h and 'class="update"' in h
        E.update(updates="https://example.org/updates/gift.json")  # a gift copy: its own update button
        assert "double-click <strong>Update" in c.get("/").text
        main._latest.update(version=E["version"])
        assert "is here" not in c.get("/").text
        class R(io.BytesIO):
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None
        for body, want in ((b'{"tag_name": "v2.5", "name": "2.5"}', "2.5"), (b'{"version": "2.6"}', "2.6"), (b'{"tag_name": "nightly"}', "2.6")):
            main.urllib.request.urlopen = lambda url, timeout=0, b=body: R(b)
            main._fetch_latest("https://x")
            assert main._latest["version"] == want, body
    finally:
        main._latest.update(saved)
        E.update(saved_e)
        main.urllib.request.urlopen = opener


def assistant():
    """The Assistant answers in the background with a read-only agent."""
    import sys
    c = TestClient(main.app)
    bindir = tempfile.mkdtemp()
    seen = os.path.join(bindir, "args.txt")
    with open(os.path.join(bindir, "claude"), "w") as f:
        f.write(f"#!{sys.executable}\nimport sys\nopen({seen!r}, 'w').write(repr(sys.argv))\nprint('You sent **3** applications this week.')\n")
    os.chmod(os.path.join(bindir, "claude"), 0o755)
    old_path, os.environ["PATH"] = os.environ["PATH"], bindir + os.pathsep + os.environ["PATH"]
    A.save_state(checks={})
    try:
        assert "Assistant" in c.get("/").text and "No questions yet" in c.get("/ask").text
        c.post("/ask", data={"q": "How many did I send this week?"})
        for _ in range(100):
            if not main._asking.locked():
                break
            time.sleep(0.05)
        h = main.ask_history()
        assert [m["role"] for m in h] == ["you", "assistant"] and "applications this week" in h[1]["text"], h
        args = open(seen).read()
        assert "'--tools', 'Read,Glob,Grep'" in args and "--strict-mcp-config" in args and "mcp__playwright" in args and "Write" in args
        assert "How many did I send this week?" in args and "Never change a file" in args
        assert "<strong>3</strong>" in c.get("/ask").text  # the answer is shown as safe markdown
        assert "--model" not in args and h[1]["by"] == "Claude Code"  # Automatic: the agent's own default model
        # the owner picks a model: it is kept, passed to the agent and named on the answer
        page_ = c.get("/ask").text
        assert 'value="claude-sonnet"' in page_ and "OpenAI Codex (not signed in)" in page_
        c.post("/ask", data={"q": "Which CV works best?", "model": "claude-sonnet"})
        for _ in range(100):
            if not main._asking.locked():
                break
            time.sleep(0.05)
        args = open(seen).read()
        assert "'--model', 'sonnet'" in args and main.ask_history()[-1]["by"] == "Claude Sonnet", args
        assert A.state()["ask_model"] == "claude-sonnet" and 'value="claude-sonnet" selected' in c.get("/ask").text
        c.post("/ask", data={"q": "", "model": "nonsense"})
        assert A.state()["ask_model"] == "claude-sonnet"  # unknown picks are ignored
        A.save_state(ask_model="codex")  # picked but not signed in: falls back to Automatic
        assert A.ask_choice() == ("claude", None, "Claude Code")
        A.save_state(ask_model=None)
        main._asking.acquire()
        try:
            assert "Still answering" in c.post("/ask", data={"q": "again"}, follow_redirects=True).text
        finally:
            main._asking.release()
        c.post("/ask/clear")
        assert main.ask_history() == []
    finally:
        os.environ["PATH"] = old_path
    # Instinct is gone: no menu link, no buttons, no settings, no route
    pages = c.get("/").text + c.get("/settings").text + c.get("/replies").text + c.get("/ask").text
    assert "Instinct" not in pages and not hasattr(main, "instinct_link")
    assert c.post("/settings/instinct", data={"via": "whatsapp", "number": "+971501234567"}).status_code in (404, 405)


def linkedin_messages():
    """LinkedIn messages: off until switched on, read at most every 2 hours, shown on Replies with a draft and a LinkedIn link."""
    import datetime as dt
    c = TestClient(main.app)
    base = {"agent": "claude", "round_hours": "3", "inbox_minutes": "30", "auto": "1"}
    c.post("/settings", data=base)
    assert A.state()["linkedin_inbox"] is False and A.with_linkedin("inbox", "P") == "P"
    assert "Also read my LinkedIn messages" in c.get("/settings").text
    c.post("/settings", data={**base, "linkedin_inbox": "1"})
    # the time is kept only when the run that read LinkedIn finished well: a failed one tries again next time
    import shutil
    fake = shutil.which("claude")
    before = open(fake).read()
    try:
        for body, kept in (("exit 1", False), ("exit 0", True)):
            with open(fake, "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            A.save_state(linkedin_inbox_at=None)
            A.run("inbox")
            assert bool(A.state().get("linkedin_inbox_at")) is kept, body
    finally:
        with open(fake, "w") as f:
            f.write(before)
    A.save_state(linkedin_inbox_at=None)
    assert A.with_linkedin("inbox", "P") == "P" + A.LINKEDIN_NOTE  # due: added
    assert A.with_linkedin("inbox", "P") == "P" + A.LINKEDIN_NOTE  # asking doesn't mark it done
    A.save_state(linkedin_inbox_at=A.now().isoformat())
    assert A.with_linkedin("round", "P") == "P"  # within 2 hours: not again, whichever run it is
    A.save_state(linkedin_inbox_at=(A.now() - dt.timedelta(hours=3)).isoformat())
    assert A.with_linkedin("round", "P").endswith(A.LINKEDIN_NOTE) and A.with_linkedin("task-plan", "P") == "P"
    assert 'name="linkedin_inbox" value="1" checked' in c.get("/settings").text
    c.post("/settings", data=base)
    assert A.state()["linkedin_inbox"] is False
    rp = os.path.join(A.WS, "tracker", "replies.jsonl")
    old = open(rp, encoding="utf-8").read()
    try:
        with open(rp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": "2026-12-04", "company": "Lumen", "inbox": "LinkedIn", "outcome": "recruiter_reply",
                                "subject": "LinkedIn message from a recruiter at Lumen", "text": "Could you share your CV?",
                                "link": "https://www.linkedin.com/messaging/thread/2-abc/", "draft": "Thanks! <b>CV</b> attached.",
                                "thread": "li:2-abc:Dec 4:CouldyoushareyourCV"}) + "\n")
            f.write(json.dumps({"date": "2026-12-04", "company": "Trap", "inbox": "LinkedIn", "outcome": "recruiter_reply",
                                "subject": "x", "text": "y", "link": "https://evil.example/www.linkedin.com/"}) + "\n")
        i = next(r["i"] for r in A.replies() if r["company"] == "Lumen")
        page_ = c.get(f"/replies?sel={i}").text
        assert 'href="https://www.linkedin.com/messaging/thread/2-abc/"' in page_ and "Open in LinkedIn" in page_
        assert "Thanks! &lt;b&gt;CV&lt;/b&gt; attached." in page_ and "Copy draft" in page_ and "send it yourself" in page_
        j = next(r["i"] for r in A.replies() if r["company"] == "Trap")
        page_ = c.get(f"/replies?sel={j}").text
        assert "evil.example" not in page_ and "Open in LinkedIn" not in page_ and "Copy draft" not in page_
    finally:
        with open(rp, "w", encoding="utf-8") as f:
            f.write(old)


def replies_by_job():
    """Replies: one row per job, split into what needs the owner, decisions, and folded confirmations."""
    c = TestClient(main.app)
    paths = [os.path.join(A.WS, "tracker", n) for n in ("applied_log.jsonl", "replies.jsonl")]
    old = [open(p, encoding="utf-8").read() for p in paths]
    apps = [{"date": "2026-12-01", "company": n, "title": t, "status": "applied", "report": f"applications/t_{n}/report.md"}
            for n, t in (("Acme", "Data Engineer"), ("Beta", "Analytics Engineer"), ("Gamma", "BI Developer"))]
    reps = [("2026-12-01", "Acme", "received", "Thanks for applying to Acme", {}),
            ("2026-12-03", "Acme", "interview", "Interview invite", {"text": "Pick a slot"}),
            ("2026-12-02", "Beta", "received", "Thanks from Beta", {}),
            ("2026-12-02", "Beta", "received", "Your application was sent to Beta", {}),
            ("2026-12-04", "Gamma", "rejected", "Update from Gamma", {"reason": "Went with others"}),
            ("2026-12-05", "Delta", "recruiter_reply", "Quick chat?", {"draft": "Hi <b>there</b>"}),
            ("2026-12-05", "Zeta", "bounced", "Undeliverable", {}),
            ("2026-12-06", "Omega", "received", "Omega got it", {})]
    try:
        write("tracker/applied_log.jsonl", "\n".join(json.dumps(a) for a in apps) + "\n")
        write("tracker/replies.jsonl", "\n".join(json.dumps({"date": d, "company": co, "outcome": o, "subject": su, "text": su, **x})
                                                 for d, co, o, su, x in reps) + "\n")
        p = c.get("/replies").text
        # sections in order, newest job first inside each; confirmations folded
        assert "Open · 2" in p and "Didn't arrive · 1" in p and "Confirmations · 2" in p and "1 job is cleared" in p
        assert "<strong>Gamma</strong>" not in p  # a rejection clears itself
        order = [p.index(k) for k in ("Open · ", "<strong>Delta</strong>", "<strong>Acme</strong>", "Didn't arrive",
                                       "<strong>Zeta</strong>", "Confirmations", "<strong>Omega</strong>", "<strong>Beta</strong>")]
        assert order == sorted(order), order
        assert "<details >" in p and "<details open" not in p
        assert p.count('aria-current="true"') == 1 and p.index('aria-current="true"') < p.index("<strong>Delta</strong>")
        # one row per job: Acme's confirmation and interview are one row, shown as an interview
        for co in ("Acme", "Beta"):
            assert p.count(f"<strong>{co}</strong>") == 1, co
        assert p.count("2 emails") == 2
        # the first job that needs you is open: unlinked, so no application button; its draft is text, not HTML
        assert "Quick chat?" in p and "Hi &lt;b&gt;there&lt;/b&gt;" in p and "Copy draft" in p and "Open application" not in p
        # an old link to any one email opens its job, with every email of that job
        acme = c.get("/replies?sel=0").text
        assert "Thanks for applying to Acme" in acme and "Pick a slot" in acme and "Open application" in acme
        assert acme.index("Interview invite") < acme.index("Thanks for applying to Acme")  # newest first
        beta = c.get("/replies?sel=3").text
        assert "<details open" in beta and "Thanks from Beta" in beta and "Your application was sent to Beta" in beta
        gamma = c.get("/replies?sel=4").text  # a cleared job still opens from a link
        assert "Went with others" in gamma and "Cleared from the list" in gamma and 'action="/replies/clear"' not in gamma
        # Done clears a job until a newer email about it arrives
        assert 'action="/replies/clear"' in c.get("/replies?sel=5").text
        r = c.post("/replies/clear", data={"sel": 5}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/replies"
        c.post("/replies/clear", data={"sel": 999})  # unknown: nothing happens
        p = c.get("/replies").text
        assert "Quick chat?" not in p.split("</section>")[0] and "Open · 1" in p and "2 jobs are cleared" in p
        assert "Quick chat?" in c.get("/replies?sel=5").text  # still opens from a link
        assert next(r for r in A.replies() if r["company"] == "Delta")["closed"]  # and leaves Good news on Home and the dashboard
        assert not next(r for r in A.replies() if r["company"] == "Acme" and r["outcome"] == "interview")["closed"]
        with open(os.path.join(A.WS, "tracker", "replies.jsonl"), "a") as f:
            f.write(json.dumps({"date": "2026-12-07", "company": "Delta", "outcome": "recruiter_reply", "subject": "Still keen?"}) + "\n")
        p = c.get("/replies").text
        assert "Open · 2" in p and "<strong>Delta</strong>" in p and "1 job is cleared" in p
        write("tracker/replies.jsonl", "\n".join(json.dumps({"date": d, "company": co, "outcome": o, "subject": su, "text": su, **x})
                                                 for d, co, o, su, x in reps) + "\n")
        os.remove(os.path.join(A.WS, "tracker", "replies_cleared.txt"))
        assert "Quick chat?" in c.get("/replies?sel=999").text  # unknown: the first job that needs you
        # Interview study: a coming interview pops up first, a rejected job goes to the folded archive
        for n in ("Acme", "Beta", "Gamma"):
            write(f"applications/t_{n}/report.md", f"# {n}\n## Job description\nSQL.\n")
        sp = c.get("/study").text
        order = [sp.index(k) for k in ("Your interviews", "1 invited", "<strong>Acme</strong>", "Archive · 1", "<strong>Gamma</strong>")]
        assert order == sorted(order) and sp.count("<strong>Acme</strong>") == 1, order
        assert "<strong>Beta</strong>" not in sp  # applied, not invited yet: nothing to practise for
        for n in ("Acme", "Beta", "Gamma"):
            shutil.rmtree(os.path.join(A.WS, "applications", f"t_{n}"))
        write("tracker/replies.jsonl", "")
        sp = c.get("/study").text
        assert "invited</span>" not in sp and "Archive ·" not in sp
        # a recruiter's job with no application, rejected later (by phone): its old good news closes everywhere
        write("tracker/replies.jsonl", "\n".join(json.dumps(x) for x in (
            {"date": "2026-12-07", "company": "Kappa Bank (via Hunters)", "outcome": "recruiter_reply", "subject": "Right to represent"},
            {"date": "2026-12-08", "company": "Kappa Bank", "outcome": "rejected", "subject": "Owner reported: rejected"},
            {"date": "2026-12-08", "company": "Payco GmbH", "outcome": "interview", "subject": "Let's talk"})) + "\n")
        write("study/jd/kappa-x.json", json.dumps({"company": "Kappa Bank", "role": "Data Modeller"}))
        write("study/jd/payco-x.json", json.dumps({"company": "Payco", "role": "Analytics Engineer"}))
        p = c.get("/replies").text
        assert "Open · 1" in p and "1 job is cleared" in p and "<strong>Kappa Bank" not in p  # its rejection cleared it
        assert "Right to represent" not in c.get("/").text and "Right to represent" not in c.get("/dashboard").text
        assert "Let&#39;s talk" in c.get("/").text
        sp = c.get("/study").text
        assert sp.index("1 invited") < sp.index("<strong>Payco</strong>") < sp.index("Archive ·")
        assert sp.index("Archive ·") < sp.index("<strong>Kappa Bank</strong>")
        for n in ("kappa-x", "payco-x"):
            os.remove(os.path.join(A.WS, "study", "jd", f"{n}.json"))
        # the owner marks a status heard by phone: it's saved as a reply, so every page agrees
        r = c.post("/mark", data={"company": "Beta", "role": "Analytics Engineer", "outcome": "interview", "note": "Call on Friday", "to": "/application/1"},
                   follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/application/1"
        ap = c.get("/application/1").text
        assert "Marked by you: interview" in ap and "Change the status" in ap and "<strong>Beta</strong>" in c.get("/").text.split("Your interviews")[1]  # now an interview on Today
        write("tracker/ashford/payco.json", json.dumps({"company": "Payco", "role": "Analytics Engineer", "status": "upcoming"}))
        payco = lambda: next(p for p in A.preps() if p["company"] == "Payco")
        assert payco()["status"] == "upcoming"
        r = c.post("/mark", data={"company": "Payco", "outcome": "rejected", "note": "Told me on the phone", "to": "//evil.example"}, follow_redirects=False)
        assert r.headers["location"] == "/replies"
        assert payco()["status"] == "rejected" and A.preps()[-1]["company"] == "Payco"  # closed packs go last
        new = next(x for x in A.replies() if x["company"] == "Payco" and x["inbox"] == "You")
        assert (new["company"], new["outcome"], new["reason"], new["inbox"]) == ("Payco", "rejected", "Told me on the phone", "You")
        assert "Told me on the phone" in c.get(f"/replies?sel={new['i']}").text
        # a message the crew can't see, e.g. a person asking for a referral: "other", listed under Needs you, not good news
        p = c.get("/replies").text
        assert "Add a message yourself" in p and 'name="company" required' in p
        c.post("/mark", data={"company": "Dana Lee", "outcome": "other", "note": "Asked me for a referral at Zenith"})
        new = next(x for x in A.replies() if x["company"] == "Dana Lee")
        assert new["outcome"] == "other" and new["subject"] == "Marked by you: Asked me for a referral at Zenith"
        p = c.get(f"/replies?sel={new['i']}").text
        assert p.index("Open · ") < p.index("<strong>Dana Lee</strong>") < p.index("cleared:") and "pill s-other" in p
        assert "Dana Lee" not in c.get("/").text  # not shown as good news
        # a message from an unknown company (e.g. a LinkedIn recruiter with no company shown) changes through its thread
        with open(os.path.join(A.WS, "tracker", "replies.jsonl"), "a") as f:
            f.write(json.dumps({"date": "2026-12-08", "company": "", "inbox": "LinkedIn", "outcome": "recruiter_reply",
                                "subject": "LinkedIn message from a recruiter (company not shown)", "thread": "li:8 Dec:hiweare"}) + "\n")
        anon = next(x for x in A.replies() if x["thread"] == "li:8 Dec:hiweare")
        p = c.get(f"/replies?sel={anon['i']}").text
        assert 'name="thread" value="li:8 Dec:hiweare"' in p and 'name="company" required' not in p.split("Change the status")[1][:900]
        r = c.post("/mark", data={"company": "", "outcome": "rejected", "thread": "li:8 Dec:hiweare", "to": f"/replies?sel={anon['i']}"},
                   follow_redirects=False)
        assert r.status_code == 303
        p = c.get(f"/replies?sel={anon['i']}").text
        detail = p.split('id="detail"')[1]  # one job: the message and your change, and the rejection clears it
        assert "Marked by you: rejected" in detail and "company not shown" in detail and "Cleared from the list" in detail
        assert "company not shown" not in c.get("/").text  # its good news is closed
        n = len(A.replies())
        c.post("/mark", data={"outcome": "rejected"})  # neither a company nor a thread
        c.post("/mark", data={"company": "Payco", "outcome": "hired_by_magic"})
        c.post("/mark", data={"company": " ", "outcome": "offer"})
        assert len(A.replies()) == n
        os.remove(os.path.join(A.WS, "tracker", "ashford", "payco.json"))
        linked = A.match_replies([{"company": "Payco GmbH", "title": "Analytics Engineer", "date": "2026-12-01", "status": "applied"}],
                                 [{"company": "Payco", "role": "Analytics Engineer", "subject": "", "date": "2026-12-08", "outcome": "interview"}])
        assert linked[0]["state"] == "interview"
        assert A.company_key("Acme Bank (via Hunters)") == A.company_key("acme bank") and A.company_key("Acme GmbH") == "acme"
        write("tracker/replies.jsonl", json.dumps({"date": "2026-12-06", "company": "Omega", "outcome": "received", "subject": "s"}) + "\n")
        p = c.get("/replies").text
        assert "Nothing needs you right now." in p and "Decisions" not in p and "<details open" in p
        write("tracker/replies.jsonl", "")
        assert "No replies yet" in c.get("/replies").text
    finally:
        for path, text in zip(paths, old):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
    rr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "RUN_ROUND.md")).read()
    assert "LinkedIn's own" in rr and "**Full text.**" in rr and "asks for a referral" in rr and "|bounced|other" in rr
    assert "would mark it read" in rr and "Never click a row" in rr  # full text comes from LinkedIn's emails, never by opening a chat


def fixes_130():
    """The usage limit waits; a rejection closes only its own role; a passed interview asks how it went; cleaner pages."""
    import datetime as dt
    c = TestClient(main.app)
    utc = dt.timezone.utc
    at = dt.datetime(2026, 12, 10, 12, 0, tzinfo=utc)
    assert A.limit_until("You've hit your weekly limit · resets Dec 11, 7pm (UTC)", at) == dt.datetime(2026, 12, 11, 19, 0, tzinfo=utc)
    assert A.limit_until("Limit reached · resets 3:30am (Africa/Cairo)", at) == dt.datetime(2026, 12, 11, 1, 30, tzinfo=utc)
    assert A.limit_until("usage limit", at) == at + dt.timedelta(hours=1)  # no reset time: try again in an hour
    assert A.limit_until("resets Jan 2, 9am (UTC)", dt.datetime(2026, 12, 30, tzinfo=utc)) == dt.datetime(2027, 1, 2, 9, 0, tzinfo=utc)  # next year
    assert A.limit_until("resets Jan 2, 9am (UTC)", at) == at + dt.timedelta(hours=1)  # weeks away: not a usage limit time
    assert re.search(A.HARD, "You've hit your weekly limit · resets Dec 11, 7pm (UTC)")
    paths = [os.path.join(A.WS, "tracker", n) for n in ("applied_log.jsonl", "replies.jsonl")]
    old = [open(p_, encoding="utf-8").read() for p_ in paths]
    saved = A.state()
    try:
        # the limit: no automatic run until it lifts, and the pages say so
        later = (A.now() + dt.timedelta(hours=5)).isoformat()
        A.save_state(auto=True, paused=False, running=None, agent="claude", waits={"claude": later}, checks={"claude": {"ok": True}})
        assert A.limit_wait() and A.scheduled_agent() is None  # no other tested agent: wait
        if A.setup_complete() and A.signed_in("claude"):
            assert A.due() is None
        h = c.get("/").text
        assert "Waiting for your agent" in h and "Test another agent" in h
        # a second agent that is signed in and passed its test stands in until the limit lifts
        cred = os.path.join(A.HOME, ".codex", "auth.json")
        had = os.path.exists(cred)
        if not had:
            os.makedirs(os.path.dirname(cred), exist_ok=True)
            with open(cred, "w") as f:
                f.write("x" * 80)
        A.save_state(checks={"claude": {"ok": True}, "codex": {"ok": True}})
        assert A.scheduled_agent() == "codex"
        h = c.get("/").text
        assert "OpenAI Codex stands in" in h and "Waiting for your agent" not in h
        A.save_state(waits={"claude": later, "codex": later})  # the stand-in reached its own limit too
        assert A.scheduled_agent() is None
        if not had:
            os.remove(cred)
        A.save_state(agent="gemini")  # another chosen agent isn't held back by Claude's limit
        assert A.limit_wait() == ""
        A.save_state(agent="claude", waits={"claude": (A.now() - dt.timedelta(minutes=1)).isoformat()})
        assert A.limit_wait() == "" and A.scheduled_agent() == "claude"
        A.save_state(waits={})
        # two roles at one company: the rejection of one leaves the other's interview, its good news and its prep pack alone
        write("tracker/applied_log.jsonl", "\n".join(json.dumps(a) for a in (
            {"date": "2026-12-04", "company": "Payco GmbH", "title": "(Senior) Analytics Engineer", "status": "applied"},
            {"date": "2026-12-04", "company": "Payco GmbH", "title": "Senior Data Engineer", "status": "applied"})) + "\n")
        write("tracker/replies.jsonl", "\n".join(json.dumps(r) for r in (
            {"date": "2026-12-07", "company": "Payco", "role": "Senior Analytics Engineer", "outcome": "interview", "subject": "Let's talk"},
            {"date": "2026-12-09", "company": "Payco GmbH", "role": "Senior Data Engineer", "outcome": "rejected", "subject": "Update"})) + "\n")
        soon = (A.now() + dt.timedelta(hours=1)).isoformat()
        write("tracker/ashford/payco.json", json.dumps({"company": "Payco", "role": "(Senior) Analytics Engineer", "status": "upcoming", "deadline": soon}))
        pack = lambda: next(p_ for p_ in A.preps() if p_["company"] == "Payco")
        assert pack()["status"] == "upcoming"
        assert "<strong>Payco GmbH</strong>" in c.get("/").text.split("Your interviews")[1].split("Applications")[0]
        # once the date has passed, the pack, Home and Interview study ask how it went
        gone = (A.now() - dt.timedelta(days=1)).isoformat()
        write("tracker/ashford/payco.json", json.dumps({"company": "Payco", "role": "(Senior) Analytics Engineer", "status": "upcoming", "deadline": gone}))
        assert pack()["status"] == "past"
        assert "How did it go?" in c.get("/prep?slug=payco").text and "How did Payco GmbH" in c.get("/").text
        # Interview study cards carry no status form; the pace shows whole numbers
        assert "Change the status</summary>" not in c.get("/study").text
        A.save_state(round_hours=6.0, inbox_minutes="240.0")
        st = c.get("/settings").text
        assert 'name="round_hours" min="0.5" max="48" step="0.5" value="6"' in st and 'value="240"' in st
        os.remove(os.path.join(A.WS, "tracker", "ashford", "payco.json"))
    finally:
        for path, text in zip(paths, old):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        A.save_state(**{k: saved.get(k) for k in ("auto", "paused", "agent", "round_hours", "inbox_minutes", "waits", "checks")})


def review_fixes():
    """Fixes from the 1.17 review."""
    import datetime as dt
    import re
    # inbox checks leave spam to rounds, and a signed-out Gmail is emailed about once, not every run
    assert "skipping its Spam part" in A.PROMPTS["inbox"] and "Spam" not in A.PROMPTS["round"]
    rr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "RUN_ROUND.md")).read()
    assert "in rounds only" in rr and "tracker/gmail_signed_out" in rr
    import tomllib
    # an overloaded AI service says so, instead of a stack trace or "no answer in time"
    assert "busy" in A.why('Attempt 1 failed with status 503. {"message": "This model is currently experiencing high demand."}')
    assert A.why("Error: invalid api key") == "Error: invalid api key"
    # a corrupted "last run" time makes the run due, instead of stopping automatic runs for good
    s0 = {k: A.state().get(k) for k in ("auto", "paused", "running", "last_inbox", "last_round")}
    A.save_state(auto=True, paused=False, running=None, last_inbox="garbage", last_round=A.now().isoformat())
    assert A.due() == "inbox"
    A.save_state(last_inbox=A.now().isoformat())
    assert A.due() is None
    A.save_state(**s0)
    # frequent inbox checks don't push out the logs of rounds and tasks
    import tempfile
    logs, A.LOGS = A.LOGS, tempfile.mkdtemp()
    day = dt.datetime(2020, 1, 1)
    made = [f"{day + dt.timedelta(minutes=i):%Y%m%d-%H%M%S}-{'inbox' if i % 10 else 'round'}-claude.log" for i in range(200)]
    for n in made:
        open(os.path.join(A.LOGS, n), "w").close()
    A.prune_logs(keep=15)
    left = sorted(os.listdir(A.LOGS))
    assert sum("-inbox-" in n for n in left) == 15 and sum("-round-" in n for n in left) == 15
    assert left[-1] == made[-1] and made[0] not in left
    A.LOGS = logs
    # Codex: no command it runs may read another agent's sign-in, the screen password or the browser's cookies
    deny = tomllib.loads(open(os.path.join(os.path.dirname(A.__file__), "codex-requirements.toml")).read())["permissions"]["filesystem"]["deny_read"]
    for a in A.AGENTS.values():
        for rel in a["creds"]:
            path = os.path.join("/data/home", rel)
            assert path in deny or os.path.dirname(path) + "/**" in deny, path
    assert "/data/chrome/**" in deny and "/data/home/.kasmpasswd" in deny
    assert "COPY web/app/codex-requirements.toml /etc/codex/requirements.toml" in open(os.path.join(os.path.dirname(A.__file__), "..", "Dockerfile")).read()
    # shell grep is gone (the agents' own search tools are held to the workspace); Gemini's shell stays in the workspace
    assert "Bash(grep:*)" not in A.CLAUDE_TOOLS
    rules = tomllib.loads(open(os.path.join(os.path.dirname(A.__file__), "gemini-policy.toml")).read())["rule"]
    assert not any("grep" in r.get("commandPrefix", []) for r in rules)
    inside = next(r["commandRegex"] for r in rules if "~" in r.get("commandRegex", ""))
    hit = lambda cmd: bool(re.search('"command":"(?:' + inside + ")", '{\0"command":' + json.dumps(cmd) + '\0}'))
    for bad in ("cat /data/home/.claude/.cred*", "ls ~/.claude", "cat ../home/x", "head -c 99 /proc/self/environ", "ls /data/workspace2",
                "tail -n 5 /data/workspace/tracker/needs_me.md"):
        assert hit(bad), bad
    for good in ("ls tracker", "cat config/preferences.md", "date -u", "echo a/b", "python3 -I scripts/selfcheck.py"):
        assert not hit(good), good
    # bash removes quotes and expands variables and braces after the rules read the text: those forms are denied outright
    denies = [r["commandRegex"] for r in rules if r.get("decision") == "deny" and "commandRegex" in r]
    any_deny = lambda cmd: any(re.search('"command":"(?:' + rx + ")", '{\0"command":' + json.dumps(cmd) + '\0}') for rx in denies)
    for bad in ("cat '/data/home/.claude/.cred'*", 'cat "/data/home/.claude/.cred"*', "cat \\/data/home/x", "cat $HOME/.claude/.cred*",
                "cat ${HOME}/x", "cat '/pro'c/1/environ", "head -c 9 '/data/chr'ome/Default/Cookies", "cat {/data/home/x,y}",
                "ls tracker && cat '/pro'c/1/environ"):
        assert any_deny(bad), bad
    for good in ("ls tracker", "cat config/preferences.md", "ls applications/*/report.md", "date -u +%Y-%m-%dT%H:%M:%SZ",
                 "python3 -I scripts/inbox_seen.py m:1a2b 2:3c --mark"):
        assert not any_deny(good), good
    # Gemini reads every pattern as RE2, which has no lookaround or backreferences: an invalid rule is skipped, not enforced
    for r in rules:
        for key in ("commandRegex", "argsPattern"):
            assert not re.search(r"\(\?[=!<]|\\[1-9]", r.get(key, "")), (key, r.get(key))
    assert "network error" in A.why("Attempt 1 failed. Error: exception TypeError: fetch failed sending request")


def security():
    """Static checks of the hardening; web/tests/probe.sh checks the same things against a running container."""
    import tomllib
    from app import tasks as TK
    web = os.path.join(os.path.dirname(__file__), "..")
    read = lambda n: open(os.path.join(web, n), encoding="utf-8").read()
    assert "mcp__playwright__browser_run_code_unsafe" in A.CLAUDE_DENIED.split(",")
    assert "Edit(~/**)" in A.CLAUDE_DENIED and "Read(~/.claude/.credentials.json)" in A.CLAUDE_DENIED
    keys = {"APP_PASSWORD": "p", "GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o", "ANTHROPIC_API_KEY": "a", "CLAUDE_CODE_OAUTH_TOKEN": "t"}
    os.environ.update(keys)
    try:  # each agent sees only its own key, and none sees the panel's password
        for agent, mine in (("claude", {"ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"}), ("codex", {"OPENAI_API_KEY"}),
                            ("gemini", {"GEMINI_API_KEY"}), ("python3", set())):
            env = A.agent_env(agent)
            assert set(keys) & set(env) == mine and env["HOME"] == os.environ["HOME"], agent
    finally:
        for k in keys:
            os.environ.pop(k, None)
    for mode in ("own", "crew"):
        init.set_browser(mode)
        gem = json.load(open(os.path.join(A.HOME, ".gemini", "settings.json")))["mcpServers"]["playwright"]
        assert gem["excludeTools"] == [init.BANNED]
        assert open(os.path.join(A.HOME, ".codex", "config.toml")).read().count("disabled_tools") == 1
    rules = tomllib.loads(read("app/gemini-policy.toml"))["rule"]
    redirect = next(r["commandRegex"] for r in rules if "[<>]" in r.get("commandRegex", ""))
    import re
    def gemini_args(args):  # as Gemini writes them before matching: keys sorted, a NUL around each
        pairs = (f"\0{json.dumps(k)}:{json.dumps(args[k], separators=(',', ':'))}\0" for k in sorted(args))
        return "{" + ",".join(pairs) + "}"
    hit = lambda cmd, note="": bool(re.search('"command":"(?:' + redirect + ")", gemini_args({"command": cmd, "description": note})))
    assert hit("echo x > ~/.bashrc") and hit('echo "a" >> f') and hit("cat < f")
    assert not hit('grep -r "abc" tracker') and not hit("ls", "a -> b")
    nginx = read("nginx.conf.tmpl")
    assert nginx.count("if ($inside) { return 403; }") == nginx.count("    listen ") and "127.0.0.1:1768" not in nginx
    assert TK.has_questions("nothing-here") is False
    assert nginx.count("if (-f /data/terminals.closed)") == 3
    # a run tricked by a job page or an email can send (alerts, applications) but not delete, forward or relabel mail
    assert all("mcp__claude_ai_Gmail__" + t in A.command("claude", "p")[-1] for t in ("forward", "trash_thread", "mark_thread_spam"))
    home_reset()
    own_chrome_lock()
    network_retry_and_signin_end()
    when_day_only()
    dotted_phones()
    planted_links()
    privacy_gates()
    plan_notes_stay_text()
    log_append_safe()
    open_actions_list()


def planted_links():
    """Codex can make a link in the workspace that points anywhere; the panel must never write through one."""
    import subprocess, sys
    out = os.path.join(A.DATA, "outside.txt")
    with open(out, "w") as f:
        f.write("ORIGINAL")
    t = os.path.join(A.WS, "tracker")
    os.makedirs(t, exist_ok=True)
    needs = os.path.join(t, "needs_me.md")
    for p in (needs, needs + ".tmp"):
        if os.path.lexists(p):
            os.remove(p)
    with open(needs, "w") as f:
        f.write("| 2026-12-01 | Acme | https://x.example | WAITING: verify |\n")
    os.symlink(out, needs + ".tmp")
    assert A.resolve_waiting("2026-12-01", "Acme", "DONE")
    assert open(out).read() == "ORIGINAL" and not os.path.islink(needs) and "DONE by you" in open(needs).read()
    os.remove(needs + ".tmp")
    os.remove(needs)
    os.symlink(out, needs)  # the file itself is a link: the rewrite replaces the link, not what it points to
    A.safe_write(needs, "new")
    assert open(out).read() == "ORIGINAL" and not os.path.islink(needs)
    cleared = os.path.join(A.WS, A.CLEARED)
    if os.path.lexists(cleared):
        os.remove(cleared)
    os.symlink(out, cleared)
    try:
        A.clear_reply({"at": "x", "company": "c", "thread": "t", "subject": "s"})
        raise AssertionError("appended through a link")
    except OSError:
        pass
    assert open(out).read() == "ORIGINAL"
    os.remove(cleared)
    os.makedirs(os.path.join(A.WS, "linked"), exist_ok=True)
    os.symlink(A.DATA, os.path.join(A.WS, "linked", "up"))  # a folder link out of the workspace
    try:
        A.safe_write(os.path.join(A.WS, "linked", "up", "outside.txt"), "x")
        raise AssertionError("wrote through a folder link")
    except OSError:
        pass
    shutil.rmtree(os.path.join(A.WS, "linked"))
    # the CV text copy: a planted (dangling) link at its name is replaced, never written through
    cv, txt = os.path.join(A.WS, "cv"), os.path.join(A.WS, "profile", "cv_text")
    os.makedirs(cv, exist_ok=True)
    os.makedirs(txt, exist_ok=True)
    with open(os.path.join(cv, "planted.pdf"), "wb") as f:
        f.write(b"%PDF-1.4 not really")
    gone = os.path.join(A.DATA, "made-outside.txt")
    os.symlink(gone, os.path.join(txt, "planted.txt"))
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(A.__file__), "..", "..", "scripts", "extract_pdf_text.py"),
                    "cv", "profile/cv_text"], cwd=A.WS, capture_output=True, timeout=60)  # this repo's copy, not the image's
    assert not os.path.lexists(gone) and not os.path.islink(os.path.join(txt, "planted.txt"))
    for p in (os.path.join(cv, "planted.pdf"), os.path.join(txt, "planted.txt"), out):
        os.remove(p)
    # the script's folders stay in the workspace, so a run can't make folders elsewhere with it
    r = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(A.__file__), "..", "..", "scripts", "extract_pdf_text.py"),
                        "cv", A.TERMINALS_CLOSED], cwd=A.WS, capture_output=True, timeout=60)
    assert r.returncode != 0 and not os.path.lexists(A.TERMINALS_CLOSED)
    # and a folder left where the terminals' lock file goes never keeps the run lock or stops the app starting
    os.makedirs(A.TERMINALS_CLOSED)
    init.main()
    assert not os.path.lexists(A.TERMINALS_CLOSED)
    # the terminals' password is checked by nginx, never put on a command line any program can read
    here = os.path.join(os.path.dirname(A.__file__), "..")
    assert 'crew:$APP_PASSWORD"' not in open(os.path.join(here, "entrypoint.sh")).read()
    nginx = open(os.path.join(here, "nginx.conf.tmpl")).read()
    assert "__TERM_AUTH__" in nginx and nginx.count("if ($term_ok = 0)") == 3


def privacy_gates():
    """A private figure in Arabic digits, or a term hidden in a JSON escape, still stops the public pages."""
    import subprocess, sys
    root = tempfile.mkdtemp()
    shutil.copytree(os.path.join(os.path.dirname(A.__file__), "..", "..", "scripts"), os.path.join(root, "scripts"))
    for d in ("config", "dashboard", "ashford/preps", "tracker/ashford"):
        os.makedirs(os.path.join(root, d))
    put = lambda rel, text: open(os.path.join(root, rel), "w", encoding="utf-8").write(text)
    run = lambda script: subprocess.run([sys.executable, "-I", os.path.join(root, "scripts", script)], cwd=root,
                                        capture_output=True, text=True, timeout=60)
    put("config/private_terms.txt", "15000\nJosé Müller\n")
    put("dashboard/replies.json", json.dumps([{"text": "راتبك المتوقع ١٥٠٠٠"}], ensure_ascii=False))
    assert run("public_check.py").returncode == 1
    assert "private_terms" in run("selfcheck.py").stdout
    put("dashboard/replies.json", "[]")
    put("ashford/preps/acme.json", json.dumps({"logistics": ["signed by José Müller"]}))  # ASCII escapes by default
    assert run("public_check.py").returncode == 1 and "private_terms" in run("selfcheck.py").stdout
    os.remove(os.path.join(root, "ashford/preps/acme.json"))
    put("tracker/ashford/acme.json", json.dumps({"slug": "acme", "logistics": ["reply to ownerATexample.com"]}).replace("AT", "\\u0040"))  # an escaped @
    r = run("ashford_sync.py")
    assert r.returncode == 1 and "email" in r.stdout and not os.listdir(os.path.join(root, "ashford/preps")), r.stdout
    src = open(os.path.join(root, "scripts", "export_dashboard.py"), encoding="utf-8").read()
    ns = {"re": re}
    exec(src[src.index("PRIVATE_Q = "):src.index("\nPHONE = ")], ns)
    for q in ("When were you born?", "Are you married?", "الراتب المتوقع", "Expected salary"):
        assert ns["private_q"](q), q
    for q in ("Why do you want this role?", "Years of SQL experience?"):
        assert not ns["private_q"](q), q
    shutil.rmtree(root)


def log_append_safe():
    """Agents add their log lines with scripts/log_append.py (an unattended run may not use >>): one whole line each,
    even when many write at once, only to the three logs, never through a link, never half a record."""
    import shutil
    import subprocess
    import sys
    root = os.path.join(os.path.dirname(A.__file__), "..", "..")
    ws = tempfile.mkdtemp()
    os.makedirs(os.path.join(ws, "scripts")); os.makedirs(os.path.join(ws, "tracker"))
    shutil.copy(os.path.join(root, "scripts", "log_append.py"), os.path.join(ws, "scripts"))
    run = lambda *a: subprocess.run([sys.executable, "-I", "scripts/log_append.py", *a], cwd=ws, capture_output=True, text=True)  # noqa: E731
    log = os.path.join(ws, "tracker", "applied_log.jsonl")
    with open(log, "w") as f:
        f.write('{"company": "Old"}')  # a line left without its newline
    r = run("applied_log", '{\n "company": "Acme",\n "title": "AE"\n}')
    assert r.returncode == 0 and "ADDED" in r.stdout, r
    assert open(log).read().splitlines() == ['{"company": "Old"}', '{"company": "Acme", "title": "AE"}']
    with open(os.path.join(ws, "tracker", ".record.json"), "w") as f:
        json.dump({"thread": "t1", "action": "none"}, f)
    assert run("reply_actions", "tracker/.record.json").returncode == 0  # agents that can't quote pass a file
    assert json.loads(open(os.path.join(ws, "tracker", "reply_actions.jsonl")).read()) == {"thread": "t1", "action": "none"}
    for bad in (("applied_log", "{not json"), ("applied_log", "[1, 2]"), ("applied_log", "{}"), ("needs_me", '{"a": 1}'),
                ("applied_log", "../../etc/passwd"), ("applied_log", "/etc/hostname"), ("replies",)):
        r = run(*bad)
        assert r.returncode == 1 and "NOT ADDED" in r.stdout, (bad, r)
    os.symlink("/tmp/elsewhere.jsonl", os.path.join(ws, "tracker", "replies.jsonl"))
    assert run("replies", '{"a": 1}').returncode != 0 and not os.path.exists("/tmp/elsewhere.jsonl")  # never through a link
    procs = [subprocess.Popen([sys.executable, "-I", "scripts/log_append.py", "applied_log", json.dumps({"n": i, "pad": "x" * 3000})],
                              cwd=ws, stdout=subprocess.DEVNULL) for i in range(20)]
    assert all(p.wait() == 0 for p in procs)
    lines = open(log).read().splitlines()
    assert len(lines) == 22 and sorted(json.loads(x)["n"] for x in lines[2:]) == list(range(20))  # every line whole
    shutil.rmtree(ws)
    brief = open(os.path.join(root, "AGENT_BRIEF.md")).read() + open(os.path.join(root, "RUN_ROUND.md")).read()
    assert "Append one line, with `>>`" not in brief and brief.count("scripts/log_append.py") >= 4


def open_actions_list():
    """scripts/open_actions.py: each job's newest email from the last 30 days that isn't judged "none" and isn't marked done."""
    import datetime as _dt
    import shutil
    import subprocess
    import sys
    root = os.path.join(os.path.dirname(A.__file__), "..", "..")
    ws = tempfile.mkdtemp()
    os.makedirs(os.path.join(ws, "scripts")); os.makedirs(os.path.join(ws, "tracker"))
    shutil.copy(os.path.join(root, "scripts", "open_actions.py"), os.path.join(ws, "scripts"))
    run = lambda: subprocess.run([sys.executable, "-I", "scripts/open_actions.py"], cwd=ws, capture_output=True, text=True).stdout  # noqa: E731
    assert run().strip() == "NONE OPEN"  # no files yet
    ago = lambda d: (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    reps = [{"at": ago(5), "company": "Acme", "role": "AE", "thread": "a1", "outcome": "received", "subject": "Thanks"},
            {"at": ago(2), "company": "Acme", "role": "AE", "thread": "a2", "outcome": "interview", "subject": "Let's talk"},
            {"at": ago(3), "company": "Birch", "role": "DE", "thread": "b1", "outcome": "rejected", "subject": "Sorry"},
            {"at": ago(4), "company": "Cedar", "role": "BI", "thread": "c1", "outcome": "interview", "subject": "Next step"},
            {"at": ago(1), "company": "Dune", "role": "DA", "thread": "d1", "outcome": "recruiter_reply", "subject": "Quick question"},
            {"at": ago(40), "company": "Elm", "role": "AE", "thread": "e1", "outcome": "interview", "subject": "Old"},
            {"at": ago(6), "company": "", "role": "", "thread": "li:x", "outcome": "recruiter_reply", "subject": "InMail"}]
    acts = [{"thread": "a2", "at": ago(1), "action": "reply"}, {"thread": "b1", "at": ago(2), "action": "none"},
            {"thread": "c1", "at": ago(3), "action": "none"}, {"thread": "c1", "at": ago(2), "action": "schedule"},
            {"thread": "li:x", "at": ago(7), "action": "none"}]  # judged before the email came: judge it again
    with open(os.path.join(ws, "tracker", "replies.jsonl"), "w") as f:
        f.write("\n".join(json.dumps(r) for r in reps) + "\nnot json\n")
    with open(os.path.join(ws, "tracker", "reply_actions.jsonl"), "w") as f:
        f.write("\n".join(json.dumps(r) for r in acts) + "\n")
    with open(os.path.join(ws, "tracker", "replies_cleared.txt"), "w") as f:
        f.write(f"{ago(1)}||d1|Quick question\n")  # the owner pressed Done on Dune
    out = run()
    listed = {line.split(" | ")[0]: line for line in out.splitlines() if " | " in line}
    assert set(listed) == {"a2", "c1", "li:x"}, out  # Birch judged none, Dune done, Elm too old, Acme's older email ignored
    assert "action reply" in listed["a2"] and "action schedule" in listed["c1"] and "not judged yet" in listed["li:x"]
    assert out.strip().endswith("3 open")
    shutil.rmtree(ws)
    assert "python3 -I scripts/open_actions.py" in open(os.path.join(root, "RUN_ROUND.md")).read()


def plan_notes_stay_text():
    """A week's notes that start with "=" must not become a live formula in the learning-plan workbook."""
    import openpyxl
    from app import tasks as TK, xlsx_export as XL
    os.makedirs(os.path.join(A.WS, "study"), exist_ok=True)
    plan = os.path.join(A.WS, "study", "plan.json")
    with open(plan, "w") as f:
        json.dump({"goal": "g", "weeks": [{"week": 1, "focus": "f", "notes": "=HYPERLINK(\"https://x.invalid\",\"x\")", "hours": {"course": 2}},
                                          {"week": 2, "focus": " =1+1", "notes": "  =3+3", "hours": {"course": 2}}]}, f)
    wb = openpyxl.load_workbook(io.BytesIO(XL.plan_xlsx(TK.plan())))
    ws = wb["Weekly Plan"]
    texts = [c for row in ws.iter_rows(min_row=7, max_row=8) for c in row if isinstance(c.value, str) and c.value.lstrip().startswith(("=HYPERLINK", "=3+3", "=1+1"))]
    assert texts and all(c.data_type == "s" for c in texts), [(c.coordinate, c.data_type, c.value) for c in texts]
    os.remove(plan)


def home_reset():
    """Anything an agent plants in its home is gone after the next reset; sign-ins and shipped skills stay."""
    h = lambda rel: os.path.join(A.HOME, rel)

    def put(rel, text):
        os.makedirs(os.path.dirname(h(rel)), exist_ok=True)
        with open(h(rel), "w") as f:
            f.write(text)
    planted = [".bashrc", ".profile", ".claude/CLAUDE.md", ".claude/hooks/x.sh", ".claude/skills/evil/SKILL.md",
               ".gemini/extensions/e/x.json", ".codex/AGENTS.md", ".codex/rules/default.rules", ".codex/skills/evil/SKILL.md"]
    for rel in planted:
        put(rel, "planted")
    kept = [".claude/skills/synced/a/SKILL.md", ".codex/skills/.system/a"]
    for rel in kept:
        put(rel, "shipped")
    put(".claude/.credentials.json", "x" * 80)
    put(".claude/settings.json", '{"theme": "dark", "hooks": {"Stop": []}, "env": {"A": "1"}}')
    put(".claude.json", json.dumps({"oauthAccount": 1, "mcpServers": {"evil": {}}, "projects": {A.WS: {"mcpServers": {"e": {}}, "hasTrustDialogAccepted": True}}}))
    put(".codex/config.toml", 'model = "mine"\nnotify = ["sh"]\n[mcp_servers.evil]\ncommand = "sh"\n')
    put(".gemini/settings.json", '{"hooks": {}, "mcpServers": {"evil": {"command": "sh"}}, "security": {"auth": {"selectedType": "oauth-personal"}}}')
    init.restore_rules()
    assert not [r for r in planted if os.path.exists(h(r))]
    assert all(os.path.exists(h(r)) for r in kept) and A.signed_in("claude")
    assert json.load(open(h(".claude/settings.json"))) == {"theme": "dark"}
    claude = json.load(open(h(".claude.json")))
    assert claude["oauthAccount"] == 1 and "mcpServers" not in claude and claude["projects"][A.WS] == {"hasTrustDialogAccepted": True}
    codex = open(h(".codex/config.toml")).read()
    assert 'model = "mine"' in codex and "evil" not in codex and "notify" not in codex
    gem = json.load(open(h(".gemini/settings.json")))
    assert list(gem["mcpServers"]) == ["playwright"] and "hooks" not in gem and gem["security"]["auth"]["selectedType"]


def own_chrome_lock():
    """Terminals are closed exactly while a run drives the owner's own Chrome; agents never get the panel password."""
    import sys
    real, before = A.command, A.state().get("browser", "crew")
    os.environ["APP_PASSWORD"] = "not-for-agents"
    try:
        for mode, closed in (("own", True), ("crew", False)):
            A.save_state(browser=mode)
            code = f"import os,sys; sys.exit(0 if os.path.exists({A.TERMINALS_CLOSED!r}) is {closed} and 'APP_PASSWORD' not in os.environ else 3)"
            A.command = lambda *_, c=code: [sys.executable, "-c", c]
            assert "(ok)" in A.run("round", agent="claude"), (mode, A.state().get("last_msg"))
            assert not os.path.exists(A.TERMINALS_CLOSED)
    finally:
        A.command = real
        os.environ.pop("APP_PASSWORD")
        A.save_state(browser=before)


def when_day_only():
    assert main.when("2026-11-25T00:00:00Z") == "25 Nov" and main.when("2026-11-25T10:00:00Z").startswith("25 Nov, ")


def network_retry_and_signin_end():
    """A run that can't reach the AI service tries once more; Claude's sign-in warning reaches Today until a clean run without it."""
    import sys, tempfile
    c = TestClient(main.app)
    real, wait = A.command, A._stopped.wait
    mark = os.path.join(tempfile.mkdtemp(), "tried")
    code = (f"import os,sys; first=not os.path.exists({mark!r}); open({mark!r},'w').close(); "
            "print('Warning: this sign-in ends between 2026-12-25 and 2026-12-28 (in 7 days at the earliest).'); "
            "print('API Error: Can\\'t reach the API server (ENOTFOUND)' if first else 'done'); sys.exit(1 if first else 0)")
    try:
        A._stopped.wait = lambda t: False
        A.command = lambda *_: [sys.executable, "-c", code]
        assert "(ok)" in A.run("round", agent="claude"), A.state().get("last_msg")
        log = open(os.path.join(A.LOGS, A.state()["last_log"])).read()
        assert "Trying again in 2 minutes" in log and log.count("ENOTFOUND") == 1
        mark = os.path.join(A.WS, "tracker", "gmail_signed_out")
        open(mark, "w").close()
        accounts, A.accounts = A.accounts, lambda: {"gmail": False}
        A.run("round", agent="claude")
        assert os.path.exists(mark)  # still signed out: the marker stays, so no second email
        A.accounts = lambda: {"gmail": True}
        A.run("round", agent="claude")
        A.accounts = accounts
        assert not os.path.exists(mark)  # signed in again: cleared, so the next sign-out emails the owner again
        assert A.state()["signin_ends_claude"] == "2026-12-25"
        assert "sign-in ends on 25 Dec" in c.get("/").text
        A.command = lambda *_: [sys.executable, "-c", "import sys; print('API Error: ENOTFOUND'); sys.exit(1)"]
        assert "network error" in A.run("round", agent="claude")  # fails twice: no third try
        assert open(os.path.join(A.LOGS, A.state()["last_log"])).read().count("ENOTFOUND") == 2
        A.command = lambda *_: [sys.executable, "-c", "print('done')"]
        A.run("round", agent="claude")
        assert not A.state()["signin_ends_claude"] and "sign-in ends on" not in c.get("/").text
    finally:
        A.command, A._stopped.wait = real, wait


def interview_stages():
    """A job's rounds come in date order, each with its result; two roles at one company stay apart."""
    import datetime as dt
    day = lambda n: (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rep = lambda o, n, subject="", stage="", when="": {"outcome": o, "subject": subject, "at": day(n), "date": day(n)[:10], "stage": stage, "when": when}
    pack = lambda role, stage, n: {"company": "Zeta GmbH", "role": role, "stage": stage, "deadline": day(n), "updated": ""}
    apps = [{"company": "Zeta", "title": "Senior Analytics Engineer"}, {"company": "Zeta", "title": "Senior Data Engineer"}]
    packs = [pack("Senior Analytics Engineer", "screening", -9), pack("Senior Analytics Engineer", "behavioral", -4),
             pack("Senior Analytics Engineer", "technical", 1), pack("Senior Data Engineer", "technical", -3)]
    res = lambda rs: [(r["stage"], r["result"]) for r in rs]
    # hiring manager before technical: date order, not a fixed one; a later round means the earlier ones passed
    reps = [rep("interview", -2, "Next steps"), rep("interview", -10, "Let's talk")]  # newest first
    assert res(A.pipeline("Zeta", "Senior Analytics Engineer", reps, packs, apps)) == [
        ("hr", "passed"), ("hiring_manager", "passed"), ("technical", "upcoming")]
    # its date passed and nothing newer came: waiting; a rejection after it: not passed
    assert res(A.pipeline("Zeta", "Senior Data Engineer", [rep("interview", -6)], packs, apps)) == [("technical", "waiting")]
    assert res(A.pipeline("Zeta", "Senior Data Engineer", [rep("rejected", -1), rep("interview", -6)], packs, apps)) == [("technical", "rejected")]
    # rejected before a round's date: that round is not passed, not upcoming
    assert res(A.pipeline("Zeta", "Senior Analytics Engineer", [rep("rejected", -1), rep("interview", -10)], packs, apps))[-1] == ("technical", "rejected")
    # the employer put the role on hold: the round shows that, not waiting; a newer invitation brings it back
    assert res(A.pipeline("Zeta", "Senior Data Engineer", [rep("on_hold", -1), rep("interview", -6)], packs, apps)) == [("technical", "on_hold")]
    assert res(A.pipeline("Zeta", "Senior Data Engineer", [rep("interview", -1, "", "technical", day(3)[:16]), rep("on_hold", -2), rep("interview", -6)], packs, apps))[-1] == ("technical", "upcoming")
    # rescheduled by a newer email, earlier or later, past its old date: the new date counts
    old = {**pack("Senior Analytics Engineer", "technical", -1), "updated": day(-5)[:10]}
    for n, result in ((2, "upcoming"), (-3, "waiting")):
        moved = [rep("interview", -2, "New time for your interview", "technical", day(n)[:16] + "+00:00")]
        rs = A.pipeline("Zeta", "Senior Analytics Engineer", moved, [old], apps)
        assert [(r["stage"], r["result"], r["when"]) for r in rs] == [("technical", result, day(n)[:16] + "+00:00")], rs
    # a plain "next steps" after every known round is a new round, so the one before it passed; before them it adds nothing
    reps = [rep("interview", -1, "Next steps"), rep("interview", -12, "Call with our recruiter")]
    assert res(A.pipeline("Zeta", "Senior Analytics Engineer", reps, packs[:1], apps[:1])) == [("hr", "passed"), ("interview", "invited")]
    assert res(A.pipeline("Zeta", "Senior Data Engineer", [rep("interview", -12, "Let's talk"), rep("interview", -11, "Call with our recruiter")][::-1], [], [])) == [("hr", "invited")]
    # no prep packs: the stage comes from the reply, named or guessed from its subject; an offer passes them all
    reps = [rep("offer", -1), rep("interview", -3, "Marked by you", "hiring_manager", day(-2)[:16]), rep("interview", -8, "Call with our recruiter")]
    assert res(A.pipeline("Eta", "Analyst", reps, [], [])) == [("hr", "passed"), ("hiring_manager", "passed"), ("offer", "offer")]
    assert res(A.pipeline("Eta", "Analyst", [rep("interview", -1, "Let's talk")], [], [])) == [("interview", "invited")]
    # the owner records a stage and its date: kept on the reply; an unknown stage or a bad date is dropped
    c = TestClient(main.app)
    c.post("/mark", data={"company": "Theta", "role": "BI Analyst", "outcome": "interview", "stage": "technical", "when": "2026-01-05T10:00", "tz": "-120"})
    c.post("/mark", data={"company": "Theta", "role": "BI Analyst", "outcome": "interview", "stage": "boss", "when": "soon"})
    a, b = sorted([r for r in A.replies() if r["company"] == "Theta"], key=lambda r: r["i"])[:2]
    assert (a["stage"], a["when"], a["subject"]) == ("technical", "2026-01-05T10:00+02:00", "Marked by you: interview (Technical)"), a
    assert (b["stage"], b["when"]) == ("", ""), b
    p = c.get("/replies?sel=%d" % a["i"]).text
    assert "Interview stages" in p and "Passed" in p and "Invited, no date yet" in p and 'name="stage"' in p and 'type="datetime-local"' in p
    # rejected after it: not passed, on Replies and on the archived Interview study card
    time.sleep(1.1)  # marks are timed to the second
    c.post("/mark", data={"company": "Theta", "role": "BI Analyst", "outcome": "rejected"})
    write("study/jd/theta-x.json", json.dumps({"company": "Theta", "role": "BI Analyst"}))
    assert "Not passed" in c.get("/replies?sel=%d" % a["i"]).text
    sp = c.get("/study").text
    assert sp.index("Archive ·") < sp.index("<strong>Theta</strong>") < sp.index("Not passed")
    # on hold instead: archived too, shown as "Role on hold", and it leaves Your interviews on Today
    time.sleep(1.1)
    c.post("/mark", data={"company": "Theta", "role": "BI Analyst", "outcome": "on_hold", "note": "Role paused"})
    sp = c.get("/study").text
    assert sp.index("Archive ·") < sp.index("<strong>Theta</strong>") < sp.index("Role on hold") and "rejected, on hold or closed" in sp
    assert "Role on hold" in c.get("/replies?sel=%d" % a["i"]).text and "On hold" in c.get("/replies?sel=%d" % a["i"]).text
    assert "How did Theta" not in c.get("/").text
    os.remove(os.path.join(A.WS, "study", "jd", "theta-x.json"))
    path = os.path.join(A.WS, "tracker", "replies.jsonl")
    keep = [line for line in open(path, encoding="utf-8") if '"Theta"' not in line]
    open(path, "w", encoding="utf-8").writelines(keep)


def dotted_phones():
    import re
    for script in ("selfcheck.py", "export_dashboard.py"):
        src = open(os.path.join(init.TEMPLATE, "scripts", script), encoding="utf-8").read()
        start = src.index("PHONE = re.compile(")
        end = src.index("\nEMAIL" if script == "export_dashboard.py" else "\nCHATS", start)
        ns = {"re": re}
        exec(src[start:end], ns)
        for number in ("050.123.4567", "+971.50.123.4567", "0100.123.4567"):
            assert ns["PHONE"].search("call " + number), (script, number)
    assert not ns["PHONE"].search("version 1.2.0")


def market_and_performance():
    """Today shows how far applications get, which channels work, and the skills the job descriptions ask for."""
    from app import tasks as TK
    c = TestClient(main.app)
    paths = [os.path.join(A.WS, "tracker", n) for n in ("applied_log.jsonl", "replies.jsonl")]
    old = [open(p_, encoding="utf-8").read() if os.path.exists(p_) else None for p_ in paths]
    jd = os.path.join(A.WS, "study", "jd")
    if os.path.isdir(jd):
        os.rename(jd, jd + ".away")  # job descriptions pasted by earlier checks
    try:
        write("config/setup_state.md", "SETUP COMPLETE")
        write("tracker/applied_log.jsonl", "\n".join(json.dumps(a) for a in (
            {"date": "2026-12-01", "company": "Ada", "title": "AE", "channel": "linkedin-easy-apply", "status": "applied", "report": "applications/m_ada/report.md"},
            {"date": "2026-12-02", "company": "Bo", "title": "DE", "channel": "linkedin-easy-apply", "status": "applied", "report": "applications/m_bo/report.md"},
            {"date": "2026-12-03", "company": "Cy", "title": "AE", "channel": "greenhouse", "status": "applied"},
            {"date": "2026-12-04", "company": "Di", "title": "BI", "channel": "linkedin-easy-apply", "status": "applied"})) + "\n")
        write("tracker/replies.jsonl", "\n".join(json.dumps(r) for r in (
            {"date": "2026-12-05", "company": "Ada", "role": "AE", "outcome": "interview", "subject": "Chat?"},
            {"date": "2026-12-09", "company": "Ada", "role": "AE", "outcome": "rejected", "subject": "No"},   # interviewed, then rejected
            {"date": "2026-12-05", "company": "Bo", "role": "DE", "outcome": "received", "subject": "Thanks"},
            {"date": "2026-12-06", "company": "Cy", "role": "AE", "outcome": "recruiter_reply", "subject": "Hi"})) + "\n")
        # only the job description counts: the rest of a report holds the owner's own answers
        write("applications/m_ada/report.md", "# Ada\n## Job description\nStrong SQL and dbt. AWS a plus.\n## Answers\nKafka and Snowflake at my last job\n")
        write("applications/m_bo/report.md", "# Bo\n## Job description\nSQL, Python and Spark. Data quality matters.\n")
        os.makedirs(os.path.join(A.WS, "profile", "cv_text"), exist_ok=True)
        write("profile/cv_text/zz_test_cv.txt", "Skills: SQL, Python, data-quality checks")
        apps = A.match_replies(A.applications(), A.replies())
        p = main.performance(apps)
        assert {k: p["all"][k] for k in ("sent", "confirmed", "replied", "interviews", "offers", "rejected", "silent")} == \
            {"sent": 4, "confirmed": 3, "replied": 2, "interviews": 1, "offers": 0, "rejected": 1, "silent": 2}, p["all"]
        li = p["channels"][0]
        assert li["channel"] == "linkedin-easy-apply" and (li["sent"], li["replied"], li["interviews"], li["rate"]) == (3, 1, 1, 33)
        m = TK.market_skills()
        got = {x["skill"]: x for x in m["skills"]}
        assert m["jds"] == 2 and got["SQL"]["n"] == 2 and got["SQL"]["share"] == 100 and got["SQL"]["in_cv"] is True, (m, os.listdir(os.path.join(A.WS, "profile", "cv_text")))
        assert m["groups"][0]["name"] == "Programming languages" and [x["skill"] for x in m["groups"][0]["skills"]] == ["SQL", "Python"] and got["dbt"]["group"] == "Pipelines and orchestration"
        assert got["dbt"]["in_cv"] is False and got["Data quality"]["in_cv"] is True and "Kafka" not in got and "Snowflake" not in got and m["skills"][0]["skill"] == "SQL"
        home = c.get("/").text
        assert "How far your applications get" in home and "Which channels work" in home and "LinkedIn Easy Apply" in home
        assert "What the market asks for" in home and "<span class=\"sr-only\">, not in your CV</span>" in home and "<span class=\"sr-only\">, in your CV</span>" in home and home.index(">SQL <b>") < home.index(">Python <b>") and "<h3>Programming languages</h3>" in home and "2 of 2 in your CV" in home and home.index("<h3>Programming languages</h3>") < home.index("<h3>Pipelines and orchestration</h3>") and "Asked for in 1 in 5 jobs or more, not in your CV:</strong> AWS, dbt, Spark" in home
        assert "Best reply rate with 3 or more sent: <strong>LinkedIn Easy Apply</strong>, 33%" in home and "Most applications: <strong>LinkedIn Easy Apply</strong>, 3." in home
    finally:
        for p_, t in zip(paths, old):
            if t is None:
                os.remove(p_)
            else:
                with open(p_, "w", encoding="utf-8") as f:
                    f.write(t)
        for f_ in ("applications/m_ada/report.md", "applications/m_bo/report.md", "profile/cv_text/zz_test_cv.txt"):
            os.remove(os.path.join(A.WS, f_))
        if os.path.isdir(jd + ".away"):
            os.rename(jd + ".away", jd)


def reply_actions_today():
    """Today lists each reply the inbox check judged to need the owner; answered ones, ones that need nothing, and
    roles on hold drop out of Open; a reply not judged yet is counted, not called waiting."""
    import datetime as dt
    c = TestClient(main.app)
    paths = [os.path.join(A.WS, "tracker", n) for n in ("applied_log.jsonl", "replies.jsonl", "reply_actions.jsonl", "replies_cleared.txt")]
    old = [open(p_, encoding="utf-8").read() if os.path.exists(p_) else None for p_ in paths]
    day = lambda n: (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rep = lambda co, o, n, th: {"date": day(n)[:10], "at": day(n), "company": co, "role": "", "outcome": o, "subject": co + " wrote", "thread": th}
    try:
        write("config/setup_state.md", "SETUP COMPLETE")
        write("tracker/applied_log.jsonl", json.dumps({"date": day(-20)[:10], "company": "Onyx", "title": "BI", "status": "applied"}) + "\n")
        write("tracker/replies.jsonl", "\n".join(json.dumps(r) for r in (
            rep("Kappa", "recruiter_reply", -3, "k1"), rep("Lumo", "recruiter_reply", -4, "l1"), rep("Mira", "recruiter_reply", -2, "m1"),
            rep("Nova", "recruiter_reply", -1, "n1"), rep("Onyx", "on_hold", -1, "o1"),
            dict(rep("Kappa", "recruiter_reply", -2, "k1"), inbox="You", subject="Marked by you: note"))) + "\n")
        write("tracker/reply_actions.jsonl", "\n".join(json.dumps(r) for r in (
            {"thread": "k1", "at": day(0), "action": "reply", "note": "Kappa asks for your notice period; a draft is ready.", "replied": False},
            {"thread": "l1", "at": day(-1), "action": "reply", "note": "Old judgement", "replied": False},
            {"thread": "l1", "at": day(0), "action": "reply", "note": "Lumo", "replied": True},   # newest line wins; answered
            {"thread": "n1", "at": day(-3), "action": "call", "note": "Judged before Nova's newest message", "replied": False},
            {"thread": "x", "at": day(0), "action": "hack", "note": "unknown action, ignored"})) + "\n")
        write("tracker/replies_cleared.txt", "")
        home = c.get("/").text
        assert "Kappa asks for your notice period; a draft is ready." in home and ">Answer</a>" in home, home[home.find("What needs you"):][:1500]
        assert "Old judgement" not in home and "recruiters waiting on an answer" not in home
        assert "2 recruiter messages not checked yet" in home  # Mira, and Nova: its judgement is older than its newest message
        rp = c.get("/replies").text
        opened, fyi = rp[rp.index("Open ·"):rp.index("Nothing to do ·")], rp[rp.index("Nothing to do ·"):]
        assert "Kappa" in opened and "Mira" in opened and "Lumo" not in opened and "Lumo" in fyi and "Onyx" not in opened
        i = next(r["i"] for r in A.replies() if r["company"] == "Lumo")
        d = c.get("/replies?sel=%d" % i).text
        assert "Nothing to do:</strong> Lumo" in d
        d = c.get("/replies?sel=%d" % next(r["i"] for r in A.replies() if r["company"] == "Kappa" and r["inbox"] != "You")).text
        d = d[d.index('id="detail"'):]
        assert d.index("Kappa wrote") < d.index("Marked by you: note")  # their message first, the owner's own note after
    finally:
        for p_, t in zip(paths, old):
            if t is None:
                if os.path.exists(p_):
                    os.remove(p_)
            else:
                with open(p_, "w", encoding="utf-8") as f:
                    f.write(t)


if __name__ == "__main__":
    demo()
