"""Now Playing artist cards, drawn by the engine for any artist name.

A direct translation of the card in club66-card-*.html (repo root): same layout,
sizes, letter-spacing and opacities, in Inter (what 'Helvetica Neue' resolves to
on the server; Ubuntu package fonts-inter). Drawn at 2x and scaled down for clean
edges. Needs Pillow (python3-pil).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

INK = (233, 228, 218)
BG = (6, 6, 6, 255)
FONT_DIRS = [Path("/usr/share/fonts/opentype/inter"), Path("/usr/share/fonts/truetype/inter")]
S = 2                                     # supersampling factor

# Card geometry in CSS pixels (from the overlay's stylesheet).
LEFT, BOTTOM = 80, 72
LOGO_PAD_X, LOGO_PAD_Y, LOGO_W, LOGO_OPACITY = 20, 18, 36, 0.8
BODY_PAD = (20, 32, 20, 24)               # top, right, bottom, left
GAP = 7
LABEL = dict(size=8.5, weight="Regular", tracking=0.55, opacity=0.35)
NAME = dict(size=30.0, weight="Light", tracking=0.14, opacity=1.0)
SUB = dict(size=9.5, weight="Regular", tracking=0.42, opacity=0.38)
MAX_NAME_W = 1100                         # longer names are scaled down to fit

# Fixed canvas so the compositor's caps never change when the name, or the look, does. Tall enough for the grid
# direction's cell (bottom-left, 480 x 360); the card directions sit LEFT / BOTTOM inside it, as before. 540 rather
# than 420 (24 Dec): a name on two lines needs room above it for the scrim to fade out before the canvas edge.
# Everything is anchored to the bottom (or, for the partner credit, the top), so a one-line card is unchanged.
CANVAS_H_ONE_LINE = 420
CANVAS_W, CANVAS_H = 1400, 540
# The partner credit (top right) and the camera caption (top left) are anchored to the top and never take a second
# name line: their layers stay 420 px tall, so they cost no more to draw or blend than before (review, 24 Dec).
TOP_LAYER_H = CANVAS_H_ONE_LINE
CANVAS_X, CANVAS_Y = 0, 1080 - CANVAS_H
STYLES = {"classic": "Original · Interim card", "dark": "Original · 1 Dark card", "light": "Original · 2 Light card", "grid": "Original · 3 Grid"}
MONO_DIRS = [Path("/usr/share/fonts/truetype/jetbrains-mono"), Path(__file__).resolve().parent / "fonts"]


def _over_bg(opacity: float) -> tuple[int, int, int, int]:
    """INK at an opacity, mixed over the card's own solid background (as CSS does), fully opaque."""
    return (*(round(i * opacity + b * (1 - opacity)) for i, b in zip(INK, BG[:3])), 255)


def _font(weight: str, size_px: float) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        for ext in ("otf", "ttf"):
            p = d / f"Inter-{weight}.{ext}"
            if p.exists():
                return ImageFont.truetype(str(p), max(1, round(size_px * S)))
    return ImageFont.load_default(size=max(1, round(size_px * S)))


def _mono(size_px: float) -> ImageFont.FreeTypeFont:
    """JetBrains Mono, as club66.tv sets its LOG: / TYPE: lines; Inter if the font is not installed."""
    for d in MONO_DIRS:
        p = d / "JetBrainsMono-Regular.ttf"
        if p.exists():
            return ImageFont.truetype(str(p), max(1, round(size_px * S)))
    return _font("Regular", size_px)


def _tracked_width(text: str, font, tracking_px: float) -> float:
    return sum(font.getlength(ch) for ch in text) + tracking_px * S * len(text)


def _draw_tracked(draw, x: float, top: float, text: str, font, size_px: float, tracking_px: float, opacity: float):
    """Draw text with CSS letter-spacing and line-height: 1 (box height = font size)."""
    ascent, descent = font.getmetrics()
    baseline = top + (size_px * S - (ascent + descent)) / 2 + ascent
    for ch in text:
        draw.text((x, baseline), ch, font=font, fill=_over_bg(opacity), anchor="ls")
        x += font.getlength(ch) + tracking_px * S


