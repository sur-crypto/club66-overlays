"""The Visual Booth's programme picture rendered by the GL compositor (staging only; opt in with --smart-vj-gl WxH).

The booth's scene model is unchanged (vj_lab.Booth / vj_bridge.EngineBooth: edit, take on a beat, dissolve, black,
Smart mode, credits). Only the renderer of the programme picture changes: instead of a 320 x 180 NumPy composite
pushed into an appsrc, one GL fragment program (vj_gl) renders the booth at WxH (720p or 1080p):

  * clips: each approved clip (at most three) is decoded by its own small looping pipeline into an intervideosink
    channel at the render size; the booth's GL pipeline packs the three channels side by side (vj_gl.description).
  * the station's own patterns (signal, grid, rings, grain) are computed in the shader with the same formulas as
    vj_lab.pattern and signal.Field, so no texture is needed for them.
  * a dissolve renders both scenes (outgoing A, incoming B) in the same program and mixes them, exactly like
    Booth.frame: old * (1 - amount) + new * amount.
  * black (operator, kill, fault) is a uniform: the next frame is black, with no recompile.

Every rendered frame passes the booth's FlashGate before it reaches the engine (a probe in front of the source's
'vtap'); a frame that would break the limit is withheld, the fault latches and the engine cuts to safe picture
(Bridge._gl_frame). The operator's preview stays the CPU render (320 x 180): it shows the same scene and maths.

Differences from the CPU renderer, all refused rather than approximated: no 'blur' effect, and clips play at 1x
(their decoder runs in real time; patterns keep their per-layer speed).
Importing this module has no side effects (GStreamer is imported lazily).
"""
from __future__ import annotations

import math
import threading
from pathlib import Path

from . import vj_gl
from .signal import PALETTES

GL_EFFECTS = ("none", "monochrome", "invert", "mirror", "pixelate", "fold", "kaleidoscope")
PATTERNS = ("signal", "grid", "rings", "grain")
SIZES = {"1280x720": (1280, 720), "1920x1080": (1920, 1080), "960x540": (960, 540), "640x360": (640, 360)}
INPUT_TIMEOUT_NS = 1_000_000_000          # a clip pipeline that stops shows black after 1 s


def parse_size(text: str) -> tuple[int, int]:
    if text not in SIZES:
        raise ValueError("render size must be one of " + ", ".join(SIZES))
    return SIZES[text]


def clip_channel(i: int) -> str:
    return f"c66-vjclip-{i}"


def clip_description(path, i: int, w: int, h: int, fps: int = 30) -> str:
    """Looping clip decoder (picture only) publishing at the render size. The Source's loop_file seek loops it.
    videoscale keeps the clip's shape with black borders (add-borders), as the CPU path pads. A sound track, if the
    clip has one, is left unlinked (a sink for it would hold the end of the clip, and with it the loop)."""
    uri = Path(path).resolve().as_uri()
    return (f"uridecodebin uri=\"{uri}\" name=d "
            f"d. ! video/x-raw ! queue max-size-buffers=3 ! videoconvert ! videoscale ! videorate ! "
            f"video/x-raw,format=I420,width={w},height={h},framerate={fps}/1,pixel-aspect-ratio=1/1 ! "
            f"identity name=vtap ! intervideosink channel=\"{clip_channel(i)}\"")


def clip_input(i: int, w: int, h: int, fps: int = 30) -> str:
    return (f"intervideosrc channel=\"{clip_channel(i)}\" timeout={INPUT_TIMEOUT_NS} ! "
            f"video/x-raw,format=I420,width={w},height={h},framerate={fps}/1,pixel-aspect-ratio=1/1")


# ----------------------------------------------------------------------------------------------- shader text
def _f(v: float) -> str:
    return repr(float(v))


def _palette_glsl(palette: str) -> str:
    cols = [tuple(c / 255.0 for c in col) for col in PALETTES[palette]]
    names = ("PG", "PF0", "PF1", "PF2")
    return "".join(f"const vec3 {n} = vec3({_f(c[0])}, {_f(c[1])}, {_f(c[2])});\n" for n, c in zip(names, cols))


