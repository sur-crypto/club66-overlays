"""Opt-in, recording-only integration of the Visual Booth with GStreamer.

Only synthetic creative layers in this stage. Audio is a read-only branch
of the selected post-gain programme bus. No audio is injected by this source.
"""
import io
import queue
import threading
import time
import numpy as np
from PIL import Image
from .vj_lab import Booth
from .vj_beat import LiveBeat

BOOTH_ID="visual:booth"
RATE=16000
BLOCK=320
FPS=30

def tap_description():
    # Separate bounded queue. The main AAC path never waits on the analysis consumer.
    return ("tee name=vj_audio "
            "vj_audio. ! queue max-size-buffers=8 max-size-bytes=0 max-size-time=0 leaky=downstream ! "
            "audioconvert ! audioresample ! audio/x-raw,format=F32LE,layout=interleaved,rate=16000,channels=1 ! "
            "appsink name=vj_pcm max-buffers=2 drop=true emit-signals=true sync=true async=false "
            "vj_audio. ! queue max-size-buffers=32 max-size-bytes=0 max-size-time=0 ! ")

class EngineBooth(Booth):
    def __init__(self, now=time.monotonic):
        super().__init__(now)
        self.tracker=LiveBeat()
        self.auto=False
        self.pending_auto=False
        self.clock_warning=None

    def tick(self):
        if self.pending and self.pending_auto and not self.tracker.status(self.now())["locked"]:
            self.pending=None
            self.clock_warning="Queued auto take cancelled: beat lock lost"
        super().tick()
        if not self.pending: self.pending_auto=False

    def command(self,d):
        with self.lock:
            op=d.get("op")
            if op=="auto_tempo":
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.auto=bool(d.get("on"));self.clock_warning=None
                return self.status()
            if op in ("tempo","tap","downbeat","nudge"):
                if self.pending: raise ValueError("cancel queued take before changing timing")
                self.auto=False
            if op=="take":
                q=int(d.get("beats",0))
                if self.auto and q:
                    if q!=1: raise ValueError("Auto estimates beat phase only; mark a manual downbeat for bars")
                    st=self.tracker.status(self.now())
                    if not st["locked"]: raise ValueError("No reliable live beat; choose instant or manual tempo")
                    self.clock.set_bpm(st["bpm"],self.now())
                    self.clock.epoch=st["anchor"]
                self.pending_auto=False
                self.clock_warning=None
                result=super().command(d)
                self.pending_auto=bool(self.auto and q and self.pending)
                return result
            return super().command(d)

    def status(self):
        with self.lock:
            st=super().status()
            live=self.tracker.status(self.now())
            st["live_beat"]=live;st["auto_tempo"]=self.auto
            st["clock_warning"]=self.clock_warning
            st["mode"]="ENGINE STAGING — local recording only"
            if self.auto:
                st["clock"]={"bpm":live["bpm"],"source":"live estimate" if live["locked"] else "unlocked",
                             "phase":live["phase"],"beat":None,"bar":None}
            return st

    def invalidate(self,reason,black=False):
        with self.lock:
            self.pending=None;self.pending_auto=False;self.clock_warning=reason
            self.tracker.reset()
            if black:
                self.fade=None;self.black=True

class Bridge:
    def __init__(self,source,programme):
        self.source=source;self.programme=programme
        self.booth=EngineBooth()
        self.pcm=queue.Queue(maxsize=8)
        self.stop_event=threading.Event()
        self.threads=[]
        self.render_ms=0.
        self.error=None
        self.generation=0
        self._bus=None
        self._generation_lock=threading.Lock()
        self._last_render=None
        self._sink=programme.pipeline.get_by_name("vj_pcm")
        if self._sink is None: raise RuntimeError("missing booth PCM tap")
        self._sink.connect("new-sample",self.sample)

    def reset_audio(self,bus):
        if bus==self._bus: return
        self._bus=bus
        with self._generation_lock: self.generation+=1
        self.booth.invalidate("Music source changed: reacquiring beat")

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
            data=b.extract_dup(0,n)
            try:self.pcm.put_nowait((self.generation,stamp,data))
            except queue.Full:pass
        except (ValueError,TypeError,OverflowError):pass
        return Gst.FlowReturn.OK

    def analyse(self):
        carry=np.empty(0,np.float32);start=None;gen=None
        while not self.stop_event.is_set():
            try:g,t,data=self.pcm.get(timeout=.1)
            except queue.Empty:continue
            if g!=self.generation:continue
            a=np.frombuffer(data,dtype="<f4")
            if gen!=g or start is None or abs(t-(start+len(carry)/RATE))>.045:
                carry=np.empty(0,np.float32);start=t;gen=g
                self.booth.tracker.reset()
            carry=np.concatenate((carry,a))
            while len(carry)>=BLOCK:
                with self._generation_lock:
                    if g==self.generation:self.booth.tracker.push(carry[:BLOCK],RATE,start)
                carry=carry[BLOCK:];start+=BLOCK/RATE

    def render(self):
        from gi.repository import Gst
        while not self.stop_event.is_set():
            t=time.monotonic()
            try:
                pipe=self.source.pipeline
                if pipe is not None and not self.source.stopped:
                    frame=self.booth.frame("programme")
                    app=pipe.get_by_name("src")
                    if app is not None and self.source.pipeline is pipe and not self.source.stopped:
                        app.emit("push-buffer",Gst.Buffer.new_wrapped(frame.tobytes()))
                        self._last_render=time.monotonic()
                self.error=None
            except Exception as e:
                self.error=type(e).__name__
                self.booth.invalidate("Render fault",black=True)
            self.render_ms=.95*self.render_ms+.05*(time.monotonic()-t)*1000
            self.stop_event.wait(max(0,1/FPS-(time.monotonic()-t)))

    def start(self):
        if self.threads:return
        for target in (self.analyse,self.render):
            th=threading.Thread(target=target,daemon=True,name="c66-vj-"+target.__name__)
            self.threads.append(th);th.start()

    def stop(self):
        self.stop_event.set()
        self.booth.invalidate("Engine stopped",black=True)
        for th in self.threads:th.join(timeout=1)

    def status(self):
        st=self.booth.status()
        st["render_ms"]=round(self.render_ms,2);st["render_error"]=self.error
        return st

    def jpeg(self,which):
        b=io.BytesIO()
        Image.fromarray(self.booth.frame(which)).save(b,format="JPEG",quality=82)
        return b.getvalue()