def render_card(name: str, sub: str, logo_path: str | Path, label: str = "Now playing", style: str = "classic",
                visual: str | None = None, kind: str = "live", date: str = "") -> Image.Image:
    """Return a CANVAS_W x CANVAS_H RGBA image to place at (CANVAS_X, CANVAS_Y). The label and sub-line
    come from the event's approved graphics package (Event Studio), else the station default."""
    if style in ("dark", "light", "grid"):
        return render_site_card(name, sub, logo_path, label, style, visual, kind, date)
    name, label, sub = name.strip().upper(), (label or "Now playing").strip().upper(), sub.upper()
    # A name too long for one line goes on two, as entered (name_lines); shrunk only past that.
    names, name_size = name_lines(name, lambda t, px: _tracked_width(t, _font(NAME["weight"], px), px * NAME["tracking"]) / S,
                                  NAME["size"], MAX_NAME_W)
    nf = _font(NAME["weight"], name_size)
    lf, sf = _font(LABEL["weight"], LABEL["size"]), _font(SUB["weight"], SUB["size"])
    rows = [(label, lf, LABEL["size"], LABEL["size"] * LABEL["tracking"], LABEL["opacity"]),
            *[(ln, nf, name_size, name_size * NAME["tracking"], NAME["opacity"]) for ln in names],
            (sub, sf, SUB["size"], SUB["size"] * SUB["tracking"], SUB["opacity"])]

    text_w = max(_tracked_width(t, f, tr) / S for t, f, _, tr, _ in rows)
    text_h = sum(sz for _, _, sz, _, _ in rows) + GAP * (len(rows) - 1)
    pt, pr, pb, pl = BODY_PAD
    card_h = pt + text_h + pb
    logo = Image.open(logo_path).convert("RGBA")
    logo_h = LOGO_W * logo.height / logo.width
    logo_col_w = LOGO_PAD_X * 2 + LOGO_W + 1          # + border-right
    body_w = 1 + pl + text_w + pr                     # border-left +
    card_w = logo_col_w + body_w

    img = Image.new("RGBA", (round(card_w * S), round(card_h * S)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, img.height], fill=BG)
    # The two 1px borders between the columns.
    x1 = (logo_col_w - 1) * S
    d.rectangle([x1, 0, x1 + S - 1, img.height], fill=_over_bg(0.12))
    d.rectangle([x1 + S, 0, x1 + 2 * S - 1, img.height], fill=_over_bg(0.18))
    # Logo, centred in its column, at 80% opacity.
    lg = logo.resize((round(LOGO_W * S), round(logo_h * S)), Image.LANCZOS)
    a = lg.getchannel("A").point(lambda v: round(v * LOGO_OPACITY))
    lg.putalpha(a)
    img.alpha_composite(lg, (round(LOGO_PAD_X * S), round((card_h - logo_h) / 2 * S)))   # blends over BG
    # Text rows.
    x = (logo_col_w + 1 + pl) * S
    y = pt * S
    for text, f, sz, tr, op in rows:
        _draw_tracked(d, x, y, text, f, sz, tr, op)
        y += (sz + GAP) * S

    card = img.resize((round(card_w), round(card_h)), Image.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    canvas.alpha_composite(card.crop((0, 0, min(card.width, CANVAS_W - LEFT), card.height)),
                           (LEFT, CANVAS_H - BOTTOM - card.height))
    return canvas


# ---------------------------------------------------------------- club66.tv's own card (docs/design/directions)
# Values from club66tv/style.css: .data padding 24; .nav-header 9px/500/0.5px in --text-date; h3 13px/400 in
# --text-main; p 11px/0.5px in --text-dim; .data-foot margin-top 18, gap 24: .date mono 10px/1px --text-date at 0.7,
# .type-tag mono 9px/1px --text-dim at 0.6; logo 25px in a cell padded 24/20; 1px --line-color; no shadow, no radius.
THEMES = {
    "dark":  dict(bg=(5, 5, 5, 255), main=(255, 255, 255), dim=0.55, date=0.35, line=0.15, ground=(5, 5, 5)),
    "light": dict(bg=(255, 255, 255, 255), main=(0, 0, 0), dim=(85, 85, 85), date=(136, 136, 136), line=(214, 214, 214),
                  ground=(255, 255, 255)),
    "grid":  dict(bg=(5, 5, 5, 219), main=(255, 255, 255), dim=0.55, date=0.35, line=0.15, ground=(5, 5, 5)),
}


def _ink(t: dict, v, extra: float = 1.0):
    """A theme colour as RGBA: a plain colour, or the main colour at an opacity over the card's ground."""
    if isinstance(v, tuple):
        rgb = v
        if extra < 1:
            rgb = tuple(round(c * extra + g * (1 - extra)) for c, g in zip(v, t["ground"]))
        return (*rgb, 255)
    a = v * extra
    return (*(round(c * a + g * (1 - a)) for c, g in zip(t["main"], t["ground"])), 255)


def _text(d, x, top, text, font, size, tracking, fill):
    ascent, descent = font.getmetrics()
    baseline = top + (size * S - (ascent + descent)) / 2 + ascent
    for ch in text:
        d.text((x, baseline), ch, font=font, fill=fill, anchor="ls")
        x += font.getlength(ch) + tracking * S


def render_site_card(name, sub, logo_path, label, style, visual, kind, date) -> Image.Image:
    t = THEMES[style]
    k = 1.6 if style == "grid" else 1.8                    # the boards' scale for 1080p
    up = lambda x: (x or "").strip().upper()
    maxw = (480 - 2 * 24 * 1.0) if style == "grid" else 1000
    # A name too long for one line goes on two, as entered (name_lines); shrunk only past that.
    names, nsz = name_lines(up(name), lambda tx, px: _tracked_width(tx, _font("Regular", px), 0) / S, 13 * k, maxw)
    ink_main = _ink(t, (255, 255, 255) if style != "light" else t["main"])
    rows = [(up(label) or "NOW PLAYING", _font("Medium", 9 * k), 9 * k, 0.5 * k, _ink(t, t["date"]), 0),
            *[(ln, _font("Regular", nsz), nsz, 0, ink_main, 8 * k if n == 0 else 0.25 * nsz) for n, ln in enumerate(names)],
            (up(sub), _font("Regular", 11 * k), 11 * k, 0.5 * k, _ink(t, t["dim"]), 6 * k)]
    if visual:
        rows += [(up(visual), _font("Regular", 13 * k), 13 * k, 0, _ink(t, (255, 255, 255) if style != "light" else t["main"]), 12 * k),
                 ("LIVE VISUALS", _font("Regular", 11 * k), 11 * k, 0.5 * k, _ink(t, t["dim"]), 6 * k)]
    foot_l = ("LOG: " + date) if date else ""
    foot_r = "TYPE: " + up(kind)
    fl, fr = _mono(10 * k), _mono(9 * k)
    pad = 24 * k
    widths = [_tracked_width(r[0], r[1], r[3]) / S for r in rows]
    foot_w = _tracked_width(foot_l, fl, k) / S + 24 * k + _tracked_width(foot_r, fr, k) / S
    text_w = max(*widths, foot_w)
    text_h = sum(r[2] + r[5] for r in rows) + 18 * k + 10 * k
    canvas = Image.new("RGBA", (CANVAS_W * S, CANVAS_H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    line = _ink(t, t["line"])

    if style == "grid":
        cw, ch = 480, 360
        x0, y0 = 0, CANVAS_H - ch
        d.rectangle([x0 * S, y0 * S, (x0 + cw) * S - 1, CANVAS_H * S - 1], fill=t["bg"])
        d.rectangle([x0 * S, y0 * S, (x0 + cw) * S - 1, y0 * S + S - 1], fill=line)              # top line
        d.rectangle([(x0 + cw - 1) * S, y0 * S, (x0 + cw) * S - 1, CANVAS_H * S - 1], fill=line)  # right line
        tx, ty = x0 + pad, CANVAS_H - pad - text_h
        inner_w = cw - 2 * pad
    else:
        logo_cell = 20 * k * 2 + 25 * k + 1
        cw = round(logo_cell + pad * 2 + text_w + 2)
        ch = round(pad * 2 + text_h + 2)
        x0, y0 = LEFT, CANVAS_H - BOTTOM - ch
        d.rectangle([x0 * S, y0 * S, (x0 + cw) * S - 1, (y0 + ch) * S - 1], fill=line)            # 1px border
        d.rectangle([(x0 + 1) * S, (y0 + 1) * S, (x0 + cw - 1) * S - 1, (y0 + ch - 1) * S - 1], fill=t["bg"])
        lx = x0 + 1 + logo_cell - 1
        d.rectangle([lx * S, (y0 + 1) * S, (lx + 1) * S - 1, (y0 + ch - 1) * S - 1], fill=line)   # cell divider
        try:
            logo = Image.open(logo_path).convert("RGBA")
            lw = round(25 * k * S); lh = round(lw * logo.height / logo.width)
            lg = logo.resize((lw, lh), Image.LANCZOS)
            solid = Image.new("RGBA", lg.size, (0, 0, 0, 255) if style == "light" else (255, 255, 255, 255))
            solid.putalpha(lg.getchannel("A"))                                                       # white (or black) mark
            canvas.alpha_composite(solid, (round((x0 + 1 + 20 * k) * S), round((y0 + 1 + 24 * k) * S)))
        except OSError:
            pass
        tx, ty = lx + 1 + pad, y0 + 1 + pad
        inner_w = text_w
    y = ty
    for text, f, sz, tr, fill, mt in rows:
        y += mt
        _text(d, tx * S, y * S, text, f, sz, tr, fill)
        y += sz
    y += 18 * k
    if foot_l:
        _text(d, tx * S, y * S, foot_l, fl, 10 * k, k, _ink(t, t["date"], 0.7) if isinstance(t["date"], tuple) else _ink(t, t["date"] * 0.7))
    rx = tx + inner_w - _tracked_width(foot_r, fr, k) / S
    _text(d, rx * S, (y + k) * S, foot_r, fr, 9 * k, k, _ink(t, t["dim"], 0.6) if isinstance(t["dim"], tuple) else _ink(t, t["dim"] * 0.6))
    return canvas.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)


def render_credit(disclosure: str, name: str) -> Image.Image:
    """Partner credit for the sponsor layer: a small, non-clickable panel in the card style, right-aligned in
    the same fixed canvas (placed top right). The disclosure is always visible with the name (Partner Marks 02)."""
    rows = [(disclosure.strip().upper(), _font(LABEL["weight"], 10.5), 10.5, 10.5 * 0.42, 0.62),
            (name.strip().upper(), _font("Regular", 15.0), 15.0, 15.0 * 0.22, 0.95)]
    text_w = max(_tracked_width(t, f, tr) / S for t, f, _, tr, _ in rows)
    pt, pr, pb, pl = 14, 22, 14, 22
    h = pt + sum(r[2] for r in rows) + GAP + pb
    w = min(CANVAS_W, pl + text_w + pr)
    img = Image.new("RGBA", (round(w * S), round(h * S)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, img.height], fill=BG)
    y = pt * S
    for text, f, sz, tr, op in rows:
        _draw_tracked(d, pl * S, y, text, f, sz, tr, op)
        y += (sz + GAP) * S
    panel = img.resize((round(w), round(h)), Image.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS_W, TOP_LAYER_H), (0, 0, 0, 0))
    canvas.alpha_composite(panel, (CANVAS_W - panel.width, 0))
    return _on_sponsor_layer(canvas)


# The sponsor layer reaches the frame's right edge (frame x 1920 - CANVAS_W), so the 2027 looks' credit tabs can bleed
# off it. The credits drawn for its old place (80 px in from the edge) move left by those 80 px: the same frame pixels.
SPONSOR_SHIFT = 80


def _on_sponsor_layer(img: Image.Image) -> Image.Image:
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img.crop((SPONSOR_SHIFT, 0, img.width, img.height)), (0, 0))
    return out


