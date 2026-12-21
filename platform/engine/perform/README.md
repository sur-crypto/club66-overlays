# CLUB66 Analog 02

A local, silent visual instrument for [the Analog work order](../../docs/work-orders/wo-analog.md). This prototype has no links to programme control, stream credentials, audio, artist data, station schedules or broadcast destinations. PERFORM and MASTER are two views of a single private preview. MASTER is a look editor in this build. Actual Master Control remains unchanged.

## Build and play

From platform/engine/perform use Python 3.12 with NumPy and Pillow to bundle the existing dusk generator, presets, GLSL and UI into one HTML file.

    python3 build.py /tmp/CLUB66_Analog_02.html
    node --test test.cjs

Open the resulting local file in a WebGL browser. It starts paused on MONITOR. The built-in scene, slider values and screen remain local. Use only footage you may process. The image may contain intense colors and moving high-contrast patterns.

- Play the Dusk loop or choose a local video or image. Video is muted and scaled to fit. Press Play after selecting a clip. Space toggles playback when focus is outside buttons and inputs.
- 1 / 2 / 3 select MONITOR, TAPE and ACID. Drag anywhere on the image or grid to add bend horizontally and color vertically. Release to return. Focus the pad and use the arrow keys for momentary keyboard control.
- MASTER adds reflection, kaleidoscope geometry, grading, curve, mask and resolution. Curve affects MONITOR. Sides affects KALEIDO. Press PERFORM to return. View changes preserve settings.
- STORE A and B save session-only base values including geometry and grade. RECALL restores those values but leaves bypass and media alone. RESET loads the current look defaults. B toggles clean bypass. SAVE PNG exports the processed canvas without UI.
- Close the tab to discard the session. No account, remote services, third-party scripts or uploads. The file does not export video. Motion proof generation below uses a separate local test.

## Engineering and attribution

- MONITOR adapts Warp and aperture-grille Mask from the PUBLIC DOMAIN CRT STYLED SCAN-LINE SHADER by Timothy Lottes. [libretro source](https://github.com/libretro/glsl-shaders/blob/master/crt/shaders/crt-lottes.glsl), Git blob dc0647d62124721671df08d30300e9be34491982. The GPU port simplifies sampling and adds local highlight diffusion.
- Reused the CLUB66 [Smart VJ shader expressions](https://github.com/sur-crypto/club66-overlays/blob/847c73e38cf3d55400c78721df397a8693100a5a/platform/engine/club66_engine/vj_gl.py) for mirror, kaleidoscope and grade with a single-source texture and uniform parameters. No Smart VJ branch merge. A direct GStreamer integration requires engineering the history input and testing routing, resets and revocation.
- The original Python field displacement, TAPE and ACID palette inform the new shader. This is a creative simulation. No GLAZE files or third-party commercial plugin code. ntsc-rs remains a candidate for more accurate composite signal emulation. It was not integrated or benchmarked. No emulation parity claim.
- The shader retains one previous output texture for persistence. Bypass overwrites it. Discontinuities cancel its contribution. The CPU reference retains a pre-mix picture, so partial mixes differ. The browser source is drawn to a 2D canvas and uploaded each frame. There is no full-length clip buffer in the application. Actual media decoding depends on the browser.
- This iteration leaves station graphics, rights decisions, scheduler, audio FX and safety controls outside the lab. Never connect this file directly to an output. The private preview has no TAKE command or two-bus routing.

## Evidence and limitations

Five Node tests exercise bundled control logic and a simulated DOM/GL API. Eight previous Python tests pass. The isolated WebGL-compatible shader pair compiled, linked and rendered in a real Mesa EGL pbuffer. No browser or physical touchscreen run yet. Validate local HTML loading, supported media codecs, focus changes, interaction and PNG downloads on target devices. Do not infer flash safety or broadcast approval from these checks.

Run on Linux Mesa with EGL and GLESv2. Do not use python -O because assertions are part of the checks. The optional motion test needs an empty output folder and roughly 365 MiB of space.

    LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py
    dest=$(mktemp -d)
    LIBGL_ALWAYS_SOFTWARE=1 python3 check_gl.py "$dest" --motion
    ffmpeg -f rawvideo -s 768x432 -pixel_format rgb24 -framerate 24 -i "$dest/motion.rgb" -c:v libx264 -pix_fmt yuv420p -crf 16 -movflags +faststart -an "$dest/analog.mp4"

First local measurement in milliseconds per shader draw, history copy and finish. Mesa 25.0.7 llvmpipe software rendering on a shared AMD EPYC 9V74 host. Static resident texture, 4 warmup frames then 20 timed frames per case. Browser decode, uploads, presentation, live engine and encoding excluded. The default preview resolution is 768 × 432.

| Picture | MONITOR median / p95 | TAPE median / p95 | ACID median / p95 |
| --- | --- | --- | --- |
| 768 × 432 | 14.55 / 26.72 | 5.82 / 7.86 | 5.38 / 15.00 |
| 1920 × 1080 | 33.46 / 44.43 | 49.84 / 96.56 | 29.08 / 62.33 |

Native 1080p30 still misses the 33.3 ms frame budget on this host. The separate CPU reference measurement used a different pipeline. Check GPU hardware, full processing latency, source authorization, flash safety, independent emergency controls and the work order's sustained rehearsal requirements before considering live use.
