import time
import unittest
import numpy as np
from renderer import Renderer, Scene, Features, PRESETS, PILOT_FAMILIES

class PilotTests(unittest.TestCase):
    def test_six_distinct_deterministic_presets(self):
        signatures=set()
        for family in sorted(PILOT_FAMILIES):
            for name in PRESETS[family]:
                scene=Scene(family,name)
                a,b=Renderer(),Renderer()
                for i in range(8):
                    args=(scene,i/30,Features(.5,.4,.3,.6,True))
                    f,g=a.render(*args),b.render(*args)
                    self.assertEqual(f.shape,(180,320,3))
                    self.assertEqual(f.dtype,np.uint8)
                    self.assertTrue(np.array_equal(f,g))
                    self.assertGreater(f.std(),5)
                    self.assertGreaterEqual(f.min(),10)
                    self.assertLessEqual(f.max(),210)
                signatures.add(f.tobytes())
        self.assertEqual(len(signatures),6)

    def test_deferred_modes_blocked(self):
        for family in set(PRESETS)-PILOT_FAMILIES:
            for preset in PRESETS[family]:
                with self.assertRaisesRegex(ValueError,"Deferred"):
                    Renderer().render(Scene(family,preset),0)

    def test_input_and_partial_cells(self):
        source=np.zeros((181,323,3),np.uint8)
        source[:,162:]=255
        for family,preset in [("GLYPH","GRID"),("SIGNAL","OFFSET")]:
            r=Renderer(323,181)
            frame=r.render(Scene(family,preset),0,source=source)
            self.assertGreater(frame[:,200:].mean(),frame[:,:120].mean()+20)
        with self.assertRaises(ValueError):
            r.render(Scene("GLYPH","GRID"),0,source=np.zeros((2,2,3),np.uint8))

    def test_reset_and_clock_discontinuity(self):
        for s in (Scene("SIGNAL","ECHO"),Scene("GLYPH","GRID")):
            r=Renderer()
            r.render(s,0);r.render(s,.033)
            r.reset()
            self.assertIsNone(r.previous)
            self.assertIsNone(r.density_state)
            self.assertTrue(np.array_equal(r.render(s,1),Renderer().render(s,1)))
            r.render(s,1.03)
            self.assertTrue(np.array_equal(r.render(s,5),Renderer().render(s,5)))

    def test_temporal_slew(self):
        r=Renderer()
        s=Scene("SIGNAL","ECHO",feedback=1)
        a=r.render(s,0,source=np.zeros((180,320,3),np.uint8))
        b=r.render(s,1/30,source=np.full((180,320,3),255,np.uint8))
        self.assertLessEqual(np.abs(a.astype(int)-b.astype(int)).max(),18)

    def test_stale_features_ignored(self):
        s=Scene("SIGNAL","OFFSET")
        a,b=Renderer(),Renderer()
        for i in range(10):
            self.assertTrue(np.array_equal(a.render(s,i/30,Features(1,1,1,1,False)),b.render(s,i/30)))

    def test_fresh_features_modulate(self):
        for s in (Scene("SIGNAL","OFFSET"),Scene("GLYPH","GRID")):
            a,b=Renderer(),Renderer()
            for i in range(30):
                f=a.render(s,i/30,Features(1,1,1,1,True))
                g=b.render(s,i/30)
            self.assertFalse(np.array_equal(f,g))

    def test_compiled_reference_parity(self):
        for preset in PRESETS["SIGNAL"]:
            a,b=Renderer(323,181),Renderer(323,181,native=False)
            if a._native is None:
                self.skipTest("optional compiled lab library not built")
            scene=Scene("SIGNAL",preset,feedback=.55)
            src=np.random.default_rng(66).integers(0,256,(181,323,3),dtype=np.uint8)
            for input_frame in (None,src,src[:,::-1]):
                a.reset();b.reset()
                for i in range(12):
                    f,g=(r.render(scene,i/30,Features(.4,.3,.2,.5,True),input_frame) for r in (a,b))
                    self.assertLessEqual(np.max(np.abs(f.astype(np.int16)-g.astype(np.int16))),2)

    def test_invalid_parameters(self):
        for kw in ({"density":0},{"feedback":2},{"seed":-1},{"intensity":float("nan")},{"text":"UNREVIEWED"}):
            with self.assertRaises(ValueError):
                Scene("SIGNAL","FIELD",**kw)
        with self.assertRaises(ValueError):
            Renderer(2000,1080)
        with self.assertRaises(ValueError):
            Renderer().render(Scene("SIGNAL","FIELD"),float("nan"))

def benchmark():
    for w,h,count in [(320,180,90),(1920,1080,30)]:
        for family in sorted(PILOT_FAMILIES):
            for preset in PRESETS[family]:
                r=Renderer(w,h)
                scene=Scene(family,preset)
                samples=[]
                for i in range(count):
                    start=time.perf_counter()
                    r.render(scene,i/30,Features(.65,.35,.2,.6,True))
                    samples.append((time.perf_counter()-start)*1000)
                p50,p95,p99=np.percentile(samples,[50,95,99])
                print(f"{family}/{preset} {w}x{h} CPU p50={p50:.2f} ms p95={p95:.2f} ms p99={p99:.2f} ms; lab measurement only",flush=True)
                if w==1920:
                    print("1080p render target:", "MET" if p95<=15 else "NOT MET",flush=True)

if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PilotTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
    benchmark()
