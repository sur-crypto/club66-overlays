# Offline Fosfora loops

Fosfora 2.9.1 (MIT OR Apache-2.0, kevinraymond/fosfora) has a built-in loop exporter: `--render-loop <spec>` renders
beat-locked, seamless loops with no window, no audio device and no wall clock. Official release binaries only,
verified against the release SHA256SUMS (macOS universal dmg 4ea06523…106c, notarized, Developer ID 45PS9D6Z99;
Linux tarball 61ad6995…19b0). Runs on a workstation GPU (Metal on the Director's Mac).

    Fosfora.app/Contents/MacOS/Fosfora --render-loop specs/Astrolabe.loop.json --out Astrolabe.mp4
    # not phase-locked effects: add --crossfade-bars 1 --warmup-bars 2

Phase-locked (exact loops): Astrolabe, Bezel, Fenestra, Reticle, Tessera. `audio: synthetic` = a synthesized
120 BPM kick, so the clip is not tied to any recording. Output goes through `load-loops.sh` (photosafe). Engine unchanged.
