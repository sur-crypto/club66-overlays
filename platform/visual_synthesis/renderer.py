"""Isolated visual synthesis lab. No engine, network, audio or TAKE authority.

Original procedural scenes; RGB uint8 output compatible with a future adapter.
SYNTH is a clearly labeled procedural proxy, not AI inference.
"""
from dataclasses import dataclass
import math
import numpy as np

PILOT_FAMILIES = frozenset(('SIGNAL', 'GLYPH'))

PRESETS = {
    "SIGNAL": ("FIELD", "OFFSET", "ECHO"),
    "GLYPH": ("GRID", "VECTOR", "FIELD TYPE"),
    "TYPE": ("INDEX", "FOLD", "REGISTER"),
    "RASTER": ("DITHER", "HALFTONE"),
    "MATTER": ("FLOW", "CONTOUR"),
    "SYNTH": ("PROCEDURAL PROXY",),
}
# Original 5x7 pixel forms. No embedded third-party font.
LETTERS = {
    "C": ("01111","10000","10000","10000","10000","10000","01111"),
    "L": ("10000","10000","10000","10000","10000","10000","11111"),
    "U": ("10001","10001","10001","10001","10001","10001","01110"),
    "B": ("11110","10001","10001","11110","10001","10001","11110"),
    "6": ("01110","10000","10000","11110","10001","10001","01110"),
    "T": ("11111","00100","00100","00100","00100","00100","00100"),
    "W": ("10001","10001","10001","10101","10101","11011","10001"),
    "O": ("01110","10001","10001","10001","10001","10001","01110"),
    "Y": ("10001","10001","01010","00100","00100","00100","00100"),
    "E": ("11111","10000","10000","11110","10000","10000","11111"),
    "A": ("01110","10001","10001","11111","10001","10001","10001"),
    "R": ("11110","10001","10001","11110","10100","10010","10001"),
    "S": ("01111","10000","10000","01110","00001","00001","11110"),
    " ": ("00000",)*7,
}
# Density atlas: explicit stable coverage order, from space to dense grid.
GLYPHS = ("0000000000000000","0000000000100000","0000010000100000",
          "0000010000100100","0000011001100000","1000011001100001",
          "1001011001101001","1010010110100101","1110011010010111",
          "1111111111111111")
ATLAS = np.array([[int(c) for c in g] for g in GLYPHS], dtype=np.float32).reshape(-1,4,4)

def bounded(v, low=0., high=1.):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("nonfinite parameter")
    return min(high, max(low, v))

@dataclass(frozen=True)
class Features:
    low: float = 0.
    mid: float = 0.
    high: float = 0.
    energy: float = 0.
    fresh: bool = False

    def values(self):
        if self.fresh is not True:
            return np.zeros(4, np.float32)
        return np.array([bounded(v) for v in (self.low,self.mid,self.high,self.energy)],np.float32)

@dataclass(frozen=True)
class Scene:
    family: str
    preset: str
    seed: int = 66
    intensity: float = .65
    speed: float = .5
    density: int = 12
    feedback: float = .25
    text: str = "CLUB66"

    def __post_init__(self):
        if self.family not in PRESETS or self.preset not in PRESETS[self.family]:
            raise ValueError("unknown family/preset")
        for key in ("intensity","speed","feedback"):
            if not 0 <= float(getattr(self,key)) <= 1:
                raise ValueError("parameter out of range")
        if not isinstance(self.seed,int) or not 0<=self.seed<=2**32-1:
            raise ValueError("seed")
        if not isinstance(self.density,int) or not 6<=self.density<=40:
            raise ValueError("density cell size")
        if self.text not in ("CLUB66","TWO YEARS"):
            raise ValueError("lab text allowlist")

def _word(text):
    return np.concatenate([np.pad(np.array([[int(c) for c in row] for row in LETTERS[ch]],np.float32),
                                  ((0,0),(0,1))) for ch in text],axis=1)

