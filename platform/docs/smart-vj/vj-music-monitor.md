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

## Timing (VJA-03): what was measured

`tools/vj_align_check.py`, on this staging machine, 24 Dec. Everything is timed on the engine's clock (§05: no
remote clocks, no round-trip guesses).
- **The fixture:** a 10 ms click every 4 s, with nothing else. The engine stamps each click at the monitor's tap.
- **Leg A:** Chromium receives the monitor as the green room does (WHEP) and stamps each click as its audio graph
  outputs it. The sound card's own latency is not included.
- **The loop:**
  - a simulated VJ hears the monitor and shows a small mid-grey square (no flash) in its picture's corner for each
    click;
  - it sends its picture back over SRT like OBS;
  - the engine stamps the square as the picture enters the programme.
- **Networks:** emulated in user space (relays add delay, jitter and loss, both ways). They are models, not measured
  routes:
  - local: none;
  - typical remote: 40 ms one way, ±10 ms, 0.5 % loss;
  - international: 120 ms one way, ±30 ms, 1 % loss.

| Measured (60 s each) | Local | Typical remote (emulated) | International (emulated) | Target proposed (§05) |
|---|---|---|---|---|
| Monitor to browser, p95 | 390 ms | 467 ms | 588 ms | ≤ 500 ms on an ordinary network: met locally and on the typical model, not on the international one |
| Music to return picture, p50 (entering the programme) | 834 ms | 932 ms | 1000 ms | — (a fixed offset is what an alignment buffer would remove) |
| Its spread: p95 − p50 / standard deviation | 16 / 9 ms | 4 / 15 ms | 14 / 13 ms | residual ≤ 100 ms p95 once aligned: met with the simulated VJ |
| Drift (hour-long soak, local; its last 40 minutes, 599 clicks) | no accumulation: steps only (below) | | | no drift accumulation over an hour: met on this machine |

**The soak:** an hour, local, with the probe then keeping its last 600 click times, so the figures cover the last 40
minutes. It now keeps 2,000. Five-minute medians:
- the return picture held at 810 ms for 15 minutes, then 840–842 ms to the end: one video frame (33 ms), once;
- the simulated VJ's monitor stepped from 246 to 263–267 ms at the same moment;
- the browser leg moved between 382 and 422 ms as its jitter buffer adapted, and came back to 391–401 ms.

These are steps, not drift: an alignment set once would stay within the 100 ms budget, here by 33 ms. Programme at
30 fps throughout; no packets lost on the local leg. Files: `docs/smart-vj/calibration/` (summaries without the raw
stamps).

**Changed because of it:** the monitor's own path was shortened. The inter-pipeline handover is now 20 ms instead of
100 ms; Opus frames are no longer held to fill large SRT messages (about 80 ms); SRT to the local MediaMTX is 40 ms.
This took monitor-to-browser p95 from 397 / 457 / 551 ms to 332 / 384 / 473 ms in a like-for-like pair of runs.
Between sessions on this machine the same leg varies by about ±50 ms (390 ms in the full run above).

**What the numbers do not include:**
- a real VJ's software, which adds its own audio analysis, rendering and OBS capture (the simulated VJ reacts in a few
  tens of milliseconds);
- real home and international routes;
- the sound card;
- a real DJ camera, whose sync with the music the addendum also asks about.

They are a floor, not a promise. A real VJ rehearsal with the same tool reading their input gives their number.

**Alignment delay: built in staging, off by default, not for use on air until the Director approves its limits.**
`engine/club66_engine/align.py`, with Master Control's "Music aligned to the VJ (staging)" row and
`POST /programme/align`.
- **What it does:** for beat-critical audio-reactive visuals it delays the music before composition by the VJ's
  measured lag, so the VJ's picture and the sound it reacts to leave the engine together.
- **Where it sits:** after the monitor tap, so VJs still hear the music early. It comes before the encoder; the
  safety delay is untouched, after it.
- **Present only with `CLUB66_VJ_ALIGN=1`.** Without it, the programme pipeline is exactly as before.
- **Limits, with the proposed values as defaults pending approval:**
  - at most 1,500 ms (`CLUB66_VJ_ALIGN_MAX_MS`); more is refused, never clipped;
  - only while the output is on and a guest VJ input is the programme picture;
  - set by an operator, audited, never on a key.
