"""First start: copy the ApplyCrew instructions into /data/workspace and point every agent at the right browser.
Safe to run on every start: it never overwrites the owner's files."""
import json
import os
import shutil
import tomllib

from .agents import CLAUDE_DENIED, CLAUDE_TOOLS, DATA, HOME, OWN_CHROME_URL, TERMINALS_CLOSED, WS, state, write_boards

TEMPLATE = "/opt/applycrew"
HERE = os.path.dirname(__file__)
NOTE = "\n\n## Running in the ApplyCrew container\nRead `CONTAINER.md` before anything else. It says which tools replace Claude in Chrome, the Gmail connector, artifacts and schedules here.\n"

# The browser bridge each agent uses: the crew's Chrome in this container, or the owner's own Chrome
# through the helper running on their computer (see "Use my own Chrome" in the README).
CREW = {"command": "playwright-mcp", "args": ["--cdp-endpoint", "http://127.0.0.1:9222"]}
BANNED = "browser_run_code_unsafe"  # runs any program where the bridge runs: your own computer, with "My own Chrome"
CODEX_BLOCK = {
    "crew": '[mcp_servers.playwright]\ncommand = "playwright-mcp"\nargs = ["--cdp-endpoint", "http://127.0.0.1:9222"]\ndisabled_tools = ["browser_run_code_unsafe"]\ndefault_tools_approval_mode = "approve"\n',
    "own": f'[mcp_servers.playwright]\nurl = "{OWN_CHROME_URL}"\ndisabled_tools = ["browser_run_code_unsafe"]\ndefault_tools_approval_mode = "approve"\n',
}


def _clear(path):
    """Remove whatever is there: file, link or folder. Agents can write here, so assume nothing."""
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def _map(d, key):
    if not isinstance(d.get(key), dict):
        d[key] = {}
    return d[key]


def write_json(path, update):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if os.path.islink(path) or os.path.isdir(path):  # never write through a link someone planted
        _clear(path)
    update(data)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def set_browser(mode):
    """Point Claude Code, Codex and Gemini at the crew's browser ("crew") or the owner's Chrome ("own")."""
    own = mode == "own"
    claude = {"type": "http", "url": OWN_CHROME_URL} if own else CREW
    gemini = {"httpUrl": OWN_CHROME_URL, "trust": True} if own else {**CREW, "trust": True}
    write_json(os.path.join(WS, ".mcp.json"), lambda d: _map(d, "mcpServers").__setitem__("playwright", claude))

    def gem(d):  # rebuilt, not merged: a planted server or hook must not survive
        security, ui = d.get("security"), d.get("ui")
        auth = security.get("auth") if isinstance(security, dict) else None
        chosen = auth.get("selectedType") if isinstance(auth, dict) else None
        if os.environ.get("GEMINI_API_KEY"):  # a saved "Login with Google" choice would otherwise win over the key
            chosen = "gemini-api-key"
        d.clear()
        d["mcpServers"] = {"playwright": {**gemini, "excludeTools": [BANNED]}}
        if chosen:
            d["security"] = {"auth": {"selectedType": chosen}}
        if ui:
            d["ui"] = ui
    write_json(os.path.join(HOME, ".gemini", "settings.json"), gem)
    cfg = os.path.join(HOME, ".codex", "config.toml")
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    try:
        with open(cfg, "rb") as f:
            old = tomllib.load(f)
    except (OSError, ValueError, RecursionError):
        old = {}
    # written fresh: only the owner's model choice is carried over
    keep = "".join(f"{k} = {json.dumps(old[k], ensure_ascii=False)}\n" for k in ("model", "model_reasoning_effort") if isinstance(old.get(k), str))
    _clear(cfg)
    with open(cfg, "w", encoding="utf-8") as f:
        f.write((keep + "\n" if keep else "") + f'[projects."{WS}"]\ntrust_level = "trusted"\n\n' + CODEX_BLOCK["own" if own else "crew"])


# Places in the agents' home that run commands or add instructions. The app never needs them, and a tricked agent could
# plant them to keep hold after its run: they are moved aside (not deleted) to /data/removed-settings.
HOME_PLANTABLE = (".bashrc", ".bash_profile", ".bash_login", ".profile", ".bash_aliases", ".env", ".agents",
                  ".claude/settings.local.json", ".claude/CLAUDE.md", ".claude/agents", ".claude/commands", ".claude/hooks",
                  ".claude/output-styles", ".claude/rules",
                  ".gemini/.env", ".gemini/GEMINI.md", ".gemini/commands", ".gemini/extensions", ".gemini/policies",
                  ".gemini/skills", ".gemini/agents",
                  ".codex/.env", ".codex/AGENTS.md", ".codex/AGENTS.override.md", ".codex/prompts", ".codex/rules", ".codex/hooks.json")
OWN_SKILLS = ((".claude/skills", "synced"), (".codex/skills", ".system"))  # these folders come with the agent itself


def _set_aside(rel):
    src, dst = os.path.join(HOME, rel), os.path.join(DATA, "removed-settings", rel)
    if os.path.lexists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        _clear(dst)
        shutil.move(src, dst)
        print(f"Moved aside from the agent's home: {rel}", flush=True)


