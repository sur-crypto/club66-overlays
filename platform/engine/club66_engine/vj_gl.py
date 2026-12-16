"""GL compositor for the Visual Booth (prototype, staging only).

Three layer inputs are packed side by side by the CPU ``compositor`` (pure
copies), uploaded once, then one ``glshader`` fragment program samples each third,
applies the layer's effect and composites bottom to top with the same maths as
``vj_compositor.composite``:

    out = mix(backdrop, blend(backdrop, src), coverage),  coverage = alpha * opacity

in display-referred RGB, clamped per blend, float between layers. Runs on any
GL/GLES2+ implementation, including Mesa llvmpipe with no GPU::

    GST_GL_PLATFORM=egl GST_GL_WINDOW=surfaceless LIBGL_ALWAYS_SOFTWARE=1

Engine fit: ``description(sinks, inputs)`` returns a source description that
ends in ``identity name=vtap ! {sinks}`` exactly like ``signal.signal_description``,
so ``Source(SMART_VJ, description(_sinks(SMART_VJ)[0], inputs), ...)`` publishes
on the same intervideosink channel, with the same thumbnail/preview branches.
``Controller.attach`` is the ``Source.after_start`` hook: it (re)loads the
shader and the current controls into every new pipeline, so a restart after an
error (for example a lost GL context) comes back in the same state.

Controls change while PLAYING, with no pipeline restart: continuous values are
glshader uniforms; a change of layer structure (enable, mode, effect, bus) builds a
new program through glshader's 'create-shader' signal before the next frame.
Importing this module has no side effects (GStreamer is imported lazily).
"""
from __future__ import annotations

import math
import threading

from .vj_compositor import MODES, unit

