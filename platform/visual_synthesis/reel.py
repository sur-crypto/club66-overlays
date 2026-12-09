"""Offline, synthetic-feature creative evidence only; never connected to playout."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import numpy as np
from renderer import Renderer, Scene, Features, PILOT_FAMILIES, PRESETS

FPS=30
WIDTH,HEIGHT=1920,1080
SECONDS=5

def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    out=Path("evidence")
    out.mkdir(exist_ok=True)
    reel=out/"club66-signal-glyph-lab.mp4"
    cmd=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",
         "-f","rawvideo","-pixel_format","rgb24","-video_size",f"{WIDTH}x{HEIGHT}",
         "-framerate",str(FPS),"-i","pipe:0","-an","-c:v","libx264",
         "-preset","veryfast","-crf","19","-pix_fmt","yuv420p","-movflags","+faststart",str(reel)]
    segments=[]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for family in ("SIGNAL","GLYPH"):
            assert family in PILOT_FAMILIES
            for name in PRESETS[family]:
                r=Renderer(WIDTH,HEIGHT)
                scene=Scene(family,name,density=18,feedback=.55)
                index=len(segments)
                segments.append({"family":family,"preset":name,"start_s":index*SECONDS,"duration_s":SECONDS,"seed":scene.seed,"cell_pixels":scene.density,"feedback":scene.feedback})
                for i in range(SECONDS*FPS):
                    t=i/FPS
                    # Synthetic, deterministic slow-changing feature values, not measured DJ audio.
                    f=Features(.45+.25*math.sin(t*2),.4+.2*math.cos(t*1.7),.3,.5,True)
                    frame=r.render(scene,t,f)
                    # Gentle 0.7 s dips to black between segments. Preview is NOT flash-cleared.
                    a=min(1,t/.7,(SECONDS-1/FPS-t)/.7)
                    if a<1:
                        frame=np.rint(frame.astype(np.float32)*max(0,a)).astype(np.uint8)
                    proc.stdin.write(frame.tobytes())
                print("Encoded input:",family,name,flush=True)
        proc.stdin.close()
        if proc.wait()!=0:
            raise RuntimeError("ffmpeg encode failed")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-show_streams","-show_format","-of","json",str(reel)]))
    v=probe["streams"][0]
    assert (v["width"],v["height"],v["r_frame_rate"],int(v["nb_read_frames"]))==(WIDTH,HEIGHT,"30/1",SECONDS*FPS*6)
    assert len(probe["streams"])==1 and v["codec_type"]=="video"
    manifest={"classification":"LAB ONLY; NOT FLASH CERTIFIED; NOT ON AIR",
              "source_revision":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
              "features":"synthetic; silent reel; no actual music or artist feed",
              "deferred_families":sorted(set(PRESETS)-PILOT_FAMILIES),
              "segments":segments,"frames":int(v["nb_read_frames"]),"sha256":digest(reel),"ffprobe":probe}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print("REEL_OK",reel,manifest["frames"],manifest["sha256"],flush=True)
if __name__=="__main__":
    main()
