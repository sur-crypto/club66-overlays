# Smart VJ Visual Booth — staging handoff (7 December 2026)

Addendum: [Smart VJ & Live Visual Compositor V1](https://docs.google.com/document/d/1XkbWSM70B-UE3yuP_Flw1FCdMKRJX2g4PSPt0b0caFo/edit).

## Scope and startup

Branch feature/smart-vj-booth is based on Adrian Laurent's 6309a155 engine commit, not main. Opt-in hooks in playout.py and console.html; no changes to state.py, deployment scripts, production library, destinations or safety delay.

From platform/engine on Ubuntu with python3-numpy and python3-pil (already engine dependencies):

    /usr/bin/python3 -m club66_engine.vj_lab --port 8791

Open http://127.0.0.1:8791 locally. For a remote *staging* machine use an authenticated SSH tunnel, not a public port. The lab intentionally accepts localhost only and requires matching origin for commands. It is not an authenticated multi-user production interface. Do not expose externally. No stream keys, no remote media or local path inputs, no actual broadcast output.

    PYTHONPATH=. /usr/bin/python3 tools/vj_compositor_check.py

## Implemented

- Engine-independent NumPy 13 blend modes: normal, add, subtract, reverse subtract, multiply, screen, difference, exclusion, overlay, soft/hard light, darken/lighten. Straight alpha, display-referred RGB, explicit clamps, three-layer bound, per-layer opacity/mask, luma/green key. Add/subtract are actual arithmetic.
- Local Visual Booth uses the same Python compositor, with moving Chromatic Signal, three synthetic geometric sources, and optional explicitly selected approved local video clips; per-layer blend, opacity, enable, key, effect and speed. Six effect choices (including bypass), preview and separate LAB programme, manual BPM, taps, phase nudge/downbeat, beat/bar quantized cuts and 0–8 second dissolves, cancellation, in-memory scene save/recall, latched local black.
- Read-only PCM RMS and three relative frequency band features as integration primitive. Manual clock only, not automatic BPM/downbeat detection.
- Tests for reference arithmetic, alpha/mask, keys, parameter bounds, clock, band features, preview isolation, queued snapshot/cancel, local black and scene recall. Dedicated GitHub Actions workflow.

## Merge guidance for Adrian Laurent

Review this branch against the literal Git ref claude/club66-broadcast-platform-npwhhj. Merge the additive module and lab after review; no reason to merge into main or deploy the lab. Use the pure compositor interface as a reference, not a guarantee of 1080p30. The next implementation is the actual engine integration:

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

## Third increment — opt-in actual engine path and live tempo (7 December 2026)

This increment replaces the prior "no engine integration" limitation **for private recording-only staging**, not for public output. New modules vj_beat.py and vj_bridge.py are isolated; the only existing engine changes are opt-in hooks in playout.py and a conditional Master Control link in console.html. Default invocation is unchanged. The source is visual:booth, picture only, with creative composition before existing graphics/encoder. Actual programme audio is tapped after level normalization/fade, on a bounded leaky analysis branch; a separate thread analyses PCM and a separate renderer feeds appsrc. No changes to audio gain, routing, or destination settings by VJ commands. The staging flag explicitly refuses RTMP/network outputs, extra destinations and Artist Sync portal linkage.

Run on a private staging machine (not the show server):

    cd platform/engine
    export CLUB66_OPERATOR_TOKEN='<private test token>'
    /usr/bin/python3 -m club66_engine.playout --smart-vj --output /tmp/c66-vj-test.flv --state-dir '' --assets '' --file test=/path/to/authorized-test-audio.wav

Open the existing private Master Control at localhost:8700; use Visual Booth (or /visual-booth). Select test audio in Master Control. In the booth, candidate scene preview is independent from the committed composite; TAKE SCENE commits it and TAKE BOOTH PICTURE selects that picture on the real local engine. The right monitor is actual pre-delay programme preview. The operator token is required for booth changes and selection. Stop All Output remains in Master Control; Kill Booth Source uses the existing engine command, and reauthorization and explicit reset are required after kill. No public output is possible with the flag. Do not expose the loopback interface publicly.

Live tracker: causal repeated-onset intervals from 20 ms PCM blocks, estimated period and phase, confidence based on interval repeatability, monotonic mapping of GStreamer buffer running time. Silence, stale input, discontinuity and music source changes clear lock; queued auto takes cancel on lost confidence. Auto currently permits next-beat quantization only; downbeats, meter and phrases are not inferred. Manual BPM/tap and marked downbeat support bar-quantized transitions. Sparse/non-percussive music, complex syncopation, half/double-time and actual phase residual require review; confidence is heuristic. The auto estimator is not an autonomous scene director.

The production-path prototype uses synthetic sources only at 320x180 upscaled to the existing 1080p output. Real eligible local clips remain available in the isolated lab, not the engine bridge. Before any network output, integrate eligibility/credit intersection and bounded decoder for actual assets/guest VJ layers, actual composite/output flash analysis, output-alignment measurements, frame-rate and memory budgets, deterministic kill/dump/stop and restart evidence, real music corpus tempo/phase validation, manual visual-lock/scheduler precedence, audited scene revisions and browser/operator tests. No public release until independent review and director approval.

Tests: tools/vj_live_check.py checks deterministic tempo/phase, no-lock silence/tone, auto queue invalidation and manual fallback. --engine exercises the actual GStreamer file recording with generated pulse-track audio: authenticated routing, live BPM lock, quantized dissolve, audio continuity, kill and stop latches, and audio/video stream presence in the recorded file. Run in the dedicated CI engine-staging job. Initial increment 20/20 tests passed; second increment including FFmpeg and optional librosa passed run 47977990597. Third increment: see latest workflow status; do not claim success until logs confirm. All results are staging evidence only, not a broadcast-readiness claim.

## Independent review corrections — C1–C4

Corrective increment against reviewed head 705207d6. Render failures latch until explicit reset; GStreamer push results and a one-second renderer heartbeat are checked, and the booth-only source shares a lifecycle lock with the renderer. Automatic take validates before changing queue state and uses the exact estimated period. The staging UI exposes two-press reauthorization/reset, explicit safety latches, hidden-tab image backoff and a non-secure HTTP command-ID fallback. JPEG work is limited to one concurrent request with nonblocking acquisition of the scene lock. Tests cover rejected auto take, invalid quantization, render exception, non-OK flow, heartbeat, teardown, preview cap and engine reauthorization. C8 resolved-path check and C9 scope documentation also corrected; chroma-key calibration, C5 and remaining C6/C7 are not completed. These are proposed corrections, not independent acceptance. No change to default-off, private recording only, production BLOCK or December 18 stable path. Re-run current-head CI and default-off regression, then request independent delta review.


## Fourth increment — control revision, rhythm and local media

Evidence: staging and all six default-off regression jobs passed at 2173b1f65169702cd2f596d3dde154edbe537971 (47994917920, 47994957516). Browser-backed staging run 47996035431 passed committed monitor, two-press kill/allow/reset recovery, stale-edit reconciliation and audit. Run 47996646072 passed 18 live/control tests and recording smoke; 120.00 BPM fixture, actual audio selector change, 125.84 BPM reacquisition against 126 BPM reference. Generated compressed PCM at 100/120/126/135 BPM retained lock throughout the evaluated post-acquisition window, with worst p95 onset-anchor residual 6.85 ms; not real-music or presentation/output latency evidence. Key calibration run 47996786340 passed.

C5/C6: session/revision and bounded 256-request replay protection; server rejects stale writes, returns current truth, logs accepted/refused/replayed commands, and records accepted archive events when applicable. Third monitor shows committed composition independently of routed programme. C7: 10 ms PCM hops, causal trailing 40 ms low-band spectral flux, fading confidence, actual selector cutover generation and timestamp gate. Manual downbeat remains required for bars. C8: per-layer threshold/softness and round-trip scene tests.

Optional local recording-only clips now use a dedicated manifest containing exactly the explicitly selected IDs (maximum three, maximum 20 seconds per clip). Rights must explicitly include live, recording, composite and modify, recording destination, expiry, evidence, approval, technical checksum and photosensitivity flag. Artist-restricted clips and mandatory on-screen credit are refused in this increment; metadata-compatible credit must be documented. Source and manifest stat identities are pinned before verification/decoding; any change or expiry while a clip renders faults the booth, triggering safe-picture fallback without changing music. All selected credits accompany the recording as <output>.vj-credits.json; existing sidecar refuses overwrite. Active committed credits include outgoing dissolve layers. No separate archive when clips are used, no RTMP or portal, no actual review-library asset approved by code. Example (use only explicitly cleared local assets):

    /usr/bin/python3 -m club66_engine.playout --smart-vj --smart-vj-library /private/staging-clips.json --smart-vj-clip approved-id --output /tmp/c66-clips.flv --state-dir '' --assets ''

Latest integration test at f85c04a6218063418fe231ab536a1c69744a4275: run 47997175875; inspect result before claiming pass. Generated clip fixture only. No live/public activation. Remaining: independent review of delta, real-music phase and output delay validation, capacity/soak and output flash checks, dynamic live-layer decode and permissions, persistent scenes and comprehensive operator/guest controls. December 18 stays on stable path.

## MIDI controller (23 December 2026)

The Visual Booth takes a MIDI controller through Web MIDI, in Chrome or Edge. Safari has no Web MIDI.

- **Connect controller**, then **Learn**. Press a control on the page, then move a knob or press a pad. **Done** ends
  Learn; Esc also ends it.
- **Mappable:**
  - knobs and faders: layer opacity, speed, key threshold and key softness;
  - pads, which step through choices: layer on/off, source, blend and effect;
  - Tap, Downbeat, −10 ms and +10 ms;
  - Launch on and Transition (a knob chooses by range; a pad steps);
  - Take scene, Cancel, Saved scene and Recall.
- **Never mapped:** Send to programme, Cut to slate, Booth black, Kill, Allow and Reset, plus Smart VJ, Live auto tempo,
  Set BPM and Save. This follows the keyboard rule. A saved mapping that names any of them is dropped when the page
  loads: never listed, never acted on.
- **Learn holds nothing back:** Kill, Booth black and the rest work as usual while learning.
- **Pickup (soft takeover):** a knob changes a value only once it reaches it, so nothing jumps. After a recall or
  another operator's change, the knob has to pick the value up again: the side it is on is measured against the new
  value (26 Dec; before, the next message could count as a crossing and jump). A controller plugged in again starts
  afresh.
- **Pads wait for knobs:** a pad pressed right after a knob move first sends that move, waits for it to land (up to
  3 s), then acts. The status names it only once it has acted, or says why not (26 Dec; before, Take or Cancel within
  ~200 ms of a knob move was dropped while the status named it).
- **What a controller drives:** the same on-page controls a person uses, so revisions, refusals and disabled states
  work exactly as before. Edits go to the engine as one change per pause in movement.
- **Storage:** the mapping is kept in the browser (localStorage), per controller name.
- **Check:** `tools/vj_midi_check.cjs`, run by `vj_live_check.py --engine` with `C66_VJ_BROWSER_TEST=1`. It gives the
  real booth a stand-in controller.
- **Lights (24 Dec):** sent to the controller's own output, the one with the same name as its input. A pad mapped to
  a layer's on/off is lit while the layer is on, and follows changes made on the screen. Take scene and Cancel are lit
  while a take is queued. Only changes are sent, and lights never change anything in the booth.
- **OSC (24 Dec):** `tools/vj_osc_bridge.py` turns OSC into the booth's own guarded commands, for TouchOSC, Lemur,
  Open Stage Control or a VJ program that sends OSC. It runs on the operator's computer with
  `pip install python-osc==1.9.3`; the engine needs nothing new.
  - **Addresses:** the same controls MIDI may map (`/booth/layer/<n>/opacity`, `…/enabled`, `…/source`, `/booth/tap`,
    `/booth/take` and so on). Programme and safety addresses are refused and change nothing.
  - **Take:** a button (one value) takes on its press with `--take-beats` and `--take-fade` (default: the next beat,
    a cut); its release does nothing. Two values are explicit: `/booth/take <beats> <fade s>`. Before 26 Dec the
    release was sent as a second take, which turned a next-beat take into an instant cut.
  - **Fader moves are coalesced:** at most one edit every 50 ms, the last value winning. A failed edit keeps its
    values for the next. One request at a time; buttons at most 10 a second each.
  - **Bad values** (NaN, infinity, a word where a number belongs, an unreachable engine) are refused with a log line;
    the bridge keeps listening.
  - **Network:** it listens on this computer only, unless `--allow-network` with `--allow-from`: an IP address or a
    range (192.168.1.0/24). Names are refused at the start; refused senders are logged once a minute each. IPv6
    addresses work. OSC has no password, and UDP sender addresses can be forged on the same network: use it only on
    one you trust.
  - **Logged as OSC:** the engine's command log names the OSC bridge (and "console (MIDI)" for the page's MIDI), so
    an OSC take can be told from one made on the screen.
  - **The token** comes from the environment and is never printed.
  - **Check:** `tools/vj_osc_check.py`, run by `vj_live_check.py --engine` when `C66_VJ_BROWSER_TEST=1` is set and
    `C66_VJ_OSC_PYTHON` names a Python with python-osc; 13 of 13.
