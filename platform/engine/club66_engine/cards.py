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

# Fixed canvas so the compositor's caps never change when the name does.
CANVAS_W, CANVAS_H = 1400, 120
CANVAS_X, CANVAS_Y = LEFT, 1080 - BOTTOM - CANVAS_H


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


def _tracked_width(text: str, font, tracking_px: float) -> float:
    return sum(font.getlength(ch) for ch in text) + tracking_px * S * len(text)


def _draw_tracked(draw, x: float, top: float, text: str, font, size_px: float, tracking_px: float, opacity: float):
    """Draw text with CSS letter-spacing and line-height: 1 (box height = font size)."""
    ascent, descent = font.getmetrics()
    baseline = top + (size_px * S - (ascent + descent)) / 2 + ascent
    for ch in text:
        draw.text((x, baseline), ch, font=font, fill=_over_bg(opacity), anchor="ls")
        x += font.getlength(ch) + tracking_px * S


def render_card(name: str, sub: str, logo_path: str | Path, label: str = "Now playing") -> Image.Image:
    """Return a CANVAS_W x CANVAS_H RGBA image to place at (CANVAS_X, CANVAS_Y). The label and sub-line
    come from the event's approved graphics package (Event Studio), else the station default."""
    name, label, sub = name.strip().upper(), (label or "Now playing").strip().upper(), sub.upper()
    name_size = NAME["size"]
    nf = _font(NAME["weight"], name_size)
    w = _tracked_width(name, nf, name_size * NAME["tracking"]) / S
    if w > MAX_NAME_W:                    # shrink very long names rather than overflow
        name_size *= MAX_NAME_W / w
        nf = _font(NAME["weight"], name_size)
    lf, sf = _font(LABEL["weight"], LABEL["size"]), _font(SUB["weight"], SUB["size"])
    rows = [(label, lf, LABEL["size"], LABEL["size"] * LABEL["tracking"], LABEL["opacity"]),
            (name, nf, name_size, name_size * NAME["tracking"], NAME["opacity"]),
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
    canvas.alpha_composite(card.crop((0, 0, min(card.width, CANVAS_W), card.height)),
                           (0, CANVAS_H - card.height))
    return canvas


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
    canvas = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    canvas.alpha_composite(panel, (CANVAS_W - panel.width, 0))
    return canvas
