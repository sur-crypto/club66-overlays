# VJ music monitor: developer response to CLUB66-ADD-VJ-AUDIO-2026-V1

Remote VJ Audio Monitoring & Synchronization, Addendum V1 (6 Dec), §08 response. 23 December 2026.
Branch `claude/club66-broadcast-platform-npwhhj`, engine side a730ce3, portal side 9efed0b. **Staging only: nothing is
deployed.** Production activation needs the Director's go-ahead, Sophia's review of the engine change and the setup below.

Engineering: Adrian Laurent

## What a guest VJ gets

In their green room, during their connection test and their slot, a **Music monitor** card:

- **Join audio** and **Leave**. Nothing plays until Join; no microphone or camera permission is asked.
- A volume on the page only. It never changes the show.
- An output choice where the browser offers one (Chrome, Edge); elsewhere the computer's sound settings.
- A status line that tells three things apart: listening, "the music is silent right now", and a lost connection.
- Steps for routing the sound into their software (Mode B):
  - BlackHole on a Mac (a Multi-Output Device keeps headphones), VB-CABLE on Windows;
  - Resolume: Preferences › Audio, then External audio FFT;
  - TouchDesigner: Audio Device In CHOP, then Audio Spectrum CHOP;
  - anything else: the cable as the program's audio input.

Their picture still comes back over OBS and SRT, picture only. Any sound they send is dropped, so there's no feedback.

## How it works (transport and rationale)

```
programme music (after levelling, before the safety delay, muted on Stop)
  └─ leaky branch → own inter-audio channel → VjMonitorFeed: Opus 128 kb/s, MPEG-TS, SRT to MediaMTX (localhost)
        MediaMTX (third party, MIT, v1.15.6) ── asks the portal before every publish and read ──▶ /internal/vjmon/auth
          └─ receive-only WebRTC (WHEP) over HTTPS (Caddy) ──▶ the VJ's green room
```

- **Transport, per §03:** the preferred receive-only WebRTC. The existing private preview is JPEG frames over HTTP and
  can't carry audio, so it wasn't "suitable". The platform's design already named MediaMTX, which speaks WHEP; no custom
  media protocol was built.
- **Isolation, per §02:**
  - the monitor has its own leaky queue, inter-audio channel and pipeline;
  - a slow, absent or failing receiver or MediaMTX restarts only that pipeline, never the programme or the room's
    speaker feed.
- **Permissions, per §03 and §06:**
  - The grant is a signed token bound to one confirmed live VJ's signup.
  - It is issued only inside their open window: the connection test, or the slot with its margins. It expires with the
    window, at most 3 h.
  - It is re-checked against the record whenever a listening session starts: declined, cancelled or the window closed
    means refused.
  - A session already open is closed too. With each telemetry reply (every 2 s) the portal tells the engine who may be
    listening now. The engine asks MediaMTX's local API for the open sessions and closes any other. Each session is
    named by its signup (`?vj=`, not a secret). In the check, a withdrawn VJ's session stopped 2.5 s after the portal
    dropped her. A portal outage keeps the last list, so nobody is cut off by it.
  - Listening is WebRTC only. The engine publishes with its own secret, which is never in a launch string or a log.
  - Each grant is logged ("music monitor joined").

## Acceptance (VJA-01 to VJA-07): what is shown, what is not

| Test | Status | Evidence |
|---|---|---|
| VJA-01 End-to-end | **Shown for the transport** | `vj_monitor_check.py` (real engine, real MediaMTX, Chromium): follows a take in 0.25 s, ahead of the 15 s safety delay; Opus over WebRTC in the browser (jitter buffer 57 ms). The audit's browser check opens a VJ's green room, presses Join audio and Leave. Not yet: a live DJ input through SRT (recorded sets only so far) |
| VJA-02 Pro tools | **Not done** | Needs a VJ with Resolume and TouchDesigner on a Mac and on Windows, reporting versions. Instructions are on the green-room page |
| VJA-03 Alignment | **Not built** | The bounded pre-composition alignment buffer, the click/marker calibration fixture and the latency report are not built. The VJ's returned picture arrives later than the music by the round trip; for manually performed visuals that is acceptable (§05); for beat-critical reactive work it needs this |
| VJA-04 Fault isolation | **Shown** | MediaMTX away and back: the programme keeps 30 fps, the monitor republishes by itself, the broadcast file still decodes |
| VJA-05 Safety | **Shown for Stop** | Silence and Stop reach the monitor in 0.5 s; the safety delay is untouched (the monitor is taken before it, as specified); no VJ audio reaches programme (VJ inputs are picture only, unchanged) |
| VJA-06 Authorisation | **Shown** | Portal test: no window, expired, declined, tampered, wrong protocol and wrong path are refused; only the engine may use MediaMTX's API. Engine check: wrong grant and wrong publisher refused; a session already open is closed 2.5 s after the VJ is withdrawn |
| VJA-07 UX and operations | **Partly** | Green-room card with status text and keyboard controls. Not yet: the operator's view of each VJ's monitor state in Master Control, an unassisted VJ setup test, and the recovery runbook entry |

## Gaps and next actions

1. **Alignment (VJA-03)**, as above. It needs a measured budget and the Director's approval of thresholds before use.
2. **Mode C**, the advance recorded reference for preparation: not built.
3. **Operator view:** monitor listeners and state in Master Control.
4. **Real-VJ tests (VJA-02, VJA-07)**: need a person and both operating systems.

Closed on 23 Dec: a session already open is now closed when the VJ is declined, withdrawn or their window ends (above).

## Setup (when approved)

1. Make a DNS record for the monitor host, for example `monitor.club66.tv` pointing at the engine address.
2. `bash platform/infra/gcp/vj-monitor.sh monitor.club66.tv <portal host>`. It does three things:
   - installs the checksummed MediaMTX and Caddy on the engine server (MediaMTX's API on localhost only, for the
     engine to close sessions);
   - opens TCP 443 and UDP 8189;
   - creates `club66-vj-monitor-secret`.
3. Add the printed settings to the engine and portal environments; restart each when no show is on.
4. Run `tools/vj_monitor_check.py` on the server, and a VJ rehearsal with headphones.
