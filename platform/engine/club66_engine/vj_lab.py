"""Local-only Smart VJ lab. Synthetic sources, no programme or live engine control.

Run from platform/engine: python3 -m club66_engine.vj_lab
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import copy
import io
import json
import threading
import time
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
from .vj_compositor import MODES, Layer, composite, BeatClock, unit
from .signal import Field, PALETTES, W, H

SOURCES=("signal","grid","rings","grain")
EFFECTS=("none","monochrome","invert","blur","mirror","pixelate","fold","kaleidoscope")
KALEIDO_SEGMENTS=6
Y,X=np.mgrid[0:H,0:W].astype(np.float32)
X=X/W; Y=Y/H

def defaults():
    return [{"source":"signal","mode":"normal","opacity":1,"enabled":True,"key":"none","threshold":.35,"softness":.12,"effect":"none","speed":1},
            {"source":"grid","mode":"screen","opacity":.45,"enabled":True,"key":"none","threshold":.35,"softness":.12,"effect":"none","speed":1},
            {"source":"rings","mode":"difference","opacity":.25,"enabled":False,"key":"none","threshold":.35,"softness":.12,"effect":"none","speed":1}]

def validate_scene(raw, sources=SOURCES, effects=EFFECTS, fixed_clip_speed=False):
    if not isinstance(raw,list) or len(raw)!=3: raise ValueError("three layers required")
    out=[]
    for l in raw:
        if not isinstance(l,dict): raise ValueError("layer object required")
        if l.get("source") not in sources or l.get("mode") not in MODES or l.get("effect") not in effects or l.get("key") not in ("none","luma","green"):
            raise ValueError("invalid layer selection")
        out.append({"source":l["source"],"mode":l["mode"],"opacity":unit(l["opacity"]),
                    "enabled":bool(l["enabled"]),"key":l["key"],"effect":l["effect"],
                    "threshold":unit(l.get("threshold",.35)),"softness":unit(l.get("softness",.12)),
                    "speed":2*unit(float(l.get("speed",1))/2)})
        if fixed_clip_speed and out[-1]["source"].startswith("clip:") and out[-1]["speed"]!=1:
            raise ValueError("clips play at 1x in the GL booth")
    return out

def pattern(name,t,field):
    if name=="signal": return field.render(t,0.)
    if name=="grid":
        a=np.sin(X*42+t*.4)*np.cos(Y*35-t*.25)
        return np.stack([.42+.3*a,.48+.35*a,.52+.38*a],axis=-1)
    if name=="rings":
        r=np.hypot((X-.5)*1.78,Y-.5)
        a=.5+.5*np.cos(r*36-t*.55)
        return np.stack([a*.8,a*.48,a*.65],axis=-1)
    a=.5+.22*np.sin(X*125+Y*100+t*.17)+.12*np.cos(X*230-Y*170)
    return np.stack([a*.85,a*.9,a],axis=-1)

def _kaleido_index(h,w,seg=KALEIDO_SEGMENTS):
    """Pixel each output pixel samples (nearest): the GL booth's kaleidoscope (vj_glbooth.UV) at pixel centres."""
    v,u=(np.mgrid[0:h,0:w]+.5)/np.array([h,w])[:,None,None]
    aspect=w/h; px,py=(u-.5)*aspect,v-.5
    wedge=2*np.pi/seg; a=np.mod(np.arctan2(py,px),wedge); a=np.minimum(a,wedge-a)
    r=np.hypot(px,py); u2=r*np.cos(a)/aspect+.5; v2=r*np.sin(a)+.5
    u2=1-np.abs(1-np.mod(u2,2)); v2=1-np.abs(1-np.mod(v2,2))
    return (np.clip((v2*h).astype(int),0,h-1),np.clip((u2*w).astype(int),0,w-1))
_KALEIDO={}

