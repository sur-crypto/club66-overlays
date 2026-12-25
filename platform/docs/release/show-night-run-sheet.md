# CLUB66 — TWO YEARS · Show-night run sheet (one operator)

Fri 18 December 2026 · Starting soon 18:30 PT · sets from 19:00 PT, each played in full · Operator: Eron, at Master
Control all night · Technical backup: Adrian (engineering session; it can drop, so this page stands on its own).
Updated 17 Dec (audit 50). The formal runbook is Marcus's; this is the page to keep open.

> **18:15 PT: go/no-go (hard checkpoint).** Going public is fail-closed (Sophia, 18 Dec): the 18:29 timer takes
> Twitch public only once the Director's GO is recorded on the server. GO (Director, or Adrian on his word):
> `gcloud compute ssh club66-engine --zone=us-west1-b -- "echo 'GO Eron $(date -u +%FT%TZ)' | sudo tee /var/lib/club66/director-go"`
> No GO: do nothing and the stream stays private. A late GO still takes it public (checked every 15 s until 19:30).

## Before (from 16:30 PT)

| # | Do | Check |
|---|---|---|
| 1 | Adrian: show build confirmed with `c66 state`: version 6df17d7, delay 15 s, fades 600 ms, Twitch in bandwidth test, Mixcloud OFF; Visual Booth on or off as decided at go/no-go | Adrian: OK |
| 2 | Adrian: planned engine restart about 17:30 (memory starts fresh; launched detached), then `c66 state` again | about 30 fps, output connected |
| 3 | Running order final in the portal; all 8 mixes approved (sound and rights) and loaded under their running-order names | `load-sets.sh verify` |
| 4 | Times fitted to the real mix lengths: `fit_timetable.py apply 2026-12-18 --audible rubnoise=3894.2` (each set starts at the next half-minute after the last ends, card at least 15 s) | the portal shows the new times |
| 5 | Look: **Red all night** for the anniversary broadcast (Director, 17 Dec); no look timers | Master Control shows Red |
| 6 | Mock sets removed (`load-sets.sh load … --drop-mocks --apply`; applied by the 17:30 restart) | no `mock-*` in Sources |
| 7 | Master Control open on the Mac and the phone: `gcloud compute ssh club66-engine --zone=us-west1-b -- -N -L 8080:localhost:8700`, then http://localhost:8080 (run it in your own Terminal) | console loads |
| 8 | Speaker feed: `bash platform/infra/gcp/speaker-feed.sh open`; at the speakers open the SRT link in VLC (passphrase given privately) | programme in the room |

## Go public (18:15 PT)

| # | Do |
|---|---|
| 9 | Your go/no-go by 18:15 (box above). The 18:29 timer then switches Twitch to live (engine restart about 20 s) and puts the engine in Auto. |
| 10 | Mode **Auto**: the running order takes Starting soon at 18:30 and each set at its time. Switch **Mixcloud ON** in Destinations if you want it live (public as soon as it is on). |

## During the show

- Every set plays to its end. Between sets the red "Back shortly" screen shows NEXT SET with a countdown, over the
  intermission music, for 15–45 s until the next set starts at its fitted time (intermission slots written by
  `fit_timetable.py`). Nothing needs pressing.
- Mixcloud and the show recording: on automatically once Twitch is public after the GO; recording off 02:20:39, Mixcloud off 02:20:40, Twitch private 02:20:45 PT (audit 56).
- During each set the picture rotates 14 loops (9 city and night-sky footage loops, 4 Fosfora loops and the TWO YEARS band,
  30 s each); the red artist card
  comes back every 2 min (20 s each; Director, 18 Dec), and Up next shows in the last 5 min. No corner logo.
- Viewers are 15 s behind the room. Watch the post-delay monitor for what they actually see.

| Situation | You | Adrian |
|---|---|---|
| A set ends early | Nothing: card and music hold until the next start. To start the next set sooner, Take it. | alerts you |
| Silence on air | Dead-air alert after 30 s: take the next set or Intermission. | alerts you |
| **Output flash gate** alert (critical) | Nothing urgent: the engine already put the station loop on air and replaced the 15 s viewers had not seen. Take the set again when ready. If the Visual Booth is on, it is now locked black: press **Reset** in the VJ panel before using it again. | records it |
| Something on air that must not go out | **Kill** that source (also dumps what viewers have not seen), or **Dump** to replace the last 15 s with the slate. | stands by |
| Any serious problem | **Stop** (all output stops and stays stopped, even through a restart). **Resume** when ready, then take a source. | acts only on your word |
| Twitch or Mixcloud disconnected | The engine retries by itself. If it gives up: **Reconnect** in Destinations. | alerts you |
| Picture frozen or black | Take the source again, or Intermission. | alerts you |
| Room speakers silent | VLC: reopen the link. The broadcast is not affected. | checks the feed |

## After

| # | Do |
|---|---|
| 11 | Nothing to press: after the last set the red **TWO YEARS · THANK YOU** end screen (with Cori) runs by itself for 10 min, then a timer stops the output. Mixcloud OFF. |
| 12 | `bash platform/infra/gcp/speaker-feed.sh close` |
| 13 | Adrian: default look to **Line** for regular programming (Director, 17 Dec); archive check, Twitch back to bandwidth test, park the server (`gcloud compute instances stop club66-engine --zone=us-west1-b`), spend report. |