- **Not yet:**
  - a test with a physical controller (headless Chromium has no MIDI devices).

## Scene library (23 December 2026)

- **Where scenes live:** the engine keeps saved scenes across restarts in its state directory (`vj-scenes.json`,
  at most 24). The heading says "kept on this engine" or, with no state directory, "this session only".
- **Writing:** the file is written whole to a temporary file and then put in place, so a crash mid-write never
  leaves half a library.
- **Scenes the booth can't show now:** if a scene names a source or effect the booth doesn't offer now (a clip
  removed, or the GL booth's narrower effects), it stays on disk. The page lists it under the scene controls with the
  reason, and never offers it.
- **An unreadable file** is set aside as `vj-scenes.json.unreadable-<time>`. The booth starts empty and says so.
- **Delete scene** asks for a second press within 4 s. It changes no picture; Recall still only changes the preview.
- **Checks:**
  - `vj_live_check.py` SceneLibraryTests: kept across a restart; recall and delete; unavailable kept and not offered;
    unreadable file set aside; no state directory;
  - the page steps in `vj_midi_check.cjs`.

## Live layers: guests' pictures in the mix (25 December 2026)

The Smart VJ review's PB-3 gate: remote VJ inputs with a fail-closed composite permission, multi-layer credits and
playout logging. Built in development; production BLOCK unchanged.

- **The guest's own permission:**
  - asked on the guest's Live page in the portal ("Your picture in the mix", db/031), for live A/V sets and live VJs;
  - off unless they say yes, and they can change it during their set;
  - sent to the engine only while the guest's set runs: inside one of their planned slots (or their confirmed time
    before they are in the running order), or still seen on air past its end. Not their soundcheck or connection
    test, the two hours before, or the gap between two slots (desktop review, 26 Dec; before, it went with every
    grant window);
  - cleared by the database when the set's format changes or the booking leaves "confirmed" (waitlisted, released
    to review, withdrawn, declined).