# ---------------------------------------------------------------- refined on-air cards (design pass, 11 December)
# Three refined looks for the Director to choose from. Principles:
# - the CLUB66 mark is already on air as the corner bug, so the card does not repeat it;
# - title-safe placement (96 px from the left and bottom edges), clear of Twitch's player controls;
# - legible over any picture without a heavy box.
# Type: Inter Display for the name, Inter for the sub-line, JetBrains Mono for the station meta line,
# as club66.tv uses mono for dates. One restrained accent: the live dot in station red.
# "Glass" kept by the Director (11 Dec); its fit with Design Direction 05 ("no gratuitous glass effects") is put to Sophia.
REFINED = {"line": "2.0 · Line", "glass": "2.0 · Glass", "type": "2.0 · Type"}
STYLES.update(REFINED)
SAFE_L, SAFE_B = 96, 96
# Text halo per look: (blur radius px, opacity) passes. club66.tv uses no text shadow at all, so 2.0 keeps only a
# tight edge; legibility over footage comes from the scrim (Line) or the panel (Glass). Type keeps a soft halo.
HALO = {"line": [(1.5, 0.35)], "glass": [(1.5, 0.3)], "type": [(3, 1.0), (22, 1.0)]}   # measured: the big halos added ~0.1:1
SCRIM = (235, 110)                  # Line: peak darkness (0-255) and blur radius (px)
SCRIM_FADE_REF = 118                # the tallest one-line block's top (red look, with visuals and sub-line), old canvas px

