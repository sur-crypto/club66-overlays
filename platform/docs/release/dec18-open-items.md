# CLUB66 — TWO YEARS (Fri 18 Dec, 19:00–03:00 PT): everything still open (11 December, 21:30 PST)

Owner: Eron Surdam (Director) · Drafted by: Adrian Laurent (Engineering) · For: Eron, Sophia Weiss (review),
Marcus Adler (records). Replaces the 11 Dec 01:05 UTC version. Evidence and history: `dec18-audit.md` (§33–§37).

## Where things stand tonight
- **Show build (baseline):**
  - Engine 231c666 (card fixes from the dry run).
  - 8-hour soak NOT ACCEPTED (12 Dec, audit §38):
    - OS auto-updates restarted it at 7 h 14 m;
    - the re-run filled the disk at 7 h 03 m.
  - Engine server parked. A re-run is needed.
  - Dry run 11 Dec: provisional PASS (Sophia).
- **Portal update 02cfb24:**
  - Contents: drag-and-drop running order, staff format edit, slot assigned at confirmation, artist page follows
    the running order, optional email.
  - Approved by Sophia with conditions.
  - Not deployed: the Director's condition was an accepted soak.
- **Wednesday challenger, built:**
  - red look (white small lines);
  - station voice (Cori);
  - no dead-air alarm on station screens;
  - GL booth renderer (VJ branch).
- **Tools built:**
  - `load-sets.sh`, cleared for Tuesday;
  - stall capture for Monday (`stall_watch.py`, SIGUSR1 stack dump).
