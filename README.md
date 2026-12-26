<p align="center"><img src="docs/banner.svg" alt="ApplyCrew" width="100%"></p>

<p align="center">
  <a href="https://github.com/MohammadElsayedFahmy/ApplyCrew/releases/latest"><img src="https://img.shields.io/github/v/release/MohammadElsayedFahmy/ApplyCrew?label=version" alt="Latest version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/runs%20in-Docker-2496ED" alt="Runs in Docker">
</p>

# ApplyCrew

A crew of AI agents that does the repetitive part of a job search. It finds new jobs, fills in applications with your real CV, reads employer replies and tells you when someone wants to talk. It can do the same for friends you invite, in their own name. It runs on your own computer in Docker, and you use it in your web browser.

![Today: what needs you first (made-up data)](docs/guide/screenshots/32-today.png)

## What it does

| | |
|---|---|
| **Applies for you.** Finds fresh jobs on the boards you choose and fills in each form with facts from your CV and your answers. | **Reads every reply.** One row per job, with what needs you on top: interviews, tests, offers and recruiters. Automatic "we got your application" emails are folded away. |
| **Gets you ready.** When an employer invites you, the job gets its own page under **Interviews**: its stages, a prep pack for each round and a study guide. Rejected jobs move to an archive. | **Keeps you in charge.** Each application waits for your approval, or goes out by itself only when it fits (your choice). The crew never replies to employers for you. |
| **Helps your friends.** Invite a friend by email: they install nothing, and the crew searches and applies for them in their own name. | **Tells the truth.** Every line of a letter or tailored resume must trace back to the real resume, or it isn't sent. |

<table>
  <tr>
    <td width="50%"><img src="docs/guide/screenshots/33-approvals.png" alt="Approvals: one application at a time"><br><sub><b>Approvals</b>: one application at a time, with the reason it waits</sub></td>
    <td width="50%"><img src="docs/guide/screenshots/35-friend.png" alt="A friend's page"><br><sub><b>A friend's page</b>: their numbers, details, skills gaps and history</sub></td>
  </tr>
</table>

<sub>All screenshots use made-up data.</sub>

## Install

