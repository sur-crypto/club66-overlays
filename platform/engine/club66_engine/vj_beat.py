"""Causal onset/tempo/phase estimate on bounded mono PCM blocks.
Confidence is a repeatability heuristic, not a downbeat or phrase detector.
All timestamps use a caller-supplied monotonic presentation clock.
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
            self.period=None
            self.anchor=None
            self.confidence=0.
            self.rms=0.

    def push(self,pcm,rate,timestamp):
        a=np.asarray(pcm,dtype=np.float32)
        if a.ndim!=1 or not a.size or not np.isfinite(a).all():
            return
        if not 8000<=rate<=96000 or len(a)>rate//10 or not math.isfinite(timestamp):
            return
        rms=float(np.sqrt(np.mean(a*a)))
        with self.lock:
            if self.last is not None and (timestamp<=self.last or timestamp-self.last>.2):
                self.reset()
            self.last=timestamp
            self.rms=rms
            prior=self.previous
            self.floor=.985*self.floor+.015*rms
            self.previous=rms
            if rms<.008 or rms<max(self.floor*1.8,prior*1.65) or rms-prior<.004:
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
            locked=(self.period is not None and self.anchor is not None
                    and self.last is not None and 0<=now-self.last<.35
                    and now-self.anchor<max(1.5,3*self.period))
            return {"locked":bool(locked),"bpm":round(60/self.period,2) if locked else None,
                    "phase":((now-self.anchor)/self.period)%1 if locked else None,
                    "confidence":round(self.confidence,3) if locked else 0.,
                    "period":self.period if locked else None,"anchor":self.anchor if locked else None,
                    "source":"live onset estimate","downbeat_confirmed":False,"rms":self.rms}
