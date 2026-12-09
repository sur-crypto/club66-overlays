"""Compare new creative scenes with frozen Lab 001; no production imports."""
import time
import unittest
import numpy as np
from renderer import Renderer,Scene,Features,PRESETS,PILOT_FAMILIES
from lab002 import Lab002

class Lab002Tests(unittest.TestCase):
    def test_original_and_distinct(self):
        sigs=set()
        for family in sorted(PILOT_FAMILIES):
            for name in PRESETS[family]:
                scene=Scene(family,name,density=10)
                a,b,baseline=Lab002(),Lab002(),Renderer()
                for i in range(12):
                    f=Features(.45,.3,.2,.5,True)
                    x=a.render(scene,i/30,f)
                    y=b.render(scene,i/30,f)
                    z=baseline.render(scene,i/30,f)
                    self.assertEqual(x.shape,(180,320,3))
                    self.assertEqual(x.dtype,np.uint8)
                    self.assertTrue(np.array_equal(x,y))
                    self.assertGreater(float(x.std()),5)
                    self.assertLessEqual(int(x.max()),210)
                    self.assertGreaterEqual(int(x.min()),10)
                self.assertFalse(np.array_equal(x,z))
                sigs.add(x.tobytes())
        self.assertEqual(len(sigs),6)

    def test_no_deferred_modes(self):
        for family in set(PRESETS)-PILOT_FAMILIES:
            for name in PRESETS[family]:
                with self.assertRaisesRegex(ValueError,"Deferred"):
                    Lab002().render(Scene(family,name),0)

    def test_glyph_source_reference(self):
        x=np.random.default_rng(66).integers(0,256,(181,323,3),dtype=np.uint8)
        for name in PRESETS["GLYPH"]:
            a,b=Lab002(323,181),Renderer(323,181)
            s=Scene("GLYPH",name,density=13)
            for i in range(5):
                self.assertTrue(np.array_equal(a.render(s,i/30,source=x),b.render(s,i/30,source=x)))

    def test_signal_source_and_bounds(self):
        for name in PRESETS["SIGNAL"]:
            a=Lab002(323,181)
            s=Scene("SIGNAL",name,feedback=1)
            x=np.zeros((181,323,3),np.uint8)
            f=a.render(s,0,source=x)
            x[:]=255
            g=a.render(s,1/30,source=x[:,::-1])
            self.assertLessEqual(np.abs(g.astype(int)-f.astype(int)).max(),17)
            a.reset()
            self.assertTrue(np.array_equal(a.render(s,2,source=x),Lab002(323,181).render(s,2,source=x)))

    def test_all_scene_slew_and_reset(self):
        for family in PILOT_FAMILIES:
            for name in PRESETS[family]:
                a=Lab002(323,181)
                s=Scene(family,name,density=13)
                first=a.render(s,0)
                second=a.render(s,1/30)
                self.assertLessEqual(np.abs(first.astype(int)-second.astype(int)).max(),17)
                self.assertTrue(np.array_equal(a.render(s,3),Lab002(323,181).render(s,3)))

def benchmark():
    for density in (12,18):
        for family in ("SIGNAL","GLYPH"):
            for name in PRESETS[family]:
                s=Scene(family,name,density=density,feedback=.55)
                a=Lab002(1920,1080)
                for i in range(5): a.render(s,i/30)
                samples=[]
                for i in range(5,65):
                    t=time.perf_counter()
                    a.render(s,i/30,Features(.6,.4,.2,.5,True))
                    samples.append((time.perf_counter()-t)*1000)
                p50,p95,p99=np.percentile(samples,[50,95,99])
                print(f"LAB002 {family}/{name} density={density} p50={p50:.2f} ms p95={p95:.2f} ms p99={p99:.2f} ms target={'MET' if p95<=15 else 'NOT MET'}",flush=True)
if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Lab002Tests))
    if not result.wasSuccessful(): raise SystemExit(1)
    benchmark()
