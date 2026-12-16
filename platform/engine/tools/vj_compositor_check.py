import copy
import unittest
import numpy as np
from club66_engine.vj_compositor import MODES, Layer, blend, composite, BeatClock, audio_features
from club66_engine.vj_lab import Booth, validate_scene, defaults

class BlendTests(unittest.TestCase):
    def test_reference_values(self):
        b=np.array([.2,.6,.8]); s=np.array([.7,.4,.3])
        expected={"normal":[.7,.4,.3],"add":[.9,1,1],"subtract":[0,.2,.5],
                  "reverse_subtract":[.5,0,0],"multiply":[.14,.24,.24],
                  "screen":[.76,.76,.86],"difference":[.5,.2,.5],"exclusion":[.62,.52,.62],
                  "overlay":[.28,.52,.72],"hard_light":[.52,.48,.48],"darken":[.2,.4,.3],"lighten":[.7,.6,.8]}
        for k,v in expected.items():
            with self.subTest(k=k): np.testing.assert_allclose(blend(b,s,k),v,atol=1e-6)
    def test_soft_light(self):
        np.testing.assert_allclose(blend(np.array([.25,.64]),np.array([.5,1.]),"soft_light"),[.25,.8])
    def test_all_modes_bounded(self):
        rng=np.random.default_rng(66); b=rng.random((30,40,3)); s=rng.random(b.shape)
        for mode in MODES:
            r=blend(b,s,mode); self.assertTrue(np.all((r>=0)&(r<=1)),mode)
    def test_opacity(self):
        b=np.full((2,2,3),100,np.uint8);s=np.full((2,2,3),200,np.uint8)
        r=composite([Layer(b),Layer(s,opacity=.5)],(2,2));self.assertTrue(np.all(r==150))
    def test_alpha_mask(self):
        b=np.full((2,2,3),100,np.uint8); s=np.full((2,2,4),200,np.uint8);s[:,:,3]=128
        r=composite([Layer(b),Layer(s,mask=np.array([[0.,1.],[1.,0.]]))],(2,2))
        self.assertEqual(r[:,:,0].tolist(),[[100,150],[150,100]])
    def test_luma_green_keys(self):
        dark=np.zeros((2,2,3),np.uint8); white=np.full_like(dark,255); green=dark.copy();green[:,:,1]=255
        self.assertTrue(np.all(composite([Layer(white),Layer(dark,key="luma")],(2,2))==255))
        self.assertTrue(np.all(composite([Layer(white),Layer(green,key="green")],(2,2))==255))
    def test_key_calibration(self):
        bg=np.full((1,1,3),255,np.uint8)
        muted=np.array([[[40,160,40]]],dtype=np.uint8)
        low=composite([Layer(bg),Layer(muted,key="green",threshold=.2,softness=.1)],(1,1))
        high=composite([Layer(bg),Layer(muted,key="green",threshold=.7,softness=.1)],(1,1))
        np.testing.assert_array_equal(low,muted)
        np.testing.assert_array_equal(high,bg)
        mid=composite([Layer(bg),Layer(muted,key="green",threshold=.4,softness=.2)],(1,1))
        self.assertTrue(40<mid[0,0,0]<255)
    def test_capacity(self):
        with self.assertRaises(ValueError): composite([Layer(np.zeros((1,1,3)))]*4,(1,1))
    def test_invalid_parameters(self):
        with self.assertRaises(ValueError): composite([Layer(np.ones((1,1,3)),opacity=float("nan"))],(1,1))
        with self.assertRaises(ValueError): blend(np.zeros(1),np.zeros(1),"bogus")

class ClockTests(unittest.TestCase):
    def test_grid(self):
        c=BeatClock(120,0);self.assertAlmostEqual(c.boundary(.1,4),2);self.assertAlmostEqual(c.boundary(2.1,16),8)
    def test_tap(self):
        c=BeatClock(120,0)
        for t in [1,1.6,2.2,2.8]: c.tap(t)
        self.assertAlmostEqual(c.bpm,100);self.assertAlmostEqual(c.beats(2.8),0)
    def test_nudge(self):
        c=BeatClock(120,0);c.nudge(10);self.assertAlmostEqual(c.boundary(.2,1),.51)
    def test_tempo_phase_preserved(self):
        c=BeatClock(120,0);before=c.beats(1.25);c.set_bpm(126,1.25);self.assertAlmostEqual(c.beats(1.25),before)
    def test_band_feature(self):
        fs=48000;t=np.arange(4800)/fs
        for freq,key in [(80,"low"),(1000,"mid"),(6000,"high")]:
            a=np.sin(2*np.pi*freq*t);original=a.copy();r=audio_features(a,fs);self.assertGreater(r[key],.97);np.testing.assert_array_equal(a,original)

class BoothTests(unittest.TestCase):
    def setUp(self):
        self.t=0.;self.b=Booth(lambda:self.t)
    def edit(self):
        d=defaults();d[1]["opacity"]=.8;self.b.command({"op":"edit","layers":d});return d
    def test_preview_isolation(self):
        old=copy.deepcopy(self.b.programme);d=self.edit();self.assertEqual(self.b.programme,old);self.assertEqual(self.b.preview,d)
    def test_quantized_snapshot(self):
        d=self.edit();self.b.command({"op":"take","beats":4});self.b.command({"op":"edit","layers":defaults()})
        self.t=1.99;self.assertNotEqual(self.b.status()["programme"],d)
        self.t=2;self.assertEqual(self.b.status()["programme"],d)
    def test_black_cancels_pending(self):
        self.edit();self.b.command({"op":"take","beats":4});self.b.command({"op":"black"});self.t=4
        self.assertIsNone(self.b.status()["pending_s"]);self.assertFalse(self.b.frame("programme").any())
        with self.assertRaises(ValueError): self.b.command({"op":"take"})
    def test_scene_copy(self):
        d=self.edit();self.b.command({"op":"save","name":"test"});self.b.command({"op":"edit","layers":defaults()});self.b.command({"op":"recall","name":"test"});self.assertEqual(self.b.preview,d)
    def test_key_settings_scene_roundtrip(self):
        scene=defaults();scene[1].update(key="green",threshold=.65,softness=.24)
        self.b.command({"op":"edit","layers":scene})
        self.b.command({"op":"save","name":"calibrated"})
        self.b.command({"op":"edit","layers":defaults()})
        self.b.command({"op":"recall","name":"calibrated"})
        self.assertEqual(self.b.preview,scene)
        self.b.command({"op":"take","beats":0})
        self.assertEqual(self.b.programme,scene)
        scene[1]["softness"]=float("nan")
        with self.assertRaises(ValueError):self.b.command({"op":"edit","layers":scene})
    def test_frame_shape(self):
        self.assertEqual(self.b.frame("preview").shape,(180,320,3))
    def test_reject_invalid_source(self):
        d=defaults();d[0]["source"]="https://example.com/unsafe";self.assertRaises(ValueError,validate_scene,d)
    def test_queued_timing_lock(self):
        self.b.command({"op":"take","beats":4})
        with self.assertRaises(ValueError): self.b.command({"op":"tempo","bpm":130})
        self.b.command({"op":"cancel"});self.b.command({"op":"tempo","bpm":130});self.assertEqual(self.b.clock.bpm,130)

if __name__=="__main__": unittest.main(verbosity=2)