- **The engine's rule, checked on every frame the booth draws, not only at a take** (`vj_live.py`). A live layer is
  drawn only while all of these hold, and is black otherwise:
  - the output runs and the input is not killed;
  - a guest is connected with a code allowed now;
  - that guest's permission is on the grant, and the portal has confirmed it within the last 30 s;
  - the input's picture is live by the engine's own rule.
- **Fail-closed:**
  - the permission is held in memory only, never in the saved grants, so after a restart, or with the portal
    silent, nobody is mixed;
  - a take that would mix a picture it may not is refused with the reason ("Live: Lumen: Lumen has not allowed
    mixing");
  - Smart VJ's automatic looks never pick a live picture.
- **Credits and logging:**
  - while the booth is on programme, the visuals credit names the guests whose pictures are in the mix;
  - the booth lists them with the clip credits;
  - every change of who is in the mix is logged and written to the archive (`smart_vj:live`).
- **Frames:** a probe on the pad where each input's pipeline already stamps its last frame copies a small,
  downscaled RGB picture, at most 15 times a second, and only while that guest may be mixed. A picture nobody
  allowed is never copied. The input's pipeline is otherwise unchanged.
  - Each frame is tied to the code of the guest who sent it, and is never used under another code.
  - Formats are read from GStreamer's own description of them: planes, subsampling and bit depth, in the stream's
    own colour range and matrix (BT.601, BT.709, BT.2020 and SMPTE 240M). Each of the 23 accepted formats is verified
    against a known colour. Any other format leaves the layer black, with the format named; so does an HDR picture
    (PQ or HLG), which the booth would otherwise show washed out.
  - **Each buffer's own layout:** plane offsets and strides come from the buffer's video meta when it has one. A
    decoder pads its frames (avdec_h264 aligns strides and adds rows); read with the caps' default layout, a
    1366 × 768 guest came out 95 % wrong (desktop review, 26 Dec, reproduced here in the engine's own input chain).
  - **A copy that fails** blacks that input's layer only, with the reason, until its next good frame.
  - **A queued take** whose live layer may no longer be mixed when it is due is cancelled, with the reason.
- **GL booth:** live inputs are mixed by the standard booth only. The GL booth's three slots are its clips, and its
  status says so.
- **Checks:**
  - `tests/test_vj_live.py`, 38 tests: the gate's rules (withdrawal, the 30 s lapse, the restart, the expired
    window, one guest per input); the engine's checks; the booth (refusal, credit, Smart VJ with saved scenes,
    frames tied to their sender, a queued take cancelled); the probe on a real pipeline in every accepted format;
    a padded H.264 decode at 1366 × 768 compared position by position with ffmpeg's picture; BT.2020 and HDR; a copy
    fault on one input only; logging when the booth is killed or faulted;
  - `tools/vj_live_layer_check.py`, end to end, ALL PASS twice. It runs a real engine, a real SRT guest and a
    stand-in portal. Without permission, the take is refused with the reason. Once allowed, the guest's picture is in
    the booth output (now judged within a few levels of the magenta sent: the old, loose test would have passed the
    layout fault), the guest is credited on air, and the guest is named in the mix. A withdrawal takes the picture
    out of the mix and the credit in 0.8 s. Kill blacks it at once. Exactly four logged changes; the layer never
    flaps.
