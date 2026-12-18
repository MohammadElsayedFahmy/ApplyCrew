# ApplyCrew design system

The rules the app's screens follow, so every change looks and behaves like the rest. Themed copies made from this
app (for example a friend's edition) share every page and component; only colours, logo and small extras differ
(see [Editions](#2-editions-and-themes)).

Version 1.11, 4 December 2026. Source of truth: `web/app/static/app.css`, `web/app/templates/_ui.html`,
`web/app/templates/shell.html`, and a themed copy's own stylesheet. If this file and the code disagree, the code wins:
fix this file.

---

## 1. Principles

1. **Plain words.** Say what happened and what to do, the way a friend would. No jargon, no codes, no blame.
2. **One clear next step.** Each page and each card has at most one main (blue) button. Everything else is secondary.
3. **Honest states.** Show what is true right now: on, off, paused, running, failed, and why. Never a spinner without words.
4. **Nothing happens behind the owner's back.** Anything sent, deleted, replaced or paid for (AI plan use included) is
   either confirmed first or opens something the owner sends themselves.
5. **Calm and consistent.** Same header, same spacing, same labels on every page. Colour carries meaning, never decoration.
6. **Private by default.** Personal data stays in the app. Screenshots in docs use made-up data.

---

## 2. Editions and themes

`edition.json` at the repository root names the copy and holds its version, where **Send feedback** emails go, and the
note that names the newest version (for the update banner). A themed copy adds one stylesheet after `app.css`.

Rules:
- A theme may change **tokens, radius and shadow only**. Never layout, spacing, sizes or which elements exist.
- Every copy built from this one carries the **same version number**.
- A themed copy keeps every colour pair at 4.5:1 contrast or more (section 9).

---

## 3. Tokens

### Colour

| Token | Value | Used for |
|---|---|---|
| `--ink` | `#0B1220` | Headings, main text |
| `--body` | `#334155` | Paragraphs, table text |
| `--muted` | `#556070` | Descriptions, hints, dates, labels |
| `--line` | `#E2E8F0` | Card and field borders |
| `--soft` | `#EDF0F4` | Row dividers |
| `--ground` | `#F6F7F9` | Page background |
| `--card` | `#FFFFFF` | Cards |
| `--blue` | `#1D4ED8` | Main buttons, links, focus ring, chart bars |
| `--blue-ink` | `#1E3A8A` | Hover, current menu item, "interview" label |
| `--blue-soft` | `#EEF2FF` | Current menu item, info alerts, owner's chat messages |
| `--green` / `-ink` / `-soft` | `#15803D` / `#166534` / `#ECFDF3` | Done, on, signed in, applied |
| `--orange` / `-ink` / `-soft` | `#C2410C` / `#9A3412` / `#FFF4ED` | Needs you, paused, warnings, FILL IN |
| `--red-ink` / `-soft` | `#991B1B` / `#FEF2F2` | Rejected, errors, destructive buttons |
| `--violet-ink` / `-soft` | `#5B21B6` / `#F5F3FF` | Assessment, offer |
| neutral | `#F1F5F9` bg, `--body` text | Received, off, not checked |
| control border | `#CBD5E1` | Buttons, fields, chips |

Use tokens (`var(--muted)`), never raw hex in templates. A new colour needs a token and a contrast check (section 9).

### Type

System font stack (`system-ui, -apple-system, "Segoe UI", Roboto, …`). Base 15px, line-height 1.5.

| Role | Size | Weight | Notes |
|---|---|---|---|
| Page title `h1` | 30px (26px on phone) | 700 | One per page, from the page header only. Letter-spacing −0.4px |
| Section title `h2` | 18px | 700 | Card headings |
| Sub-heading `h3` | 16px | 700 | Rare |
| Body | 15px | 400 | |
| Small, hint, meta | 13px | 400 | `.small`, `.hint` |
| Button, field label | 14px | 600 | |
| Status label | 12px | 700 | First letter always capital |
| Menu group label | 11px | 700 | Uppercase, letter-spacing 0.06em |
| Big numbers | 32px (24px on phone) | 700 | `.kpi .n` |

### Spacing, size and shape

| | Value |
|---|---|
| Gaps (`--gap`) | 4 · 6 · 8 · 10 · 12 · 14 · 16 · 18 · 22 px. Default: stack 16, row 12, grid 14. Between page blocks 22 |
| Card padding | 22px (16px for cards inside cards, 12px for phone number tiles) |
| Page padding | 28px 32px 48px; phone 20px 16px 40px |
| Control height | **44px** for buttons, fields and dropdowns (fixed height, so side-by-side boxes line up). Exceptions: chips 36, buttons in the rounds bar 38, large button 52 |
| Tap targets | at least 44px tall in menus and lists |
| Radius | cards 16 · buttons and fields 10 · alerts and accordions 12 · labels and chips fully round |
| Shadow | none (a theme may add soft shadows) |
| Reading width | descriptions at most 75ch |
| Sidebar | 232–260px; on screens up to **700px** it becomes a top bar with a **Menu** button |

---

## 4. Layout

```
┌─────────────┬──────────────────────────────────────────────┐
│ Logo        │ ← back link (optional)                        │
│             │ Page title                        [actions]   │
│ OVERVIEW    │ Grey line of context                          │
│  Today      │ [alerts: only when something needs attention] │
│  Replies    │ [rounds bar: only when paused, blocked, off]  │
│  Assistant  │ ┌────────────┐ ┌────────────┐                 │
│ PREPARE     │ │ Card       │ │ Card       │                 │
│  …          │ └────────────┘ └────────────┘                 │
│             │                                               │
│ SETTINGS    │ ───────────────────────────────────────────── │
│ Tools ↗     │ "Line of the day"               ApplyCrew v1.11│
│ Rounds card │                                               │
└─────────────┴──────────────────────────────────────────────┘
```

**Page order, always:** header → alerts → status bar (if any) → content → footer.

**Menu groups** (in `shell.html`): *Overview* (Today, Replies, Assistant) · *Prepare* (Interviews, Resume) ·
*Settings* (Setup, Accounts, Schedule and agent, Agent activity). Waiting on you has no menu entry: Today lists it.
Then tools that open elsewhere (Terminal, Crew's browser, Send feedback), marked ↗, then the rounds
card. A new page goes into one of the three groups; don't add a fourth without a reason.

---

## 5. Components

### Page header (required on every page)

```jinja
{% from "_ui.html" import head %}
{% set title %}Agent activity{% endset %}
{% set lead %}What the agent wrote during each run.{% endset %}
{% call head(title, lead, '/back-url', 'Back label') %}
  <a class="btn" href="/logs">Refresh</a>
{% endcall %}
```
- Without actions: `{{ head(title, lead) }}`. Without a back link: leave out the last two arguments.
- Title: the page name, or the thing shown (a company, a job title). Lead: one or two sentences, grey.
- Actions sit on the right and move under the title on a phone. Status labels may sit with them (Application, Prep).
- The test suite checks that every page has exactly one header and one `h1`.

### Cards and sections
- `.card` with an `h2`. When the section has a status or link, put it on the right:
  `<div class="row between"><h2>…</h2><span class="pill …">…</span></div>`.
- Then one short paragraph (`.small .body`), then the content, then the section's buttons in a `.row` at the bottom.
- Settings-style sections: intro → list of what it does → compact form (max 640px) → buttons. (See Phone alerts.)
- Don't show an empty card: hide it, or show one line saying what will appear there.

### Buttons
| Class | Use |
|---|---|
| `.btn.primary` | The one main action of the page or card ("Run a round now", "Turn on", "Ask") |
| `.btn` | Everything else |
| `.btn.danger` | Stopping or deleting something running ("Stop this run") |
| `.btn.lg` | Rare: one big call to action on an otherwise empty page |

- Label = verb + object, sentence case: "Download backup", "Open the chat". Never "OK", "Submit", "Click here".
- Opens another site or window → end with " ↗" and use `target="_blank" rel="noopener noreferrer"`.
- Disabled buttons say why, in a `title` or in the text nearby ("Sign in to an AI agent first").
- Words stay on one line (`white-space:nowrap`); the row wraps instead.

### Status labels (pills)

| Meaning | Class | Colour |
|---|---|---|
| Interview, ready, writing | `s-interview`, `s-ready` | blue |
| Applied, done, signed in, on, working | `s-applied` | green |
| Needs you, waiting, recruiter reply | `s-needs_you`, `s-recruiter_reply` | orange |
| Assessment, offer | `s-assessment`, `s-offer` | violet |
| Rejected, skipped, failed | `s-rejected`, `s-skipped` | red |
| Received, off, not checked, to do | `s-received` or plain `.pill` | neutral grey |

Labels always have words (never colour alone) and start with a capital (CSS does this).

### Chips
Filters and quick picks: `.chip`, current one `.chip.on` with `aria-current="true"`. Filters show counts: "Interview · 1".

### Alerts
| Class | When |
|---|---|
| `.alert.ok` | Something the owner did worked ("Saved.") |
| `.alert.info` | A neutral fact or ongoing work ("Your AI agent is working on this…") |
| `.alert.warn` | Something blocks progress and the owner can fix it, with a link to where |
| `.alert.err` | Something failed, with the reason and "See why" |

Status messages use `role="status"`; failures use `role="alert"`. Alerts go right under the page header.

### Fields
- `label.field` wraps the label text and its control: label above, control below.
- A hint goes under the control in `.hint`. When fields sit side by side, put the hint on its own line under all of
  them (`grid-column:1/-1`) so the columns stay even, and point to it with `aria-describedby`.
- Group side-by-side fields in `.grid` with `--min:220px`; keep short forms within 640px.
- Placeholders show an example, never the label.

### Other building blocks
| Component | Where | Notes |
|---|---|---|
| Rounds bar `_rounds.html` | Today, Schedule and agent | Only when rounds are paused, blocked, off or another agent stands in; when all is well the side panel says so, with the next run times |
| What needs you | Today | One row per thing only the owner can do, each with one button; "Nothing right now" when empty |
| Number tiles `.kpis` | Today | Four tiles; two to a row on a phone, without the small note |
| Table → cards | Today, Waiting | `table.cards` turns into stacked rows on a phone |
| List + detail `.listbtn` | Replies, Agent activity | Current item: `aria-current="true"` and a blue left edge |
| Accordion `details.q` | Setup and accounts, study | "+" closed, "−" open |
| Dropzone `.dropzone` | Home, step 2 | Whole box is the file input; main one tinted blue |
| Preview `.cvprev` | Home, step 2 | Loads only when opened, fresh each time |
| Chat `.msg` | Assistant | Owner on the right in `--blue-soft`, assistant on the left on white; answers as safe markdown |
| Footer `.foot` | Every page | Centred: line of the day (our own words, never attributed quotes), then name and version below it |
| Task progress `_task.html` | Study, Resume | Says it's working, when it started and how long it usually takes; page refreshes itself |

---

## 6. Patterns

| Situation | Do this |
|---|---|
| Dates | Always the `when` filter: *Today*, *Yesterday*, *Tomorrow*, *3 Dec*, *3 Dec 2025*, plus ", 14:05" in the owner's time zone when there is a time |
| Durations | the `mins` filter: "in 18 min", "in 2 h 10 min" |
| Counts | "1 application", "2 applications"; never "1 application(s)" |
| Empty page or list | One message saying what will appear here, and the next step with a link or button |
| Waiting on the AI | Say what it's doing and roughly how long; poll and refresh by itself; never a bare spinner |
| Errors | Say what failed in plain words, then where to see more ("See why" → Agent activity) |
| Destructive or costly actions | `confirm()` with the consequence ("Replace this assessment? It uses your AI plan.") |
| Sending anything | The owner sends it: email via their own email program |
| Settings saved | Redirect back to the section (`#anchor`) with an `.alert.ok` |
| Setup steps | Before setup: numbered steps on Home. After: folded at the bottom of Today under "Setup, CVs and AI sign-in" (`#steps`), opening by themselves if something needs fixing or after an upload |
| External links | ↗ at the end; never open the app's own pages in a new tab |

---

## 7. Writing

- Sentence case everywhere: titles, buttons, labels ("Schedule and agent", not "Schedule And Agent").
- British spelling, as in the rest of the app: *practise*, *licence*, *organise*; *CV*, not *résumé*.
- Speak to the owner as "you"; the agents are "the crew" or "your AI agent".
- Short sentences. One idea each. Lead with what matters: "Nothing needs you right now."
- Name things the same way everywhere (see the menu labels). Don't say "Settings" for "Schedule and agent".
- Numbers as digits; times in 24-hour format.
- Don't promise what isn't checked: "cited by the AI: open to confirm", not "verified".

---

## 8. Phone

- Breakpoint 700px: menu behind a **Menu** button, single column, page padding 16px, `h1` 26px.
- Header actions wrap under the title; button rows wrap; no sideways scrolling except inside tables marked `.scroll`.
- Tap targets 44px; inputs 15px or more (prevents zoom on iPhone).
- Check every new page at 390px wide with real phone emulation.

---

## 9. Accessibility

Measured contrast (WCAG AA needs 4.5:1 for text):

| Pair | Contrast |
|---|---|
| Main text on page background | 17.5:1 |
| Paragraph text on card | 10.4:1 |
| Grey description text on card / on page | 6.4 / 5.9:1 |
| White on main button | 6.7:1 |
| Links on card | 6.7:1 |
| Status labels (each colour pair) | 6.8–9.5:1 |

Rules:
- Every pair stays at 4.5:1 or more; check a new colour before using it.
- Keyboard: everything reachable with Tab; visible 3px focus ring (`:focus-visible`), never removed.
- Every field has a label; icon-only buttons have `aria-label`; decorative icons `aria-hidden="true"`.
- Landmarks: `<main>`, `<nav aria-label>`, one `<h1>`; `aria-current` for the current page, filter or list item.
- Live updates (task progress, sign-in checks, rounds bar) in `role="status"` / `aria-live="polite"`.
- Colour never alone: every status has words.
- Motion: any animation stops with "reduce motion"; nothing flashes; pop-ups never steal focus and close with Esc.

---

## 10. Do and don't

| Do | Don't |
|---|---|
| Use `head()` for every page title | Build a title area by hand, or add a second `h1` |
| One main button per page or card | Several blue buttons side by side |
| Put status on the right of a section title | Hide state in a paragraph |
| Use tokens and existing classes | Add raw hex colours or one-off inline styles |
| Hide empty sections | Show a card with nothing in it |
| Write the hint under the field (or under the row) | Use the placeholder as the label |
| Use `when` for every date | Show `2026-12-03` or browser-local date formats |
| Keep a theme to colours, radius and shadow | Change layout or sizes per edition |

---

## 11. Checklist for a new page or section

1. Starts with `head()`; title and lead in plain words; at most one main button.
2. Placed in one of the four menu groups (`shell.html`), named the same everywhere.
3. Alerts under the header; empty state with a next step; loading state that says what's happening.
4. Uses existing components; no raw colours; inline styles only for one-off sizes.
5. Dates through `when`; statuses as labels with words.
6. Checked at 1280px and at 390px (phone emulation); fields side by side line up.
7. Keyboard and labels work; contrast checked for any new colour.
8. A test in `web/tests/test_app.py` for its behaviour; the full suite passes (`web/README.md`).
9. Checked in every themed copy's theme.
10. Version raised in `edition.json` (and in every copy built from this one), with a `CHANGELOG.md` entry.
