"""A 15 s Instagram story (1080x1920, 30 fps) from the Director's HAPPY NEW YEAR. card (1 Jan 2027): "make the club66 spin
and add the show information small scrolling", then "give the story with the analog bending". Black ground;
HAPPY NEW YEAR. in the TWO YEARS bold (Helvetica Bold; TeX Gyre Heros where Helvetica Neue isn't licensed), laid out as
the Director's card; the CLUB66 logo turning once every 2 s, as the on-air bar's does (its back not mirrored); the show's
line scrolling under the words, small. Logo low, as on the Director's card, the line just above it.

  python3 make_story.py <logo.png> <out.mp4>                       clean
  python3 make_story.py <logo.png> <out.mp4> <perform dir> <bend>  through PERFORM's analog chain (tools/perform_bend.cjs):
        everything bent (Director: "do it to all of it, even the bar"): the words, the logo, the line (48 px, so it still
        reads with 240 lines) and, with <card>, the card blipped in at the end. Heavy bending as the broadcast; no struck
        faults (a roll and a tear flashed 6.5 a second).
  python3 make_story.py <logo.png> <out.mp4> <perform dir> <bend> <card 9x16.png>"""
import json, math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

LOGO, OUT = sys.argv[1], sys.argv[2]
PERFORM, BEND = (sys.argv[3], sys.argv[4]) if len(sys.argv) > 4 else (None, None)
CARD = sys.argv[5] if len(sys.argv) > 5 else None       # the 9:16 card, blipped in at the end (Director: "like a blip")
BLIPS = [(13.6, 15.01)]                                  # the card once, to the end (the Director took the first blip out)
W, H, FPS, SECONDS = 1080, 1920, 30, 15
BOLD = next(p for p in ("/Library/Fonts/HelveticaNeue-Bold.otf",
                        "/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyreheros-bold.otf",
                        "/usr/share/fonts/opentype/tex-gyre/texgyreheros-bold.otf") if os.path.exists(p))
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
LINE = "SYNTHETIC DREAMS  ·  PARADISEXCLUB  ·  TONIGHT 22:00 PT  ·  AN EXPERIMENT IN ELECTRONIC MUSIC  ·  CLUB66.TV  ·  "
meta = ImageFont.truetype(BOLD, 30)                        # small, bent or not (Director: "it doesn't have to be too legible")
lw = round(meta.getlength(LINE))
strip = Image.new("RGB", (lw * 3, 44), BLACK)
ImageDraw.Draw(strip).text((0, 4), LINE * 3, font=meta, fill=WHITE)
LINE_Y, SPEED = 1666, 110                               # px a second: reads at a glance, loops seamlessly

# The logo, white on black, turning about its upright axis (width ∝ |cos|, so the back reads the right way round).
logo = Image.open(LOGO).convert("RGBA")
alpha = logo.getchannel("A")
LOGO_H = 58                                              # as the Director's card: small, low
lw0 = round(logo.width * LOGO_H / logo.height)
white = Image.new("RGBA", logo.size, WHITE + (255,)); white.putalpha(alpha)
white = white.resize((lw0, LOGO_H), Image.LANCZOS)
LOGO_CY, TURN_S = 1747, 2.0                              # where the Director's card has it (91% down)


def picture(t):
    """The words and the turning logo."""
    fr = base.copy()
    w = max(1, round(lw0 * abs(math.cos(2 * math.pi * t / TURN_S))))
    if w > 2:
        turned = white.resize((w, LOGO_H), Image.LANCZOS)
        fr.paste(turned, ((W - w) // 2, LOGO_CY - LOGO_H // 2), turned)
    return fr


LINE_IN = 3.0                                            # the line slides in from the right after 3 s (Director)


def line_on(fr, t):
    if t >= LINE_IN:
        fr.paste(strip, (round(W - (t - LINE_IN) * SPEED), LINE_Y))
    return fr


card = Image.open(CARD).convert("RGB").resize((W, H), Image.LANCZOS) if CARD else None


def frame(t):
    """Everything viewers see: the words, the logo and the line; the card in its blips at the end."""
    if card is not None and any(a <= t < b for a, b in BLIPS):
        return card.copy()
    return line_on(picture(t), t)


enc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-framerate", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest",
                        "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-colorspace", "bt709",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
chain = None
if PERFORM:
    over = json.dumps({"timebase": 30, "wow": 50, "jitter": 40, "bentSignal": 35, "vbend": 40, "ghost": 15})   # as the broadcast
    hits = json.dumps({})      # no struck faults: a roll (6.0-6.6 s) and a tear (11.0-11.4 s) flashed 6.5 a second
    # The bend's green and magenta lines, showcased (Director): swept up twice, and strong over the card at the end.
    # 40-45 keeps the colour with the lines through it; 70-80 turned it to grey waves (measured on the card).
    curves = json.dumps({"bend": [[0, 0], [4.0, 0], [5.5, 40], [7.5, 40], [8.5, 8], [10.0, 8], [11.5, 45], [12.5, 35],
                                  [13.6, 45], [15.0, 45]]})
    chain = subprocess.Popen(["node", BEND, PERFORM, over, hits, curves], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
for n in range(SECONDS * FPS):
    t = n / FPS
    fr = frame(t)
    if chain:                                          # the whole picture through the chain, line and card included
        chain.stdin.write(fr.resize((752, 240), Image.BOX).convert("RGBA").tobytes()); chain.stdin.flush()
        out = chain.stdout.read(736 * 240 * 4)
        fr = Image.frombytes("RGBA", (736, 240), out).convert("RGB").resize((W, H), Image.BICUBIC)
    enc.stdin.write(fr.tobytes())
if chain:
    chain.stdin.close(); chain.wait()
enc.stdin.close(); enc.wait()
print(OUT, "ok" if enc.returncode == 0 else "FAILED", flush=True)
