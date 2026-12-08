"""Deterministic beat tests and real recording-only engine smoke test."""
import json, math, os, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error, wave
from pathlib import Path
import numpy as np
from club66_engine.vj_beat import LiveBeat
from club66_engine.vj_bridge import EngineBooth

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
    def test_auto_grid_fails_closed(self):
        t=[0.];b=EngineBooth(lambda:t[0]);b.command({"op":"auto_tempo","on":True})
        with self.assertRaises(ValueError): b.command({"op":"take","beats":1})
        t[0]=pulses(b.tracker)
        b.command({"op":"take","beats":1})
        self.assertIsNotNone(b.pending)
        b.tracker.reset();b.tick();self.assertIsNone(b.pending)
        with self.assertRaises(ValueError): b.command({"op":"take","beats":4})
    def test_manual_fallback(self):
        b=EngineBooth(lambda:0.);b.command({"op":"auto_tempo","on":True});b.command({"op":"tempo","bpm":126})
        self.assertFalse(b.auto);self.assertEqual(b.clock.bpm,126)

def engine_smoke():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);wav=root/"pulse.wav";output=root/"recording.flv";log=root/"engine.log"
        sr=48000;y=np.zeros(sr*32,np.float32)
        click=.48*np.sin(2*np.pi*90*np.arange(3840)/sr)*np.exp(-np.arange(3840)/1000)
        for p in range(0,len(y)-len(click),sr//2):y[p:p+len(click)]=click
        with wave.open(str(wav),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((y*32767).astype("<i2").tobytes())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        token="fixture-token";url=f"http://127.0.0.1:{port}"
        env={**os.environ,"CLUB66_OPERATOR_TOKEN":token}
        for key in ("CLUB66_OUTPUT_2","CLUB66_OUTPUT_3","CLUB66_PORTAL_URL","CLUB66_DESTINATION_ID","CLUB66_ARCHIVE_DIR","CLUB66_VISUALS"):env.pop(key,None)
        cmd=[sys.executable,"-m","club66_engine.playout","--smart-vj","--output",str(output),"--assets","","--state-dir","","--file",f"pulse={wav}","--port",str(port),"--preset","ultrafast","--video-kbps","1500","--delay-seconds","0"]
        def get(path="/state"):
            with urllib.request.urlopen(url+path,timeout=4) as r:return json.load(r)
        def post(path,body,auth=True):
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
            raise AssertionError("state condition timed out: "+str(last)[:1600])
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
                assert post("/vj/command",{"op":"edit","layers":layers})[0]==200
                assert post("/vj/command",{"op":"take","beats":1,"fade":.5})[0]==200
                after=await_state(lambda s:s["smart_vj"]["programme"][0]["source"]=="rings" and s["smart_vj"]["fade_s"] is None,5)
                assert after["engine"]["audio_bus"]=="file:pulse"
                assert after["programme"]["frames"]>initial["programme"]["frames"]
                assert post("/command",{"op":"kill_source","source":"visual:booth"})[0]==200
                killed=await_state(lambda s:s["smart_vj"]["black"] and s["engine"]["video_bus"]!="visual:booth")
                assert killed["engine"]["audio_bus"]=="file:pulse"
                assert post("/vj/command",{"op":"reset_black"})[0]==400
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
        print("RECORDING_HAS_AUDIO_AND_VIDEO",output.stat().st_size,flush=True)
if __name__=="__main__":
    if "--engine" in sys.argv:engine_smoke()
    else:unittest.main(verbosity=2)
