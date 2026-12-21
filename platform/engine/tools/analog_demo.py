"""Silent local study. Run from platform/engine with PYTHONPATH=. and pipe RGB to FFmpeg.

The scene is an original synthetic motion test. No user media, audio or outputs are opened.
"""
import argparse
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from club66_engine.analog import Analog, Pad

W, H, FPS, SECONDS = 768, 432, 24, 16
FULL = (960, 660)


def skyline():
    rng = np.random.default_rng(66)
    # Dusk gradient with a distant illuminated ridge and two layers of buildings.
    stops = [0, 95, 185, 255, 300, H]
    colors = [(16, 21, 70), (83, 53, 143), (235, 88, 117), (255, 157, 75),
              (239, 64, 62), (50, 17, 60)]
    sky = np.stack([np.interp(np.arange(H), stops, ch) for ch in zip(*colors)], axis=1)
    im = Image.fromarray(np.tile(sky[:, None].astype('uint8'), (1,W+160,1)))
    d = ImageDraw.Draw(im)
    d.ellipse((476, 87, 644, 255), fill='#ffe587')
    xs = range(0, W+200, 18)
    ridge = [(x, 256+round(15*math.sin(x/45))+int(rng.integers(-7, 7))) for x in xs]
    d.polygon(ridge + [(W+200, H), (0,H)], fill='#803260')
    for layer, color in enumerate(('#442058','#16132f')):
        x = 0
        while x < W+160:
            w = int(rng.integers(15, 48))
            y = int(306 - 98*math.exp(-((x-355)/100)**2) - rng.integers(0,65) + layer*41)
            d.rectangle((x,y,x+w,H), fill=color)
            if rng.random() < .45:
                d.line((x+5,y,x+5,y-18),fill=color,width=2)
                d.point((x+5,y-18),fill='#ff8261')
            for j in range(y+5, 358, 8):
                for i in range(x+3,x+w-3,6):
                    if rng.random() < .28:
                        d.line((i,j,i+2,j),fill=('#fa8569','#ffe1a1','#ad92dc')[int(rng.integers(3))])
            x += w+2
    return im


def palm(d, x, y, size, seed):
    rng = np.random.default_rng(seed)
    col = '#0b091d'
    d.polygon([(x-3,y),(x+3,y),(x+31,H),(x+15,H)],fill=col)
    for a in range(13):
        angle = a*math.tau/13 + rng.uniform(-.09,.09)
        radius = size * rng.uniform(.72,1.16)
        dx,dy = radius*math.cos(angle),radius*math.sin(angle)*.69
        prev = (x,y)
        for i in range(1,26):
            u = i/25
            px,py = x+dx*u,y+dy*u+radius*.46*u*u
            d.line((prev,(px,py)),fill=col,width=3)
            length = radius * math.sin(math.pi*u)**.67 * rng.uniform(.12,.26)
            d.polygon([(px,py),(px+.12*dx,py+length),prev],fill=col)
            prev = px,py


def scene(bg, t):
    left = int(t*8)
    im = bg.crop((left,0,left+W,H))
    d = ImageDraw.Draw(im)
    for i in range(8):
        x = 98+i*324-int(t*92)
        if -155 < x < W+155:
            palm(d,x,[109,156,81,134][i%4], [104,73,97][i%3],i)
    d.rectangle((0,355,W,H),fill='#080819')
    for i in range(3):
        y = 364 + i*14
        d.rectangle((0,y,W,y+3),fill=('#86456b','#44295f','#261e47')[i])
        shift = int(t*(115+i*42))%164
        for x in range(-shift,W,164):
            d.line((x,y,x+41,y),fill=('#ff5839','#ffc472','#998dd5')[i],width=2)
    for x in range(-int(t*183)%191,W,191):
        d.rectangle((x,350,x+6,H),fill='#080819')
    return np.asarray(im)


def cue(t, pad):
    # State changes are scripted for comparison, not a broadcast automation mode.
    name = 'MONITOR' if t < 5 else 'TAPE' if t < 8 else 'ACID'
    bypass = t < 2 or t >= 14
    amount = max(0., math.sin(math.pi * min(1., max(0., (t-9)/4))))**2
    x, y = .94*amount, .99*amount
    if name != pad.preset:
        pad.select(name)
    if 9 < t < 13:
        pad.move(x, y)
    else:
        pad.release()
    return name, pad.current, bypass, *pad.xy


def demo(bold, mono):
    bg, fx, pad = skyline(), Analog(), Pad()
    fonts = {(kind, n): ImageFont.truetype(str(path), n) for kind,path in [('b',bold),('m',mono)]
             for n in (13,15,17,22,25)}
    for i in range(SECONDS*FPS):
        t = i/FPS
        name,c,off,x,y = cue(t, pad)
        original = scene(bg,t)
        output = fx.render(original,t,source='dusk',preset=name,controls=c,bypass=off)
        canvas = Image.new('RGB',FULL,'#080808')
        canvas.paste(Image.fromarray(output).resize((896,504),Image.Resampling.BILINEAR),(32,60))
        d = ImageDraw.Draw(canvas)
        def label(pos,txt,style='m',n=15,color='white',anchor='lm'):
            d.text(pos,txt,fill=color,font=fonts[style,n],anchor=anchor)
        label((32,31),'CLUB66','b',25)
        label((173,31),'ANALOG    /    01','m',15,'#bababa')
        label((493,31),'BYPASS' if off else name,'b',22,'white' if off else '#ff513d')
        label((928,31),f'OFFLINE     00:{int(t):02d}:{i%FPS:02d}','m',15,'#bababa','rm')
        for j,(key,val) in enumerate(vars(c).items()):
            u = 32+116*j
            label((u,595),key.upper(),'m',15,'#d2d2d2')
            label((u+97,595),'--' if off else str(round(val)),'m',15,'white','rm')
            d.rectangle((u,617,u+97,623),fill='#383838')
            if not off:
                d.rectangle((u,617,u+round(.97*val),623),fill='#ff513d' if j in (1,2) and x>.01 else '#eeeeee')
        d.rectangle((853,580,927,641),outline='#727272')
        label((890,610),'XY','m',13,'#8c8c8c','mm')
        if not off:
            a,b = 859+62*x,635-49*y
            d.ellipse((a-4,b-4,a+4,b+4),fill='#ff513d')
        yield canvas


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bold', type=Path, required=True, help='Local bold sans font')
    p.add_argument('--mono', type=Path, required=True, help='Local monospace font')
    args = p.parse_args()
    if sys.stdout.isatty():
        p.error('Pipe raw RGB stdout to a local file encoder.')
    for frame in demo(args.bold,args.mono):
        sys.stdout.buffer.write(frame.tobytes())
