# Decisions

Short records of choices made at inception. Change them with a new entry, not by editing old ones.

## D-001 Code lives in `club66-overlays/platform/`
The overlays repo is the only CLUB66 repo on GitHub, and the overlays are part of
the broadcast output. Platform code sits in `platform/` so overlay URLs at the
root do not move. Spec AT-10 requires a CLUB66-controlled repo; if the director
wants a dedicated `club66-broadcast` repo, move `platform/` there unchanged.

## D-002 Stack follows spec §10
Next.js/React, FastAPI, PostgreSQL 16, MediaMTX, GStreamer, FFmpeg, WebRTC
preview, S3-compatible storage, Docker on Linux. No custom transport.

## D-003 The engine is the authority on safety
Safety rules live in the media plane (`club66_engine`), not the API or UI, so
they hold when the control plane is down (§04, §09).

## D-004 Domain logic is pure and tested first
Engine rules, rights resolution, event lifecycle and the scheduler tick are pure
Python with no I/O. They are the parts where a bug puts the wrong thing on air,
so they are unit-tested before any UI exists.

## D-005 Fail closed everywhere
Unknown rights, unknown destination, unknown engine state or missing operator
resolve to blocked / safe output.

## D-006 UTC storage, local display
`timestamptz` and timezone-aware datetimes only; naive datetimes are rejected.
Display in America/Los_Angeles or the artist's IANA zone.

## D-007 Secrets never in the database or repo
Stream keys and destination keys are secret-manager references (`secret_ref`).
Invitation tokens are stored hashed.

## D-008 Media proof of concept before UI
Per §14, Gate I (media engine) must work before dashboard work expands.
