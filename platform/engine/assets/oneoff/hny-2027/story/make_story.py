"""A 15 s Instagram story (1080x1920, 30 fps) from the Director's HAPPY NEW YEAR. card (1 Jan 2027): "make the club66 spin
and add the show information small scrolling". Black ground; HAPPY NEW YEAR. in the TWO YEARS bold (Helvetica Bold;
TeX Gyre Heros where Helvetica Neue isn't licensed), laid out as the Director's card; the CLUB66 logo turning once every
2 s, as the on-air bar's does (its back not mirrored); the show's line scrolling under the words, small.
Logo and line sit above Instagram's reply bar (the bottom ~250 px of a story).
python3 make_story.py <logo.png> <out.mp4>"""
import math, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

LOGO, OUT = sys.argv[1], sys.argv[2]
W, H, FPS, SECONDS = 1080, 1920, 30, 15
BOLD = next(p for p in ("/Library/Fonts/HelveticaNeue-Bold.otf",
                        "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyreheros-bold.otf",
                        "/usr/share/fonts/opentype/tex-gyre/texgyreheros-bold.otf") if __import__("os").path.exists(p))
WHITE, BLACK = (255, 255, 255), (0, 0, 0)

# HAPPY NEW YEAR., centred, as the Director's card: the words from 33% to 68% of the height, 9% to 92% of the width,
# heavy and tight (the card's face is blacker than Helvetica Bold: strokes thickened 2.2% of the size, tracking -3%,
# lines almost touching).
words = ["HAPPY", "NEW", "YEAR."]
TRACK, HEAVY = -0.03, 0.022
def set_word(f, w):
    """Letter positions with the tracking, and the word's ink width."""
    xs, x = [], 0.0
    for ch in w:
        xs.append(x); x += f.getlength(ch) + TRACK * f.size
    b0 = f.getbbox(w[0])[0]; last = f.getbbox(w[-1])
    return xs, xs[-1] + last[2] - b0, b0
size = 10
while True:                                             # the widest line fills 83% of the width
    f = ImageFont.truetype(BOLD, size + 4)
    if max(set_word(f, w)[1] for w in words) > 0.83 * W:
        break
    size += 4
title = ImageFont.truetype(BOLD, size)
stroke = max(1, round(HEAVY * size))
base = Image.new("RGB", (W, H), BLACK)
d = ImageDraw.Draw(base)
cap = title.getbbox("H")[3] - title.getbbox("H")[1]
lead = round(cap * 1.07)                                # the card's line spacing: caps almost touching
top = round(0.335 * H)
for k, w in enumerate(words):
    xs, width, b0 = set_word(title, w)
    x0 = (W - width) / 2 - b0
    y = top + k * lead - title.getbbox("H")[1]
    for ch, x in zip(w, xs):
        d.text((x0 + x, y), ch, font=title, fill=WHITE, stroke_width=stroke, stroke_fill=WHITE)

# The show's line, micro meta, scrolling right to left under the words.
LINE = "SYNTHETIC DREAMS  ·  PARADISEXCLUB  ·  TONIGHT 22:00 PT  ·  A 35-MINUTE SET OF NEW ORIGINAL MUSIC  ·  CLUB66.TV  ·  "
meta = ImageFont.truetype(BOLD, 30)
lw = round(meta.getlength(LINE))
strip = Image.new("RGB", (lw * 3, 44), BLACK)
ImageDraw.Draw(strip).text((0, 4), LINE * 3, font=meta, fill=WHITE)
LINE_Y, SPEED = 1500, 110                               # px a second: reads at a glance, loops seamlessly

# The logo, white on black, turning about its upright axis (width ∝ |cos|, so the back reads the right way round).
logo = Image.open(LOGO).convert("RGBA")
alpha = logo.getchannel("A")
LOGO_H = 96
lw0 = round(logo.width * LOGO_H / logo.height)
white = Image.new("RGBA", logo.size, WHITE + (255,)); white.putalpha(alpha)
white = white.resize((lw0, LOGO_H), Image.LANCZOS)
LOGO_CY, TURN_S = 1640, 2.0

enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-framerate", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest",
                        "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-colorspace", "bt709",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for n in range(SECONDS * FPS):
    t = n / FPS
    fr = base.copy()
    x = -round((t * SPEED) % lw)
    fr.paste(strip.crop((-x, 0, -x + W, strip.height)), (0, LINE_Y))
    k = abs(math.cos(2 * math.pi * t / TURN_S))
    w = max(1, round(lw0 * k))
    if w > 2:
        turned = white.resize((w, LOGO_H), Image.LANCZOS)
        fr.paste(turned, ((W - w) // 2, LOGO_CY - LOGO_H // 2), turned)
    enc.stdin.write(fr.tobytes())
enc.stdin.close(); enc.wait()
print(OUT, "ok" if enc.returncode == 0 else "FAILED", flush=True)