# Joiners a running order uses between artists, and only the unambiguous ones: a name that needs two lines breaks
# before one of these, so "KERRI CHANDLER / B2B AÏSHA DEVI" reads as entered. "&", "X", "+", "AND", "WITH" and
# "FEAT." are not here: they are often part of one act's name ("PLANET X", "ABOVE & BEYOND"), and breaking before
# them made "MR. / X B2B SOMEONE" look like a pairing (review, 24 Dec). Upper case, as the names are drawn.
JOINERS = {"B2B", "B3B", "B4B", "VS", "VS.", "VERSUS"}


def name_lines(name: str, width_at, size: float, max_w: float) -> tuple[list[str], float]:
    """A name as entered in the running order, on one line or two (Design Direction 07: one- and multi-contributor
    layouts that never imply an incorrect collaboration). It never reorders, drops or adds a word, so the lines read
    back as the name typed. Two lines only when one does not fit at full size:
      - with a joiner (B2B, VS ...): before the joiner that best balances the lines, whatever the size that needs,
        so each act stays whole on its line (an act's name is never split to save size);
      - else at the space that best balances the lines (a plain wrap, no joiner implied).
    A line never ends on a joiner. The type shrinks only as much as the widest line needs, measured again after
    rounding so no line is wider than max_w. width_at(text, size) gives a line's width in canvas px. -> (lines, size)"""
    words = name.split()
    if width_at(name, size) <= max_w or len(words) < 2:
        lines = [name]
    else:
        splits = [(" ".join(words[:i]), " ".join(words[i:]), words[i] in JOINERS) for i in range(1, len(words))
                  if words[i - 1] not in JOINERS]
        if not splits:                                      # every break would end a line on a joiner: one line
            lines = [name]
        else:
            wide = {sp: max(width_at(sp[0], size), width_at(sp[1], size)) for sp in splits}
            at_joiner = [sp for sp in splits if sp[2]]
            best = min(at_joiner or splits, key=lambda sp: wide[sp])
            lines = [best[0], best[1]]
    widest = max(width_at(x, size) for x in lines)
    if widest > max_w:
        size = size * max_w / widest
        while size > 8 and max(width_at(x, size) for x in lines) > max_w:   # fonts round their size: measure again
            size -= 0.25
    return lines, size


LIVE_RED = (229, 57, 53)
WHITE = (255, 255, 255)


def _display(weight: str, size_px: float) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        p = d / f"InterDisplay-{weight}.otf"
        if p.exists():
            return ImageFont.truetype(str(p), max(1, round(size_px * S)))
    return _font(weight, size_px)


def _shadowed(layer: Image.Image, radius: float, opacity: float) -> Image.Image:
    """A soft dark halo under the layer's opaque pixels, so the text reads on bright or busy pictures."""
    from PIL import ImageFilter
    a = layer.getchannel("A").filter(ImageFilter.GaussianBlur(radius * S)).point(lambda v: round(v * opacity))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(a)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.alpha_composite(sh)
    out.alpha_composite(layer)
    return out


