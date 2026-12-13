"""Card text contrast over footage (Design Direction 05; WCAG 2.2: 4.5:1 small text, 3:1 large).

    python3 platform/engine/tools/card_contrast_check.py <dir with the admitted loop clips>

For each refined look, composites the card over each clip at 1, 4, 7 and 10 s and measures the 90th-percentile
luminance of the picture in a 4 px ring around the glyphs, 1 px out from their edges (what surrounds the letters), against the white text.
"""
import io, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, '.')
from club66_engine.cards import render_card, CANVAS_X, CANVAS_Y
S = sys.argv[1] if len(sys.argv) > 1 else './'
clips = {'isf-mirror': S+'loop-isf-mirror.mp4', 'isf-fringe': S+'loop-isf-fringe.mp4', 'frei0r-vertigo': S+'loop-frei0r-vertigo.mp4',
         'textmode': S+'tm/out/loop-promo-tm.mp4', 'softened-promo': S+'tm/out/loop-promo-tmix10.mp4', 'chromatic-candy': S+'chrom/candy.mp4',
         'chromatic-citrus': S+'chrom/citrus.mp4'}
def lum(rgb):
    c = rgb / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
def frame(f, t):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(t), '-i', f, '-frames:v', '1', '-vf', 'scale=1920:1080', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True).stdout
    return Image.open(io.BytesIO(raw)).convert('RGBA')
for style in ('line', 'glass', 'type'):
    card = render_card('DJ Dan', 'TWO YEARS · club66.tv', 'assets/logo.png', style=style, visual='Lumen')
    a = np.asarray(card)[..., 3]; rgb = np.asarray(card)[..., :3].astype(float)
    text = (a > 200) & (rgb.min(axis=2) > 200)                       # the white glyph pixels
    # The ring starts 1 px out: the glyphs' own anti-aliased edges are not footage. Without the gap the edges
    # dominate the 90th percentile and the reading sits near 5:1 even on black (true 21:1). Audit 43.
    dil = lambda m, k: np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))) > 0
    ring = dil(text, 11) & ~dil(text, 3)
    worst = []
    for name, f in clips.items():
        for t in (1, 4, 7, 10):
            im = frame(f, t); im.alpha_composite(card, (CANVAS_X, CANVAS_Y))
            px = np.asarray(im)[CANVAS_Y:CANVAS_Y + card.height, CANVAS_X:CANVAS_X + card.width, :3].astype(float)
            L = np.percentile(lum(px[ring]), 90)                         # bright end of what surrounds the letters
            worst.append(((1.0 + 0.05) / (L + 0.05), name, t))
    worst.sort()
    r = worst[0]
    print(f"{style:6s} worst {r[0]:.1f}:1 ({r[1]} @ {r[2]} s)  median {sorted(w[0] for w in worst)[len(worst)//2]:.1f}:1  "
          f"below 4.5: {sum(w[0] < 4.5 for w in worst)}/{len(worst)}  below 3.0: {sum(w[0] < 3.0 for w in worst)}/{len(worst)}")