def effect(frame,fx):
    if frame.dtype!=np.uint8: frame=np.rint(np.clip(frame,0,1)*255).astype(np.uint8)
    if fx=="fold":           # four-way mirror about the centre: the left half and top half, reflected
        h,w=frame.shape[:2]; left=frame[:,:w//2]; half=np.concatenate([left,left[:,::-1]],axis=1)
        top=half[:h//2]; return np.concatenate([top,top[::-1]],axis=0)
    if fx=="kaleidoscope":
        h,w=frame.shape[:2]
        if (h,w) not in _KALEIDO: _KALEIDO[(h,w)]=_kaleido_index(h,w)
        return frame[_KALEIDO[(h,w)]]
    im=Image.fromarray(frame)
    if fx=="monochrome": im=ImageEnhance.Color(im).enhance(0)
    elif fx=="invert": return 255-frame
    elif fx=="blur": im=im.filter(ImageFilter.GaussianBlur(3))
    elif fx=="mirror": return frame[:,::-1,:].copy()
    elif fx=="pixelate": im=im.resize((40,23),Image.Resampling.NEAREST).resize((W,H),Image.Resampling.NEAREST)
    return np.asarray(im)

class Booth:
    def __init__(self, now=time.monotonic, clips=None, live=None):
        self.now=now; self.lock=threading.RLock(); self.clock=BeatClock(now=now())
        self.started=now(); self.preview=defaults(); self.programme=copy.deepcopy(self.preview)
        self.pending=None; self.fade=None; self.scenes={}; self.field=Field("pacific_dusk")
        self.black=False; self.clips=clips; self.live=live      # live: vj_live.LiveLayers (engine only), or None
        self.sources=SOURCES+(() if clips is None else clips.names())+(() if live is None else live.names())
        self.effects=EFFECTS; self.fixed_clip_speed=False      # the GL booth narrows these (vj_glbooth)
    def tick(self):
        now=self.now()
        if self.fade and now>=self.fade[0]+self.fade[1]:
            self.fade=None
        if self.pending and now>=self.pending[0]:
            at,scene,duration=self.pending
            self.fade=(at,duration,copy.deepcopy(self.programme)) if duration and now<at+duration else None
            self.programme=scene; self.pending=None
    def command(self,d):
        with self.lock:
            self.tick(); op=d.get("op"); t=self.now()
            if op=="edit": self.preview=validate_scene(d["layers"],self.sources,self.effects,self.fixed_clip_speed)
            elif op=="take":
                if self.black: raise ValueError("reset black first")
                if self.fade: raise ValueError("transition in progress")
                at=self.clock.boundary(t,int(d.get("beats",0)))
                duration=float(d.get("fade",0))
                if not 0<=duration<=8: raise ValueError("fade must be 0–8 seconds")
                self.pending=(at,copy.deepcopy(self.preview),duration); self.tick()
            elif op=="cancel": self.pending=None
            elif op=="black": self.pending=None; self.fade=None; self.black=True
            elif op=="reset_black": self.black=False; self.pending=None
            elif op=="tempo":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.clock.set_bpm(d["bpm"],t)
            elif op=="tap":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.clock.tap(t)
            elif op=="downbeat":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.clock.reset(t)
            elif op=="nudge":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.clock.nudge(d["ms"])
            elif op=="save":
                name=str(d["name"]).strip()[:40]
                if not name: raise ValueError("scene name required")
                if name not in self.scenes and len(self.scenes)>=24: raise ValueError("scene limit")
                self.scenes[name]=copy.deepcopy(self.preview)
            elif op=="recall": self.preview=copy.deepcopy(self.scenes[d["name"]])
            else: raise ValueError("unknown command")
            return self.status()
    def status(self):
        with self.lock:
            self.tick()
            return {"mode":"LAB — local preview only","clock":self.clock.status(self.now()),
                    "preview":copy.deepcopy(self.preview),"programme":copy.deepcopy(self.programme),
                    "pending_s":round(max(0,self.pending[0]-self.now()),2) if self.pending else None,
                    "fade_s":round(max(0,self.fade[0]+self.fade[1]-self.now()),2) if self.fade else None,
                    "black":self.black,"scenes":list(self.scenes),"modes":MODES,"sources":self.sources,"effects":self.effects}
    def source_frame(self,name,t):
        if name.startswith("clip:"): return self.clips.frame(name,t)
        if name.startswith("live:"):            # black whenever it may not be mixed (checked on every frame)
            f=self.live.frame(name) if self.live is not None else None
            return f if f is not None else np.zeros((H,W,3),np.uint8)
        return pattern(name,t,self.field)
    def frame(self,which):
        # Snapshot only: the pure render may be expensive, and safety commands must
        # not wait for it. Field.render reads fixed arrays and returns a new frame.
        with self.lock:
            self.tick(); now=self.now(); t=now-self.started
            if which=="programme" and self.black: return np.zeros((H,W,3),np.uint8)
            scene=copy.deepcopy(self.preview if which=="preview" else self.programme)
            fade=copy.deepcopy(self.fade) if which=="programme" else None
        def render(layers):
            return composite([Layer(effect(self.source_frame(l["source"],t*l["speed"]),l["effect"]),
                                    l["mode"],l["opacity"],l["enabled"],key=l["key"],
                                    threshold=l["threshold"],softness=l["softness"]) for l in layers if l["enabled"]],(H,W))
        frame=render(scene)
        if fade:
            at,duration,previous=fade
            amount=unit((now-at)/duration)
            old=render(previous)
            frame=np.rint(old.astype(np.float32)*(1-amount)+frame.astype(np.float32)*amount).astype(np.uint8)
        return frame

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",type=int,default=8791)
    p.add_argument("--library",help="local approved visual library manifest")
    p.add_argument("--clip",action="append",default=[],help="approved asset ID; max three")
    p.add_argument("--destination",default="recording")
    a=p.parse_args()
    from .vj_media import ClipBank
    clips=ClipBank(a.library,a.clip,a.destination)
    booth=Booth(clips=clips); render_gate=threading.BoundedSemaphore(2)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send_data(self,body,mime,status=200):
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(body)
        def reply(self,d,status=200): self.send_data(json.dumps(d).encode(),"application/json",status)
        def trusted(self):
            return self.headers.get("Host") in (f"127.0.0.1:{a.port}",f"localhost:{a.port}")
        def do_GET(self):
            if not self.trusted(): return self.reply({"error":"local host required"},403)
            path=self.path.split("?")[0]
            if path=="/": return self.send_data(Path(__file__).with_name("vj_booth.html").read_bytes(),"text/html; charset=utf-8")
            if path=="/state": return self.reply(booth.status())
            if path in ("/preview.jpg","/programme.jpg"):
                if not render_gate.acquire(blocking=False): return self.reply({"error":"busy"},503)
                try:
                    b=io.BytesIO();Image.fromarray(booth.frame(path[1:-4])).save(b,format="JPEG",quality=82)
                    return self.send_data(b.getvalue(),"image/jpeg")
                finally: render_gate.release()
            self.reply({"error":"not found"},404)
        def do_POST(self):
            if not self.trusted() or self.headers.get("Origin") not in (f"http://127.0.0.1:{a.port}",f"http://localhost:{a.port}"):
                return self.reply({"error":"local origin required"},403)
            if self.path!="/command" or self.headers.get("Content-Type")!="application/json": return self.reply({"error":"bad request"},400)
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=12000: raise ValueError("body size")
                data=json.loads(self.rfile.read(n))
                return self.reply(booth.command(data))
            except (KeyError,ValueError,TypeError,AttributeError) as e: return self.reply({"error":str(e)},400)
    print(f"Smart VJ lab: http://127.0.0.1:{a.port} (no live output)")
    ThreadingHTTPServer(("127.0.0.1",a.port),Handler).serve_forever()

if __name__=="__main__": main()
