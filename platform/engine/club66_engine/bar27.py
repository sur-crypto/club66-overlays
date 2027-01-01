"""The bar (Director, 31 Dec 2026): a 32 px paper band along the bottom of a set's picture, in micro meta, crawling
right to left. Each pass carries:
- the lead: what is on screen when it needs saying (a camera picture's credit, a stock clip's required credit, or
  our own archive footage's label: visuals.bar_lead);
- one slot, in turn: the edition, then now playing and the next set;
- between pieces of type a micro dot, or the CLUB66 logo, black, turning a full 360 degrees once a bar (2 s at
  120 BPM). One logo on screen at a time (Director, 1 Jan 2027): a logo goes in only where the last one is at least
  a screen's width behind.

The lead changes the moment the picture cuts (cut=True: the band starts again from its left edge with the new lead
whole on screen), never waiting to crawl in: a camera picture is never on air without its credit in view. Other
changes (the minutes in "15 MIN AGO", a new next set) arrive with the next pass.

Frames are made on demand (frame(now)) from pieces drawn once: no per-frame type rendering. Thread-safe: the engine
calls frame() from the bar's clock-paced pipeline and set_content() from its main loop."""
from __future__ import annotations

import math
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import cards as C
from . import cards27

W, H = 1920, 32                 # the band: micro meta's tab height (8 above and below, on the 8 px baseline)
Y = 1080 - H                    # its place in the frame
SPEED = 80                      # px a second: slow enough to read micro meta
TURN_S = 2.0                    # one turn of the logo a bar at 120 BPM
GAP = 40                        # between a piece of type and the logo
LOGO_H = 26
PAPER, INK = cards27.PAPER, cards27.INK


class Bar:
    def __init__(self, logo: Path, fps: int = 30):
        self.fps = fps
        mark = Image.open(logo).convert("RGBA")
        self.logo_w = round(mark.width * LOGO_H / mark.height)
        mask = mark.getchannel("A").resize((self.logo_w, LOGO_H), Image.LANCZOS)
        ink = Image.new("RGBA", (self.logo_w, LOGO_H), (*INK, 0))
        ink.putalpha(mask)                                             # black, front and back (Director, 31 Dec)
        n = max(2, round(TURN_S * fps))
        self._turn = []                                                # one frame per frame of the turn: (rgb, alpha)
        for i in range(n):
            w = max(1, round(self.logo_w * abs(math.cos(2 * math.pi * i / n))))
            a = np.asarray(ink.resize((w, LOGO_H), Image.LANCZOS), dtype=np.float32)
            self._turn.append((a[..., :3], a[..., 3:4] / 255.0))
        self._text: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()
        self.pieces: list[tuple] = []          # ("text", x, array) | ("logo", x), x along the strip
        self.end = 0.0                         # where the strip's next piece goes
        self._last_logo = -1e9                 # where the last logo went (one on screen at a time)
        self.t0: float | None = None
        self.lead: str | None = None
        self.slots: list[str] = []
        self._slot_i = 0

    # -- content
    def set_content(self, lead: str | None, slots: list[str], now: float, cut: bool = False) -> None:
        """What the bar says from now. cut: the picture changed, so the band starts again with the new lead whole on
        screen at its left edge; otherwise the new words arrive with the next pass."""
        slots = [s for s in (slots or []) if s and s.strip()] or ["CLUB66.TV"]
        with self._lock:
            self.lead, self.slots = (lead.strip() if lead and lead.strip() else None), slots
            if self.t0 is None:
                self.t0 = now
            if cut or not self.pieces:
                off = self._offset(now)
                self.pieces, self.end, self._last_logo = [], off, -1e9
                self._fill(off)

    def _offset(self, now: float) -> float:
        return (now - (self.t0 if self.t0 is not None else now)) * SPEED

    def _draw_text(self, text: str) -> np.ndarray:
        key = " ".join(text.split()).upper()
        if key not in self._text:
            if len(self._text) > 64:
                self._text.clear()
            ln = cards27.Line(key, cards27.MICRO)
            w = int(math.ceil(ln.ink_w)) + 2
            big = Image.new("RGB", (w * C.S, H * C.S), PAPER)
            ln.draw(ImageDraw.Draw(big), 1, (H + ln.cap) / 2, INK)
            self._text[key] = np.asarray(big.resize((w, H), Image.LANCZOS))
        return self._text[key]

    def _unit(self) -> list:
        """One pass: [lead, slot], or [slot] with no lead; a separator follows each piece (_fill)."""
        slot = self.slots[self._slot_i % len(self.slots)]
        self._slot_i += 1
        return [self.lead, slot] if self.lead else [slot]

    def _fill(self, off: float) -> None:
        """Pieces up to a screen ahead of the visible window; those that have crawled off the left are dropped. After
        each piece of type: the logo if the last logo is a screen's width behind (so two are never on screen at
        once), else a micro dot."""
        while self.end < off + W + 400:
            for part in self._unit():
                arr = self._draw_text(part)
                self.pieces.append(("text", self.end, arr))
                self.end += arr.shape[1]
                if self.end + GAP - self._last_logo >= W + self.logo_w:
                    self._last_logo = self.end + GAP
                    self.pieces.append(("logo", self._last_logo))
                    self.end += self.logo_w + 2 * GAP
                else:
                    dot = self._draw_text("·")
                    self.pieces.append(("text", self.end + GAP, dot))
                    self.end += dot.shape[1] + 2 * GAP
        self.pieces = [p for p in self.pieces if p[1] + (p[2].shape[1] if p[0] == "text" else self.logo_w) > off]

    # -- frames
    def frame(self, now: float) -> bytes:
        """The band at this moment, RGBA (W x H), opaque."""
        with self._lock:
            if self.t0 is None:
                self.t0 = now
            off = self._offset(now)
            self._fill(off)
            band = np.empty((H, W, 3), np.uint8)
            band[:] = PAPER
            o = int(off)
            for p in self.pieces:
                if p[0] != "text":
                    continue
                x0, arr = int(p[1]) - o, p[2]
                a, b = max(0, x0), min(W, x0 + arr.shape[1])
                if a < b:
                    band[:, a:b] = arr[:, a - x0:b - x0]
            rgb, al = self._turn[int((now - self.t0) * self.fps) % len(self._turn)]
            for p in self.pieces:
                if p[0] != "logo":
                    continue
                x0 = int(p[1]) - o + (self.logo_w - rgb.shape[1]) // 2
                a, b = max(0, x0), min(W, x0 + rgb.shape[1])
                if a < b:
                    y0 = (H - LOGO_H) // 2
                    seg = band[y0:y0 + LOGO_H, a:b].astype(np.float32)
                    k = al[:, a - x0:b - x0]
                    band[y0:y0 + LOGO_H, a:b] = (rgb[:, a - x0:b - x0] * k + seg * (1 - k)).astype(np.uint8)
        out = np.empty((H, W, 4), np.uint8)
        out[..., :3] = band
        out[..., 3] = 255
        return out.tobytes()

    def visible_text(self, now: float) -> list[str]:
        """The type wholly or partly on screen now, left to right (for tests and the console)."""
        with self._lock:
            off = self._offset(now)
            self._fill(off)
            keys = {id(v): k for k, v in self._text.items()}
            return [keys.get(id(p[2]), "") for p in self.pieces if p[0] == "text" and p[1] < off + W and p[1] + p[2].shape[1] > off]