EFFECTS = ("bypass", "grade", "monochrome", "invert", "pixelate", "mirror", "kaleidoscope")
BUSES = ("AB", "A", "B")       # A/B crossfader assignment; AB = on both sides
LAYERS = 3
FPS = 30
BUS_W, BUS_H = 1920, 1080
GL_ENV = {"GST_GL_PLATFORM": "egl", "GST_GL_WINDOW": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1"}

# Effect parameter bounds. hue in degrees; saturation/contrast are gains; brightness is an
# offset; cell is the pixelate block size in output pixels; segments for the kaleidoscope.
BOUNDS = {"hue": (-180., 180.), "saturation": (0., 2.), "brightness": (-1., 1.),
          "contrast": (0., 2.), "cell": (2., 256.), "segments": (2., 16.)}

# The fragment program is generated per *structure* (which layers are on, their blend mode,
# effect and A/B bus); continuous values (opacity, crossfade, grade, cell, segments) are
# uniforms. On llvmpipe a generic shader with branches on uniforms cost 18-28% more CPU per
# 1080p frame than the specialised one (measured; it appears to evaluate every branch).
# A structural change recompiles on the GL thread before the next frame (one longer frame
# interval, about 80 ms at 720p measured); a uniform change is applied to the next frame.
HEADER = """
#ifdef GL_ES
precision highp float;
#endif
varying vec2 v_texcoord;
uniform sampler2D tex;
uniform float u_w, u_h, xfade;
// Layer k occupies x in [k/3, (k+1)/3] of the packed texture. Clamp to half a texel
// inside its own third so linear filtering never reads the neighbour.
vec4 fetch(float k, vec2 uv) {
    vec2 h = vec2(0.5 / u_w, 0.5 / u_h);
    uv = clamp(uv, h, vec2(1.0) - h);
    return texture2D(tex, vec2((uv.x + k) / 3.0, uv.y));
}
vec3 sel(vec3 a, vec3 b, bvec3 m) { return mix(a, b, vec3(m)); }
"""

UV = {   # coordinate effects: uv -> uv
    "pixelate": "vec2 cs = vec2(cell{k} / u_w, cell{k} / u_h); uv = (floor(uv / cs) + 0.5) * cs;",
    "mirror": "uv.x = 1.0 - uv.x;",
    "kaleidoscope": ("float aspect = u_w / u_h; vec2 p = (uv - 0.5) * vec2(aspect, 1.0);"
                     " float w = 6.28318530718 / seg{k}; float a = mod(atan(p.y, p.x), w); a = min(a, w - a);"
                     " uv = length(p) * vec2(cos(a), sin(a)) / vec2(aspect, 1.0) + 0.5;"
                     " uv = 1.0 - abs(1.0 - mod(uv, 2.0));"),
}
COLOUR = {   # colour effects: c -> c
    "grade": ("float t = radians(hue{k}); vec3 n = vec3(0.57735026919);"
              " c = c * cos(t) + cross(n, c) * sin(t) + n * dot(n, c) * (1.0 - cos(t));"
              " float l = dot(c, vec3(0.2126, 0.7152, 0.0722)); c = mix(vec3(l), c, sat{k});"
              " c = clamp((c + bri{k} - 0.5) * con{k} + 0.5, 0.0, 1.0);"),
    "monochrome": "c = vec3(dot(c, vec3(0.299, 0.587, 0.114)));",   # Rec.601 luma, as PIL in vj_lab
    "invert": "c = 1.0 - c;",
}
BLEND = {   # same expressions as vj_compositor.blend; b backdrop, s source
    "normal": "s",
    "add": "b + s",
    "subtract": "b - s",
    "reverse_subtract": "s - b",
    "multiply": "b * s",
    "screen": "1.0 - (1.0 - b) * (1.0 - s)",
    "difference": "abs(b - s)",
    "exclusion": "b + s - 2.0 * b * s",
    "overlay": "sel(2.0 * b * s, 1.0 - 2.0 * (1.0 - b) * (1.0 - s), greaterThan(b, vec3(0.5)))",
    "hard_light": "sel(2.0 * b * s, 1.0 - 2.0 * (1.0 - b) * (1.0 - s), greaterThan(s, vec3(0.5)))",
    "soft_light": ("sel(b - (1.0 - 2.0 * s) * b * (1.0 - b), b + (2.0 * s - 1.0) * "
                   "(sel(((16.0 * b - 12.0) * b + 4.0) * b, sqrt(b), greaterThan(b, vec3(0.25))) - b), "
                   "greaterThan(s, vec3(0.5)))"),
    "darken": "min(b, s)",
    "lighten": "max(b, s)",
}


def structure(layers) -> tuple:
    return tuple((l["mode"], l["effect"], l["bus"]) if l["enabled"] else None for l in layers)


def fragment(layers) -> str:
    """GLSL ES 1.00 / GLSL 1.10 fragment program for this layer structure."""
    split = any(l["enabled"] and l["bus"] != "AB" for l in layers)
    out = [HEADER]
    out.append("uniform float " + ", ".join(f"{u}{k}" for k in range(LAYERS)
               for u in ("op", "hue", "sat", "bri", "con", "cell", "seg")) + ";")
    for mode in sorted({l["mode"] for l in layers if l["enabled"]}):
        out.append(f"vec3 blend_{mode}(vec3 b, vec3 s) {{ return clamp({BLEND[mode]}, 0.0, 1.0); }}")
    body = ["void main() {", "    vec3 a = vec3(0.0);", "    vec3 b = vec3(0.0);"]
    for k, l in enumerate(layers):
        if not l["enabled"]:
            continue
        fx = l["effect"]
        out.append(f"vec4 layer{k}() {{ vec2 uv = v_texcoord; {UV.get(fx, '').format(k=k)}"
                   f" vec4 s = fetch({k}.0, uv); vec3 c = s.rgb; {COLOUR.get(fx, '').format(k=k)}"
                   f" return vec4(c, s.a); }}")
        body.append(f"    {{ vec4 s = layer{k}(); float c = s.a * op{k};")
        if l["bus"] in ("AB", "A"):
            body.append(f"      a = a + c * (blend_{l['mode']}(a, s.rgb) - a);")
        if split and l["bus"] in ("AB", "B"):
            body.append(f"      b = b + c * (blend_{l['mode']}(b, s.rgb) - b);")
        body.append("    }")
    body.append("    vec3 o = a + (b - a) * xfade;" if split else "    vec3 o = a;")
    body += ["    gl_FragColor = vec4(clamp(o, 0.0, 1.0), 1.0);", "}"]
    return "\n".join(out + body) + "\n"


def default_layer() -> dict:
    return {"enabled": False, "opacity": 1., "mode": "normal", "effect": "bypass", "bus": "AB",
            "hue": 0., "saturation": 1., "brightness": 0., "contrast": 1., "cell": 16., "segments": 6.}


def _bounded(name, value):
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"{name}: nonfinite")
    lo, hi = BOUNDS[name]
    return max(lo, min(hi, v))


def validate_layer(old: dict, changes: dict) -> dict:
    """Return a new layer dict; never mutates the old one; rejects unknown keys or names."""
    new = dict(old)
    for k, v in changes.items():
        if k == "enabled":
            if type(v) is not bool:
                raise ValueError("enabled must be boolean")
            new[k] = v
        elif k == "opacity":
            new[k] = unit(v)
        elif k == "mode":
            if v not in MODES:
                raise ValueError("unknown blend mode")
            new[k] = v
        elif k == "effect":
            if v not in EFFECTS:
                raise ValueError("unknown effect")
            new[k] = v
        elif k == "bus":
            if v not in BUSES:
                raise ValueError("bus must be AB, A or B")
            new[k] = v
        elif k in BOUNDS:
            new[k] = _bounded(k, v)
            if k == "segments":
                new[k] = float(round(new[k]))
        else:
            raise ValueError(f"unknown layer control {k!r}")
    return new


