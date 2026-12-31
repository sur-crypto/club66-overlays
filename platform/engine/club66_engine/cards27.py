"""The 2027 looks (Fog, Window, Spectrum) on air: the artist card, "Next set", Up next, the partner credit and the camera
credit, drawn as the design system in station/sets/sets.html sets them (see station/sets/README.md):

- one grid: 96 px title-safe margins; type placed by its ink, measured from the drawn letter, not by its box;
- one padding rule: type hugs its tab, 16 px above and below (heights rounded up to the 8 px baseline), 24 px at
  the side; tabs bleed off the frame edge they are anchored to;
- the black-and-white TWO YEARS type rules and only those: Helvetica Neue Bold, one weight, for every line (names
  -0.035 em; labels 24 px, -0.01 em; meta 30 px, -0.02 em); all capitals, except a partner's own lettering. Where
  Helvetica Neue is not licensed for this machine, TeX Gyre Heros Bold (URW's Helvetica, free); Inter last (FACE);
  word spaces kept full width under the tight tracking, letter by letter as cards.render_red draws;
- paper, ink and the #024 blue. No scrim and no halo: the tabs carry the contrast over any picture.

The cards are still images; the engine brings them on with its own fade and short slide in from the edge they are
anchored to (Programme._show_layer), so a tab that bleeds off the edge never shows its end.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from . import cards as C

LOOKS27 = C.LOOKS27

PAPER = (247, 247, 244)
INK = (11, 11, 12)
BLUE = (28, 43, 230)                 # the #024's blue, #1C2BE6
WHITE = (255, 255, 255)
SPECTRUM = BLUE                      # Spectrum's edition colour: it opens on the #024's own blue

M, RIGHT = 96, 1920 - 96             # title-safe lines (frame px)
PAD_Y, PAD_X, BASE = 16, 24, 8
RULE_H = 8
NAME_MAX = {"left": 1180, "right": 980, "next": 960}   # Next set: clear of Spectrum's foot step (x 1118 and up)
UPNEXT_BOTTOM = 1080 - M             # the artist card's baseline: the engine hides the corner bug while Up next is on

# (font, size px, tracking em)
MICRO = ("Bold", 18, 0.0)              # micro meta: the camera credit (Director, 31 Dec). Tracking 0 ("less
                                       # kerning": +0.04 was too open)
MICRO_PAD = (8, 12)                    # (above and below, at the side): micro meta's tabs hug their type ("less
                                       # border on the box", Director, 31 Dec); still on the 8 px baseline
LABEL = ("Bold", 24, -0.01)
META = ("Bold", 30, -0.02)
LINE = ("Bold", 52, -0.02)
NAME = ("ExtraBold", 96, -0.035)       # the TWO YEARS card's name (cards.render_red); Up next's is 52 (render_upnext)
UPNEXT_NAME = 52


def palette(style: str) -> dict:
    """Tab colours per look: (fill, ink) for the label and meta tabs, the name tab, and the rule under the name."""
    if style == "window":
        return {"label": (BLUE, WHITE), "name": (PAPER, INK), "meta": (BLUE, WHITE), "rule": None}
    if style == "spectrum":
        return {"label": (SPECTRUM, WHITE), "name": (PAPER, INK), "meta": (PAPER, INK), "rule": SPECTRUM}
    return {"label": (PAPER, INK), "name": (PAPER, INK), "meta": (PAPER, INK), "rule": BLUE}       # fog


_INK: dict = {}


def _glyph_ink(font, ch: str) -> tuple[int, int, int, int]:
    """A letter's ink box from its pen position on the baseline, from the rendered glyph (Pillow's getbbox starts at
    the pen, not the ink: H's side bearing was missing, 4 px at 88 px)."""
    key = (font.path, font.size, ch)
    if key not in _INK:
        mask, (ox, oy) = font.getmask2(ch, mode="L", anchor="ls")
        bb = mask.getbbox() or (0, 0, 0, 0)
        _INK[key] = (ox + bb[0], oy + bb[1], ox + bb[2], oy + bb[3])
    return _INK[key]


