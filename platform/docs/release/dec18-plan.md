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

## Today, Fri 11 Dec (times PT)

The dry run uses a disposable draft event, **REHEARSAL — not public** (`rehearsal-2026-12-11`), created 11:35 with the
Director's approval. It is never published and is invisible to club66.tv. Registrations are closed and no slot has a
contributor, so no email goes out. The engine reads its running order like any other: confirmed at 11:37 (Auto; next
music pxclb 13:00; next visual geometry).

| Time | Music (stand-in set) | Visuals |
|---|---|---|
| 13:00–13:11 | pxclb (`file:mock-a`, 118 BPM) | collection geometry |
| 13:11–13:22 | if u moustache (`file:mock-b`, 124 BPM) | auto |
| 13:22–13:33 | hurricane richard (`file:mock-c`, 128 BPM) | collection show-loops |
| 13:33–13:44 | smpl. + elmasan (`file:mock-d`, 132 BPM) | collection calm |

Slots are 11 minutes and the mock files 12, so every change happens before a file ends.

| Time | Who | Step | Evidence / PASS |
|---|---|---|---|
| 12:30 | Adrian | Smoke check: `rehearsal-faults.sh status`, `portal-off 15`, automatic restore, `status` again, SSH answers | No rules, no pending restores afterwards; engine 30 fps, lag < 0.5 s |
| 12:35 | Adrian | Read-only monitor starts on the engine host (`/var/tmp/c66-dryrun-20261211/samples.jsonl`, every 5 s, 150 min) | Sampler running; sends no commands |
| 12:50 | Eron | Master Control open (Mac and phone); Auto; Starting soon on air | **Sophia check 1:** the Next set card reads "pxclb · 13:00 PT" and counts down over Starting soon; date line bottom right, inside title-safe |
| 13:00–13:44 | Eron watches, engine runs | Four automatic changes, the artist card at each, a visual change at each | **Sophia check 2:** each change dips to black (fade 600); no frozen picture; monitor lag ≤ 0.5 s in every sample, fps ≈ 30 |
| 13:45–14:30 | Eron + Adrian | Fault cases from the one-operator sheet: R02 manual standby, R06 Kill + Dump, R07 Stop + restart, R08 portal-off 180, R11 Twitch-off 240, R09 close-out | Per `rehearsal-one-operator.md`. R04, R05 and R10 (live artist) are NOT RUN: no live artist on the 18th |
| 14:30 | Adrian | Evidence bundle; report to Sophia before the soak; Drive log | Every case PASS/FAIL/BLOCKED/NOT RUN; nothing unrun marked PASS |
| Evening | Adrian | `rehearsal.sh spend`; tools to f85a0c0; 8-hour soak launched detached (E-10) | Soak running; result Saturday morning |

A/V offset (S9) cannot be measured on the mocks: they carry no sync markers. Tonight's soak measures it, as the
sizing run did (27 pairs, −45 ms).

## Day by day to the show

| Day | Eron | Adrian (engineering) | Marcus / Sophia |
|---|---|---|---|
| Fri 11 | Dry run; fault cases | Smoke, monitor, evidence; soak tonight. Challenger: VJ compositor prototype, green-room telemetry fix | Marcus records; Sophia reviews the dry-run report before the soak |
| Sat 12 | Read soak result | Soak analysis 13/13; rollback baseline preserved; VJ: beat-grid clock + booth on the GL compositor | Sophia: soak review; Smart VJ delta review starts |
| Sun 13 | Prioritise (decision list below) | VJ: flash gate on the output, kill/purge, Smart mode; drag-and-drop schedule | Marcus: queue update |
| Mon 14 | Intake deadline; artists confirmed | VJ capacity test on a sizing VM (not the show engine), **including the picture-offset calibration** (`tools/vj_grid_engine_check.py --offset-ms 0`; the offset is host-specific: −118 ms measured here, about −84 ms on CI hardware); staff format edit; challenger exact-head CI | Sophia: interim review |
| Tue 15 | Mixes due | Load the eight sets; fill the TWO YEARS running order; `beatsync.py grid` on each mix (sidecar beside the file on the engine); beat-synced renders overnight | Admission of renders (rights, photosafe) |
| Wed 16 | Second rehearsal: challenger vs baseline | Challenger deployed for the rehearsal only; VJ console in recording-only/bandwidth-test; then challenger 8-hour soak overnight | Sophia observes the evidence |
| Thu 17 | Final pick per feature; freeze | Final candidate; remove mock sets; config freeze | Sophia: final disposition |
| Fri 18 | Show | Show-night run sheet | — |

