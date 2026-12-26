"""Lineup poster template (Director, 12 Dec), modelled on the TWO YEARS poster.

1080x1350 (the feed post, 4:5), black, white bold capitals, flush left. The same layout comes square (1080x1080) and
as a story (1080x1920, 9:16: kicker and footer kept clear of the app's controls at the top and bottom), Design
Direction 07's social formats (24 Dec):
  kicker      CLUB66 — <TITLE>.
  tier 1      the biggest names, as large as the width allows
  tier 2      a step down
  tier 3+     the rest
  footer      DD.MM.YYYY — HH:MM <TZ>  /  CLUB66.TV

Staff write the lineup one name per line; a blank line starts the next tier. A name too wide for its tier wraps at
a space; every size shrinks together only until the block fits between the kicker and the footer (staff UX review,
20 Dec: one long name shrank the whole lineup and was still cut off). Inter Bold stands in for Helvetica Neue until its
licence is settled; a character Inter lacks (Japanese, Chinese, Korean...) is drawn from the first fallback font that
has it, on the same baseline, never as an empty box.
"""
from __future__ import annotations

import io
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from .share_image import BG, INK, _font

W, H = 1080, 1350
LEFT = 66                     # 6.1 % margin, as the reference
RIGHT = W - 66
KICK_Y, FOOT_Y = 186, 1206    # top of the kicker caps, top of the footer caps
TOP, BOTTOM = 300, 1110       # the lineup block lives between these
# Per format: (height, kicker caps top, footer caps top, lineup block top, block bottom). Width is 1080 in all three,
# so names wrap the same everywhere. The story keeps ~14% clear at the top and ~18% at the bottom (profile bar, reply
# field); the square keeps the post's margins and proportions in less height.
FORMATS = {"post": (H, KICK_Y, FOOT_Y, TOP, BOTTOM),
           "square": (1080, 120, 920, 226, 836),
           "story": (1920, 270, 1540, 400, 1440)}
TIER = [1.0, 0.92, 0.55]      # size of each tier against tier 1; tier 3 and later share the last
LEAD = [1.0, 1.0, 1.15]       # line pitch in ems, per tier: accented capitals (Ï, Ü, Á) clear the line above
FALLBACKS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf", "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"]
GAP = [0.9, 0.45]             # space after tier 1, then after each later tier, in tier-1 ems
MAX_T1 = 128


def tiers_from_text(text: str) -> list[list[str]]:
    """'A\\nB\\n\\nC' -> [['A', 'B'], ['C']]; blank lines split tiers, extra blank lines are ignored."""
    tiers, cur = [], []
    for line in (text or "").replace("\r", "").split("\n"):
        name = " ".join(line.split())
        if name:
            cur.append(name[:80])          # as long as a stage name may be
        elif cur:
            tiers.append(cur); cur = []
    if cur:
        tiers.append(cur)
    return tiers[:6]


def _cap_offset(font) -> int:
    return font.getbbox("H")[1]          # PIL draws from the ascent; align the caps' top to y


@lru_cache(maxsize=64)
def _fonts(size: int) -> tuple:
    from PIL import ImageFont
    out = [_font("Bold", size)]
    for f in FALLBACKS:
        if Path(f).exists():
            try:
                out.append(ImageFont.truetype(f, size))
            except OSError:
                pass
    return tuple(out)


@lru_cache(maxsize=4096)
def _covers(font, ch: str) -> bool:
    """Whether the font has a glyph for ch: a missing glyph draws the same as a character no font maps."""
    if ch.isspace():
        return True
    m = font.getmask(ch)
    none = font.getmask("\U0010FFFD")
    return not (m.size == none.size and bytes(m) == bytes(none))


def _runs(text: str, size: int) -> list[tuple[str, object]]:
    """The text cut into runs, each in the first font that has its characters."""
    fonts, out = _fonts(size), []
    for ch in text:
        f = next((f for f in fonts if _covers(f, ch)), fonts[0])
        if out and out[-1][1] is f:
            out[-1] = (out[-1][0] + ch, f)
        else:
            out.append((ch, f))
    return out


