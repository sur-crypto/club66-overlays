"""Isolated visual synthesis lab. No engine, network, audio or TAKE authority.

Original procedural scenes; RGB uint8 output compatible with a future adapter.
SYNTH is a clearly labeled procedural proxy, not AI inference.
"""
from dataclasses import dataclass
import math
import ctypes
from pathlib import Path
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

# Original ASCII-like 5x7 character cells, sorted by ink coverage.
CHARACTERS = {
    " ": ("00000",)*7,
    ".": ("00000","00000","00000","00000","00000","00100","00100"),
    ":": ("00000","00100","00100","00000","00100","00100","00000"),
    "-": ("00000","00000","00000","11111","00000","00000","00000"),
    "+": ("00000","00100","00100","11111","00100","00100","00000"),
    "*": ("00000","10101","01110","11111","01110","10101","00000"),
    "#": ("01010","01010","11111","01010","11111","01010","01010"),
    "@": ("01110","10001","10111","10101","10111","10000","01110"),
    "%": ("11001","11010","00100","01000","10110","00110","00000"),
    "8": ("01110","11011","11011","01110","11011","11011","01110"),
    "M": ("11011","11111","11111","10101","10101","10101","10101"),
}
CHARACTER_ATLAS = np.array(sorted(
    ([[int(c) for c in row] for row in glyph] for glyph in CHARACTERS.values()),
    key=lambda g:sum(map(sum,g))),dtype=np.uint8)

def _native_signal():
    lib=Path(__file__).with_name("libsignal_lab.so")
    if not lib.is_file():
        return None
    fn=ctypes.CDLL(str(lib.resolve())).c66_signal
    fn.argtypes=[ctypes.c_int]*3+[ctypes.c_float]*3+[ctypes.c_int]+[ctypes.c_void_p]*12
    fn.restype=None
    return fn

