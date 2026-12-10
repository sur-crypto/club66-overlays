"""Chromatic Signal: the station's own visualizer (North Star addendum 05). A selectable picture-only input,
visual:signal, in the independent visual lane: a guest VJ or any clip replaces it, an operator previews, takes or
leaves it like any input, and it never touches sound, routing, the safety delay or emergency controls.

Broad, softly blended colour fields drift slowly; the programme's smoothed loudness gently widens and brightens
them (slow attack, slower release: never one flash per kick). Silence decays to a calm idle field. Drawn small
(320 x 180) with numpy and scaled up by the pipeline: soft gradients scale without loss, and the cost stays low.
"""
from __future__ import annotations

import math
import threading
import time

import numpy as np

W, H, FPS = 320, 180, 30

# Study palettes (addendum 05: suggestions for review, not approved colours). Each: ground + three fields.
PALETTES = {
    # Colourful (default first): bright, saturated fields that fill the frame.
    "sunset_bloom": [(120, 40, 90), (255, 94, 120), (255, 170, 70), (150, 80, 230)],
    "lagoon": [(10, 80, 110), (0, 200, 200), (120, 240, 170), (40, 110, 255)],
    "aurora": [(20, 40, 90), (60, 230, 150), (220, 70, 220), (70, 150, 255)],
    "citrus": [(200, 70, 40), (255, 200, 40), (255, 110, 150), (255, 140, 60)],
    "candy": [(150, 120, 255), (255, 140, 200), (120, 220, 255), (255, 220, 160)],
    "pacific_dusk": [(60, 40, 120), (120, 80, 220), (255, 120, 110), (255, 200, 130)],
    # Darker studies, kept as choices.
    "marine_haze": [(16, 22, 28), (58, 78, 92), (104, 160, 170), (196, 206, 210)],
    "spectral_field": [(8, 6, 10), (92, 48, 150), (210, 140, 52), (60, 30, 90)],
    "monochrome": [(6, 6, 6), (70, 70, 70), (150, 150, 150), (220, 220, 220)],
}
LABELS = {"sunset_bloom": "Sunset bloom", "lagoon": "Lagoon", "aurora": "Aurora", "citrus": "Citrus", "candy": "Candy",
          "pacific_dusk": "Pacific dusk", "marine_haze": "Marine haze (dark)", "spectral_field": "Spectral field (dark)",
          "monochrome": "Monochrome", "custom": "Custom colours"}
DEFAULT = "sunset_bloom"

_BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0 - 0.47)


class Field:
    """Pure renderer: (time, envelope) -> RGB frame. No GStreamer, so it is testable and measurable."""

    def __init__(self, palette: str = DEFAULT, intensity: float = 0.5, speed: float = 1.0, seed: int = 66):
        self.palette, self.intensity, self.speed = palette, intensity, speed
        self.custom: list[tuple[int, int, int]] | None = None     # operator's own three colours (+ a ground from them)
        rng = np.random.default_rng(seed)
        self.phase = rng.uniform(0, 2 * math.pi, size=(3, 4))
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        self.x, self.y = x / W, y / H
        self.dither = np.tile(_BAYER, (H // 4 + 1, W // 4 + 1))[:H, :W, None]

    def render(self, t: float, env: float) -> np.ndarray:
        """env: 0 (silence) .. 1 (loud), already smoothed."""
        cols = np.array(self.custom if self.palette == "custom" and self.custom else PALETTES.get(self.palette, PALETTES[DEFAULT]),
                        dtype=np.float32)
        ground, fields = cols[0], cols[1:]
        t *= 0.05 * self.speed                                     # slow drift: one wander every ~20 s
        out = (np.broadcast_to(ground, (H, W, 3)) * 0.25).astype(np.float32)
        weight_total = np.full((H, W, 1), 0.25, dtype=np.float32)   # the ground colour fills between fields
        lift = 1.0 + 0.35 * self.intensity * env                    # louder: fields widen a little
        for i in range(3):
            p = self.phase[i]
            cx = (0.2 + 0.3 * i) + 0.22 * math.sin(t * (0.7 + 0.13 * i) + p[0]) * math.cos(t * 0.31 + p[1])   # each field keeps its own third
            cy = 0.5 + 0.30 * math.sin(t * (0.53 + 0.11 * i) + p[2])
            r = (0.26 + 0.06 * math.sin(t * 0.9 + p[3])) * lift
            d2 = ((self.x - cx) * 1.78) ** 2 + (self.y - cy) ** 2      # 16:9 aspect
            w = np.exp(-d2 / (2 * r * r))[..., None]
            out += w * fields[i]
            weight_total += w
        img = out / weight_total
        img *= 0.82 + 0.18 * self.intensity * env                   # restrained brightness response
        return np.clip(img, 0, 255).astype(np.uint8)


class Envelope:
    """Smoothed programme loudness, 0..1: slow attack (~0.6 s), slower release (~2.5 s); quiet = 0."""

    def __init__(self):
        self.value = 0.0

    def update(self, level_db: float | None, dt: float) -> float:
        target = 0.0 if level_db is None else min(1.0, max(0.0, (level_db + 40.0) / 30.0))   # -40..-10 dBFS
        tau = 0.6 if target > self.value else 2.5
        self.value += (target - self.value) * min(1.0, dt / tau)
        return self.value


def signal_description(sinks: str) -> str:
    return (f"appsrc name=src is-live=true do-timestamp=true format=time block=false "
            f"caps=video/x-raw,format=RGB,width={W},height={H},framerate={FPS}/1,pixel-aspect-ratio=1/1 ! "
            f"queue max-size-buffers=4 leaky=downstream ! identity name=vtap ! {sinks}")


class Driver:
    """Pushes frames into the source's appsrc at 30 fps from its own thread (never the main loop)."""

    IDLE_FPS = 2          # not on air, on preview or fading in: just enough for its thumbnail

    def __init__(self, source, level=lambda: None, active=lambda: True):
        self.source, self.level, self.active = source, level, active
        self.field = Field()
        self.env = Envelope()
        self._stop = threading.Event()
        self._thread = None
        self.render_ms = 0.0

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="chromatic-signal")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        from gi.repository import Gst
        t0 = last = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            try:
                period = 1.0 / (FPS if self.active() else self.IDLE_FPS)
            except Exception:
                period = 1.0 / FPS
            env = self.env.update(self.level(), now - last)
            last = now
            a = time.perf_counter()
            frame = self.field.render(now - t0, env)
            self.render_ms = self.render_ms * 0.95 + (time.perf_counter() - a) * 1000 * 0.05
            pipe = self.source.pipeline
            src = pipe.get_by_name("src") if pipe is not None else None
            if src is not None:
                src.emit("push-buffer", Gst.Buffer.new_wrapped(frame.tobytes()))
            self._stop.wait(max(0.0, period - (time.monotonic() - now)))


def custom_palette(hexes: list[str]) -> list[tuple[int, int, int]]:
    """Three #rrggbb colours -> ground + three fields. The ground is a deeper mix of the three, so the frame stays
    colour, never black. Raises ValueError on anything else."""
    if not isinstance(hexes, list) or len(hexes) != 3:
        raise ValueError("three colours")
    cols = []
    for h in hexes:
        h = str(h).strip().lstrip("#")
        if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise ValueError("colours as #rrggbb")
        cols.append(tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)))
    ground = tuple(int(sum(c[i] for c in cols) / 3 * 0.55) for i in range(3))
    return [ground, *cols]
