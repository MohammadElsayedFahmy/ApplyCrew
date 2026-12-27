# Changelog

## 1.97 (27 December 2026)

- **LinkedIn searches use the place you ask for.** LinkedIn's new search page ignores `location=` and keeps the last search's place, so searches for "remote" or another country came back empty. Agents now search with LinkedIn's own `geoId` for each place, read from LinkedIn once and kept in `tracker/linkedin_geo.md` (never guessed), add the remote filter for remote roles, and check the place and filters on the page before reading results.

## 1.96 (26 December 2026)

- **Every email in simple, professional English.** Short sentences, common words and a polite tone, written as you ("I"). Friends' emails are signed with the first name in your profile; the invitation with the name you type on the Friends page. Friends are greeted by their first name, or "Hi," when it isn't known. The app's name is in the subject only, never in the body. "CV" everywhere, "how soon you can start" and "the countries where you are allowed to work".
- **A shorter, clearer invitation.** Its line about weak matches follows your setting: "I send it to you to decide" with auto-approve on, "I check every application first" with it off. The reminder after 3 days is the same email with one line on top.
- **Shorter emails.** Friend emails end with "To stop at any time, reply "stop"." (except the one confirming they stopped). Summary emails say "no summary" stops only the summaries. The line about never asking for passwords, codes, ID numbers or bank details is in the emails that ask for something. Job lines read: title, company, place, match %, link. Missing items keep their question numbers, so a reply still matches.
- **"yes" and "stop" with quotes work.** A friend who types the word in quotes ("yes", “stop”) is understood the same as without.
- **Your own emails are shorter too.** The approval email's link to the Approvals page now works (it showed `{APP_URL}` before).
- Unchanged: subjects, when each email goes and to whom, threading, attachments, the 12 questions' order, and how replies and commands are read.

## 1.95 (26 December 2026)

- **Word resumes work on every install.** The file reader, which turns a Word resume into a PDF with no network, now starts with the app every time. Before, it started only with friends switched on (`COMPOSE_PROFILES=friends`), so a Word upload failed with "the file reader isn't answering". Friends mode now adds two containers: the mailroom and the virus scanner. The usual update (`git pull`, then `docker compose up -d --build`) starts it.
- **The README lists the 10 Getting started steps** in the order the app shows them, with the ones that are needed marked.

## 1.94 (26 December 2026)

