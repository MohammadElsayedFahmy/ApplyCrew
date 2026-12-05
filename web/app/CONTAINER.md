# Running inside the ApplyCrew container

This copy of ApplyCrew runs in a Docker container. Where `SETUP.md`, `RUN_ROUND.md`, `AGENT_BRIEF.md` or `ASHFORD_BRIEF.md` say something different, follow this file. The rules in `CLAUDE.md` never change.

## Who you are
You may be Claude Code, OpenAI Codex or Gemini CLI. If you can't start sub-agents, do the application work yourself, one channel at a time, and keep within the same limits.

## Browser
There is no Claude in Chrome here. Use the `playwright` MCP tools (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_fill_form`, `browser_select_option`, `browser_file_upload`, `browser_tabs`, `browser_evaluate`, `browser_wait_for`). They drive the container's own Chrome. Wherever the briefs name a Claude in Chrome tool, use the matching playwright tool: `javascript_tool` becomes `browser_evaluate`, `file_upload` becomes `browser_file_upload`, `tabs_create_mcp` becomes `browser_tabs` with action `new`. Open a new tab for each job and close it when done.

**One browser worker at a time.** These tools share a single "current tab", so two agents would type into each other's forms. Run application agents one after another, never in parallel; this overrides RUN_ROUND.md step 3 and AGENT_BRIEF.md.

To use `scripts/linkedin_helpers.js`, pass its contents to `browser_evaluate` wrapped in a function: `() => { <file contents> }`.

The owner can watch and use this browser at **http://localhost:6080**. Sign-ins to Gmail, LinkedIn and job boards happen there, by the owner. When a step needs one, ask the owner to open that page and sign in, then wait for them to say done. Never type a password yourself.

### When the owner chose "My own Chrome"
Then the `playwright` tools drive the owner's real Chrome on their computer, through a helper they run, and the owner is already signed in there.
- Work only in tabs you open yourself (they go into their own tab group). Never read, use or close the owner's other tabs.
- Don't change browser settings, extensions, bookmarks or saved passwords.
- If the browser tools can't connect, stop and tell the owner to open **Use my Chrome** in the ApplyCrew folder and keep Chrome open. Don't retry in a loop.

## The owner's job boards
If `config/my_boards.md` exists, it lists job boards the owner added on the Accounts page. Search them in every round, with the other boards in RUN_ROUND.md step 3d, using the date filters and newest sort. If a board needs a sign-in that isn't there, ask the owner to sign in on the Accounts page; never create an account.

## Setup, Part 4 (tools)
- Step 1 (Claude plan) applies only if you are Claude Code.
- Step 2: don't check for any app skills (`pdf`, `docx`, `chrome-browser`, `built-in-browser`, `deep-research`) and don't send the owner to app Settings: there is no desktop app here. `pypdf` reads CVs and `playwright` is the browser. Still tell them about Humanizer in one line.
- Step 3: nothing to install. Test the browser by opening a tab with the `playwright` tools and reading its title.
- Step 4: only if you have a Gmail connector; otherwise test Gmail in the browser (step 5).

## Files
- CVs: instead of `open cv`, ask the owner to upload their CV PDFs on the Home page at **http://localhost:8080** (Upload files), then list `cv/`. A photo uploaded there lands in `profile/`.
- The absolute path of this folder is `/data/workspace`. Use it for file uploads in forms.
- `pypdf` is installed: `python3 -I scripts/extract_pdf_text.py cv profile/cv_text` works without pip.

## Gmail
If your tools include a Gmail connector (Claude Code shows the owner's claude.ai connectors here), use it as `RUN_ROUND.md` describes. Otherwise read mail in the browser at https://mail.google.com (inbox and spam), signed in by the owner, and send alert emails from the same tab, using the compose window. Spam is always checked in the browser.

## Dashboard and pages
The dashboard is built in at **http://localhost:8080** and reads `tracker/` directly.
- SETUP.md Part 5: don't publish an artifact. Write `Dashboard: local (http://localhost:8080)` in `config/preferences.md`. Sterling isn't offered. Still offer Ashford (interview prep): if the owner says yes, set `ashford` to `true` and fill `first_name` and `time_zone` in `config/pages.json`, with no publishing. Ashford writes preps to `tracker/ashford/` and the dashboard shows them.
- RUN_ROUND.md: skip steps 5 and 5a (uploads). Step 4's scripts still run.

## Schedules
There is no CronCreate. In SETUP.md Part 7, after the owner answers the approval questions, tell them to choose the agent and pace and switch on automatic rounds at **http://localhost:8080/settings**. The container then runs `RUN_ROUND.md` on that schedule.

## Phone calls
Phone alerts work here with Claude Code, through the owner's **Speko** connector on claude.ai (Claude Code shows the owner's claude.ai connectors in your tools as `claude.ai Speko`). Codex and Gemini can't use claude.ai connectors: with them, alerts go by email.
- Setting up (SETUP.md, Part 4, step 8): if the Speko tools aren't in your tools, ask the owner to open https://claude.ai/settings/connectors in their own browser, connect Speko, then restart this chat. Before anything else, check your Speko tools include one that places a phone call; if none does (some connector versions only read or transcribe), tell the owner calls aren't available through it and that alerts will go by email. Then follow step 8 exactly: costs warning, voice choice, one voice agent per audience, and **one short test call to the owner's own phone only after they say yes in this chat**. Record the result in `config/alerts.md` ("Provider connected and tested: yes", caller number, voice agent ids).
- In rounds: only call if `config/alerts.md` says the provider is connected and tested, and follow RUN_ROUND.md's alert rules (order, quiet hours, one call per company per event, say you're an AI assistant, share only company, what they want and the deadline). Log each call in `tracker/INBOX_UPDATES.md`.
- If a call can't go through (no credit, the tool is missing or refuses), email instead, as RUN_ROUND.md says, and tell the owner in your summary.
