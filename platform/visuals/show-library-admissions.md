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
