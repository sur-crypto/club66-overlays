"""Pure creative compositor and manual beat grid for Smart VJ staging.

RGB display-referred float [0,1], straight alpha, opaque output. This is not
a safety certification or a playout source. No GStreamer, I/O or audio mutation.
"""
from dataclasses import dataclass
import math
import numpy as np

MODES = ("normal", "add", "subtract", "reverse_subtract", "multiply", "screen",
         "difference", "exclusion", "overlay", "soft_light", "hard_light", "darken", "lighten")

def unit(v):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("nonfinite parameter")
    return max(0., min(1., v))

def blend(b, s, mode):
    if mode == "normal": r = s
    elif mode == "add": r = b + s
    elif mode == "subtract": r = b - s
    elif mode == "reverse_subtract": r = s - b
    elif mode == "multiply": r = b * s
    elif mode == "screen": r = 1 - (1-b)*(1-s)
    elif mode == "difference": r = np.abs(b-s)
    elif mode == "exclusion": r = b+s-2*b*s
    elif mode == "overlay": r = np.where(b <= .5, 2*b*s, 1-2*(1-b)*(1-s))
    elif mode == "hard_light": r = np.where(s <= .5, 2*b*s, 1-2*(1-b)*(1-s))
    elif mode == "soft_light":
        d = np.where(b <= .25, ((16*b-12)*b+4)*b, np.sqrt(b))
        r = np.where(s <= .5, b-(1-2*s)*b*(1-b), b+(2*s-1)*(d-b))
    elif mode == "darken": r = np.minimum(b,s)
    elif mode == "lighten": r = np.maximum(b,s)
    else: raise ValueError("unknown blend mode")
    return np.clip(r,0,1)

def rgb(frame):
    a = np.asarray(frame)
    if a.ndim != 3 or a.shape[2] not in (3,4):
        raise ValueError("expected RGB or RGBA frame")
    a = a.astype(np.float32) / (255. if a.dtype == np.uint8 else 1.)
    if not np.isfinite(a).all():
        raise ValueError("nonfinite frame")
    return np.clip(a,0,1)

@dataclass(frozen=True)
class Layer:
    frame: np.ndarray
    mode: str = "normal"
    opacity: float = 1.
    enabled: bool = True
    mask: np.ndarray | None = None
    key: str = "none"
    threshold: float = .35
    softness: float = .12

def composite(layers, shape):
    """Bottom-to-top order. Per-pixel coverage = source alpha * mask * opacity.
    Luma key removes dark pixels; green key removes green-dominant pixels.
    All sources must have the same dimensions. Station graphics are not inputs.
    """
    h,w = shape
    if not 0 < h*w <= 1920*1080 or len(layers)>3:
        raise ValueError("staging capacity: <=3 layers, <=1080p")
    out = np.zeros((h,w,3),dtype=np.float32)
    for l in layers:
        if not l.enabled: continue
        a = rgb(l.frame)
        if a.shape[:2] != (h,w): raise ValueError("frame dimensions")
        s = a[:,:,:3]
        coverage = (a[:,:,3:4].copy() if a.shape[2]==4 else np.ones((h,w,1),np.float32))
        if l.mask is not None:
            m = np.asarray(l.mask,dtype=np.float32)
            if m.shape != (h,w) or not np.isfinite(m).all(): raise ValueError("mask")
            coverage *= np.clip(m,0,1)[:,:,None]
        if l.key != "none":
            if l.key == "luma":
                v = s @ np.array([.2126,.7152,.0722],dtype=np.float32)
            elif l.key == "green":
                v = 1-np.clip(s[:,:,1]-np.maximum(s[:,:,0],s[:,:,2]),0,1)
            else: raise ValueError("unknown key")
            coverage *= np.clip((v-unit(l.threshold))/max(.001,unit(l.softness)),0,1)[:,:,None]
        coverage *= unit(l.opacity)
        out += coverage * (blend(out,s,l.mode)-out)
    return np.rint(np.clip(out,0,1)*255).astype(np.uint8)

class BeatClock:
    """Monotonic manual beat grid. No claim of automatic tempo/downbeat detection."""
    def __init__(self,bpm=120.,now=0.):
        self.taps=[]
        self.epoch=float(now)
        self.bpm=120.
        self.set_bpm(bpm,now)
    def set_bpm(self,bpm,now):
        b=float(bpm)
        if not math.isfinite(b) or not 40<=b<=240: raise ValueError("BPM must be 40–240")
        phase=self.beats(now)
        self.bpm=b
        self.epoch=float(now)-phase*60/b
    def beats(self,now):
        return (float(now)-self.epoch)*self.bpm/60
    def reset(self,now):
        self.epoch=float(now)
        self.taps=[]
    def nudge(self,ms):
        n=float(ms)
        if not math.isfinite(n) or abs(n)>250: raise ValueError("nudge limit 250ms")
        self.epoch += n/1000
    def tap(self,now):
        now=float(now)
        if self.taps and not .25 <= now-self.taps[-1] <= 1.5: self.taps=[]
        self.taps=(self.taps+[now])[-6:]
        if len(self.taps)>=3:
            self.set_bpm(60/float(np.median(np.diff(self.taps))),now)
            self.epoch=now
            return True
        return False
    def boundary(self,now,beats):
        if beats not in (0,1,4,8,16,32,64,128): raise ValueError("quantization")
        if beats==0: return float(now)
        k=math.floor(self.beats(now)/beats)+1
        return self.epoch+k*beats*60/self.bpm
    def status(self,now):
        b=self.beats(now)
        return {"bpm":round(self.bpm,2),"source":"manual/tap", "beat":int(math.floor(b)%4)+1,
                "bar":int(math.floor(b/4))+1,"phase":b%1}

def audio_features(samples, sample_rate):
    """Read-only PCM analysis for future bounded engine tap. Returns relative bands.
    Mono or frames x channels float PCM in [-1,1], at most one second.
    No beat detection; no modification to input.
    """
    a=np.asarray(samples,dtype=np.float32)
    if a.ndim==2: a=a.mean(axis=1)
    if a.ndim!=1 or not 8000<=sample_rate<=96000 or not 256<=len(a)<=sample_rate or not np.isfinite(a).all():
        raise ValueError("PCM bounds")
    p=np.abs(np.fft.rfft(a*np.hanning(len(a))))**2
    f=np.fft.rfftfreq(len(a),1/sample_rate)
    total=max(1e-12,float(p.sum()))
    return {"rms":float(np.sqrt(np.mean(a*a))),
            **{k:float(p[(f>=lo)&(f<hi)].sum()/total) for k,lo,hi in
               [("low",20,250),("mid",250,2500),("high",2500,20000)]}}