def uniforms_string(layers, xfade, width, height) -> str:
    """GstStructure text for glshader 'uniforms' (all G_TYPE_FLOAT): continuous values only."""
    f = {"u_w": width, "u_h": height, "xfade": xfade}
    for i, l in enumerate(layers):
        f.update({f"op{i}": l["opacity"], f"hue{i}": l["hue"], f"sat{i}": l["saturation"],
                  f"bri{i}": l["brightness"], f"con{i}": l["contrast"], f"cell{i}": l["cell"],
                  f"seg{i}": l["segments"]})
    return "uniforms, " + ", ".join(f"{k}=(float){float(v)!r}" for k, v in f.items())


def inter_input(channel: str, timeout_ns: int = 1_000_000_000) -> str:
    """Layer input from an engine source's intervideosink channel (black if it stops)."""
    return (f"intervideosrc channel=\"{channel}\" timeout={timeout_ns} ! "
            f"video/x-raw,format=I420,width={BUS_W},height={BUS_H},framerate={FPS}/1,pixel-aspect-ratio=1/1")


def black_input() -> str:
    return (f"videotestsrc is-live=true pattern=black ! "
            f"video/x-raw,format=RGBA,width=16,height=16,framerate={FPS}/1")


def description(sinks: str, inputs=(), width: int = BUS_W, height: int = BUS_H,
                out_width: int | None = None, out_height: int | None = None, out_format: str = "RGBA",
                fps: int = FPS, latency_ns: int = 0, threads: int = 2) -> str:
    """Source description: up to three raw-video input fragments -> GL composite -> {sinks}.

    Each input is scaled/converted to RGBA width x height on the CPU (threaded videoscale /
    videoconvert) and packed side by side by the CPU compositor (operator=source: a plain
    copy, alpha kept); one upload; glshader renders width x height; one download. The
    engine's _sinks() then converts/scales to the I420 1080p bus on the CPU.

    Measured on llvmpipe (4-core container): packing with glvideomixer (per-layer GL upload,
    colour conversion and blits) cost about twice the CPU per frame, and converting to I420
    or scaling in GL cost more than doing it on the CPU afterwards. out_width/out_height/
    out_format still allow GL scaling/conversion. The queue after the compositor lets the
    CPU pack frame N+1 while the GL thread renders frame N.
    """
    inputs = list(inputs)
    out_width, out_height = out_width or width, out_height or height
    if len(inputs) > LAYERS:
        raise ValueError("at most three layers")
    if not (16 <= width <= 1920 and 16 <= height <= 1080 and 16 <= out_width <= 3840 and 16 <= out_height <= 2160):
        raise ValueError("size out of range")
    if out_format not in ("I420", "RGBA", "NV12"):
        raise ValueError("out_format")
    if not 1 <= int(threads) <= 16:
        raise ValueError("threads")
    inputs += [black_input()] * (LAYERS - len(inputs))
    pads = " ".join(f"sink_{i}::xpos={i * width} sink_{i}::ypos=0 sink_{i}::width={width} "
                    f"sink_{i}::height={height} sink_{i}::operator=source" for i in range(LAYERS))
    gl = "video/x-raw(memory:GLMemory)"
    scale = (f"glcolorscale ! {gl},width={out_width},height={out_height},pixel-aspect-ratio=1/1 ! "
             if (out_width, out_height) != (width, height) else "")
    convert = f"glcolorconvert ! {gl},format={out_format} ! " if out_format != "RGBA" else ""
    # gldownload hands on GL memory and downloads it only when a frame is mapped, on the GL thread (zero copy). A
    # Python map of such a frame holds the GIL while it waits for the GL thread, and the GL thread may be waiting for
    # the GIL in the create-shader handler: a deadlock (engine stall, 13 Dec capacity trial: gdb stacks). A real
    # conversion in C copies every frame into system memory first, so nothing after this point maps GL memory.
    # The booth's frames (RGBA) are mapped in Python by the flash gate; the I420/NV12 outputs are not.
    sysmem = "videoconvert ! video/x-raw,format=RGBx ! " if out_format == "RGBA" else ""
    d = (f"compositor name=vjpack background=black latency={int(latency_ns)} {pads} ! "
         f"video/x-raw,format=RGBA,width={3 * width},height={height},framerate={fps}/1,pixel-aspect-ratio=1/1 ! "
         f"queue max-size-buffers=1 ! glupload ! glshader name=vjfx ! {gl},format=RGBA,width={width},height={height},pixel-aspect-ratio=1/1 ! "
         f"{scale}{convert}gldownload ! video/x-raw,format={out_format} ! {sysmem}"
         f"queue max-size-buffers=2 leaky=downstream ! identity name=vtap ! {sinks} ")
    prep = (f"videoscale n-threads={threads} ! videoconvert n-threads={threads} ! "
            f"video/x-raw,format=RGBA,width={width},height={height},pixel-aspect-ratio=1/1")
    for i, frag in enumerate(inputs):
        d += f"{frag} ! queue max-size-buffers=2 leaky=downstream ! {prep} ! vjpack.sink_{i} "
    return d


