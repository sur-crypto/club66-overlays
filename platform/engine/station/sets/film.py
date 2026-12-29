"""Film pass for the CLUB66 graphics sets. Reads shoot.cjs's stream, averages each frame's exposures (motion blur only
where something moves), then adds the film layer the reference's motion asks for:
- once a loop the frame slips in the gate: the previous frame shows above a dark frame line;
- gate weave: whole-frame, integer, held a few frames (never a sub-pixel seam between tabs);
- halation: red-orange, from edges only, on the dark side of a bright edge;
- grain: coarse, held two frames, lighter on light pages (it holds up at stream bitrates);
- a little falloff (3 % at the corners).
    node shoot.cjs '<query>' 8 30 12 | python3 film.py --out clip.mp4
    node shoot.cjs '<query>' 0.0334 30 1 2.0 | python3 film.py --png still.png"""
import argparse, io, json, struct, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
a = argparse.ArgumentParser()
a.add_argument("--out"); a.add_argument("--png"); a.add_argument("--fps", type=int, default=30)
a.add_argument("--grain", type=float, default=4.0); a.add_argument("--halation", type=float, default=0.35)
a.add_argument("--kbps", type=int, default=0)
o = a.parse_args()
src = sys.stdin.buffer
u32 = lambda: struct.unpack("<I", src.read(4))[0]
H, W = 1080, 1920
yy, xx = np.mgrid[0:H, 0:W]; r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
falloff = (1 - 0.015 * r2)[..., None].astype(np.float32)
TINT = np.array([1.0, 0.45, 0.25], np.float32); LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)
enc = None
if o.out:
    v = ["-c:v", "libx264", "-preset", "slow", "-crf", "16"] if not o.kbps else ["-c:v", "libx264", "-preset", "slow", "-b:v", f"{o.kbps}k"]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(o.fps), "-i", "-",
                            *v, "-pix_fmt", "yuv420p", "-movflags", "+faststart", o.out], stdin=subprocess.PIPE)
prev, i, weave = None, 0, (0, 0)
blur = lambda img, r: np.asarray(Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255
while True:
    h = src.read(4)
    if len(h) < 4: break
    n = struct.unpack("<I", h)[0]; meta = json.loads(src.read(u32()) or b"{}")
    f = np.mean([np.asarray(Image.open(io.BytesIO(src.read(u32()))).convert("RGB"), np.float32) / 255 for _ in range(n)], axis=0)
    cur = f.copy()
    s = int(meta.get("slip", 0))
    if s and prev is not None:                 # the slip: this frame drops by s; the frame above shows; a frame line between
        g = f.copy(); g[s:] = f[:-s]; top = s - 12
        g[:top] = prev[H - top:]; g[top:s] = 0.05; f = g
    rng = np.random.default_rng(1000 + i // 2)
    if i % 3 == 0: weave = tuple(int(v) for v in rng.integers(-1, 2, 2))
    f = np.roll(f, weave, axis=(0, 1))
    lum = f @ LUM
    bright = np.clip((lum - 0.72) / 0.28, 0, 1)
    halo = np.clip(blur(bright, 8) - bright, 0, 1)[..., None] * TINT * o.halation
    f = 1 - (1 - f) * (1 - halo)
    gs = o.grain / 255 * (0.5 if lum.mean() > 0.6 else 1.0)
    g = rng.normal(0, gs, (H // 3, W // 3)).astype(np.float32).repeat(3, 0).repeat(3, 1)
    f = (f + (g * (0.4 + 2.4 * lum * (1 - lum)))[..., None]) * falloff
    out = (np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8)
    prev = cur
    if o.png: Image.fromarray(out).save(o.png); break
    enc.stdin.write(out.tobytes()); i += 1
if enc: enc.stdin.close(); enc.wait()
