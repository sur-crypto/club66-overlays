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
| `engine/club66_engine/playout.py` | **Gate I playout engine**: SRT live inputs, looped files, station loop, safe slate, separate audio/video selectors, overlay compositing, persistent 1080p30 encoder, watchdog fallback, HTTP control | runs; `engine/tools/gate1_check.py` passes end to end ([results](docs/gate-1.md)) |
| `engine/club66_engine/console.html` | **Master Control**: private web console (programme preview, meters, sources with previews, graphics, Stop/Resume, log), served by the engine on 127.0.0.1 and opened through an SSH tunnel | built; checked at desktop and phone sizes |
| `engine/assets/` + `engine/tools/build_station_assets.mjs` | Station screens (starting soon, intermission, end), logo slate and logo bug, rendered from the overlay pages at the repo root | built |
| `engine/club66_engine/playout.py` `OutputRelay` + `engine/tools/output_check.py` | **Bounded Twitch reconnection** (spec 07): the network connection runs in its own pipeline fed by the programme, so a dropped destination restarts only that; retries back off (1 to 30 s) up to 10 in a row, then the console shows Not connected with a Reconnect button. New connections start with the stream headers and a keyframe. Stop closes the connection and nothing reconnects until Resume, across restarts | end-to-end check against a local RTMP server passes (drop, reconnect, decode from first frame, stop, resume, retries exhausted, manual reconnect); Gate I and visuals checks still pass |
| `engine/club66_engine/playout.py` `RecordedSource` + `engine/tools/recorded_check.py` | **Recorded sets** (brief 05): cued at the start and played once from the top when taken; WAV/MP3/FLAC play with the visuals as the picture ("Play with visuals"); at the end the sound falls back to silence; Cue from start; position and length in the console. Resume and every new Twitch connection force a keyframe, so the picture is clean at once | end-to-end check passes (13 checks); Gate I 19/19 on three consecutive runs |
| `sync/club66_sync/live.py` + `engine/club66_engine/link.py` + `tools/live_check.py` | **Per-artist live connections and green room** (spec 04): staff assign a confirmed live artist to Input A or B; the artist gets their own stream code (derived, never stored), working only during a staff-opened connection test (2 h) or from 2 h before their slot to 30 min after. The engine accepts only codes the portal allows (it holds hashes, saved locally so a portal outage never stops an allowed artist) and drops a withdrawn code's connection. The green room shows engine truth (connected, picture size, sound level, link, on air) and producer cues with acknowledgement | end-to-end check with the real engine, portal and SRT encoders passes (11 checks); portal tests pass |
| `engine/club66_engine/delay.py` + `engine/tools/delay_check.py` | **Safety delay** (spec 07): off by default, set with CLUB66_DELAY_SECONDS (10-20 usual). Output is held; a cheap parallel encode of the safe slate is kept ready; Kill on any source, or Dump (console, c66 dump), replaces everything viewers have not seen yet with the slate for the same span, with no gap, then the programme resumes at a fresh keyframe once the cut has settled. Stop stays immediate. The console shows the live picture (pre-delay) and a post-delay "Viewers now" monitor | end-to-end check passes (killed material never reaches the output, normal material does, no gap, monotonic timestamps, clean decode) on repeated runs |
| `engine/club66_engine/archive.py` + `engine/tools/archive_cut.py`, `archive_check.py` | **Broadcast archive** (addendum 08): switched on per show (console, c66 archive on) with the director's permission; records exactly what viewers received (after the delay and any dumps) with an engine-confirmed event log. The cutter makes per-set MP4 and M4A files only for artists with archive permission (others are withheld and only noted), with SHA-256s, visuals and incidents in a manifest. c66 archive-upload moves recordings to a private bucket | end-to-end check passes (10 checks) |
| `sync/club66_sync/publishing.py` + `infra/gcp/sync/mixcloud-connect.sh` | **Mixcloud publishing** (brief 08A): staff prepare a delivery from an approved recording or an archived set (title, description, up to 5 tags from the artist's own genres, tracklist sections, artwork). Release is gated on the artist's publish permission, sound and rights approval (or live-set keep and publish permission) and Mixcloud's tracklist rule (at most 4 tracks per artist). Automated: streaming upload through Mixcloud's API once the account is connected, at most once per item, retries with backoff, Pro scheduling or held release; refusals go to the operator. Operator-assisted: package and checklist, paste the link back, checked against Mixcloud's public API. Same delivery record, artist notified | 37 portal tests pass (mock Mixcloud API) |
| `engine/club66_engine/playout.py` signal checks + `engine/tools/signal_check.py` | **Frozen picture and sustained silence** (spec 07): a live input whose picture stops changing for 20 s while on air is moved to the fallback (sound kept) with a critical alert; near-silence on the programme for 30 s raises an alert but changes nothing (it may be intentional; quiet music is not silence); a destination that cannot reconnect is an alert. Alerts show in Master Control in words and symbols and reach staff by email once each | end-to-end check passes (8 checks) |
| `sync/club66_sync/templates/emergency.html` + engine link | **Independent emergency control** (spec 07, direction 02): sync.club66.tv/staff/emergency, on a different server from the engine and without a tunnel, sends Stop all output, Safe (slate and silence) or Dump; the engine collects it within about 2 s, runs it once and confirms it on the page; unconfirmed commands older than a minute never run; Resume stays in Master Control. The page also gives the local-terminal route (gcloud compute ssh … c66 stop) and the last resort (stop the server) | in the live end-to-end check: Stop reached the engine in 1.8 s and was confirmed; a stale Stop never ran |
| `sync/club66_sync/programme.py` + `engine/club66_engine/timeline.py` + `tools/timeline_check.py` | **Independent music and visual timelines** (VJ addendum 02, 05): staff plan music and visual slots on two lanes of one clock (no overlap within a lane; editing one lane never touches the other; every change is a revision with who and why; contributors are told when their slot moves or is cancelled). The engine receives the schedule over the link, keeps it locally, and at each boundary changes only what differs: music slots set the sound (and the artist's name and card), visual slots set the picture (CLUB66 auto, a collection, a VJ input or any picture source), visual gaps follow the music artist's camera or automatic visuals. An operator's manual lock always wins; returning to Auto catches up; a restart recovers both lanes without repeating takes; actual starts are recorded | end-to-end check passes (11 checks, incl. VJ-02 and VJ-09); portal tests incl. VJ-01 and VJ-03 |
| `engine/club66_engine/visuals.py` + `engine/assets/visuals/` | **Visual programming** (addendum 02, 05): a picture-only visual player with Auto, Curated and Manual modes, Hold, Skip, Cue and a visual-only Kill. Selection is eligibility-first (approved, checksum-verified, photosensitive-safe, cleared for live use on this destination, not expired), then artist/programme preferences, with every choice explained. Revoked or expired clips come off air within a second. Ships six original CLUB66 loops (`tools/build_visual_library.py`, with a measured flash check) | rules and selector unit-tested; end-to-end run against the real engine passes |
| `engine/club66_engine/cards.py` | "Now Playing" artist cards drawn by the engine for whatever name is set on an input (same design as `club66-card-*.html`); shown automatically for 20 s when that artist is taken | built, compared against the browser rendering |
| `sync/` + `db/002_artist_sync.sql`, `db/003_contributions_visuals.sql`, `db/004_submissions.sql` | **Artist Sync** (sync.club66.tv): event signup with email verification, passwordless artist page (edit, withdraw), staff review with slot confirmation and CSV export; registration is never booking. Artists pick a contribution type, never a platform (brief 02A); optional genre/style tags, visual preference and VJ nomination (Visual Programming addendum 04, 06), where a nomination grants nothing. Recordings and artwork upload straight from the artist's phone to a private bucket in resumable chunks, with the artist's rights declaration, tracklist entry, receipts, and separate technical and rights approval by staff. Each upload is then checked automatically in place (format, length against the booked set, sample rate, channels, EBU R128 loudness and true peak, silence at the start or end, artwork size): plain-language advice to the artist and staff, approval stays with people | 32 tests on PostgreSQL 16 pass; uploader checked in a phone-sized browser with a dropped connection (file arrives byte-identical) |
| `infra/gcp/sync/` | Portal server: always-free e2-micro, PostgreSQL, Caddy HTTPS, Resend email, nightly backups; one-command setup (`bootstrap-sync.sh`), which also adds club66.tv to Resend, gives the server its own send-only key, writes the DNS records into Netlify and removes every other Resend key (`setup-mail-dns.py`) | migrations and least-privilege database user tested locally; email/DNS setup tested against mock Resend and Netlify APIs; not yet run on Google Cloud |
| `engine/tools/render_overlay.mjs` | Renders a repo-root overlay page to a transparent PNG for the compositor | works |
| `engine/Dockerfile` | Engine image for the server | written, not built |
| `infra/gcp/` + `docs/gcp-setup.md` | Google Cloud setup: install script, systemd service, Secret Manager start script, `c66` operator command | start script, `c66` and RTMP output tested locally; not yet run on Google Cloud |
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

`pytest` covers the decision logic. `engine/tools/gate1_check.py` runs the real
engine on synthetic sources and checks the recorded output picture by picture and
tone by tone; see [docs/gate-1.md](docs/gate-1.md). Twitch output is untested
because the dev container cannot reach Twitch.

## Build plan

### Gate I — media proof of concept (passes locally; Twitch run pending)
Goal: prove the hard part before any UI.
1. GStreamer playout worker with a persistent encoder to a test RTMP sink, 1080p30 H.264 4500 kbps CBR, AAC 160 kbps, 2 s keyframes.
2. Two MediaMTX inputs at once (OBS → RTMP and SRT), plus file playback.
3. Separate audio and video input selectors (`input-selector`) driven by `club66_engine.state`.
4. Overlay pages from the repo root composited as the graphics layer.
5. Local safe slate and station loop as fallback; switch sources without restarting the encoder.
6. Exit criteria: AT-02 and AT-03 pass against a private test channel, and CPU and latency are measured.
   Done locally: all checks pass, ~1.2 cores. Remaining: a Twitch `bandwidthtest` run from a server, and a real OBS sender.

### Gate II — safety and control
Delay buffer with purge on kill, timecoded delay measurement (AT-05), separate emergency console (AT-06), supervised restart to safe output (AT-07), WebRTC pre-delay preview, minimal Master Control.

### Gate III — operational tools
Invitations and scoped ingest keys, resumable uploads and FFmpeg probing/transcoding, artist pipeline, rights approval UI, visual library, calendar, public programme API for club66.tv, destination policies, sponsor campaigns and delivery log.

### Gate IV — hardening and handover
Eight-hour soak (AT-09), simulated incidents, security review, roles, runbook, training, AT-10 handover.

## Needed from the director before Gate I can finish

- **Google Cloud account** under CLUB66 (decided), set up per [docs/gcp-setup.md](docs/gcp-setup.md).
- **Twitch stream key** (you have it): put it in the server's secret manager, never in chat or Drive. The first run uses `?bandwidthtest=true`, so nothing goes public.
- **Station slate and backup loop**: which existing assets are the safe slate and the continuity loop.
- **Twitch DJ Program status** for the CLUB66 channel, and whether guest DJs are covered (§11, §14).
- Confirmation of the starting destination policies in `rights.py`.
- **Repo:** keep the platform in `club66-overlays/platform/`, or create a dedicated repo (D-001).
