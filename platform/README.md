# CLUB66 Broadcast System — Inception

Implements **CLUB66-SPEC-BROADCAST-2026-V2** (2026-12-04, draft for development):
a cloud broadcast engine that takes remote live and recorded electronic music
sets, schedules and mixes them with CLUB66 visuals and overlays, and sends one
continuous programme to Twitch, embedded on club66.tv.

Pilot: **Friday Sessions**, 18:00–21:00 Pacific, three one-hour slots plus
station IDs and intermissions.

## What exists now

| Path | What | Status |
|---|---|---|
| `engine/club66_engine/state.py` | Engine state and safety rules (independent A/V buses, kill, latched stop, manual override, sponsor layer) | built, tested |
| `control/club66_control/events.py` | Programme event lifecycle, conflict check | built, tested |
| `control/club66_control/rights.py` | Rights matrix, destination policies, fail-closed | built, tested |
| `control/club66_control/scheduler.py` | Idempotent scheduler tick (T−15, T−1, take, fallback, continuity) | built, tested |
| `db/schema.sql` | PostgreSQL schema for all §10 data objects | loads on PG16; overlap, approval and audit-immutability constraints verified |
| `infra/` | Dev compose (Postgres, MediaMTX) and ingest auth config | written, not yet run |
| `docs/architecture.md` | Planes, failure table, command path | |
| `docs/decisions.md` | Inception decisions | |

```
cd platform
pip install pytest
python -m pytest
```

Nothing here touches real media yet. The tests prove the decision logic; the
acceptance tests in §13 still need media-level proof.

## Build plan

### Gate I — media proof of concept (next)
Goal: prove the hard part before any UI.
1. GStreamer playout worker with a persistent encoder to a test RTMP sink, 1080p30 H.264 4500 kbps CBR, AAC 160 kbps, 2 s keyframes.
2. Two MediaMTX inputs at once (OBS → RTMP and SRT), plus file playback.
3. Separate audio and video input selectors (`input-selector`) driven by `club66_engine.state`.
4. Overlay pages from the repo root composited as the graphics layer.
5. Local safe slate and station loop as fallback; switch sources without restarting the encoder.
6. Exit criteria: AT-02 and AT-03 pass against a private test channel, and CPU and latency are measured.

### Gate II — safety and control
Delay buffer with purge on kill, timecoded delay measurement (AT-05), separate emergency console (AT-06), supervised restart to safe output (AT-07), WebRTC pre-delay preview, minimal Master Control.

### Gate III — operational tools
Invitations and scoped ingest keys, resumable uploads and FFmpeg probing/transcoding, artist pipeline, rights approval UI, visual library, calendar, public programme API for club66.tv, destination policies, sponsor campaigns and delivery log.

### Gate IV — hardening and handover
Eight-hour soak (AT-09), simulated incidents, security review, roles, runbook, training, AT-10 handover.

## Needed from the director before Gate I can finish

- **Hosting account** for the always-on engine (a Linux VM with enough CPU for x264 1080p30, or a GPU instance). It must be a CLUB66-owned account (AT-10).
- **A private Twitch test channel** and its stream key, put in a secret manager, never in chat or Drive.
- **Station slate and backup loop**: which existing assets are the safe slate and the continuity loop.
- **Twitch DJ Program status** for the CLUB66 channel, and whether guest DJs are covered (§11, §14).
- Confirmation of the starting destination policies in `rights.py`.
- **Repo:** keep the platform in `club66-overlays/platform/`, or create a dedicated repo (D-001).