def _scrim(x0: float, y0: float, block_w: float, darkness: int = SCRIM[0],
           shape: tuple[float, float, float, float] = (260, 120, 260, SCRIM[1]), lift: float = 0.0,
           ch: int = CANVAS_H) -> Image.Image:
    """Soft local scrim: a wide radial darkening anchored at the bottom left, no edges anywhere (supersampled canvas).
    Its fade toward the top starts where it always did for a one-line card (the top of the old 420 px canvas), and
    higher by as much as a taller block (a name on two lines) needs, so the text keeps the same darkness behind it.
    lift: how much taller than a one-line block it is. The one-line ellipse is then drawn twice, where it was and
    lifted by that much, so every line sees the darkness a one-line card gives it: one taller ellipse is narrower
    near its top, and the label there measured 4.2:1 instead of 4.7:1 (24 Dec). ch: the height of the canvas it is
    drawn for (a one-line card is drawn on the old 420 px canvas, then placed on the card layer: _on_canvas)."""
    from PIL import ImageFilter
    W, H = CANVAS_W * S, ch * S
    sc = Image.new("L", (W, H), 0)
    margin, top, bottom, blur = shape        # the Line look: wide (x from -260); the red look: tight (RED_SCRIM_SHAPE)
    left = -260 if margin >= 260 else x0 - margin
    for up in ((0.0, lift) if lift > 0 else (0.0,)):       # contrast over bright footage (measured)
        ImageDraw.Draw(sc).ellipse([left * S, (y0 + lift - up - top) * S, (x0 + block_w + margin) * S,
                                    (ch + bottom - up) * S], fill=darkness)
    sc = sc.filter(ImageFilter.GaussianBlur(blur * S))
    # Fade to nothing before the canvas edges (top and right), so the compositor never shows a straight cut.
    import numpy as np
    a = np.asarray(sc, dtype=np.float32)
    xx = np.linspace(0, 1, W)[None, :]
    base = ch - CANVAS_H_ONE_LINE                     # where the old canvas began
    start = min(base, y0 - SCRIM_FADE_REF)                   # a taller block lifts the fade with it
    yy = (np.arange(H, dtype=np.float32)[:, None] - start * S) / (CANVAS_H_ONE_LINE * S - 1)
    a *= np.clip(yy / 0.45, 0, 1) ** 1.5 * np.clip((1 - xx) / 0.35, 0, 1)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return layer


def _on_canvas(img: Image.Image) -> Image.Image:
    """A card drawn on a shorter canvas (one name line: the old 420 px), placed at the bottom of the card layer.
    One-line cards are drawn exactly as before, at the old cost; only a two-line card uses the taller canvas."""
    if img.height == CANVAS_H:
        return img
    out = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    out.paste(img, (0, CANVAS_H - img.height))
    return out


def render_refined(name: str, sub: str, label: str = "Now playing", variant: str = "line",
                   kind: str = "live", date: str = "", visual: str | None = None) -> Image.Image:
    name = name.strip().upper()                      # all caps, as the original overlays (Director, 11 Dec)
    label = (label or "Now playing").strip().upper()
    sub = (sub or "").strip().upper()
    meta = " · ".join(x for x in (date, "LIVE" if kind == "live" else "RECORDED", "CLUB66.TV") if x)
    name_px = {"line": 76, "glass": 64, "type": 92}[variant]          # phone-legible (Director, 11 Dec)
    tr_name = 0.0                         # club66.tv titles: Helvetica Neue 400 caps, untracked (Inter here)
    # A name too long for one line goes on two, as entered (b2b sets, long ensemble names); shrunk only past that.
    names, name_px = name_lines(name, lambda t, px: _tracked_width(t, _font("Regular", px), 0.0) / S, name_px, 1150)
    nf = _font("Regular", name_px)
    CH = CANVAS_H if len(names) > 1 else CANVAS_H_ONE_LINE                 # one line: the old canvas, as before
    W, H = CANVAS_W * S, CH * S
    lf, sf, mf = _mono(20), _font("Regular", 26), _mono(22)     # site: mono kickers, Helvetica body, mono dates
    rows = []                             # (text, font, size, tracking, fill, gap after)
    if variant != "type":
        rows.append((label, lf, 20, 3.0, (*WHITE, 200), 16))   # site kicker: mono, 3 px tracking
    for k, ln in enumerate(names):
        rows.append((ln, nf, name_px, tr_name, (*WHITE, 255), 14 if k == len(names) - 1 else round(name_px * 0.12)))
    if visual:   # the visual contributor's credit (Design Direction 07: music AND visual contributor credits)
        rows.append((f"VISUALS  {visual.strip().upper()}", mf, 22, 2.2, (*WHITE, 235), 12))
    if sub:
        rows.append((sub, sf, 26, 1.2, (*WHITE, 215), 0))
    # No date / live-or-recorded line (Director, 11 December): the card is label, name and the event's line only.
    # The live dot stays only for live sets, so a recorded set never looks live.
    text_w = max(_tracked_width(t, f, tr) / S for t, f, _, tr, _, _ in rows)
    text_h = sum(sz + g for _, _, sz, _, _, g in rows)
    dot = 15 if variant != "type" else 0
    pad = {"line": (0, 0), "glass": (30, 36), "type": (0, 0)}[variant]          # (vertical, horizontal)
    rule = 26 if variant == "line" else 0                                     # hairline + gap before the text
    block_w = rule + text_w + pad[1] * 2
    block_h = text_h + pad[0] * 2
    x0, y0 = SAFE_L, CH - SAFE_B - block_h                            # canvas px

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if variant == "line":
        canvas.alpha_composite(_scrim(x0, y0, block_w, lift=(len(names) - 1) * (name_px + round(name_px * 0.12)), ch=CH))
    if variant == "glass":
        # Compact translucent panel with a hairline edge; no radius, as the station style.
        d = ImageDraw.Draw(canvas)
        d.rectangle([x0 * S, y0 * S, (x0 + block_w) * S, (y0 + block_h) * S], fill=(8, 8, 10, 210))   # contrast over bright footage (measured)
        d.rectangle([x0 * S, y0 * S, (x0 + block_w) * S, (y0 + block_h) * S], outline=(255, 255, 255, 40), width=S)
    text = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(text)
    if variant == "line":
        d.rectangle([x0 * S, (y0 + 2) * S, (x0 + 2) * S - 1, (y0 + text_h - 2) * S], fill=(*WHITE, 160))
    x = (x0 + rule + pad[1]) * S
    y = (y0 + pad[0]) * S
    for i, (t, f, sz, tr, fill, g) in enumerate(rows):
        tx = x
        if i == 0 and dot:                                                    # live dot before the label
            cy = y + sz * S / 2
            d.ellipse([tx, cy - dot / 2 * S / 1.6, tx + dot * S / 1.6, cy + dot / 2 * S / 1.6],
                      fill=(*LIVE_RED, 255) if kind == "live" else (*WHITE, 150))
            tx += (dot / 1.6 + 12) * S
        _text(d, tx, y, t, f, sz, tr, fill)
        y += (sz + g) * S
    for radius, opacity in HALO[variant]:
        text = _shadowed(text, radius, opacity)
    canvas.alpha_composite(text)
    return _on_canvas(canvas.resize((CANVAS_W, CH), Image.LANCZOS))