- **Releases itself:** on Kill, Stop, a sound change, or the picture leaving that VJ (the engine's own frozen-picture
  fallback included). Releasing discards the audio it holds, so a killed source's held music never airs. What has
  already gone on to the encoder (at most 60 ms ahead, plus the encoder's own buffer, as without the stage) still
  airs: a kill is as immediate as it is without alignment.
- **Engaging and releasing are audible:** engaging inserts a silence of the delay; releasing skips the same length.
  Use them at a boundary.
- **Shown, in the broadcast output file** (after the 15 s safety delay), by `tools/vj_align_apply_check.py`:
  - without it, each VJ marker followed its click by 854–856 ms;
  - aligned to the measured 872 ms, they coincided within 18 ms (under one frame);
  - a sound change just after a click released it and discarded 825 ms: that click never aired, only its marker
    did;
  - Kill released it the same way;
  - the safety delay stayed at 15 s; the programme kept 29+ fps;
  - the VJ heard every click throughout.
  - Unit tests: `tests/test_align_stage.py`.
- **Still the Director's to decide before any use:**
  - the maximum;
  - whether it is used only on slots marked beat-critical (today an operator sets it by hand; there is no per-slot
    automation);
  - the jitter above which a VJ's picture gets the local fallback instead of alignment (proposed: p95 − p50 over
    150 ms in their rehearsal).
- **Not covered:** a DJ camera's own delay, when one is on air with a VJ; the alignment only follows a VJ picture.
- For manually performed visuals the addendum counts the human lag as artistic: no alignment.

## Live DJ and capacity (VJA-01, VJA-04, VJA-07 budgets)

`tools/vj_monitor_live_check.py`, 24 Dec.
- **A live DJ:** the DJ sent sound and picture over SRT, as OBS does. The VJ's monitor heard the DJ, followed a take
  to a recorded set within 0.25 s and back to the DJ within 0.25 s, on one connection throughout (no VJ reconnect).
- **Capacity:** listeners at once over receive-only WebRTC, 30 s each.

| Listeners | MediaMTX CPU (share of one core) | Engine CPU | Each listener | Loss | Jitter buffer | Programme |
|---|---|---|---|---|---|---|
| 0 | 4.1 % | unchanged | — | — | — | 29.9 fps |
| 1 | 4.6 % | unchanged | 128 kb/s | 0 | 36 ms | 29.8 fps |
| 4 | 5.6 % | unchanged | 128–129 kb/s | 0 | 35 ms | 29.8 fps |
| 8 | 6.7 % | unchanged | 128–129 kb/s | 0 | 35 ms | 29.9 fps |

- **Budget:**
  - about 0.3 % of a core and 129 kb/s of upload per listening VJ;
  - the engine publishes once, so its own cost does not change with listeners;
  - 8 VJs is about 1 Mb/s.
- Two of the eight listeners concealed about 12 ms of audio in the run, at their start; none lost a packet.
- Measured on this staging machine (4 cores); the production engine server should be measured once deployed.

## Measuring a VJ's lag (rehearsal)

For a VJ who will drive beat-critical visuals, before alignment is used:
1. **Staging engine:** run it with `CLUB66_VJ_PROBE=1`, and the click track as the programme music
   (`tools/vj_align_check.py` makes it: a 10 ms click every 4 s).
2. **The VJ's set-up:**
   - they join the music monitor in their green room and route it into their software, as for the show;
   - in their software, an audio onset lights a small square in the top-left corner of their output: a tenth of the
     picture's height, mid-grey or brighter on a dark corner, briefly. Nothing flashes the whole picture.
   - Resolume: a solid colour clip, cropped to the corner, with its opacity on the audio onset.
   - TouchDesigner: a Constant TOP over a Crop, with its alpha from an Audio Device In CHOP through a Trigger CHOP.
3. **Measure:** `python3.12 platform/engine/tools/vj_align_report.py <engine url> live/<their input> 120`.
   - It prints answered clicks, p50, p95, max, spread and drift on the engine's clock, the alignment to use (the
     p50), and whether the spread is within the proposed fallback threshold (p95 − p50 ≤ 150 ms).
   - Against the simulated VJ: 10 of 10 answered, p50 821 ms, spread 15 ms.
4. **Use:** set that value in Master Control's alignment row when their beat-critical slot starts, if the Director
   has approved its use.

## DJ camera and alignment

The addendum asks for a DJ camera to be delayed with the music to keep lip sync. In this engine the programme picture
is one source at a time:
- either the VJ's picture with the artist's sound, or the artist's own camera picture and sound;
- they are never on air together, since there is no picture-in-picture.

The alignment follows only a VJ picture, and switching the picture to the DJ's camera releases it. So the camera is
never shown with delayed music, and lip sync holds. If a composite of camera and VJ is ever added, the camera layer
would need the same delay.

## Recovery (VJA-07)

| Symptom | The system does | You do |
|---|---|---|
| A VJ says they hear nothing | Their page says why: not allowed yet, stopped, window closed, or reconnecting | Show night: check their row says "allowed"; **Allow the music monitor** if not. Their connection test or slot must be open |
| "Connection lost: reconnecting" on the VJ's page | Three reconnects, 2, 4 and 8 s apart | If it stays lost: Master Control's **VJ music monitor** line. "Not running" or a session-check problem means MediaMTX. Restart it (`sudo systemctl restart club66-mediamtx`); the engine republishes by itself. The programme is not affected |
| Master Control: "VJ music monitor · Muted (output stopped)" | Stop mutes the monitor too | Nothing: it returns with Resume |
| A VJ must stop hearing the music now | — | **Stop their music** (Show night or their signup). Their session closes within seconds |
| Alignment on and the VJ's picture freezes or drops | The engine's fallback takes the picture; the alignment releases itself and discards what it held | Nothing for the alignment. Set it again only when that VJ is back on the picture |
| Alignment sounds wrong (the beat is off) | — | **Off** in the alignment row, then measure again in rehearsal (above). Off is always safe |

