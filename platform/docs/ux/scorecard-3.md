# UX scorecard, revision 3: artist and staff portal (20 December 2026)

Follows `scorecard-2.md`. Engineering: Adrian Laurent. Scores here come only from **independent** reviews (separate
reviewers given the screenshots and the code, not our conclusions); engineering does not score its own work.

## Independent scores so far

| Review | Artist Sync | Staff operations |
|---|---|---|
| Review 1 (two reviewers, 20 Dec, before fixes) | 57 | 47 |
| Re-score after fix batches 1–5 (20 Dec) | 76 | 58 |
| Re-score 3 after part 6 (new reviewer, 20 Dec) | 72.5 | 58.5 |
| Re-score 4 after part 7 (new reviewer, 20 Dec) | 70 | 60 |

The re-score credited the type scale, focus, phone layouts, the artist "next step" and the files page, and found two
regressions that cost staff most of its gain: the Emergency page jumped on load, and Signups scrolled sideways on phones.

## Fixed since the re-score

| Finding (re-score) | Fix | Proof |
|---|---|---|
| Emergency page jumps when the engine answers (layout shift 0.128) | Label above value, two lines held from first paint | Layout shift 0 at 390 and 1280 |
| Signups 443 px wide on a 390 px phone | Cause: the hidden "(opens in a new tab)" label is positioned against the page, so the sideways strip could not clip it. External-link marks and strips now position their hidden labels | Audit names `span.sr` at 443 px with the fix removed; no sideways scroll on any of 63 captures with it |
| Today: readiness first, your work below the fold | One line for the show; your work and needs attention first; timeline after; readiness folded to one line ("6 of 8 planning checks open: …") with the detail behind it | Screens `today-*`; portal tests |
| Green room: connection test buried; opening time without date, one zone | Test request up front as the main button. **Defect found:** the page never confirmed a request; it now says "You asked for a test on …" and "Your test is open until …" from the record, so a reload still tells. Opening time as "Thursday 24 December, 5:00 PM PST" plus the artist's own time | `test_connection_test_window_cues_and_acknowledgement` |
| Non-Latin names cannot be placed in the running order | Names with no a–z or 0–9 get `set-` and 12 hex digits of their signup id; every other name keeps the name it had | `test_slug_rule_is_deterministic_and_valid` checks the set loader accepts it |
| "Register" and "sign up" mixed | "Sign up" everywhere, including the consent text stored with each new interest-list entry | `test_sync` |
| No terms or privacy link | Under the Sign up button and in every footer | Screens |
| Polish | Staff search showed event dates in UTC (a 7 PM show read as the next day): now Pacific. Visuals bulk bar hidden with nothing to decide. "Optional:" on Files reads "A suggestion, nothing you have to do:". Mixcloud title month in Pacific with daylight time | Tests |

Reviewed and kept: Event Studio's seven Save buttons. Each saves a different thing with a different consequence
(details send the event back to draft; graphics make a new revision; the flyer uploads a file); one button would hide that.

## Part 7: from re-score 3

Re-score 3 used a new reviewer and found what the first two did not. Its must-fix items, checked in the code first:

| Finding | Verdict | Fix and proof |
|---|---|---|
| Tracker saves a half-typed date | **Real, worse than reported**: Chromium fired a save on every keystroke of the year (0001, 0012, 0122 …) | Dates save on leaving the field or Enter, only a full year from 2000, once per page; the page keeps its scroll place. Chromium, old script vs new: old sent 8 saves while typing, new sends one, "2027-12-25" |
| "In 5 days" while the T−5 milestone is late | Real: fractional days rounded up | Calendar days in Pacific (`app.days_between`, test) |
| Activity log blind to the artist | Real | Artist uploads, tracklists, recording answers and withdrawals are logged; a repeated upload completion logs once (tests) |
| No readiness view for artists; VJs not told whom they play with | Real | Confirmed artists get a short checklist under the next step (slot, file, tracklist, connection details, connection test with its request or window, recording answer); real slot times from the running order; VJs see the musicians in their slot (tests) |
| Form fields and choice borders 1.85:1 and 1.43:1 (WCAG 1.4.11) | Real; axe does not test it | `--field-line` at 3.9:1 on black, still a hairline |
| Master Control unreachable from the portal | By design (engine console behind a Cloud Shell tunnel, never public) | A Master Control entry for Broadcast and Director roles leads to how to open it, and where to go if it fails |
| "On air" cue in programme red | Real | Neutral, labelled "You're on air"; red stays for output actions |
| Dates leak from show slugs | Partly the audit fixture (the show is moved 5 days ahead; its slug keeps the original date) | Show pickers show date and title, never the slug |
| Today's priorities upside down (opposite of re-score 2) | Reviewers disagree | One state line on the first screen: late milestones and readiness, both linking to the detail; zero counts folded into one "Nothing else waiting" line; plural forms; the timeline in two even rows |
| "Sign up for TWO YEARS" reads as a two-year commitment | Real | "Sign up for this session" |
| Counts disagree (4 artists in a lane of 3; 7 vs 8 signed up) | Real wording | "4 artists (3 confirmed)"; "signed up so far with a confirmed email" |
| Signed-out /me lands on a bare sign-in page | Real | "Sign in to see your page" and a link to signup for newcomers (test) |
| Audit: two captures byte-identical | Real | Signups captured as All, separate from To review |

Not done in part 7 (larger): a show-time rundown in Master Control with the cues; one filter component across pages;
Event Studio's length on phones; the Tracker on phones.

## Re-score 4: what it found and what is left

Fixed at once (faults part 7 introduced): the VJ's music line listed whole sets and said "your visuals run the whole
slot" beside a set that ran past it; it now shows only the part of each set inside the VJ's slot and says when a set
goes on. The Master Control steps hung outside the margin. Also: the VJ green room said "your set", the link value was
smaller than the other status values, and "Take off club66.tv" indented oddly when it wrapped.

Each new reviewer finds different things; four reviews have put the artist portal at 76, 72.5, 70 and staff at 58,
58.5, 60. What holds both down now is structure, not defects:

| Item | Needs |
|---|---|
| A show-night view for staff: the current and next artist with their cues, cues only in the show window | New screen (or Master Control rundown): Director's go |
| One progress model: milestones are the tasks, readiness checks are their evidence, status set automatically | Rework of Today and Tracker |
| Event Studio in sections with one save bar and an unsaved-changes guard; end time from the programme | Rework of Event Studio |
| Artist's own time first, Pacific second, one mono format with the full range | Director's call (the station runs on Pacific) |
| Green room before the window opens: setup first, one status line, meter only with signal | Rework of the green room |
| Signup form: optional fields behind "Add more"; one filled main button | A filled button departs from club66.tv's outlined buttons: Director's call |
| One date formatter beside or instead of native date pickers (they show US order) | Component work |
| Engine names (file:…, live/…) behind details; one name per page in nav and titles | Copy pass |

## Date and time conventions (one rule per audience)

- Artist pages and emails: "Friday 18 December 2026, 7:00 PM PST", with "Your time: …" beneath for other zones.
- Staff pages: "Fri 18 Dec 2026", times "7:00 PM"; programme timeline ticks "7 PM".
- On air and share images: "18.12.2026" (Director's on-air format).

## Automated audit (63 captures, `docs/design-audit/report.md`)

| Check | Review 1 | Now |
|---|---|---|
| Axe rules failed (WCAG 2.2 A/AA) | 0 | 0 |
| Text under 12 px | 2115 elements | 4 (Event Studio's miniature on-air preview, deliberate) |
| Targets under 24 px | 6 | 0 |
| Focus not shown | 11 | 0 |
| Console errors | 8 | 0 |
| Sideways scroll / 200% zoom reflow failures | 1 / 1 | 0 / 0 |
| Worst layout shift | 0.128 (Emergency) | 0.023 (Master Control on a phone) |

## Still open

1. No human usability sessions, screen reader, WebKit or Firefox runs (caps accessibility at 3 of 5).
2. Show-time cueing lives on the staff Signups page, not in a Master Control rundown.
3. Engine names (`file:…`, `live/artist-a`) shown to staff on Programme.
4. Tabs and disclosures in two styles.
5. Tracker on phones.
6. Privacy: see `docs/legal/privacy-portal.md` (decisions for the Director).