_render_card_base = render_card


def render_card(name: str, sub: str, logo_path: str | Path, label: str = "Now playing", style: str = "classic",  # noqa: F811
                visual: str | None = None, kind: str = "live", date: str = "") -> Image.Image:
    if style in REFINED:
        return render_refined(name, sub, label, style, kind, date, visual)
    if style in LOOKS27:
        from .cards27 import render_card27
        return render_card27(name, sub, label, visual, style)
    if style in RED_LOOK:
        return render_red(name, sub, label, visual, style)
    return _render_card_base(name, sub, logo_path, label, style, visual, kind, date)


def render_upnext(name: str, when: str, style: str = "") -> Image.Image:
    """'Up next' bug, bottom-right corner (the four corners: mark top-left, partner credit top-right, now playing
    bottom-left, up next bottom-right). Right-aligned, same type and halo as the refined cards, no box.
    Returns a CANVAS_W x CANVAS_H RGBA image for the canvas placed at (1920 - CANVAS_W, CANVAS_Y)."""
    if style in LOOKS27:
        from .cards27 import render_upnext27
        return render_upnext27(name, when, style)
    name = name.strip().upper()
    red = style in RED_LOOK
    ink, weight = (poster_ink(style), "ExtraBold") if red else (WHITE, "Regular")
    face = (lambda px: _display(weight, px)) if red else (lambda px: _font(weight, px))
    trk = (lambda px: -0.015 * px) if red else (lambda px: 0.0)
    names, name_px = name_lines(name, lambda t, px: _tracked_width(t, face(px), trk(px)) / S, 52, 900)   # two lines, as entered
    nf, tr = face(name_px), trk(name_px)
    CH = CANVAS_H if len(names) > 1 else CANVAS_H_ONE_LINE                 # one line: the old canvas, as before
    W, H = CANVAS_W * S, CH * S
    if red:   # the poster's type: heavy, tight, no rule; the name red, the small lines white (Director, 11 Dec)
        rows = [("UP NEXT", _font("Bold", 22), 22, -0.4, (*WHITE, 255), 10)]
        rows += [(ln, nf, name_px, tr, (*ink, 255), 10 if k == len(names) - 1 else round(name_px * 0.06)) for k, ln in enumerate(names)]
        if when:
            rows.append((when.upper(), _font("Bold", 26), 26, -0.4, (*WHITE, 255), 0))
    else:
        rows = [("UP NEXT", _mono(18), 18, 4.5, (*ink, 200), 14)]
        rows += [(ln, nf, name_px, 0.0, (*ink, 255), 12 if k == len(names) - 1 else round(name_px * 0.12)) for k, ln in enumerate(names)]
        if when:
            rows.append((when.upper(), _mono(24), 24, 2.4, (*ink, 215), 0))   # times in mono, as the site
    text_h = sum(sz + g for _, _, sz, _, _, g in rows)
    right, y0 = CANVAS_W - SAFE_L, CH - SAFE_B - text_h
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if not red:
        d.rectangle([(right + 24) * S, (y0 + 2) * S, (right + 26) * S - 1, (y0 + text_h - 2) * S], fill=(*ink, 160))
    y = y0 * S
    for t, f, sz, tr, fill, g in rows:
        w = _tracked_width(t, f, tr)
        _text(d, right * S - w, y, t, f, sz, tr, fill)
        y += (sz + g) * S
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(_red_halo(layer) if red else _shadowed(layer, 9, 0.6))
    return _on_canvas(out.resize((CANVAS_W, CH), Image.LANCZOS))


