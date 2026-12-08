"""Bounded causal low-band spectral-flux / transient beat estimate.
Confidence is repeatability, not a downbeat or phrase detector. Timestamp input
is the first sample\'s monotonic presentation time; no future samples are used.
"""
from collections import deque
import threading
import math
import numpy as np

class LiveBeat:
    def __init__(self):
        self.lock=threading.RLock()
        self.reset()

    def reset(self):
        with self.lock:
            self.onsets=deque(maxlen=16)
            self.floor=.001
            self.previous=0.
            self.last=None
            self.last_end=None
            self.period=None
            self.anchor=None
            self.confidence=0.
            self.rms=0.
            self.quiet_since=None
            self.rate=None
            self.window=np.empty(0,np.float32)
            self.spectrum=None
            self.flux_floor=.0001
            self.low_rms=0.
            self.low_mask=None
            self.taper=None

    def push(self,pcm,rate,timestamp):
        a=np.asarray(pcm,dtype=np.float32)
        if a.ndim!=1 or not a.size or not np.isfinite(a).all():
            return
        if not 8000<=rate<=96000 or len(a)>rate//10 or not math.isfinite(timestamp):
            return
        rms=float(np.sqrt(np.mean(a*a)))
        with self.lock:
            if self.last is not None and (timestamp<=self.last or abs(timestamp-self.last_end)>.016 or rate!=self.rate):
                self.reset()
            self.last=timestamp;self.last_end=timestamp+len(a)/rate;self.rate=rate
            self.rms=rms
            if rms<.0001:
                if self.quiet_since is None:self.quiet_since=timestamp
            else:self.quiet_since=None
            n=int(rate*.04)
            if self.taper is None:
                self.taper=np.hanning(n).astype(np.float32)
                self.low_mask=(np.fft.rfftfreq(n,1/rate)>=30)&(np.fft.rfftfreq(n,1/rate)<=180)
            self.window=np.concatenate((self.window,a))[-n:]
            prior=self.previous
            self.floor=.985*self.floor+.015*rms
            self.previous=rms
            # Trailing 40ms window, 10ms engine hop. Positive low-band spectral
            # difference detects kick transients over sustained midrange/bass.
            low_onset=False
            if len(self.window)==n:
                mag=(np.abs(np.fft.rfft(self.window*self.taper))/max(1.,float(self.taper.sum())))[self.low_mask]
                low=float(np.linalg.norm(mag))
                if self.spectrum is not None:
                    flux=float(np.linalg.norm(np.maximum(mag-self.spectrum,0)))
                    low_onset=(low>.008 and flux>max(.003,2.8*self.flux_floor,.15*self.low_rms))
                    self.flux_floor=.96*self.flux_floor+.04*flux
                self.spectrum=mag;self.low_rms=low
            transient=(rms>=.008 and rms>=max(self.floor*1.8,prior*1.65) and rms-prior>=.004)
            if not (low_onset or (transient and (self.low_rms>.004 or abs(float(np.mean(a)))>.005))):
                return
            if self.onsets and timestamp-self.onsets[-1]<.24:
                return
            self.onsets.append(timestamp)
            if len(self.onsets)<7:
                return
            d=np.diff(np.asarray(self.onsets)[-10:])
            p=float(np.median(d))
            if not .25<=p<=1.5:
                self.period=None;self.confidence=0.;return
            tolerance=max(.025,p*.09)
            support=float(np.mean(np.abs(d-p)<=tolerance))
            spread=float(np.median(np.abs(d-p)))
            self.confidence=support*max(0.,1-spread/tolerance)
            if self.confidence<.75:
                self.period=None;return
            # Regression over the consecutive inlier tail, avoiding octave guessing.
            tail=[timestamp]
            for old in list(self.onsets)[-2::-1]:
                if abs(tail[-1]-old-p)>tolerance: break
                tail.append(old)
            if len(tail)<4:
                self.period=None;return
            tail=np.asarray(tail[::-1]); x=np.arange(len(tail))
            period=float(np.dot(x-x.mean(),tail-tail.mean())/np.sum((x-x.mean())**2))
            if not .25<=period<=1.5:
                self.period=None;return
            self.period=period
            self.anchor=float(tail.mean()+period*(len(tail)-1-x.mean()))

    def status(self,now):
        with self.lock:
            age=now-self.anchor if self.anchor is not None else float("inf")
            confidence=self.confidence*max(0.,min(1.,2.5-age/self.period)) if self.period else 0.
            locked=(self.period is not None and self.anchor is not None and self.last is not None
                    and 0<=now-self.last<.35 and confidence>=.65
                    and (self.quiet_since is None or now-self.quiet_since<max(.6,1.25*self.period)))
            return {"locked":bool(locked),"bpm":round(60/self.period,2) if locked else None,
                    "phase":((now-self.anchor)/self.period)%1 if locked else None,
                    "confidence":round(confidence,3) if locked else 0.,
                    "period":self.period if locked else None,"anchor":self.anchor if locked else None,
                    "source":"live low-band onset estimate","downbeat_confirmed":False,"rms":self.rms}
