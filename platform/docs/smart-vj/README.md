# Smart VJ Visual Booth — staging handoff (7 December 2026)

Addendum: [Smart VJ & Live Visual Compositor V1](https://docs.google.com/document/d/1XkbWSM70B-UE3yuP_Flw1FCdMKRJX2g4PSPt0b0caFo/edit).

## Scope and startup

Branch feature/smart-vj-booth is based on Claude's 6309a155 engine commit, not main. Additive files only; no change to playout.py, state.py, console.html, deployment scripts, production library, destinations or safety delay.

From platform/engine on Ubuntu with python3-numpy and python3-pil (already engine dependencies):

    /usr/bin/python3 -m club66_engine.vj_lab --port 8791

Open http://127.0.0.1:8791 locally. For a remote *staging* machine use an authenticated SSH tunnel, not a public port. The lab intentionally accepts localhost only and requires matching origin for commands. It is not an authenticated multi-user production interface. Do not expose externally. No stream keys, no remote media or local path inputs, no actual broadcast output.

    PYTHONPATH=. /usr/bin/python3 tools/vj_compositor_check.py

## Implemented

- Engine-independent NumPy 13 blend modes: normal, add, subtract, reverse subtract, multiply, screen, difference, exclusion, overlay, soft/hard light, darken/lighten. Straight alpha, display-referred RGB, explicit clamps, three-layer bound, per-layer opacity/mask, luma/green key. Add/subtract are actual arithmetic.
- Local Visual Booth uses the same Python compositor, with moving Chromatic Signal and three synthetic geometric sources; per-layer blend, opacity, enable, key, effect and speed. Six effect choices (including bypass), preview and separate LAB programme, manual BPM, taps, phase nudge/downbeat, beat/bar quantized takes, cancellation, in-memory scene save/recall, latched local black.
- Read-only PCM RMS and three relative frequency band features as integration primitive. Manual clock only, not automatic BPM/downbeat detection.
- Tests for reference arithmetic, alpha/mask, keys, parameter bounds, clock, band features, preview isolation, queued snapshot/cancel, local black and scene recall. Dedicated GitHub Actions workflow.

## Merge guidance for Claude

Review this branch against claude/club66-broadcast-platform-npwhhj. Merge the additive module and lab after review; no reason to merge into main or deploy the lab. Use the pure compositor interface as a reference, not a guarantee of 1080p30. The next implementation is the actual engine integration:

1. Implement an opt-in picture-only source (e.g. visual:booth) using the existing Source, appsrc and independent bus. Keep preview and committed programme separate; do not route station graphics into creative compositor. Design a bounded source sampler/decoder with per-layer timestamp, current/next pins, rights checks for all destinations and independent kill propagation. Avoid fetching /thumb JPEGs as real video. Benchmark native/GPU alternative versus NumPy; use measured limits.
2. Connect a read-only post-gain music tap on a leaky queue before A/V alignment. Implement confidence-aware onset/tempo/phase tracker, manual grid and loss fallback. Use GStreamer running time for frame-accurate visual takes, rather than the lab monotonic/request-driven tick. No audio stretching. Add smoothing and modulation mapping, actual crossfades, in/out loops and transform controls.
3. Move production scene state and command validation into the existing authenticated operator command model and audit. Implement persistent versioned scenes and actual visual-only lock/guest controls. Replace lab fixture sources with eligible library/media/live visual inputs. Keep the lab separate for deterministic testing. Preserve required credits, camera rules and recording eligibility.
4. Output-level flash and red-flash safety, composited-layer rights intersection, purge of retained FX and buffered frames on kill, independent Stop, bounded fallback, measured 1080p30/soak, full existing regression and browser tests before release.

## Limitations

Lab programme is only a local JPEG preview (320x180, polling), not encoded broadcast. No real media/live feeds or auto beat tracking, no A/B continuous crossfader, no advanced transforms/feedback, no audio-reactive UI, no persistent scenes/MIDI/OSC, no output flash gate; no guest permissions, real safety delay or deployment integration. The local black button is not the broadcast emergency control. Automated tests alone do not establish visual safety, usability or performance of real engine. Keep existing December 18 path untouched; report staging tests and obtain independent review / director approval before activation.
