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
| Crop: an operator's stamped emblem or caption strip taken off (stills, clips, time-lapses; the grant must allow "crop"; at least half of each dimension kept) | Built, 31 Dec | `tests/test_cameras.py` |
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

**Collections name cameras, not captures.** A near-live camera gets a new clip id at every refresh, so a curated
collection lists it as `camera:<source>/<camera id>` (for example `camera:cal-d07/D7-0123`). The engine plays that
camera's newest capture that may air now: approved, not replaced, and within its ceiling. If there is none (the
switch is off, or nothing is approved), the entry is skipped like a missing clip.

**Near-live worker** (`python -m club66_engine.cameras live`). It runs items marked `near_live`:
- **Schedule:** each item refreshes at its `refresh_s`, at least 60 s apart (±10%), one capture at a time.
- **Backoff:** a failing camera backs off, doubling up to 30 min.
- **Retention:** it keeps the newest 3 captures per camera. It removes rejected, replaced and expired captures, and anything over its own byte budget (2 GB). It never removes the engine's current or next clip; if the engine cannot be reached, it never removes an approved capture.
- **Resources:** nice 10, one encoder thread, a 2 GB memory ceiling and a 512 MB largest-file ceiling.
  `infra/gcp/club66-cameras.service` adds a CPU quota of 50%, MemoryMax and idle I/O. The unit is not installed.
- **Its own CPU ceiling:** a quarter of a core by default, averaged over 10 minutes (`--cpu-budget`). Over it, due
  cameras wait for the next round; nothing is dropped. The second soak found the worker without a ceiling at 0.96 of a
  core: five near-live cameras every minute, at about 11 s of CPU per 6 s capture.
- **What one capture costs, measured:**

  | Step | CPU before | CPU now |
  |---|---|---|
  | Re-encode | 6.4 s (veryfast) | 4.4 s (superfast; deblocking kept, unlike ultrafast) |
  | Contact sheet | 1.7 s (separate decode) | 0.2 s (from the same decode as the re-encode) |
  | Flash analysis (every frame, as the admission gate needs) | 2.1 s | 2.1 s |
  | Picture checks | 0.7 s | 0.7 s |
  | Total for a 6 s capture | about 11 s | about 7.8 s |
- **Switch:** it reads the camera switch before every round, and an unreadable switch means off.

## Independent review (24 Dec)

A fresh reviewer read the camera code against the spec's rules. It was given the code and the rules, not these
notes. It found 11 important problems and none critical. Each was checked in the code, then fixed:

| Finding | Fix |
|---|---|
| A malformed or zone-less time in a camera entry raised on the engine's main loop: the watchdog could stop, and while that clip was current Stop was not applied | Camera times are read safely and an unreadable one fails closed for that clip; caption work is guarded, so the programme is always updated |
| Relative playlist addresses resolved one folder too high (every Wowza-style Caltrans stream would have failed) | Every address resolved against the playlist's own address, by the standard rules; a fixture with relative names in a `.stream/` folder |
| A stream clock running ahead made "under a minute ago" for old pictures | A clock ahead by more than 2 min is not trusted (our fetch time, marked approximate); the ceiling never runs past fetch time plus the ceiling; operator files dated in the future are refused |
| An operator time-lapse could be labelled near-live | Near-live only for clips and stills |
| The label was required only when a credit was | Every camera picture needs its caption on screen |
| The caption changed with the engine's state, before the picture did (the player keeps the old clip until the new one's first frame) | The caption follows the clip actually on the picture; the player reports when it changes |
| Retention could delete the only approved picture, kept everything while the engine was unreachable, and decided outside the lock | The newest approved capture per camera is protected; when the engine cannot be asked, only what cannot be on air is removed; decided under the lock |
| One-off runs ignored the camera switch; a slow drip could hold a download open | One-off runs respect the switch; every camera download has a deadline, checks the switch between reads, and must be complete |
| An unexpected error could crash the refresh worker into a restart loop | Errors handled per camera; the next attempt is saved before each one |
| Approval was based on six frames, and only the first ~100 s of a long capture | The contact sheet covers the whole capture (12 frames past a minute). Approval needs the capture played to the end in Master Control, and carries its checksum. Approvals without it, and portal approvals, are refused under the lock |
| Approving a newer capture blanked the one on air | The replaced picture finishes its turn, then never airs again |

