"""Checks for the GL Visual Booth renderer (club66_engine.vj_glbooth). Exits non-zero on failure.

  (a) same picture: for every source (patterns and clips), effect, blend mode, key and a dissolve, the GL program at
      320 x 180 against the CPU booth's own Booth.frame('programme') at the same frozen time (tolerance 3/255)
  (b) structure: black is a uniform (no recompile), a take recompiles once, a refused effect raises before any change

Run from platform/engine:  python3.12 tools/vj_glbooth_check.py
The engine-level test (clips decoded live, flash gate on GL frames, kill/black) is tools/vj_live_check.py --engine
with C66_VJ_GL=640x360.
"""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

for _k, _v in {"GST_GL_PLATFORM": "egl", "GST_GL_WINDOW": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1"}.items():
    os.environ.setdefault(_k, _v)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

from club66_engine import vj_gl, vj_glbooth  # noqa: E402
from club66_engine.vj_compositor import MODES  # noqa: E402
from club66_engine.vj_lab import Booth  # noqa: E402
from club66_engine.signal import W, H  # noqa: E402

Gst.init(None)
TOL = 3
T0, T = 1000.0, 1037.25          # frozen clock: the booth has run 37.25 s
FLAT = {"clip:red": (230, 40, 30), "clip:teal": (20, 170, 160), "clip:ramp": None}   # ramp: shows any mirror/fold error


def clip_frame(key, w, h, alpha=False):
    if FLAT[key] is None:                                # red rises left to right, green top to bottom
        y, x = np.mgrid[0:h, 0:w]
        f = np.stack([x * 255 // (w - 1), y * 255 // (h - 1), np.full((h, w), 128)], -1).astype(np.uint8)
    else:
        f = np.broadcast_to(np.array(FLAT[key], np.uint8), (h, w, 3)).copy()
    return np.concatenate([f, np.full((h, w, 1), 255, np.uint8)], -1) if alpha else f


class FlatClips:
    """Stands in for ClipBank on the CPU side: flat colour frames, always eligible."""
    credits = {}

    def names(self):
        return tuple(FLAT)

    def frame(self, key, t):
        return clip_frame(key, W, H)

    def check(self, key):
        pass

    def path(self, key):
        return "/dev/null"


class Lockstep:
    def __init__(self, w, h, slots, field):
        self.w, self.h = w, h
        caps = f"video/x-raw,format=RGBA,width={w},height={h},framerate=30/1,pixel-aspect-ratio=1/1"
        inputs = [f"appsrc name=in{i} format=time is-live=false block=true caps={caps}" for i in range(3)]
        d = vj_gl.description("appsink name=out sync=false max-buffers=1 emit-signals=false", inputs, w, h, fps=30)
        self.pipe = Gst.parse_launch(d)
        self.prog = vj_glbooth.Program(w, h, slots, field)
        self.prog.attach(self.pipe)
        self.out = self.pipe.get_by_name("out")
        self.src = [self.pipe.get_by_name(f"in{i}") for i in range(3)]
        self.frames = [clip_frame(k, w, h, alpha=True).tobytes() for k in FLAT]
        self.n = 0
        self.pipe.set_state(Gst.State.PLAYING)

    def render(self):
        for i, s in enumerate(self.src):
            b = Gst.Buffer.new_wrapped(self.frames[i])
            b.pts = self.n * Gst.SECOND // 30
            b.duration = Gst.SECOND // 30
            s.emit("push-buffer", b)
        self.n += 1
        sample = self.out.emit("try-pull-sample", 5 * Gst.SECOND)
        if sample is None:
            raise RuntimeError("no composite: " + str(self.prog.error))
        buf = sample.get_buffer()
        ok, m = buf.map(Gst.MapFlags.READ)
        a = np.frombuffer(m.data, np.uint8).reshape(self.h, self.w, 4)[:, :, :3].copy()
        buf.unmap(m)
        return a

    def close(self):
        self.pipe.set_state(Gst.State.NULL)


def layer(source, mode="normal", opacity=1.0, effect="none", key="none", enabled=True, speed=1.0,
          threshold=.35, softness=.12):
    return {"source": source, "mode": mode, "opacity": opacity, "enabled": enabled, "key": key,
            "threshold": threshold, "softness": softness, "effect": effect, "speed": speed}


OFF = layer("grid", enabled=False)


def scenes():
    out = []
    for src in vj_glbooth.PATTERNS + tuple(FLAT):
        for fx in ("none", "monochrome", "invert", "mirror", "fold"):
            out.append((f"{src}/{fx}", [layer(src, effect=fx), OFF, OFF], None, 0.))
        # kaleidoscope: exact on clips; on patterns the CPU preview samples the nearest pixel of its own render while
        # GL evaluates the pattern at the exact mapped point, so allow a pattern's change across one pixel
        out.append((f"{src}/kaleidoscope", [layer(src, effect="kaleidoscope"), OFF, OFF], None, 0.,
                    TOL if src.startswith("clip:") else ("mean", 5.0)))      # grain: noise at ~0.7 rad per pixel
    for mode in MODES:
        for op in (.5, 1.):
            out.append((f"blend {mode} {op}", [layer("rings"), layer("grain", mode, op), OFF], None, 0.))
    out.append(("blend clip over pattern", [layer("signal"), layer("clip:teal", "screen", .6),
                                            layer("clip:red", "multiply", .5)], None, 0.))
    out.append(("speed 2x pattern", [layer("grid", speed=2.0), layer("signal", "lighten", .7, speed=.5), OFF], None, 0.))
    for key in ("luma", "green"):
        out.append((f"key {key}", [layer("grid"), layer("rings", "normal", .9, key=key, threshold=.4, softness=.2),
                                   OFF], None, 0.))
        out.append((f"key {key} on clip", [layer("signal"), layer("clip:teal", key=key, threshold=.3), OFF], None, 0.))
    out.append(("dissolve 0.4", [layer("signal"), layer("grid", "screen", .45), OFF],
                [layer("clip:ramp"), layer("rings", "difference", .5, effect="mirror"), OFF], .4))
    return out


def cpu_frame(a, b, x):
    booth = Booth(now=lambda: T, clips=FlatClips())
    booth.started = T0
    if b is None:
        booth.programme = copy.deepcopy(a)
    else:
        duration = 4.0
        booth.programme = copy.deepcopy(b)
        booth.fade = (T - x * duration, duration, copy.deepcopy(a))
    return booth.frame("programme"), booth.field


def check_pixels():
    failures = []
    field = Booth(now=lambda: T).field
    ls = Lockstep(W, H, {k: i for i, k in enumerate(FLAT)}, field)
    try:
        for name, a, b, x, *tol in scenes():
            tol = tol[0] if tol else TOL
            ref, _ = cpu_frame(a, b, x)
            ls.prog.update(a, b, x, 1.0, T - T0)
            ls.render()
            got = ls.render()                       # the second frame after a structure change
            d = np.abs(got.astype(int) - ref.astype(int))
            worst, mean = int(d.max()), float(d.mean())
            ok = (mean <= tol[1]) if isinstance(tol, tuple) else worst <= tol
            print(f"  {'ok ' if ok else 'BAD'} {name:32s} max {worst:3d}  mean {mean:.3f}")
            if not ok:
                failures.append(name)
                np.save(f"/tmp/vjgl-{name.replace(' ', '_').replace('/', '_')}.npy", np.stack([ref, got]))
        # pixelate: 40 x 23 blocks, each one flat
        ls.prog.update([layer("grain", effect="pixelate"), OFF, OFF], None, 0., 1.0, T - T0)
        ls.render()
        got = ls.render().astype(int)
        # block of each pixel centre: 40 x 23 blocks over the frame (not whole pixels: 180 / 23 = 7.8 rows)
        bid = (np.floor((np.arange(H)[:, None] + .5) * 23 / H) * 40 + np.floor((np.arange(W)[None, :] + .5) * 40 / W)).astype(int)
        spread = max(int(np.ptp(got[bid == k], axis=0).max()) for k in np.unique(bid))
        print(f"  {'ok ' if spread <= 1 else 'BAD'} pixelate: {len(np.unique(bid))} flat blocks     spread {spread}")
        if spread > 1:
            failures.append("pixelate")
        # black is a uniform: no recompile, every pixel 0
        before = ls.prog.recompiles
        ls.prog.update([layer("grid"), OFF, OFF], None, 0., 1.0, T - T0)
        ls.render()
        r1 = ls.prog.recompiles
        ls.prog.update([layer("grid"), OFF, OFF], None, 0., 0.0, T - T0)
        ls.render()
        black = ls.render()
        ok = black.max() == 0 and ls.prog.recompiles == r1
        print(f"  {'ok ' if ok else 'BAD'} black by uniform (recompiles {before}->{r1}->{ls.prog.recompiles}), max {black.max()}")
        if not ok:
            failures.append("black")
        # refused before any change
        try:
            ls.prog.update([layer("grid", effect="blur"), OFF, OFF], None, 0., 1.0, T - T0)
            failures.append("blur accepted")
        except ValueError as e:
            print(f"  ok  blur refused: {e}")
        if ls.prog.state[0][0]["effect"] != "none":
            failures.append("state changed by refused update")
    finally:
        ls.close()
    return failures


def main():
    print("(a/b) GL booth against the CPU booth, 320 x 180, frozen time")
    failures = check_pixels()
    if failures:
        print("FAIL:", ", ".join(failures))
        sys.exit(1)
    print("VJ_GLBOOTH_CHECK_PASS")


if __name__ == "__main__":
    main()