# The face: a licensed Helvetica Neue Bold where CLUB66 installs one (CLUB66_HELVETICA_BOLD=<path>[:<index in a .ttc>]),
# else TeX Gyre Heros Bold (Ubuntu fonts-texgyre), else Inter Bold. One weight for every line, as TWO YEARS.
FACE_CANDIDATES = [
    "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyreheros-bold.otf",
    "/usr/share/fonts/opentype/tex-gyre/texgyreheros-bold.otf",
]


def _face_path() -> tuple[str | None, int]:
    import os
    env = os.environ.get("CLUB66_HELVETICA_BOLD", "")
    if env:
        path, _, idx = env.partition(":")
        if os.path.exists(path):
            return path, int(idx or 0)
    for p in FACE_CANDIDATES:
        if os.path.exists(p):
            return p, 0
    return None, 0


FACE = _face_path()


def _face(size_px: float):
    from PIL import ImageFont
    path, idx = FACE
    if path is None:
        return C._font("Bold", size_px)
    return ImageFont.truetype(path, max(1, round(size_px * C.S)), index=idx)


class Line:
    """One line of type, laid out letter by letter at the supersampled scale (cards.S): its ink, measured from the
    glyphs, and its cap height. Positions are in frame px."""

    def __init__(self, text: str, spec: tuple, size: float | None = None, display: bool = False):
        weight, px, em = spec
        self.size = size or px
        self.font = _face(self.size)                                  # one face, one weight (FACE)
        self.text, self.track = text, em * self.size
        S = C.S
        x, self.pens, lo, hi, up, down = 0.0, [], math.inf, -math.inf, 0.0, 0.0
        for ch in text:
            self.pens.append(x)
            if ch != " ":
                b = _glyph_ink(self.font, ch)
                lo, hi, up, down = min(lo, x + b[0]), max(hi, x + b[2]), max(up, -b[1]), max(down, b[3])
            x += self.font.getlength(ch) + (0 if ch == " " else self.track * S)
        self.ink_l, self.ink_r = lo / S, hi / S                      # from the pen's start
        self.up, self.down = up / S, down / S                         # ink above and below the baseline (accents, Q, J)
        self.cap = -_glyph_ink(self.font, "H")[1] / S

    @property
    def ink_w(self) -> float:
        return self.ink_r - self.ink_l

    def draw(self, d: ImageDraw.ImageDraw, ink_left: float, baseline: float, fill, ox: float = 0, oy: float = 0) -> None:
        """Draw with the ink starting at ink_left and the baseline at baseline (frame px); (ox, oy): the layer's place."""
        S = C.S
        x0 = (ink_left - self.ink_l - ox) * S
        for ch, p in zip(self.text, self.pens):
            d.text((x0 + p, (baseline - oy) * S), ch, font=self.font, fill=(*fill, 255), anchor="ls")


def _pitch(lines: list[Line]) -> float:
    """Baseline to baseline: the design's 0.86 em, or more where an accent on the lower line or a descender on the
    upper one would come within 0.06 em of the other (AÏSHA under CHANDLER)."""
    if len(lines) < 2:
        return 0.86 * lines[0].size
    size = lines[0].size
    return max(0.86 * size, max(a.down + b.up + 0.06 * size for a, b in zip(lines, lines[1:])))


def _tab_h(block_h: float, pad_y: float = PAD_Y) -> int:
    return int(math.ceil((block_h + 2 * pad_y) / BASE) * BASE)


def _pad(row: tuple) -> tuple[float, float]:
    """A tab's padding: the system's rule (16 above and below, 24 at the side), or the row's own (micro meta)."""
    return row[3] if len(row) > 3 and row[3] else (PAD_Y, PAD_X)