Smaller fixes:
- **The switch:** the engine and the worker now read it the same way, and Undo never turns camera feeds back on.
- **Addresses:** `;` and dot segments are refused; only global addresses are fetched.
- **Times and ids:** zone-less times fail closed; ISO times are compared as times; the clip's id is chosen under the lock.
- **Hand intake:** never takes a camera source.

## Proposed addition to the spec: time-lapse (for Marcus to fold into V0.3)

Several operators publish time-lapses. Time-lapse is a strong fit for music programming: hours of a city in seconds, at a steady pace.

- **Operator time-lapses:**
  - HPWREN publishes time-lapse MP4s per camera, every 3 hours for its pan/tilt/zoom cameras, built from its stills.
  - USGS Topanga publishes a 10 s time-lapse of 100 images, one every 15 min.
  - ALERTCalifornia's viewer plays back windows from 5 min to 12 h, with archive footage on request.

  These need only `record` (they are shown as published) and are labelled with their window.
- **CLUB66's own time-lapse** from a camera's stills (Caltrans stills update about every 2 minutes; Caltrans keeps no archive). This is an adaptation, so it needs the operator's explicit `timelapse` permission. It is labelled "Time-lapse" with its window and is never presented as near-live.
- **Flash check:** the same as for any clip. A time-lapse speeds up changes (clouds, headlights, the sun), so it is measured like everything else before review.

## Second independent review (24 Dec, this round's changes)

A fresh review of the commercial rule, the CPU ceiling, the faster encoding, the disk guard and the logo rule found
one important problem and several minor ones. Each was checked in the code and fixed:

| Finding | Fix |
|---|---|
| Under the CPU ceiling, cameras late in the list could be starved for good (fixed order, no turn-taking) | The most overdue camera goes first; a waiting camera records since when; the worker logs deferrals (test: five cameras, one capture per round, every camera gets its turn) |
| Low disk counted as a failure for every camera, with backoff up to 30 min | Low disk pauses the round; no camera is counted as failing |
| A contact-sheet temp file was left on the duplicate path and on errors | Temp files removed on every path |
| The sheet used the source's stated length; a wrong one would leave part of the capture unseen | The clip as made is measured; if it differs, the sheet is made again from it; a sheet needs a length |
| The logo came back under Up next's fade (about 0.3 s) | It returns after the fade; Master Control says "hidden while Up next shows" |
| The CPU window used wall time and started from zero after a restart | Monotonic time; the window is kept in state.json across restarts |
| Commercial use was checked only when fetching | Checked on air too (`rights.commercial`) |
| The thread limit applied to the decoder only | It now also limits each output's encoder and the filters |
| The reel tool cleared whatever folder it was given, and crashed on a failed render | It only clears a folder it made, and skips pairs that did not render |

The tests were tightened: the ceiling test asserts its own reason, the window survives a restart, and turns are fair.
Layer rules are tested for every layer: sponsor, next, camera credit, logo, safe slate and Stop.

## Raw versus processed, and flashes (spec §04)

`tools/camera_reel.py` treats stand-in camera pictures with the offline renderers already used for CLUB66 loops, and
measures each result with the admission gate (`photosafe.analyse`: general and saturated-red flashes, worst one-second
window, per grid cell). The stand-ins are synthetic, made by the tool: a night freeway, a day street, an hour of
sky, and emergency lights. Results, measurements and the frames are in `reel/` (`report.json`, `pairs.jpg`, `reel.mp4`).

| Treatment | Ordinary footage (worst flashes/s) | Emergency lights (5.5/s raw) |
|---|---|---|
| clean (Tier 2: display only) | 0.5 | 5.5 |
| light trails (lagfun) | 0.5 | **0.5**: smooths the flashing away |
| glow (frei0r) | 0.5 | 5.5 |
| time smear (frei0r baltan) | 0.5 | 4.5 |
| edges | 0.5 | 5.5 |
| mono threshold | 0.5 | **0.0** |
| feedback zoom (frei0r vertigo) | **15.0**: flashes on its own | 5.5 |

