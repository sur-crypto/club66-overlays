"""Opt-in, recording-only integration of the Visual Booth with GStreamer.

Only synthetic creative layers in this stage. Audio is a read-only branch
of the selected post-gain programme bus. No audio is injected by this source.
"""
import io
import copy
import logging
import os
from pathlib import Path
import math
import json
import uuid
from collections import OrderedDict
import queue
import random
import threading
import time
import numpy as np
from PIL import Image
from .vj_lab import Booth, validate_scene
from .vj_compositor import rgb
from .vj_beat import LiveBeat
from .vj_flash import FlashGate, flash_policy

log=logging.getLogger("club66.vj")

BOOTH_ID="visual:booth"
RATE=16000
BLOCK=160
FPS=30

def tap_description():
    # Separate bounded queue. The main AAC path never waits on the analysis consumer.
    return ("tee name=vj_audio "
            "vj_audio. ! queue max-size-buffers=8 max-size-bytes=0 max-size-time=0 leaky=downstream ! "
            "audioconvert ! audioresample ! audio/x-raw,format=F32LE,layout=interleaved,rate=16000,channels=1 ! "
            "appsink name=vj_pcm max-buffers=2 drop=true emit-signals=true sync=true async=false "
            "vj_audio. ! queue max-size-buffers=32 max-size-bytes=0 max-size-time=0 ! ")

def _has_live(scene):
    return any(l.get("enabled") and l.get("source","").startswith("live:") for l in scene)

# Smart VJ: automatic looks use a restrained palette (no automatic invert/pixelate, no harsh blends).
SMART_MODES=("normal","screen","add","lighten","overlay","multiply")
SMART_EFFECTS=("none","none","none","mirror","monochrome")

def smart_phrase(energy):
    """Energy of the music -> (phrase in beats, transition in bars). Loud: an 8-bar phrase, cut on the downbeat.
    Middle: 16 bars, a one-bar dissolve. Quiet: 32 bars, a four-bar dissolve (capped at 8 s)."""
    if energy>=.6: return 32,0
    if energy>=.3: return 64,1
    return 128,4