def _name_lines(name: str, side: str, size: float = NAME[1]) -> list[Line]:
    width = lambda t, px: Line(t, NAME, px, display=True).ink_w
    lines, px = C.name_lines(name, width, size, NAME_MAX[side])
    return [Line(t, NAME, px, display=True) for t in lines]


def _stack(rows: list[tuple], side: str, bottom: float | None = None, top: float | None = None) -> list[dict]:
    """Tabs stacked edge to edge, each hugging its type; anchored at the bottom (cards) or the top (credits).
    rows: (lines, fill, ink) for a tab of type, or ("rule", colour, width_of_row_above) for the rule."""
    heights = []
    for r in rows:
        if r[0] == "rule":
            heights.append(RULE_H)
            continue
        lines = r[0]
        heights.append(_tab_h(lines[0].cap + _pitch(lines) * (len(lines) - 1), _pad(r)[0]))
    y = (bottom - sum(heights)) if bottom is not None else top
    out = []
    for r, h in zip(rows, heights):
        out.append({"row": r, "y": y, "h": h})
        y += h
    return out


def _paint(layer: Image.Image, tabs: list[dict], side: str, ox: float, oy: float) -> None:
    """Fill each tab from the frame edge to 24 px past its type's ink, and set its type on the title-safe line."""
    S = C.S
    d = ImageDraw.Draw(layer)
    frame_edge = 0 if side == "left" else 1920
    far_of = {}
    for i, t in enumerate(tabs):
        r = t["row"]
        if r[0] == "rule":
            continue
        lines = r[0]
        if side == "left":
            far_of[i] = M + max(ln.ink_w for ln in lines) + _pad(r)[1]
        else:
            far_of[i] = RIGHT - max(ln.ink_w for ln in lines) - _pad(r)[1]
    for i, t in enumerate(tabs):
        r = t["row"]
        if r[0] == "rule":
            far = far_of[i - 1]                          # the rule is as wide as the name's tab above it
            fill = r[1]
        else:
            far, fill = far_of[i], r[1]
        a, b = sorted((frame_edge, far))
        d.rectangle([round((a - ox) * S), round((t["y"] - oy) * S), round((b - ox) * S) - 1, round((t["y"] + t["h"] - oy) * S) - 1],
                    fill=(*fill, 255))
        if r[0] == "rule":
            continue
        lines, ink = r[0], r[2]
        pitch = _pitch(lines)
        block = lines[0].cap + pitch * (len(lines) - 1)
        base = t["y"] + (t["h"] - block) / 2 + lines[0].cap
        for k, ln in enumerate(lines):
            left = M if side == "left" else RIGHT - ln.ink_w
            ln.draw(d, left, base + k * pitch, ink, ox, oy)


def _render(rows: list[tuple], side: str, layer_xy: tuple[int, int], layer_h: int, bottom=None, top=None) -> Image.Image:
    S = C.S
    W = C.CANVAS_W
    layer = Image.new("RGBA", (W * S, layer_h * S), (0, 0, 0, 0))
    _paint(layer, _stack(rows, side, bottom, top), side, *layer_xy)
    return layer.resize((W, layer_h), Image.LANCZOS)


def _small(text: str, spec=META) -> list[Line]:
    return [Line(" ".join(text.split()).upper(), spec)]