def _width(text: str, size: int) -> float:
    return sum(f.getlength(t) for t, f in _runs(text, size))


def _draw(d, x: float, y_caps: float, text: str, size: int):
    """Draw on one baseline: the caps' top at y_caps in the primary font, every fallback run on the same baseline."""
    primary = _fonts(size)[0]
    base = y_caps - _cap_offset(primary) + primary.getmetrics()[0]
    for t, f in _runs(text, size):
        d.text((x, base), t, font=f, fill=INK, anchor="ls")
        x += f.getlength(t)


def _wrap(name: str, size: int) -> list[str]:
    """The name in capitals, wrapped at spaces to the title-safe width (a single word longer than that stays whole)."""
    words, lines = name.upper().split(), []
    for w in words:
        if lines and _width(lines[-1] + " " + w, size) <= RIGHT - LEFT:
            lines[-1] += " " + w
        else:
            lines.append(w)
    return lines or [""]


def _layout(tiers, t1):
    """[(line, size, y_top_of_caps)] and the block's total height for a tier-1 size."""
    out, y = [], 0.0
    for n, names in enumerate(tiers):
        k = min(n, len(TIER) - 1)
        size = max(18, round(t1 * TIER[k]))
        if n:
            y += GAP[min(n - 1, len(GAP) - 1)] * t1
        first = True
        for name in names:
            for line in _wrap(name, size):
                if not first:
                    y += LEAD[k] * size
                out.append((line, size, y))
                first = False
        y += size * 0.72                  # the last line's cap height
    return out, y


def _fits(tiers, t1, room: float = BOTTOM - TOP):
    lines, height = _layout(tiers, t1)
    widest = max((_width(line, s) for line, s, _ in lines), default=0)
    return widest <= RIGHT - LEFT and height <= room


def footer_text(starts_at: datetime, tz: str = "America/Los_Angeles") -> str:
    local = starts_at.astimezone(ZoneInfo(tz))
    return f"{local:%d.%m.%Y} — {local:%H:%M} {local.tzname()}  /  CLUB66.TV"


def kicker_text(title: str) -> str:
    t = " ".join((title or "").split()).upper()
    return f"CLUB66 — {t}" + ("" if t.endswith((".", "!", "?")) else ".")


MIN_T1 = 24


def fit(tiers: list[list[str]], fmt: str = "post") -> tuple[list[list[str]], int, int]:
    """(tiers as drawn, tier-1 size, names left out) for a format. The size shrinks to MIN_T1; a lineup still too long
    there loses its last names, shown as "+ N more", rather than running into the footer (desktop review, 26 Dec: on
    Square about 26 names overlapped it, with no warning)."""
    room = FORMATS.get(fmt, FORMATS["post"])[4] - FORMATS.get(fmt, FORMATS["post"])[3]
    t1 = MAX_T1
    while t1 > MIN_T1 and tiers and not _fits(tiers, t1, room):
        t1 -= 2
    if not tiers or _fits(tiers, t1, room):
        return tiers, t1, 0
    total = sum(len(t) for t in tiers)
    for keep in range(total - 1, 0, -1):
        out, left = [], keep
        for t in tiers:
            if left <= 0:
                break
            out.append(list(t[:left]))
            left -= len(t)
        out[-1].append(f"+ {total - keep} more")
        if _fits(out, t1, room):
            return out, t1, total - keep
    return tiers, t1, 0                    # not even one name fits (one enormous word): drawn as before


def lineup_poster(kicker: str, tiers: list[list[str]], footer: str, fmt: str = "post") -> bytes:
    """The poster as a JPEG, in one of FORMATS (post 4:5, square, story 9:16)."""
    h, kick_y, foot_y, top, bottom = FORMATS.get(fmt, FORMATS["post"])
    im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    small = _font("Bold", 40)
    d.text((LEFT, kick_y - _cap_offset(small)), kicker.upper(), font=small, fill=INK)
    d.text((LEFT, foot_y - _cap_offset(small)), footer.upper(), font=small, fill=INK)
    tiers, t1, _ = fit(tiers, fmt)
    for line, size, y in _layout(tiers, t1)[0]:
        _draw(d, LEFT, top + y, line, size)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()
