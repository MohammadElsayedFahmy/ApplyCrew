# Changelog

## 1.56 (23 December 2026)

- **Inbox checks find the replies that still need you.** To see which replies still needed an action, the crew wrote its own small program, which an unattended run isn't allowed to run, so that check was skipped. A new script, `scripts/open_actions.py`, lists each job's newest email from the last 30 days that has no decision yet and that you haven't cleared, and the inbox check now uses it.

## 1.55 (22 December 2026)

- **Gmail stays signed in through restarts and updates.** The crew's browser tried to sign itself in to Google whenever you signed in to Gmail, and when it started again it signed Gmail out on the web. A browser policy now turns off the browser's own Google sign-in and sync, so updates and restarts leave your Gmail sign-in alone. You still sign in to Gmail on the website as before.

## 1.54 (22 December 2026)

- **Rounds can use application agents again.** The crew's helpers added their log lines with a shell command (`>>`) that an unattended run isn't allowed to use, so rounds stopped handing jobs to helpers and applied one at a time. A new script, `scripts/log_append.py`, adds each line safely: one whole line per record even when several helpers write at once, only to the application, reply and action logs, and never through a link.

## 1.53 (21 December 2026)

- **Use my Chrome ships with the app.** The Settings page tells you to open Use my Chrome to let the crew work in your own Chrome. `Use my Chrome.command` (Mac) and `Use my Chrome.bat` (Windows) are now kept in step with the app on every release, and a check makes sure they're present and use the app's browser-helper version.

## 1.52 (20 December 2026)

- **Interviews: one tab per round.** A job's page has a tab for each round (HR, Hiring Manager, Technical). Each tab shows only that round: what the employer said it covers, its prep pack, and a study guide written for that round alone, with its own ticks and Word file.
- **Round guides follow the invitation.** A round's guide is built from the scope in the invitation email first, then the job description. HR guides cover your pitch and likely questions with no SQL, Hiring Manager guides cover your stories for each topic they named, and technical guides go deepest on what the email names.
- **The first guide is kept.** A study guide written for the whole job description stays under its own tab, with your ticks.

## 1.51 (20 December 2026)

- **Rounds can run the crew's own scripts again.** Claude sometimes ran the dashboard refresh, the privacy check, the handled-email list and the self-check by their full path, which the allowlist didn't recognise, so those steps were skipped. Both forms are now allowed; one-off Python and scripts written elsewhere are still refused.

## 1.50 (19 December 2026)

- **Gemini can't be tricked into reading your sign-ins.** Its safety rules could be dodged by writing a command with quote marks or `$HOME`. Those commands are now refused, so a job page or email can't get Gemini to read your saved sign-ins, browser cookies or app password.
- **The app never writes through a shortcut the crew left.** Codex can leave a shortcut (a link) in its work folder pointing somewhere else. Done, Skip, marking a reply, uploading a CV, restoring a backup and the other buttons that save files now replace such a link instead of writing through it.
- **Your app password is off the terminal's command line.** nginx checks it instead, so no program inside the app can read it there.
- **Private details stay off the pages you share.** A salary or phone number written in Arabic digits (١٥٠٠٠) is now caught, interview prep pages are checked as they'll be shown, and answers to personal or non-English form questions are kept private.
- **Smaller fixes.** Week notes in the learning-plan Excel file stay text, never formulas. The CV text script only works inside the work folder, and a stray folder can no longer block runs or stop the app from starting.

## 1.49 (19 December 2026)

- **Gmail sign-out emails keep working.** Once you sign Gmail in again, the app clears its "signed out" note before the next run, so you get an email the next time Gmail signs out. Before, the crew couldn't delete that note, and later sign-outs went unannounced.

## 1.48 (19 December 2026)

- **Your inbox is safer.** The crew can still send email (your alerts and applications), but it can no longer delete, forward, spam-mark or relabel your mail. A job page or email that tries to trick it can't wipe or redirect your inbox.
- **Security check.** The app's own probe passes all 17 checks, its Python packages have no known vulnerabilities, and no secrets are in the code.
- **A simpler README**, with install, setup and settings as short numbered steps, and new screenshots of every page, including how far your applications get and which skills the market asks for. All screenshots use made-up data.

## 1.47 (18 December 2026)

