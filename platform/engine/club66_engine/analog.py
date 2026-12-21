"""Offline analog video study. No media routing, audio, network or engine imports.

One instance per preview. Pass monotonic presentation time in seconds, an opaque
source identity and a cut flag on same-source edits. Render only permitted RGB.
"""
from dataclasses import dataclass, replace
import math
from numbers import Real
from types import MappingProxyType

import numpy as np
from PIL import Image, ImageFilter


def _value(x, upper):
    if (isinstance(x, bool) or not isinstance(x, Real)
            or not math.isfinite(x) or not 0 <= x <= upper):
        raise ValueError(f"expected a finite value in [0, {upper}]")


@dataclass(frozen=True)
class Controls:
    drive: float
    chroma: float
    bend: float
    sync: float
    decay: float
    noise: float
    mix: float

    def __post_init__(self):
        for v in vars(self).values():
            _value(v, 100)

    def gesture(self, x=0., y=0.):
        """Apply a normalized momentary pad to the base, never to its last result."""
        _value(x, 1)
        _value(y, 1)
        return replace(self, bend=self.bend + x * (100 - self.bend),
                       chroma=self.chroma + y * (100 - self.chroma))


PRESETS = MappingProxyType({
    "MONITOR": Controls(24, 55, 1, 2, 20, 4, 86),
    "TAPE": Controls(34, 63, 11, 22, 17, 24, 96),
    "ACID": Controls(46, 74, 35, 41, 38, 9, 94),
})


def _soften(data, radius):
    src = Image.fromarray(np.clip(data, 0, 255).astype(np.uint8))
    return np.asarray(src.filter(ImageFilter.BoxBlur(radius)), dtype=np.float32)


def _displace(frame, offset):
    """Subpixel horizontal sweep. Clamp at the edges rather than wrapping."""
    h, w = frame.shape[:2]
    whole = np.floor(offset)
    alpha = (offset - whole)[:, None, None]
    x0 = whole.astype(np.int32)[:, None] + np.arange(w+1, dtype=np.int32)
    np.clip(x0, 0, w-1, out=x0)
    a = frame[np.arange(h)[:, None], x0].astype(np.float32)
    return a[:, :-1] + (a[:, 1:] - a[:, :-1]) * alpha


def _signal(frame, t, style, controls):
    h, w = frame.shape[:2]
    drive, chroma = controls.drive / 100, controls.chroma / 100
    bend, sync = controls.bend / 100, controls.sync / 100
    y = np.arange(h, dtype=np.float32)
    u = y / h
    wave = np.sin(u * 16.7 + t * 1.25 + sync * 3 * np.sin(u * 32 - t))
    fine = np.sin(u * 104 - t * 2.3 + 2 * wave)
    slip = np.exp(-((u - (.5 + .38 * math.sin(.9*t))) / .043) ** 2)
    offset = w * (.061 * bend * wave + .022 * bend * fine + .058 * sync * slip)
    rgb = _displace(frame, offset)
    luma = rgb[:, :, 0]*.299 + rgb[:, :, 1]*.587 + rgb[:, :, 2]*.114
    light = luma[:, :, None]
    if style == 'MONITOR':
        # A weak three-column aperture grille and highlights diffused on the glass.
        mask = (np.arange(w)[:, None] % 3 == np.arange(3)).astype(np.float32)
        rgb = light + (rgb-light) * (2*chroma)
        glow = _soften(np.maximum(luma-138, 0), max(1, w/145))
        rgb += .32 * glow[:, :, None]
        rgb *= .954 + .112 * mask[None, :, :]
    elif style == 'TAPE':
        # Let the color information lag behind detail. Keep the luminance edge.
        soft = _soften(rgb, max(1, w/105))
        shift = min(w-1, max(1, round(w * (.004 + .012*sync))))
        soft[:, shift:] = soft[:, :-shift].copy()
        soft[:, :shift] = soft[:, shift:shift+1]
        grey = soft[:, :, :1]*.299 + soft[:, :, 1:2]*.587 + soft[:, :, 2:]*.114
        rgb = .8*light + .2*grey + (soft-grey) * (2*chroma)
    else:
        # Phase-map brightness and warped columns through a continuous palette.
        # Retain a luminance floor for shadows and the original edges of the subject.
        col = np.arange(w, dtype=np.float32)[None, :] / w
        phase = (col - .5 + offset[:, None]/w) * (49 + 17*bend)
        phase += 8.2*luma/255 + .45*wave[:, None] + .65*t
        # Three ink-like poles keep the field electric blue and violet with
        # high-luminance lime bands. Preserve original dark edges.
        hue = np.sin(phase)
        green = np.clip((luma / 255 - .58 + .17*hue)*6, 0, 1)
        pink = np.clip(.42+.83*hue, 0, 1)
        neon = np.empty_like(rgb)
        neon[:, :, 0] = (.07 + .9*pink)*(1-green) + .36*green
        neon[:, :, 1] = .06 + .91*green + .13*(1-pink)
        neon[:, :, 2] = (1-.23*pink)*(1-.96*green)
        colored = neon * np.minimum(270, light * 2.14) + np.maximum(light-224, 0)*.44
        rgb = rgb*(1-chroma) + colored*chroma
    rgb = (rgb - 85) * (1 + drive*.52) + 85
    stripe = {'MONITOR': .19, 'TAPE': .09, 'ACID': .13}[style]
    rgb[1::2] *= (1-stripe)
    if controls.noise:
        rng = np.random.default_rng(int(t*30))
        rgb += rng.standard_normal((h, w, 1), dtype=np.float32) * (controls.noise*.27)
    return np.clip(rgb, 0, 255, out=rgb)


