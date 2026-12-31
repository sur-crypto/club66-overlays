"""Film pass for the CLUB66 graphics sets. Reads shoot.cjs's stream, averages each frame's exposures (motion blur only
where something moves), then adds the film layer the reference's motion asks for:
- distortion in the frame translation, only while something moves: bands of rows (24-48 px) show the frame one or
  two frames back, so a moving edge breaks into offset slices, as the #024 draft's transitions do; at rest the frame
  is clean;
- the frame slips in the gate where the page asks (idents only, once): the previous frame shows above a frame line;
- gate weave, only while something moves: whole-frame, integer, re-rolled every half second, shifted with the edge
  pixels repeated (never wrapped round: that drew 1 px lines along the frame's edges);
- halation: red-orange, from bright edges into large coloured dark areas only (never into the ink: it read as dirty
  type);
- a fixed dither of half a code value, so the fog's gradients never band;
- grain: coarse, held two frames, lighter on light pages (it holds up at stream bitrates);
- a little falloff (3 % at the corners).
    node shoot.cjs '<query>' 8 30 12 | python3 film.py --out clip.mp4
    node shoot.cjs '<query>' 0.0334 30 1 2.0 | python3 film.py --png still.png
A frame whose page says film: false (the cards, which the engine composites live) passes through clean; --nofilm
forces that for measurements."""
import argparse, io, json, struct, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
a = argparse.ArgumentParser()
a.add_argument("--out"); a.add_argument("--png"); a.add_argument("--fps", type=int, default=30)
a.add_argument("--grain", type=float, default=2.6); a.add_argument("--halation", type=float, default=0.22)
a.add_argument("--kbps", type=int, default=0); a.add_argument("--nofilm", action="store_true")
a.add_argument("--crf", type=int, default=16)
a.add_argument("--lag", type=int, default=2, help="frames a moving band of rows may lag (0: off)")
a.add_argument("--weave", type=int, default=1, help="gate weave while something moves (0: off)")
a.add_argument("--station", action="store_true", help="station-screen encode: BT.709 converted and tagged (as build_station_refined.mjs), a keyframe every 2 s so a loop can be repeated by stream copy")
o = a.parse_args()
src = sys.stdin.buffer
u32 = lambda: struct.unpack("<I", src.read(4))[0]
H, W = 1080, 1920
yy, xx = np.mgrid[0:H, 0:W]; r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
falloff = (1 - 0.015 * r2)[..., None].astype(np.float32)
TINT = np.array([1.0, 0.45, 0.25], np.float32); LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)
enc = None
if o.out:
    v = ["-c:v", "libx264", "-preset", "slow", "-crf", str(o.crf)] if not o.kbps else ["-c:v", "libx264", "-preset", "slow", "-b:v", f"{o.kbps}k"]
    if o.station:
        v = ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709",
             "-color_trc", "bt709", "-color_range", "tv", *v, "-g", str(2 * o.fps), "-keyint_min", str(2 * o.fps), "-sc_threshold", "0"]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(o.fps), "-i", "-",
                            *v, "-pix_fmt", "yuv420p", "-movflags", "+faststart", o.out], stdin=subprocess.PIPE)
prev, i, weave, hist = None, 0, (0, 0), []
DITHER = ((np.random.default_rng(66).random((H, W)) - 0.5) / 255).astype(np.float32)[..., None]


def shifted(a, dy, dx):                         # whole-frame integer shift, the edge pixels repeated
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    return p[1 - dy:1 - dy + H, 1 - dx:1 - dx + W]
def opened(mask, r):                           # morphological opening (square): drops features under 2r+1 px wide
    e = mask.copy()
    for d in range(1, r + 1): e[:, d:] &= mask[:, :-d]; e[:, :-d] &= mask[:, d:]
    v = e.copy()
    for d in range(1, r + 1): v[d:] &= e[:-d]; v[:-d] &= e[d:]
    h = v.copy()
    for d in range(1, r + 1): h[:, d:] |= v[:, :-d]; h[:, :-d] |= v[:, d:]
    o = h.copy()
    for d in range(1, r + 1): o[d:] |= h[:-d]; o[:-d] |= h[d:]
    return o
blur = lambda img, r: np.asarray(Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255
while True:
    h = src.read(4)
    if len(h) < 4: break
    n = struct.unpack("<I", h)[0]; meta = json.loads(src.read(u32()) or b"{}")
    f = np.mean([np.asarray(Image.open(io.BytesIO(src.read(u32()))).convert("RGB"), np.float32) / 255 for _ in range(n)], axis=0)
    cur = f.copy()
    moving = bool(meta.get("moving"))
    if o.nofilm or meta.get("film") is False:
        out = (np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8); prev = cur
        if o.png: Image.fromarray(out).save(o.png); break
        enc.stdin.write(out.tobytes()); i += 1; continue
    if moving and o.lag and len(hist) >= 2:      # rows that are moving lag 0, 1 or 2 frames, band by band
        active = np.abs(f - hist[-1]).mean(axis=(1, 2)) > 0.002
        r2 = np.random.default_rng(5000 + i // 3)
        edges = np.cumsum(r2.integers(24, 49, 64)); edges = edges[edges < H]
        lag = r2.integers(0, o.lag + 1, len(edges) + 1)[np.searchsorted(edges, np.arange(H), side="right")]
        lag = np.where(active, lag, 0)
        g = f.copy()
        for k in range(1, o.lag + 1):
            g[lag == k] = hist[-k][lag == k]
        f = g
    hist = (hist + [cur])[-2:]
    s = int(meta.get("slip", 0))
    if s and prev is not None:                 # the slip: this frame drops by s; the frame above shows; a frame line between
        g = f.copy(); g[s:] = f[:-s]; top = s - 8
        g[:top] = prev[H - top:]; g[top:s] = 0.06; f = g
    rng = np.random.default_rng(1000 + i // 2)
    if not moving or not o.weave:
        weave = (0, 0)
    elif i % 15 == 0 or weave == (0, 0):
        weave = tuple(int(v) for v in rng.integers(-1, 2, 2))
    if weave != (0, 0):
        f = shifted(f, *weave)
    lum = f @ LUM
    bright = np.clip((lum - 0.72) / 0.28, 0, 1)
    paper = lum.mean() > 0.6
    ink = (f.max(axis=2) - f.min(axis=2)) < 0.06      # neutral: the ink, never haloed
    big_dark = opened((lum < 0.45) & ~ink, 6).astype(np.float32)
    halo = (np.clip(blur(bright, 8) - bright, 0, 1) * big_dark)[..., None] * TINT * o.halation * (0.5 if paper else 1.0)
    f = 1 - (1 - f) * (1 - halo)
    gs = o.grain / 255 * (0.5 if paper else 1.0)
    g = rng.normal(0, gs, (H // 3, W // 3)).astype(np.float32).repeat(3, 0).repeat(3, 1)
    f = (f + (g * (0.4 + 2.4 * lum * (1 - lum)))[..., None]) * falloff
    out = (np.clip(f + DITHER, 0, 1) * 255 + 0.5).astype(np.uint8)
    prev = cur
    if o.png: Image.fromarray(out).save(o.png); break
    enc.stdin.write(out.tobytes()); i += 1
if enc: enc.stdin.close(); enc.wait()
