"""Film pass for the CLUB66 graphics sets: reads shoot.cjs's stream, averages each frame's sub-frames (a 180° shutter:
motion blur), then adds what the reference's motion carries as film: the frame slip on each move with the frame line
at the seam, warm halation where white meets colour, fine grain and a little falloff. Writes raw RGB (ffmpeg) or a PNG.
    node shoot.cjs '<query>' 8 30 3 | python3 film.py --sub 3 --out clip.mp4 [--grain 5] [--halation 0.12]
    node shoot.cjs '<query>' 0.0334 30 1 2.0 | python3 film.py --sub 1 --png still.png"""
import argparse, io, json, struct, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
a = argparse.ArgumentParser()
a.add_argument("--sub", type=int, default=1); a.add_argument("--out"); a.add_argument("--png")
a.add_argument("--grain", type=float, default=5.0); a.add_argument("--halation", type=float, default=0.12)
a.add_argument("--fps", type=int, default=30); a.add_argument("--kbps", type=int, default=0)
o = a.parse_args()
src = sys.stdin.buffer
def read():
    h = src.read(4)
    if len(h) < 4: return None
    meta = json.loads(src.read(struct.unpack("<I", h)[0]) or b"{}")
    n = struct.unpack("<I", src.read(4))[0]
    return meta, np.asarray(Image.open(io.BytesIO(src.read(n))).convert("RGB"), np.float32) / 255
H, W = 1080, 1920
yy, xx = np.mgrid[0:H, 0:W]; r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
vignette = (1 - 0.07 * r2)[..., None].astype(np.float32)
enc = None
if o.out:
    v = ["-c:v", "libx264", "-preset", "slow", "-crf", "16"] if not o.kbps else ["-c:v", "libx264", "-preset", "slow", "-b:v", f"{o.kbps}k"]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(o.fps), "-i", "-",
                            *v, "-pix_fmt", "yuv420p", "-movflags", "+faststart", o.out], stdin=subprocess.PIPE)
i = 0
while True:
    subs = [read() for _ in range(o.sub)]
    if subs[0] is None: break
    meta = subs[0][0]; f = np.mean([s[1] for s in subs], axis=0)
    slip = int(meta.get("slip", 0))
    if slip:                                   # the frame slips in the gate: the image moves down, the frame above shows, a frame line at the seam
        f = np.roll(f, slip, axis=0); f[max(0, slip - 5):slip] *= 0.08
    lum = f @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    hi = np.clip((lum - 0.72) / 0.28, 0, 1)[..., None] * f
    glow = np.asarray(Image.fromarray((hi * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(16)), np.float32) / 255
    f = 1 - (1 - f) * (1 - o.halation * glow * np.array([1.0, 0.86, 0.74], np.float32))   # screen, warm
    rng = np.random.default_rng(1000 + i)
    g = rng.normal(0, o.grain / 255, (H // 2, W // 2)).astype(np.float32).repeat(2, 0).repeat(2, 1)
    f = (f + (g * 4 * lum * (1 - lum) + g * 0.35)[..., None]) * vignette
    out = (np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8)
    if o.png: Image.fromarray(out).save(o.png); break
    enc.stdin.write(out.tobytes()); i += 1
if enc: enc.stdin.close(); enc.wait()
