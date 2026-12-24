# Camera feeds: municipal and public cameras as visual material

CLUB66-SPEC-GEO-VISUAL-2026 V0.2 (13 Dec). The Director approved Phase 1 (recorded clips) and Phase 3 (near-live
refresh) for development on 24 Dec. This is development work only:
- no source is admitted;
- no real camera was contacted (everything ran against fixture cameras on loopback);
- nothing is deployed.

Engineering: Adrian Laurent.

## Status

| Part | State | Shown by |
|---|---|---|
| Phase 1: HLS clip capture, held stills, operator files and time-lapses, through the checked fetch | Built | `tools/camera_check.py` (30 of 30) |
| Path pinning for shared hosts (TfL's media on a cloud storage host) | Built | `tests/test_cameras.py`; the check's off-path refusal |
| Capture time, camera ID, territory, freshness and how the time is known, in every entry | Built | check |
| Picture checks: black, flat, operator placeholder, frozen stream or still, stale, future-dated, out of service | Built | check; unit tests |
| Phase 3: near-live refresh worker (schedule, backoff, retention, byte budget, resource limits) | Built | check; soak (below) |
| One near-live picture per camera: approving a capture retires the older ones in the same write | Built | unit test; check |
| Freshness ceiling enforced on air (off at once when it passes) | Built | check |
| Camera switch (kill switch) in Master Control: off takes camera pictures off air at once and stops fetching | Built | check |
| On-air credit for camera pictures (place, operator, when filmed), top left | Built, design review needed (spec D4) | check (contrast in every look) |
| CLUB66's own time-lapse from one camera's stills (only where the grant allows it) | Built | check |
| Any real source admitted | **No.** Rights evidence first, then the Director's admission | the register below |

## How it works

**Adapters.** Each one is set in `sources.json` under "adapter". Every request goes through `acquire.fetch`:
- HTTPS only, to approved hosts, checked on every redirect;
- private and metadata addresses refused;
- byte and time limits.

| Adapter | What it captures |
|---|---|
| `hls_clip` | 15-30 s from a live stream's edge, taken segment by segment through the checked fetch. The longest unbroken run is kept, and the concat demuxer re-times each segment (an encoder restart cannot break a clip). The best rendition at or under 1080p and 8 Mb/s is chosen. Encrypted streams, byte-range segments and segments over 20 s are refused. |
| `camera_still` | A still, held on screen for 4-20 s. Time comes from Last-Modified. Stale, future-dated, unchanged, placeholder, black and flat stills are refused. |
| `camera_file` | A file the operator publishes: a short clip (TfL JamCam) or the operator's own time-lapse (HPWREN, USGS), with its window. |
| `still_sequence` | CLUB66's own time-lapse, built by the near-live worker from one camera's stills over a window. A sparse window slides on, never fails. |

**The grant says what may be done** (`grant.transform`). The default is nothing:

| Transform | Allows |
|---|---|
| `record` | Keep and show the operator's footage |
| `still_hold` | Show a held still |
| `timelapse` | Make a time-lapse from the camera's stills |
| `process` | Artistic processing; recorded as `rights.process` for the booth |

`credit_required` defaults to true for cameras. `max_age_s` is the freshness ceiling (default 30 min).

**Every capture says where and when.** The entry's `camera` block records:
- source, camera ID, place, territory and time zone;
- the operator and its credit;
- media (clip, still or time-lapse) and freshness (recorded or near-live);
- the capture window, and how its time is known: the stream's own clock, Last-Modified, or our fetch time (then marked approximate).

The provenance also keeps the capture facts: segments, bytes and the playlist.

**Nothing from a camera is approved unseen.**
- Standing approvals never apply to camera sources.
- Master Control shows a six-frame contact sheet of the whole capture, with where and when it was filmed.
- The staff portal's review page shows one still, so camera captures are left off it, and a portal approval of a camera capture is refused.

**On air (engine, `visuals.py` and `playout.py`).** A camera capture is eligible only if:
- it is approved and passes the usual checks (rights, flashes, readiness);
- the camera switch is on;
- it is not superseded;
- its capture time is recorded;
- if near-live, it is still before its freshness ceiling;
- if the grant needs a credit, the credit can be shown.

So Clean picture takes a credited camera picture off air at once.

The credit layer ("camcap", top left):
- is drawn off the main loop ahead of time;
- is shown only with the picture it was drawn for;
- says exactly what the picture is: "Recorded 24 Dec, 14:05 PST", "Near-live · 6 min ago", "Still · …", or "Time-lapse · 24 Dec, 06:00–09:00 PST";
- is in the camera's own local time, with "about" when the time is our estimate.

It follows the on-air look (red and white included). A soft shadow follows the letters (no box: Director, 24 Dec). Over pure white it measured 4.3:1 for the place (needs 3) and 5.4:1 for the small line (needs 4.5). The red look's red place line measured 3.8:1.

**Near-live worker** (`python -m club66_engine.cameras live`). It runs items marked `near_live`:
- **Schedule:** each item refreshes at its `refresh_s`, at least 60 s apart (±10%), one capture at a time.
- **Backoff:** a failing camera backs off, doubling up to 30 min.
- **Retention:** it keeps the newest 3 captures per camera. It removes rejected, replaced and expired captures, and anything over its own byte budget (2 GB). It never removes the engine's current or next clip; if the engine cannot be reached, it never removes an approved capture.
- **Resources:** nice 10, one encoder thread, a 2 GB memory ceiling and a 512 MB largest-file ceiling. `infra/gcp/club66-cameras.service` adds a CPU quota of 50%, MemoryMax and idle I/O. The unit is not installed.
- **Switch:** it reads the camera switch before every round, and an unreadable switch means off.

## Proposed addition to the spec: time-lapse (for Marcus to fold into V0.3)

Several operators publish time-lapses. Time-lapse is a strong fit for music programming: hours of a city in seconds, at a steady pace.

- **Operator time-lapses:**
  - HPWREN publishes time-lapse MP4s per camera, every 3 hours for its pan/tilt/zoom cameras, built from its stills.
  - USGS Topanga publishes a 10 s time-lapse of 100 images, one every 15 min.
  - ALERTCalifornia's viewer plays back windows from 5 min to 12 h, with archive footage on request.

  These need only `record` (they are shown as published) and are labelled with their window.
- **CLUB66's own time-lapse** from a camera's stills (Caltrans stills update about every 2 minutes; Caltrans keeps no archive). This is an adaptation, so it needs the operator's explicit `timelapse` permission. It is labelled "Time-lapse" with its window and is never presented as near-live.
- **Flash check:** the same as for any clip. A time-lapse speeds up changes (clouds, headlights, the sun), so it is measured like everything else before review.

## Los Angeles candidates (research, 24 Dec)

`la-camera-candidates.json` lists 18 sources. Each one is pending with no items, so nothing in it can play.

Method: operators' public pages and terms only. No picture, stream or image was fetched or looked at, so a view marked unverified has not been seen.

**Two networks the spec already lists:**

| Source | Landmarks | Rights |
|---|---|---|
| Caltrans D7 | PCH at Malibu Pier and Topanga; the Vincent Thomas Bridge; downtown (I-110); the Hollywood Freeway at Hollywood Blvd, S of Mulholland and Barham | CWWP2 says only "There is no charge for the use of this data." That is a fee statement, not a broadcast or adaptation licence, so the spec's Caltrans hold stands. |
| ALERTCalifornia | Mt Lee above the Hollywood Sign, Hollywood Hills, Baldwin Hills, the Malibu and Santa Monica coast, Mt Wilson and the San Gabriels, Catalina | Open for **non-commercial** use with the credit "ALERTCalifornia \| UC San Diego"; data CC BY-NC-ND 4.0 (no adaptation). CLUB66 carries partner credits and sponsorship, so this probably needs UC San Diego's commercial licence. |

**New operators, all held (written permission needed):**

| Source | Route |
|---|---|
| City of Redondo Beach, King Harbor and bay sunsets | Municipal; the best one to ask |
| explore.org, Santa Monica Beach | Asks for written permission |
| Port of Los Angeles cameras | Run by EarthCam, which licenses footage and time-lapses; paid, and no spend is authorised |
| Pacific Park, Santa Monica Pier | Supplies its cameras to broadcasters |
| HDOnTap coast cameras | Has time-lapses; no viewer terms |
| Catalina | Coastal Camera Network; internal business use only |
| UCLA's Mt Wilson tower camera | Unreachable when checked |
| SkylineWebcams | Prohibits rebroadcast |
| FOX 11 | Prohibits broadcast |

**The Hollywood Sign:**
- **The only camera framed on it** (Hollywood Sign Trust) has been offline since the January 2025 fires.
- **Next best:** ALERTCalifornia's Mt Lee cameras (rotating, non-commercial) and Caltrans US-101 (607), (613) and (614). The Sign in frame is unverified for both.
- **Trademark:** the Hollywood Chamber of Commerce licenses commercial use of the Sign's likeness. Get its written position before the Sign airs on a sponsored programme.

## Decisions for the Director

1. Admission of any source, once Sophia records the rights evidence. Caltrans comes first: footage-specific reuse for recording, Twitch and Mixcloud, and the archive.
2. Whether CLUB66 counts as commercial for ALERTCalifornia's non-commercial terms. If it does, ask UC San Diego for a licence.
3. Whether to ask the City of Redondo Beach, explore.org and Pacific Park for permission. Outreach goes through Marcus.
4. The Hollywood Sign: ask the Chamber for its position before the Sign airs.
5. The caption's placement and look: design review (spec D4).
6. Near-live in production: a separate approval after the soak and Sophia's review.

## Evidence

- **`tools/camera_check.py`, 30 of 30:**
  - every listed failure refused for its own reason;
  - Phase 1 batch of 9 clips from a fresh library, none approved;
  - near-live schedule, backoff, frozen still, retention, replacement and switch;
  - the engine: credit on air; off at once for Clean picture, the switch and the freshness ceiling;
  - a flashing camera clip (red and blue emergency lights over most of the picture) never airs under the block policy;
  - caption contrast in every look.
- **`tests/test_cameras.py`:** 8 unit tests.
- **Engine suite:** 269 tests.
- **Soak:** see below.
