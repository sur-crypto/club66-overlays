"""Chromatic Signal (visual:signal): flash safety and render cost under a worst-case programme, offline.

    python3 platform/engine/tools/chromatic_check.py /tmp/c66-chromatic

For each palette, at full intensity, drives the real renderer and envelope with a 128 BPM kick at -6 dBFS and a
6 s silence break, encodes 60 s at 720p and runs photosafe.analyse on it. PASS: flashes_per_s < 3 (the library's
limit) and p95 render time under 15 ms (half a 30 fps frame). Needs numpy and ffmpeg; no GStreamer, no engine.
"""
import subprocess, sys, time
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE))
from club66_engine.signal import Field, Envelope, W, H, FPS, PALETTES   # noqa: E402
from club66_engine.photosafe import analyse                              # noqa: E402

WORK = Path(sys.argv[1]).resolve()
WORK.mkdir(parents=True, exist_ok=True)
ok = True
for palette in [p for p in PALETTES]:
    out = WORK / f"{palette}.mp4"
    field, env = Field(palette=palette, intensity=1.0), Envelope()
    ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-vf", "scale=1280:720:flags=bicubic", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", "-crf", "18", str(out)], stdin=subprocess.PIPE)
    ms = []
    for n in range(FPS * 60):
        t = n / FPS
        level = None if 20 <= t < 26 else (-6.0 if (t * 128 / 60) % 1 < 0.15 else -30.0)
        e = env.update(level, 1 / FPS)
        a = time.perf_counter()
        frame = field.render(t, e)
        ms.append((time.perf_counter() - a) * 1000)
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    ms.sort()
    p95 = ms[int(0.95 * len(ms))]
    m = analyse(out)
    good = m["flashes_per_s"] < 3 and p95 < 15
    ok &= good
    print(f"{'PASS' if good else 'FAIL'} {palette}: {m['flashes_per_s']:.2f} flashes/s, peak {m['peak']:.2f}, "
          f"render p95 {p95:.1f} ms", flush=True)
print("RESULT", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