- **Replies shows their message first.** On each job, messages from the employer or recruiter come before your own notes and status changes, which fold under "Earlier, and your notes".

## 1.46 (18 December 2026)

- **Replies puts the message first.** The message and the crew's suggested reply come right after "What to do", with **Copy draft** and **Open in LinkedIn** or **Open in Gmail**. **Change the status** moved to the bottom.
- **The Replies list shows when a message was sent**, not when the crew recorded it, and LinkedIn messages show only the day, since LinkedIn gives no time.
- **A job keeps its sender's name** after you change its status, instead of turning into "Your note".

## 1.45 (18 December 2026)

- **Runs try again after a network drop.** If a round or inbox check can't reach the AI service (an internet or DNS blip) before it has done anything, it waits 2 minutes and tries once more, instead of failing until the next scheduled run.
- **Sign-in reminder.** When your AI agent's sign-in is about a week from ending, **What needs you** on Today says the date, with a **Sign in** button. It goes away after you sign in again.

## 1.44 (18 December 2026)

- **No guessed numbers on forms.** The crew only gives a number about you (years with a tool or task, team size, data volumes, percentages) when your CV or profile states it for that exact thing. It never adds up dates or estimates one: an optional field stays blank, and a required one is logged in What needs you for you to answer.

## 1.43 (18 December 2026)

- **What needs you** lists each message that needs you, in one line saying what to do, with a button such as **Answer** or **Call back**. It no longer counts every recruiter message as waiting on you.
- The inbox check judges each reply: whether you need to answer, call back, pick a time, send a CV or documents, or do nothing, and whether you already replied (a later message from you in the Gmail thread, or "You:" on the LinkedIn message list). It re-checks open replies from the last 30 days on every run, and never replies or calls for you.
- **Replies** shows "What to do" or "Nothing to do" at the top of each job. Replies that need nothing fold under **Nothing to do**, and roles on hold leave the Open list.
- **Gmail stays signed in** across restarts. When the app stops, Chrome gets up to 30 seconds to save its sign-ins; the watchdog asks a stuck Chrome to close before forcing it; and the container keeps the same name on every update, so Google no longer sees a new computer each time. Run `docker compose up -d` once after this update so the new settings apply.

## 1.42 (18 December 2026)

- **On hold** is a new status, for when an employer pauses a role or its hiring. The inbox check records such an email as on hold, not as a rejection, and you can set it yourself with **Change the status**.
- A job on hold leaves **Your interviews** and **What needs you** on Today, and moves to the Archive under Interviews. Its last round shows **Role on hold**. If the employer writes again with a new interview, the job comes back.
- **What needs you** keeps each line to two lines; hover to read the rest.

## 1.41 (18 December 2026)

- **What the market asks for** groups the skills by what they do: programming languages, cloud platforms, warehouses and lakehouses, databases, pipelines and orchestration, streaming and big data, data modelling, data quality and governance, BI and visualisation, ML and AI, DevOps and engineering, ways of working, and spoken languages.
- Each group is a card with its skills as compact tags, most wanted first: green ✓ when your CV names the skill, orange ✗ when it doesn't, with the share of jobs that ask for it. Each card says how many of its skills your CV has. The cards line up in three even columns, and stack on a phone.
- 70 skills are counted, up from 44, including Dataflow, data catalogs and lineage, Delta Lake and Iceberg, data lakes, cloud storage, Flink, Hadoop, CDC, OLAP, GenAI, MLOps, Dagster and IAM. A hyphen counts as a space ("data-quality"), and "statistics" no longer counts a degree subject.
- The note above the cards names every skill asked for in at least 1 job in 5 that your CV lacks.
- After any update, pages load the new style sheet at once, without a hard refresh.

## 1.40 (18 December 2026)