- **Closed today:** seven stale draft pull requests (#4, #5, #10, #11, #12, #13, #14).

## By date

| When | Item | Owner |
|---|---|---|
| Sat 12, morning | `rehearsal.sh finish` on the 231c666 soak; 13/13 and S9 to Sophia and Marcus | Adrian |
| Sat 12 | Seven `club-continues-*` loops: Director downloads them from Drive (browser); Adrian checks and loads (`load-loops.sh`, backup, server photosafe) | Eron, Adrian |
| Sat 12 | Portal deploy 02cfb24, portal only, pinned SHA. Conditions: soak logged, Director's go. Then the live check: drag-and-drop preview and save, mismatch flag, staff activity | Adrian (after Eron's go) |
| Sat–Mon | Real iPhone Safari pass of club66.tv. Must confirm the React and Mixcloud console errors were test-environment artifacts (Sophia) | Eron |
| Mon 14 | Intake deadline; artists confirmed. With 02cfb24, confirming places each artist in the running order | Eron / staff |
| Mon 14 | VJ capacity test on a sizing VM (not the show engine): GL booth at 720p and 1080p, `stall_watch.py` running throughout, picture-offset calibration | Adrian |
| Mon 14 | Clip manifest from the server library (Director's rights decision: all library clips may be combined and modified) | Adrian |
| Before Wed | **Engine stall investigation (Sophia, mandatory):** two multi-minute `/state` outages on 11 Dec. Capture on show-size hardware. Decide whether a restart hang can reach the show engine (emergency restarts, R07). Watch the 2.25 s / 2.0 s audio-start variance | Adrian |
| Before Wed | Red look: contrast re-check over the admitted show loops on the server | Adrian |
| Tue 15 | Eight mixes arrive. `load-sets.sh plan` / `load --apply` (fetched at a pinned SHA with checksum); `beatsync.py grid` per mix; beat-synced renders overnight | Adrian |
| Wed 16, morning | Admission of the beat-synced renders (photosafe, Sophia) | Adrian / Sophia |
| Wed 16 | Production-equivalent rehearsal. Remaining fault tests: R03, R04, R05, R10, R11 (fixed tool a2b548d), R12, the phone Emergency page. Challenger rehearsal: red look, Cori, GL booth only if Monday passes | Eron at Master Control, Adrian |
| Thu 17 | Freeze. Pick baseline or challenger per feature (untested features stay off). Remove the four mock sets (`load-sets.sh --drop-mocks`). Engine restart before doors per runbook (detached, E-10) | Eron / Adrian |
| Fri 18 | Show-day go/no-go; going public on Twitch (`TWITCH_BANDWIDTH_TEST=0`) needs the Director's sign-off | Eron |

## Needs the Director
- **Show-night restart risk (audit §38):** go to turn off automatic upgrades and service restarts on the engine
  and portal servers until after the show. Ubuntu's upgrade timer fires at 22:00–23:00 PT, mid-show.
- Go to archive and then delete the old soak folders on the engine disk (75 GB), and to re-run the 8-hour soak.
- Portal 02cfb24: deploy now (it does not depend on the engine), or wait for the soak re-run.
- Download the seven loops (Drive → browser) on Saturday.
- iPhone Safari check of club66.tv.
- Fill the TWO YEARS running order (drag-and-drop, or confirm with "Place in the running order").
- Approve the TWO YEARS graphics package in Event Studio.
- Thursday: baseline or challenger per feature (red look, voice, GL booth).
- Show-day go/no-go and going public on Twitch.
- Twitch DJ Program: confirm the channel's enrolment and its music-licensing terms before going public.
- Helvetica Neue licence (Monotype), or keep Inter as the stand-in.
- Optional for Wednesday: put the two-line SIGUSR1 stack dump in the show engine (diagnostics only, same gates).
- Decided 11 Dec:
  - no synthetic-voice line in the show description;
  - email to artists optional on confirm/move;
  - end time 03:00;
  - Next set card off on Starting soon;
  - dead-air alarm off on station screens;
  - red name with white small lines.

## Engineering open (before the show)
- **Soak re-run, after the Director's go:** follow audit §38 steps 1–4:
  - rehearsal tooling: preflight for upgrades, a disk check, one-shot `run.sh` (a new tools ref for Sophia);
  - fix the servers' update settings;
  - free the disk;
  - re-run 8.5 h.
- **Smart VJ (challenger):**
  - Status: development merge on HOLD; production BLOCKED.
  - Still to do: Monday capacity and stall capture, offset calibration on show hardware, clip manifest,
    real-music timing on the mixes, Sophia's review.
  - Known limits in GL mode: no blur; clips at 1x.
- **Card left margin 4.2%:** a design note, not a fault. The Director decides whether to move it.
- **California batches 009–011** (CC BY 2.0, credit required): admission review against Sophia's §22
  no-on-screen-credit ruling before any air use.
- **Draft pull requests still open:**
  - #1 Smart VJ: active.
  - #3 audience signups and reminders: needs a rebase. Only if the Director wants signups before the 18th.
  - #9 upstream visual evaluation: undecided.
- **CI speaker test:** intermittent (2.25 s against a 2.0 s room-start limit, twice; one restart hang). Diagnostics
  in 23f282a. No check relaxed.

## Design open (on-air checklist, `docs/design/onair-checklist.md`)
- **D-01 / D-09:** the Director approves one direction across all surfaces, then signs off the deployed design.
  - The red look is approved for Wednesday's challenger.
  - Final sign-off follows Wednesday.
  - Master Control and the portal are not yet restyled to the chosen direction (after the show).
- **Glass card versus Design Direction §05 ("no gratuitous glass"):** Sophia's ruling, then the Director's. Moot if
  the red look is chosen.
- **b2b / multi-artist card layout:** not built. Names come from the running order as entered. Needed on the 18th
  only if a slot has two artists.
- **Safe-zone and timing sheet** for the graphics package: to write (engineering).
- **Editable sources:** HTML sources and builders are in the repository; no Figma source.
- **After the show:** square and vertical social formats, Mixcloud cover templates.

## After the show (deferred or future)
- **Distribution:**
  - KICK as a destination: needs a spec, KICK's terms for prerecorded DJ mixes and its own rights label.
  - YouTube: cleared highlights and non-music only; no DJ licensing.
  - Instagram: Reels from the archive first; a one-hour vertical Live trial later.
- **Venue mode:** physical DJ contribution and a private speaker return (Venue addendum).
- **Visuals per artist:** several pre-chosen looks per artist, clips tagged for automatic matching, manual
  override kept.
- **Smart VJ after the 18th:**
  - guest VJs with private audio monitoring;
  - MIDI/OSC;
  - a persistent scene library;
  - Safari operator rehearsal.
- **Graphics and data:**
  - animated graphics layer (pre-rendered stingers, the Director's own After Effects idents);
  - per-artist second card line (city or genre) as a portal field.
- **Engine and records:**
  - P-01 lossless programme record;
  - F-06 picture fades;
  - A-10 Continuity page cosmetics.
- **Ops hygiene:**
  - `install.sh` deploys detached (no branch named after a commit);
  - keyless least-privilege engineering access;
  - staff intake: an expiring link for connection settings, and a required note of how rights and consent were
    obtained off-portal.
- **Visual synthesis (Lab 003):** deferred by the Director; offline open-source loops used instead.
- **Fold and kaleidoscope show loops** (Director, 11 Dec): pre-rendered from admitted library clips, later. Admission:
  photosafe and Sophia. The live console already has both effects (VJ branch 16db8d7).