class Analog:
    """Private, serial frame processor. Only one previous picture is retained."""
    def __init__(self):
        self.clear()

    def clear(self):
        self._prev = self._key = self._t = None

    def render(self, frame, t, *, source, preset, controls=None, bypass=False, cut=False):
        try:
            if not (isinstance(frame, np.ndarray) and frame.dtype == np.uint8
                    and frame.ndim == 3 and frame.shape[2] == 3
                    and 2 <= frame.shape[0] <= 1080 and 2 <= frame.shape[1] <= 1920):
                raise ValueError("expected uint8 RGB up to 1920 x 1080")
            if not isinstance(source, str) or not source.strip() or preset not in PRESETS:
                raise ValueError("unknown preset or empty source")
            _value(t, 1e9)
            if type(bypass) is not bool or type(cut) is not bool:
                raise ValueError("flags must be booleans")
            c = PRESETS[preset] if controls is None else controls
            if not isinstance(c, Controls):
                raise ValueError("invalid controls")
            if bypass or not c.mix:
                self.clear()
                return frame.copy()
            key = (source, preset, frame.shape)
            if cut or self._key != key or not 0 < t-self._t <= .125:
                self.clear()
            rgb = _signal(frame, t, preset, c)
            if self._prev is not None and c.decay:
                amount = (.78*c.decay/100) ** max(.5, (t-self._t)*30)
                rgb += (self._prev-rgb)*amount
            self._prev, self._key, self._t = rgb, key, t
            return np.rint(frame + (rgb-frame)*(c.mix/100)).clip(0, 255).astype(np.uint8)
        except Exception:
            self.clear()
            raise


class Pad:
    """Local control state. A UI should release on pointer-up, cancel or loss of focus."""
    def __init__(self, preset='MONITOR'):
        self.select(preset)

    def select(self, preset):
        if preset not in PRESETS:
            raise ValueError("unknown preset")
        self.preset = preset
        self.reset()

    def reset(self):
        self.base = PRESETS[self.preset]
        self.release()

    def adjust(self, **settings):
        self.base = replace(self.base, **settings)

    def move(self, x, y):
        _value(x, 1)
        _value(y, 1)
        self.xy = x, y

    def release(self):
        self.xy = (0., 0.)

    @property
    def current(self):
        return self.base.gesture(*self.xy)