def render_credit_refined(disclosure: str, name: str, url: str = "", style: str = "") -> Image.Image:
    """Partner credit in the refined style, top right (placed at the sponsor layer's position): right-aligned, no box,
    the brand's own lettering kept (no forced capitals: '+s' stays '+s'), the disclosure always with it (Partner
    Marks 02), an optional short web address. Not clickable: the link itself goes in the stream description."""
    if style in LOOKS27:
        from .cards27 import render_credit27
        return render_credit27(disclosure, name, url, style)
    W, H = CANVAS_W * S, TOP_LAYER_H * S
    red = style in RED_LOOK
    ink = poster_ink(style) if red else WHITE
    # Red look: its heavy type for the disclosure and address; the brand's name keeps its own lettering either way.
    kick, addr = ((_font("Bold", 19), 19, -0.3), (_font("Bold", 21), 21, -0.3)) if red else ((_mono(17), 17, 4.2), (_mono(20), 20, 1.6))
    small = WHITE                                    # red look: the small lines white, the name red (Director, 11 Dec)
    rows = [((disclosure or "Partner").strip().upper(), *kick, (*small, 255 if red else 200), 10),
            (name.strip(), _font("Regular", 46), 46, 1.0, (*ink, 255), 8 if url else 0)]   # brand's own lettering
    if url:
        rows.append((url.strip().lower(), *addr, (*small, 255 if red else 200), 0))
    text_h = sum(sz + g for _, _, sz, _, _, g in rows)
    right, y0 = CANVAS_W - 16, 16                       # the layer itself sits 80 px from the right, 48 from the top
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if not red:
        d.rectangle([(right + 18) * S, (y0 + 2) * S, (right + 20) * S - 1, (y0 + text_h - 2) * S], fill=(*ink, 160))
    y = y0 * S
    for t, f, sz, tr, fill, g in rows:
        _text(d, right * S - _tracked_width(t, f, tr), y, t, f, sz, tr, fill)
        y += (sz + g) * S
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(_red_halo(layer, 6) if red else _shadowed(layer, 7, 0.6))   # 16 px from the layer's edges
    return _on_sponsor_layer(out.resize((CANVAS_W, TOP_LAYER_H), Image.LANCZOS))


# ---------------------------------------------------------------- red look ("Independent Transmission", 11 December)
# The event's red poster set (#FF1717 on black, heavy grotesque caps, tight) as an on-air look: the same type on air,
# over the Line look's soft scrim rather than a box (G-1: "I don't like such a big box"). Up next and the partner
# credit follow it in red; the station screens have red versions (station-event.html, body.red). Selectable from
# Master Control, and optionally switched on for the last sets of the night (Worker.peak_red_last).
# White look (Director, 24 Dec: "a new white version for all the overlays from the red anniversary style"): the same
# poster type, layout, scrim and halos, in white. Its station screens are the standard ones, which are already this
# poster layout in white on black (station-event.html without body.red), so it needs no files of its own.
RED_LOOK = {"red": "Red", "white": "White"}      # the poster looks: heavy, tight caps (red, or the same in white)
STYLES.update(RED_LOOK)
# The 2027 looks (Director, 29 Dec: "add all 3"): Fog, Window, Spectrum, drawn in cards27.py from the design system in
# station/sets; each has its own station screens (assets manifest, "looks").
LOOKS27 = {"fog": "2027 · Fog", "window": "2027 · Window", "spectrum": "2027 · Spectrum"}
STYLES.update(LOOKS27)
RED = (255, 23, 23)                   # measured from the poster: #FF1717


def poster_ink(style: str) -> tuple[int, int, int]:
    """The accent of a poster look: the poster red, or white for the white look."""
    return WHITE if style == "white" else RED
RED_LINE_W = 860                    # widest name line in the poster looks (canvas px)
RED_SCRIM = 250                       # darker than Line's (235): red on near-black, as the poster
# Shape (margin, top, bottom, blur px), Director 19 Dec: hug the text instead of a wide patch. Measured over the
# brightest show loops (city lights, headlight trails): red name 3.21:1 (large text, needs 3), white lines
# 4.89:1 (needs 4.5); the wide shape measured 3.53 and 9.67 (docs/design/card-scrim-study).
RED_SCRIM_SHAPE = (90, 45, 120, 40)


def _red_halo(layer: Image.Image, wide: float = 16) -> Image.Image:
    """Red text with no scrim under it (up next, partner credit): a tight dark edge and a wide dark glow, so red reads
    over grey or bright footage (red on mid grey alone is about 1.6:1). The glow must fade out inside the layer."""
    return _shadowed(_shadowed(layer, 2, 0.85), wide, 0.9)


def _tight_width(text: str, font, tracking_px: float) -> float:
    """Width with the poster's tight tracking between letters; word spaces keep their full width."""
    return sum(font.getlength(ch) for ch in text) + tracking_px * S * sum(1 for ch in text if ch != " ")


def _tight_text(d, x, top, text, font, size, tracking, fill):
    ascent, descent = font.getmetrics()
    baseline = top + (size * S - (ascent + descent)) / 2 + ascent
    for ch in text:
        d.text((x, baseline), ch, font=font, fill=fill, anchor="ls")
        x += font.getlength(ch) + (0 if ch == " " else tracking * S)


