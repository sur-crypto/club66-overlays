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
  - **The right is explicit (§06).** Each VJ signup records the music monitor right: allowed or stopped, by whom and
    when (`db/029_vj_monitor_right.sql`). Absent means not allowed. Staff allow it on the signup's Live tab or on Show
    night. **Stop their music** ends it at once (§03, explicit operator action). Each change is in the signup's
    Activity.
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
  - **When sound stops arriving,** the green room never keeps saying "Listening." Packets that stop for 3 s, or a
    failed connection, make it ask the portal why: "Stopped by the producer.", "Your window has closed." or "Not
    switched on for you yet". Otherwise it reconnects up to three times, 2, 4 and 8 s apart (§06, bounded reconnect),
    then asks the VJ to Join audio again.
- **What operators see (VJA-07):**
  - The engine reports who is listening, from MediaMTX's own session list, in its telemetry.
  - Staff see "listening now" or "not listening" on the VJ's signup, and "music monitor listening / allowed / stopped
    / not allowed" on the VJ's Show night row.
  - Master Control has a **VJ music monitor** line: not running, muted by Stop, or how many VJs are listening, the
    bitrate, sessions closed as no longer allowed, and a session-check problem (cleared by itself once MediaMTX
    answers again).

## Mode C: recorded collaboration (§04)

For a recorded mix (prerecorded mix or original productions), and the VJ paired with it, whether live or with a
recorded video. They are paired when the VJ's visual slot overlaps the mix's music slot, or is linked to it with
`slot_link`.
- **The musician's permission,** on their files page: **Share with the VJ on your set**.
  - Off until given, and it can be withdrawn at any time.
  - It names who is paired.
  - It says it is listening only: not copying, keeping or publishing.
  - Stored in `event_registration.reference_ok_at` (`db/030_vj_reference.sql`); each change is in Activity.
- **What the VJ hears:**
  - Only the revision that would air: the newest mix with both staff approvals. A newer file in review doesn't
    replace it until it passes, and the VJ is told one is coming.
  - On their own page (files page, and green room for live VJs) until the show ends.
  - Streamed through the portal with seeking (HTTP 206, at most 8 MB a response), `private, no-store`, inline.
  - Every listen is logged on the VJ's signup, once an hour per revision.
  - No public, reusable or download address. Anyone else (another VJ, the musician, someone signed out) is refused.
- **The video master (recorded VJs),** under **Made for**:
  - The VJ names the mix revision and where in the mix the video starts.
  - Its length is checked against the mix from that point, within 2 s.
  - When a new mix revision is approved, the VJ and staff see "their mix is now revision N: timing not checked
    against it", until the VJ checks and saves again.
- **Without permission:** the VJ is told the mix isn't shared. Live VJs are pointed to rehearsing with the monitor;
  recorded VJs to visuals that don't depend on following the mix exactly (§04).
- **Evidence:**
  - a portal test covering permission, pairing, approval, ranges, refusals, logging, revision changes, made-for and
    the end of the show;
  - a browser check in the audit: Lumen plays the mix shared with her in her green room and seeks to 0:15, over
    private 206 responses.
- **Not done:** a reference timecode inside the video, beyond the start offset. A real download, which the addendum
  allows when the musician also grants it, is not offered: listening only.

## Acceptance (VJA-01 to VJA-07): what is shown, what is not

| Test | Status | Evidence |
|---|---|---|
| VJA-01 End-to-end | **Shown for the transport** | `vj_monitor_check.py` (real engine, real MediaMTX, Chromium): follows a take in 0.25 s, ahead of the 15 s safety delay; Opus over WebRTC in the browser (jitter buffer 57 ms). The audit's browser check opens a VJ's green room, presses Join audio and Leave. Not yet: a live DJ input through SRT (recorded sets only so far) |
| VJA-02 Pro tools | **Not done** | Needs a VJ with Resolume and TouchDesigner on a Mac and on Windows, reporting versions. Instructions are on the green-room page |
| VJA-03 Alignment | **Not built** | The bounded pre-composition alignment buffer, the click/marker calibration fixture and the latency report are not built. The VJ's returned picture arrives later than the music by the round trip; for manually performed visuals that is acceptable (§05); for beat-critical reactive work it needs this |
| VJA-04 Fault isolation | **Shown** | MediaMTX away and back: the programme keeps 30 fps, the monitor republishes by itself, the broadcast file still decodes |
| VJA-05 Safety | **Shown for Stop** | Silence and Stop reach the monitor in 0.5 s; the safety delay is untouched (the monitor is taken before it, as specified); no VJ audio reaches programme (VJ inputs are picture only, unchanged) |
| VJA-06 Authorisation | **Shown** | Portal test: no right recorded (even in a window), stopped, no window, expired, declined, tampered, wrong protocol and wrong path are refused; explicit allow and stop work; only the engine may use MediaMTX's API. Engine check: wrong grant and wrong publisher refused; a session already open is closed 1.5–2.5 s after the VJ is withdrawn. Audit: a listening VJ stopped from the staff page sees "Stopped by the producer." |
| VJA-07 UX and operations | **Partly** | Green-room card with status text, keyboard controls and the reason when sound stops; staff see listening state on the signup and Show night; Master Control's monitor line. Not yet: an unassisted VJ setup test, and the recovery runbook entry |

## Gaps and next actions

1. **Alignment (VJA-03)**, as above. It needs a measured budget and the Director's approval of thresholds before use.
2. **Mode C:** built 23 Dec, as above. Not done: a timecode inside the video, and downloads.
3. **Real-VJ tests (VJA-02, VJA-07)**: need a person and both operating systems.
4. **Decision for the Director:** staff allow each VJ's music monitor by hand (built; §06 says absent or unknown
   blocks). Allowing it automatically when a VJ is confirmed would save a step, but would make the confirmation the
   rights decision. Both are a one-line change.

Closed on 23 Dec:
- A session already open is closed when the VJ is declined, withdrawn or their window ends.
- The right is explicit, with staff Allow and Stop.
- Operators see the monitor's state (above).

## Setup (when approved)

1. Make a DNS record for the monitor host, for example `monitor.club66.tv` pointing at the engine address.
2. `bash platform/infra/gcp/vj-monitor.sh monitor.club66.tv <portal host>`. It does three things:
   - installs the checksummed MediaMTX and Caddy on the engine server (MediaMTX's API on localhost only, for the
     engine to close sessions);
   - opens TCP 443 and UDP 8189;
   - creates `club66-vj-monitor-secret`.
3. Add the printed settings to the engine and portal environments; restart each when no show is on.
4. Run `tools/vj_monitor_check.py` on the server, and a VJ rehearsal with headphones.
