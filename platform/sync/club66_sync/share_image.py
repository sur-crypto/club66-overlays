"""Share images and app icons in club66.tv's own system: #050505 ground, the solid white wordmark, light capitals,
JetBrains Mono for dates, 1px lines. Used for link previews (iMessage, WhatsApp, Instagram, X) when no flyer is set."""
from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LOGO = Path(__file__).resolve().parent / "static" / "logo.png"
BG, INK = (5, 5, 5), (255, 255, 255)
DIM, LINE = (140, 140, 140), (60, 60, 60)
FONT_DIRS = [Path("/usr/share/fonts/opentype/inter"), Path("/usr/share/fonts/truetype/inter")]
MONO = [Path("/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf")]


def _font(weight: str, size: int):
    for d in FONT_DIRS:
        for ext in ("otf", "ttf"):
            p = d / f"Inter-{weight}.{ext}"
            if p.exists():
                return ImageFont.truetype(str(p), size)
    for p in (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),):
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)


def _mono(size: int):
    for p in MONO:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return _font("Regular", size)


def _logo(height: int) -> Image.Image:
    lg = Image.open(LOGO).convert("RGBA")
    w = round(lg.width * height / lg.height)
    lg = lg.resize((w, height), Image.LANCZOS)
    solid = Image.new("RGBA", lg.size, (*INK, 255))
    solid.putalpha(lg.getchannel("A"))                   # pure white mark, never the outlined look
    return solid


def _tracked(d, xy, text, font, fill, tracking=0.0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += font.getlength(ch) + tracking
    return x


def _width(text, font, tracking=0.0):
    return sum(font.getlength(ch) for ch in text) + tracking * len(text)


@lru_cache(maxsize=64)
def share_card(title: str, kicker: str, when: str, foot: str = "CLUB66.TV") -> bytes:
    """1200x630 JPEG: wordmark top-left, kicker (mono), big light title, date line, hairlines."""
    W, H, M = 1200, 630, 64
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    lg = _logo(96)
    im.paste(lg, (M, M), lg)
    mono = _mono(22)
    fx = W - M - _width(foot, mono, 2)
    _tracked(d, (fx, M + 4), foot, mono, INK, 2)
    _tracked(d, (W - M - _width(kicker.upper(), mono, 2), M + 38), kicker.upper(), mono, DIM, 2)
    # Title: as large as fits on one line (light weight, small tracking), shrinking for long names.
    t = title.upper()
    size = 132
    while size > 40:
        f = _font("Medium", size)
        if _width(t, f, size * 0.01) <= W - 2 * M:
            break
        size -= 4
    f = _font("Medium", size)
    ty = 330 - size // 2
    d.rectangle([M, ty - 40, W - M, ty - 39], fill=LINE)
    _tracked(d, (M, ty), t, f, INK, size * 0.01)
    d.rectangle([M, H - M - 56, W - M, H - M - 55], fill=LINE)
    _tracked(d, (M, H - M - 30), when.upper(), _mono(26), INK, 1)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue()


@lru_cache(maxsize=4)
def app_icon(size: int = 180) -> bytes:
    """Square icon for home screens and link previews: the white wordmark on the site's black."""
    im = Image.new("RGB", (size, size), BG)
    lg = _logo(round(size * 0.62))
    im.paste(lg, ((size - lg.width) // 2, (size - lg.height) // 2), lg)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()