# Same formulas as vj_lab.pattern and signal.Field.render (env 0). p is the CPU's sampling position (column / width,
# row / height), i.e. v_texcoord less half a texel, so the GL picture matches the CPU picture pixel for pixel.
PATTERN_GLSL = """
vec3 pat_grid(vec2 p, float t) { float a = sin(p.x * 42.0 + t * 0.4) * cos(p.y * 35.0 - t * 0.25);
    return vec3(0.42 + 0.3 * a, 0.48 + 0.35 * a, 0.52 + 0.38 * a); }
vec3 pat_rings(vec2 p, float t) { float r = length(vec2((p.x - 0.5) * 1.78, p.y - 0.5));
    float a = 0.5 + 0.5 * cos(r * 36.0 - t * 0.55); return vec3(a * 0.8, a * 0.48, a * 0.65); }
vec3 pat_grain(vec2 p, float t) { float a = 0.5 + 0.22 * sin(p.x * 125.0 + p.y * 100.0 + t * 0.17)
    + 0.12 * cos(p.x * 230.0 - p.y * 170.0); return vec3(a * 0.85, a * 0.9, a); }
float fw(vec2 p, float cx, float cy, float r) { float dx = (p.x - cx) * 1.78; float dy = p.y - cy;
    return exp(-(dx * dx + dy * dy) / (2.0 * r * r)); }
"""

UV = {"mirror": "uv.x = 1.0 - uv.x;",
      "pixelate": "uv = (floor(uv * vec2(40.0, 23.0)) + 0.5) / vec2(40.0, 23.0);",   # vj_lab: 40 x 23 blocks
      # four-way mirror about the centre (the left and top halves, reflected), as vj_lab.effect 'fold'
      "fold": "uv = 0.5 - abs(uv - 0.5);",
      # six-slice kaleidoscope, mirrored wedges, as vj_lab.effect 'kaleidoscope' (and the vj_gl prototype's)
      "kaleidoscope": ("float aspect = u_w / u_h; vec2 q = (uv - 0.5) * vec2(aspect, 1.0); float wd = 6.28318530718 / 6.0;"
                       " float an = mod(atan(q.y, q.x), wd); an = min(an, wd - an);"
                       " uv = length(q) * vec2(cos(an), sin(an)) / vec2(aspect, 1.0) + 0.5;"
                       " uv = 1.0 - abs(1.0 - mod(uv, 2.0));")}
COLOUR = {"monochrome": "c = vec3(dot(c, vec3(0.299, 0.587, 0.114)));",            # PIL 'L' (Rec.601)
          "invert": "c = 1.0 - c;"}
KEY = {"luma": "float v = dot(c, vec3(0.2126, 0.7152, 0.0722));",
       "green": "float v = 1.0 - clamp(c.g - max(c.r, c.b), 0.0, 1.0);"}


def _enabled(a, b):
    """(slot j, layer) for every enabled layer: scene A is j 0-2, scene B (dissolve target) j 3-5."""
    out = [(j, l) for j, l in enumerate(a) if l["enabled"]]
    if b is not None:
        out += [(3 + j, l) for j, l in enumerate(b) if l["enabled"]]
    return out


def structure(a, b) -> tuple:
    """What needs a new program: which layers are on and their source, blend, effect and key."""
    return (b is not None,) + tuple((j, l["source"], l["mode"], l["effect"], l["key"]) for j, l in _enabled(a, b))