- **Today** is the new start page. It joins Home and Dashboard: what needs you first (each with a button), four numbers (applications sent, this week, heard back, in interviews), the last 14 days, your interviews with their stages, then your applications. Setup, CVs and AI sign-in are folded at the bottom.
- **How far your applications get:** how many were confirmed by the employer, got a reply from a person, reached an interview or test, or an offer.
- **Which channels work:** applications, replies, interviews and reply rate for each channel, with the busiest channel and the best reply rate named.
- **What the market asks for:** a ranked list of the skills named in the job descriptions you applied to or pasted, the most wanted first, with how many jobs ask for each and a clear Yes or No for whether your CV names it. The often-asked ones your CV lacks are named at the top. The list covers data, cloud and analytics skills.
- **Interviews** is one page for each job you're invited to: its stages, a prep pack for each round and the study guide, together. Interview prep and Interview study are no longer separate pages.
- **Resume:** your CV and its score in one card, the summary cut to 3 lines, and a tick for each fix once your CV has it.
- **Schedule and agent:** picking and testing agents is one card, the run buttons are at the top, and Save stays in view. Pressing Enter in a field saves.
- **Setup:** once done, it lists what's set up, each with a Change link. The chat opens only when you click.
- **Replies:** open ones come first; older emails in a thread are folded; a message with no company says who sent it.
- All times show in your own time zone. The menu is shorter, the automatic-rounds status shows in one place, and pages fit a phone.

## 1.39 (17 December 2026)

- **Agent activity** is easier to use. At the top: your last application round and last inbox check, each with how it ended and what it found, and how many runs had a problem in the last 7 days.
- Runs are grouped by day. Each one shows its result (Done, Failed, Didn't finish, Stopped by you or Running) and the agent's own one-line summary. Filter by application rounds, inbox checks, other tasks or problems. The newest 30 show first, and **Show older runs** lists the rest.
- Pick a run to read the agent's report, now formatted with headings, lists and bold text, plus how long the run took. A failed run shows why at the top. The raw log is one click away.

## 1.38 (17 December 2026)

- **Rescheduled interviews** update the app. When an employer moves an interview or a test to a new day or time, the inbox check records the new time, even when the email is a reply in a thread it has already seen, and sends you an alert. The job's stage shows the new date, and so does its prep pack under Interview prep. The newest email wins, whether the interview moved earlier or later.
- The stage is now spelled **Hiring Manager**.

## 1.37 (17 December 2026)

- **Interview stages.** Each job you're invited to shows its rounds (HR, Technical, Hiring manager) and the offer, in the order they happened, each with its result: **Passed**, **Not passed**, **Upcoming**, **Waiting for the result** (the date has passed and you haven't heard back) or **Invited, no date yet**. You'll find them on the job's card in Interview study and on Replies. Rejected jobs in the Archive show which stage they stopped at.
- The stages come from your interview prep packs and the employer's emails. When an email doesn't name the stage, the app guesses from its subject.
- **Change the status** has a **Stage** and a **date**. Had an interview but no answer yet? Choose Interview, its stage and the date it was: it shows as waiting for the result. The date keeps your time zone.
- The inbox check records the stage and the date when an email gives them.

## 1.36 (17 December 2026)

- **Interview study** lists only jobs where an employer invited you to the next step: an HR call, a technical interview, a test or an offer. Jobs you only applied to stay off the list until you hear back. A label shows how many invitations you have. Jobs you pasted yourself, and jobs you already prepared a study guide for, stay too. **Coming up** is now part of this list, not a separate box.
- **Instinct** is gone: the **Chat with Instinct** menu link, the **Ask Instinct** buttons on replies and prep packs, and its section in Settings, since Instinct is no longer on WhatsApp.

## 1.35 (16 December 2026)

- **Interview study** now writes a full study guide for the role, not a long list of questions. The AI researches the company first, using official sources, and never guesses: anything it can't check is marked "not confirmed". The guide has 13 parts: what the interview tests, the company's products and data, a method for answering, data checks, a SQL toolkit, a practice dataset with 8 business questions, a code checklist, tool essentials (such as dbt), turning the answer into production models, short answers, common mistakes, an interview-day checklist and, when known, the interviewer. Every question comes with a full model answer and a "Say it" line to say out loud.
- The page lists the sources the AI used and anything it couldn't verify.
- Its **Word copy** is compact and easy to print: A4, Arial 11, code in Consolas on grey, the title and contents on page 1, no page breaks, and "Say it", "Watch out" and "Note" boxes. The file is named after the company and role, for example `Payco_Analytics-Engineer_Interview_Guide.docx`.
- All Word copies (Interview study, Interview prep, Career plan) use tighter spacing and striped table rows.

## 1.34 (12 December 2026)