- **Found while building:** a 1 s freshness limit made a still picture flap in and out of the mix, because SRT
  delivers small frames in bunches. The booth now uses the engine's own rule (2 s plus the input's allowance).
- **Independent review, 25 Dec:** 3 important and 4 minor findings on the engine side, each confirmed and fixed.
  - **A second channel reader cut the programme short.** The first design read each input's channel a second time.
    Intervideo readers share one timeout count, so the programme held a live input's last frame for ~0.7 s instead
    of ~1.0 s (measured both ways). That was probably also behind the flapping blamed on SRT. Frames now come from
    the probe.
  - **The permission followed the newest connection.** A second allowed code on an input took over its identity:
    credit, permission and card. There is now one guest per input: a different code is refused while the connected
    one is still sending (sent anything within 5 s), and frames are tied to their sender's code.
  - **Smart VJ took saved scenes as they were.** With two or more saved scenes, it could take one with a live layer
    without the take's check. Those scenes are now never in its looks, and its plan refuses them as well.
  - **Smaller fixes:**
    - a musician's own camera in the mix is not credited back to them as visuals;
    - an unnamed input is never credited by its port;
    - who is in the mix is checked on every pass of the loop, so a Kill or a fault is logged too;
    - the tests now cover all of the above.
- **Desktop review, 26 Dec** (a session on Eron's Mac, `docs/release/desktop-review-findings.md` on
  `claude/review-desktop-20261226`): 5 important and 18 minor findings. Each was checked in the code here; the
  layout fault was reproduced before it was fixed.
  - **Fixed:** the padded-frame layout; the permission only during the set; MIDI pads after knob moves; pickup after a
    recall; the OSC take release; per-input copy faults; queued takes cancelled; BT.2020 and HDR; MIDI reconnect and
    forbidden stored mappings; a disabled Speed's held value; OSC address rules, errors, retries and rate; the OSC
    check's README condition; Master Control's Safari dropdowns and sliders, and its one-screen layout from 640 px
    high (Safari on a 1280 × 800 laptop leaves about 690 to 720).
  - **Found on the way:** Master Control's preview read "Next N…" at 1280 to 1440, and its transition buttons wrapped
    their words; both fixed.
  - **Not changed:** the cards' capitals ("SMPL." for smpl.): closed by the Director, 27 Dec. Artists are new every
    show, so names stay in capitals as typed, with no per-artist list. Headings inside `<summary>` on the portal's Live
    page wait for a VoiceOver check (suspected, not seen).
- **Not yet:**
  - live layers in the GL booth;
  - the guest's picture at full resolution (the standard booth is 320 × 180);
  - a real guest and network;
  - Sophia's review.
