# UX scorecard, revision 3: artist and staff portal (20 December 2026)

Follows `scorecard-2.md`. Engineering: Adrian Laurent. Scores here come only from **independent** reviews (separate
reviewers given the screenshots and the code, not our conclusions); engineering does not score its own work.

## Independent scores so far

| Review | Artist Sync | Staff operations |
|---|---|---|
| Review 1 (two reviewers, 20 Dec, before fixes) | 57 | 47 |
| Re-score after fix batches 1–5 (20 Dec) | 76 | 58 |
| Re-score after this batch | pending | pending |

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
2. Show-time cueing lives on the staff Signups page, not Master Control.
3. Engine names (`file:…`, `live/artist-a`) shown to staff on Programme.
4. Tabs and disclosures in two styles.
5. Tracker on phones.
6. Privacy: see `docs/legal/privacy-portal.md` (decisions for the Director).