- **Word copies** of Interview study and Interview prep open normally in Word, not in Compatibility Mode.
- The practice tracker's header row repeats on every page.
- Under **Your angle**, the quotes from your files name the file once, by its plain name, instead of its full path after every quote.
- The prep cover line starts with a capital: "Screening interview".

## 1.33 (12 December 2026)

- **Replies** clears itself: a rejection leaves the list on its own, and a **Done** button clears any other job once you've dealt with it. It also leaves Good news on Home. A new email about the job brings it back, and a link to it still opens it. Bounced emails are under **Didn't arrive**.
- **Interview prep** is simpler: the cheat sheet, likely questions and checklist come first; the company and your fit fold away under Background. Tick each checklist step and each question you've practised, with a progress bar. Ticks are saved in the app, not just in one browser, and your old checklist ticks carry over.
- **Download as Word** on Interview prep: the pack in the order you use it, with ☑/☐ boxes that show your ticks.
- **Interview study** questions are simpler: one progress bar, the colour key folded under How to read this, and a tick beside each question. A new filter shows the ones you haven't practised yet. Writing a new assessment starts the ticks again.
- Its **Word copy** is reorganised: a cover page with how to use it, a one-page practice tracker with a box per question, and each question laid out the same way (question, model answer, Learn it, Your angle). Word no longer asks to update fields every time it opens.

## 1.32 (11 December 2026)

- **Waiting on you** has a **Done** and a **Skip** button on each job. Skip a job you don't want, and the crew won't try it again. Done or skipped, the job leaves the list, so the page only shows what still needs you.

## 1.31 (10 December 2026)

- While your agent waits for its plan's usage limit, another agent that is signed in and has passed its test (on Schedule and agent) runs the automatic rounds and inbox checks in its place, then hands back when the limit lifts. Home shows who is standing in. With no tested second agent, rounds wait as in 1.30.

## 1.30 (10 December 2026)

- When your agent reaches its plan's usage limit (for example "You've hit your weekly limit · resets Dec 11, 7pm"), automatic rounds and inbox checks now wait until it lifts, instead of starting and failing every few hours. Home says so, with when they start again and a button to choose another agent meanwhile.
- A rejection for one role no longer closes another role at the same company: its interview stays in Good news, on Interview study and in its prep pack.
- An interview whose date has passed asks **How did it go?** on its prep pack, in Good news and on Interview study, instead of still showing as upcoming.
- Interview study is cleaner: the status form is only on Replies and on each application page now.
- Schedule and agent shows the pace as whole numbers, and long checklist lines in a prep pack wrap instead of running off the card.

## 1.29 (8 December 2026)

- Fixed: **Change the status** failed with an error on a reply from an unknown company, such as a LinkedIn recruiter whose company wasn't shown. The change now attaches to that message, so it moves to the right group and its good news closes like any other.

## 1.28 (8 December 2026)

- LinkedIn messages on **Replies** now show the **whole message**, not just the preview. The crew takes the text from the email LinkedIn sends you about each message, so it still never opens the chat on LinkedIn (that would mark it read). When there's no such email, it keeps the preview.
- Someone asking you for a **referral** on LinkedIn is no longer skipped as networking: it's recorded with the **Other** status, under Needs you.

## 1.27 (8 December 2026)

- A new status, **Other**, for anything that isn't an interview, test, offer, rejection or recruiter reply. Say what it is in the note, for example "Asked me for a referral", and that note becomes its title. It's listed under **Needs you** on Replies, but not as good news.
- **Add a message yourself**, at the top of Replies, records a message the crew can't see, like a friend asking for a referral or news from a call. You type who it's from; the job is optional.

## 1.26 (8 December 2026)

- **Change the status** yourself when you hear back by phone or in a meeting: interview, test, offer, rejected or recruiter reply, with an optional note. It's on each job in **Replies**, each application page, and each card on **Interview study**. It's saved like a reply, so Home, the dashboard, Replies, Interview study and Interview prep all show the same status. A rejection closes that company's prep pack. This was meant for 1.24 but was left out of it.
- The README has new screenshots (made-up data) of Replies, Interview study and the update banner.

## 1.25 (8 December 2026)

- A new, clearer **update banner** at the top of every page when a new version is out: the version, how to update, a **What's new** button and **Later**, which hides it until tomorrow.
- Copies installed from GitHub now check GitHub's latest release twice a day, so they see the banner too. It tells them to run `git pull`, then `docker compose up -d --build`. The check only asks GitHub for the version number: nothing about you is sent.

