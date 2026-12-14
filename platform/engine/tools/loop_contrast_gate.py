"""Contrast gate for show loops (audits 43 and 45): card text over each loop must pass before the loop is loaded.

    python3 tools/loop_contrast_gate.py [--style red] [--json OUT.json] LOOP.mp4 ...     (from platform/engine)

For each loop, the card for the chosen look is composited over 4 frames (10, 35, 60 and 85 % of its length). The
90th-percentile luminance of a 4 px ring around the glyphs, starting 1 px out from their edges (the glyphs' own
anti-aliased edges are not footage), is measured against the text colour. White small text needs 4.5:1 (WCAG 2.2);
the red look's 96 px ExtraBold red name is large text and needs 3:1. A loop passes only if every frame passes.
Prints one line per loop and a JSON report; changes nothing.
"""
import argparse
import io
import json
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, '.')
from club66_engine.cards import render_card, CANVAS_X, CANVAS_Y  # noqa: E402


def lum(rgb):
    c = rgb / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def dilate(mask, k):
    return np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))) > 0


def frames(path):
    d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                             capture_output=True, text=True).stdout or 0)
    for q in (.1, .35, .6, .85):
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{d * q:.2f}', '-i', path, '-frames:v', '1', '-vf', 'scale=1920:1080',
                              '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True).stdout
        if raw:
            yield round(d * q, 1), Image.open(io.BytesIO(raw)).convert('RGBA')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--style', default='red')
    ap.add_argument('--json')
    ap.add_argument('loops', nargs='+')
    args = ap.parse_args()
    card = render_card('DJ Dan', 'TWO YEARS · club66.tv', 'assets/logo.png', style=args.style, visual='Lumen')
    a = np.asarray(card)[..., 3]
    rgb = np.asarray(card)[..., :3].astype(float)
    opaque = a > 200
    inks = {'white': (opaque & (rgb.min(axis=2) > 200), 1.0, 4.5),
            'red': (opaque & (rgb[..., 0] > 200) & (rgb[..., 1] < 80) & (rgb[..., 2] < 80), float(lum(np.array([255., 23., 23.]))), 3.0)}
    inks = {k: (m, Lt, need, dilate(m, 11) & ~dilate(m, 3)) for k, (m, Lt, need) in inks.items() if m.sum() >= 50}
    report = {'style': args.style, 'loops': {}}
    for path in args.loops:
        worst = {k: (99.0, None) for k in inks}
        n = 0
        for t, im in frames(path):
            n += 1
            im.alpha_composite(card, (CANVAS_X, CANVAS_Y))
            px = np.asarray(im)[CANVAS_Y:CANVAS_Y + card.height, CANVAS_X:CANVAS_X + card.width, :3].astype(float)
            for k, (_, Lt, _, ring) in inks.items():
                L = float(np.percentile(lum(px[ring]), 90))
                r = (max(Lt, L) + .05) / (min(Lt, L) + .05)
                if r < worst[k][0]:
                    worst[k] = (round(r, 2), t)
        ok = n == 4 and all(worst[k][0] >= inks[k][2] for k in inks)
        report['loops'][path.split('/')[-1]] = {'pass': ok, 'frames': n,
                                                **{k: {'worst': worst[k][0], 'at_s': worst[k][1], 'needs': inks[k][2]} for k in inks}}
        print(f"{'PASS' if ok else 'FAIL'}  {path.split('/')[-1]:44s} " +
              '  '.join(f"{k} {worst[k][0]:.1f}:1 (needs {inks[k][2]})" for k in inks) + ('' if n == 4 else f"  only {n}/4 frames"))
    if args.json:
        with open(args.json, 'w') as f:
            json.dump(report, f, indent=1)


if __name__ == '__main__':
    main()
