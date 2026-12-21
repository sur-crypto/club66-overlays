# CLUB66 · Analog video study 01

[Work order](wo-analog.md) · 21 December 2026 · Offline prototype · Release pending

The new files are isolated from the operating console, playout, audio, media library and network. The renderer is a visual reference. The seven parameters and momentary pad are Python control state. The demonstration animates those values on a clock. Interactive PERFORM and MASTER views remain to be built.

## Reproduce

Use Python 3.12 with NumPy and Pillow in a development environment. The existing production environment is unchanged. For the silent video, supply two readable local fonts and FFmpeg with libx264. Run in Bash from the repository root with a new output path.

```bash
cd platform/engine
export PYTHONPATH=.
python3 tools/analog_check.py -v
python3 tools/analog_check.py --bench

set -o pipefail
python3 tools/analog_demo.py \
    --bold /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf \
    --mono /usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf |
  ffmpeg -v error -n -f rawvideo -pix_fmt rgb24 -s 960x660 -framerate 24 -i - \
    -an -c:v libx264 -crf 16 -threads 3 -pix_fmt yuv420p -movflags +faststart \
    /tmp/club66-analog-study.mp4
```

The review copy uses Inter Bold and DejaVu Sans Mono. Its synthetic dusk scene runs continuously for 16 seconds at 24 fps. The 768 × 432 picture is scaled to 896 × 504 inside a 960 × 660 proof frame. Interface labels are outside the processor. The test includes saturated, moving, high-contrast bands. It has not been assessed for flash safety.

| Time | Inspect |
| --- | --- |
| 00–02 s | Clean signal and legible edges |
| 02–05 s | MONITOR mask, scanlines and highlight diffusion |
| 05–08 s | TAPE color lag, softness, drift and noise |
| 08–14 s | ACID phase palette and row offsets. The XY sweep starts at 9 s, peaks at 11 s and releases at 13 s. |
| 14–16 s | Direct bypass with the underlying clock still moving |

## Local verification

Eight offline unit tests passed. They cover distinct deterministic presets, individual controls, pad release and reset, invalid input, exact bypass, time and source discontinuities, simulated renderer failure and one-frame history. The video decoded successfully as 384 H.264 frames with no audio. No full engine regression, real media, physical operator interaction, portal, delay, broadcast or composed flash checks have been performed.

## Timing evidence

Single local run on a shared virtual x86-64 host reporting AMD EPYC 9V74, Python 3.12.16, NumPy 2.3.5 and Pillow 13.0.0. Three warmup frames followed by 30 timed calls per case using fixed seeded RGB input. Includes frame processing and output array allocation. Excludes decode, display, graphics and encoding.

```text
320x180 MONITOR  n=30 median 4.96 ms p95 9.18 ms
320x180 TAPE     n=30 median 5.80 ms p95 8.16 ms
320x180 ACID     n=30 median 5.56 ms p95 8.05 ms
768x432 MONITOR  n=30 median 27.16 ms p95 33.47 ms
768x432 TAPE     n=30 median 31.25 ms p95 39.00 ms
768x432 ACID     n=30 median 31.01 ms p95 40.31 ms
1920x1080 MONITOR  n=30 median 170.21 ms p95 218.16 ms
1920x1080 TAPE     n=30 median 216.48 ms p95 274.80 ms
1920x1080 ACID     n=30 median 200.67 ms p95 293.25 ms
```

**1080p30 remains blocked.** All three native 1080p medians exceed 33.3 ms. Even the middle resolution misses the budget at p95. Smooth playback of the encoded file says nothing about real-time capacity. Retain this CPU version for reference and compare an accelerated implementation on the intended hardware before connecting a private preview.

## Integration notes

- Create an Analog instance per preview. Feed monotonically increasing media timestamps in seconds. Use a distinct source ID for each eligible clip version and set cut=True on edits within a source. The processor clears history for source, preset or size changes, nonincreasing time and gaps over 125 ms.
- Keep Pad separate from the renderer. Move using normalized X and Y from the lower left, then call release on pointer-up, cancellation and focus loss. Reset recalls the preset's base controls. Keep bypass authoritative in the host. Clear pending frames when bypassing, stopping or revoking authorization, even if no more frames arrive.
- The caller must handle exceptions, cancel stale work and choose protected slate or eligible clean video. The prototype has no fallback router, rights decisions or permission to take a source. Do not import it into the live engine.
- Next review should decide how much distortion ACID should get at rest versus full pad travel. Test the design against a cleared moving night shot before adding new effects.