What this shows:
- **Feedback zoom is not for camera pictures.** It makes ordinary footage flash at 15 per second. The gate catches
  it: such a clip never airs under the block policy, and under warn it needs a person's approval with the warning.
- **Light trails and mono threshold calm a flashing picture.** Light trails take the emergency lights from 5.5 to
  0.5 per second, and mono threshold to 0.
- **Hard cuts are fine.** The reel (raw, then processed, for each of five pairs, cut every 4 s) measured 1.0 flash
  per second at worst, so the cuts between bright and dark pictures stay under the limit.
- **Processing needs the grant's "process" transform** (`rights.process` for the booth). Clean display stays the
  default.

## Los Angeles candidates (research, 24 Dec)

`la-camera-candidates.json` lists 21 sources (three added 31 Dec, below). Each one is pending with no items, so nothing in it can play.

Method: operators' public pages and terms only. No picture, stream or image was fetched or looked at, so a view marked unverified has not been seen.

**Two networks the spec already lists:**

| Source | Landmarks | Rights |
|---|---|---|
| Caltrans D7 | PCH at Malibu Pier and Topanga; the Vincent Thomas Bridge; downtown (I-110); the Hollywood Freeway at Hollywood Blvd, S of Mulholland and Barham | CWWP2 says only "There is no charge for the use of this data." That is a fee statement, not a broadcast or adaptation licence, so the spec's Caltrans hold stands. |
| ALERTCalifornia | Mt Lee above the Hollywood Sign, Hollywood Hills, Baldwin Hills, the Malibu and Santa Monica coast, Mt Wilson and the San Gabriels, Catalina | Open for **non-commercial** use only, with the credit "ALERTCalifornia \| UC San Diego"; data CC BY-NC-ND 4.0 (no adaptation). CLUB66 is treated as commercial (below), so it needs UC San Diego's commercial licence: held until then. |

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

## Sources that need no permission (research, 31 Dec)

Asked by the Director: "are there any we need no permission for". Method as before: operators' public pages and terms
only; no picture, stream or image was fetched or looked at.

**Yes: US Government cameras.** Works of the US Government have no copyright, so commercial use, our processing and
the archive need no one's permission, only the credit they ask for. Still checked camera by camera:
- a camera on a government site can belong to a partner;
- people in frame may have their own rights. USGS: "For commercial use of that multimedia, permission may be
  required."

| Source | Evidence | In Los Angeles |
|---|---|---|
| USGS | Its policy: "USGS-authored or produced data and information are considered to be in the U.S. Public Domain." Non-USGS material on its sites "is generally marked as being copyrighted". Credit: "U.S. Geological Survey". | **Topanga Creek at the PCH bridge, Malibu** (`CA-USGS-TOPANGA-HWY1`): marked "Public Domain"; a still every 15 minutes and its own 10 s time-lapse. The only one in LA County. Also Santa Ana River at Prado (Riverside County), under maintenance. |
| National Park Service | Its disclaimer: NPS material "is generally considered in the public domain". For commercial republishing, the notice must refer to the original US Government work ("No protection is claimed in original U.S. Government works"). The Arrowhead needs written permission. | **None clean.** The Channel Islands cameras are a partnership with explore.org, and their streams are explore.org's, which needs written permission (`CA-NPS-EXPLORE-CHANNEL-ISLANDS`, held). The air-quality cameras (19 parks, a still every 15 minutes) are outside LA; which California parks they cover is still to be read. |
| NOAA | Its photo library: public domain, "cannot be copyrighted". It warns that some material on NOAA sites belongs to others. | None found yet. |

**London: TfL JamCams.** These are licensed rather than public domain. TfL's open data licence is based on the Open
Government Licence v2.0, with TfL's amendments:
- **The grant:** worldwide, royalty-free and perpetual; commercial reuse is allowed.
- **The credit:** "Powered by TfL Open Data".
- **The conditions:** nothing may imply TfL's endorsement, personal data is excluded, and a breach ends the licence
  automatically.
