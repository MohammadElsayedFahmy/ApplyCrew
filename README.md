<p align="center"><img src="docs/banner.svg" alt="ApplyCrew" width="100%"></p>

# ApplyCrew

A crew of AI agents that does the repetitive part of a job search. It finds new jobs, fills in applications with your real CV, reads employer replies and tells you when someone wants to talk. It runs on your own computer in Docker, and you use it in your web browser.

![The dashboard (made-up data)](docs/guide/screenshots/05-dashboard.png)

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

**Hear about new versions:** on this GitHub page, click **Watch** → **Custom** → **Releases**, and GitHub emails you each one. The app also shows a banner when a new version is out.

**Never run `docker compose down -v`.** It deletes all your data.

## Good to know

- It uses only facts from your CV and your answers.
- It never creates accounts, types passwords or pays for anything.
- Your files stay on your computer. What the agent reads goes to the AI provider you sign in to.
- Job sites have their own rules, and some may limit accounts that use automation. You're responsible for what is sent in your name.
- Friends run their own copy with their own accounts. Never share your `.env`, backups or data.
- Found a problem? **Send feedback** in the app's menu opens an email with the details filled in.

Everything else (each page, agents, security, troubleshooting) is in the [user guide](docs/GUIDE.md). What changed in each version: [CHANGELOG.md](CHANGELOG.md). Developers: [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and licence

Built on [ApplyCrew by MohammedNeana](https://github.com/MohammedNeana/ApplyCrew), which also runs [without Docker in the Claude desktop app](README.desktop.md) ([العربية](README.ar.md)). Released under the [MIT licence](LICENSE).

No prebuilt image is shipped. Your build downloads third-party software under its own terms, including Claude Code ([Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance)), OpenAI Codex, Gemini CLI, Playwright MCP, Chromium, nginx, ttyd and KasmVNC. Check those terms before you share a built image. Not affiliated with or endorsed by Anthropic, OpenAI or Google.