## 1.24 (8 December 2026)

- A rejection now closes a job everywhere, even when it came through a recruiter or by phone and there's no application behind it. The earlier "recruiter reply" or interview from that company leaves Good news on Home and the dashboard, the company gets one row on **Replies**, and its job moves to the **Archive** on Interview study.
- Company names match more loosely: "Acme" and "Acme GmbH", or "Acme Bank" and "Acme Bank (via an agency)", are the same employer. Interviews from such names now reach the right application and pop up under **Coming up**.

## 1.23 (8 December 2026)

- **Interview study** is cleaner. When an employer invites you to an interview, a test or an offer, that job pops up on top under **Coming up**. Jobs that were rejected or closed move to a folded **Archive** at the bottom of the list. The rest stay where they were.

## 1.22 (7 December 2026)

- **Replies** is organized by job, not by email. Replies to the same application share one row, showing its latest real status and how many emails it has. The row opens every email for that job, newest first.
- Rows are in three groups: **Needs you** (interviews, tests, offers and recruiters) on top, then **Decisions** (rejections and emails that weren't delivered), then automatic **Confirmations**, folded away. Links from Home, the dashboard and each application still open the right job.
- The crew no longer records LinkedIn's own "your application was sent" emails as replies: they confirm the crew's click, not an employer's answer.

## 1.21 (7 December 2026)

- Inbox checks no longer open the spam folders. Rounds still check them, so Gmail in the browser is opened far less often. Google signs out a browser that opens Gmail too often.
- When Gmail in the browser is signed out, you get one email asking you to sign in again on the Accounts page, instead of only a note in each run's summary.

## 1.20 (7 December 2026)

- The agent test no longer breaks when an agent times out. 1.19 added a check for busy and network errors that crashed instead of saying "No answer in time". A test now covers the timeout.

## 1.19 (6 December 2026)

- Gemini's rule that keeps its shell commands inside the workspace now works. It used a pattern Gemini can't read, so Gemini skipped it. A test now checks every Gemini rule is in a form Gemini accepts.
- When an AI service can't be reached, the agent test says so ("network error") instead of "No answer in time".
- A writing task you stopped yourself says "You stopped it", without telling you to test your agent.
- Numbered steps in model answers keep their numbers after a code block (1, 2, 3 instead of 1, 1, 2).

## 1.18 (5 December 2026)

- **Waiting on you**: job names get a wider column and keep whole words, instead of being squeezed into a narrow strip when the instructions are long.
- **Accounts**: cards fit at every window size. Buttons say **Sign in** or **Open** (the card names the site), and a site you marked reads **Marked signed in**.

## 1.17 (4 December 2026)

- **LinkedIn messages** really open no conversation now: LinkedIn's own message page opened the newest chat by itself, which marked it as read. The crew reads the list from LinkedIn's new-message page instead. **Open in LinkedIn** goes to your messages.
- A LinkedIn check that fails or is stopped is tried again on the next run, not two hours later.
- When an AI service is overloaded, the agent test and the run messages say so plainly, instead of "No answer in time".
- Logs: inbox checks and the other runs each keep their 60 newest, so a round's log is still there the next day.
- Automatic runs can't be stopped for good by one unreadable time in the settings file.
- **Codex** can no longer read the other agents' saved sign-ins, the screen password or the browser's cookies: its sandbox hides them from every command it runs, under rules built into the program that no run can change.
- Tighter limits on what an unattended agent may run: no shell search outside the agents' own search tools, and Gemini's shell commands stay inside the workspace.
- Every build starts from the same pinned image and installs Python packages checked by hash.

## 1.16 (4 December 2026)

- After an update, every page loads the new look straight away: browsers no longer keep the old style (this is why the footer could still look off-centre after 1.15).

## 1.15 (4 December 2026)

- **LinkedIn messages** (Schedule and agent → Pace, off until you switch it on): the crew reads your LinkedIn message list at most every 2 hours, without opening any conversation, so nothing is marked as read. Each recruiter message appears on **Replies** with a draft answer, **Copy draft** and **Open in LinkedIn**, and you get an email. The crew never replies for you.
- The line of the day and the version are centred at the bottom of every page.

## 1.14 (4 December 2026)

- The **Ask Instinct instead** button is gone from the Assistant page. Instinct is still in the menu, on replies and on prep packs.

## 1.13 (4 December 2026)

- **Assistant**: choose which model answers (Claude Opus, Sonnet or Haiku, or OpenAI Codex), or leave it on Automatic. Your choice is kept, and each answer says which model wrote it.
- **Setup**: **Start setup over** under Progress begins again from Part 1. Your saved answers stay; the agent asks each question again.

## 1.12 (4 December 2026)

- Each agent now gets only its own API key: a job page or email that tricks one agent can't make it print another's.
- Every change is now checked on GitHub: the app is built and its tests run before a change is merged.

## 1.11 (4 December 2026)

- Every one-line field and dropdown has the same height, so boxes side by side line up (Instinct, Pace, Accounts).

## 1.10 (4 December 2026)

- Schedule and agent → Instinct is laid out like the other sections: a short intro, where the buttons appear, a compact form, and **Open the chat** and **Turn off** buttons. Its label says what it opens.

## 1.9 (4 December 2026)

- Every page opens the same way: an optional back link, the title, a grey line of context, and its actions on the right.
- The menu is grouped: Overview, Job search, Prepare, Settings.
- Status labels always start with a capital; dates read the same everywhere (Agent activity, Resume, Study).
- Accounts highlights only Gmail and LinkedIn; an empty checklist no longer shows on Interview prep; the application and prep pages use the standard header.

## 1.8 (4 December 2026)

- **Assistant** page: ask about your own search (applications, replies, CV, prep, plan). Claude Code or Codex answers from your files and can only read them: it never applies, sends or changes anything. It works while a round runs.
- **Instinct** shortcuts (Schedule and agent → Instinct): **Chat with Instinct** in the menu, and **Ask Instinct** buttons on interview replies and prep packs that open WhatsApp or Messages with a message typed in, not sent.

## 1.7 (4 December 2026)

- The bottom of every page shows a short line of encouragement (a new one each day) and the version.
- Every copy of the app now shares one version number, starting at 1.7.

## 1.3.0 (3 December 2026)

**Home and dashboard**
- After setup, Home is a **Today** page: what's waiting on you, good news, and this week's numbers. The setup steps fold away and open by themselves when something needs fixing.
- A bar on Home and the Dashboard says whether automatic rounds are on and when the next round and inbox check run.
- An empty dashboard shows one next step. "Waiting on you" comes first, and the numbers are compact on phones.
- Dates read *Today*, *Yesterday*, *3 Dec*. "Received" is grey, since it is only an automatic acknowledgement.
- **Preview** for each CV (the PDF in the page) and for the photo (with a thumbnail).
- Interview study and Resume show a job once when it was both pasted and applied to; job cards use lighter buttons.
- Each reply links to its application.
- **Send feedback** in the menu opens an email with the version, page and last problem filled in. A banner appears when a newer version is published (copies that set an update note in `edition.json`).
- Check your agents: buttons no longer squeeze under long errors, and Gemini's personal-account refusal is explained.

**Security**
- Pages open in the crew's browser can no longer reach the panel, the terminals or the screen: nginx refuses requests from inside the container, the panel and terminals use socket files, and the screen always has a password.
- The browser tool's run-code function, which could run any program, is removed and denied to every agent.
- Settings an agent plants in its home folder (startup files, hooks, extra servers, skills) are moved aside before and after every run. Agents can't read saved sign-ins or receive the panel password.
- With "My own Chrome", the terminals are closed while a run is going, and the helper won't open the app's own pages.
- Unattended Gemini runs refuse shell redirection.
- Pillow 13; npm, yarn, pip and setuptools removed from the image. Phone numbers written with dots are caught by the privacy check.

**Speed**
- The Interview study page no longer checks every assessment's quotes just to list jobs (about 8 s down to a few ms with 20 assessments).

## 1.2.0 (2 December 2026)

- Add any job board on the Accounts page.
- Backup and restore in the app (sign-ins excluded).
- Word assessment: lettered sections, contents, running header, simple diagrams. Excel tracker: headline numbers, charts, forecast dates.
- Gemini CLI runs unattended under a strict policy file.
- A full review: data-loss, reliability, security, honesty and usability fixes; health check, log and memory limits.
