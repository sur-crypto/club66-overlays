"""Offline musical analysis for CLUB66 isolated lab. No transport or live audio I/O.
Uses NumPy only. WAV is local 16-bit PCM; tempo/beat-zero are operator supplied.
No automatic beat tracking or claimed artist interpretation.
"""
from dataclasses import dataclass
import math
import wave
import numpy as np
from renderer import Features

@dataclass(frozen=True)
class MusicalFrame:
    low: float
    mid: float
    high: float
    energy: float
    onset: float
    beat_phase: float
    phrase_phase: float
    beat_index: int
    bar: int
    fresh: bool

    def render_features(self):
        # Independent band responses; modest onset accent, not a strobe.
        return Features(self.low, self.mid, self.high, self.energy, self.fresh)

def read_pcm(path, start_s=0., seconds=90.):
    if not math.isfinite(start_s) or start_s<0 or not 0<seconds<=120:
        raise ValueError("bounded excerpt required")
    with wave.open(str(path),"rb") as f:
        rate=f.getframerate()
        channels=f.getnchannels()
        if f.getsampwidth()!=2 or channels not in (1,2) or not 8000<=rate<=96000 or f.getcomptype()!="NONE":
            raise ValueError("mono/stereo 16-bit PCM WAV required")
        start=round(start_s*rate)
        if start>=f.getnframes():
            raise ValueError("excerpt starts after file end")
        f.setpos(start)
        data=f.readframes(round(seconds*rate))
    pcm=np.frombuffer(data,dtype="<i2").reshape(-1,channels).astype(np.float32)/32768.
    if not len(pcm):
        raise ValueError("empty excerpt")
    return rate,pcm

class AudioAnalyzer:
    def __init__(self,rate,bpm,beat_zero=0.,fps=30):
        if not isinstance(rate,int) or not 8000<=rate<=96000 or not math.isfinite(bpm) or not 60<=bpm<=200 or not math.isfinite(beat_zero) or fps!=30:
            raise ValueError("invalid analysis configuration")
        self.rate,self.bpm,self.beat_zero,self.fps=rate,float(bpm),float(beat_zero),fps
        self.n=round(rate*.085)
        self.window=np.hanning(self.n).astype(np.float32)
        freq=np.fft.rfftfreq(self.n,1/rate)
        self.bands=[(freq>=a)&(freq<b) for a,b in ((35,180),(180,2000),(2000,10000))]
        self.reset()

    def reset(self):
        self.smooth=np.zeros(4,np.float64)
        self.floor=np.full(4,.001)
        self.previous=None
        self.onset=0.
        self.last=-1

    def analyze(self,pcm,frame_index):
        if frame_index!=self.last+1:
            raise ValueError("analysis frames must be sequential; reset for a new excerpt")
        if not isinstance(pcm,np.ndarray) or pcm.ndim!=2 or pcm.shape[1] not in (1,2) or not len(pcm):
            raise ValueError("mono/stereo PCM matrix required")
        self.last=frame_index
        t=frame_index/self.fps
        end=min(len(pcm),round(t*self.rate)+1)
        begin=max(0,end-self.n)
        # Per-channel energy rather than mono cancellation.
        x=np.zeros((self.n,pcm.shape[1]),np.float32)
        if end>begin:
            x[-(end-begin):]=pcm[begin:end]
        spec=np.abs(np.fft.rfft(x*self.window[:,None],axis=0))**2
        spec=spec.mean(axis=1)
        rms=np.sqrt(np.mean(x*x))
        # Amplitude-scaled band energy, robust to sample-rate/window size.
        raw=np.array([math.sqrt(2*spec[m].sum())/self.window.sum() for m in self.bands]+[rms])
        # Adaptive peak follower; short attack, long release. Quiet inputs stay quiet.
        self.floor=np.maximum(raw,np.maximum(self.floor*.993,.001))
        target=np.clip(raw/self.floor,0,1)*np.clip(raw/.006,0,1)
        attack=np.where(target>self.smooth,.42,.11)
        self.smooth+=(target-self.smooth)*attack
        log=np.log1p(spec*100/self.window.sum()**2)
        flux=0. if self.previous is None else float(np.maximum(log-self.previous,0).sum())
        self.previous=log
        self.onset=max(self.onset*.72,min(1.,flux*4))
        beat=(t-self.beat_zero)*self.bpm/60
        i=math.floor(beat)
        active=t<len(pcm)/self.rate and rms>.0003
        values=self.smooth if active else np.zeros(4)
        return MusicalFrame(*map(float,values),float(self.onset if active else 0),beat-i,(beat%16)/16,i,i//4,bool(active))
