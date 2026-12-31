"""Encode shoot_overlay.cjs's stream as a transparent overlay: exposures averaged in premultiplied alpha (true motion
blur at a moving edge, no dark fringe), then VP9 with alpha (yuva420p), BT.709 converted and tagged, for the engine's
ident layer; or a PNG of one frame.
    node shoot_overlay.cjs '<query>' 8 30 8 | python3 overlay.py --out ident.webm
    node shoot_overlay.cjs '<query>' 0.0334 30 1 2.0 | python3 overlay.py --png still.png"""
import argparse, io, json, struct, subprocess, sys
import numpy as np
from PIL import Image
a = argparse.ArgumentParser(); a.add_argument("--out"); a.add_argument("--png"); a.add_argument("--fps", type=int, default=30)
o = a.parse_args()
src = sys.stdin.buffer
u32 = lambda: struct.unpack("<I", src.read(4))[0]
H, W = 1080, 1920
enc = None
if o.out:
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(o.fps), "-i", "-",
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "8M",
                            "-crf", "18", "-row-mt", "1", "-auto-alt-ref", "0", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", "-color_range", "tv", o.out], stdin=subprocess.PIPE)
while True:
    h = src.read(4)
    if len(h) < 4:
        break
    n = struct.unpack("<I", h)[0]; json.loads(src.read(u32()) or b"{}")
    acc = np.zeros((H, W, 3), np.float32); al = np.zeros((H, W, 1), np.float32)
    for _ in range(n):
        f = np.asarray(Image.open(io.BytesIO(src.read(u32()))).convert("RGBA"), np.float32) / 255
        acc += f[..., :3] * f[..., 3:]; al += f[..., 3:]
    acc /= n; al /= n
    rgb = np.where(al > 1e-4, acc / np.maximum(al, 1e-4), 0)
    out = (np.clip(np.concatenate([rgb, al], axis=2), 0, 1) * 255 + 0.5).astype(np.uint8)
    if o.png:
        Image.fromarray(out, "RGBA").save(o.png); break
    enc.stdin.write(out.tobytes())
if enc:
    enc.stdin.close(); enc.wait()