def fragment(a, b, slots: dict, palette: str = "pacific_dusk") -> str:
    """GLSL ES 1.00 / GLSL 1.10 fragment program for scenes A (and B while dissolving)."""
    layers = _enabled(a, b)
    out = [vj_gl.HEADER, "uniform float gain;\n", _palette_glsl(palette), PATTERN_GLSL]
    for j, l in layers:
        u = [f"op{j}", f"th{j}", f"so{j}", f"t{j}"]
        if l["source"] == "signal":
            u += [f"f{j}{c}{i}" for i in range(3) for c in "xyr"]
        out.append("uniform float " + ", ".join(u) + ";")
    for mode in sorted({l["mode"] for _, l in layers}):
        out.append(f"vec3 blend_{mode}(vec3 b, vec3 s) {{ return clamp({vj_gl.BLEND[mode]}, 0.0, 1.0); }}")
    for j, l in layers:
        src, fx = l["source"], l["effect"]
        if src.startswith("clip:"):
            if src not in slots:
                raise ValueError(f"{src}: not loaded in the GL booth")
            fetch = f"fetch({slots[src]}.0, uv).rgb"
        elif src == "signal":
            w = [f"fw(p, f{j}x{i}, f{j}y{i}, f{j}r{i})" for i in range(3)]
            fetch = (f"((PG * 0.25 + {w[0]} * PF0 + {w[1]} * PF1 + {w[2]} * PF2) / "
                     f"(0.25 + {w[0]} + {w[1]} + {w[2]})) * 0.82")
        elif src in PATTERNS:
            fetch = f"pat_{src}(p, t{j})"
        else:
            raise ValueError(f"unknown source {src!r}")
        if fx not in GL_EFFECTS:
            raise ValueError(f"effect {fx!r} is not available in the GL booth")
        key = (f" {KEY[l['key']]} k = clamp((v - th{j}) / max(0.001, so{j}), 0.0, 1.0);"
               if l["key"] != "none" else "")
        out.append(f"vec4 layer{j}() {{ vec2 uv = v_texcoord; {UV.get(fx, '')}"
                   f" vec2 p = uv - vec2(0.5 / u_w, 0.5 / u_h);"
                   f" vec3 c = clamp({fetch}, 0.0, 1.0); {COLOUR.get(fx, '')} float k = 1.0;{key}"
                   f" return vec4(c, k * op{j}); }}")
    body = ["void main() {", "    vec3 a = vec3(0.0);", "    vec3 b = vec3(0.0);"]
    for j, l in layers:
        acc = "a" if j < 3 else "b"
        body.append(f"    {{ vec4 s = layer{j}(); {acc} = {acc} + s.a * (blend_{l['mode']}({acc}, s.rgb) - {acc}); }}")
    body.append("    vec3 o = a + (b - a) * xfade;" if b is not None else "    vec3 o = a;")
    body += ["    gl_FragColor = vec4(clamp(o, 0.0, 1.0) * gain, 1.0);", "}"]
    return "\n".join(out + body) + "\n"


def field_params(field, t: float) -> list[tuple[float, float, float]]:
    """signal.Field.render's three moving fields at time t, with no loudness lift (env 0, as the booth uses it)."""
    t = t * 0.05 * field.speed
    out = []
    for i in range(3):
        p = field.phase[i]
        cx = (0.2 + 0.3 * i) + 0.22 * math.sin(t * (0.7 + 0.13 * i) + p[0]) * math.cos(t * 0.31 + p[1])
        cy = 0.5 + 0.30 * math.sin(t * (0.53 + 0.11 * i) + p[2])
        r = 0.26 + 0.06 * math.sin(t * 0.9 + p[3])
        out.append((cx, cy, r))
    return out


def uniforms_string(a, b, xfade: float, gain: float, t: float, field, width: int, height: int) -> str:
    f = {"u_w": width, "u_h": height, "xfade": xfade, "gain": gain}
    for j, l in _enabled(a, b):
        tj = t * float(l.get("speed", 1.0))
        f.update({f"op{j}": l["opacity"], f"th{j}": l.get("threshold", .35), f"so{j}": l.get("softness", .12),
                  f"t{j}": tj})
        if l["source"] == "signal":
            for i, (cx, cy, r) in enumerate(field_params(field, tj)):
                f.update({f"f{j}x{i}": cx, f"f{j}y{i}": cy, f"f{j}r{i}": r})
    for k, v in f.items():
        if not math.isfinite(float(v)):
            raise ValueError(f"{k}: nonfinite")
    return "uniforms, " + ", ".join(f"{k}=(float){float(v)!r}" for k, v in f.items())


