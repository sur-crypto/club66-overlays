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
| club66-bumper-1-friday-sessions | original ident (club66.tv type) over ISF mirror | 1.0 | Drive CLUB66 | ADMIT (built from admitted clips; Sophia to note) |
| club66-bumper-3-club66tv-big-type | reversed hierarchy: small mark, large CLUB66.TV (site title style) on #050505 | 0.12 | Drive CLUB66 | ADMIT (station mark only) |
| club66-bumper-3-club66tv (light alternative) | minimal, light theme (club66.tv light theme: black mark and type on #F4F4F4), no footage | 0.12 | Drive CLUB66 | ADMIT (station mark only) |
| projectM presets (10) | libprojectM 2.1 | 0.0–1.47 | engineering machine only | HOLD — DO NOT LOAD |
| ISF Bad TV, Broken LCD | — | — | — | HOLD — do not render or load |
| Chromatic Signal (engine input, not a clip) | engine | ≤ 0.03 | engine | needs an on-air load spell before use on 18 Dec |

Fosfora library files (Director's Mac, `~/c66-visuals/fosfora/library`, re-encoded at 4 Mb/s, photosafe re-run), SHA-256:
aurora 1c00a78c…d356d · cymatics 80243dbb…46b8cf · drift 0b2b0767…241613 · genesis 4eb44844…aafcf86 ·
lumen f273dad3…e85a33 · murmur 25282dfb…bcfa249