**You need:**
- A computer with 8 GB of free disk space: Mac, Windows 10/11, or Linux.
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), installed and open. On Linux, Docker Engine with Compose 2.24 or newer.
- [Git](https://git-scm.com/downloads). On a Mac, it comes with the Xcode tools: run `git --version` and accept the install.
- A paid plan for an AI agent. Claude Code (Claude Pro or Max) is recommended; OpenAI Codex and Gemini CLI also work but are experimental.

**Then, in a terminal** (on Windows, PowerShell):

```bash
git clone https://github.com/MohammadElsayedFahmy/ApplyCrew.git applycrew
cd applycrew
docker compose up -d --build
```

The first build takes 5 to 10 minutes. When it finishes, open **http://localhost:8080**.

## Set it up (about 30 minutes)

First, **set a password**: approving applications and inviting friends need it. Make a file named `.env` next to `docker-compose.yml` with the line `APP_PASSWORD='your-password'` (at least 6 characters; keep the single quotes if it has a `$`), then run `docker compose up -d`. You log in with the user name `crew`, and stay logged in for 6 hours.

Then **Getting started** walks you through it, one step per screen. Any step can be skipped and finished later, but nothing runs by itself until you've added a CV, what you're looking for and finished the setup chat.

![Getting started](docs/guide/screenshots/01-home-start.png)

1. **Welcome**: what the crew does, and what it never does.
2. **Your AI agent** (needed): sign in to Claude Code, OpenAI Codex or Gemini CLI. A sign-in box opens in the page; follow its link.
3. **Your resume** (needed): upload every version as a PDF or Word file. Add a photo only if forms in your country need one.
4. **What you're looking for** (needed): roles, places, on-site or remote, salary, notice and work permit. A box left empty stays empty.
5. **How applications go out** (needed): the 70% rule, the most sent per day, and approvals.
6. **Job sites** (optional): sign in to Gmail, LinkedIn and your job boards inside the crew's own browser. Later, under Settings → Accounts.
7. **Email connection** (optional): a mailbox for approval emails, your day's summary and [friends](#friends-optional).
8. **App password**: ticked once the password above is set.
9. **Questions with your agent** (needed): your agent asks the rest, one question at a time. Later, under Settings → Setup.
10. **What happens next**: what's still needed, and when the first round starts.

After that the crew works on its own: an application round every few hours and an inbox check in between. You can change how often in **Settings**.

## How it works

| Page | What it's for |
|---|---|
| **Today** | What needs you now, then how your search is going |
| **Approvals** | Each prepared application, one at a time: approve, edit or reject with a reason. Keys: A, E, R, J/K |
| **People** | Your resume, your friends, and invitations |
| **Inbox** | Employer replies with draft answers, and the mail quarantine |
| **Interviews** | Interview stages and a preparation guide for each round |
| **Settings** | Agents, accounts, pace, phone alerts, setup, activity and backup |

**Sending without asking you.** In Settings → Pace, **Send applications that fit without asking me** lets the app approve, on its own, applications with a match of 70% or more where every line of the letter and answers can be traced to the resume. A friend's application also has to use a site that needs no sign-in. Everything else waits on Approvals, with the reason.

![The switch in Settings (made-up data)](docs/guide/screenshots/36-settings-pace.png)

**One job pool.** Every job a round reads is saved once and offered, by code with no AI, to each person it fits. One job goes to one person, so friends never compete for the same role, and rounds search the web less.

## Friends (optional)

Invite a friend from **People → Friends and invitations**: the app writes the invitation and sends it from your mailbox. Friends install nothing. They reply with their resume and answers, or email your mailbox with the subject *ApplyCrew*, then confirm with "yes". After that:

- the crew searches for them in a clean browser with none of your sign-ins, and applies only through forms that need no account;
- jobs that need a sign-in (LinkedIn, Indeed, Workday and similar), or whose form asks for something they haven't sent (a photo, their current salary), are emailed to them, with what's missing, to apply themselves;
- their resume becomes a Word master. For jobs that match 70% or more, it's tailored, using only their own lines;
- they get an end-of-day email with what was sent, and a skills-gap report when it changes;
- they can change their details or job preferences by writing what to change in their own words; the app replies with what it understood and waits for their yes;
- they can reply **pause**, **resume**, **stop** or **no summary** at any time.

Their files and answers are stored encrypted, and the AI agents can't open them. Every attachment is virus-scanned and opened in a reader with no network.

![Friends and invitations (made-up data)](docs/guide/screenshots/34-friends.png)

**To switch friends on:**

1. Add the line `COMPOSE_PROFILES=friends` to `.env`. It starts two more containers: the mailroom and the ClamAV virus scanner (about 1.5 GB more memory). The file reader, which opens attachments with no network, always runs.
2. Connect a Gmail mailbox: turn on 2-Step Verification, create an [app password](https://myaccount.google.com/apppasswords), and make a file named `mail.env` next to `docker-compose.yml`:
   ```
   MAIL_ADDRESS=you@gmail.com
   MAIL_APP_PASSWORD=................
   MAIL_TEST_ONLY=1
   ```
   Only the mailroom reads this file: the crew and the app never see the password.
3. Run `docker compose up -d --build`. **Inbox → Email and quarantine** shows when it's working.

Test mode (`MAIL_TEST_ONLY=1`) sends every email meant for a friend to you instead, marked TEST. Set it to `0` when you're happy. `MAIL_TEST_ALLOW=a@x.com,b@y.com` lets those addresses get real email while test mode is on.

## Configure (optional)

Settings go in a file named `.env` next to `docker-compose.yml`, one per line. After changing it, run `docker compose up -d`.

| Line in `.env` | What it does |
|---|---|
| `APP_PASSWORD='...'` | The app's password (user name `crew`) |
| `COMPOSE_PROFILES=friends` | Switches on friends: the mailroom and virus scanner |
| `TZ=Europe/Berlin` | Your time zone, so dates and interview times match yours (default UTC) |
| `APP_PORT=8090` | Use another port if 8080 is taken |
| `APPLYCREW_MEM=8g` | The most memory ApplyCrew may use (default 6g) |
| `ANTHROPIC_API_KEY=...` (or `OPENAI_API_KEY`, `GEMINI_API_KEY`) | Use an API key instead of signing in |

Everything else, such as how often rounds run, which agent does what, and phone alerts, is set in the app under **Settings**.

## See how your search is going

**Today** puts what needs you first, then the numbers: how far your applications get, which channels bring replies, and which skills the jobs you apply to ask for, checked against your CV.

<table>
  <tr>
    <td width="50%"><img src="docs/guide/screenshots/30-performance.png" alt="How far applications get, and which channels work"><br><sub><b>How far applications get</b>: where they stop, and the reply rate of each channel</sub></td>
    <td width="50%"><img src="docs/guide/screenshots/31-market-skills.png" alt="Skills the market asks for, grouped, green if your CV has them"><br><sub><b>What the market asks for</b>: green if your CV names it, orange if not</sub></td>
  </tr>
</table>

## Every day

| To do this | Do this |
|---|---|
| Open the app | Open Docker Desktop, then go to http://localhost:8080 |
| Back up your files | **Settings** → **Backup** |
| Stop | `docker compose down` |
| Start | `docker compose up -d` |
| Update | On Windows, double-click `Update.bat` in the folder. Or: `git pull`, then `docker compose up -d --build` |

> [!CAUTION]
> **Never run `docker compose down -v`.** It deletes all your data.

## If something goes wrong

| Problem | Fix |
|---|---|
| The page won't open | Check Docker Desktop is open, then run `docker compose up -d` |
| `port is already allocated` | Add `APP_PORT=8090` to `.env` and open http://localhost:8090 |
| Rounds don't start | The side panel says what's missing: setup, a sign-in, or rounds paused |
| A run failed | **Settings** → **Activity** shows the reason |
| Approve is greyed out | Set `APP_PASSWORD` in `.env` (see Set it up) |
| The Email page says the mailroom isn't running | Add `COMPOSE_PROFILES=friends` to `.env`, then `docker compose up -d` |

More fixes are in the [user guide](docs/GUIDE.md#troubleshooting).

## Stay up to date

When a new version is out, the app shows a banner at the top of every page, with how to update and what's new. **Later** hides it until tomorrow. To check, the app asks GitHub for the latest version number twice a day; nothing about you is sent.

<table>
  <tr>
    <td width="72%"><img src="docs/guide/screenshots/27-home-update.png" alt="The update banner on the Home page"></td>
    <td width="28%"><img src="docs/guide/screenshots/29-phone-update.png" alt="The update banner on a phone"></td>
  </tr>
</table>

To get an email for each new version as well, click **Watch** → **Custom** → **Releases** at the top of this page. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## Good to know

- It uses only facts from your CV and your answers.
- It never creates accounts, types passwords or pays for anything.
- Your files stay on your computer. What the agent reads goes to the AI provider you sign in to.
- Job sites have their own rules, and some may limit accounts that use automation. You're responsible for what is sent in your name.
- Friends you invite never use your sign-ins, and their data is kept apart from yours. Never share your `.env`, `mail.env`, backups or data.
- Found a problem? [Open an issue](https://github.com/MohammadElsayedFahmy/ApplyCrew/issues).

Everything else (each page, agents, security, troubleshooting) is in the [user guide](docs/GUIDE.md). Developers: [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and licence

Built on [ApplyCrew by MohammedNeana](https://github.com/MohammedNeana/ApplyCrew), which also runs [without Docker in the Claude desktop app](README.desktop.md) ([العربية](README.ar.md)). Released under the [MIT licence](LICENSE).

No prebuilt image is shipped. Your build downloads third-party software under its own terms, including Claude Code ([Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance)), OpenAI Codex, Gemini CLI, Playwright MCP, Chromium, nginx, ttyd and KasmVNC. Check those terms before you share a built image. Not affiliated with or endorsed by Anthropic, OpenAI or Google.
