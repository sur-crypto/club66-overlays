"""Checks for the GL Visual Booth compositor (club66_engine.vj_gl). Exits non-zero on failure.

  (a) pixel reference: flat-colour and gradient layers, every blend mode at opacity 0, .5, 1,
      against vj_compositor.blend/composite (tolerance 2/255); effects against a NumPy model
  (b) runtime changes of mode / opacity / effect / enable / crossfade while PLAYING must be
      in the first or second frame composited after the call, stay stable, with no bus errors
      and no pipeline restart; also reports when the change reaches the clock-synced sink
  (c) benchmark: three 20 s 1080p30 H.264 clips (ffmpeg testsrc2 / mandelbrot / life) decoded
      as looping engine Sources into intervideosink channels, composited for 30 s with three
      effects, published through the engine's own _sinks() tail (CPU convert/scale to the
      I420 1080p bus): GL at 1280x720 and 1920x1080, NumPy at 640x360, and decode only

Run from platform/engine:  python3.12 tools/vj_gl_check.py [--size 1280x720] [--skip-bench]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

for _k, _v in {"GST_GL_PLATFORM": "egl", "GST_GL_WINDOW": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1"}.items():
    os.environ.setdefault(_k, _v)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import gi  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from club66_engine import vj_gl  # noqa: E402
from club66_engine.vj_compositor import MODES, Layer, blend, composite  # noqa: E402

Gst.init(None)
TOL = 2          # 8-bit levels
OPACITIES = (0., .5, 1.)


# ----------------------------------------------------------------------------- harness
class Lockstep:
    """Non-live pipeline: push one RGBA frame per layer, pull exactly one composite."""

    def __init__(self, w, h):
        self.w, self.h, self.n = w, h, 0
        caps = f"video/x-raw,format=RGBA,width={w},height={h},framerate=30/1,pixel-aspect-ratio=1/1"
        inputs = [f"appsrc name=in{i} format=time is-live=false block=true caps={caps}" for i in range(3)]
        d = vj_gl.description("appsink name=out sync=false max-buffers=1 emit-signals=false", inputs,
                              w, h, w, h, out_format="RGBA")
        self.pipe = Gst.parse_launch(d)
        self.ctl = vj_gl.Controller(w, h)
        self.ctl.attach(self.pipe)
        self.out = self.pipe.get_by_name("out")
        self.src = [self.pipe.get_by_name(f"in{i}") for i in range(3)]
        self.pipe.set_state(Gst.State.PLAYING)

    def render(self, frames):
        for i in range(3):
            f = frames[i] if i < len(frames) and frames[i] is not None else np.zeros((self.h, self.w, 4), np.uint8)
            if f.shape[2] == 3:
                f = np.concatenate([f, np.full(f.shape[:2] + (1,), 255, np.uint8)], axis=2)
            b = Gst.Buffer.new_wrapped(np.ascontiguousarray(f).tobytes())
            b.pts = self.n * Gst.SECOND // 30
            b.duration = Gst.SECOND // 30
            if self.src[i].emit("push-buffer", b) != Gst.FlowReturn.OK:
                raise RuntimeError("push failed")
        self.n += 1
        s = self.out.emit("try-pull-sample", 10 * Gst.SECOND)
        if s is None:
            m = self.pipe.get_bus().pop_filtered(Gst.MessageType.ERROR)
            raise RuntimeError("no output" + (": " + m.parse_error()[0].message if m else ""))
        buf = s.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        a = np.frombuffer(info.data, np.uint8).reshape(self.h, self.w, 4)[:, :, :3].copy()
        buf.unmap(info)
        return a

    def close(self):
        for s in self.src:
            s.emit("end-of-stream")
        self.pipe.set_state(Gst.State.NULL)


def gradients(w, h):
    x = (np.arange(w) * 256 // w).astype(np.uint8)[None, :].repeat(h, 0)
    y = (np.arange(h) * 256 // h).astype(np.uint8)[:, None].repeat(w, 1)
    d = ((x.astype(np.int32) + y) // 2).astype(np.uint8)
    b = np.stack([x, y, d], -1)            # every (b, s) 8-bit pair appears in R and in G
    s = np.stack([y, 255 - x, x], -1)
    return b, s


FLATS = [((51, 153, 204), (178, 102, 77)), ((0, 0, 0), (255, 255, 255)), ((255, 255, 255), (128, 64, 191)),
         ((25, 230, 128), (204, 51, 140)), ((128, 127, 64), (127, 128, 192)), ((64, 63, 65), (200, 10, 128))]


def flat(w, h, c):
    return np.broadcast_to(np.array(c, np.uint8), (h, w, 3)).copy()


# --------------------------------------------------------------- NumPy model of the effects
def sample(img, u, v):
    """Bilinear sampling, GL clamp-to-edge, half-texel clamp as in the shader."""
    h, w = img.shape[:2]
    u = np.clip(u, .5 / w, 1 - .5 / w) * w - .5
    v = np.clip(v, .5 / h, 1 - .5 / h) * h - .5
    x0 = np.floor(u).astype(int); y0 = np.floor(v).astype(int)
    fx = (u - x0)[..., None]; fy = (v - y0)[..., None]
    x1 = np.minimum(x0 + 1, w - 1); y1 = np.minimum(y0 + 1, h - 1)
    x0 = np.maximum(x0, 0); y0 = np.maximum(y0, 0)
    a = img[y0, x0] * (1 - fx) + img[y0, x1] * fx
    b = img[y1, x0] * (1 - fx) + img[y1, x1] * fx
    return a * (1 - fy) + b * fy


def effect_model(img8, l):
    img = img8.astype(np.float64) / 255
    h, w = img.shape[:2]
    v, u = np.mgrid[0:h, 0:w].astype(np.float64)
    u = (u + .5) / w; v = (v + .5) / h
    fx = l["effect"]
    if fx == "pixelate":
        cu, cv = l["cell"] / w, l["cell"] / h
        c = sample(img, (np.floor(u / cu) + .5) * cu, (np.floor(v / cv) + .5) * cv)
    elif fx == "mirror":
        c = sample(img, 1 - u, v)
    elif fx == "kaleidoscope":
        aspect = w / h
        px, py = (u - .5) * aspect, v - .5
        wedge = 2 * np.pi / l["segments"]
        a = np.mod(np.arctan2(py, px), wedge)
        a = np.minimum(a, wedge - a)
        r = np.hypot(px, py)
        uu, vv = r * np.cos(a) / aspect + .5, r * np.sin(a) + .5
        uu = 1 - np.abs(1 - np.mod(uu, 2)); vv = 1 - np.abs(1 - np.mod(vv, 2))
        c = sample(img, uu, vv)
    else:
        c = img
    if fx == "grade":
        t = np.radians(l["hue"]); n = np.full(3, 1 / np.sqrt(3))
        c = c * np.cos(t) + np.cross(n, c) * np.sin(t) + n * (c @ n)[..., None] * (1 - np.cos(t))
        lum = c @ np.array([.2126, .7152, .0722])
        c = lum[..., None] + (c - lum[..., None]) * l["saturation"]
        c = np.clip((c + l["brightness"] - .5) * l["contrast"] + .5, 0, 1)
    elif fx == "monochrome":
        c = np.repeat((c @ np.array([.299, .587, .114]))[..., None], 3, -1)
    elif fx == "invert":
        c = 1 - c
    return c


def check_pixels(w, h):
    print(f"== (a) pixel reference at {w}x{h}, tolerance {TOL}/255")
    ls = Lockstep(w, h)
    ok = True
    report = {}
    try:
        cases = [("flat", flat(w, h, b), flat(w, h, s)) for b, s in FLATS] + [("gradient",) + gradients(w, h)]
        for mode in MODES:
            worst = {"flat": 0, "gradient": 0}
            for op in OPACITIES:
                ls.ctl.apply([{"enabled": True}, {"enabled": True, "mode": mode, "opacity": op}])
                for kind, b, s in cases:
                    got = ls.render([b, s])
                    ref = composite([Layer(b), Layer(s, mode, op)], (h, w))
                    # Same thing written with blend() directly, to tie the check to the spec.
                    bf, sf = b.astype(np.float32) / 255, s.astype(np.float32) / 255
                    ref2 = np.rint(np.clip(bf + np.float32(op) * (blend(bf, sf, mode) - bf), 0, 1) * 255)
                    assert np.abs(ref.astype(int) - ref2.astype(int)).max() <= 1
                    err = int(np.abs(got.astype(int) - ref.astype(int)).max())
                    worst[kind] = max(worst[kind], err)
            e = max(worst.values())
            report[mode] = e
            ok &= e <= TOL
            print(f"  {mode:17s} max err flat {worst['flat']}  gradient {worst['gradient']}  {'ok' if e <= TOL else 'FAIL'}")
        # Negative control: the harness must see a wrong mode (proves uniforms reach the shader).
        b, s = gradients(w, h)
        ls.ctl.apply([{"enabled": True}, {"enabled": True, "mode": "screen", "opacity": 1.}])
        e = int(np.abs(ls.render([b, s]).astype(int) - composite([Layer(b), Layer(s, "add")], (h, w)).astype(int)).max())
        ok &= e > TOL
        print(f"  negative control (screen rendered, add expected): max err {e}  {'ok (detected)' if e > TOL else 'FAIL (not detected)'}")
        # Three stacked layers, float between layers, and the A/B crossfader.
        b, s = gradients(w, h)
        t = np.ascontiguousarray(s[:, ::-1])
        stacks = [("normal", 1., "screen", .6, "multiply", .5), ("add", .7, "overlay", .5, "soft_light", 1.),
                  ("subtract", .4, "difference", .8, "lighten", .3)]
        for m0, o0, m1, o1, m2, o2 in stacks:
            ls.ctl.apply([{"enabled": True, "mode": m0, "opacity": o0}, {"enabled": True, "mode": m1, "opacity": o1},
                          {"enabled": True, "mode": m2, "opacity": o2}])
            got = ls.render([b, s, t])
            ref = composite([Layer(b, m0, o0), Layer(s, m1, o1), Layer(t, m2, o2)], (h, w))
            e = int(np.abs(got.astype(int) - ref.astype(int)).max()); ok &= e <= TOL
            print(f"  3-layer {m0}/{m1}/{m2}: max err {e}  {'ok' if e <= TOL else 'FAIL'}")
        for x in (0., .25, 1.):
            ls.ctl.apply([{"enabled": True}, {"enabled": True, "mode": "screen", "bus": "A"},
                          {"enabled": True, "mode": "multiply", "opacity": .8, "bus": "B"}], xfade=x)
            got = ls.render([b, s, t])
            # crossfade is computed in float inside the shader; model it in float too
            bf, sf, tf = (z.astype(np.float32) / 255 for z in (b, s, t))
            fa = blend(bf, sf, "screen")
            fb = bf + np.float32(.8) * (blend(bf, tf, "multiply") - bf)
            ref = np.rint(np.clip(fa + (fb - fa) * np.float32(x), 0, 1) * 255).astype(np.uint8)
            e = int(np.abs(got.astype(int) - ref.astype(int)).max()); ok &= e <= TOL
            print(f"  A/B crossfade {x}: max err {e}  {'ok' if e <= TOL else 'FAIL'}")
        # Effects (layer 0, normal, opacity 1) against the NumPy model of the shader.
        fxcases = [{"effect": "bypass"}, {"effect": "invert"}, {"effect": "monochrome"}, {"effect": "mirror"},
                   {"effect": "pixelate", "cell": 8.}, {"effect": "pixelate", "cell": 24.},
                   {"effect": "kaleidoscope", "segments": 6.}, {"effect": "kaleidoscope", "segments": 3.},
                   {"effect": "grade", "hue": 40., "saturation": 1.4, "brightness": .05, "contrast": 1.2},
                   {"effect": "grade", "hue": -120., "saturation": .3, "brightness": -.1, "contrast": .8}]
        for img_kind, img in (("gradient", b), ("flat", flat(w, h, (51, 153, 204)))):
            for c in fxcases:
                l = vj_gl.validate_layer(vj_gl.default_layer(), {"enabled": True, **c})
                ls.ctl.apply([l])
                got = ls.render([img])
                ref = np.rint(np.clip(effect_model(img, l), 0, 1) * 255).astype(int)
                diff = np.abs(got.astype(int) - ref)
                e = int(diff.max())
                frac = float((diff > TOL).mean())
                good = e <= TOL
                ok &= good
                name = c["effect"] + "".join(f" {k}={v}" for k, v in c.items() if k != "effect")
                report[f"fx:{img_kind}:{name}"] = e
                print(f"  effect {img_kind:8s} {name:60s} max err {e:3d} (>{TOL}: {frac * 100:.4f}% px)  {'ok' if good else 'FAIL'}")
    finally:
        ls.close()
    return ok, report


# -------------------------------------------------------------------- (b) live changes
def check_runtime(w, h, seconds_per_step=.6):
    print(f"== (b) runtime changes while PLAYING at {w}x{h}")
    colours = [0xff336699, 0xffcc4422, 0xff22aa55]   # ARGB
    rgb = [((c >> 16) & 255, (c >> 8) & 255, c & 255) for c in colours]
    inputs = [f"videotestsrc is-live=true pattern=solid-color foreground-color={c} ! "
              f"video/x-raw,format=RGBA,width={w},height={h},framerate=30/1" for c in colours]
    d = vj_gl.description("appsink name=out sync=true max-buffers=2 drop=false emit-signals=true", inputs,
                          w, h, w, h, out_format="RGBA")
    pipe = Gst.parse_launch(d)
    ctl = vj_gl.Controller(w, h)
    ctl.attach(pipe)
    frames, errors, started = [], [], {}
    lock = threading.Lock()

    def on_render_start(pad, info):
        # glshader reads its uniforms when it renders this buffer, i.e. after this moment.
        with lock:
            started[info.get_buffer().pts] = time.monotonic()
        return Gst.PadProbeReturn.OK
    pipe.get_by_name("vjfx").get_static_pad("sink").add_probe(Gst.PadProbeType.BUFFER, on_render_start)

    def on_sample(sink):
        s = sink.emit("pull-sample")
        buf = s.get_buffer()
        ok, info = buf.map(Gst.MapFlags.READ)
        row = (h // 2) * w * 4 + (w // 2) * 4
        px = tuple(info.data[row:row + 3])
        buf.unmap(info)
        with lock:
            frames.append((time.monotonic(), px, started.pop(buf.pts, None)))
        return Gst.FlowReturn.OK

    pipe.get_by_name("out").connect("new-sample", on_sample)
    bus = pipe.get_bus()
    pipe.set_state(Gst.State.PLAYING)
    ctl.apply([{"enabled": True}])
    time.sleep(1.5)
    t_first = time.monotonic()
    q = Gst.Query.new_latency()
    latency_ms = q.parse_latency()[1] / 1e6 if pipe.query(q) else None

    def expect(layers, x=0.):
        """Reference centre pixel for a scene of flat layers (effects are colour-only here)."""
        imgs, la = [], []
        for i, l in enumerate(layers):
            l = vj_gl.validate_layer(vj_gl.default_layer(), l)
            if not l["enabled"]:
                continue
            c = effect_model(np.array([[rgb[i]]], np.uint8), l)
            la.append((np.rint(np.clip(c, 0, 1) * 255).astype(np.uint8), l))
        if not any(l["bus"] != "AB" for _, l in la):
            return composite([Layer(f, l["mode"], l["opacity"]) for f, l in la], (1, 1))[0, 0]
        side = lambda bus: composite([Layer(f, l["mode"], l["opacity"]) for f, l in la if l["bus"] in ("AB", bus)], (1, 1))[0, 0].astype(float)
        return np.rint(side("A") + (side("B") - side("A")) * x)

    steps = [("opacity 1 -> .5", [{"enabled": True}, {"enabled": True, "opacity": .5}], 0.),
             ("mode normal -> add", [{"enabled": True}, {"enabled": True, "opacity": .5, "mode": "add"}], 0.),
             ("mode add -> multiply", [{"enabled": True}, {"enabled": True, "opacity": .5, "mode": "multiply"}], 0.),
             ("effect bypass -> invert", [{"enabled": True}, {"enabled": True, "opacity": .5, "mode": "multiply", "effect": "invert"}], 0.),
             ("effect invert -> grade", [{"enabled": True}, {"enabled": True, "opacity": .5, "mode": "multiply", "effect": "grade", "hue": 90., "saturation": 1.5}], 0.),
             ("effect -> monochrome, layer 3 on (screen)", [{"enabled": True}, {"enabled": True, "opacity": .5, "mode": "multiply", "effect": "monochrome"}, {"enabled": True, "mode": "screen", "opacity": .7}], 0.),
             ("layer 2 off", [{"enabled": True}, {"enabled": False}, {"enabled": True, "mode": "screen", "opacity": .7}], 0.),
             ("A/B: assign buses", [{"enabled": True}, {"enabled": True, "bus": "A", "mode": "difference"}, {"enabled": True, "bus": "B", "mode": "lighten"}], 0.),
             ("A/B: crossfade 0 -> 1", [{"enabled": True}, {"enabled": True, "bus": "A", "mode": "difference"}, {"enabled": True, "bus": "B", "mode": "lighten"}], 1.),
             ("A/B: crossfade 1 -> .5", [{"enabled": True}, {"enabled": True, "bus": "A", "mode": "difference"}, {"enabled": True, "bus": "B", "mode": "lighten"}], .5)]
    ok = True
    worst = worst_out = 0
    worst_ms = 0.
    pipe_before = pipe
    for name, layers, x in steps:
        target = expect(layers, x)
        with lock:
            n0 = len(frames)
        t_call = time.monotonic()
        # per-control setters (not apply) for the first steps, to exercise them too
        if name.startswith("opacity"):
            ctl.set_layer(1, enabled=True, opacity=.5)
        elif name.startswith("A/B: crossfade"):
            ctl.set_crossfade(x)
        else:
            ctl.apply(layers, xfade=x)
        time.sleep(seconds_per_step)
        with lock:
            after = frames[n0:]
        match = [np.abs(np.array(px, int) - target).max() <= TOL for _, px, _ in after]
        hit = next((i for i, m in enumerate(match) if m), None)
        stable = hit is not None and all(match[hit:])
        # Compositor view: frames whose render started after the call, in render order.
        rendered = [m for (_, _, ts), m in zip(after, match) if ts is not None and ts > t_call]
        comp = next((i for i, m in enumerate(rendered) if m), None)
        good = comp is not None and comp <= 1 and stable and all(rendered[comp:])
        delay_ms = (after[hit][0] - t_call) * 1000 if hit is not None else float("inf")
        worst = max(worst, comp if comp is not None else 99)
        worst_out = max(worst_out, hit if hit is not None else 99)
        worst_ms = max(worst_ms, delay_ms)
        ok &= good
        print(f"  {name:42s} -> {tuple(int(v) for v in target)}: composited frame #{None if comp is None else comp + 1} after the call;"
              f" output frame #{None if hit is None else hit + 1} ({delay_ms:.0f} ms), stable={stable}  {'ok' if good else 'FAIL'}")
    while True:
        m = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.WARNING | Gst.MessageType.EOS)
        if m is None:
            break
        errors.append(m.type.first_value_nick + ": " + (m.parse_error()[0].message if m.type == Gst.MessageType.ERROR else str(m.get_structure())))
    _, state, _ = pipe.get_state(0)
    with lock:
        ts = [t for t, _, _ in frames if t >= t_first]
    gaps = max(np.diff(ts)) if len(ts) > 2 else 0
    fps = (len(ts) - 1) / (ts[-1] - ts[0]) if len(ts) > 2 else 0
    pipe.set_state(Gst.State.NULL)
    ok &= not errors and state == Gst.State.PLAYING and pipe is pipe_before
    print(f"  bus errors/warnings: {errors or 'none'}; state at end {state.value_nick}; same pipeline object, never restarted;"
          f" {len(ts)} frames at {fps:.2f} fps, largest gap {gaps * 1000:.1f} ms")
    print(f"  worst case: change on composited frame #{worst + 1} after the call (criterion: #1 or #2);"
          f" at the synced output sink frame #{worst_out + 1}, {worst_ms:.0f} ms (pipeline latency query {latency_ms:.1f} ms)"
          f"  {'ok' if ok else 'FAIL'}")
    return ok, {"worst_composited_frame": worst + 1, "worst_output_frame": worst_out + 1, "worst_output_ms": round(worst_ms) if worst_ms < 1e9 else None,
                "latency_ms": latency_ms, "errors": errors, "fps": fps}


# ------------------------------------------------------------------------ (c) benchmark
CLIPS = {"testsrc2": "testsrc2=s=1920x1080:r=30:d=20",
         "mandelbrot": "mandelbrot=s=1920x1080:r=30",
         "life": "life=s=1920x1080:r=30:mold=10:ratio=0.1:death_color=#C83232:life_color=#00ff00"}


def make_clips(scratch: Path):
    scratch.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, src in CLIPS.items():
        p = scratch / f"{name}.mp4"
        if not p.exists():
            t = time.monotonic()
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", src, "-t", "20",
                            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-g", "60",
                            "-movflags", "+faststart", str(p) + ".tmp.mp4"], check=True, timeout=600)
            os.replace(str(p) + ".tmp.mp4", p)
            print(f"  generated {p} in {time.monotonic() - t:.1f} s")
        paths.append(p)
    return paths


def host_ticks():
    """(busy, total) jiffies over all CPUs, to see other processes competing for the host."""
    v = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:]]
    return sum(v) - v[3] - v[4], sum(v)


def cpu_seconds():
    t = os.times()
    return t.user + t.system


def bench_one(kind, w, h, clips, seconds, warmup=4., latency_ms=0.):
    """Runs in its own process. Engine pattern: each clip is a looping Source -> intervideosink
    channel; the compositor reads the channels and publishes through playout._sinks()."""
    from club66_engine.playout import SMART_VJ, Source, _sinks
    from club66_engine import vj_lab
    sources = []
    for i, p in enumerate(clips):
        v, _ = _sinks(f"bench:layer{i}")
        desc = f"filesrc location=\"{p}\" ! qtdemux ! h264parse ! avdec_h264 ! identity name=vtap ! {v}"
        s = Source(f"bench:layer{i}", desc, "file", f"layer {i}", loop_file=True)
        s.has_audio = False
        sources.append(s)
    count = {"n": 0}
    numpy_stats = {"render_ms": [], "late": 0}
    stop = threading.Event()
    sinks = _sinks(SMART_VJ)[0]
    ctl = None
    if kind == "gl":
        ctl = vj_gl.Controller(w, h)
        booth = Source(SMART_VJ, vj_gl.description(sinks, [vj_gl.inter_input(f"bench:layer{i}") for i in range(3)], w, h,
                                                 latency_ns=int(latency_ms * 1e6)),
                       "visual", "Visual Booth (GL)")
        booth.after_start = ctl.attach
        ctl.apply([{"enabled": True, "effect": "grade", "hue": 30., "saturation": 1.3, "brightness": .05, "contrast": 1.1},
                   {"enabled": True, "mode": "screen", "opacity": .6, "effect": "kaleidoscope", "segments": 6.},
                   {"enabled": True, "mode": "overlay", "opacity": .5, "effect": "pixelate", "cell": 16.}])
    elif kind == "numpy":
        booth = Source(SMART_VJ, (f"appsrc name=src is-live=true do-timestamp=true format=time block=false "
                                  f"caps=video/x-raw,format=RGB,width={w},height={h},framerate=30/1,pixel-aspect-ratio=1/1 ! "
                                  f"queue max-size-buffers=4 leaky=downstream ! identity name=vtap ! {sinks}"),
                       "visual", "Visual Booth (NumPy)")
        taps = " ".join(f"intervideosrc channel=\"bench:layer{i}\" timeout=1000000000 ! videoconvert ! videoscale ! "
                        f"video/x-raw,format=RGB,width={w},height={h} ! appsink name=l{i} max-buffers=1 drop=true sync=false"
                        for i in range(3))
        latest = [np.zeros((h, w, 3), np.uint8)] * 3
        tap_pipe = Gst.parse_launch(taps)

        def keep(i):
            def cb(sink):
                s = sink.emit("pull-sample")
                buf = s.get_buffer()
                latest[i] = np.frombuffer(buf.extract_dup(0, buf.get_size()), np.uint8).reshape(h, w, 3)
                return Gst.FlowReturn.OK
            return cb
        for i in range(3):
            el = tap_pipe.get_by_name(f"l{i}")
            el.set_property("emit-signals", True)
            el.connect("new-sample", keep(i))
        effects = ("monochrome", "mirror", "invert")   # vj_lab effects valid at any size
        modes = (("normal", 1.), ("screen", .6), ("overlay", .5))

        def render():
            while not stop.is_set():
                t = time.monotonic()
                frame = composite([Layer(vj_lab.effect(latest[i], effects[i]), m, o) for i, (m, o) in enumerate(modes)], (h, w))
                app = booth.pipeline.get_by_name("src") if booth.pipeline else None
                if app is not None:
                    app.emit("push-buffer", Gst.Buffer.new_wrapped(frame.tobytes()))
                dt = time.monotonic() - t
                numpy_stats["render_ms"].append(dt * 1000)
                if dt > 1 / 30:
                    numpy_stats["late"] += 1
                stop.wait(max(0, 1 / 30 - dt))
    else:
        booth = None
    for s in sources:
        s.start()
    if kind == "numpy":
        tap_pipe.set_state(Gst.State.PLAYING)
        threading.Thread(target=render, daemon=True).start()
    probe_src = booth if booth is not None else sources[0]
    if booth is not None:
        booth.start()

    def counter(pad, info):
        count["n"] += 1
        return Gst.PadProbeReturn.OK
    probe_src.pipeline.get_by_name("vtap").get_static_pad("src").add_probe(Gst.PadProbeType.BUFFER, counter)
    loop = GLib.MainLoop()
    res = {}

    def begin():
        res.update(n0=count["n"], cpu0=cpu_seconds(), t0=time.monotonic(), host0=host_ticks(), restarts0=sum(s.restarts for s in sources + [probe_src]))
        numpy_stats["render_ms"].clear(); numpy_stats["late"] = 0
        return False

    def end():
        t = time.monotonic()
        res.update(frames=count["n"] - res["n0"], wall=t - res["t0"], cpu=cpu_seconds() - res["cpu0"])
        b1, t1 = host_ticks()
        res["host_busy"] = (b1 - res["host0"][0]) / max(1, t1 - res["host0"][1]) * os.cpu_count()
        q = Gst.Query.new_latency()
        if booth is not None and booth.pipeline.query(q):
            live, lo, hi = q.parse_latency()
            res["latency_ms"] = lo / 1e6
        res["restarts"] = sum(s.restarts for s in sources + [probe_src]) - res["restarts0"]
        loop.quit()
        return False
    GLib.timeout_add(int(warmup * 1000), begin)
    GLib.timeout_add(int((warmup + seconds) * 1000), end)
    loop.run()
    stop.set()
    status = Path("/proc/self/status").read_text()
    hwm = int(next(l.split()[1] for l in status.splitlines() if l.startswith("VmHWM")))
    fps = res["frames"] / res["wall"]
    out = {"kind": kind, "size": f"{w}x{h}", "seconds": round(res["wall"], 2), "frames": res["frames"],
           "fps": round(fps, 2), "dropped": max(0, round(res["wall"] * 30) - res["frames"]),
           "cpu_s_per_s": round(res["cpu"] / res["wall"], 2), "peak_rss_mb": round(hwm / 1024),
           "other_procs_cores": round(res["host_busy"] - res["cpu"] / res["wall"], 2),
           "latency_ms": res.get("latency_ms"), "restarts": res["restarts"]}
    if kind == "numpy" and numpy_stats["render_ms"]:
        r = np.array(numpy_stats["render_ms"])
        out.update(render_ms_mean=round(float(r.mean()), 1), render_ms_p95=round(float(np.percentile(r, 95)), 1))
    if kind == "gl":
        st = ctl.status()
        out["shader_builds"] = st["builds"]
        out["shader_error"] = st["error"]
    for s in sources + ([booth] if booth else []):
        s.stop()
    if kind == "numpy":
        tap_pipe.set_state(Gst.State.NULL)
    print(json.dumps(out))


def check_bench(scratch: Path, seconds: float, latency_ms: float = 0.):
    print(f"== (c) benchmark, {os.cpu_count()} CPUs visible on this host, {seconds:.0f} s each")
    clips = make_clips(scratch)
    rows = []
    ok = True
    for kind, w, h in (("decode", 0, 0), ("gl", 1280, 720), ("gl", 1920, 1080), ("numpy", 640, 360)):
        cmd = [sys.executable, __file__, "--bench-one", f"{kind}:{w}x{h}", "--bench-seconds", str(seconds),
               "--scratch", str(scratch), "--gl-latency-ms", str(latency_ms)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds + 120)
        line = next((l for l in reversed(r.stdout.splitlines()) if l.startswith("{")), None)
        if r.returncode or line is None:
            ok = False
            print(f"  {kind} {w}x{h}: FAILED rc={r.returncode}\n{r.stderr[-1500:]}")
            continue
        row = json.loads(line)
        rows.append(row)
        print("  " + line)
    print("\n  | path | render size | fps | dropped/30s | CPU s per s | other processes (cores) | peak RSS MB | latency query ms |")
    print("  |---|---|---|---|---|---|---|---|")
    for r in rows:
        label = {"decode": "3x decode only (baseline)", "gl": "GL llvmpipe", "numpy": "NumPy (GL off)"}[r["kind"]]
        print(f"  | {label} | {r['size'] if r['kind'] != 'decode' else '-'} | {r['fps']} | {r['dropped']} | "
              f"{r['cpu_s_per_s']} | {r['other_procs_cores']} | {r['peak_rss_mb']} | {r['latency_ms']} |")
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", default="1280x720", help="pixel/runtime check size (also run: 1920x1080)")
    ap.add_argument("--skip-bench", action="store_true")
    ap.add_argument("--only", choices=("a", "b", "c"))
    ap.add_argument("--scratch", default=None, help="directory for generated clips (default: a temp dir)")
    ap.add_argument("--bench-seconds", type=float, default=30.)
    ap.add_argument("--bench-one", help=argparse.SUPPRESS)
    ap.add_argument("--gl-latency-ms", type=float, default=0., help="extra compositor latency for the GL source")
    a = ap.parse_args()
    scratch = Path(a.scratch) if a.scratch else Path(os.environ.get("TMPDIR", "/tmp")) / "c66-vj-gl-check"
    if a.bench_one:
        kind, size = a.bench_one.split(":")
        w, h = (int(v) for v in size.split("x"))
        bench_one(kind, w, h, [scratch / f"{n}.mp4" for n in CLIPS], a.bench_seconds, latency_ms=a.gl_latency_ms)
        return 0
    w, h = (int(v) for v in a.size.split("x"))
    results = {}
    ok = True
    if a.only in (None, "a"):
        good, results["pixels"] = check_pixels(w, h)
        ok &= good
        if (w, h) != (1920, 1080):
            good, results["pixels_1080"] = check_pixels(1920, 1080)
            ok &= good
    if a.only in (None, "b"):
        good, results["runtime"] = check_runtime(w, h)
        ok &= good
    if a.only in (None, "c") and not a.skip_bench:
        good, results["bench"] = check_bench(scratch, a.bench_seconds, a.gl_latency_ms)
        ok &= good
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
