"""Deterministic beat tests and real recording-only engine smoke test."""
import json, hashlib, math, os, threading, socket, uuid, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error, wave
from pathlib import Path
import numpy as np
from club66_engine.vj_beat import LiveBeat
from club66_engine.vj_bridge import EngineBooth, Bridge

def pulses(tracker,bpm=120,seconds=10):
    rate=16000;dt=.02;period=60/bpm
    for i in range(int(seconds/dt)):
        t=i*dt
        distance=abs(t-round(t/period)*period)
        tracker.push(np.full(320,.4 if distance<.009 else .001,np.float32),rate,t)
    return (int(seconds/dt)-1)*dt

class LiveTests(unittest.TestCase):
    def test_120_lock_phase(self):
        tr=LiveBeat();now=pulses(tr)
        s=tr.status(now);self.assertTrue(s["locked"],s)
        self.assertAlmostEqual(s["bpm"],120,delta=1)
        self.assertLess(min(s["phase"],1-s["phase"]),.06)
    def test_silence_stale_and_discontinuity(self):
        tr=LiveBeat();now=pulses(tr)
        self.assertFalse(tr.status(now+1)["locked"])
        tr.push(np.zeros(320),16000,now+2)
        self.assertFalse(tr.status(now+2)["locked"])
    def test_constant_tone_never_locks(self):
        tr=LiveBeat()
        for i in range(500):tr.push(np.ones(320)*.1,16000,i*.02)
        self.assertFalse(tr.status(9.98)["locked"])
    def test_compressed_mix_tempo_phase(self):
        # Generated kick, sustained bass/mid tones, eighth-note hats and soft clipping.
        # Not a real-music corpus; only a deterministic stress fixture.
        rate=16000
        for bpm in (100,120,126,135):
            with self.subTest(bpm=bpm):
                period=60/bpm;t=np.arange(rate*16)/rate;p=t%period;h=t%(period/2)
                y=.12*np.sin(2*np.pi*330*t)+.08*np.sin(2*np.pi*110*t)
                y+=.5*np.sin(2*np.pi*(75*p-15*p*p))*np.exp(-p*18)
                y+=.08*np.sin(2*np.pi*5500*t)*np.exp(-h*80)
                y=np.tanh(y*5)*.38
                tr=LiveBeat();bpms=[];errors=[];samples=0
                for i in range(0,len(y),160):
                    now=i/rate;tr.push(y[i:i+160],rate,now);st=tr.status(now)
                    if now<=6:continue
                    samples+=1
                    if st["locked"]:
                        bpms.append(st["bpm"])
                        errors.append(abs(st["anchor"]-round(st["anchor"]/period)*period)*1000)
                self.assertGreater(len(bpms)/samples,.9)
                self.assertAlmostEqual(float(np.median(bpms)),bpm,delta=1)
                self.assertLess(float(np.percentile(errors,95)),50)
                print("MIX_FIXTURE",json.dumps({"bpm":bpm,"locked_fraction":len(bpms)/samples,
                      "median_bpm":float(np.median(bpms)),"p95_anchor_error_ms":float(np.percentile(errors,95))}),flush=True)
    def test_lock_decay_and_missing_hop(self):
        tr=LiveBeat();now=pulses(tr)
        self.assertTrue(tr.status(now)["locked"])
        for i in range(1,101):tr.push(np.zeros(320),16000,now+i*.02)
        self.assertFalse(tr.status(now+2)["locked"])
        tr=LiveBeat();now=pulses(tr)
        tr.push(np.ones(160)*.1,16000,now+.08)
        self.assertFalse(tr.status(now+.08)["locked"])
    def test_auto_grid_fails_closed(self):
        t=[0.];b=EngineBooth(lambda:t[0]);b.command({"op":"auto_tempo","on":True})
        with self.assertRaises(ValueError): b.command({"op":"take","beats":1})
        t[0]=pulses(b.tracker)
        b.command({"op":"take","beats":1})
        self.assertIsNotNone(b.pending)
        b.tracker.reset();b.tick();self.assertIsNone(b.pending)
        with self.assertRaises(ValueError): b.command({"op":"take","beats":4})
    def test_rejected_take_preserves_auto_queue(self):
        t=[0.];b=EngineBooth(lambda:t[0]);b.command({"op":"auto_tempo","on":True})
        t[0]=pulses(b.tracker);b.command({"op":"take","beats":1})
        pending=b.pending;clock=(b.clock.bpm,b.clock.epoch)
        with self.assertRaises(ValueError):b.command({"op":"take","beats":1,"fade":99})
        self.assertIs(b.pending,pending);self.assertTrue(b.pending_auto)
        self.assertEqual((b.clock.bpm,b.clock.epoch),clock)
        b.tracker.reset();b.tick();self.assertIsNone(b.pending)

    def test_invalid_quantization_preserves_queue(self):
        t=[0.];b=EngineBooth(lambda:t[0]);b.command({"op":"take","beats":4})
        pending=b.pending
        for q in (True,1.5,3,"1"):
            with self.assertRaises(ValueError):b.command({"op":"take","beats":q})
            self.assertIs(b.pending,pending)

    def test_manual_fallback(self):
        b=EngineBooth(lambda:0.);b.command({"op":"auto_tempo","on":True});b.command({"op":"tempo","bpm":126})
        self.assertFalse(b.auto);self.assertEqual(b.clock.bpm,126)

