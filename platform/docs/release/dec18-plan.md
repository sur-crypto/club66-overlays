# CLUB66 — TWO YEARS: plan to 18 December (Director, 11 December)

Principle: **establish a verified broadcast baseline first, then fast-track improvements against it.** Wednesday's
build competes with the verified baseline; it does not automatically replace it. Anything that passes Wednesday's
rehearsal and independent review can be considered for Friday. Anything that does not stays disabled or deferred.

## Baseline

**Candidate 157fbc294138c7235412292fbcfce5d56bfcdbab**, authorized by the Director (audit §26).

| Gate | State (11 Dec) |
|---|---|
| Exact-head CI | Done (§29): f85a0c0, which carries 157fbc2's engine code, green on all jobs |
| Server sizing | 13/13 (§31) |
| Fade-600 verification | PASS (§31) |
| Sophia | Cleared for the dry run (§32) |
| 8-hour soak (13/13) | Tonight, detached, tools f85a0c0; result Saturday |
| Rollback baseline | Preserved Saturday once the soak passes |

All eight TWO YEARS artists are **prerecorded mixes** (Director, 11 December). There is no live artist set. MTHD's
registration as "live" was entered by mistake.

## Schedule

| Date | Objective |
|---|---|
| Fri 11 Dec | Dry run of the agreed December 18 build (157fbc2). Soak starts after it |
| Sat 12 Dec | Soak complete (13/13), independent review, rollback baseline preserved |
| Sun 13 Dec | Prioritise deferred development; resolve blockers |
| Mon 14 Dec | Controlled development (artist intake deadline for registrations) |
| Tue 15 Dec | **Mixes due (Director, 11 Dec).** Load sets onto the engine; beat-synced renders overnight; integration, regression testing, independent review |
| Wed 16 Dec | Second production-equivalent rehearsal (the challenger build) |
| Thu 17 Dec | Final candidate selection; configuration freeze |
| Fri 18 Dec | CLUB66 — TWO YEARS |

## Fast-track tracks (challenger build; each behind a default-off switch or as separate content)

| Track | Scope | First engineering step |
|---|---|---|
| Visuals | Media-library integration; stable VJ capabilities; **beat-synced picture for the eight prerecorded mixes** (offline beat/phrase analysis, cuts between the artist's looks, admitted effects, muxed with the mix: the engine plays it as a recorded set, so sync is exact with no engine change); per-artist looks; tagged clips; California batches through admission | Offline beat-sync render tool (done, demo 11 Dec). Mixes arrive Tue 15: render each on arrival (about 0.6× real time on 4 cores; a larger machine in parallel overnight), photosafe + admission Wed morning. **Fallback for any late mix: the audio-only set under the rotating visuals (baseline behaviour)** |
| Distribution | **Deferred past the 18th (Director, 11 Dec).** KICK as a destination; per-destination controls and monitoring. Before any build: a KICK specification, KICK's terms for prerecorded DJ mixes, its own rights label (its ingest shares `live-video.net` with Twitch), and KICK added to clip rights | — |
| Venue mode | **Deferred past the 18th (Director, 11 Dec).** Physical DJ contribution and a private speaker return, per the Venue addendum (clean feed or mix-minus, the safety delay never bypassed, the room's PA independent of the cloud) | — |
| Audience | Website playback and broadcast experience on club66.tv | Player and status from the public API; no change to the broadcast path |
| Operations | Staff portal, intake and scheduling: **drag-and-drop schedule on the staff artist page** (Director, 11 Dec: drag the artists into order in the left rows; times flow back to back from the show start using each set length, with optional gaps and an intermission; preview, then save through the Programme page's checked path with revisions and history); staff format edit; visual-lane UI; artist intake | Portal changes with tests; Event Studio and running order for TWO YEARS filled |

## Rules

1. The baseline is not modified. Challenger work lives on its own commits, and content (beat-synced renders, new
   loops) goes through admission: rights, photosafe and Sophia.
2. Every engine or portal change on the challenger passes the same gates as the baseline:
   - exact-head CI;
   - precursor checks;
   - sizing 13/13;
   - a production-equivalent rehearsal (Wednesday);
   - independent review.
3. Thursday picks either the baseline or the challenger, per feature where switches allow. Untested features stay off.
4. Show-night rules are unchanged: the stop rule v3, E-10 detached launches, and no fault script on show night.