class Controller:
    """Runtime controls. Thread-safe; every setter takes effect on the next rendered frame.

    attach(pipeline) is the Source.after_start hook. The same state is re-applied to every
    pipeline it is attached to, so a restarted pipeline resumes the operator's controls.
    """

    def __init__(self, width: int = BUS_W, height: int = BUS_H, element: str = "vjfx"):
        self.width, self.height, self.element = width, height, element
        self.lock = threading.RLock()
        self.layers = [default_layer() for _ in range(LAYERS)]
        self.xfade = 0.
        self.revision = 0
        self.recompiles = 0
        self.builds = 0
        self.error = None
        self._text = None
        self._fx = None
        self._structure = None

    def attach(self, pipeline) -> None:
        fx = pipeline.get_by_name(self.element)
        if fx is None:
            raise RuntimeError("missing glshader " + self.element)
        with self.lock:
            self._fx = fx
            self._structure = structure(self.layers)
            self._text = fragment(self.layers)
            # glshader compiles the 'fragment' property once; later programs come from the
            # 'create-shader' signal, emitted on the GL thread before the next frame.
            fx.set_property("fragment", self._text)
            fx.connect("create-shader", self._create_shader)
            self._push()

    def _create_shader(self, element):
        """create-shader handler (GL thread). Returns a linked GstGLShader or None.
        Takes no lock: _push publishes the text before it asks for the rebuild."""
        import gi
        gi.require_version("GstGL", "1.0")
        from gi.repository import GLib, GstGL
        text = self._text
        self.builds += 1
        ctx = element.get_property("context")
        try:
            shader = GstGL.GLShader.new(ctx)
            shader.compile_attach_stage(GstGL.GLSLStage.new_default_vertex(ctx))
            shader.compile_attach_stage(GstGL.GLSLStage.new_with_string(
                ctx, 0x8B30, GstGL.GLSLVersion.NONE,      # GL_FRAGMENT_SHADER
                GstGL.GLSLProfile.ES | GstGL.GLSLProfile.COMPATIBILITY, text))
            shader.link()
        except GLib.Error as e:
            self.error = "shader: " + e.message[:200]
            return None
        self.error = None
        return shader

    def detach(self) -> None:
        with self.lock:
            self._fx = None

    def _push(self) -> None:
        from gi.repository import Gst
        s = Gst.Structure.new_from_string(uniforms_string(self.layers, self.xfade, self.width, self.height))
        if s is None:
            raise RuntimeError("uniform structure")
        if self._fx is None:
            return
        # Uniforms first: glshader keeps them and applies them to the program it (re)builds.
        self._fx.set_property("uniforms", s)
        key = structure(self.layers)
        if key != self._structure:
            self._text = fragment(self.layers)
            self._structure = key
            self._fx.set_property("update-shader", True)
            self.recompiles += 1

    def set_layer(self, index: int, **changes) -> dict:
        if type(index) is not int or not 0 <= index < LAYERS:
            raise ValueError("layer index 0-2")
        with self.lock:
            new = validate_layer(self.layers[index], changes)   # validate before any change
            self.layers[index] = new
            self.revision += 1
            self._push()
            return dict(new)

    def set_crossfade(self, value) -> float:
        with self.lock:
            self.xfade = unit(value)
            self.revision += 1
            self._push()
            return self.xfade

    def apply(self, layers, xfade=None) -> None:
        """Replace all layer controls at once (one update, applied to one frame)."""
        with self.lock:
            if not isinstance(layers, (list, tuple)) or len(layers) > LAYERS:
                raise ValueError("up to three layers")
            new = [validate_layer(default_layer(), dict(l)) for l in layers]
            new += [default_layer() for _ in range(LAYERS - len(new))]
            x = self.xfade if xfade is None else unit(xfade)
            self.layers, self.xfade = new, x
            self.revision += 1
            self._push()

    def status(self) -> dict:
        with self.lock:
            return {"layers": [dict(l) for l in self.layers], "xfade": self.xfade,
                    "revision": self.revision, "recompiles": self.recompiles, "builds": self.builds, "error": self.error, "attached": self._fx is not None,
                    "render": [self.width, self.height], "modes": MODES, "effects": EFFECTS}
