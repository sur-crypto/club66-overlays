# Show library admissions — visuals for 18 December (Sophia Weiss ruling, audit §22)

Offline clips only. Each is loaded with `platform/infra/gcp/load-loops.sh`, which re-runs server-side photosafe
(< 3 flashes/s) and records provenance. The unsoftened promo master (4.19 flashes/s) never goes in.

| Clip | Tool | Local photosafe | Where | Status |
|---|---|---|---|---|
| club-continues-softened-loop.mp4 | ffmpeg tmix (10 frames) | 1.5 | Drive CLUB66 | ADMIT |
| club-continues-textmode-loop.mp4 | textmode.js + filters (UrsaFont CC0) | 1.0 | Drive CLUB66 | ADMIT |
| club-continues-isf-fringe-loop.mp4 | ISF Chromatic Aberration | 1.29 | Drive CLUB66 | ADMIT |
| club-continues-isf-mirror-loop.mp4 | ISF Chromatic Aberration + Circular Feedback Mask | 1.21 | Drive CLUB66 | ADMIT |
| club-continues-isf-slide-loop.mp4 | ISF Channel Slide + Chromatic Aberration | 1.29 | Drive CLUB66 | ADMIT |
| club-continues-frei0r-vertigo-loop.mp4 | frei0r vertigo | 0.79 | Drive CLUB66 | ADMIT |
| club-continues-frei0r-baltan-loop.mp4 | frei0r baltan | 0.43 | Drive CLUB66 | ADMIT |
| fosfora-aurora / drift / cymatics / murmur / genesis / lumen | Fosfora 2.9.1 (crossfade loops) | 0.0–1.97 | Director's Mac `~/c66-visuals/fosfora/library` | ADMIT |
| fosfora-accretion / symbiosis | Fosfora 2.9.1 | accretion rendered black; symbiosis render corrupt | removed | NOT USED |
| Fosfora Astrolabe, Bezel, Fenestra, Reticle, Tessera (HUD) | Fosfora 2.9.1 | 0.12–0.50 | Director's Mac | HELD (Director may override) |
| club66-bumper-3-club66tv-big-type | reversed hierarchy: small mark, large CLUB66.TV (site title style) on #050505 | 0.12 | Drive CLUB66 | ADMIT (station mark only) |
| club66-bumper-3-club66tv (light alternative) | minimal, light theme (club66.tv light theme: black mark and type on #F4F4F4), no footage | 0.12 | Drive CLUB66 | ADMIT (station mark only) |
| projectM presets (10) | libprojectM 2.1 | 0.0–1.47 | engineering machine only | HOLD — DO NOT LOAD |
| ISF Bad TV, Broken LCD | — | — | — | HOLD — do not render or load |
| Chromatic Signal (engine input, not a clip) | engine | ≤ 0.03 | engine | needs an on-air load spell before use on 18 Dec |
| club66-study-pill-lanes-citrus (30 s) | CLUB66 studies, ISF (`visuals/studies`) | 1.5 (seam 0.96; master sha256 `4647f99ccf7f99ab…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1-fHI1E3WpP5hORqCbO3fkaB0G9veFR_Q/view) | HELD: moves on a 120 BPM beat; the Director wants gradual only (1 Jan 2027) |
| club66-study-liquid-pills-sunset-bloom (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 1.5 (seam 0.69; master sha256 `326e1f94d8ecb4c3…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1F26cL5E5p5Kb76i9CP3maGICrZgSdS08/view) | HELD: moves on a 120 BPM beat; the Director wants gradual only (1 Jan 2027) |
| club66-study-pill-grid-candy (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 0.71; master sha256 `6cdf81c6989ce0fa…`) | Drive studies folder, [master](https://drive.google.com/file/d/1SUmHLEiOzez1cJ73aF8wjBaaKRHUXGd1/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-halftone-drift-pacific-dusk (12 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 1.00; master sha256 `54efbdaf05068775…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1cBmEDyGxGk__E9qV3A6H284DX-K73Fys/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-bead-tide-citrus (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 1.00; master sha256 `505a3447305a1675…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1cuMI6XUoxD0qqc-ny2SgiSVgXFcC0Btl/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-halftone-tunnel-sunset-bloom (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 1.5 (seam 1.00; master sha256 `46098044d3e75aa4…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1ampFoccJ_ewN1BlcMOLDPSisGXs8CkdR/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-pill-tide-candy (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 1.00; master sha256 `5d043e75a0b6618c…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1L2-HDmh7Q3SvZ6S2Ikr3dSc5l62q7rbe/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-pill-helix-pacific-dusk (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 1.00; master sha256 `d88cb5ffcd1642ab…`) | Drive studies folder, [master](https://drive.google.com/file/d/1MwAUPrmYj6eX6GpL8YdXR5HTS90Wewrg/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-split-and-merge-sunset-bloom (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.0 (seam 0.99; master sha256 `f89eca39e713467d…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1oM-djausa5oxnlWAHxXzYJvDuAZxGAry/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-bubble-chain-pacific-dusk (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 1.0 (seam 1.00; master sha256 `4697b9362e535f63…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1fX7ucnxRKagre90kOU-8yLdxiEtwReOj/view) | PROPOSED: for Sophia, for the next show (gradual) |
| club66-study-jelly-pills-citrus (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 1.5 (seam 0.99; master sha256 `ce1cdb03e67e597c…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1kGix7wrUbO3Kbi93TOd0Ri9V9ywQpLzu/view) | HELD: moves on a 120 BPM beat; the Director wants gradual only (1 Jan 2027) |
| club66-study-morph-sheet-sunset-bloom (16 s) | CLUB66 studies, ISF (`visuals/studies`) | 0.5 (seam 1.00; master sha256 `7d37bc8fba69fd6d…`) | Drive studies folder, [review copy](https://drive.google.com/file/d/1O3G6WNzUV4kflUP_9I_CBxRVhQ5neS1z/view) | PROPOSED: for Sophia, for the next show (gradual) |

**The studies for the next show** (Director, 1 Jan 2027: "render the geometry loops in HD for next show"; after the
broadcast: "I like gradual", no beat-synced effects):
- **The renders:** the 1080p masters from 29 Dec are final. The renderer is deterministic, so a re-render reproduces
  them byte for byte.
  - Load package: Drive › Visual Library — CLUB66 Studies — REVIEW ONLY › Load package (parts, SHA256SUMS, LOAD.txt).
- **Proposed for the next show:** the nine that only flow.
  - Pill Grid, Halftone Drift, Bead Tide, Halftone Tunnel, Pill Tide, Pill Helix, Split and Merge, Bubble Chain and
    Morph Sheet.
  - Their shaders take a `bpm` input but never use it.
- **Held:** Pill Lanes, Liquid Pills and Jelly Pills. They pulse, shoot or snap on a 120 BPM beat.
- **After Sophia's review:** `load-loops.sh` from the load package, before the show, with the server in private mode.

Fosfora library files (Director's Mac, `~/c66-visuals/fosfora/library`, re-encoded at 4 Mb/s, photosafe re-run), SHA-256:
aurora 1c00a78c…d356d · cymatics 80243dbb…46b8cf · drift 0b2b0767…241613 · genesis 4eb44844…aafcf86 ·
lumen f273dad3…e85a33 · murmur 25282dfb…bcfa249

FRIDAY SESSIONS bumper withdrawn (Director, 11 Dec): station wording comes from the event record (TWO YEARS), never a baked-in series name.

## Envato stock loops (audit §44). All 8 licensed to "Club66 Two Year" (13 Dec)

**NOT USED: the Director dropped all Envato loops (13 Dec). Fallback: the public-domain California clips from batches 009 and 011.**

**Sophia, 13 Dec:** the 7 other than #5 are CONDITIONAL ADMIT. Before loading:
1. The Director's written confirmation that he is the authorized subscriber on the SG StarGreetz account, for CLUB66 use.
2. No item is marked "editorial use only".

These are for "Club66 Two Year" only; other shows need new licences.

The Envato Elements licence covers one project per item. The registered project must be the CLUB66 one ("Club66 Two Year").

- The licensee on every certificate is the Envato account, SG StarGreetz. Whether that is acceptable for CLUB66 is for the Director and Sophia.
- The licence holds only if the show is made while the subscription is active. Keep the subscription until after 18 Dec.
- Bought stock: never in the repo, never on Drive, never online except as part of the broadcast.

| # | Prepared loop | Envato item (title) | Licence code | Project | Date | Status |
|---|---|---|---|---|---|---|
| 1 | envato-palms-driving-loop | California Tropical Palm Trees Driving (item aef8bee4-ba4b-4e5a-8551-a9ca7fca4890, author mountairyfilms) | 84M7XZGUW6 | Club66 Two Year | 13 Dec 2026 | licensed |
| 2 | envato-la-night-highway-loop | LOS ANGELES California Night Highway View (item 2cbc86cd-8c94-4b4f-b798-4a50fbdb797d, author BlackBoxGuild) | 3TCEFLZDBQ | Club66 Two Year | 13 Dec 2026 | licensed |
| 3 | envato-night-in-la-loop | Night In Los Angeles (item f77e3853-aeae-4897-b86a-f1e35493a2a7, author CineGeek) | ZNEHVJ3MAL | Club66 Two Year | 13 Dec 2026 | licensed |
| 4 | envato-la-freeway-timelapse-loop | Los Angeles freeway traffic night time-lapse, clip A: 7.4 s, centre view, trees on both sides (file stamp 09:21) (two items, both by forrestbro: c2753a9c-af87-43f0-8e03-62ee97f71e72 (LCD2VWA6TZ) and 3e5162dd-affd-45bf-b1ad-2f491a4604fc (QULASV34DW); which ID is clip A or B is not yet confirmed (the same title, author, project and date, so both clips are covered)) | LCD2VWA6TZ / QULASV34DW | Club66 Two Year | 13 Dec 2026 | licensed; softened |
| 5 | envato-la-aerial-downtown-loop | Los Angeles Night Aerial Motion Downtown Los Angeles Lights Los Angeles at Night Panorama (item 1c145175-4d20-4ea9-8168-584bcce24903, author Tverdokhlib) | FHBEUM3ZCP | Club66 Two Year | 13 Dec 2026 | **DROPPED** (Sophia, 13 Dec): readable third-party bank trademark |
| 6 | envato-palm-springs-aerial-loop | Aerial of Palm Springs California (item ab5a88c0-cbd0-4848-b2b6-834dc5788480, author Hangtime-Media) | EBALHJ2FWG | Club66 Two Year | 13 Dec 2026 | licensed |
| 7 | envato-la-downtown-cinematic-loop | Cinematic Los Angeles Downtown Aerial at Night (item e81f7bc3-f557-422d-b7da-8a9bae1ffe50, author Strikernia) | DTGBU6M9PE | Club66 Two Year | 13 Dec 2026 | licensed |
| 8 | envato-la-freeway-timelapse-2-loop | Los Angeles freeway traffic night time-lapse, clip B: 10.5 s, right-hand side, wall on the right (file stamp 04:21) (two items, both by forrestbro: c2753a9c-af87-43f0-8e03-62ee97f71e72 (LCD2VWA6TZ) and 3e5162dd-affd-45bf-b1ad-2f491a4604fc (QULASV34DW); which ID is clip A or B is not yet confirmed (the same title, author, project and date, so both clips are covered)) | LCD2VWA6TZ / QULASV34DW | Club66 Two Year | 13 Dec 2026 | licensed; softened |


Not admissible: the earlier certificate for "Fountain At Night In Downtown Los Angeles 2" (code XJPWN7TVU8) is for project "pxc", not CLUB66, and covers a clip that is not in this set.

## Seamless club-continues re-renders: ADMIT (Sophia, 13 Dec, audit §44)

These replace their namesakes:

| Loop | SHA-256 |
|---|---|
| frei0r-vertigo | 9f8d0e2b…7970 |
| isf-fringe | 9925c584…6a78 |
| isf-mirror | 2bd7552f…f4c6 |
| isf-slide | a0594428…59e4 |
| textmode | 0e55b86d…b24e |

Load Tuesday with server photosafe.

## Public-domain California loops: CONDITIONAL ADMIT (Sophia, 13 Dec, audit §45)

Each loads with its `.provenance.json` (`load-loops.sh` 023e106), only after the server red-look contrast passes (white ≥ 4.5:1, red ≥ 3:1).

| Loop | Creator | SHA-256 |
|---|---|---|
| cal-joshua-clouds-loop | NPS / Kristi Rugg | f77fdd3d…30e8 |
| cal-hidden-valley-loop | NPS / Jesmira Bonoan | 1ec71176…0225 |
| cal-san-jacinto-loop | Chad Douglas / BLM California | eccac6d2…8fdc |
| cal-joshua-sky-loop | NPS / Hannah Schwalbe | 2768192f…aa1 |

All four are US public domain and show no on-screen credit. The Visual Booth uses them only with the Director's per-creator grant.

**CLUB66 studies (29 Dec): ready for Sophia's ruling.**

- **What the rows show:**
  - the measured flashes from the final renders;
  - the loop seam ratio;
  - the first 16 hex digits of each master's SHA-256 (the full sums are in the load package's `SHA256SUMS`);
  - a link to each Drive copy.
- **How to review:** play the Drive copies.
- **The load package:** the studies folder's "Load package" subfolder. It holds the masters byte for byte, in parts,
  with `LOAD.txt`.
- **Loading:** only after Sophia's ruling and Eron's written authorization naming the commit, with
  `load-loops.sh … club66-studies`. It re-measures each clip on the server.