class FakeGst:
    class FlowReturn:
        OK=0
    class Buffer:
        @staticmethod
        def new_wrapped(data):return data

class FakePipe:
    def __init__(self):self.pushes=0;self.flow=0
    def get_by_name(self,name):return self
    def connect(self,*args):pass
    def emit(self,*args):self.pushes+=1;return self.flow

class FakeSource:
    def __init__(self):
        self.pipeline_lock=threading.RLock();self.pipeline=FakePipe();self.stopped=False

class FaultTests(unittest.TestCase):
    def bridge(self):
        source=FakeSource()
        programme=type("Programme",(),{"pipeline":FakePipe()})()
        return Bridge(source,programme)
    def test_exception_latches_until_explicit_reset(self):
        b=self.bridge();frame=b.booth.frame
        def broken(which):raise RuntimeError("fixture renderer")
        b.booth.frame=broken;b.render_once(FakeGst)
        self.assertTrue(b.error);self.assertTrue(b.booth.black)
        b.booth.frame=frame;b.render_once(FakeGst)
        self.assertEqual(b.source.pipeline.pushes,0);self.assertTrue(b.unhealthy(time.monotonic()))
        b.command({"op":"reset_black"});b.render_once(FakeGst)
        self.assertIsNone(b.error);self.assertEqual(b.source.pipeline.pushes,1)
    def test_non_ok_flow_and_stale_heartbeat(self):
        b=self.bridge();b.source.pipeline.flow=-1;b.render_once(FakeGst)
        self.assertTrue(b.error);self.assertIsNone(b._last_render)
        b.command({"op":"reset_black"});b.source.pipeline.flow=0;b.render_once(FakeGst)
        self.assertTrue(b.unhealthy(b._last_render+1.1))
    def test_teardown_during_render_drops_frame(self):
        b=self.bridge();pipe=b.source.pipeline;frame=b.booth.frame
        def teardown(which):
            with b.source.pipeline_lock:b.source.pipeline=None;b.source.stopped=True
            return frame(which)
        b.booth.frame=teardown;b.render_once(FakeGst)
        self.assertEqual(pipe.pushes,0)
    def test_pcm_generation_cutover(self):
        b=self.bridge()
        b.reset_audio("file:old","switched")
        old=b.capture_generation(time.monotonic()+1)
        self.assertIsNotNone(old)
        b.reset_audio("file:new","starting")
        self.assertIsNone(b.capture_generation(time.monotonic()+1))
        b.reset_audio("file:new","switched")
        self.assertIsNone(b.capture_generation(time.monotonic()))
        new=b.capture_generation(time.monotonic()+1)
        self.assertNotEqual(old,new)
        self.assertFalse(b.booth.tracker.status(time.monotonic())["locked"])
    def test_preview_cap(self):
        b=self.bridge()
        self.assertTrue(b._jpeg_gate.acquire(blocking=False))
        try:self.assertIsNone(b.jpeg("preview"))
        finally:b._jpeg_gate.release()
        self.assertTrue(b.jpeg("preview").startswith(bytes([255,216])))


