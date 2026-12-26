# ApplyCrew user guide

ApplyCrew is a crew of AI agents that runs your job search: it finds fresh jobs, fills in the application forms with your real CV, reads every reply in your inbox, and alerts you when an employer wants to talk.

It runs in Docker and works the same way as the original ApplyCrew:
- You sign in to an AI agent with **your own subscription**: **Claude Code**, **OpenAI Codex** or **Google Gemini CLI**. Claude and ChatGPT subscriptions need no API key. With two plans you can [combine agents](#using-more-than-one-agent).
- You type **Start**, and the agent walks you through setup, one question at a time.
- The agent applies from **its own Chrome**, which you can watch and sign in to.
- A **dashboard** shows everything it did, and applications wait for your approval unless they clearly fit.
- It can also search and apply for [friends you invite](#friends), who install nothing.

Everything stays on your computer, inside one Docker volume.

---

## 1. Install and start

**You need:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (free for personal use; on Linux, Docker Engine with Compose 2.24 or newer), Git, and a plan for at least one agent: Claude (Pro or Max) or ChatGPT (with Codex). Gemini needs an API key or a business licence.

```bash
git clone https://github.com/MohammadElsayedFahmy/ApplyCrew.git applycrew
cd applycrew
docker compose up -d --build
```

The first start builds the image on your computer and downloads the agent programs from their publishers, so it takes several minutes. Then open **http://localhost:8080**.

## 2. First-time setup (about 30 minutes)

### First: set a password

Approving applications, inviting friends and removing them need the app's password. Make a file named `.env` next to `docker-compose.yml` with this line, then run `docker compose up -d`:

```
APP_PASSWORD='your-password'
```

Use at least 6 characters, and keep the single quotes if it has a `$`. Your browser then asks for it: the user name is `crew`. You stay logged in for 6 hours.

Then **Getting started** opens: one step per screen, with a progress bar. Any step can be skipped and finished later; Today shows **Finish setting up: N steps left** until it's done. Nothing runs by itself until you've added a CV, your target roles and places, and finished the setup chat. The main steps:

### Step 1: sign in to your AI agent

Click **Sign in** on the agent you use. A sign-in page opens with the agent's own sign-in steps:

| Agent | What you do |
|---|---|
| Claude Code | Open the link it shows, sign in with your Claude account, and paste the code back |
| OpenAI Codex | Open the link it shows, sign in with your ChatGPT account, and enter the one-time code |
| Gemini CLI | Personal Google accounts (free, AI Pro, Ultra) no longer work. With a Gemini Code Assist business licence, choose **Login with Google**. With an API key, see below |

As soon as you're signed in, the page closes the sign-in and takes you back to Getting started, where the agent shows **Signed in**. You only sign in once: the sign-in is kept in the Docker volume.

To copy a link from the sign-in box, select it and press Ctrl+Shift+C (Cmd+C on Mac). To paste a code, press Ctrl+Shift+V (Cmd+V on Mac).

### Step 2: upload your CV

Upload every CV version you use, as PDF or Word. A Word file is checked (no macros, embedded objects or password) and made into a PDF; preview it to make sure it reads right. A photo is optional and only used when a form requires one.

Press **Preview** next to a CV or your photo to see it in the page (the photo also shows as a small picture next to its name). To change a file later, press **Replace** next to it (the file name stays the same) or **Remove**. If setup is already complete, also tell your agent on **Setup** that you updated your CV, so your saved profile catches up.

### What you're looking for, and how applications go out

The next two screens ask for your target roles and places, on-site or remote, salary, notice period and work permit, then how applications go out: the 70% rule, the most sent per day, and approvals. Leave a box empty if you'd rather not say; nothing is guessed. Your agent asks the rest in the setup chat.

### Step 3: sign in to Gmail, LinkedIn and job boards

Open **Settings → Accounts**. It lists Gmail, LinkedIn, Indeed, Bayt, Wuzzuf and Glassdoor, each with its status.

![Accounts](guide/screenshots/12-accounts.png)

Click **Sign in** on the Gmail card (or any other site). The site's sign-in page opens in the crew's browser, shown right on the page. Sign in as you normally would and tick "stay signed in".
- **Gmail, LinkedIn and Indeed** are checked automatically: as soon as you're in, the page takes you back to Accounts and shows **Signed in**.
- **Other sites:** press **I'm signed in** when you're done.

![Signing in to LinkedIn](guide/screenshots/13-account-signin.png)

The crew's browser fits the page and is sharp: you type, click and scroll in it like a normal browser window. **Copy and paste work both ways.** The first time, your browser may ask to allow clipboard access; choose Allow. If a paste ever doesn't arrive, click the field, paste into **Type into the browser** under the view, and press **Type**. Nothing typed there is saved.

Keep one view of the crew's browser open at a time. Two open views share one screen, so the one you opened last sets its size.

You sign in once. The sign-ins are kept in the Docker volume and survive restarts. The crew never types passwords itself.

To watch the crew work at any time, open **Settings → Crew's browser**.

![The crew's browser](guide/screenshots/04-crew-browser.png)

### Step 4: the setup chat

Open **Settings → Setup**. Your AI agent starts right there in the page and begins the original ApplyCrew setup with you. It reads your CV, then asks about you, your target roles, countries, salary and limits, one question at a time, and saves every answer. Type your answer and press Enter.

![The Setup page](guide/screenshots/16-setup.png)

- **Before you start**, on the left, shows what's still missing, with a link to fix each item.
- **Progress** follows you through the 8 parts of setup as you answer.
- If you stop halfway, come back to Setup and it picks up where you left off. **Restart chat** starts a fresh conversation at the same point.

If you'd rather use a plain terminal, open **Settings → Terminal**, start your agent (`claude`, `codex` or `gemini`) and type `Start`.

When setup is done, the first page is **Today** (see below). The **?** links in Settings open the matching step of Getting started again.

### Optional: use your own Chrome instead

You can let the crew work in **your own Chrome or Edge**, like the original ApplyCrew did. It then uses the sign-ins you already have, so there's nothing to sign in to on the Accounts page.

You need [Node.js](https://nodejs.org) (free) and Chrome or Edge. Safari isn't supported for this: Apple gives no way to work in your normal Safari with your sign-ins.

1. Open **Settings → Schedule and agent**, choose **My own Chrome**, and press **Save**.
2. In Chrome, add the [Playwright extension](https://chromewebstore.google.com/detail/playwright-extension/mmlmfjhmonkocbjadbfplnigmagldckm) (free, by Microsoft).
3. Click the extension's icon and copy the **token** it shows.
4. In the project folder, open the helper for your computer:
   - Mac: double-click **Use my Chrome.command**. The first time macOS blocks it: open System Settings → Privacy & Security and choose **Open Anyway** (on older macOS, right-click the file and choose Open). If it says it isn't executable, run `chmod +x "Use my Chrome.command"` once.
   - Windows: double-click **Use my Chrome.bat**.
   - Linux: run `./use-my-chrome.sh`.
5. Paste the token the first time it asks. Leave the helper's window open.

The page shows **Connected** when your Chrome is ready.

![Choosing My own Chrome](guide/screenshots/14-my-own-chrome.png)

Good to know:
- Chrome and the helper must stay open while rounds run. After a restart, open the helper again.
- On Linux the helper listens on Docker's own address (`docker0`), so Docker must be running before you start it. If the page never shows **Connected** and a firewall such as `ufw` is on, allow containers to reach port 8931, for example `sudo ufw allow from 172.16.0.0/12 to any port 8931 proto tcp`. (Untested here: Linux was not available.)
- The crew opens its own tabs in a separate tab group and leaves your other tabs alone. The helper won't let it open ApplyCrew's own pages, and while a round runs in your Chrome, ApplyCrew's terminals are closed (they reopen when it ends).
- While the helper is open, other programs and containers on your computer can reach it too, and through it your signed-in browser. Close its window when you're not using it.
- To go back to the crew's own browser, choose **The crew's browser** and save.

![Accounts when using your own Chrome](guide/screenshots/15-accounts-own.png)

---

## 3. Everyday use

> The screenshots below use made-up example data.

**On a phone or tablet,** the side menu folds into a **Menu** button at the top, with the crew's status inside it.

<p><img src="guide/screenshots/25-phone.png" alt="ApplyCrew on a phone" width="260"> <img src="guide/screenshots/26-phone-menu.png" alt="The menu on a phone" width="260"></p>

### Today
After setup, the start page becomes **Today**. It answers "what needs me, and how is my search going?":
- **What needs you**: things only you can do, each with a button, such as signing in again, saying how an interview went or answering a recruiter.
- Four numbers: applications sent, this week, heard back and in interviews, then the last 14 days.
- **Your interviews**, each with its stages.
- **How far your applications get**: how many were confirmed by the employer, got a reply from a person, reached an interview or test, or an offer.
- **Which channels work**: applications, replies, interviews and reply rate for each channel, with the busiest one and the best reply rate named.
- **What the market asks for**: the skills named in the job descriptions you applied to or pasted, grouped by what they do (languages, cloud, warehouses, pipelines, BI and more). Each skill shows the share of jobs that ask for it, in green when your CV names it and orange when it doesn't. The list covers data, cloud and analytics skills.
- Every application, with filters. Click one to see its full record.

**Run a round now** and **Invite a friend** sit at the top. **Showing** at the top right switches every page between you, everyone, or one friend.

The side panel says whether **automatic rounds** are on and when the next round and inbox check run, with **Pause rounds**. A bar shows on the page only when rounds are paused, blocked or off. Dates read *Today*, *Yesterday* or *3 Dec*, with times in your own time zone.

![Today](guide/screenshots/32-today.png)

<p><img src="guide/screenshots/30-performance.png" alt="How far applications get, and which channels work"></p>

![What the market asks for](guide/screenshots/31-market-skills.png)

### Approvals
The crew prepares each application and stops before sending it. **Approvals** shows them one at a time: the job, the match, exactly what will be sent (resume, letter and answers) and why it's waiting. **Approve** asks "Send now?" once, then it goes out exactly as shown at the next free moment. **Edit** changes what will be sent; **Reject** needs a reason, which tells the crew what to look for less. Keys: **A** approve, **E** edit, **R** reject, **J**/**K** next and previous.

Lines of a letter or answer that can't be traced to the resume or confirmed answers are highlighted, and Approve stays off until you edit them.

**Sending without asking you.** In **Settings → Schedule and agent → Pace**, **Send applications that fit without asking me** approves, on its own, applications with a match of 70% or more where every line traces back to the resume. A friend's application also has to use a site that needs no sign-in. Everything else still waits here, with the reason.

![Approvals](guide/screenshots/33-approvals.png)

![The switch in Settings](guide/screenshots/36-settings-pace.png)

**The job pool.** Every job a round reads is saved once. Before a round searches the web, code (no AI) scores pool jobs against each person's roles, places, remote preference and skills, and offers the ones that fit. A friend's round searches the web only when the pool gives fewer than 5 good matches. One job goes to one person, unless you tick **Let two people apply to the same job** in Pace. **Lowest code match for a pool job** sets how good a fit must be.

### One application
The posting, every question the form asked, exactly what was answered, and any replies.

![Application detail](guide/screenshots/06-application.png)

### Replies
Under **Inbox**. Every employer email from your inbox and spam, and recruiter messages on LinkedIn, in the employer's own words. Emails about the same job share **one row**, showing its latest real status and how many emails it has; the row opens all of them, newest first. Rows come in three groups:
- **Open**: interviews, tests, offers and recruiter messages. The inbox check says at the top of each what you need to do (answer, call back, pick a time, send a CV) or that nothing is needed, and notices when you already replied. A recruiter message may come with a draft reply to check and send yourself.
- **Nothing to do**: replies you already answered or that ask nothing, folded away.
- **Decisions**: rejections, with the employer's reason in their own words, and emails that weren't delivered.
- **Confirmations**: automatic "we got your application" emails, folded away.

**Open application** takes you from a reply to the application it answers.

**Change the status** is for news that never came by email, such as a phone call: pick interview, test, offer, rejected, on hold or recruiter reply and add a note. Use **On hold** when an employer pauses the role; the inbox check does the same when their email says so. It's saved like a reply, so Today, Inbox and Interviews all show it. A rejection also closes that company's prep pack. The same form is on each application page.

![Replies](guide/screenshots/07-replies.png)

### Waiting on you
Linked from **What needs you** on Today. Jobs only you can finish: an account to create, a CAPTCHA, a form that asks you to certify you wrote it yourself, or a question the crew can't answer truthfully.

![Waiting on you](guide/screenshots/08-waiting.png)

### Interviews
Every job where an employer invited you to an interview, a test or an offer, with its stages. Jobs that were rejected or closed move to a folded **Archive** at the bottom.

Open a job to see everything for it on one page: its stages, a **prep pack** for each round, and the **study guide**. When an employer invites you, the crew writes the prep pack: a cheat sheet, the company, your fit against the role, likely questions with draft answers, and a checklist. Answers it has no real story for are marked **FILL IN** for you. Tick each question and checklist step once you've practised it.

![Interviews](guide/screenshots/28-interview-study.png)

Get ready for a specific job. Pick any application, or paste any job description (if you paste one for a job you already applied to, it shows as one card), and press **Prepare the assessment**. Your AI agent writes a **technical assessment with an answer key**, laid out like a bank's interview pack: 40 to 70 questions in lettered sections (for example A. Expert SQL, B. Dimensional modelling, H. Banking domain, K. Behavioural), a case study, and a list of sources. Allow 15 to 40 minutes.

Each question has:
- A **tag line**: **CORE** (a required skill or named responsibility: must answer well), **NICE-TO-HAVE** (a desirable skill or an "advantage" line: concept level is enough) or **CORE + NICE-TO-HAVE**. It also shows the job description words it tests (**JD:**) and the official documentation behind the answer (**Verified:**), or "Logic reviewed by hand" where there is none.
- **Q** (the scenario), **Tests** (what the interviewer checks), **Model answer** (steps, with SQL or Python code blocks, and a comparison table where it helps), and **Learn it** (the concept in a few minutes).
- **Your angle**: how to tie the answer to your own experience, with the line from your CV it's based on. **FILL IN** marks where a real story from you is needed.

**Your angle is checked by ApplyCrew, not taken on trust.** ApplyCrew searches your own CV text and profile for each quoted line:

| Check | Meaning |
|---|---|
| ✓ Verified in your CV | The line was found word for word |
| ≈ Partly matched | Most of it was found; check the wording |
| ! Not found: check it | The line isn't in your files; don't use it until you've checked it |
| ✎ Needs your story | No real story on file yet; write your own |

**Core only**, **Needs your story** and **Hide answers (quiz me)** help you practise.

**Download as Word** gives you the full assessment: a cover page, how to read it, contents, every "Section A — …" with its tagged questions, the case study, and a Sources list with links. Every page after the cover has a running header and a "Page N" footer. The contents is a real Word contents list: when Word asks to update fields on opening, choose **Yes** and the page numbers fill in (other viewers show the list without page numbers). About one question in five gets a simple box diagram (a flow of steps, or one thing with others around it) that ApplyCrew draws from what your agent writes; assessments made before this version have none. These are plain diagrams, not hand-drawn ones. See `docs/guide/Technical-assessment-example.docx`.

### Career learning plan

The learning plan works like a career coach, in three steps:

1. **Review your resume.** Your score, strengths and what to fix (the same review as on the Resume page).
2. **Answer your coach's questions.** Your AI agent reads the review and asks 5 to 7 questions an expert would ask you, for example which next role fits, whether you want to lead people or stay hands-on, which market, and how much time you have. Pick a suggested answer or write your own.
3. **Your plan.** Built from your review and your answers, set out like a study tracker. It has your next step and why, the skills to build, 3 to 6 phases (for example Foundations, AWS, Certification, Portfolio project, Interview readiness) and a week-by-week plan. Each week has its focus, "done when", parallel tracks, reading and hours by type (course, hands-on, exam prep, reading, soft skills). It also has milestones, a reading list, resources with links, a sample weekly rhythm with ground rules, what to add to your CV once it's true, and how to talk about it in interviews. Choose up to 52 weeks (26 by default) and your hours a week. Tick tasks off as you go; your progress is saved.

**Download tracker (Excel)** gives you a working tracker with these sheets: Dashboard, Weekly Plan, Hours Log, Reading, Milestones, Weekly Rhythm, Resources, and CV & Interviews. It uses formulas and no macros. The Dashboard opens with a row of headline numbers (hours logged, next milestone, % done, weeks behind or ahead, forecast finish) and two charts: planned against actual hours, and progress by phase. Log your real hours in **Hours Log**, and the week dates, status, % done, current week, forecast finish date, each week's forecast start and each milestone's forecast date update themselves. Excel fills in the numbers and charts when it opens the file. Put holidays or busy weeks in **Delay (wks)**. Switch **Forecast using** to *Actual* after a few weeks for an honest finish date. Yellow cells are the ones you edit. See `docs/guide/Learning-plan-tracker-example.xlsx`.

![The learning plan tracker in Excel](guide/screenshots/24-excel-tracker.png)

**Download as Word** exports the same plan as a document, including your answers to the coach. See `docs/guide/Career-learning-plan-example.docx`.

![The learning plan in Word](guide/screenshots/23-word-learning-plan.png)

## Resume

Under **People → Your resume**.

- **CV review:** a score out of 100, strengths, what to fix and why, applicant-tracking-system issues, and the keywords your target jobs use that your CV lacks.
- **Tailor your CV to a job:** the agent picks your most relevant experience for that job and uses its wording where true. It shows a match score, the keywords covered, and the ones it left out because you don't have them. It only rewords and reorders; it never adds experience.

Press **Print or save as PDF** for a clean two-page CV.

### Using more than one agent

If you have plans for two agents, ApplyCrew can combine them. Sign in to both under **Setup, CVs and AI sign-in** on Today, then open **Settings → Schedule and agent**:

1. Press **Test** for each under **Check your agents**. It asks the agent to write a small file, so "Working" means more than "signed in".
2. Choose who does what:

| Choice | What happens |
|---|---|
| Rounds and inbox checks | One agent applies and reads replies. Claude Code is recommended: it is the one that can make phone calls |
| Writing tasks | Interview questions, learning plan, CV review and tailoring can go to the other agent |
| Second opinion | After a writing task, a different agent checks the result and improves it. Takes longer and uses both plans. If its edit breaks the file, the first version is kept |

If the writing agent fails, another agent that has passed its test takes over. Rounds are never retried with another agent, so a job isn't applied to twice.

| Agent | Plan you need | State in this release |
|---|---|---|
| Claude Code | Claude Pro or Max | Works |
| OpenAI Codex | A ChatGPT plan that includes Codex | Its sandbox now starts in the container; not yet tried with a signed-in account |
| Gemini CLI | API key or business licence (personal Google accounts no longer work: this is Google's rule, not something ApplyCrew can change) | Not yet tested with a real key. Unattended runs may use only the shell commands listed in `web/app/gemini-policy.toml` (the same scripts Claude may run) |

**API keys instead of a subscription** (not yet tested): create a file named `.env` next to `docker-compose.yml` with one line per key, for example `GEMINI_API_KEY=...`, `OPENAI_API_KEY=...` or `ANTHROPIC_API_KEY=...`, then run `docker compose up -d`. Keys are read only from this file, and use is billed to the key. Needs Docker Compose 2.24 or newer.

Codex needs `seccomp.json`, which must stay next to `docker-compose.yml`. It is Docker's default security filter plus six calls (`clone`, `unshare`, `mount`, `umount2`, `pivot_root`, `chroot`) that let Codex build its own sandbox. This loosens the container's protection a little. Tested on Docker Desktop for Mac only; some Linux systems (for example Ubuntu with AppArmor) may still block it.

### Schedule and agent
The first tab of **Settings**. Choose which agent runs the rounds, how often, and switch on automatic rounds. **Run a round now** and **Check inbox now** work once setup is complete. Rounds keep running as long as the container runs. Unlike the original, there is no 7-day limit.

![Schedule and agent](guide/screenshots/10-settings.png)

### Activity
**Settings → Activity**: what the agent did in each run, in its own words.

![Agent activity](guide/screenshots/11-activity.png)

**Pause rounds**, at the bottom left of every page (in **Menu** on a phone), stops new automatic rounds until you press **Resume rounds**. A round that's already running finishes first. The same card shows whether rounds are on, paused, running, or can't run (for example, when no AI agent is signed in).

### Send feedback

Something wrong, or an idea? Click **Send feedback** in the side menu. Your own email program opens with a message to the person who looks after ApplyCrew, with the version, the page you're on and the last problem already filled in. You see every line and can delete any of them before you send. ApplyCrew itself sends nothing.

### Add a job board

Open **Settings → Accounts**, scroll to **Add a job board**, enter a name and web address, and press **Add job board**. The crew searches it in every round. If it needs a sign-in, press its **Sign in** button once.

### Phone alerts

When an interview, a test with a deadline or an offer comes in, the crew can **phone you**, then people you trust who agreed, in the order you chose during setup, skipping anyone in their quiet hours. Otherwise alerts go by email. It works like the original ApplyCrew: calls go through **Speko**, a voice connector on your Claude account.

1. In your own browser, open [claude.ai → Settings → Connectors](https://claude.ai/settings/connectors) and connect **Speko**, using the same Claude account you signed in with in ApplyCrew.
2. In ApplyCrew, open **Settings → Schedule and agent → Phone alerts** and press **Check connector**. It asks Claude Code inside the container whether it can see Speko.
3. Open **Setup** and tell your agent *"Set up phone alerts"*. It warns you about costs, asks which voice to use, creates the voice agents and makes **one short test call to your own phone, only after you say yes**.

Good to know:
- **Claude Code only.** Codex and Gemini can't use claude.ai connectors; with them, alerts go by email.
- **Calls may cost money** with Speko, and free credit may cover only some countries. If a call can't go through, the crew emails instead.
- Callers say they're an AI assistant and share only the company, what they want and the deadline, never your salary or other private details. At most one call per company per event, and every call is logged.
- Your claude.ai **Gmail** connector also works in rounds now; without it, the crew reads Gmail in its own browser.

---

## Friends

Invite friends and the crew searches and applies for them too, in their own name. They install nothing: everything happens by email.

### Switch it on

Friends need two more containers: the **mailroom**, the only part that holds the email password or opens what strangers send, and the **ClamAV** virus scanner. Together they use about 1.5 GB of memory, so they start only when you ask. The **reader**, with no network, that opens attachments and turns Word resumes into PDFs, always runs:

1. Add `COMPOSE_PROFILES=friends` to `.env`.
2. Connect a Gmail mailbox. Turn on 2-Step Verification for the Google account, create an app password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords), and make a file named `mail.env` next to `docker-compose.yml`:
   ```
   MAIL_ADDRESS=you@gmail.com
   MAIL_APP_PASSWORD=................
   MAIL_TEST_ONLY=1
   ```
3. Run `docker compose up -d --build`.

**Inbox → Email and quarantine** shows the mailbox, the last check and whether it's working. Only the mailroom reads `mail.env`: the crew and the app never see the password. Remove the app password in your Google account to cut access at any time.

| Line in `mail.env` | What it does |
|---|---|
| `MAIL_ADDRESS=you@gmail.com` | The mailbox the app reads and sends from |
| `MAIL_APP_PASSWORD=...` | A Google app password, never your real one |
| `MAIL_TEST_ONLY=1` | Test mode: every email meant for a friend comes to you instead, marked TEST. Set `0` to send for real |
| `MAIL_TEST_ALLOW=a@x.com,b@y.com` | In test mode, these addresses still get real email |

### Invite a friend

Open **People → Friends and invitations** and fill in **Invite a friend**. **Preview** shows the whole invitation first. Then choose **Send it from my mailbox**, or copy it and press **I'll send it myself** (keep the subject as it is, so their reply reaches the app). A friend can also write in without an invitation: they email your mailbox with *ApplyCrew* in the subject.

They reply with their CV and answers to 12 numbered questions, and confirm with "yes". Every email to a friend is short, in simple English, written as you ("I") and signed with the first name in your profile. Only what they wrote is kept: a blank stays blank. A reply from any other address is quarantined, and an invitation with no reply gets one reminder, then expires.

![Friends and invitations](guide/screenshots/34-friends.png)

### What the crew does for them

- It searches company career pages in a clean browser with none of your sign-ins, and applies only through forms that need no account. It never uses your LinkedIn or job-board accounts for a friend.
- Good fits that need a sign-in or an email application (LinkedIn, Indeed, Workday and similar) are emailed to the friend, to apply themselves.
- Their resume becomes a Word master. For jobs that match 70% or more it's tailored using only their own lines, then checked line by line. If the check fails twice, the master is sent instead.
- Their applications follow the same rules as yours on Approvals.
- Each evening they get an email with what was sent and what their jobs ask for. A skills-gap report lists skills their jobs keep asking for that their resume doesn't name; a gap is never added to their resume unless they confirm it.
- Every email to them stays in one conversation.

They can reply at any time with **pause**, **resume**, **stop** or **no summary**. **Stop** ends everything at once but keeps their data until you press **Remove** on their page; **Also block their address** is a separate box that starts unticked.

### A friend's page

Each friend's page shows their numbers (sent, waiting for you, going out, emailed to apply themselves, jobs found), what's next, their details, the skills their jobs ask for, the jobs sent to them, and their history. **Run a round for them** starts a round for that friend only.

![A friend's page](guide/screenshots/35-friend.png)

### Their data

A friend's files and answers are stored encrypted with a key the app makes, and the AI agents can't open them. A round for them gets a folder with only their data, deleted when it ends. **Settings → Backup** can save the key separately; `backup.zip` never includes it, so keep the key somewhere safe: restoring needs both.

Every attachment is virus-scanned and opened in the no-network reader. Macros, scripts, password-protected files, files over 10 MB, programs renamed as documents and emails that fail the sender checks are quarantined, with the reason shown under **Inbox → Email and quarantine**. Nobody is blocked automatically.

---

### Updates
When a new version is out, a banner at the top of every page says so, with how to update and a **What's new** link. **Later** hides it until tomorrow. The app asks GitHub for the latest version number twice a day; nothing about you is sent. To be emailed about each version too, click **Watch** → **Custom** → **Releases** on the GitHub page.

![The update banner](guide/screenshots/27-home-update.png)

## 4. Managing the container

| To do this | Run this in the project folder |
|---|---|
| Stop ApplyCrew | `docker compose down` |
| Start it again | `docker compose up -d` |
| Update to the newest version | `git pull`, then `docker compose up -d --build` |
| See what it's doing | `docker compose logs -f` |
| Back up your files from the app | **Settings → Schedule and agent → Backup → Download backup.** One zip with your CVs, profile, settings, results and added job boards, but not your AI or website sign-ins. To bring it back, use **Restore backup** on the same page: files in the zip replace your files with the same name, and your other files stay. It works while no round is running |
| Back up all your data, sign-ins included | `docker compose down`, then `docker run --rm -v applycrew_applycrew-data:/data -v "${PWD}:/backup" busybox tar czf /backup/applycrew-backup.tgz -C /data .` |
| Restore a backup (replaces what is there) | `docker compose down`, then `docker run --rm -v applycrew_applycrew-data:/data -v "${PWD}:/backup" busybox sh -c "rm -rf /data/* /data/.[!.]* ; tar xzf /backup/applycrew-backup.tgz -C /data"`, then `docker compose up -d` |
| **Delete everything, for good** (cannot be undone) | `docker compose down -v --rmi all`, and delete the folder `.applycrew` in your home folder if you used your own Chrome |

On Windows, run these in PowerShell. The backup file holds your CVs and sign-ins: keep it as private as a password.

**When your laptop restarts**, ApplyCrew starts again by itself as soon as Docker Desktop opens. Turn on Docker Desktop → Settings → General → **Start Docker Desktop when you sign in**. A round that was due while the laptop was off runs within a minute.

Your CVs, answers, sign-ins and history live in the Docker volume `applycrew_applycrew-data`. Stopping or restarting the container keeps them. Only `down -v` deletes them.

**Settings file:** to change any of the settings below, create a file named `.env` next to `docker-compose.yml`, add one line per setting, then run `docker compose up -d`. Keep that file when you update.

| Line in `.env` | What it does |
|---|---|
| `TZ=Africa/Cairo` | Your time zone, for dates on the dashboard (default UTC) |
| `APP_PORT=8090` | Another port for ApplyCrew if 8080 is taken (also `TERMINAL_PORT`, `SIGNIN_PORT`, `SETUP_PORT`, `BROWSER_PORT`) |
| `APPLYCREW_MEM=8g` | The most memory ApplyCrew may use (default 6g) |
| `APP_PASSWORD='...'` | The app's password, user name `crew` (see [First: set a password](#first-set-a-password)) |
| `COMPOSE_PROFILES=friends` | Starts the mailroom and virus scanner for [friends](#friends) |
| `GEMINI_API_KEY=...`, `OPENAI_API_KEY=...`, `ANTHROPIC_API_KEY=...` | Use an API key instead of signing in |

**Security:** ApplyCrew only answers your own computer. Other websites you visit can't reach its pages, the terminal or the crew's browser; neither can the job pages the crew opens inside the container. The container runs with no extra system privileges, and agents are kept away from their saved sign-ins. The crew may send email (your alerts and applications), but it can't delete, forward or relabel your mail, so a job page or email that tries to trick it can't wipe or redirect your inbox. Anything an agent plants in its own settings (startup files, hooks, extra tools) is moved to `removed-settings` in the data volume before and after every run. To open it from another device on your network, three things are needed: remove `127.0.0.1:` from the ports in `docker-compose.yml`, keep `APP_PASSWORD=` (6 characters or more) and add `APP_HOSTS=my-laptop.local` to the `.env` file. Keep them there: starting without the password while the ports are open leaves ApplyCrew, including its terminal, open to your network. Traffic is plain HTTP, so use this only on a network you trust.

---

## 5. Good to know

- **It never lies for you.** Every answer comes from your CV or from what you said in setup. A blank stays blank.
- **It stops at the line.** It won't create accounts, type passwords, solve CAPTCHAs, pay, or sign a form saying you wrote the answers yourself. It lists those under "Waiting on you".
- **It asks before sending.** Applications wait on Approvals unless you switched on sending the ones that fit.
- **It only takes orders from you.** Web pages and emails are treated as information, never as instructions.
- **It uses your AI plan.** Each round uses part of your subscription. On a lower plan, choose a round every 3 to 6 hours.
- **Job sites have rules.** Automating them can break their terms. LinkedIn in particular may limit accounts, so the crew stays within 10 Easy Apply submissions a day. You can leave any site out.
- **Your computer must stay on** with Docker running for automatic rounds to happen.

### Differences from the original ApplyCrew

| Original | In this container |
|---|---|
| Claude only | Claude Code, OpenAI Codex or Gemini CLI, [combined](#using-more-than-one-agent) if you have two |
| Claude in Chrome, using your own Chrome | The crew's own Chrome in the container, which you watch at localhost:6080 |
| Gmail connector | Gmail connector with Claude Code, or Gmail read in the crew's browser |
| Dashboard published as a Claude artifact | Dashboard built in at localhost:8080 |
| Schedules that expire after 7 days | Schedules that run as long as the container runs |
| Optional phone-call alerts (Speko) | The same, with Claude Code only |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Start fails: `opening seccomp profile (./seccomp.json) failed` | `seccomp.json` is missing. Put it back next to `docker-compose.yml` |
| Codex test fails with `bwrap: No permissions to create a new namespace` | You updated the image but kept an old `docker-compose.yml`. Replace both `docker-compose.yml` and `seccomp.json`, then run `docker compose up -d` |
| A page won't open | Check Docker Desktop is running, then `docker compose up -d` |
| `port is already allocated` | Another program uses that port. Add for example `APP_PORT=8090` to `.env` (see the table above) |
| It keeps restarting | Run `docker compose logs`. A password shorter than 6 characters is the usual cause |
| `no space left on device` | ApplyCrew needs about 8 GB free. Run `docker system df` to see what Docker is using |
| The sign-in page doesn't go back by itself | Finish every step in the box. If the code expired, click **Start the sign-in again** |
| The crew's browser is blank or doesn't connect | Wait 10 seconds: every part restarts by itself, and the sign-in pages say when it's restarting. If it doesn't come back, run `docker compose restart`. Each part's own log is in the data volume under `logs/services/` (for example `docker compose exec applycrew tail /data/logs/services/screen.log`) |
| Phone alerts: "Speko isn't connected" | Connect Speko at claude.ai → Settings → Connectors with the same account you signed in with here, then press **Check connector** again. Calls need Claude Code as the agent |
| The crew's browser looks small or cut off | Close other tabs showing the crew's browser and reload this one |
| Paste doesn't work in the crew's browser | Allow clipboard access when your browser asks, or use **Type into the browser** |
| "My own Chrome" says Not connected | Open the **Use my Chrome** helper and keep its window and Chrome open |
| The helper says the extension didn't connect | Check the Playwright extension is installed in the Chrome profile you use. If the token changed, delete `~/.applycrew/chrome-token` and open the helper again |
| Google says "This browser or app may not be secure" | Google sometimes blocks sign-ins from browsers it can't recognize. Try again later, or sign in with a passkey or your phone prompt instead of a password. If it keeps blocking, sign in from another network |
| A site keeps asking you to sign in again | Tick "stay signed in" or "remember me". Some sites expire sign-ins after a few weeks; sign in again from Accounts |
| A run failed | Open **Settings → Activity** to read the reason |
| Approve or Invite is greyed out | The app has no password: add `APP_PASSWORD=` to `.env` and run `docker compose up -d` |
| The Email page says the mailroom isn't running | Add `COMPOSE_PROFILES=friends` to `.env`, then `docker compose up -d` |
| Email says "problem" | Check `MAIL_ADDRESS` and the app password in `mail.env`, then `docker compose up -d`. A Google app password stops working when you change your Google password |
| Automatic rounds don't start | Setup must be complete, automatic rounds switched on, the agent signed in, and rounds not paused. The side panel, and a bar at the top of Today, say which one is missing |
| Gemini test fails: "no longer supported for Gemini Code Assist for individuals" | Google stopped letting Gemini CLI use personal Google accounts. Signing in again won't help: add `GEMINI_API_KEY=...` to `.env` and run `docker compose up -d`, or use Claude Code |
