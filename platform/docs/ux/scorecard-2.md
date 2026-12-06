# UX scorecard, revision 2 (6 December 2026)

Follows `audit.md` (the preliminary baseline, accepted by the director as baseline, not final acceptance).
Same rubric (UX addendum 06). Reviewer: Claude (automated agent). **Still a pre-review: no human, screen-reader,
WebKit or Firefox validation yet**, so no category is scored 5 and accessibility stays at 3 everywhere.

## What changed since the baseline

| Area | Change | Evidence |
|---|---|---|
| Master Control | Engine preview bus (15 fps, shared by every console, audited); Take in one acknowledged command; tally on cards; every command keeps its state (sending, confirmed with time, refused with reason, not sent, no answer after 3 s); one fixed-height status strip; sources directly under the monitors; wider at 1920 | `tools/ux_console_check.py` (28 checks, real engine), `gate1_check.py` all pass (30 fps unchanged) |
| Master Control | Kill acts on the first press (addendum: no friction on stop/kill); a kill survives an engine crash | `tools/restart_check.py` (12 checks) |
| Emergency (phone) | Controls first and never move; Stop and Safe one press; feedback beside the buttons | `tools/ux_emergency.cjs` (10 checks) |
| Staff operations | Roles and role navigation (never a lock); Today; tracker with owner, due date, status, next action; eleven T-minus milestones, five checking themselves; signups as list and detail with search, filters, owner, one next step, activity; Visuals filters, search, multi-select, Discovered queue; Find palette (Ctrl/⌘ K, /) | portal tests (66), `tools/ux_staff.cjs` (16 checks, palette axe-clean) |
| Artist Sync | Permanent `/join` calendar (per-event state, formats, deadlines; profile reuse; separately consented future-invitation list); "Change details" says it is your signup and is filled in | `tools/ux_join.cjs`, `tools/ux_change_details.cjs`, portal tests |
| Identity | Portal and Master Control now use club66.tv's own system (tokens, Helvetica Neue with JetBrains Mono for dates, small plain capitals, hairline fields, outlined buttons, underlined active state); deviations for legibility marked `[a11y]` in the stylesheet | `sync/club66_sync/templates/base.html`, `engine/club66_engine/console.html` |
| Phones | One staff menu named after the page; no emoji arrow; queue chips that fit; one signup per screen; page styles in the head (layout shift 0.15–0.52 down to 0–0.003) | design audit (54 captures, 0 axe failures, 0 small targets, no reflow failures) |
| club66.tv | PROGRAMME section from published transmissions, in the site's own cards (branch `claude/programme-section`, not yet on main) | browser test with fixtures |

## Scores (0–5 per category; points = score / 5 × weight)

| Category (weight) | Artist Sync | Staff ops | Master Control | Emergency | Public (share page + club66.tv) |
|---|---|---|---|---|---|
| Workflow efficiency (20) | 4 | 4 | 4 | 4 | 3 |
| Information architecture (15) | 4 | 4 | 3 | 4 | 4 |
| Visual hierarchy and type (15) | 3 | 3 | 3 | 4 | 3 |
| Interaction and state (15) | 4 | 4 | 4 | 4 | 3 |
| Accessibility (10) | 3 | 3 | 3 | 3 | 3 |
| Responsive (10) | 4 | 4 | 3 | 4 | 3 |
| Performance (10) | 3 | 3 | 3 | 3 | 3 |
| Brand consistency (5) | 4 | 4 | 4 | 4 | 4 |
| **Total / 100** | **73** | **73** | **68** | **76** | **64** |
| Baseline (audit.md) | 68 | 60 | 57 | 76 | 63 |

Why not higher: accessibility and performance cannot rise above 3 without the human, screen-reader, WebKit/Firefox
and field evidence the addendum requires; visual hierarchy stays at 3 until the director approves a design direction
and it is applied to every surface (D-01). Master Control's information architecture is 3: the page is still one long
column below the monitors (visuals, review, log) rather than a layout an operator can arrange.

## Remaining deficiencies, highest first

| # | Surface | Deficiency | Next |
|---|---|---|---|
| 1 | All | No human usability sessions, screen-reader pass, WebKit or Firefox runs | Needs people and devices: rehearsal week |
| 2 | Identity | Design direction not approved (D-01); on-air graphics still the interim engine card | Director picks 1 Dark card, 2 Light card or 3 Grid (`docs/design/directions/boards/`) |
| 3 | Engine | Memory rises during long runs (+300 MB/hour in a 30-minute soak at 30 fps, no frame loss) | Under investigation: allocator arenas vs a native leak; 8-hour soak on the show server |
| 4 | Master Control | Lower panels (visuals, review, log) in one long column; no arrangement for multi-monitor | Panel layout and a second-screen view |
| 5 | Public | TWO YEARS not published in Event Studio, so club66.tv shows no programme or station state for it | Publish in Event Studio after the portal update |
| 6 | Public | PROGRAMME on a branch of club66tv, not live | Director's go to merge to main |
| 7 | Typeface | Helvetica Neue only on Apple devices; Inter elsewhere | Monotype web licence (director decision) |
