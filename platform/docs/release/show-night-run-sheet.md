# CLUB66 — Show-night run sheet (one operator)

18 December 2026 · Show 19:00 PST, about 8 hours · Operator: Eron · Technical backup: Adrian (this session, Mac linked)
Draft for the 11 December rehearsal; corrected after it. The formal runbook is Marcus's V0.3; this is the page to keep open.

## Before (T−2 h, 17:00 PST)

| # | Do | Check |
|---|---|---|
| 1 | Mac linked to the engineering session and awake (plugged in). Tell Adrian you're starting. | Adrian answers |
| 2 | Start the engine server: `gcloud compute instances start club66-engine --zone=us-west1-b` | ~1 min |
| 3 | Open Master Control on the Mac: `gcloud compute ssh club66-engine --zone=us-west1-b -- -N -L 8080:localhost:8700` then http://localhost:8080 (Cloud Shell: `c66-console`). Also open it on your phone the same way, or keep Cloud Shell's Web Preview open on the phone. | console loads; output ON; about 30 fps |
| 4 | Adrian confirms the running version and settings (`c66 state`): approved revision, fades as approved, delay 15 s, Twitch in bandwidth test. | Adrian: OK |
| 5 | Speaker feed: `bash platform/infra/gcp/speaker-feed.sh open`; at the speakers open the SRT link in VLC with the passphrase (given privately). | you hear the programme in the room |
| 6 | Running order: in Event Studio the night's sets are confirmed, files uploaded and passed checks (MP3 ≥ 256 kb/s). | every slot has a green file |
| 7 | Destinations: Twitch shows connected (bandwidth test); Mixcloud shows OFF. | as stated |

## Go public (T−15 min)

| # | Do |
|---|---|
| 8 | Your go/no-go. Then Adrian switches Twitch from bandwidth test to live (`TWITCH_BANDWIDTH_TEST=0`, engine restart ~20 s, intermission on air). |
| 9 | Take **Starting soon**. At 19:00 take the first set. Switch **Mixcloud ON** in Destinations if you want it live. |

## During the show

- Sets are MP3s: **Take** starts a set from the top; the running order starts the next one on time (Auto).
  If a set ends early: take the next set, or **Intermission** (rotating "Next set loading / We'll be right back").
- Viewers are 15 s behind the room. Watch the **post-delay monitor** for what they actually see.

| Situation | You | Adrian |
|---|---|---|
| A set ends early / silence | Take the next set or Intermission. Dead-air alert after 30 s. | alerts you |
| A live artist's signal drops | Nothing: it falls back to standby in about 5 s. Retake them when they're back (green in Sources). | alerts you |
| Something on air that must not go out | **Kill** that source (also dumps what viewers haven't seen). Or **Dump** to replace the last 15 s with the slate. | stands by |
| Any serious problem | **Stop** (all output stops and stays stopped, even through a restart). **Resume** when ready, then take a source. | alerts you; acts only on your word* |
| Twitch or Mixcloud disconnected | The engine retries by itself. If it gives up: **Reconnect** in Destinations. | alerts you |
| Picture frozen or black | Take the source again, or Intermission. | alerts you (watch checks every 30 s) |
| Room speakers silent | VLC: reopen the link. The broadcast is not affected. | checks the feed |

\* Autonomous Stop for a clear technical emergency is pending Sophia's review; until then Adrian acts only on your word.

## After

| # | Do |
|---|---|
| 10 | Take **End screen**; after a minute **Stop**. Mixcloud OFF. |
| 11 | `bash platform/infra/gcp/speaker-feed.sh close` |
| 12 | Adrian: archive check, Twitch back to bandwidth test, park the server (`gcloud compute instances stop club66-engine --zone=us-west1-b`), spend report. |
