"""Optional private lab adapters using existing FFmpeg and optional librosa.

No network URLs, no programme writes, no server-side arbitrary media paths.
Only operator-specified local files or verified, approved library assets.
The caller is responsible for authorization to analyse the audio reference.
"""
from pathlib import Path
from datetime import datetime, timezone
import bisect
import json
import math
import subprocess
import numpy as np
from .visuals import Library, flash_policy
from .signal import W,H

FPS=15
MAX_SECONDS=20
MAX_CLIPS=3

class ClipBank:
    """Bounded lab cache: <=3 clips, <=20s each, RGB 320x180 at 15 fps.
    Not the production decoder; max raw cache ~156 MB.
    """
    def __init__(self, manifest=None, ids=(), destination="recording", strict=False):
        self.strict=strict
        self._pins={}
        self.credits={}
        self.credit_records={}
        self.frames={}
        self.labels={}
        self.library=None
        self.destination=destination
        if not ids: return
        if not manifest or len(ids)>MAX_CLIPS or len(set(ids))!=len(ids):
            raise ValueError("select up to three distinct approved asset IDs")
        manifest=Path(manifest).resolve()
        base=manifest.parent
        if strict:
            # Dedicated local staging manifest: only the explicitly selected IDs.
            # Reject unsafe paths BEFORE Library verifies (and reads) any files.
            # Recording, or (--smart-vj-broadcast, Director 16 Dec) a broadcast destination: every asset is still checked
            # for that destination's rights below, at load and while it plays.
            if destination not in ("recording","twitch","mixcloud") or manifest.stat().st_size>1024*1024:
                raise ValueError("staging manifest for recording or a broadcast destination required")
            self._manifest_pin=self._fingerprint(manifest)
            raw=json.loads(manifest.read_text())["assets"]
            if set(raw)!=set(ids):
                raise ValueError("staging manifest must contain only selected clip IDs")
            for aid,entry in raw.items():
                path=(base/entry["file"]).resolve()
                if not path.is_relative_to(base) or not path.is_file():
                    raise ValueError("asset outside local library")
                rights=entry.get("rights",{})
                if not {"live","recording","composite","modify"}<=set(rights.get("uses",[])):
                    raise ValueError(f"{aid}: explicit recording, modification and composite permissions required")
                if rights.get("credit_mode") not in ("metadata","not_required") or not rights.get("evidence"):
                    raise ValueError(f"{aid}: documented rights and metadata-compatible credit required")
                if not entry.get("credit") or entry.get("artists"):
                    raise ValueError(f"{aid}: credit and unrestricted artist eligibility required")
                self._pins["clip:"+aid]=self._fingerprint(path)
                self.credit_records["clip:"+aid]={"credit":entry["credit"],"evidence":rights["evidence"],
                    "sha256":entry.get("sha256"),"credit_mode":rights["credit_mode"]}
        self.library=Library(manifest,flash_policy())     # D-016: the engine's policy, never a default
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
            self.credits[key]=a.credit
            if strict and self._fingerprint(a.path)!=self._pins[key]:
                raise ValueError("staging clip changed during verification or decode")
        if strict and self._fingerprint(manifest)!=self._manifest_pin:
            raise ValueError("staging manifest changed during initialization")
    def names(self):
        return tuple(self.frames)
    def path(self,key):
        """Local file of a loaded clip (the GL booth decodes it itself, at the render size)."""
        if key not in self.frames: raise KeyError(key)
        return self.library.assets[key.removeprefix("clip:")].path
    @staticmethod
    def _fingerprint(path):
        st=path.stat()
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    def check(self,key):
        if not self.strict:return
        a=self.library.assets[key.removeprefix("clip:")]
        try:
            unchanged=(self._fingerprint(self.library.path)==self._manifest_pin and
                       self._fingerprint(a.path)==self._pins[key])
        except OSError:unchanged=False
        if not unchanged or a.eligibility(self.destination,datetime.now(timezone.utc)):
            raise RuntimeError("staging clip revoked, changed or expired; reload engine")
    def frame(self,key,t):
        self.check(key)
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