## Director's decisions from the dry run (11 Dec)

- **Next set card: not over Starting soon** (option 1). Starting soon stays clean: CLUB66, the show title and its
  date. The card still shows over the intermission loop between sets. Development line, commit below; for the
  18th it needs the build change (challenger, or a baseline patch if approved).
- The Next set card's TYPE now follows the running order: it read LIVE for prerecorded sets (dry-run finding,
  d825605).

- **Dead-air alerts off on the silent station screens** (Starting soon, intermission loop, End), as Sophia
  recommended; a silent set still raises the alert after 30 s. Development line (this commit), for the final
  candidate after Wednesday's rehearsal and soak; tonight's soak stays on 231c666 as Sophia approved.
- Tonight's 8-hour soak runs on candidate 231c666 (157fbc2 + the two card fixes), Sophia's conditions: exact-head CI
  green, visual spot-check, 13/13, launched detached.

## Decisions needed from the Director

1. TWO YEARS end time. The event has none, so the site shows 23:00. About 03:00 for an 8-hour show?
2. ~~Which clip sources may be combined and modified live.~~ **Decided 11 Dec: all of them** (CLUB66, Fosfora,
   Neb Motion; `platform/visuals/booth-rights-decisions.json` on `feature/smart-vj-booth`). Neb Motion's licence
   conditions stay in force.
3. The running order for the eight artists (order and set lengths), on Tue 15 at the latest.

## Fast-track tracks (challenger build; each behind a default-off switch or as separate content)

**Live VJ console (Smart VJ), fast-tracked by the Director, 11 Dec 11:17.** Built on `feature/smart-vj-booth`, which
now carries the baseline (2feb830, 38bc565). The console stays off unless switched on (`--smart-vj`) and is
recording-only until approved.

- Scope for Wednesday:
  - a software-GL compositor at 720p or 1080p, chosen by measurement (NumPy at 1080p measured 154.5 ms against a
    33.3 ms budget);
  - a beat clock taken from each prerecorded mix's analysed beat grid and the file's play position, so it is exact
    with no live guessing; the live tracker is the fallback;
  - booth controls: two decks, overlay blend and opacity, effects, beat- and bar-quantised cuts;
  - Smart mode on phrase boundaries;
  - a flash gate on the combined output;
  - a composite rights check;
  - kill, latch and purge.
- Gates: Sophia's review (development merge on HOLD, production BLOCK), the Wednesday rehearsal, an 8-hour soak and
  the Director's approval.
- Built 11 Dec on `feature/smart-vj-booth`:
  - analysed beat grid with booth integration: beats snapped to the kick, median 1.3 ms; cuts in the encoded
    recording within a frame of the downbeat after calibration;
  - live flash gate on every booth frame;
  - output flash monitor with safety-delay purge (trips in about 0.85 s);
  - Smart mode on phrase boundaries, paced by the mix's energy;
  - `beatsync.py grid` to write each mix's grid.
- Fallback: the pre-rendered beat-synced picture, or the baseline's rotating visuals.
- After the 18th: guest VJs with private audio monitoring (VJA), MIDI/OSC, a persistent scene library, Safari
  operator rehearsal.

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