def render_card27(name: str, sub: str, label: str = "Now playing", visual: str | None = None, style: str = "fog") -> Image.Image:
    """The artist card, and "Next set" over the station screens: a stepped stack bleeding from the left edge, on the
    card canvas (frame 0, 540; cards.CANVAS_W x CANVAS_H). Label tab, name tab (one line, or two as cards.name_lines
    breaks it), the rule (Fog, Spectrum), then a meta tab each for the visuals credit and the sub-line."""
    p = palette(style)
    nxt = (label or "").strip().lower() == "next set"
    # Next set is shown only over the Intermission screen, where viewers wait for it: its label and its time are set
    # larger (30 and 52 px, the screens' own line) so the countdown reads on a phone; its name stays clear of the
    # screens' own blocks. The intermission screens leave it the lower left (station/sets: NEXT_TOP).
    rows = [(_small(label or "Now playing", META if nxt else LABEL), *p["label"]),
            (_name_lines(name.strip().upper(), "next" if nxt else "left"), *p["name"])]
    if p["rule"]:
        rows.append(("rule", p["rule"]))
    if visual:
        rows.append((_small(f"Visuals {visual}"), *p["meta"]))
    if sub and sub.strip():
        rows.append((_small(sub, LINE if nxt else META), *p["meta"]))
    return _render(rows, "left", (C.CANVAS_X, C.CANVAS_Y), C.CANVAS_H, bottom=1080 - M)


def render_upnext27(name: str, when: str, style: str = "fog") -> Image.Image:
    """Up next: the card's stack mirrored at the right edge (the canvas at frame 1920 - CANVAS_W, CANVAS_Y), its foot
    above the corner bug's place."""
    p = palette(style)
    rows = [(_small("Up next", LABEL), *p["label"]), (_name_lines(name.strip().upper(), "right", UPNEXT_NAME), *p["name"])]
    if p["rule"]:
        rows.append(("rule", p["rule"]))
    if when and when.strip():
        rows.append((_small(when), *p["meta"]))
    return _render(rows, "right", (1920 - C.CANVAS_W, C.CANVAS_Y), C.CANVAS_H, bottom=UPNEXT_BOTTOM)


def render_credit27(disclosure: str, name: str, url: str = "", style: str = "fog") -> Image.Image:
    """Partner credit, top right (the sponsor layer, frame 1920 - CANVAS_W, 48): the disclosure always with the name
    (Partner Marks 02), the brand's own lettering kept ('+s' stays '+s'), an optional short web address."""
    p = palette(style)
    rows = [(_small(disclosure or "Partner", LABEL), *p["label"]), ([Line(" ".join(name.split()), LINE)], *p["name"])]
    if url and url.strip():
        rows.append(([Line(url.strip().lower(), LABEL)], *p["meta"]))
    return _render(rows, "right", (1920 - C.CANVAS_W, SPONSOR_Y), C.TOP_LAYER_H, top=M)


_WHEN = ("Recorded", "Still", "Near-live", "Time-lapse")


def split_when(line: str) -> tuple[str, str]:
    """visuals.camera_caption's second line ("<credit> · <when>") as (credit, when). The when starts with one of its
    four words, so a credit that has a " · " of its own stays whole."""
    line = " ".join(str(line).split())
    if line.startswith(_WHEN):
        return "", line
    k = line.find(" · ")
    while k != -1:
        if line[k + 3:].startswith(_WHEN):
            return line[:k], line[k + 3:]
        k = line.find(" · ", k + 3)
    return line, ""


def render_camera27(place: str, line: str, style: str = "fog") -> Image.Image:
    """The camera credit, top left (the caption layer, frame 0, 0), in micro meta (Director, 31 Dec: "the date and time
    of the clips should be micro meta"): the place, then the operator's credit and when it was filmed. A rights
    condition, so each line sits on its own tab and reads over bright sky or concrete."""
    # A footnote, so all of it is micro meta: as first drawn (30 and 24 px tabs) it was 673 x 112 px, a third of the
    # frame's width ("this is huge onscreen", Director, 31 Dec). Two stepped tabs: the place, then the credit with
    # the date and time.
    p = palette(style)
    credit, when = split_when(line)
    rows = [(_small(str(place)[:60], MICRO), *p["name"], MICRO_PAD)]
    tail = " · ".join(x for x in (credit[:60], when[:60]) if x)
    if tail:
        rows.append((_small(tail, MICRO), *p["label"], MICRO_PAD))
    return _render(rows, "left", (0, 0), C.TOP_LAYER_H, top=M)


SPONSOR_Y = 48