class SceneLibraryTests(unittest.TestCase):
    """The scene library is kept across restarts (dec18 open items), written whole, and never offers a scene the booth
    cannot show now; an unreadable file is set aside, not lost."""
    def bridge(self,path):
        return Bridge(FakeSource(),type("Programme",(),{"pipeline":FakePipe()})(),scenes_path=path)
    def run_op(self,b,op,**extra):
        s=b.status()
        return b.execute({"op":op,"session":s["session"],"expected_revision":s["revision"],"request_id":uuid.uuid4().hex,**extra})
    def test_kept_across_restart_recall_and_delete(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"vj-scenes.json";b=self.bridge(p)
            self.assertTrue(b.status()["scenes_kept"])
            layers=b.status()["preview"];layers[0]["opacity"]=.4
            self.assertEqual(self.run_op(b,"edit",layers=layers)[0],200)
            self.assertEqual(self.run_op(b,"save",name="  Dusk  ")[0],200)
            self.assertEqual(json.loads(p.read_text())["scenes"]["Dusk"][0]["opacity"],.4)
            self.assertFalse(list(Path(d).glob("*.tmp")))
            b2=self.bridge(p)                                   # the engine restarted
            self.assertEqual(b2.status()["scenes"],["Dusk"])
            self.assertEqual(self.run_op(b2,"recall",name="Dusk")[0],200)
            self.assertEqual(b2.status()["preview"][0]["opacity"],.4)
            self.assertEqual(self.run_op(b2,"delete",name="Dusk")[0],200)
            self.assertEqual(self.bridge(p).status()["scenes"],[])
            code,res=self.run_op(b2,"delete",name="Dusk")
            self.assertEqual((code,res["error"]),(400,"no such scene"))
    def test_a_scene_the_booth_cannot_show_is_kept_not_offered(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"vj-scenes.json";b=self.bridge(p)
            good=b.status()["preview"];gone=json.loads(json.dumps(good));gone[1]["source"]="clip:removed-clip"
            p.write_text(json.dumps({"version":1,"scenes":{"Good":good,"Gone":gone}}))
            b=self.bridge(p);st=b.status()
            self.assertEqual(st["scenes"],["Good"])
            self.assertEqual([u["name"] for u in st["scenes_unavailable"]],["Gone"])
            code,res=self.run_op(b,"recall",name="Gone")
            self.assertEqual(code,400);self.assertIn("cannot be shown now",res["error"])
            self.assertEqual(self.run_op(b,"save",name="Other")[0],200)       # saving keeps the unavailable one on disk
            self.assertEqual(sorted(json.loads(p.read_text())["scenes"]),["Gone","Good","Other"])
    def test_unreadable_library_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"vj-scenes.json";p.write_text("{not json")
            b=self.bridge(p);st=b.status()
            self.assertEqual(st["scenes"],[]);self.assertIn("set aside",st["scenes_error"])
            self.assertEqual(len(list(Path(d).glob("vj-scenes.json.unreadable-*"))),1)
            self.assertEqual(self.run_op(b,"save",name="Fresh")[0],200)
            self.assertIsNone(b.status()["scenes_error"])
    def test_no_state_directory_is_this_session_only(self):
        b=self.bridge(None)
        self.assertFalse(b.status()["scenes_kept"])
        self.assertEqual(self.run_op(b,"save",name="A")[0],200)
        self.assertEqual(b.status()["scenes"],["A"])


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.b=Bridge(FakeSource(),type("Programme",(),{"pipeline":FakePipe()})())
    def request(self,op,**extra):
        s=self.b.status()
        return {"op":op,"session":s["session"],"expected_revision":s["revision"],"request_id":uuid.uuid4().hex,**extra}
    def test_replay_and_stale_tab(self):
        a=self.request("save",name="A");b=self.request("save",name="B")
        code,first=self.b.execute(a)
        self.assertEqual(code,200)
        rev=first["revision_after"]
        self.assertEqual(self.b.execute(b)[0],409)
        code,replay=self.b.execute(a)
        self.assertEqual(code,200);self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["revision_after"],rev)
        self.assertEqual(self.b.execute({**a,"name":"tampered"})[0],409)
        self.assertEqual(self.b.status()["scenes"],["A"])
    def test_session_and_safety_revision(self):
        stale=self.request("take")
        black=self.request("black")
        self.b.invalidate("killed")
        self.assertEqual(self.b.execute(stale)[0],409)
        self.assertEqual(self.b.execute(black)[0],200)
        self.assertTrue(self.b.status()["black"])
        self.assertEqual(self.b.execute(self.request("reset_black"),lambda op:"safety latch")[0],400)
        self.assertEqual(self.b.execute(self.request("reset_black",session="old"))[0],409)
        self.assertTrue(self.b.status()["black"])
    def test_refused_replay_does_not_mutate(self):
        bad=self.request("take",fade=99)
        before=self.b.status()["revision"]
        code,result=self.b.execute(bad)
        self.assertEqual(code,400);self.assertEqual(result["revision_after"],before)
        code,result=self.b.execute(bad)
        self.assertEqual(code,400);self.assertTrue(result["duplicate"])
    def test_bounded_cache(self):
        for _ in range(260):
            self.assertEqual(self.b.execute(self.request("cancel"))[0],200)
        self.assertEqual(len(self.b._requests),256)

def engine_smoke():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);wav=root/"pulse.wav";wav2=root/"pulse126.wav";output=root/"recording.flv";log=root/"engine.log"
        sr=48000;y=np.zeros(sr*32,np.float32)
        click=.48*np.sin(2*np.pi*90*np.arange(3840)/sr)*np.exp(-np.arange(3840)/1000)
        for p in range(0,len(y)-len(click),sr//2):y[p:p+len(click)]=click
        with wave.open(str(wav),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((y*32767).astype("<i2").tobytes())
        y2=np.zeros(sr*24,np.float32)
        for p in range(0,len(y2)-len(click),round(sr*60/126)):y2[p:p+len(click)]=click
        with wave.open(str(wav2),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((y2*32767).astype("<i2").tobytes())
        clip=root/"fixture.mp4";manifest=root/"staging-clips.json"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","testsrc2=size=160x90:rate=15",
                        "-t","2","-c:v","mpeg4",str(clip)],check=True,timeout=20)
        asset={"file":clip.name,"sha256":hashlib.sha256(clip.read_bytes()).hexdigest(),
               "title":"Generated geometry fixture","credit":"CLUB66 test fixture","duration_s":2,
               "approved":True,"photosensitive_safe":True,"rights":{"uses":["live","recording","composite","modify"],
               "destinations":["recording"],"expires":"2099-12-31T00:00:00Z",
               "credit_mode":"metadata","evidence":"generated test fixture, no external rights"}}
        manifest.write_text(json.dumps({"assets":{"fixture":asset}}))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        token="fixture-token";url=f"http://127.0.0.1:{port}"
        env={**os.environ,"CLUB66_OPERATOR_TOKEN":token,"CLUB66_FLASH_POLICY":"block"}   # this run proves the blocking path; warn: vj_flash_check, vj_output_flash_check
        for key in ("CLUB66_OUTPUT_2","CLUB66_OUTPUT_3","CLUB66_PORTAL_URL","CLUB66_DESTINATION_ID","CLUB66_ARCHIVE_DIR","CLUB66_VISUALS"):env.pop(key,None)
        cmd=[sys.executable,"-m","club66_engine.playout","--smart-vj","--smart-vj-library",str(manifest),"--smart-vj-clip","fixture","--output",str(output),"--assets","","--state-dir","","--file",f"pulse={wav}","--file",f"pulse126={wav2}","--port",str(port),"--preset","ultrafast","--video-kbps","1500","--delay-seconds","0"]
        gl=os.environ.get("C66_VJ_GL")     # e.g. 640x360: the same test with the GL renderer (vj_glbooth)
        if gl:cmd+=["--smart-vj-gl",gl]
        def get(path="/state"):
            with urllib.request.urlopen(url+path,timeout=4) as r:return json.load(r)
        def post(path,body,auth=True):
            if path=="/vj/command" and "request_id" not in body:
                st=get()["smart_vj"];body={**body,"request_id":uuid.uuid4().hex,"session":st["session"],"expected_revision":st["revision"]}
            headers={"Content-Type":"application/json"}
            if auth:headers["Authorization"]="Bearer "+token
            req=urllib.request.Request(url+path,data=json.dumps(body).encode(),headers=headers)
            try:
                with urllib.request.urlopen(req,timeout=5) as r:return r.status,json.load(r)
            except urllib.error.HTTPError as e:return e.code,json.load(e)
        def await_state(pred,secs=20):
            end=time.monotonic()+secs;last=None
            while time.monotonic()<end:
                if proc.poll() is not None:raise AssertionError("engine exited")
                try:
                    last=get()
                    if pred(last):return last
                except (OSError,ValueError):pass
                time.sleep(.25)
            vj={k:(last or {}).get("smart_vj",{}).get(k) for k in ("ready","black","render_error","renderer","programme_credits","clock_warning")} if last and last.get("smart_vj") else None
            raise AssertionError("state condition timed out: "+str(vj)+" "+str(last)[:1600])
        with log.open("w") as fh:
            proc=subprocess.Popen(cmd,env=env,stdout=fh,stderr=subprocess.STDOUT)
            try:
                initial=await_state(lambda s:s["programme"]["frames"]>20 and s["smart_vj"] is not None)
                assert post("/vj/command",{"op":"auto_tempo","on":True},False)[0]==401
                assert post("/command",{"op":"select_video","source":"visual:booth"},False)[0]==409
                assert post("/command",{"op":"select_audio","source":"file:pulse"})[0]==200
                assert post("/command",{"op":"select_video","source":"visual:booth"})[0]==200
                locked=await_state(lambda s:s["smart_vj"]["live_beat"]["locked"],22)
                beat=locked["smart_vj"]["live_beat"]
                print("LIVE_PCM_LOCK",json.dumps(beat),flush=True)
                assert abs(beat["bpm"]-120)<5,beat
                assert locked["engine"]["audio_bus"]=="file:pulse" and locked["engine"]["video_bus"]=="visual:booth"
                assert post("/vj/command",{"op":"auto_tempo","on":True})[0]==200
                layers=locked["smart_vj"]["preview"];layers[0]["source"]="rings"
                before=get()["smart_vj"]
                edit={"op":"edit","layers":layers,"request_id":uuid.uuid4().hex,"session":before["session"],"expected_revision":before["revision"]}
                code,ack=post("/vj/command",edit);assert code==200 and ack["accepted"]
                code,replay=post("/vj/command",edit);assert code==200 and replay["duplicate"]
                code,stale=post("/vj/command",{**edit,"request_id":uuid.uuid4().hex});assert code==409 and not stale["accepted"]
                assert stale["revision_after"]==ack["revision_after"]
                print("REVISION_REPLAY_CONFLICT_PASS",flush=True)
                assert post("/vj/command",{"op":"take","beats":1,"fade":.5})[0]==200
                after=await_state(lambda s:s["smart_vj"]["programme"][0]["source"]=="rings" and s["smart_vj"]["fade_s"] is None,5)
                assert after["engine"]["audio_bus"]=="file:pulse"
                assert after["programme"]["frames"]>initial["programme"]["frames"]
                if gl:
                    r=await_state(lambda s:s["smart_vj"]["renderer"]["fps"]>=25 and all(
                        a is not None and a<1 for a in s["smart_vj"]["renderer"]["clips"].values()),10)["smart_vj"]["renderer"]
                    assert r["kind"]=="gl" and r["size"]==[int(v) for v in gl.split("x")] and r["shader_error"] is None,r
                    print("GL_RENDERER",json.dumps(r),flush=True)
                    # A strobe made of instant takes (dark <-> bright, about 8 a second) must trip the flash gate on
                    # the GL frames: the frame is withheld, the fault latches and the engine leaves the booth.
                    st=get()["smart_vj"];rev=st["revision"]
                    dark=[{**l,"enabled":False} for l in st["preview"]]
                    bright=[{**dark[0],"source":"grid","enabled":True,"opacity":1,"mode":"normal","effect":"none","key":"none"}]+dark[1:]
                    refused=None
                    for i in range(24):
                        for body in ({"op":"edit","layers":bright if i%2 else dark},{"op":"take","beats":0,"fade":0}):
                            code,res=post("/vj/command",{**body,"request_id":uuid.uuid4().hex,"session":st["session"],"expected_revision":rev})
                            rev=res["revision_after"]
                            if code!=200:refused=res["error"];break
                        if refused:break
                        time.sleep(.06)
                    tripped=await_state(lambda s:"Flash gate" in (s["smart_vj"]["render_error"] or "") and
                        s["engine"]["video_bus"]!="visual:booth" and s["smart_vj"]["black"],5)
                    assert tripped["engine"]["audio_bus"]=="file:pulse"
                    # The engine's own output gate may also trip a moment later: the booth passed up to 3 flashes,
                    # and the cut to safe picture is one more change in the finished programme. Let it land first.
                    time.sleep(3)
                    out=get()["smart_vj"]["output_flash"]["trips_recent"]
                    print("GL_FLASH_GATE_TRIP",json.dumps({"error":tripped["smart_vj"]["render_error"],"refused_take":refused,
                          "video":tripped["engine"]["video_bus"],"output_gate_also":[t["reason"] for t in out]}),flush=True)
                assert post("/command",{"op":"kill_source","source":"visual:booth"})[0]==200
                killed=await_state(lambda s:s["smart_vj"]["black"] and s["engine"]["video_bus"]!="visual:booth")
                assert killed["engine"]["audio_bus"]=="file:pulse"
                assert post("/vj/command",{"op":"reset_black"})[0]==400
                assert post("/command",{"op":"reauthorize_source","source":"visual:booth"})[0]==200
                restored=await_state(lambda s:"visual:booth" not in s["engine"]["killed_sources"])
                assert restored["engine"]["video_bus"]!="visual:booth"
                assert post("/vj/command",{"op":"reset_black"})[0]==200
                if os.environ.get("C66_VJ_BROWSER_TEST")=="1":
                    subprocess.run(["node",str(Path(__file__).with_name("vj_browser_check.cjs")),url],env=env,check=True,timeout=50)
                    subprocess.run(["node",str(Path(__file__).with_name("vj_midi_check.cjs")),url],env=env,check=True,timeout=90)
                    assert post("/vj/command",{"op":"reset_black"})[0] in (200,400)   # the MIDI check kills the booth once
                    if os.environ.get("C66_VJ_OSC_PYTHON"):        # a Python with python-osc: the OSC bridge, end to end
                        subprocess.run([os.environ["C66_VJ_OSC_PYTHON"],str(Path(__file__).with_name("vj_osc_check.py")),url],env=env,check=True,timeout=90)
                assert post("/command",{"op":"select_audio","source":"file:pulse126"})[0]==200
                await_state(lambda s:s["engine"]["audio_bus"]=="file:pulse126" and not s["smart_vj"]["live_beat"]["locked"],4)
                reacquired=await_state(lambda s:s["smart_vj"]["live_beat"]["locked"] and
                    abs(s["smart_vj"]["live_beat"]["bpm"]-126)<3,16)
                assert reacquired["engine"]["video_bus"]!="visual:booth"
                print("PCM_SWITCH_REACQUIRED",json.dumps(reacquired["smart_vj"]["live_beat"]),flush=True)
                layers=reacquired["smart_vj"]["preview"];layers[0].update(source="clip:fixture",enabled=True,opacity=1)
                assert post("/vj/command",{"op":"edit","layers":layers})[0]==200
                assert post("/vj/command",{"op":"take","beats":0})[0]==200
                ready=await_state(lambda s:s["smart_vj"]["ready"] and
                    s["smart_vj"]["programme_credits"]==["CLUB66 test fixture"])
                assert post("/command",{"op":"select_video","source":"visual:booth"})[0]==200
                await_state(lambda s:s["engine"]["video_bus"]=="visual:booth")
                asset["approved"]=False
                manifest.write_text(json.dumps({"assets":{"fixture":asset}}))
                revoked=await_state(lambda s:bool(s["smart_vj"]["render_error"]) and
                    s["engine"]["video_bus"]!="visual:booth",8)
                assert revoked["engine"]["audio_bus"]=="file:pulse126"
                print("REAL_CLIP_REVOCATION_PASS audio unchanged",flush=True)
                assert post("/command",{"op":"stop_all_output"})[0]==200
                assert post("/vj/command",{"op":"take"})[0]==400
                print("ENGINE_SMOKE_PASS",json.dumps({"frames":killed["programme"]["frames"],"fps":killed["programme"]["fps"],"render_ms":killed["smart_vj"]["render_ms"],"audio_bus":killed["engine"]["audio_bus"]}),flush=True)
            finally:
                if proc.poll() is None:
                    try:post("/shutdown",{})
                    except OSError:pass
                    try:proc.wait(timeout=12)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
                print(log.read_text()[-12000:],flush=True)
        streams=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","stream=codec_type","-of","json",str(output)]))["streams"]
        assert {"video","audio"} <= {s["codec_type"] for s in streams}
        credits=json.loads(Path(str(output)+".vj-credits.json").read_text())
        assert credits["selected_clips"]["clip:fixture"]["credit"]=="CLUB66 test fixture"
        print("RECORDING_HAS_AUDIO_AND_VIDEO",output.stat().st_size,flush=True)
if __name__=="__main__":
    if "--engine" in sys.argv:engine_smoke()
    else:unittest.main(verbosity=2)