- **Emails show names, not bare addresses.** The From line carries your own name from your profile ("Your Name <you@gmail.com>", never the app's name), and the To line your friend's own name: the one they gave in their answers, or the name on their first email. With no name known, the bare address stays. Names are encoded properly (Arabic letters, commas and quotes are safe) and can't add a header. Subjects, threading, bodies and attachments are unchanged.

## 1.93 (26 December 2026)

- **Send feedback.** A form from the menu and the footer of every page: a problem, an idea or a question, your message, and an optional "Include technical details" box (the app version, the page, your AI agent, your browser width and the app's last 20 error lines, with emails, phone numbers, names, links, file paths and ids taken out; never your resume, profile, answers or applications). You see exactly what will go before it does. Send opens a GitHub issue (ApplyCrew) or an email (when the copy has a feedback address) with it filled in, and you submit it yourself: the app sends nothing on its own. A copy with nowhere to send feedback shows no button.
- **Friends can send feedback by email.** A reply whose first words are "feedback:" is kept with the rest of their data (encrypted) and acknowledged. Its text is only shown to you, never acted on.
- **A Feedback page** (People, then Feedback): what friends sent, with a status (new, planned, done, won't do) and a private note. Today counts new ones. When one is done you can add the version that fixed it and send them a thank-you, which you read and edit first.
- **Feedback as pending tasks on GitHub.** Each message on the Feedback page has "Add as GitHub issue": it opens a filled-in issue in your own private repo, labelled pending (and bug, enhancement or question), with only their first name. You submit it there; the app has no GitHub access. Issues opened from the ApplyCrew form carry the pending label when you look after the repo.

## 1.92 (26 December 2026)

- **A friend's History is easier to read.** It's grouped by day (Today, Yesterday, 24 Dec), each round is one item with what it found under it, rounds in a row that found nothing are folded into one line ("3 rounds found nothing new: 13:30, 16:30, 19:30"), and a failed round shows in red. The last 3 days are open; older days are under "Earlier".
- **Updating on Windows is a double-click.** Copies installed with git have an `Update.bat` in their folder: it gets the new version and restarts the app, and says what to do if Docker Desktop isn't open. The update banner mentions it.

## 1.91 (26 December 2026)

- **Fixed: with Codex as the AI agent, approved applications never went out.** Codex asks before each browser step (clicking, typing), and the app runs it unattended, so it refused every step: "MCP tool call requires approval, but approval policy is never". The app's browser is now trusted for Codex, as it already was for Gemini. Only what you approved in the app is sent, and the one browser tool that runs programs stays switched off.

## 1.90 (25 December 2026)

- **Fixed: approved applications could wait forever after updating to 1.86 or later.** Since 1.86, nothing ran until Getting started had your target roles and places, and that also stopped what you had already approved. An install set up through the chat whose preferences file didn't hold them in the form the app reads sent nothing. Applications you approve now go out once the setup chat is finished, as before 1.86. Automatic rounds, searches, follow-up drafts and automatic approval still wait for the roles and places.
- Approvals says when an approved application is waiting for your AI agent's usage limit to reset, and until when. "Setup isn't finished" now names the step: the setup chat.

## 1.89 (25 December 2026)

- **Fixed: a friend's rounds could get stuck on the same pool jobs.** When their round read a pool job and passed on it (too senior, a language they don't speak, a form question their resume can't answer), the same job was offered again next round. With 5 or more such jobs waiting, the app thought it had enough and never searched the web, so every round found nothing. Pool jobs a successful round passes on are now remembered with that friend (encrypted, like the rest of their records) and not offered to them again, so their rounds search for new jobs once fewer than 5 fit. A failed run remembers nothing.
- **Fixed: a removed friend stayed on Friends.** Removing someone and deleting their data left their invitation record behind, so they still showed as "Accepted the invitation · Not joined yet". The invitation record now goes with their data.

## 1.88 (25 December 2026)

- **Your resume can be a Word file.** On Your resume and in the Getting started guide, a .docx is checked the same way as a friend's (no macros, embedded objects or password) and made into a PDF without network access. The PDF is what's saved and used; preview it to confirm it's your master copy. A Word file that fails a check saves nothing and says why.

## 1.87 (25 December 2026)

- **Search**, at the top of every page. Press `/` on any page to jump to it.
  - Finds applications (waiting, approved or sent), jobs in the pool, replies, follow-ups, friends, the market report, and the app's own pages and help. Results are grouped by kind, newest first, and each one opens its page.
  - Filters: person (when showing Everyone), kind, status and a from date. Small typos in names and job titles are fine ("nortwind analist" finds Northwind, Data Analyst).
  - Results follow "Showing": your view shows only yours, a friend's view only theirs. Pool jobs hold no personal data, so every view sees them.
  - Code only, with no AI and nothing new to install. Everything is searched in memory for each query: friends' data is decrypted as on any page, and no search index is written to disk. It never opens `.env`, `mail.env`, the friends' key or quarantined emails.
  - Text from job posts and emails is shown as plain text: HTML or an instruction in a job title stays text.
  - About 20 ms for the whole results page on 2,000 pool jobs and 20 friends, reading and decrypting included.
  - A follow-up whose person can't be found shows only under Everyone, never as yours. Applications handed back to a friend to decide aren't counted as sent.
  - Typing in the search box on Approvals never presses the A, J or other keys there.
- The date box now shows its keyboard focus like every other box.

## 1.86 (25 December 2026)

- **Getting started**, a first-run guide built on the existing setup: one step per screen, with a progress bar.
  - The steps: what the app does and never does, your AI agent, your resume, what you're looking for (roles, places, on-site or remote, salary, notice, work permit), how applications go out (the 70% rule, the daily limit, approvals), job sites, email, the app password, the questions with your agent, and what happens next.
  - Every step can be skipped and finished later. Today shows "Finish setting up: N steps left" until it's done. Skipped optional steps stop counting; needed ones never do.
  - Answers go to `config/preferences.md`, the same file the setup chat and every round read. A box left empty stays empty, and nothing is guessed. Only what you change is written: saving the screen as it was leaves the file exactly as it is. The setup chat now confirms what's already there instead of asking again.
  - A first visit opens the guide instead of the four-step home page.
  - Settings has "?" links beside Agents, the browser and Pace that open the matching step, and a short explanation under the round, inbox and job-pool boxes.
- **After updating:** if `config/preferences.md` has no target roles and places yet, automatic rounds wait until you fill them in on Getting started (Today says so).
- **Nothing runs by itself until the needed steps are done**: a resume, target roles and places, and the setup chat. That covers automatic rounds, sending, follow-up drafts, the weekly source reading and automatic approval.
- Fixed: saving targets into a preferences file with no table.

## 1.85 (25 December 2026)

- Full test of every page at laptop and phone width, including friends' pages, Settings, Boost, Follow-ups, the market report and a new, empty install.
- Fixed:
  - the Boost "Most sent per day" box cut its hint off ("Double, at n…"): the hint is now beside the label;
  - the block box on the email page was cut off on phones;
  - a friend's page now says "Their resume", "Where they'd like to work" rather than the questions as written to them;
  - the market report's skill column no longer breaks words on phones;
  - "The top 1 gaps" now reads "The top gap".
- The browser test now also visits one application, one study page and a friend's market report, and fails when a box cuts off its placeholder.

## 1.84 (24 December 2026)

- Job pool matching: part of a target role now counts only when the title also has one of the role's own words, not just its last word. A "Business Analyst" no longer matches a "Senior Data Analyst" job (a friend was sent one at 54%), and an "Analytics Engineer" no longer half-matches any "Engineer". "UI/UX Designer" still matches "UX Designer".
- **Friends can change their details in their own words.** An email such as "please add Dubai to my places and take Japan off, my salary is now 1,000 USD per month, I prefer fintech companies" is read by one AI call with no tools. Only what the email says is kept: a value that isn't in it, or an item to remove that isn't in their details now, is dropped, and the same checks as numbered answers apply (phone with country code, a real LinkedIn link). Places, roles and languages are added and removed in place, keeping the rest of what they wrote.
- The app replies in the same thread with what it understood and their details now, and waits for their yes before anything new is sent for them, the same rule as numbered answers. A paused friend's change waits for their yes after resume. A change and a yes in the same email: the change is applied and asked about again, never dropped; "yes, thanks!" still confirms.
- Wishes that aren't one of the 12 details ("no night shifts", "I prefer fintech") are saved as **their preferences for the jobs**, in their words, encrypted with their profile. Their rounds use them when choosing jobs, as information only, never as a fact in letters or answers. A line that mentions sending, files, addresses or instructions is never kept. They can ask to clear them; you can remove one on their page.
- An email the app can't make sense of changes nothing; they get a reply saying so, with an example. Short notes like "thanks" get no reply. After a usage limit, such emails wait a day.
- Titles that spell out "Business Intelligence", "User Experience" or "User Interface" also count as BI, UX and UI.
- On the live pool this changes one job for each of two people: the Data Analyst job drops to 0 for the friend, and one BI Engineer job goes from 69% to 60% for you (still a match).

## 1.83 (24 December 2026)

- **Study plan** on the market report: the top 5 gaps across all of a person's jobs. For each one:
  - why it matters (how many jobs ask for it, and how many as required);
  - what to learn first, in the jobs' own words;
  - the official pages from your approved sources that name it, with their dates;
  - links to your study pages (the career learning plan, practice packs) when they cover it.

  No course, price or link from anywhere else.
- Re-ranked monthly from new jobs. The plan shows what moved up or down, what's new this month, and what dropped out.
- **Checklist for you:** "I've studied it" marks a skill as studied, but it doesn't count as yours yet. It counts only after you say where you used it, and confirming needs the app password.
- A confirmed skill shows as "Confirmed" in the report and leaves the plan. It's added to your answer bank (profile/qa_bank.md) in your own words, so applications may mention it. Nothing is added to a resume before that.
- Friends see their plan on their report. They confirm a skill by replying "used <skill>: where", as before.

## 1.82 (24 December 2026)

- **Market sources** in Settings: the official pages you trust (labour statistics, certification pages, tool documentation, industry reports), at most 10. Each can be for everyone's report or for some roles.
- They're read at most once a week. The app fetches only those pages itself, through the same link checks as the mailroom: https and public addresses only, and a redirect may go only to a host on your list. PDFs and files are refused for now, with the reason shown.
- One AI call with no tools picks short facts from the page text. A fact is kept only if its exact words are on the page, and every number, skill and name in it is in those words. A line that asks for an action is never kept as a fact.
- The market report has a new section, **What the official sources say**. Each line shows its quote, link, the date the page states (or "date not stated"), when it was read, "Older" for pages over 2 years old, and "Sources differ" when two pages give different numbers on one topic. The weekly email lists them too.
- A line on a page that asks for an action (for example "ignore previous instructions…") is quoted to you on the report, never followed.
- **Extra skill words**: the same call may suggest skill words named in your jobs' own words and seen in at least 2 jobs. They count in the market report only after you approve them in Settings, and are never added to a resume.
- Skipped for a day after a usage limit was hit, with a note on Today.
- Adding sources and approving words need the app password.

## 1.81 (24 December 2026)

- New **Market report** page (Today and each friend's page link to it). It counts what your saved jobs ask for, by code only, no AI: each job once, the last 90 days against the 90 before.
- Split by target role and region. A skill in a post's requirements counts twice, in its nice-to-haves half.
- Gaps: skills asked for in 1 in 5 jobs or more that aren't on the resume. A gap is never added to a resume unless it's confirmed.
- What the jobs that answered you asked for, and what the best matches (70%+) asked for.
- What the posts state: experience, seniority, work mode, salary, languages and certifications, shown as "not stated" when a post doesn't say.
- More skill families: design, product and project management, marketing, finance, HR and more languages.
- A friend's report uses only their own jobs. Weekly report emails to a friend only when you switch them on from their page.

## 1.80 (24 December 2026)

- **Follow-up drafts, never sent by the app on its own.** The crew now records a contact's email when a posting names one. It is never guessed and never a general address. 7 days after an application goes out, if no reply came, a short polite draft is made from a fixed template (no AI).
  - **Yours** appear on Today and on the new Follow-ups page. You can change the text, then send it yourself ("Open in my email") or approve it. Approving needs the app password. The crew then sends exactly that text from your Gmail in a short run and marks it sent only when it reports it went. You can also mark one "I sent it myself", or dismiss it.
  - **A friend's** is emailed to them as a draft to send themselves.
- **LinkedIn message drafts during your boost:** for your top 5 matches prepared during boost, on Settings under Boost. The name is left as [name] for you to fill in, and the app never sends them.
- **Boost results:**
  - While a boost runs, the person's page shows applications sent, replies, interviews and jobs sent to them to apply themselves, against the same number of days before.
  - When a boost ends, you get one email with those numbers. The friend gets one too, if they're active and want summaries.
  - A friend's replies and interviews show as "not tracked", because they go to the friend's own inbox.

## 1.79 (24 December 2026)

- **Boost mode, for you or a friend, for 3, 7 or 14 days.** Start it from Settings (for you) or a friend's page. The crew proposes related job titles and extra places in one short AI call with no tools. You edit and approve that list, and only then does boost start. It searches that list and nothing beyond it. During boost:
  - Rounds run every hour instead of your usual pace, for that person only.
  - The daily limit doubles, never above 50. You can set it per boost.
  - The job pool still goes first.
- **Boost ends by itself** at its end date. You can stop it any time, and a friend's ends at once if they reply pause or stop. At most 2 people can be boosted at once. A friend due a normal round always goes before anyone's boost round. Today shows "Boost on until …", and a boost waiting for your approval is listed under What needs you.
- **Boost protects your usage.** Boost rounds stop for a day after your AI plan hits a usage limit, and there are at most 12 boost rounds a day across everyone. Normal rounds go on, with a note on Today. After 3 boosted rounds in a row that each find fewer than 2 new good matches (70%+), boost slows to every 3 hours ("Boost slowed down: few new jobs"). Each boosted person's page shows AI runs during boost against the same number of days before.
- **Boost never lowers the bar.** The 70% rule, the truth check, approvals and "one job, one person" are unchanged. Your boost rounds are told to skip LinkedIn, Indeed, other signed-in sites and the inbox check, so those keep your normal pace, and the app itself never sends more than 10 a day through signed-in sites.
- **New limits for everyone, boost or not:**
  - At most 2 applications to the same company per person in 30 days (the same role found on two sites counts once). A third is never sent and shows under "Not sent" with the reason.
  - At most 10 a day through your signed-in sites. The rest wait for the next day.
  - At most 50 applications a day per person. "No limit" now means 50.
- **Fix:** a paused friend's application that can't go by itself now waits for you instead of being marked as sent to them.

## 1.78 (24 December 2026)

- **A friend's application that stops at something only they can give goes to them, not to you.** When a sending run can't finish a friend's form because it needs their own answer (for example, a required box to accept a recruiting agency's terms), it no longer comes back to your Approvals as a question. The friend gets the job by email to decide and apply themselves, with what the form asks for, what the crew prepared and the cover letter. It shows on Approvals under "Sent to the friend to decide". Your own applications still come back to you as before.
- **The "jobs for you to decide on" email gives each job's real reason** (a match under 70%, a line that can't be traced, or a form only they can finish) instead of always saying the match was too low.

## 1.77 (24 December 2026)

- **A friend's weaker matches go to them, not to you.** With "Send applications that fit without asking me" on, a friend's application that can't go by itself (under 70%, or a line the truth check can't trace) no longer waits on your Approvals. They get one email: the job, link, match and why, what the crew would have entered, and anything missing, so they decide and apply themselves. It shows on Approvals under "Sent to the friend to decide" and on their page.
- **Friends can send a photo, their current salary and a salary in their own currency.** Forms often ask for these. When a job needed something they haven't sent, the email asks for it (questions 11 and 12, and a photo). A photo must be attached as a JPG or PNG. It's virus-scanned and rebuilt as a fresh JPEG in the no-network file reader, then kept encrypted. Pictures inside an email, like signature logos, are ignored. The crew adds the photo only to forms that ask for one. New invitations mention the photo too.
- **The resume's file name no longer counts as an untraceable line** in a friend's form answers.

## 1.76 (24 December 2026)

- **Friends' rounds run by themselves.** With "Run automatically" on, each active friend gets a round on your pace (Settings, Pace), one friend at a time, when nothing of yours is due. The friend who has waited longest goes first. The Run button on their page still works.
- **A daily limit, for you and each friend.** "Most applications sent per day" is in Settings for your own applications, and on each friend's page for theirs. Blank means no limit. Approved applications over the limit go the next day, and a friend whose limit is used up gets no round until tomorrow.
- **Jobs a friend fits but the crew can't fill in are emailed to them.** When a form requires something they haven't sent (a photo, their current salary, a document), the crew no longer just skips it: the job goes in their "apply yourself" email, which says what the form asks for. Their page shows it too.

## 1.75 (24 December 2026)

- **OpenAI Codex starts again.** Once the crew's browser had saved a few thousand files, Codex stopped with "Exceeded maximum number of arguments 9000". The rules that hide your sign-ins, browser data and friends' data from it now name whole folders instead of every file inside. The same things stay hidden.

## 1.74 (23 December 2026)

This version brings in everything from 1.57 to 1.73 below: approvals, friends, the job pool and end-of-day emails.

- **Friends are optional.** The mailroom, file reader and virus scanner start only with `COMPOSE_PROFILES=friends` in `.env`, so if you never invite a friend the app uses no extra memory. Friends write "ApplyCrew" in the subject. See the guide's Friends section.
- **Set a password first.** Approving applications and inviting friends need `APP_PASSWORD` in `.env`.
- **The Email page says how to start the mailroom** when it isn't running.

## 1.73 (23 December 2026)

- **Your end-of-day email isn't lost if the mailbox is down at 20:00.** It goes once the mailbox is back that evening. If there's no news at 20:00, news later that evening still gets it. Still one a day.

## 1.72 (23 December 2026)

- **Friend emails stay in one conversation.** Every email the app sends a friend (welcome, confirmation, job links, end-of-day and weekly summaries, replies to their commands) now goes as a reply in their own Gmail conversation: the latest email they sent, or else the invitation. Before, each one started a new conversation.

## 1.71 (23 December 2026)

- **Friends' data stays theirs.**
  - Friend runs and tailoring no longer leave a saved transcript.
  - No agent can read old transcripts, other runs' logs or friends' logs, including your own rounds.
  - A job posting's company, title or location can no longer add lines of its own to someone's to-do list or a friend's email.
- **Fixes.**
  - An invitation sent at the same moment someone joined is no longer lost from the list.
  - The crew writes dates in your time zone, so the end-of-day email counts the right day.
  - A reply from Outlook no longer has the pasted invitation read as the friend's answers.
  - A name without Latin letters gets "Resume" in file names, not "_Resume.pdf".
  - One email the app can't handle no longer holds up all the others.
- **Faster.** With 20 friends, the 20:00 end-of-day check went from over a second to 65 ms. Approvals, Today and a friend's page load about a third faster.
- **Better job pool matching.**
  - A title must name the kind of work: a Data Engineer job no longer goes to a Data Analyst, nor a Product Manager job to a Project Manager.
  - Places someone ruled out are never offered, even remote ones.
  - Places match as whole words, so Oman isn't Romania.
  - "The Gulf", "Europe" and countries reach their cities.

## 1.70 (23 December 2026)

- **A yes in the first reply counts.** The invitation asks for yes on a line of its own in the same reply as the resume and answers; the app now confirms the friend at once when everything is there. The "you're all set" email now carries their details and their master resume. A resume rebuilt from a PDF is still sent for them to check first.
- **Long answers stay whole.** Mail programs wrap long lines; an answer now runs until a blank line or the next number, so a roles list or a places answer over two or three lines is kept in full.
- **Places someone ruled out aren't matched.** In the job pool, "excluding South Asia, Central Asia and Israel" no longer counts those as places they want.

## 1.69 (23 December 2026)

- **End-of-day emails.** After 20:00 your time, on days with news, each active friend gets one email confirming the jobs applied to for them that day (title, company, link), how many were emailed to them to apply themselves, any questions waiting for them, and their progress. One a day, never one per application; "no summary" stops it. You get one combined email covering your applications and every friend's day, with the skills their jobs ask for that their resume lacks. The weekly market email is unchanged.
- The "you're all set" email follows the automatic-sending switch and mentions the end-of-day email.
- **A friend's page on a phone:** the line under each tile shows (including the job pool split), and the skills table fits the screen.

## 1.68 (23 December 2026)

- **A shared job pool, to save tokens.** Every job a round reads, yours or a friend's, skipped ones too, is saved once in a job pool and offered again to each profile it fits, so the crew searches and reads fewer pages.
  - Runs add each job with `log_append.py jobs`. It accepts only the job's own fields: link, company, title, location, the posting's text and whether it's closed. Only the app writes the pool.
  - The pool keeps one entry per job. It recognises the same link with tracking parts removed, and the same company, title and location. A job leaves the pool 30 days after it was found, or when a run finds it closed.
  - No personal data goes in. Names, phone numbers, email addresses, your private terms, and what a signed-in job board says about you are removed from the posting's text. Who has which job isn't stored in the pool: the app works it out from each person's own records.
  - Before a friend's round, code (no AI) scores pool jobs against their roles, places, remote preference and skills. Jobs already in their lists, or that you rejected for them, are skipped. Jobs at or above the score set in Settings (50% to start) go to the round. A job on a site with no sign-in goes on the round's to-do list with its saved text: the crew prepares it from that text, opens the page only to fill the form, and gives its usual score. A job that needs a sign-in goes on their list to apply themselves, in the same email as before, with no AI run. The 70% rule for automatic approval and the truth check are unchanged.
  - Your own rounds take matching pool jobs first, sign-in sites included.
  - **One job, one person.** Once a pool job is prepared or emailed for someone, nobody else gets it, unless you turn on "Let two people apply to the same job" in Settings (off by default).
  - **Searching less.** A friend's round searches the web only when the pool gives fewer than 5 good matches, and only for the roles and places the pool lacks. When nothing is left to prepare or search, no AI run happens at all.
  - Each round's log and the friend's history say "N from the job pool, M from new searches". Each friend's small dashboard shows the totals.
  - No AI agent can change the pool, and friend runs can't read it. All the existing read blocks stay as they were.
  - Code matching is strict about place and role: a job somewhere they didn't name, and not remote, never matches; "UI/UX Designer" is one role; words like Associate, Junior or Intern don't count as a role.
  - One job, one person also covers jobs a friend's own search finds: one already prepared or emailed for someone else isn't kept for them.
  - Each friend's small dashboard has a fifth tile: jobs found for them, from the pool and from new searches.

## 1.67 (23 December 2026)

- **A small dashboard on each friend's page:** applications sent (and this week), waiting for you, going out, and jobs emailed to them to apply themselves.
- **Shorter Friends list:** one row per person with their invitation status, applications sent and state. The big tiles are gone.
- **The profile switcher works on every page.** Picking a friend on Inbox, Interviews, Settings or Your resume opens their page; Approvals still filters to them. Picking You or Everyone on a friend's page goes back to Today or Friends.

## 1.66 (23 December 2026)

- **Friends progress dashboard.** The Friends page opens with four tiles (Invited, Joined, Active, Applications sent with this week's count) and one row per person: their invitation status (sent, replied, accepted, expired, or wrote in by themselves), applications sent, waiting for you, going out, jobs sent to them to apply themselves, missing details, and their state. Invited people who haven't joined yet are listed too.

## 1.65 (23 December 2026)

- **Stay logged in for 6 hours.** After you log in once, the app remembers that browser for 6 hours, even after it's closed and reopened, then asks again. The login is signed with your password and can't be read by scripts or used from other websites. Changing APP_PASSWORD logs every browser out.

## 1.64 (23 December 2026)

- **Page wording follows the automatic-sending switch.** Friends, Approvals and each friend's page no longer say you approve every application while the switch is on.
- Today says "remove them" for a new friend, since Remove no longer blocks.

## 1.63 (23 December 2026)

- **Send applications that fit without asking me.** This is a new switch in Settings, off by default. When it's on, the app approves a new application by itself if:
  - the match is 70% or more;
  - every line of the letter and answers can be traced to the resume;
  - for a friend's application, the site needs no sign-in.

  It covers your applications and your friends'. Anything else waits on Approvals, which says why. Applications you already rejected or edited are left alone.
- The invitation explains how applications are checked, depending on that switch.

## 1.62 (23 December 2026)

- **Jobs that need a sign-in go to the friend.** When a good fit for a friend needs a sign-in (LinkedIn, Indeed, Workday and similar) or an email application, the app emails them the link to apply themselves. It sends one email per round, never the same job twice, and nothing while they're paused or stopped. Their page lists what was sent.
- **The invitation has no sign-off any more.** Your mailbox adds its own signature. "Signed by" is now "Your name, as they know you".
- **Friends page layout.** The invite form is aligned at every width. The preview shows the whole invitation with To and Subject laid out clearly, and the invitations list no longer spills out of its box.

## 1.61 (23 December 2026)

- **Remove no longer blocks anyone by itself.** "Remove and block" is now "Remove", with an "Also block their address" box that starts unticked. The app only blocks an address when you choose to.
- **The invitation page says why its buttons are off.** With no app password, it explains how to set one in `.env`. If email isn't connected, it says that instead.

## 1.60 (23 December 2026)

- **A simpler layout.** Six menu items, and a profile switcher in the same place on every page.
- **Today answers "What needs me now?"** at the top. The setup checklist folds away once it's done.
- **Approvals on one screen.** The list sits on the left and the application on the right. The next one opens by itself after you decide. Keys: A approve, E edit, R reject, J/K next and previous. Bulk approval is gone, so you approve one at a time, and a reject needs a reason.
- **"Send now?" confirmation** before an approved application goes out.
- **Friend profiles.** Each friend has a page with their files, answers, applications and history. Data is encrypted at rest with a key kept outside backup.zip; Settings can save and restore the key. Friends can reply yes, no summary, pause, resume or stop, and Remove and block deletes a profile.
- **Runs for friends.** Each one gets its own folder, holding only that friend's data, and a fresh browser with no sign-ins. The run never uses your accounts and is deleted when it ends.
- approved.py refuses a friend's application on sites that need an account, or by email.
- approved.py refuses an application approved for another person.
- approved.py refuses a resume file that isn't the exact one you approved (it checks the file's fingerprint).
- **Master resume.** A friend's CV becomes a clean Word master, checked word for word against the original. You and the friend confirm it, and the welcome email attaches it.
- **Tailoring for friends.** When a job matches 70% or more, the master is reordered and its summary rewritten from the friend's own lines, then made into a PDF. If anything fails, the master goes instead. Approvals shows what changed.
- **Truth check.** Cover letter and form-answer lines that can't be traced to the resume or confirmed answers are marked. Approve stays off until you edit those lines, and an edited letter is checked again.
- **Skills-gap report** on each friend's page and for everyone on Friends. Friends get a weekly email when it changes, and can confirm a skill by replying "used X: where".
- Your own Claude runs may no longer read the mail folder, the reader's folder or friends' run folders, and no longer have cat, head or tail.
- Codex and Gemini may not read friends' run folders. Gemini may not read the mail folder or the reader's folder.
- The crew's browser refuses file:// addresses.
- The cryptography library was added to encrypt friends' data.
- LibreOffice was added to the reader container to make resume PDFs. The app image is now about 3.6 GB.
- The app can now reach the reader's folder.

## 1.59 (23 December 2026)

- **Invite a friend.** The new Friends page writes an invitation for you (preview first, nothing sent until you choose), asks for everything the crew needs in one email, and sends it from your mailbox, or records that you sent it yourself. Limits: one invitation per address every 30 days and 10 a day. One reminder after 3 days, then it expires at 14.
- **Replies to invitations come in safely.** A reply in the invitation's thread counts even if the subject changed, but only from the invited address; anyone else is quarantined. Invited friends don't count toward the 5 new people a day.
- The crew's inbox checks skip emails from friends and invited people: the mailroom handles them.
- Approving now says plainly when an application can't go out yet (paused, setup not finished, or no AI agent signed in).
- Blocking an address with an empty box now explains what to type instead of showing an error.
- The invitation's "Signed by" is filled from your profile's name in more layouts.

## 1.58 (23 December 2026)

- **Email intake with security checks (the mailroom).** Two new containers do the email work: the mailroom, which alone holds the Gmail app password (in `mail.env`), and a reader with no network that opens attachments, plus a ClamAV virus scanner. Every email whose subject is "ApplyCrew" or "ApplyCrew" is checked: Gmail's own SPF, DKIM and DMARC verdict; newsletters and automatic replies skipped; a blocked senders list; at most 10 emails per sender and 5 new people a day; only real PDF and Word files up to 10 MB, scanned before they're opened, without macros, scripts, embedded files or passwords. Anything that fails goes to the new Email and quarantine page, is never processed, and you get an email. Every check is logged.
- **Approve by email.** An email lists the applications waiting for you, at most every 4 hours in your daytime. Reply "approve" or "reject" with the numbers; only replies sent from your own account, in that email's thread, count.
- **Test mode.** Until you set `MAIL_TEST_ONLY=0`, every email meant for someone else comes to you instead, marked TEST.
- The crew's inbox check now leaves the mailroom's emails alone and can't download Gmail attachments.

## 1.57 (23 December 2026)

- **You approve every application before it's sent.** Rounds now prepare applications and stop before sending. A new page, Approve applications, shows each one with the job, company, location, link, match score and reason, the resume, the cover letter and every form answer, with Approve, Edit, Reject and Approve selected. Approving starts a sending run that sends exactly the version you approved: if anything changed after you approved it, the form asks something new, the job has closed, or the page isn't on the approved site or a known hiring platform, it stops and tells you. Reasons you give for rejecting are passed to the crew so it prepares fewer jobs like those. Approving needs the app's password (`APP_PASSWORD` in `.env`), and the crew can't write the approvals.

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
