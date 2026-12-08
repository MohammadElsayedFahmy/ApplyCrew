<p align="center"><img src="docs/banner.svg" alt="ApplyCrew" width="100%"></p>

<p align="center">
  <a href="https://github.com/MohammadElsayedFahmy/ApplyCrew/releases/latest"><img src="https://img.shields.io/github/v/release/MohammadElsayedFahmy/ApplyCrew?label=version" alt="Latest version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/runs%20in-Docker-2496ED" alt="Runs in Docker">
</p>

# ApplyCrew

A crew of AI agents that does the repetitive part of a job search. It finds new jobs, fills in applications with your real CV, reads employer replies and tells you when someone wants to talk. It runs on your own computer in Docker, and you use it in your web browser.

![The dashboard (made-up data)](docs/guide/screenshots/05-dashboard.png)

## What it does

| | |
|---|---|
| **Applies for you.** Finds fresh jobs on the boards you choose and fills in each form with facts from your CV and your answers. | **Reads every reply.** One row per job, with what needs you on top: interviews, tests, offers and recruiters. Automatic "we got your application" emails are folded away. |
| **Gets you ready.** When an employer invites you, the job pops up under **Coming up**, with a practice assessment and, if you switch it on, a prep pack. Rejected jobs move to an archive. | **Keeps you in charge.** Heard back by phone? **Change the status** yourself and every page agrees. The crew never replies to employers for you. |

<table>
  <tr>
    <td width="50%"><img src="docs/guide/screenshots/07-replies.png" alt="Replies, one row per job"><br><sub><b>Replies</b>: what needs you, decisions, then confirmations</sub></td>
    <td width="50%"><img src="docs/guide/screenshots/28-interview-study.png" alt="Interview study with Coming up and Archive"><br><sub><b>Interview study</b>: coming interviews on top, rejected jobs archived</sub></td>
  </tr>
</table>

<sub>All screenshots use made-up data.</sub>

## Start it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), Git, and a paid plan for an AI agent. Claude Code (Claude Pro or Max) is recommended; OpenAI Codex and Gemini CLI also work but are experimental.

```bash
git clone https://github.com/MohammadElsayedFahmy/ApplyCrew.git applycrew
cd applycrew
docker compose up -d --build
```

The first build takes several minutes. Then open **http://localhost:8080** and follow the four steps on the Home page:

![The Home page](docs/guide/screenshots/01-home-start.png)

1. Sign in to your AI agent.
2. Upload your CV as a PDF.
3. Open **Setup** and answer the questions, one at a time (about 30 minutes).
4. Sign in to Gmail, LinkedIn and your job boards.

## Every day

| To do this | Do this |
|---|---|
| Open the app | Open Docker Desktop, then go to http://localhost:8080 |
| Back up your files | **Schedule and agent** → **Backup** |
| Stop | `docker compose down` |
| Start | `docker compose up -d` |
| Update | `git pull`, then `docker compose up -d --build` |

> [!CAUTION]
> **Never run `docker compose down -v`.** It deletes all your data.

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
- Friends run their own copy with their own accounts. Never share your `.env`, backups or data.
- Found a problem? [Open an issue](https://github.com/MohammadElsayedFahmy/ApplyCrew/issues).

Everything else (each page, agents, security, troubleshooting) is in the [user guide](docs/GUIDE.md). Developers: [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and licence

Built on [ApplyCrew by MohammedNeana](https://github.com/MohammedNeana/ApplyCrew), which also runs [without Docker in the Claude desktop app](README.desktop.md) ([العربية](README.ar.md)). Released under the [MIT licence](LICENSE).

No prebuilt image is shipped. Your build downloads third-party software under its own terms, including Claude Code ([Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance)), OpenAI Codex, Gemini CLI, Playwright MCP, Chromium, nginx, ttyd and KasmVNC. Check those terms before you share a built image. Not affiliated with or endorsed by Anthropic, OpenAI or Google.
