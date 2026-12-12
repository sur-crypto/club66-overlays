"""Lineup poster template (Director, 12 Dec), modelled on the TWO YEARS poster.

1080x1350, black, white bold capitals, flush left:
  kicker      CLUB66 — <TITLE>.
  tier 1      the biggest names, as large as the width allows
  tier 2      a step down
  tier 3+     the rest
  footer      DD.MM.YYYY — HH:MM <TZ>  /  CLUB66.TV

Staff write the lineup one name per line; a blank line starts the next tier. Every size shrinks together until
the widest line fits the title-safe width and the block fits between the kicker and the footer.
Inter Bold stands in for Helvetica Neue until its licence is settled.
"""
from __future__ import annotations

import io
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from .share_image import BG, INK, _font

W, H = 1080, 1350
LEFT = 66                     # 6.1 % margin, as the reference
RIGHT = W - 66
KICK_Y, FOOT_Y = 186, 1206    # top of the kicker caps, top of the footer caps
TOP, BOTTOM = 300, 1110       # the lineup block lives between these
TIER = [1.0, 0.92, 0.55]      # size of each tier against tier 1; tier 3 and later share the last
LEAD = [0.89, 0.89, 1.08]     # line pitch in ems, per tier
GAP = [0.9, 0.45]             # space after tier 1, then after each later tier, in tier-1 ems
MAX_T1 = 128


def tiers_from_text(text: str) -> list[list[str]]:
    """'A\\nB\\n\\nC' -> [['A', 'B'], ['C']]; blank lines split tiers, extra blank lines are ignored."""
    tiers, cur = [], []
    for line in (text or "").replace("\r", "").split("\n"):
        name = " ".join(line.split())
        if name:
            cur.append(name[:60])
        elif cur:
            tiers.append(cur); cur = []
    if cur:
        tiers.append(cur)
    return tiers[:6]


def _cap_offset(font) -> int:
    return font.getbbox("H")[1]          # PIL draws from the ascent; align the caps' top to y


def _layout(tiers, t1):
    """[(name, size, y_top_of_caps)] and the block's total height for a tier-1 size."""
    out, y = [], 0.0
    for n, names in enumerate(tiers):
        k = min(n, len(TIER) - 1)
        size = max(18, round(t1 * TIER[k]))
        if n:
            y += GAP[min(n - 1, len(GAP) - 1)] * t1
        for i, name in enumerate(names):
            if i:
                y += LEAD[k] * size
            out.append((name, size, y))
        y += size * 0.72                  # the last line's cap height
    return out, y


def _fits(tiers, t1):
    lines, height = _layout(tiers, t1)
    widest = max((_font("Bold", s).getlength(name.upper()) for name, s, _ in lines), default=0)
    return widest <= RIGHT - LEFT and height <= BOTTOM - TOP


def footer_text(starts_at: datetime, tz: str = "America/Los_Angeles") -> str:
    local = starts_at.astimezone(ZoneInfo(tz))
    return f"{local:%d.%m.%Y} — {local:%H:%M} {local.tzname()}  /  CLUB66.TV"


def kicker_text(title: str) -> str:
    t = " ".join((title or "").split()).upper()
    return f"CLUB66 — {t}" + ("" if t.endswith((".", "!", "?")) else ".")


def lineup_poster(kicker: str, tiers: list[list[str]], footer: str) -> bytes:
    """The poster as a JPEG."""
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    small = _font("Bold", 40)
    d.text((LEFT, KICK_Y - _cap_offset(small)), kicker.upper(), font=small, fill=INK)
    d.text((LEFT, FOOT_Y - _cap_offset(small)), footer.upper(), font=small, fill=INK)
    t1 = MAX_T1
    while t1 > 24 and tiers and not _fits(tiers, t1):
        t1 -= 2
    for name, size, y in _layout(tiers, t1)[0]:
        f = _font("Bold", size)
        d.text((LEFT, TOP + y - _cap_offset(f)), name.upper(), font=f, fill=INK)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()
