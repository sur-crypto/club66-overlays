"""Original continuous native-lab audiovisual study using a synthetic fixture.
No artist recordings, no automatic beat detection, no off-host dependencies.
Render offline; this is creative evidence, not 1080p acceptance.
"""
from pathlib import Path
import json, math, hashlib, subprocess, wave
import numpy as np
from renderer import Scene
from lab002 import Lab002
from music_analysis import AudioAnalyzer

RATE=48000
FPS=30
SECONDS=32
BPM=120
W,H=960,540
SCORE=(
    ("GLYPH","GRID",.50,.28,12,.22),
    ("SIGNAL","FIELD",.64,.34,12,.30),
    ("GLYPH","VECTOR",.60,.33,12,.30),
    ("SIGNAL","ECHO",.65,.38,12,.52),
)

def fixture():
    # Original, deterministic instrumental test signal, not a PXCLB track.
    t=np.arange(RATE*SECONDS,dtype=np.float64)/RATE
    b=t*BPM/60
    beat=b%1
    kick=.43*np.sin(2*np.pi*(52*t+6*(1-np.exp(-beat*17))/17))*np.exp(-beat*12)
    bass=.20*np.sin(2*np.pi*55*t)*np.exp(-((b+.5)%1)*4)
    mid=.11*(np.sin(2*np.pi*220*t)+.4*np.sin(2*np.pi*330*t))*np.exp(-((b+.25)%1)*3)
    rng=np.random.default_rng(66)
    hat=.045*rng.uniform(-1,1,len(t))*np.exp(-(b*2%1)*22)
    accent=.06*np.sin(2*np.pi*1800*t)*np.exp(-((b+.5)%1)*15)
    # Each 16-beat phrase has its own density.
    section=np.minimum(3,(b//16).astype(int))
    mono=kick+bass*np.choose(section,[.35,.8,1.,.7])+mid*np.choose(section,[.25,.7,1.,.55])+hat+accent
    fade=np.minimum(1,np.minimum(t/.5,(SECONDS-t)/.75))
    return np.clip(mono*fade,-.98,.98).astype(np.float32)[:,None]

def main():
    out=Path("evidence-musicality");out.mkdir(exist_ok=True)
    pcm=fixture()
    wav=out/"synthetic-fixture.wav"
    with wave.open(str(wav),"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE)
        f.writeframes(np.rint(pcm[:,0]*32767).astype("<i2").tobytes())
    video=out/"club66-musicality-study.mp4"
    cmd=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",
         "-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","pipe:0",
         "-i",str(wav),"-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",
         "-c:a","aac","-b:a","128k","-shortest","-movflags","+faststart",str(video)]
    analyzer=AudioAnalyzer(RATE,BPM)
    scenes=[Scene(f,p,intensity=s,speed=v,density=d,feedback=g) for f,p,s,v,d,g in SCORE]
    renderers=[Lab002(W,H) for _ in scenes]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(SECONDS*FPS):
            t=i/FPS
            m=analyzer.analyze(pcm,i)
            part=min(3,int(t//8))
            local=t-part*8
            picture=renderers[part].render(scenes[part],local,m.render_features())
            # Two-renderer crossfade during phrase transitions; do not change scenes every frame.
            if part and local<1.2:
                prev=renderers[part-1].render(scenes[part-1],local+8,m.render_features())
                a=local/1.2
                picture=np.rint(prev.astype(np.float32)*(1-a)+picture.astype(np.float32)*a).astype(np.uint8)
            if t<.6 or SECONDS-t<.8:
                picture=np.rint(picture.astype(np.float32)*min(1,t/.6,(SECONDS-t)/.8)).astype(np.uint8)
            proc.stdin.write(picture.tobytes())
        proc.stdin.close()
        if proc.wait()!=0: raise RuntimeError("ffmpeg failed")
    finally:
        if proc.poll() is None: proc.kill();proc.wait()
    manifest={"status":"synthetic musicality study only; not flash certified; not acceptance",
              "duration_s":SECONDS,"resolution":[W,H],"fps":FPS,"bpm":BPM,"beat_zero":0,
              "score":[{"start_s":i*8,"family":s.family,"preset":s.preset} for i,s in enumerate(scenes)],
              "audio":"original deterministic synthetic fixture, no artist music",
              "limitations":"native renderer uses primarily low/mid bands; no claim of full multichannel mapping",
              "revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
              "sha256":hashlib.sha256(video.read_bytes()).hexdigest()}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print("MUSICALITY_STUDY_OK",manifest,flush=True)
if __name__=="__main__":main()