class EngineBooth(Booth):
    def __init__(self, now=time.monotonic, clips=None, live=None):
        super().__init__(now,clips=clips,live=live)
        self.tracker=LiveBeat()
        self.auto=False
        self.pending_auto=False
        self.clock_warning=None
        self.grid=None          # GridClock of the set on air, when its mix has an analysed beat grid
        self.pending_grid=None
        self.smart=False        # Smart VJ: automatic looks on phrase boundaries (explicit on; a manual take pauses it)
        self.smart_info=None
        self.smart_recent=[]
        self.smart_count=0

    def set_grid(self,clock):
        with self.lock:
            if self.pending and self.pending_grid is not None and self.pending_grid is not clock:
                self.pending=None
                self.clock_warning="Queued take cancelled: the music changed"
            self.grid=clock;self.pending_grid=None if self.pending is None else self.pending_grid

    def tick(self):
        if self.pending and self.pending_auto and not self.tracker.status(self.now())["locked"]:
            self.pending=None
            self.clock_warning="Queued auto take cancelled: beat lock lost"
        if self.pending and self.pending_grid is not None and not self.pending_grid.status(self.now())["locked"]:
            self.pending=None
            self.clock_warning="Queued take cancelled: the set stopped playing"
        if self.pending and self.live is not None:
            # A guest's picture in a queued take that may no longer be mixed: cancelled with the reason, not landed
            # black without a word (desktop review, 26 Dec).
            for l in self.pending[1]:
                if l["enabled"] and l["opacity"]>0 and l["source"].startswith("live:"):
                    why=self.live.problem(l["source"])
                    if why:
                        self.pending=None
                        self.clock_warning=f"Queued take cancelled: {self.live.label(l['source'])}: {why}"
                        break
        super().tick()
        if not self.pending: self.pending_auto=False;self.pending_grid=None
        if self.smart and not self.black and self.pending is None and self.fade is None:
            self._smart_plan()

    def _looks(self):
        """Saved scenes when there are at least two; otherwise variations generated from the programme."""
        # Saved scenes that mix a guest's live picture are never Smart VJ's to take: only the operator's, by hand.
        saved=[(n,sc) for n,sc in sorted(self.scenes.items()) if not _has_live(sc)]
        if len(saved)>=2:
            return [(n,copy.deepcopy(sc)) for n,sc in saved]
        rng=random.Random(66+self.smart_count)
        # Automatic looks never pick a guest's live picture: mixing one is the operator's choice, made in a take.
        src=[x for x in self.sources if not x.startswith("live:")]
        out=[]
        for k in range(6):
            base=copy.deepcopy(self.programme)
            a,b=rng.sample(src,2) if len(src)>1 else (src[0],src[0])
            base[0].update(source=a,mode="normal",opacity=1.0,enabled=True,key="none",effect=rng.choice(SMART_EFFECTS))
            base[1].update(source=b,mode=rng.choice(SMART_MODES[1:]),opacity=round(rng.uniform(.3,.6),2),enabled=True,
                           key="none",effect="none")
            base[2].update(enabled=False)
            out.append((f"generated {k+1}",base))
        return out

    def _smart_plan(self):
        now=self.now()
        if self.grid is not None:
            energy=self.grid.energy(now)
            if energy is None: return                        # the set is not playing: nothing is planned
            q,fade_bars=smart_phrase(energy)
            at=self.grid.boundary(now,q)
            if at is None: return                            # the set ends first
            bpm=self.grid.status(now).get("bpm") or 120
            fade=min(8.0,fade_bars*4*60/bpm)
            why=f"{q//4}-bar phrase, energy {energy:.2f}"
        else:
            at,fade,why=now+32,4.0,"no beat grid: every 32 s, 4 s dissolve"
        current=json.dumps(self.programme,sort_keys=True)
        looks=[(n,sc) for n,sc in self._looks() if json.dumps(sc,sort_keys=True)!=current]
        fresh=[x for x in looks if x[0] not in self.smart_recent] or looks
        if not fresh: return
        name,scene=fresh[self.smart_count%len(fresh)]
        if _has_live(scene): return                         # never an automatic take of a guest's picture
        self.smart_count+=1
        self.smart_recent=(self.smart_recent+[name])[-3:]
        self.pending=(at,scene,fade);self.pending_grid=self.grid;self.pending_auto=False
        self.smart_info={"next":name,"in_s":round(at-now,2),"why":why,"fade_s":round(fade,2)}

    def command(self,d):
        with self.lock:
            op=d.get("op")
            if op=="smart":
                if type(d.get("on")) is not bool: raise ValueError("smart requires boolean on")
                if d["on"] and self.black: raise ValueError("reset black first")
                self.smart=d["on"]
                if not self.smart and self.smart_info is not None:
                    self.pending=None;self.pending_grid=None
                self.smart_info=None
                self.tick()
                return self.status()
            if op=="auto_tempo":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                if type(d.get("on")) is not bool: raise ValueError("auto_tempo requires boolean on")
                self.auto=d["on"];self.clock_warning=None
                return self.status()
            if op in ("tempo","tap","downbeat","nudge"):
                if self.grid is not None:
                    raise ValueError("Following the set's analysed beat grid; manual tempo is for music without one")
                if self.pending: raise ValueError("cancel queued take before changing timing")
                result=super().command(d)
                self.auto=False
                return self.status()
            if op=="take" and self.smart:
                # A manual take takes over from Smart VJ; returning to automatic looks is explicit.
                self.smart=False;self.smart_info=None;self.pending=None;self.pending_grid=None
            if op=="take":
                # Validate everything before touching a previous pending take or its clock.
                q=d.get("beats",0)
                if isinstance(q,bool) or not isinstance(q,(int,float)) or q not in (0,1,4,8,16,32,64,128):
                    raise ValueError("invalid quantization")
                duration=float(d.get("fade",0))
                if not math.isfinite(duration) or not 0<=duration<=8:
                    raise ValueError("fade must be 0–8 seconds")
                if self.black: raise ValueError("reset black first")
                # A guest's live picture only with their permission, connected, fresh, not killed (vj_live, PB-3).
                for l in self.preview:
                    if l["enabled"] and l["opacity"]>0 and l["source"].startswith("live:"):
                        why=self.live.problem(l["source"]) if self.live is not None else "no live inputs on this booth"
                        if why: raise ValueError(f"{self.live.label(l['source']) if self.live else l['source']}: {why}")
                now=self.now()
                if self.fade and now<self.fade[0]+self.fade[1]:
                    raise ValueError("transition in progress")
                grid=self.grid if q else None
                auto=bool(self.auto and q) and grid is None
                if grid is not None:
                    at=grid.boundary(now,q)
                    if at is None: raise ValueError("The set on air ends before that boundary, or is not playing")
                elif auto:
                    if q!=1: raise ValueError("Auto estimates beat phase only; mark a manual downbeat for bars")
                    st=self.tracker.status(now)
                    if not st["locked"]: raise ValueError("No reliable live beat; choose instant or manual tempo")
                    period=st["period"]; anchor=st["anchor"]
                    at=anchor+(math.floor((now-anchor)/period)+1)*period
                else:
                    at=self.clock.boundary(now,q)
                snapshot=copy.deepcopy(self.preview)
                self.pending=(at,snapshot,duration)
                self.pending_auto=auto
                self.pending_grid=grid
                self.clock_warning=None
                self.tick()
                return self.status()
            return super().command(d)

    def _live_keys(self):
        """Live layers in the committed composite now that are drawn (mixable)."""
        if self.live is None or self.black: return []
        scenes=[self.programme]+([self.fade[2]] if self.fade else [])
        keys=dict.fromkeys(l["source"] for sc in scenes for l in sc
                           if l["enabled"] and l["opacity"]>0 and l["source"].startswith("live:"))
        return [k for k in keys if self.live.problem(k) is None]

    def live_on_air(self):
        """Who is in the composite now, by name or input (for the booth's status and the log)."""
        return [self.live.credit(k) or self.live.label(k) for k in self._live_keys()]

    def live_credits(self):
        """Named guests in the composite now, for the on-air credit (an unnamed input is never credited by its port)."""
        return [n for n in (self.live.credit(k) for k in self._live_keys()) if n]

    def status(self):
        with self.lock:
            st=super().status()
            live=self.tracker.status(self.now())
            st["live_beat"]=live;st["auto_tempo"]=self.auto
            st["clock_warning"]=self.clock_warning
            st["mode"]="ENGINE STAGING — local recording only"
            if self.clips is not None:
                def credits(scenes):
                    return list(dict.fromkeys(self.clips.credits[l["source"]] for scene in scenes for l in scene
                                if l["enabled"] and l["opacity"]>0 and l["source"] in self.clips.credits))
                st["preview_credits"]=credits([self.preview])
                st["programme_credits"]=credits([self.programme]+([self.fade[2]] if self.fade else [])) if not self.black else []
                st["clip_credits"]=dict(self.clips.credits)
            else:
                st["preview_credits"]=[];st["programme_credits"]=[];st["clip_credits"]={}
            # Live layers (PB-3): who each one is, and why it cannot be mixed now (None: it can). The guests whose
            # pictures are in the composite are credited, as the clips are.
            if self.live is not None:
                st["live_layers"]={k:{"label":self.live.label(k),"problem":self.live.problem(k)} for k in self.live.names()}
                st["live_programme"]=self.live_on_air()
            else:
                st["live_layers"]={};st["live_programme"]=[]
            st["grid"]=self.grid is not None
            st["smart"]={"on":self.smart,**(self.smart_info or {})}
            if self.grid is not None:
                st["clock"]=self.grid.status(self.now())
            elif self.auto:
                st["clock"]={"bpm":live["bpm"],"source":"live estimate" if live["locked"] else "unlocked",
                             "phase":live["phase"],"beat":None,"bar":None}
            return st

    def invalidate(self,reason,black=False):
        with self.lock:
            self.pending=None;self.pending_auto=False;self.pending_grid=None;self.clock_warning=reason
            self.smart_info=None
            if black: self.smart=False        # after a kill, stop, fault or flash trip, automatic looks stay off
            self.tracker.reset()
            if black:
                self.fade=None;self.black=True

