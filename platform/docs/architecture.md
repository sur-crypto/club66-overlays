# Architecture

Source of truth: CLUB66-SPEC-BROADCAST-2026-V2 §04–§11B.

## Two planes, separate failure domains

```
                         CONTROL PLANE (restartable)
 ┌──────────────────────────────────────────────────────────────────────┐
 │  Web UI (Next.js)  ──►  API (FastAPI)  ──►  PostgreSQL               │
 │                          │   ▲                                       │
 │                Scheduler ┘   │ acks + telemetry (confirmed state)    │
 └──────────────────────────────┼───────────────────────────────────────┘
                commands (idempotent, audited)
 ┌──────────────────────────────┼───────────────────────────────────────┐
 │  MEDIA PLANE (always on)     ▼                                       │
 │  Engine state + safety rules  (club66_engine.state)                  │
 │                                                                      │
 │  MediaMTX ingest ─┐                                                  │
 │  Recorded assets ─┼─► AUDIO ROUTER ─┐                                │
 │  Visual library  ─┼─► VIDEO ROUTER ─┼─► COMPOSITOR ─► SAFETY DELAY ─►│
 │  Station loop ────┘                 │   (+ overlays,   / EMERGENCY   │
 │                                     │    sponsor layer) GATE         │
 │       pre-delay WebRTC preview ◄────┘                    │           │
 │                                                          ▼           │
 │              CONTINUOUS ENCODER ─► Twitch RTMPS ─► club66.tv embed   │
 │                       └─► post-delay programme monitor               │
 │  Emergency console (own port + token, rate-limited, audited)         │
 └──────────────────────────────────────────────────────────────────────┘
```

**Rule:** the engine owns on-air truth and every safety rule. The control plane
asks; the engine accepts or rejects and returns its confirmed state version.
The dashboard renders acknowledgements, never optimistic state.

## What happens when things die

| Failure | Effect on air | Handling |
|---|---|---|
| Browser / dashboard | none | reconnect, re-read engine state |
| API or DB down | none; schedule paused at current state | engine keeps running; emergency console still works |
| Scheduler restart | none | replays tick; action keys + engine idempotency stop repeats |
| Engine worker crash | brief | supervisor restarts to **safe output**, never to the last source (AT-07) |
| Twitch disconnect | viewers drop | bounded reconnect + alert, unless STOP latched |
| Artist input loss | none visible | fallback rules (§09), alert |

## Command path

1. Operator or scheduler issues a command with an idempotency key.
2. Auth layer sets `authorized` from role + `can_emergency`; clients cannot set it.
3. Engine applies rules (`club66_engine/state.py`) → `Ack(accepted, state, reason)`.
4. Ack and before/after state go to the `command` and `audit_log` tables.

Safety rules implemented and tested now:

- Audio and video buses selected independently.
- KILL SOURCE: affected buses go to safe content, buffered media from that source is purged, source is blocked until reauthorized, and the mode drops to MANUAL.
- STOP ALL OUTPUT: latched; only an authorized RESUME clears it, and RESUME restores no source.
- MANUAL mode: scheduler cannot change programme, mode, or issue safety commands.
- Sponsor layer forced off in emergency and cannot be re-enabled while stopped.

## Scheduling

`club66_control/scheduler.py` is a pure tick function over UTC instants:
T−15 alert + source test, T−1 arm source + fallback, boundary take (only READY +
rights-eligible + source-ready, otherwise approved backup + alert), end →
continuity unless held or the next slot starts. Each action has a stable key.

## Rights

`club66_control/rights.py` resolves event × destination × use to
approved / blocked / pending. Order: destination policy (class × source kind) →
commercial / archive switches → explicit blocks → current grants. No grant,
expired grant, unknown destination: **blocked**.

The starting Twitch policy blocks prerecorded DJ sets (DJ Program covers live
DJ activity only) and disables automatic archive; Mixcloud sponsored output is
blocked pending written clearance. These defaults await director sign-off (§14).

## Existing brand assets

The overlay pages at the repo root (starting soon, intermission, end screen,
lower third, video overlay, artist cards) are 1920×1080 transparent HTML pages
already used in GoStream. Gate I renders them as the compositor's graphics
layer via a headless browser source (or pre-rendered alpha video if CPU is
tight). They stay where they are: live GoStream URLs point at them.
