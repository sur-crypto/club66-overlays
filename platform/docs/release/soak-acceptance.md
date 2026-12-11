# CLUB66 — Eight-hour soak: acceptance thresholds

CLUB66-ENG-SOAK-2026-12 · Draft for independent review · CLUB66 independent project (not SSG)

Owner: Eron Surdam · Drafted by: Adrian Laurent (finalizing the envelope proposed in Rehearsal Script V0.3 §04) ·
Reviewed by: Pending (Sophia Weiss) · Evidence verified by: Pending (no soak has been run on the show server) ·
Approved by: Pending · Approval date: Pending · Effective date: Pending

Approval rests on: the soak runs on the show-size engine server at the release candidate, with the show's settings.

## Conditions

- Exact release-candidate SHA, deployed per `rehearsal-deployment.md`; engine service stopped during the soak
  (the soak runs its own engine instance on the same server).
- Show settings: preset `veryfast`, video 4500 / audio 256 kbps, safety delay 15 s, SRT latency 1500 ms,
  `CLUB66_FADE_MS=0`, Chromatic Signal present, visual library loaded.
- Load: four synthetic live SRT inputs (two artists, two VJs: the show's worst case) sending for the whole 8 h, the
  archive recording on; the speaker feed on with a receiver connected throughout (a feed restart counts against S1); two recorded sets; the show-like command cycle of
  `tools/soak_check.py` every 10 s (takes, preview, cards, graphics, visual cues and skips).
- Output: the programme streamed to a local RTMP receiver on the same server, recorded in hourly segments (exercises
  the network relay and gives the recording for A/V checks). No public destination.
- Test media carry sync markers: a one-frame white flash with a simultaneous 1 kHz beep every 10 s.
- Sampling every 10 s; the raw series is kept (`soak.json`), not just a summary.

## Thresholds (all must hold; a missing measurement is BLOCKED, never PASS)

| # | Measure | Pass |
|---|---|---|
| S1 | Process continuity | 0 crashes, restarts, fatal errors; engine alive at 8 h |
| S2 | Safety and commands | 0 safety-control violations; 0 command refusals other than expected ones (as in soak_check) |
| S3 | Frame rate | ≥ 29.0 fps in ≥ 99 % of samples; never below 25 fps for more than 2 consecutive samples (20 s) |
| S4 | Engine CPU | engine process p95 ≤ 70 % of the server's vCPUs (the soak's own senders and receiver are excluded: they do not exist on show day; host total is reported alongside) |
| S5 | Host memory | peak used ≤ 80 % of RAM |
| S6 | Engine memory trend | after 30 min warm-up: linear trend ≤ 250 MB/h, and RSS projected to 12 h ≤ 50 % of RAM |
| S7 | Leaks other than memory | open files and threads grow by ≤ 8 over the run |
| S8 | Output delivery | relay sent rate per hour within 4.2–5.3 Mb/s (encode 4.76 Mb/s); backlog < 1 s in ≥ 99 % of samples, max < 2 s; 0 overruns; 0 reconnects |
| S9 | A/V sync | absolute offset ≤ 80 ms at start, each hour and end; change start → end ≤ 33 ms (one frame) |
| S10 | Continuity of output | no gap > 1 s in the recorded segments' timestamps; every segment decodes with `ffmpeg -xerror` |
| S11 | Storage | ≥ 20 % free at the end, and the projected show archive (8 h at 4.8 Mb/s ≈ 17 GB) fits |
| S12 | Configuration | effective fade 0 and the candidate SHA at start and end (fingerprint recorded) |
| S13 | Picture follows takes | `picture_lag_s` (how far behind the clock the programme picture reaching the compositor is, max over 10–20 s) ≤ 0.5 s in every sample. Added 11 December after E-1 (`dec18-audit.md` §24): the picture froze while fps, sound and cards stayed healthy |

Instrument resolution: 10 s for host and engine series; one frame (33 ms) for picture markers and about 1 ms for the
audio onset, so S9 is measurable to about one frame.

## Why S6 replaces "final RSS ≤ 110 % of initial"

Under show-like load the engine's memory grows by about 190 MB per hour (measured in development with the arena cap;
native allocations that follow activity, not unbounded Python structures; idle is flat). Over 8 hours that would fail
a 110 % ratio while using a few percent of a 32 GB show server. The risk that matters is running out of memory during a
show: the engine starts fresh each show day (server started at 15:00), so S6 tests headroom over 12 hours (the show's
8-hour day plus 50 % margin) together with a ceiling on the growth rate, and S5 caps host memory. S6 is a deliberate
change from the proposed envelope and needs Sophia Weiss's review. The growth itself stays an open engineering item
(native heap profile if the trend exceeds 100 MB/h on the show server).

## Tooling needed before the soak (assignment A-9)

`tools/soak_check.py` today covers S1–S3, S6 (trend), S7. Missing: host CPU and memory (S4, S5), the live SRT sender,
local RTMP output with hourly segments (S8, S10), sync-marker media and an A/V offset measurement (S9), storage (S11),
and the effective fade setting in the engine's `/state` (S12).