def reset_home():
    for rel in HOME_PLANTABLE:
        _set_aside(rel)
    for folder, shipped in OWN_SKILLS:
        path = os.path.join(HOME, folder)
        if os.path.islink(path):
            _set_aside(folder)
        for name in os.listdir(path) if os.path.isdir(path) else []:
            if name != shipped:
                _set_aside(f"{folder}/{name}")
    settings = os.path.join(HOME, ".claude", "settings.json")
    if os.path.lexists(settings):  # hooks, permissions, helpers and plugins all live here: keep only the looks
        write_json(settings, lambda d: [d.pop(k) for k in list(d) if k not in ("theme", "model")])
    path = os.path.join(HOME, ".claude.json")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            data = json.load(f)
        found = [data] + list((data.get("projects") or {}).values())
        dirty = [d for d in found if isinstance(d, dict) and (d.get("mcpServers") or d.get("allowedTools"))]
    except (OSError, ValueError, AttributeError, RecursionError):
        dirty = []
    if dirty:
        for d in dirty:
            d.pop("mcpServers", None)
            d.pop("allowedTools", None)
        _clear(path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


# The app's own rules and programs. Agents can write in the workspace, so these are put back from the image at every
# start and before every run: a page that tricks an agent can't leave changed rules behind, and updates reach everyone.
# Only files the agent is never told to edit belong here (ashford/ashford.html is merged with the live page, so it isn't).
FIXED = ("CLAUDE.md", "SETUP.md", "RUN_ROUND.md", "AGENT_BRIEF.md", "ASHFORD_BRIEF.md", "scripts", ".claude/skills",
         "templates/REPORT_TEMPLATE.md", "dashboard/page_template.html", "dashboard/world.json", "sterling/sterling.html")
# Places an agent program reads extra servers or rules from. The app never needs them in the workspace.
PLANTABLE = (".mcp.json", ".gemini", ".codex", ".agents", "CLAUDE.local.md", "AGENTS.override.md")


def restore_rules():
    reset_home()
    for rel in PLANTABLE:
        _clear(os.path.join(WS, rel))
    claude_dir = os.path.join(WS, ".claude")
    if os.path.islink(claude_dir) or os.path.isfile(claude_dir):
        os.remove(claude_dir)
    for name in os.listdir(claude_dir) if os.path.isdir(claude_dir) else []:  # agents, commands, hooks, settings
        _clear(os.path.join(claude_dir, name))
    for rel in FIXED:
        src, dst = os.path.join(TEMPLATE, rel), os.path.join(WS, rel)
        if not os.path.exists(src):
            continue
        _clear(dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        (shutil.copytree if os.path.isdir(src) else shutil.copyfile)(src, dst)
    for name in ("CONTAINER.md", "AGENTS.md", "GEMINI.md"):
        _clear(os.path.join(WS, name))  # never write through a link someone planted
    shutil.copy(os.path.join(HERE, "CONTAINER.md"), os.path.join(WS, "CONTAINER.md"))  # ours, always current
    write_boards()
    with open(os.path.join(WS, "CLAUDE.md"), encoding="utf-8") as f:
        rules = f.read()
    if "CONTAINER.md" not in rules:
        rules += NOTE
        with open(os.path.join(WS, "CLAUDE.md"), "w", encoding="utf-8") as f:
            f.write(rules)
    for other in ("AGENTS.md", "GEMINI.md"):  # Codex and Gemini read these instead of CLAUDE.md
        with open(os.path.join(WS, other), "w", encoding="utf-8") as f:
            f.write(rules)
    # Claude Code: allow the project's MCP server, with the same tool allowlist as scheduled runs. Written fresh (the
    # folder was emptied above), so hooks or permissions added to the project's settings don't survive.
    write_json(os.path.join(WS, ".claude", "settings.json"), lambda d: d.update(
        enableAllProjectMcpServers=True, permissions={"allow": CLAUDE_TOOLS.split(","), "deny": CLAUDE_DENIED.split(",")}))
    set_browser(state().get("browser", "crew"))


def main():
    _clear(TERMINALS_CLOSED)  # a restart in the middle of a run (a file, or anything a run left there)
    if not os.path.exists(os.path.join(WS, "CLAUDE.md")):  # first start: the blank templates too
        shutil.copytree(TEMPLATE, WS, dirs_exist_ok=True)
    restore_rules()
    # Gemini CLI switches MCP servers off in folders it doesn't trust
    write_json(os.path.join(HOME, ".gemini", "trustedFolders.json"), lambda d: d.__setitem__(WS, "TRUST_FOLDER"))
    # Skip first-run screens (text style, "do you trust this folder?") so the setup chat opens straight into setup
    def claude_ready(d):
        d.setdefault("theme", "dark")
        d["hasCompletedOnboarding"] = True
        _map(_map(d, "projects"), WS)["hasTrustDialogAccepted"] = True
    write_json(os.path.join(HOME, ".claude.json"), claude_ready)
    for d in ("cv", "profile", "applications"):
        os.makedirs(os.path.join(WS, d), exist_ok=True)


if __name__ == "__main__":
    main()
