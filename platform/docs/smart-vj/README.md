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
- Local Visual Booth uses the same Python compositor, with moving Chromatic Signal, three synthetic geometric sources, and optional explicitly selected approved local video clips; per-layer blend, opacity, enable, key, effect and speed. Six effect choices (including bypass), preview and separate LAB programme, manual BPM, taps, phase nudge/downbeat, beat/bar quantized cuts and 0–8 second dissolves, cancellation, in-memory scene save/recall, latched local black.
- Read-only PCM RMS and three relative frequency band features as integration primitive. Manual clock only, not automatic BPM/downbeat detection.
- Tests for reference arithmetic, alpha/mask, keys, parameter bounds, clock, band features, preview isolation, queued snapshot/cancel, local black and scene recall. Dedicated GitHub Actions workflow.

## Merge guidance for Claude

Review this branch against claude/club66-broadcast-platform-npwhhj. Merge the additive module and lab after review; no reason to merge into main or deploy the lab. Use the pure compositor interface as a reference, not a guarantee of 1080p30. The next implementation is the actual engine integration:

1. Implement an opt-in picture-only source (e.g. visual:booth) using the existing Source, appsrc and independent bus. Keep preview and committed programme separate; do not route station graphics into creative compositor. Design a bounded source sampler/decoder with per-layer timestamp, current/next pins, rights checks for all destinations and independent kill propagation. Avoid fetching /thumb JPEGs as real video. Benchmark native/GPU alternative versus NumPy; use measured limits.
2. Connect a read-only post-gain music tap on a leaky queue before A/V alignment. Implement confidence-aware onset/tempo/phase tracker, manual grid and loss fallback. Use GStreamer running time for frame-accurate visual takes, rather than the lab monotonic/request-driven tick. No audio stretching. Add smoothing and modulation mapping, actual crossfades, in/out loops and transform controls.
3. Move production scene state and command validation into the existing authenticated operator command model and audit. Implement persistent versioned scenes and actual visual-only lock/guest controls. Replace lab fixture sources with eligible library/media/live visual inputs. Keep the lab separate for deterministic testing. Preserve required credits, camera rules and recording eligibility.
4. Output-level flash and red-flash safety, composited-layer rights intersection, purge of retained FX and buffered frames on kill, independent Stop, bounded fallback, measured 1080p30/soak, full existing regression and browser tests before release.

## Limitations

Lab programme is only a local JPEG preview (320x180, polling), not encoded broadcast. Optional local library clips are supported; no live feeds or live auto beat tracking, no A/B continuous crossfader, no advanced transforms/feedback, no audio-reactive UI, no persistent scenes/MIDI/OSC, no output flash gate; no guest permissions, real safety delay or deployment integration. The local black button is not the broadcast emergency control. Automated tests alone do not establish visual safety, usability or performance of real engine. Keep existing December 18 path untouched; report staging tests and obtain independent review / director approval before activation.

## Open-source integration — second increment

- FFmpeg (already an installed engine dependency): local visual asset decode using existing Library eligibility, checksum and expiry checks at startup. Select up to three distinct clips of at most 20 seconds, at 320x180 RGB/15fps; bounded decoded memory (~156 MB maximum). No network URLs, no audio decoding from visual clips. Private lab only, not a live eligibility guarantee: review permissions to modify and mix, and refresh rights before production. Do not use review-only assets or the actual production host for experimental decoding.
- librosa 0.11.0: optional, isolated offline beat-map analysis for authorized local audio excerpts up to 180 seconds. Estimates tempo and beat timestamps, not confirmed downbeats, music structure or live beat phase. The system does not upload audio or alter it. The optional dependency is not installed into the engine environment.
- GStreamer SoundTouch bpmdetect is a candidate for live BPM telemetry; it reports tempo, not beat phase. Assess plugin availability and timestamped onset tracking on a separate leaky read-only audio branch; don't treat its BPM as a confirmed beat grid. Existing GStreamer engine is unchanged.

Example private lab with approved local clip IDs (replace examples with actual IDs from your staging library):

    cd platform/engine
    /usr/bin/python3 -m club66_engine.vj_lab --library /path/to/library.json --clip approved-id-1 --clip approved-id-2

Offline audio reference analysis (separate virtual environment):

    python3 -m venv /tmp/c66-beats
    /tmp/c66-beats/bin/pip install 'librosa==0.11.0'
    cd platform/engine
    /tmp/c66-beats/bin/python -m club66_engine.vj_media /path/to/authorized-reference.wav --seconds 180 > beat-map.json

The JSON is a suggested beat map for future timecode integration; currently use its estimated tempo with the existing manual BPM controls. No playback synchronization is implied. To test: PYTHONPATH=. /usr/bin/python3 tools/vj_media_check.py; optional C66_LIBROSA_TEST=1 with the isolated venv. Includes generated real video fixture, rights and checksum refusals, timed dissolve black/cancel behavior, and a known 120 BPM click fixture. The initial 20 compositor checks passed on run 47977461639; see the latest PR checks for the extension results.

Upstream documentation: https://www.ffmpeg.org/legal.html ; https://librosa.org/doc/0.11.0/generated/librosa.beat.beat_track.html ; https://gstreamer.freedesktop.org/documentation/soundtouch/bpmdetect.html . FFmpeg build license depends on enabled components, and optional library/dependency licenses should be reviewed before distribution. No third-party source code copied or bundled; no dependency added to production deployment.