- **Not yet confirmed:**
  - that JamCams are inside the licence: no JamCam-specific terms were found;
  - the exact wording, read first-hand: TfL's pages refuse automated reading, so a person reads them in a browser
    before Sophia records the source.
- **The cameras:** a 9 s clip and a still per camera, normally updated every five minutes (`camera_file`).

**What admission needs for these:** no outreach, only Sophia's record of the evidence and the Director's admission.
Topanga is the first.

**Topanga, looked at (31 Dec, the Director's request).**
- **It stopped on 6 Apr 2025.** The newest still is from 05:15 PDT that day. The archive holds a month of stills, one
  every 5 minutes, from 5 Mar to 6 Apr 2025, and a 20 s time-lapse of the last day.
- **The view:** the muddy creek bed from under the PCH bridge, with burned brush, a culvert and debris; infrared at
  night. No ocean and no landmark.
- **The finding:** rights-clean but not near-live (our checks would refuse it as stale). At most a processed
  time-lapse from the archive. Kept as tier 3.

## The no-permission families, looked at (31 Dec)

The Director: "check and show me all of them". Each family's current picture and its frame nearest local noon on
30 Dec were fetched for viewing only. Nothing is kept in the repository and nothing is admitted.

**National Park Service air-quality cameras (22 parks).**
- **The source:** NPS-run and public domain. A still every 15 minutes, with a searchable archive (nps.gov/airwebcams)
  and high-resolution stills.
- **Current:** 18 of 22 were within the hour. Point Reyes and Shenandoah lagged by days, and Dinosaur and Denali by
  hours.
- **The best views:** Grand Canyon, Big Bend, Theodore Roosevelt, Hawaii Volcanoes (the plume), the National Mall,
  the Great Smokies and, in California, Joshua Tree. Fog hid Yosemite, Sequoia and Point Reyes that day.
- **The finding:** the strongest family. Wide landscape stills suit holds and time-lapses; there is no live motion.

**The USGS volcano camera list (AshCam, 467 cameras; 158 on volcanoes, 126 current).**
- **Mixed operators.** The list gathers cameras from several owners:
  - the USGS observatories (Hawaii, Cascades, Yellowstone, Alaska);
  - FAA aviation weather cameras;
  - NPS cameras at Mount Rainier;
  - a WSDOT camera marked "© WSDOT";
  - ski-area cameras carrying their own logos (Mt. Hood, Mt. Bachelor).
- **What is clean:** only the observatories' own cameras. The Alaska Volcano Observatory is run with the University
  of Alaska Fairbanks and the State of Alaska, so its cameras are checked one by one. The FAA cameras are a federal
  source whose terms are not yet read.
- **The best material:** Kīlauea, with its summit plume, the caldera panorama and the F1 thermal camera, and
  Mauna Loa's summit. Stills every few minutes, with a month of archive.
- **Seen from Hawaii:** in daylight; at night only the thermal camera and a faint glow show.
- **The finding:** the second-strongest family, limited to the USGS observatories' own cameras.

**TfL JamCams (889 cameras, 807 available).**
- **The picture:**
  - each camera publishes a 9.8 s clip and a still at **352 x 288**, current within 1 to 18 minutes;
  - TfL's roundel and the camera's name are burned into every frame;
  - some show TfL's grey "in use keeping London moving" placeholder;
  - some stills arrive corrupted, with vertical stripes.
- **Rights:** logos are usually outside open government licences, and TfL's licence forbids implying endorsement, so
  the burned-in roundel needs TfL's text, or cropping, before air. Piccadilly Circus shows advertising screens:
  third-party brands next to our sponsors.
- **The picture size:** 352 x 288 is too small for full frame at 1080p. It works as a mosaic or as processed
  texture.
- **The finding:** good night-city motion; for mosaics, behind the logo question.

## Space (31 Dec)

The Director: "are there any space". Yes: the US agencies' space imagery is public domain. Looked at for viewing
only; nothing is kept or admitted.

| Source | What | Rights and credit | Notes |
|---|---|---|---|
| NOAA GOES-West and GOES-East | The whole Earth every 10 minutes. The **Pacific Southwest sector, with Los Angeles, every 5 minutes, at up to 2400 x 2400.** Daylight colour by day, city lights by night. 10 days online. | STAR's disclaimer: free to use "as they wish, as long as credit is given to the NOAA / NESDIS Center for Satellite Applications and Research". Not official NOAA products; no endorsement implied. | The NOAA emblem and a caption strip are burned in along the bottom edge: crop them. A 24 h time-lapse (one frame every 10 minutes) changed smoothly through dusk and dawn: largest brightness step 4.6 of 255. |
| NASA SDO (the Sun) | Several wavelengths every few minutes, 1024 px to 4096 px, and its own movies. | "Not copyrighted unless explicitly noted". Credit: "Courtesy of NASA/SDO and the AIA, EVE, and HMI science teams". | NASA's rules: no NASA insignia, and no implied endorsement. |
| NASA EPIC on DSCOVR (the whole Earth from a million miles) | About 10 pictures a day, 2048 px, published a day or two late. | "freely available for re-production or re-use, including commercial purposes". Credit: "NASA EPIC Team". | Not near-live: a daily Earth rotation, for time-lapse. |

**Not covered:**
- Japan's Himawari, and SOHO (run by ESA with NASA): other owners' terms.
- NASA's live ISS stream: identifiable astronauts may not appear in commercial use, under NASA's own rules. Not
  looked at.

**The finding:** the strongest Los Angeles material found so far is GOES-West's 5-minute view of the Southwest:
near-live, public domain, and city lights at night. Next, the Sun from SDO. Both fit Starting soon and Intermission
as well as the programme.

## No stills on air (1 Jan 2027)

The Director: "i don't want stills on air".
- **Air time:** a camera's held still is refused ("stills don't go on air"). A time-lapse made from stills moves, so
  it airs. The library's programme `"stills": "on"` is the only way back.
- **Fetching:** the refresh worker no longer fetches held stills while they are off.
- **GOES-West:** the near-live still (`NOAA-GOES-WEST-PSW`) is withdrawn. GOES-West airs as CLUB66's own 24 h
  time-lapse (`NOAA-GOES-WEST-PSW-TL`), which needs one approval a day. That settles the approval-cadence question
  below.

## GOES-West: ready to admit (31 Dec)

The Director, on GOES-West going on air: "do it".
- **Done:**
  - **The crop** is in the camera pipeline (`cameras.crop_for`). The grant must allow it, and at least half of each
    dimension is kept.
  - **Two entries** are in the register, `NOAA-GOES-WEST-PSW` (withdrawn 1 Jan 2027: no stills on air) and `NOAA-GOES-WEST-PSW-TL`:
    - the near-live still, every 5 minutes;
    - CLUB66's own 24 h time-lapse, a new one each day.
    - Both carry the crop (2400 x 1350, 16:9, the coast from Monterey to Baja) and the grant evidence. The host is
      pinned to the sector's path.
  - **Proved in a development copy** of the library, from NOAA itself:
    - a live capture (2400 x 2400, timed by Last-Modified) became a cropped 20 s hold, waiting for review;
    - 145 frames became a cropped 24 h time-lapse, 1.5 flashes/s, safe;
    - the credit reads "Southern California from space / NOAA/NESDIS STAR · Still · 15 min ago", and the time-lapse
      gives its window in PST.
- **Left:**
  1. Sophia records the evidence: `docs/remote-visuals/rights/NOAA-GOES-WEST.md` is ready for her, including one
     point about the credit (GeoColor's makers).
  2. Both entries are copied into `engine/assets/visuals/sources.json` as `approved_source`.
  3. Each capture is approved in Master Control after it has been played through, as for every camera picture.
- **Cost:** a still capture took 55.6 s of CPU at first, most of it encoding 600 identical frames at 2400 px. The
  hold is now encoded at 2 frames a second inside 1920 x 1080, and the library's normalise makes it 30 fps. That is
  13.6 s, about 0.05 of a core at one capture every 5 minutes. The clip that airs is the same: 1920 x 1080, 30 fps,
  20 s.
- **Decision for the Director: approval cadence.** Every camera capture needs a person to play it through in Master
  Control before it can air (independent review, 24 Dec). With a 30-minute freshness ceiling, the GOES still needs
  an approval at least every half hour during a show. Options:
  1. **As it stands:** an operator approves a fresh still now and then; it comes off on its own after 30 minutes.
  2. **A longer ceiling for this source** (`grant.max_age_s`, for example 60 minutes). The caption already says how
     old it is.
  3. **A standing approval for satellite sources only,** when every picture check passes. This is a change to the
     24 Dec rule and needs the Director and Sophia.
  4. **The daily time-lapse only:** one approval a day.
- Then on air: the refresh worker keeps the still fresh. The engine takes it off at its 30-minute ceiling, or
  when the camera switch is off.

## Decisions for the Director

**Decided, 24 Dec:** for rights, CLUB66 is treated as commercial, though it is not run as a business. This is the safe
reading, with sponsors and partner credits on air. So:
- **Code:** every camera grant must say commercial use is allowed (`grant.commercial: true`); unset means refused.
- **Held until licensed:** non-commercial sources, which means ALERTCalifornia (Mt Lee, Baldwin Hills, Catalina,
  Mt Wilson and the coast) and HPWREN.
- **The Hollywood Sign:** its image needs the Hollywood Chamber of Commerce's licence wherever the Sign is
  identifiable.
- **Usable on their terms:** USGS public-domain footage, and TfL and UK Open Government Licence footage, with
  credit.

**Open:**

0. **GOES-West:** admitted by the Director, 31 Dec ("do it"); Sophia's record of the evidence is the last step (above).
1. Admission of any other source, once Sophia records the rights evidence. USGS Topanga needs no permission (public domain, 31 Dec), but it stopped in April 2025 and shows a creek bed, so it is a weak first. Then Caltrans: footage-specific reuse for recording, Twitch and Mixcloud, and the archive, now including commercial use.
2. Whether to ask UC San Diego for a commercial licence (ALERTCalifornia), and HPWREN for permission.
3. Whether to ask the City of Redondo Beach, explore.org and Pacific Park for permission. Outreach goes through Marcus.
4. The Hollywood Sign: ask the Chamber for its position before the Sign airs.
5. The caption's placement and look: design review (spec D4).
6. Near-live in production: a separate approval after the soak and Sophia's review.

## Evidence

- **`tools/camera_check.py`, 39 of 39** after the review's fixes (30 of 30 before them):
  - every listed failure refused for its own reason;
  - Phase 1 batch of 9 clips from a fresh library, none approved;
  - near-live schedule, backoff, frozen still, retention, replacement and switch;
  - the engine: credit on air; off at once for Clean picture, the switch and the freshness ceiling;
  - a flashing camera clip (red and blue emergency lights over most of the picture) never airs under the block policy;
  - caption contrast in every look.
  - after the fixes, also: relative addresses in a `.stream/` folder; a stream clock an hour ahead; a time-lapse
    never near-live; approvals refused without the played checksum or from the portal; the switch stopping a
    capture under way and a one-off run; a replaced capture finishing its turn and never airing again;
  - and, in the programme picture itself, the caption's letters on the camera picture (all of them) and not over a
    CLUB66 loop (9%).
- **`tests/test_cameras.py`:** 18 unit tests.
- **Engine suite:** 280 tests.
- **`tools/camera_check.py`:** 40 of 40, now including a curated collection that names a camera.
- **Soak, 30 min, with the refresh worker beside the engine:** the programme at 29.8 fps or more throughout; the
  engine's CPU 1.31 cores during, 1.53 before (unchanged); near-live captures kept within retention (4). This
  measures the engine's process, not the worker's own CPU, which the systemd unit caps at 50% of a core. It ran on
  the code before the review's fixes.