class Renderer:
    """Native-resolution output. Procedural glyphs evaluate at cell centers;
    input pictures pool complete/partial cells. Signal synthesis is per pixel.
    Each grayscale scene retains a single uint8 plane, OFFSET retains RGB.
    """
    def __init__(self,width=320,height=180,*,native=True):
        if not isinstance(width,int) or not isinstance(height,int) or not (64<=width<=1920 and 48<=height<=1080):
            raise ValueError("lab resolution out of bounds")
        self.width,self.height=width,height
        self.xx=np.arange(width,dtype=np.int32)[None,:]
        self.yy=np.arange(height,dtype=np.int32)[:,None]
        self.x=(self.xx.astype(np.float32)-width/2)/(height/2)
        self.y=(self.yy.astype(np.float32)-height/2)/(height/2)
        # Cache stationary phase terms. No full-frame trigonometry per SIGNAL frame.
        radial=7*np.sqrt(self.x*self.x+self.y*self.y)
        self.radcos=np.cos(radial)
        self.radsin=np.sin(radial)
        self.stripes=(.90+.10*np.sin(self.yy.astype(np.float32)*math.pi*.5))
        self._cell_cache=None
        self._native=_native_signal() if native else None
        if self._native is not None:
            self._xsin=np.sin(5*self.x).astype(np.float32).ravel()
            self._xcos=np.cos(5*self.x).astype(np.float32).ravel()
            self._scratch=np.empty((height,width),dtype=np.float32)
        self.reset()

    def reset(self):
        self.previous=None
        self.density_state=None
        self.scene=None
        self.last=None
        self.smooth=np.zeros(4,np.float32)

    def _cells(self,cell):
        if self._cell_cache is None or self._cell_cache[0]!=cell:
            h,w=self.height,self.width
            rows=(h+cell-1)//cell; cols=(w+cell-1)//cell
            x=(np.minimum(np.arange(cols)*cell+cell*.5,w-.5).astype(np.float32)[None,:]-w/2)/(h/2)
            y=(np.minimum(np.arange(rows)*cell+cell*.5,h-.5).astype(np.float32)[:,None]-h/2)/(h/2)
            radius=np.sqrt(x*x+y*y)
            angle=np.arctan2(y,x)
            # Fit a 5x7 character to the cell, with a side/bottom gutter.
            gy=np.arange(cell)*8//cell
            gx=np.arange(cell)*6//cell
            atlas=np.pad(CHARACTER_ATLAS,((0,0),(0,1),(0,1)))
            tiles=atlas[:,gy[:,None],gx[None,:]]
            self._cell_cache=(cell,rows,cols,x,y,radius,angle,tiles)
        return self._cell_cache

    @staticmethod
    def _field(x,y,radius,p):
        return np.clip(.5+.25*np.sin(5*x+2*np.sin(4*y+p)+p)+.22*np.cos(7*radius-2*p),0,1)

    def _glyph(self,scene,p,mid,source):
        cell,rows,cols,x,y,radius,angle,tiles=self._cells(scene.density)
        if source is not None:
            luma=source.astype(np.float32) @ np.array([.2126,.7152,.0722],np.float32)/255.
            h,w=self.height,self.width
            pooled=np.pad(luma,((0,rows*cell-h),(0,cols*cell-w)),mode="edge").reshape(rows,cell,cols,cell).mean((1,3))
        elif scene.preset=="VECTOR":
            pooled=np.clip(.5+.36*np.cos(14*radius-4*p)*np.cos(4*angle+p),0,1)
        elif scene.preset=="FIELD TYPE":
            pooled=np.clip(.5+.48*np.sin(9*x+3*np.cos(4*y+p)+p),0,1)
        else:
            pooled=self._field(x,y,radius,p)
        n=len(tiles)-1
        continuous=np.clip(pooled*n+mid*.6,0,n)
        candidate=np.rint(continuous).astype(np.uint8)
        if self.density_state is None:
            self.density_state=candidate
        else:
            self.density_state=np.where(np.abs(continuous-self.density_state)>.68,candidate,self.density_state)
        ink=tiles[self.density_state].transpose(0,2,1,3).reshape(rows*cell,cols*cell)[:self.height,:self.width]
        return ink*np.uint8(round((.58+.12*scene.intensity)*255))+np.uint8(18)

    def _signal(self,scene,p,low,source):
        w=self.width
        # Row-wise displacement, analytic phase and cached radial sin/cos.
        wave=np.sin(self.yy.astype(np.float32)*.13+p*2)+.4*np.sin(self.yy.astype(np.float32)*.027-p*3)
        shift=np.rint(wave*(3+20*scene.intensity+9*low)).astype(np.int32)
        if scene.preset=="FIELD":
            shift//=2
        if source is None:
            luma=.5+.25*np.sin(5*self.x+2*np.sin(4*self.y+p)+p)
            luma+=self.radcos*(.22*math.cos(2*p))
            luma+=self.radsin*(.22*math.sin(2*p))
            np.clip(luma,0,1,out=luma)
        else:
            luma=source.astype(np.float32) @ np.array([.2126,.7152,.0722],np.float32)/255.
        ix=(self.xx+shift)%w
        a=luma[self.yy,ix]*self.stripes
        if scene.preset=="OFFSET":
            # Small color split; process the RGB state independently.
            picture=np.stack((.88*a+.12*np.roll(a,3,axis=1),a,.88*a+.12*np.roll(a,-3,axis=1)),axis=-1)
        else:
            picture=a
        if scene.preset=="ECHO" and self.previous is not None:
            gain=min(.65,scene.feedback*.65)
            picture=(1-gain)*picture+gain*np.roll(self.previous,2,axis=1)/255.
        return np.rint(np.clip(picture,.04,.82)*255).astype(np.uint8)

    def _signal_compiled(self,scene,p,low,source,limit):
        phase=2*np.sin(4*self.y+p)+p
        ys=np.sin(phase).astype(np.float32).ravel()
        yc=np.cos(phase).astype(np.float32).ravel()
        wave=np.sin(self.yy.astype(np.float32)*.13+p*2)+.4*np.sin(self.yy.astype(np.float32)*.027-p*3)
        shift=np.rint(wave*(3+20*scene.intensity+9*low)).astype(np.int32)
        if scene.preset=="FIELD":
            shift//=2
        mode={"FIELD":0,"OFFSET":1,"ECHO":2}[scene.preset]
        shape=(self.height,self.width,3) if mode==1 else (self.height,self.width)
        out=np.empty(shape,dtype=np.uint8)
        # Keep contiguous buffers alive through synchronous call.
        src=np.ascontiguousarray(source) if source is not None else None
        arrays=(self._xsin,self._xcos,ys,yc,self.radcos,self.radsin,
                self.stripes,shift,src,self.previous,self._scratch,out)
        self._native(self.width,self.height,mode,.22*math.cos(2*p),.22*math.sin(2*p),
                     min(.65,scene.feedback*.65),limit,
                     *(None if a is None else a.ctypes.data for a in arrays))
        return out

    def render(self,scene: Scene,time_s: float,features=Features(),source=None):
        if scene.family not in PILOT_FAMILIES:
            raise ValueError("Deferred family: not available in the reviewed pilot lab")
        t=float(time_s)
        if not math.isfinite(t) or t<0:
            raise ValueError("invalid clock")
        if source is not None and (not isinstance(source,np.ndarray) or source.shape!=(self.height,self.width,3) or source.dtype!=np.uint8):
            raise ValueError("source must be same-size uint8 RGB")
        if self.scene!=scene or (self.last is not None and (t<self.last or t-self.last>1)):
            self.reset()
        dt=0. if self.last is None else min(t-self.last,.1)
        self.scene,self.last=scene,t
        self.smooth+=(features.values()-self.smooth)*(1-math.exp(-dt/.25))
        low,mid,high,energy=self.smooth
        p=t*(.15+scene.speed*.65)+scene.seed%997*.017
        compiled=scene.family=="SIGNAL" and self._native is not None
        limit=int(min(.12,dt*2.)*255)
        if compiled:
            picture=self._signal_compiled(scene,p,low,source,limit)
        elif scene.family=="SIGNAL":
            picture=self._signal(scene,p,low,source)
        else:
            picture=self._glyph(scene,p,mid,source)
        # Integer saturating temporal slew. Bounds still apply; not flash certification.
        if self.previous is not None and not compiled:
            lo=np.maximum(self.previous,limit)-np.uint8(limit)
            hi=np.minimum(self.previous,255-limit)+np.uint8(limit)
            np.maximum(picture,lo,out=picture)
            np.minimum(picture,hi,out=picture)
        self.previous=picture
        if picture.ndim==2:
            return np.repeat(picture[:,:,None],3,axis=2)
        return picture.copy()
