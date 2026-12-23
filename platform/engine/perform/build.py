"""Build a private single-file instrument from the lab and its existing motion fixture."""
import base64
import os
import io
import json
from pathlib import Path
from groove import groove
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from tools.analog_demo import skyline, palm, W, H, Image, ImageDraw
from looks import PRESETS, PATCHES
from ident import ident


def png(im):
    buf = io.BytesIO()
    im.save(buf, 'PNG', optimize=True)
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def clips():
    root = ROOT.parent / 'assets'
    paths = {'titleClip':'band/two-years-band-black.mp4',
             'gridClip':'visuals/clips/c66-lattice.mp4',
             'spinClip':'visuals/clips/c66-spiral.mp4'}
    # Optional, local-only demo inputs. No network fetches.
    if os.environ.get('ANALOG_SAMPLES'):
        folder=Path(os.environ['ANALOG_SAMPLES']).resolve()
        for key,filename in [('filmClip','friday.mp4'),('flowerClip','flower.mp4')]:
            paths[key]=folder/filename
    return {key:'data:video/mp4;base64,'+base64.b64encode((root/path).read_bytes()).decode()
            for key,path in paths.items() if (root/path).is_file()}


def build():
    trees = Image.new('RGBA', (W+1000, H))
    draw = ImageDraw.Draw(trees)
    for i in range(6):
        palm(draw, 98+i*324, [109,156,81,134][i%4], [104,73,97][i%3], i)
    draw.rectangle((0,355,trees.width,H),fill="#080819")
    for y, color in enumerate(('#86456b','#44295f','#261e47')):
        draw.rectangle((0,364+14*y,trees.width,367+14*y),fill=color)
    for x in range(0,trees.width,191):
        draw.rectangle((x,350,x+6,H),fill='#080819')
    assets = {'beat':'data:audio/wav;base64,'+base64.b64encode(groove()).decode(),
              'ident':png(ident()),'back':png(skyline()), 'front':png(trees),
              'clips':clips(),'patches':PATCHES,'presets':{name:list(vars(c).values()) for name,c in PRESETS.items()},
              'vert':(ROOT/'screen.vert').read_text(), 'frag':(ROOT/'analog.frag').read_text(),
              'camera':(ROOT/'camera.frag').read_text(), 'glass':(ROOT/'glass.frag').read_text(),
              'halo':(ROOT/'halo.frag').read_text()}
    template=(ROOT/'index.in.html').read_text()
    for part in ['sampler','deck','mapping','receiver','signal','camera','tempo','mod','scan','mosh']:
        template=template.replace('/*'+part.upper()+'*/',(ROOT/(part+'.js')).read_text())
    return template.replace('/*ASSETS*/',json.dumps(assets)).replace(
        '/*CONTROL*/',(ROOT/'controls.js').read_text()).replace('/*APP*/',(ROOT/'app.js').read_text()).replace(
        '/*LIVE*/',(ROOT/'performance.js').read_text())


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(build(),encoding='utf-8')
