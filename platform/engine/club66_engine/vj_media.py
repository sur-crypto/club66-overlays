"""Optional private lab adapters using existing FFmpeg and optional librosa.

No network URLs, no programme writes, no server-side arbitrary media paths.
Only operator-specified local files or verified, approved library assets.
The caller is responsible for authorization to analyse the audio reference.
"""
from pathlib import Path
from datetime import datetime, timezone
import bisect
import math
import subprocess
import numpy as np
from .visuals import Library
from .signal import W,H

FPS=15
MAX_SECONDS=20
MAX_CLIPS=3

class ClipBank:
    """Bounded lab cache: <=3 clips, <=20s each, RGB 320x180 at 15 fps.
    Not the production decoder; max raw cache ~156 MB.
    """
    def __init__(self, manifest=None, ids=(), destination="recording"):
        self.frames={}
        self.labels={}
        self.library=None
        self.destination=destination
        if not ids: return
        if not manifest or len(ids)>MAX_CLIPS or len(set(ids))!=len(ids):
            raise ValueError("select up to three distinct approved asset IDs")
        self.library=Library(Path(manifest).resolve())
        base=self.library.path.parent.resolve()
        for aid in ids:
            a=self.library.assets.get(aid)
            if not a or a.eligibility(destination,datetime.now(timezone.utc)):
                raise ValueError(f"{aid}: asset not eligible for requested destination")
            if not a.path.resolve().is_relative_to(base) or not a.path.is_file():
                raise ValueError("asset outside local library")
            if not 0<a.duration_s<=MAX_SECONDS:
                raise ValueError(f"{aid}: lab requires <=20-second loops")
            # Only a local, verified file; no network protocols, playlist ingestion or audio.
            cmd=["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
                 "-i",str(a.path),"-map","0:v:0","-an","-sn","-dn",
                 "-vf",f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,format=rgb24",
                 "-frames:v",str(FPS*MAX_SECONDS),"-f","rawvideo","pipe:1"]
            r=subprocess.run(cmd,capture_output=True,check=True,timeout=90)
            stride=W*H*3
            if not r.stdout or len(r.stdout)%stride or len(r.stdout)>stride*FPS*MAX_SECONDS:
                raise ValueError("invalid decoded frame count")
            key="clip:"+aid
            self.frames[key]=np.frombuffer(r.stdout,dtype=np.uint8).reshape(-1,H,W,3)
            self.labels[key]=a.title
    def names(self):
        return tuple(self.frames)
    def frame(self,key,t):
        frames=self.frames[key]
        return frames[int(max(0,t)*FPS)%len(frames)]

def analyse_audio(path, max_seconds=180):
    """Offline beat-map estimate from an authorized local reference file.

    librosa is optional (pip environment only), never imported by the engine.
    Restrict to a bounded excerpt; the report is NOT a confirmed downbeat grid.
    """
    import librosa
    path=Path(path).resolve()
    if not path.is_file() or not 5<=max_seconds<=180:
        raise ValueError("local audio file and 5–180 s excerpt required")
    sr=22050
    r=subprocess.run(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
                      "-i",str(path),"-map","0:a:0","-vn","-t",str(max_seconds),
                      "-ac","1","-ar",str(sr),"-f","f32le","pipe:1"],
                      capture_output=True,check=True,timeout=120)
    y=np.frombuffer(r.stdout,dtype="<f4")
    if not len(y) or not np.isfinite(y).all(): raise ValueError("invalid audio")
    if float(np.sqrt(np.mean(y*y)))<.0001: return {"bpm":None,"beats":[],"duration_s":len(y)/sr,"source":"offline librosa estimate; silence"}
    tempo,beats=librosa.beat.beat_track(y=y,sr=sr,hop_length=256,units="time",trim=False)
    bpm=float(np.asarray(tempo).reshape(-1)[0])
    stamps=[round(float(t),5) for t in beats if 0<=t<len(y)/sr]
    if not math.isfinite(bpm) or bpm<40 or bpm>240 or len(stamps)<4:
        bpm=None; stamps=[]
    return {"bpm":bpm,"beats":stamps,"duration_s":len(y)/sr,
            "source":"offline librosa estimate; downbeat unconfirmed"}

def next_detected_beat(beatmap,position):
    """Return next estimated beat in media time, never extrapolate past excerpt."""
    a=beatmap.get("beats",[])
    i=bisect.bisect_right(a,position)
    return a[i] if i<len(a) else None

if __name__=="__main__":
    import argparse,json
    p=argparse.ArgumentParser(description="Estimate beats from authorized local audio reference")
    p.add_argument("audio");p.add_argument("--seconds",type=int,default=180)
    a=p.parse_args()
    print(json.dumps(analyse_audio(a.audio,a.seconds),indent=2))