# ----------------------------------------------------------------------------------------------- runtime
class Program:
    """The booth's glshader: uniforms every frame, a new program only when the structure changes.

    attach(pipeline) is called for every (re)started booth pipeline and re-applies the last state, so a restart
    after an error comes back with the same picture. Thread-safe."""

    _create_shader = vj_gl.Controller._create_shader       # same compile path as the tested prototype

    def __init__(self, width: int, height: int, slots: dict, field, palette: str = "pacific_dusk",
                 element: str = "vjfx"):
        self.width, self.height, self.slots, self.field, self.palette = width, height, dict(slots), field, palette
        self.element = element
        self.lock = threading.RLock()
        self.state = ([], None, 0.0, 0.0, 0.0)              # a, b, xfade, gain, t: black until the first update
        self.recompiles = self.builds = 0
        self.error = None
        self._fx = None
        self._key = None
        self._text = None

    def attach(self, pipeline) -> None:
        fx = pipeline.get_by_name(self.element)
        if fx is None:
            raise RuntimeError("missing glshader " + self.element)
        with self.lock:
            a, b = self.state[0], self.state[1]
            self._fx, self._key = fx, structure(a, b)
            self._text = fragment(a, b, self.slots, self.palette)
            fx.set_property("fragment", self._text)
            fx.connect("create-shader", self._create_shader)
            self._uniforms()

    def detach(self) -> None:
        with self.lock:
            self._fx = None

    def _uniforms(self) -> None:
        from gi.repository import Gst
        a, b, x, gain, t = self.state
        s = Gst.Structure.new_from_string(uniforms_string(a, b, x, gain, t, self.field, self.width, self.height))
        if s is None:
            raise RuntimeError("uniform structure")
        self._fx.set_property("uniforms", s)

    def update(self, a, b, xfade: float, gain: float, t: float) -> None:
        """a: the scene on air (or the outgoing one while dissolving), b: the incoming scene or None."""
        key = structure(a, b)
        with self.lock:
            text = fragment(a, b, self.slots, self.palette) if key != self._key else None   # validates first
            self.state = (a, b, float(xfade), float(gain), float(t))
            if self._fx is None:
                return
            # Uniforms first: glshader keeps them and applies them to the program it (re)builds.
            self._uniforms()
            if text is not None:
                self._text, self._key = text, key
                self._fx.set_property("update-shader", True)
                self.recompiles += 1


class GLRenderer:
    """Configuration and parts of the GL booth: the clip pipelines, the booth pipeline text and its Program."""

    def __init__(self, size: str, clips=None, field=None, palette: str = "pacific_dusk", fps: int = 30):
        from .signal import Field
        self.width, self.height = parse_size(size)
        self.fps = fps
        self.clip_keys = list(clips.names()) if clips is not None else []
        if len(self.clip_keys) > vj_gl.LAYERS:
            raise ValueError("at most three clips")
        self.slots = {k: i for i, k in enumerate(self.clip_keys)}
        self.paths = {k: clips.path(k) for k in self.clip_keys}
        self.field = field or Field(palette)
        self.program = Program(self.width, self.height, self.slots, self.field, palette)
        self.helpers = []          # playout.Source objects for the clip pipelines (made by the engine)
        self.frames = 0
        self.fps_measured = 0.0
        self._count_start = None
        self._count = 0

    def clip_pipelines(self) -> list[tuple[str, str]]:
        return [(f"vjclip:{i}", clip_description(self.paths[k], i, self.width, self.height, self.fps))
                for i, k in enumerate(self.clip_keys)]

    def description(self, sinks: str, inputs=None) -> str:
        if inputs is None:
            inputs = [clip_input(i, self.width, self.height, self.fps) for i in range(len(self.clip_keys))]
        return vj_gl.description(sinks, inputs, self.width, self.height, fps=self.fps)

    def counted(self, now: float) -> None:
        self.frames += 1
        if self._count_start is None:
            self._count_start, self._count = now, 0
        self._count += 1
        if now - self._count_start >= 2.0:
            self.fps_measured = self._count / (now - self._count_start)
            self._count_start, self._count = now, 0

    def status(self, now: float) -> dict:
        return {"kind": "gl", "size": [self.width, self.height], "frames": self.frames,
                "fps": round(self.fps_measured, 1), "recompiles": self.program.recompiles,
                "builds": self.program.builds, "shader_error": self.program.error, "clip_speed": "1x",
                "clips": {k: (round(now - h.last_video, 2) if h.last_video else None)
                          for k, h in zip(self.clip_keys, self.helpers)}}
