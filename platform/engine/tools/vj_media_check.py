"""Integration checks with generated local media; no real artist assets."""
import hashlib,json,os,subprocess,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from club66_engine.vj_media import ClipBank,analyse_audio,next_detected_beat
from club66_engine.vj_lab import Booth,defaults
class MediaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.clip=self.root/"fixture.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-f","lavfi","-i","testsrc2=size=160x90:rate=15","-t","2","-c:v","mpeg4",str(self.clip)],check=True,timeout=20)
        self.man=self.root/"library.json"
        self.asset={"file":self.clip.name,"sha256":hashlib.sha256(self.clip.read_bytes()).hexdigest(),
                    "title":"Test fixture","duration_s":2,"approved":True,"photosensitive_safe":True,
                    "rights":{"uses":["live"],"destinations":["recording"],"expires":"2099-12-31T00:00:00Z"}}
    def tearDown(self): self.tmp.cleanup()
    def write(self):
        self.man.write_text(json.dumps({"assets":{"fixture":self.asset}}))
    def test_real_clip_and_booth(self):
        self.write();bank=ClipBank(self.man,["fixture"]);a=bank.frame("clip:fixture",0)
        self.assertEqual(a.shape,(180,320,3));self.assertFalse(np.array_equal(a,bank.frame("clip:fixture",1)))
        booth=Booth(clips=bank);layers=defaults();layers[0]["source"]="clip:fixture"
        booth.command({"op":"edit","layers":layers});self.assertEqual(booth.frame("preview").shape,(180,320,3))
        self.assertNotEqual(booth.programme[0]["source"],"clip:fixture")
        booth.command({"op":"take"});self.assertEqual(booth.programme[0]["source"],"clip:fixture")
    def test_reject_unapproved(self):
        self.asset["approved"]=False;self.write()
        with self.assertRaises(ValueError): ClipBank(self.man,["fixture"])
    def test_reject_expired(self):
        self.asset["rights"]["expires"]="2000-01-01T00:00:00Z";self.write()
        with self.assertRaises(ValueError): ClipBank(self.man,["fixture"])
    def test_reject_checksum_mismatch(self):
        self.asset["sha256"]="0"*64;self.write()
        with self.assertRaises(ValueError): ClipBank(self.man,["fixture"])
    def test_reject_wrong_destination(self):
        self.write()
        with self.assertRaises(ValueError): ClipBank(self.man,["fixture"],"twitch")
    @unittest.skipUnless(os.environ.get("C66_LIBROSA_TEST")=="1","optional librosa environment")
    def test_offline_click_track(self):
        sr=22050;t=np.arange(sr*20)/sr
        y=np.zeros(len(t),np.float32)
        click=np.sin(2*np.pi*1000*np.arange(882)/sr)*np.exp(-np.arange(882)/150)
        for p in range(0,len(y)-len(click),sr//2): y[p:p+len(click)]=click
        path=self.root/"beats.wav"
        with wave.open(str(path),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((y*28000).astype("<i2").tobytes())
        m=analyse_audio(path,20)
        self.assertIsNotNone(m["bpm"]);self.assertAlmostEqual(m["bpm"],120,delta=5)
        self.assertGreater(len(m["beats"]),25)
        self.assertGreater(next_detected_beat(m,5),5)
        self.assertIsNone(next_detected_beat(m,20))
class FadeTests(unittest.TestCase):
    def test_dissolve_and_black(self):
        t=[0.]
        b=Booth(lambda:t[0]);layers=defaults();layers[0]["source"]="rings"
        b.command({"op":"edit","layers":layers});b.command({"op":"take","beats":4,"fade":2})
        t[0]=1.9;self.assertEqual(b.status()["programme"][0]["source"],"signal")
        t[0]=2.5;self.assertAlmostEqual(b.status()["fade_s"],1.5)
        self.assertEqual(b.frame("programme").shape,(180,320,3))
        b.command({"op":"black"});self.assertIsNone(b.status()["fade_s"]);self.assertFalse(b.frame("programme").any())
if __name__=="__main__": unittest.main(verbosity=2)
