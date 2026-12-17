# CLUB66 — TWO YEARS · Show-night run sheet (one operator)

Fri 18 December 2026 · Starting soon 18:30 PT · sets from 19:00 PT, each played in full · Operator: Eron, at Master
Control all night · Technical backup: Adrian (engineering session; it can drop, so this page stands on its own).
Updated 17 Dec (audit 50). The formal runbook is Marcus's; this is the page to keep open.

## Before (from 16:30 PT)

| # | Do | Check |
|---|---|---|
| 1 | Adrian: show build confirmed with `c66 state`: version 6df17d7, delay 15 s, fades 600 ms, Twitch in bandwidth test, Mixcloud OFF; Visual Booth on or off as decided at go/no-go | Adrian: OK |
| 2 | Adrian: planned engine restart about 17:30 (memory starts fresh; launched detached), then `c66 state` again | about 30 fps, output connected |
| 3 | Running order final in the portal; all 8 mixes approved (sound and rights) and loaded under their running-order names | `load-sets.sh verify` |
| 4 | Times fitted to the real mix lengths: `fit_timetable.py apply 2026-12-18` (each set starts at the next half-minute after the last ends, card at least 15 s) | the portal shows the new times |
| 5 | Look timers set from the fitted times: white (Hurricane Richard, If U Moustache, Jackie C), red (smpl. + Elmasan, Principleasure, Rubnoise, PXCLB), white (MTHD): `look-timers.sh set`, then `look-timers.sh list` | 2 timers listed, plus the opening look set |
| 6 | Mock sets removed (`load-sets.sh load … --drop-mocks --apply`; applied by the 17:30 restart) | no `mock-*` in Sources |
| 7 | Master Control open on the Mac and the phone: `gcloud compute ssh club66-engine --zone=us-west1-b -- -N -L 8080:localhost:8700`, then http://localhost:8080 (run it in your own Terminal) | console loads |
| 8 | Speaker feed: `bash platform/infra/gcp/speaker-feed.sh open`; at the speakers open the SRT link in VLC (passphrase given privately) | programme in the room |

## Go public (18:15 PT)

| # | Do |
|---|---|
| 9 | Your go/no-go. Then Adrian switches Twitch from bandwidth test to live (`TWITCH_BANDWIDTH_TEST=0`, engine restart about 20 s, intermission on air). |
| 10 | Mode **Auto**: the running order takes Starting soon at 18:30 and each set at its time. Switch **Mixcloud ON** in Destinations if you want it live (public as soon as it is on). |

## During the show

- Every set plays to its end. Between sets the next-set card and the intermission music hold for 15–45 s until the
  next set starts at its fitted time. Nothing needs pressing.
- The look changes by itself at the start of smpl. + Elmasan (to red) and of MTHD (to white). If it does not,
  change it in Master Control (Look).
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
| 11 | Take **End screen**; after a minute **Stop**. Mixcloud OFF. `look-timers.sh clear`. |
| 12 | `bash platform/infra/gcp/speaker-feed.sh close` |
| 13 | Adrian: archive check, Twitch back to bandwidth test, park the server (`gcloud compute instances stop club66-engine --zone=us-west1-b`), spend report. |