class Renderer:
    def __init__(self,width=320,height=180):
        if not isinstance(width,int) or not isinstance(height,int) or not (64<=width<=1920 and 48<=height<=1080):
            raise ValueError("lab resolution out of bounds")
        self.width,self.height=width,height
        yy,xx=np.indices((height,width),dtype=np.float32)
        self.xx,self.yy=xx,yy
        self.x=(xx-width/2)/(height/2)
        self.y=(yy-height/2)/(height/2)
        self.reset()

    def reset(self):
        self.previous=None
        self.density_state=None
        self.scene=None
        self.last=None
        self.smooth=np.zeros(4,np.float32)

    def render(self,scene: Scene, time_s: float, features=Features(), source=None):
        if scene.family not in PILOT_FAMILIES:
            raise ValueError('Deferred family: not available in the reviewed pilot lab')
        t=float(time_s)
        if not math.isfinite(t) or t<0:
            raise ValueError("invalid clock")
        if self.scene != scene or (self.last is not None and (t<self.last or t-self.last>1)):
            self.reset()
        dt=0. if self.last is None else min(t-self.last,.1)
        self.scene,self.last=scene,t
        target=features.values()
        self.smooth += (target-self.smooth)*(1-math.exp(-dt/.25))
        low,mid,high,energy=self.smooth
        s=scene.intensity
        p=t*(.15+scene.speed*.65)+scene.seed%997*.017
        x,y=self.x,self.y
        radius=np.sqrt(x*x+y*y)
        angle=np.arctan2(y,x)
        field=.5+.25*np.sin(5*x+2*np.sin(4*y+p)+p)+.22*np.cos(7*radius-p*2)
        if source is not None:
            if not isinstance(source,np.ndarray) or source.shape!=(self.height,self.width,3) or source.dtype!=np.uint8:
                raise ValueError("source must be same-size uint8 RGB")
            luma=(source.astype(np.float32) @ np.array([.2126,.7152,.0722],np.float32))/255.
        else:
            luma=np.clip(field,0,1)
        if scene.family=="SIGNAL":
            # Spatial pixel displacement only, never encoded packet manipulation.
            wave=np.sin(self.yy*.13+p*2)+.4*np.sin(self.yy*.027-p*3)
            shift=np.rint(wave*(3+20*s+9*low)).astype(np.int32)
            if scene.preset=="FIELD":
                shift//=2
            ix=(self.xx.astype(np.int32)+shift)%self.width
            a=luma[self.yy.astype(np.int32),ix]
            stripes=.90+.10*np.sin(self.yy*math.pi*.5)
            a=a*stripes
            if scene.preset=="OFFSET":
                r=np.roll(a,3,axis=1); b=np.roll(a,-3,axis=1)
                picture=np.stack((.88*a+.12*r,a,.88*a+.12*b),axis=-1)
            else:
                picture=np.repeat(a[:,:,None],3,axis=2)
            if scene.preset=="ECHO" and self.previous is not None:
                gain=min(.65,scene.feedback*.65)
                picture=(1-gain)*picture+gain*np.roll(self.previous,2,axis=1)
        elif scene.family=="GLYPH":
            if scene.preset=="VECTOR" and source is None:
                luma=np.clip(.5+.36*np.cos(14*radius-4*p)*np.cos(4*angle+p),0,1)
            elif scene.preset=="FIELD TYPE" and source is None:
                luma=np.clip(.5+.48*np.sin(9*x+3*np.cos(4*y+p)+p),0,1)
            cell=scene.density
            # Pad at the right/bottom so all complete and partial cells have stable sampling.
            h,w=self.height,self.width
            ph=(-h)%cell; pw=(-w)%cell
            pooled=np.pad(luma,((0,ph),(0,pw)),mode="edge").reshape((h+ph)//cell,cell,(w+pw)//cell,cell).mean((1,3))
            continuous=np.clip(pooled*(len(ATLAS)-1)+mid*.6,0,len(ATLAS)-1)
            if self.density_state is None:
                self.density_state=np.rint(continuous).astype(np.int32)
            else:
                old=self.density_state
                self.density_state=np.where(np.abs(continuous-old)>.68,np.rint(continuous),old).astype(np.int32)
            iy=(np.arange(h)//cell)[:,None]; ix=(np.arange(w)//cell)[None,:]
            gy=((np.arange(h)%cell)*4//cell)[:,None]; gx=((np.arange(w)%cell)*4//cell)[None,:]
            ink=ATLAS[self.density_state[iy,ix],gy,gx]
            picture=np.repeat((.07+ink*(.58+.12*s))[:,:,None],3,axis=2)
        elif scene.family=="TYPE":
            word=_word(scene.text)
            scale=max(1,min(self.width//(word.shape[1]+4),self.height//12))
            u=(self.xx-self.width/2)/scale+word.shape[1]/2
            v=(self.yy-self.height/2)/scale+3.5
            if scene.preset=="FOLD":
                u=u+np.sin(v*.8+p)*s*(1+low)*2
            elif scene.preset=="REGISTER":
                v=(v+7.5+p*.5)%12-2
            valid=(u>=0)&(u<word.shape[1])&(v>=0)&(v<7)
            ink=word[np.clip(v.astype(int),0,6),np.clip(u.astype(int),0,word.shape[1]-1)]*valid
            picture=np.repeat((.06+.68*ink)[:,:,None],3,axis=2)
        elif scene.family=="RASTER":
            if scene.preset=="DITHER":
                bayer=np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]],np.float32)/16
                mask=luma>bayer[self.yy.astype(int)%4,self.xx.astype(int)%4]
            else:
                cell=scene.density
                dx=(self.xx%cell)/cell-.5; dy=(self.yy%cell)/cell-.5
                mask=dx*dx+dy*dy<luma*.21
            picture=np.repeat((.07+.68*mask)[:,:,None],3,axis=2)
        elif scene.family=="MATTER":
            f=np.sin(5*x+2*np.sin(3*y+p)+p)+np.cos(5*y-2*np.cos(3*x-p))
            a=.5+.23*f
            if scene.preset=="CONTOUR":
                a=.45+.28*np.cos(11*a+p*.3)
            picture=np.repeat(np.clip(a,.05,.85)[:,:,None],3,axis=2)
        else:
            # A non-AI placeholder for evaluating scene language; no inference or external I/O.
            f=np.sin(5*radius-2*p+np.sin(6*angle+p))
            a=.45+.23*f+.12*np.cos(4*x-3*y+p)
            picture=np.repeat(a[:,:,None],3,axis=2)
        # Restrained luminance and per-frame temporal slew, NOT flash certification.
        picture=np.clip(picture,.04,.82).astype(np.float32)
        if self.previous is not None:
            limit=min(.12,dt*2.)
            picture=self.previous+np.clip(picture-self.previous,-limit,limit)
        self.previous=picture.copy()
        return np.rint(picture*255).astype(np.uint8)