class Bridge:
    def __init__(self,source,programme,clips=None,grid_for=None,gl=None,scenes_path=None,live=None):
        self.source=source;self.programme=programme
        self.gl=gl                  # vj_glbooth.GLRenderer: the programme picture is rendered in GL (staging, opt-in)
        self.grid_for=grid_for      # bus -> GridClock or None (analysed grid of a prerecorded set)
        self.flash=FlashGate(fps=FPS,policy=flash_policy())   # every composite frame is measured before it is sent; "block" withholds, "warn" counts
        self.on_reset=None              # set by the engine: an operator's explicit Reset black also clears its alert
        self.live=live              # vj_live.LiveLayers: guests' live pictures as layers (PB-3), or None
        self.booth=EngineBooth(clips=clips,live=live)
        self.on_live_change=None    # set by the engine: (names now in the composite, names before) for its log and archive
        self._live_on_air=[]
        self.live_note=None
        self.pcm=queue.Queue(maxsize=8)
        self.stop_event=threading.Event()
        self.threads=[]
        self.render_ms=0.
        self.error=None
        self._fault_lock=threading.RLock()
        self._fault_generation=0
        self._revision=0
        self._session=uuid.uuid4().hex
        self._requests=OrderedDict()
        self._jpeg_gate=threading.BoundedSemaphore(1)
        self._thumb_gate=threading.BoundedSemaphore(1)   # source thumbnails: their own gate, never ahead of the previews
        self.generation=0
        self._bus=None
        self._accept_after=float('inf')
        self._generation_lock=threading.Lock()
        self._last_render=None
        self._sink=programme.pipeline.get_by_name("vj_pcm")
        if self._sink is None: raise RuntimeError("missing booth PCM tap")
        self._sink.connect("new-sample",self.sample)
        self._flash_lock=threading.Lock()
        if gl is not None:
            from .vj_glbooth import GL_EFFECTS
            self.booth.effects=GL_EFFECTS;self.booth.fixed_clip_speed=True
            # Live layers are drawn by the standard booth only: the GL booth's three slots are its clips (stated in
            # the booth's status, never silently black).
            self.booth.sources=tuple(x for x in self.booth.sources if not x.startswith("live:"))
            if self.live is not None:
                self.live_note="Live inputs are mixed by the standard booth only, not the GL booth"
            self.live=self.booth.live=None
            for layers in (self.booth.preview,self.booth.programme):
                for l in layers:
                    if l["effect"] not in GL_EFFECTS:l["effect"]="none"
            gl.program.field=self.booth.field
            source.after_start=self._gl_attach
        # The scene library (dec18 open items: a persistent scene library), loaded once the booth's sources and effects
        # are final (the GL booth narrows them above).
        self.scenes_path=Path(scenes_path) if scenes_path else None
        self.scenes_unavailable={}      # name -> {"layers", "reason"}: kept on disk, never offered
        self.scenes_error=None
        self._load_scenes()

    def reset_audio(self,bus,phase="switched"):
        """Called at the actual audio selector transition, not the requested bus.
        Reject buffered outgoing PCM and suppress lock throughout the short fade.
        """
        with self.booth.lock:
            with self._generation_lock:
                self._bus=bus
                self.generation+=1
                self._accept_after=(float("inf") if phase=="starting"
                                    else time.monotonic()+.25)
                self.booth.invalidate("Music source changed: reacquiring beat")
            self.booth.set_grid(self.grid_for(bus) if self.grid_for and phase=="switched" else None)
            with self._fault_lock: self._revision+=1

    def capture_generation(self,stamp):
        # Never wait for analysis on the GStreamer streaming thread.
        if not self._generation_lock.acquire(blocking=False): return None
        try:
            return self.generation if stamp>=self._accept_after else None
        finally:
            self._generation_lock.release()

    def sample(self,sink):
        from gi.repository import Gst
        s=sink.emit("pull-sample")
        if s is None:return Gst.FlowReturn.OK
        b=s.get_buffer();n=b.get_size()
        if not 0<n<=RATE*4 or n%4:return Gst.FlowReturn.OK
        try:
            # Relate buffer running time to monotonic clock, not HTTP arrival time.
            clock=self.programme.pipeline.get_clock()
            rt=s.get_segment().to_running_time(Gst.Format.TIME,b.pts)
            if clock is None or rt==Gst.CLOCK_TIME_NONE: return Gst.FlowReturn.OK
            running=(clock.get_time()-self.programme.pipeline.get_base_time())/Gst.SECOND
            stamp=time.monotonic()+rt/Gst.SECOND-running
            generation=self.capture_generation(stamp)
            if generation is None:return Gst.FlowReturn.OK
            data=b.extract_dup(0,n)
            try:self.pcm.put_nowait((generation,stamp,data))
            except queue.Full:pass
        except (ValueError,TypeError,OverflowError):pass
        return Gst.FlowReturn.OK

    def analyse(self):
        carry=np.empty(0,np.float32);start=None;gen=None
        while not self.stop_event.is_set():
            try:g,t,data=self.pcm.get(timeout=.1)
            except queue.Empty:continue
            a=np.frombuffer(data,dtype="<f4")
            with self._generation_lock:
                if g!=self.generation or t<self._accept_after:continue
                # A missed hop is not contiguous PCM. Preserve timestamps and reset
                # conservatively rather than stitching unrelated blocks together.
                if gen!=g or start is None or abs(t-(start+len(carry)/RATE))>.015:
                    carry=np.empty(0,np.float32);start=t;gen=g
                    self.booth.tracker.reset()
                carry=np.concatenate((carry,a))
            while len(carry)>=BLOCK:
                with self._generation_lock:
                    if g!=self.generation:break
                    self.booth.tracker.push(carry[:BLOCK],RATE,start)
                carry=carry[BLOCK:];start+=BLOCK/RATE

    def latch_fault(self,reason):
        # Fault state is independent of the potentially stalled render/scene lock.
        with self._fault_lock:
            if self.error is None:
                self.error=reason
                self._fault_generation+=1
                self._revision+=1

    def _load_scenes(self):
        """Saved scenes, kept across restarts in the engine's state directory (vj-scenes.json). A scene whose source
        or effect this booth does not offer now (a clip removed, the GL booth's narrower effects) stays on disk and is
        listed as unavailable, with why; it is never offered. A file that cannot be read is set aside, not lost."""
        p=self.scenes_path
        if p is None or not p.exists():return
        try:
            raw=json.loads(p.read_text())["scenes"]
            if not isinstance(raw,dict):raise ValueError("scenes is not an object")
        except (OSError,ValueError,KeyError,TypeError) as e:
            bad=p.with_name(p.name+".unreadable-"+time.strftime("%Y%m%d-%H%M%S"))
            try:os.replace(p,bad)
            except OSError:pass
            self.scenes_error=f"The saved scenes could not be read ({str(e)[:80]}); the file was set aside as {bad.name}."
            log.warning("VJ scenes: %s",self.scenes_error)
            return
        for name,layers in list(raw.items())[:48]:
            name=str(name).strip()[:40]
            if not name:continue
            try:
                if len(self.booth.scenes)>=24:raise ValueError("scene limit")
                self.booth.scenes[name]=validate_scene(layers,self.booth.sources,self.booth.effects,self.booth.fixed_clip_speed)
            except (ValueError,TypeError,KeyError,AttributeError) as e:
                self.scenes_unavailable[name]={"layers":layers,"reason":str(e)[:120]}

    def _save_scenes(self):
        """Written whole to a temporary file, then put in place: a crash mid-write never leaves half a library."""
        p=self.scenes_path
        if p is None:return
        body={"version":1,"saved_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
              "scenes":{**{n:v["layers"] for n,v in self.scenes_unavailable.items()},**self.booth.scenes}}
        tmp=p.with_name(p.name+".tmp")
        try:
            with open(tmp,"w") as f:
                json.dump(body,f,indent=1);f.flush();os.fsync(f.fileno())
            os.replace(tmp,p);self.scenes_error=None
        except OSError as e:
            self.scenes_error=f"Scenes are kept for this session only: the library could not be written ({str(e)[:80]})."
            log.warning("VJ scenes: %s",self.scenes_error)

    def command(self,d):
        op=d.get("op")
        if op in ("save","recall","delete"):
            with self.booth.lock:
                name=str(d.get("name","")).strip()[:40]
                if op=="delete":
                    if name in self.booth.scenes:del self.booth.scenes[name]
                    elif name in self.scenes_unavailable:del self.scenes_unavailable[name]
                    else:raise ValueError("no such scene")
                    self._save_scenes()
                    return self.booth.status()
                if op=="recall" and name not in self.booth.scenes:
                    u=self.scenes_unavailable.get(name)
                    raise ValueError(f"{name} cannot be shown now: {u['reason']}" if u else "no such scene")
                result=self.booth.command({**d,"name":name})
                if op=="save":
                    self.scenes_unavailable.pop(name,None);self._save_scenes()
                return result
        if d.get("op")=="reset_black":
            # Reset is explicit; never clear a fault automatically on a black frame.
            with self.booth.lock:
                self.booth.pending=None;self.booth.pending_auto=False;self.booth.fade=None
                result=self.booth.command(d)
                with self._fault_lock:
                    self.error=None
                    self._fault_generation+=1
                    self._last_render=None
                with self._flash_lock: self.flash.reset()
                if self.on_reset: self.on_reset()
                return result
        if d.get("op")=="black":
            self.invalidate("Operator black")
            return self.status()
        if self.error and d.get("op")=="take":
            raise ValueError("render fault latched; reset black first")
        return self.booth.command(d)

    def invalidate(self,reason):
        # Do not let an in-flight render push a frame after a kill/stop latch.
        with self.booth.lock:
            with self._fault_lock:
                self._fault_generation+=1
                self._revision+=1
                self.booth.invalidate(reason,black=True)

    def render_once(self,Gst):
        with self._fault_lock:
            if self.error or self.stop_event.is_set(): return
            generation=self._fault_generation
        try:
            # Rendering outside the source lifecycle lock: stop cannot wait on NumPy.
            with self.source.pipeline_lock:
                pipe=self.source.pipeline
                if pipe is None or self.source.stopped: return
            frame=self.booth.frame("programme")
            with self._flash_lock: unsafe=self.flash.check(frame)
            if unsafe:
                raise RuntimeError("Flash gate: "+unsafe+"; frame withheld")
            with self.source.pipeline_lock:
                with self._fault_lock:
                    if (self.error or self.stop_event.is_set() or generation!=self._fault_generation
                            or self.source.pipeline is not pipe or self.source.stopped): return
                    app=pipe.get_by_name("src")
                    if app is None: raise RuntimeError("missing appsrc")
                    flow=app.emit("push-buffer",Gst.Buffer.new_wrapped(frame.tobytes()))
                    if flow!=Gst.FlowReturn.OK:
                        raise RuntimeError("appsrc flow: "+str(flow))
                    self._last_render=time.monotonic()
        except Exception as e:
            self.latch_fault(type(e).__name__+": "+str(e)[:100])
            self.booth.invalidate("Render fault",black=True)

    # -- GL renderer (vj_glbooth): the shader follows the booth's scene; every frame is checked before it is sent
    def _gl_attach(self,pipeline):
        from gi.repository import Gst
        self.gl.program.attach(pipeline)
        vtap=pipeline.get_by_name("vtap")
        if vtap is None: raise RuntimeError("missing vtap")
        vtap.get_static_pad("sink").add_probe(Gst.PadProbeType.BUFFER,self._gl_frame)

    def _gl_frame(self,pad,info):
        """Streaming thread. Withhold every frame while a fault is latched; otherwise the frame passes the flash gate
        first. Never takes the booth's scene lock: the sync thread turns a latched fault into booth black."""
        from gi.repository import Gst
        with self._fault_lock:
            if self.error or self.stop_event.is_set(): return Gst.PadProbeReturn.DROP
        buf=info.get_buffer();w,h=self.gl.width,self.gl.height
        ok,m=buf.map(Gst.MapFlags.READ)
        if not ok:
            self.latch_fault("GL frame could not be read");return Gst.PadProbeReturn.DROP
        try:
            a=np.frombuffer(m.data,np.uint8)
            if a.size!=w*h*4:
                self.latch_fault("GL frame size");return Gst.PadProbeReturn.DROP
            with self._flash_lock: unsafe=self.flash.check(a.reshape(h,w,4))
        finally:
            buf.unmap(m)
        if unsafe:
            self.latch_fault("Flash gate: "+unsafe+"; frame withheld");return Gst.PadProbeReturn.DROP
        now=time.monotonic()
        with self._fault_lock:
            if self.error: return Gst.PadProbeReturn.DROP
            self._last_render=now
        self.gl.counted(now)
        return Gst.PadProbeReturn.OK

    def gl_sync(self):
        """Render thread, 30 times a second: hand the booth's programme (and dissolve) to the shader."""
        try:
            with self.booth.lock:
                self.booth.tick();now=self.booth.now();t=now-self.booth.started
                with self._fault_lock: err=self.error
                if err and not self.booth.black: self.booth.invalidate("Render fault",black=True)
                black=self.booth.black or bool(err)
                a=copy.deepcopy(self.booth.programme);b=None;x=0.
                if self.booth.fade and not black:
                    at,duration,previous=self.booth.fade
                    b,a,x=a,copy.deepcopy(previous),max(0.,min(1.,(now-at)/duration))
            if not black and self.booth.clips is not None:
                for key in {l["source"] for l in a+(b or []) if l["enabled"] and l["source"].startswith("clip:")}:
                    self.booth.clips.check(key)          # revoked, changed or expired: fault, as in the CPU path
            self.gl.program.update(a,b,x,0. if black else 1.,t)
            if self.gl.program.error: raise RuntimeError(self.gl.program.error)
        except Exception as e:
            self.latch_fault(type(e).__name__+": "+str(e)[:100])
            self.booth.invalidate("Render fault",black=True)

    def unhealthy(self,now):
        # Called by supervisor, never acquire the render/scene lock here.
        with self._fault_lock:
            return bool(self.error or (self._last_render is not None and now-self._last_render>1.0))

    def ready(self,now):
        with self._fault_lock:
            return bool(not self.error and self._last_render is not None and now-self._last_render<=1.0
                        and self.source.last_video and now-self.source.last_video<=1.0)

    def _note_live(self):
        """Who is in the booth's mix, on every pass of the loop (also while the booth is killed or a fault is latched,
        when nobody is): each change is handed to the engine to log and archive."""
        with self._fault_lock: faulted=bool(self.error)
        with self.booth.lock:
            on_air=[] if (faulted or self.source.stopped) else self.booth.live_on_air()
        if on_air!=self._live_on_air:
            before,self._live_on_air=self._live_on_air,on_air
            if self.on_live_change: self.on_live_change(on_air,before)

    def render(self):
        from gi.repository import Gst
        while not self.stop_event.is_set():
            t=time.monotonic()
            self._note_live()
            if self.gl is None: self.render_once(Gst)
            else: self.gl_sync()
            self.render_ms=.95*self.render_ms+.05*(time.monotonic()-t)*1000
            self.stop_event.wait(max(0,1/FPS-(time.monotonic()-t)))

    def start(self):
        if self.threads:return
        for h in (self.gl.helpers if self.gl else ()): h.start()
        if self.live is not None:
            from gi.repository import Gst
            self.live.start(Gst)
        for target in (self.analyse,self.render):
            th=threading.Thread(target=target,daemon=True,name="c66-vj-"+target.__name__)
            self.threads.append(th);th.start()

    def stop(self):
        self.stop_event.set()
        self.invalidate("Engine stopped")
        for th in self.threads:th.join(timeout=1)
        for h in (self.gl.helpers if self.gl else ()): h.stop()
        if self.live is not None:
            from gi.repository import Gst
            self.live.stop(Gst)

    def execute(self,d,allowed=lambda op:None):
        """Authenticated handler holds Worker.lock. Compare-and-swap + bounded replay
        memory. The session prevents commands queued before engine restart from taking.
        Black is a safety action and may use an old revision of the current session.
        Replays return current truth; they never apply the operation twice.
        """
        with self.booth.lock, self._fault_lock:
            before=self._revision
            def result(code,reason="",duplicate=False):
                return code,{"accepted":code==200,"duplicate":duplicate,"error":reason,
                             "state":self.status(),"revision_before":before,
                             "revision_after":self._revision}
            rid=d.get("request_id")
            op=d.get("op")
            if not isinstance(rid,str) or not 1<=len(rid)<=96 or not all(c.isascii() and (c.isalnum() or c in "-_") for c in rid):
                return result(400,"valid request_id required")
            if d.get("session")!=self._session:
                return result(409,"booth session changed; refresh")
            rev=d.get("expected_revision")
            if type(rev) is not int or rev<0:
                return result(400,"expected_revision required")
            try:
                signature=json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False)
            except (TypeError,ValueError):
                return result(400,"invalid command values")
            if rid in self._requests:
                old_signature,code,reason=self._requests[rid]
                if old_signature!=signature:return result(409,"request_id reused with different command")
                return result(code,reason,True)
            reason=allowed(op)
            code=400 if reason else 200
            if not reason and rev!=self._revision and op!="black":
                code,reason=409,"booth changed in another session; refresh and retry"
            if code==200:
                try:
                    self.command(d)
                except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
                    code,reason=400,str(e)[:180]
                else:
                    self._revision+=1
            self._requests[rid]=(signature,code,reason or "")
            if len(self._requests)>256:self._requests.popitem(last=False)
            return result(code,reason or "")

    def status(self):
        with self.booth.lock,self._fault_lock:
            st=self.booth.status()
            st["render_ms"]=round(self.render_ms,2);st["render_error"]=self.error
            with self._flash_lock: st["flash_gate"]=self.flash.status()
            st["renderer"]=(self.gl.status(time.monotonic()) if self.gl else {"kind":"cpu","size":[320,180]})
            st["black"]=bool(st["black"] or self.error)
            st["session"]=self._session;st["revision"]=self._revision
            st["scenes_unavailable"]=[{"name":n,"reason":v["reason"]} for n,v in sorted(self.scenes_unavailable.items())]
            st["scenes_kept"]=self.scenes_path is not None;st["scenes_error"]=self.scenes_error
            st["live_note"]=self.live_note
            st["ready"]=self.ready(time.monotonic()) if hasattr(self.source,"last_video") else False
            return st

    def source_jpeg(self,name):
        """A small still of one booth source (what a layer would show), for choosing by sight (design pass, 20 Dec).
        Read-only: the booth's own source_frame, so clip rights apply as in a render. Only names the booth offers;
        never queued behind another render; none in GL mode (its sources are shaders)."""
        if self.gl is not None or name not in self.booth.sources: return None
        if not self._thumb_gate.acquire(blocking=False): return None
        try:
            try:
                frame=self.booth.source_frame(name,self.booth.now()-self.booth.started)
                frame=(rgb(frame)[...,:3]*255+.5).astype(np.uint8)   # generators give 0–1 floats, clips 8-bit: as the compositor reads them
            except (RuntimeError,KeyError,ValueError,TypeError):return None
            img=Image.fromarray(frame);img.thumbnail((192,108))
            b=io.BytesIO();img.save(b,format="JPEG",quality=78)
            return b.getvalue()
        finally:
            self._thumb_gate.release()

    def jpeg(self,which):
        # Never queue HTTP render work behind another render or the real-time renderer.
        if self.gl is not None and which=="programme":
            # The GL programme picture is the booth source's own thumbnail (what actually left the shader).
            with self._fault_lock: err=self.error
            return None if err else self.source.thumb
        if not self._jpeg_gate.acquire(blocking=False): return None
        try:
            try:frame=self.booth.frame(which)
            except RuntimeError:return None  # revoked preview never renders; programme thread latches its own fault
            b=io.BytesIO()
            Image.fromarray(frame).save(b,format="JPEG",quality=82)
            return b.getvalue()
        finally:
            self._jpeg_gate.release()