## Independent review (24 Dec)

A fresh reviewer read the engine and portal changes against the addendum's rules, given the code and the rules but not
these notes. No critical fault was found in the Kill and Stop logic. Nine findings, each checked in the code and fixed:

| Finding | Fix | Shown by |
|---|---|---|
| A session's `?vj=` label was not tied to its grant, so a session labelled as another allowed VJ could escape Stop | MediaMTX's check refuses a read whose label is not the grant's own signup | portal test: a wrong or empty label is refused |
| One failure posts two errors; each started a monitor pipeline, one orphaned and still publishing, doubling at each later failure | Errors from a replaced pipeline are ignored; one restart pending at a time; starting stops any pipeline still running (speaker feed and monitor) | `tests/test_feed_restart.py` (both feeds); `vj_monitor_check.py` |
| "Engine busy" on the alignment could turn into an accept later | A busy refusal cancels the queued change; it is never applied afterwards | — (the path needs a stalled main loop) |
| A buffer without a valid time could make the alignment fill silence without end, under its lock | It is dropped; a gap over the maximum is never filled | `tests/test_align_stage.py`; `vj_align_apply_check.py` |
| A release landing between "taken off the queue" and "sent on" let up to ~65 ms through | A counter bumped on release is checked before each buffer goes on. What is already in the encoder still airs, as without the stage | `vj_align_apply_check.py` (the held click never airs) |
| Mode C answered a request without a range, or a malformed one, with 206 | 200 and the whole file; a valid single range 206; past the end 416 | portal test |
| One grant could open any number of sessions and fill MediaMTX's places | The engine keeps at most two per VJ; the green room closes its session at MediaMTX on Leave or loss (WHEP DELETE) | the audit: Leave closes the session |
| While the portal is unreachable, sessions past their window were never closed | The portal sends each window's end; the engine closes at it by its own clock, on a timer too | portal test: each VJ comes with "until" |
| Some alignment refusals were not audited; an empty field turned it off | Every request audited; Set with an empty field asks for a value | — |

## Acceptance (VJA-01 to VJA-07): what is shown, what is not

| Test | Status | Evidence |
|---|---|---|
| VJA-01 End-to-end | **Shown for the transport** | `vj_monitor_check.py` (real engine, real MediaMTX, Chromium): follows a take in 0.25 s, ahead of the 15 s safety delay; Opus over WebRTC in the browser (jitter buffer 57 ms). The audit's browser check opens a VJ's green room, presses Join audio and Leave. A live DJ over SRT: heard, and followed to a recorded set and back within 0.25 s with no VJ reconnect (`vj_monitor_live_check.py`) |
| VJA-02 Pro tools | **Not done** | Needs a VJ with Resolume and TouchDesigner on a Mac and on Windows, reporting versions. Instructions are on the green-room page |
| VJA-03 Alignment | **Measured; alignment built in staging** | The calibration fixture and report are built and run, on three emulated networks with an hour-long soak (see "Timing"). The alignment delay is built, off by default, and shown in the broadcast output: VJ marker and click from 855 ms apart to within 18 ms; purged on a sound change and on Kill. Use on air waits for the Director's approval of its limits |
| VJA-04 Fault isolation | **Shown** | MediaMTX away and back: the programme keeps 30 fps, the monitor republishes by itself, the broadcast file still decodes; 1, 4 and 8 listeners at once: all receive, no loss, programme 29.8+ fps, about 0.3 % of a core and 129 kb/s per listener |
| VJA-05 Safety | **Shown for Stop** | Silence and Stop reach the monitor in 0.5 s; the safety delay is untouched (the monitor is taken before it, as specified); no VJ audio reaches programme (VJ inputs are picture only, unchanged) |
| VJA-06 Authorisation | **Shown** | Portal test: no right recorded (even in a window), stopped, no window, expired, declined, tampered, wrong protocol and wrong path are refused; explicit allow and stop work; only the engine may use MediaMTX's API. Engine check: wrong grant and wrong publisher refused; a session already open is closed 1.5–2.5 s after the VJ is withdrawn. Audit: a listening VJ stopped from the staff page sees "Stopped by the producer." |
| VJA-07 UX and operations | **Partly** | Green-room card with status text, keyboard controls and the reason when sound stops; staff see listening state on the signup and Show night; Master Control's monitor line. Recovery runbook and CPU / network budgets (above); a rehearsal procedure for a real VJ's lag. Not yet: an unassisted VJ setup test with a real VJ |

## Gaps and next actions

1. **Alignment (VJA-03):** measured and built in staging, as above. Use on air waits for the Director's decisions
   listed there.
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
