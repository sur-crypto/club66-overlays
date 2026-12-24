"""Build a private single-file instrument from the lab and its existing motion fixture."""
import base64
import html
import os
import io
import json
import re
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


def bumpers():
    """Optional, local-only: ANALOG_BUMPERS names a folder whose MP4s become source buttons, in the order of the number
    each name starts with, labelled with the rest of the name ("1 INTRO.mp4" is INTRO); those without a number follow, by
    name. Never in the repository: a page built with them carries them."""
    if not os.environ.get('ANALOG_BUMPERS'):
        return []
    found=[]
    for p in Path(os.environ['ANALOG_BUMPERS']).resolve().iterdir():
        # Hidden files (macOS's ._ copies on other drives) are not clips.
        if p.name.startswith('.') or not p.is_file() or p.suffix.lower()!='.mp4':
            continue
        # The number counts when a separator or nothing follows it: "3D TITLE" has none, and keeps its name.
        m=re.match(r'(\d+)(?:[\s._\-\u2013\u2014]+|$)',p.stem)
        label=(p.stem[m.end():] if m else p.stem).strip() or p.stem
        found.append((int(m.group(1)) if m else float('inf'),label.casefold(),p.name,label,p))
    return [('bumper%d'%(i+1),label,p) for i,(*_,label,p) in enumerate(sorted(found))]


def repository():
    """The git work tree this engine is in, if any."""
    return next((d for d in [ROOT,*ROOT.parents] if (d/'.git').exists()),None)


def clips(local=()):
    root = ROOT.parent / 'assets'
    paths = {'titleClip':'band/two-years-band-black.mp4',
             'gridClip':'visuals/clips/c66-lattice.mp4',
             'spinClip':'visuals/clips/c66-spiral.mp4'}
    # Optional, local-only demo inputs. No network fetches.
    if os.environ.get('ANALOG_SAMPLES'):
        folder=Path(os.environ['ANALOG_SAMPLES']).resolve()
        for key,filename in [('filmClip','friday.mp4'),('flowerClip','flower.mp4')]:
            paths[key]=folder/filename
    found={key:'data:video/mp4;base64,'+base64.b64encode((root/path).read_bytes()).decode()
           for key,path in paths.items() if (root/path).is_file()}
    # Local clips ride outside the script, each in an inert element the page reads once as it starts (see app.js).
    for key,_,_ in local:
        found[key]='#'+key+'Data'
    return found


def build():
    local=bumpers()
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
              'clips':clips(local),'patches':PATCHES,'presets':{name:list(vars(c).values()) for name,c in PRESETS.items()},
              'vert':(ROOT/'screen.vert').read_text(), 'frag':(ROOT/'analog.frag').read_text(),
              'camera':(ROOT/'camera.frag').read_text(), 'glass':(ROOT/'glass.frag').read_text(),
              'halo':(ROOT/'halo.frag').read_text(), 'synth':(ROOT/'synth.frag').read_text()}
    template=(ROOT/'index.in.html').read_text().replace('<!--BUMPERS-->',''.join(
        '<button id="%s" hidden>%s</button>'%(key,html.escape(label)) for key,label,_ in local)).replace(
        '<!--BUMPER-DATA-->',''.join('<script type="application/octet-stream" id="%sData">%s</script>'%(
        key,base64.b64encode(path.read_bytes()).decode()) for key,_,path in local))
    for part in ['sampler','deck','mapping','receiver','signal','camera','tempo','listen','mod','synth','scan','mosh']:
        template=template.replace('/*'+part.upper()+'*/',(ROOT/(part+'.js')).read_text())
    return template.replace('/*ASSETS*/',json.dumps(assets)).replace(
        '/*CONTROL*/',(ROOT/'controls.js').read_text()).replace('/*APP*/',(ROOT/'app.js').read_text()).replace(
        '/*LIVE*/',(ROOT/'performance.js').read_text())


if __name__ == '__main__':
    out=Path(sys.argv[1]).resolve()
    # A page built with local bumpers carries them: it is never written where it could be committed.
    if bumpers() and repository() and out.is_relative_to(repository()):
        sys.exit('ANALOG_BUMPERS: the page carries the clips. Write it outside the repository.')
    out.write_text(build(),encoding='utf-8')