def render_red(name: str, sub: str, label: str = "Now playing", visual: str | None = None, style: str = "red") -> Image.Image:
    name = name.strip().upper()
    label = (label or "Now playing").strip().upper()
    sub = (sub or "").strip().upper()
    # Tight, as the poster. A name too long for one line goes on two, as entered; shrunk only past that.
    # Lines kept within 860 px: past that the scrim thins toward the canvas edge and the label loses its backing
    # (measured 24 Dec: a 1150 px name 2.1:1, its label 4.1:1; at 860 px see docs/design/onair-checklist.md).
    names, name_px = name_lines(name, lambda t, px: _tight_width(t, _display("ExtraBold", px), -0.035 * px) / S, 96, RED_LINE_W)
    nf, tr_name = _display("ExtraBold", name_px), -0.035 * name_px
    CH = CANVAS_H if len(names) > 1 else CANVAS_H_ONE_LINE                 # one line: the old canvas, as before
    W, H = CANVAS_W * S, CH * S
    # The name in the poster red; the small lines in white (Director, 11 Dec): red at 24-30 px fell below WCAG 4.5:1
    # over bright footage (3.3-4.0:1, 1.6:1 over white), white measures 13-20:1 over the same clips and 6.3:1 over white.
    rows = [(label, _font("Bold", 24), 24, -0.4, 12, WHITE)]           # (text, font, size, tracking, gap after, ink)
    for k, ln in enumerate(names):
        rows.append((ln, nf, name_px, tr_name, 10 if k == len(names) - 1 else round(name_px * 0.06), poster_ink(style)))
    if visual:
        rows.append((f"VISUALS {visual.strip().upper()}", _font("Bold", 26), 26, -0.4, 8, WHITE))
    if sub:
        rows.append((sub, _font("Bold", 30), 30, -0.6, 0, WHITE))
    text_w = max(_tight_width(t, f, tr) / S for t, f, _, tr, _, _ in rows)
    text_h = sum(sz + g for _, _, sz, _, g, _ in rows)
    x0, y0 = SAFE_L, CH - SAFE_B - text_h
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if label != "NEXT SET":       # "Next set" is shown only over the station screens (black): a scrim there only darkens the title
        canvas.alpha_composite(_scrim(x0, y0, text_w, RED_SCRIM, RED_SCRIM_SHAPE,
                                      lift=(len(names) - 1) * (name_px + round(name_px * 0.06)), ch=CH))
    text = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(text)
    y = y0 * S
    for t, f, sz, tr, g, ink in rows:
        _tight_text(d, x0 * S, y, t, f, sz, tr, (*ink, 255))
        y += (sz + g) * S
    canvas.alpha_composite(_shadowed(text, 1.5, 0.45))
    return _on_canvas(canvas.resize((CANVAS_W, CH), Image.LANCZOS))


# ---------------------------------------------------------------- camera feeds (geographic spec V0.2, D4)
def _hug(alpha_1x, grow: int, blur: float, strength: float):
    """A soft shadow that follows the letters (grown a few pixels, blurred), not a box: just enough darkness right
    around the glyphs for them to read on bright pictures. Works on the final-size alpha (numpy, separable max)."""
    import numpy as np
    from PIL import ImageFilter
    a = np.asarray(alpha_1x, dtype=np.uint8)
    for axis in (0, 1):
        m = a.copy()
        for k in range(1, grow + 1):
            m = np.maximum(m, np.roll(a, k, axis)); m = np.maximum(m, np.roll(a, -k, axis))
        a = m
    sh = Image.fromarray(a).filter(ImageFilter.GaussianBlur(blur))
    return sh.point(lambda v: round(v * strength))


def render_camera_caption(place: str, line: str, style: str = "") -> Image.Image:
    """The credit and time line for a camera picture, top left (the partner credit is top right, the artist card
    bottom left, the logo bottom right). Two lines, left-aligned, no box: the place in the card's light weight (the
    red look's heavy caps in red), then the operator's credit and when it was filmed ("Recorded 24 Dec, 14:05 PST",
    "Near-live · 6 min ago") in the small line. Camera pictures are often bright sky or concrete and the credit is a
    rights condition, so each line has a soft shadow that follows its letters (a box was too much black, Director,
    24 Dec), sized to its WCAG target over white: the place 3:1 (large text), the small line 4.5:1 (measured in
    tools/camera_check.py). Development placement: design review before anything airs (spec D4)."""
    if style in LOOKS27:
        from .cards27 import render_camera27
        return render_camera27(place, line, style)
    import numpy as np
    W, H = CANVAS_W * S, TOP_LAYER_H * S
    red = style in RED_LOOK
    big = (_font("Bold", 30), 30, -0.3) if red else (_font("Regular", 30), 30, 0.1)
    small = (_font("Bold", 17), 17, -0.2) if red else (_mono(17), 17, 1.6)
    x0, y0 = 80, 48
    place = " ".join(str(place).split())[:60]
    line = " ".join(str(line).split())[:90]
    l1 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _text(ImageDraw.Draw(l1), x0 * S, y0 * S, place.upper() if red else place, *big, (*(poster_ink(style) if red else WHITE), 255))
    l2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _text(ImageDraw.Draw(l2), x0 * S, (y0 + 30 + 10) * S, line.upper(), *small, (*WHITE, 255))
    l1, l2 = (x.resize((CANVAS_W, TOP_LAYER_H), Image.LANCZOS) for x in (l1, l2))
    s1 = _hug(l1.getchannel("A"), 7, 2.5, 0.97 if style == "red" else 0.6)     # red on bright sky needs the most
    s2 = _hug(l2.getchannel("A"), 7, 2.5, 0.7)
    out = Image.new("RGBA", (CANVAS_W, TOP_LAYER_H), (0, 0, 0, 0))
    out.putalpha(Image.fromarray(np.maximum(np.asarray(s1), np.asarray(s2))))
    out.alpha_composite(l1)
    out.alpha_composite(l2)
    return out
