"""Deterministic, offline Analog checks. Run from platform/engine with PYTHONPATH=."""
from dataclasses import replace
import platform
import sys
import time
import unittest
from unittest.mock import patch

import numpy as np
import PIL

from club66_engine.analog import Analog, PRESETS, Pad


class Tests(unittest.TestCase):
    def setUp(self):
        self.fx = Analog()
        self.frame = np.random.default_rng(66).integers(0, 256, (84, 151, 3), dtype=np.uint8)
        self.original = self.frame.copy()
        self.args = dict(preset='ACID', source='one')

    def test_presets(self):
        seen = set()
        for name in PRESETS:
            a = Analog().render(self.frame, .5, preset=name, source='a')
            b = Analog().render(self.frame, .5, preset=name, source='b')
            self.assertEqual((a.shape, a.dtype), (self.frame.shape, self.frame.dtype))
            np.testing.assert_array_equal(a, b)
            self.assertFalse(np.array_equal(a, self.frame))
            seen.add(a.tobytes())
        self.assertEqual(len(seen), 3)
        np.testing.assert_array_equal(self.frame, self.original)

    def test_knobs(self):
        for name, c in PRESETS.items():
            def result(values):
                fx = Analog()
                fx.render(255-self.frame, 0, preset=name, source='a', controls=values)
                return fx.render(self.frame, 1/30, preset=name, source='a', controls=values)
            default = result(c)
            for k in vars(c):
                with self.subTest(preset=name, knob=k):
                    alt = replace(c, **{k: 0})
                    self.assertFalse(np.array_equal(default, result(alt)))

    def test_pad(self):
        pad = Pad('ACID')
        pad.adjust(bend=23, sync=33)
        base = pad.current
        pad.move(1,1)
        self.assertEqual((pad.current.bend, pad.current.chroma), (100,100))
        pad.move(.5,.5)
        self.assertEqual(pad.current.bend, 61.5)
        pad.release()
        self.assertEqual(pad.current, base)
        pad.move(1,1)
        pad.reset()
        self.assertEqual(pad.current, PRESETS['ACID'])
        pad.move(1,1)
        pad.select('TAPE')
        self.assertEqual(pad.current, PRESETS['TAPE'])

    def test_validation(self):
        pad = Pad()
        for v in (-1,101,float('nan'),float('inf'),True,'30'):
            with self.assertRaises(ValueError):
                pad.adjust(drive=v)
            with self.assertRaises(ValueError):
                pad.move(v, .5)
        for v in (-.1,1.1):
            with self.assertRaises(ValueError):
                pad.move(0,v)
        for frame in (None, self.frame.astype(float), self.frame[:, :, 0], self.frame[:1], np.zeros((2,1921,3),np.uint8)):
            with self.assertRaises(ValueError):
                self.fx.render(frame, 0, **self.args)
        for opts in ({'preset':'BAD'}, {'source':''}, {'bypass':'yes'}, {'controls':{}}):
            with self.assertRaises(ValueError):
                self.fx.render(self.frame, 0, **(self.args|opts))

    def test_bypass(self):
        for kw in ({'bypass':True}, {'controls':replace(PRESETS['ACID'], mix=0)}):
            self.fx.render(255-self.frame, 0, **self.args)
            clean = self.fx.render(self.frame, .04, **self.args, **kw)
            np.testing.assert_array_equal(clean, self.frame)
            self.assertFalse(np.shares_memory(clean,self.frame))
            self.assertIsNone(self.fx._prev)
            np.testing.assert_array_equal(self.fx.render(self.frame,.08,**self.args),
                                          Analog().render(self.frame,.08,**self.args))

    def test_discontinuities(self):
        for t,kw in ((.24, {'cut':True}), (.24, {'source':'two'}), (.24, {'preset':'TAPE'}),
                     (.18,{}), (.20,{}), (.6,{})):
            self.fx.render(255-self.frame,.2,**self.args)
            args = self.args | kw
            np.testing.assert_array_equal(self.fx.render(self.frame,t,**args),
                                          Analog().render(self.frame,t,**args))
        resized = self.frame[:-2]
        np.testing.assert_array_equal(self.fx.render(resized,.64,**self.args),
                                      Analog().render(resized,.64,**self.args))

    def test_fault_clears_history(self):
        self.fx.render(self.frame,0,**self.args)
        with patch('club66_engine.analog._signal',side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                self.fx.render(self.frame,.04,**self.args)
        self.assertIsNone(self.fx._prev)
        np.testing.assert_array_equal(self.fx.render(self.frame,.08,**self.args),
                                      Analog().render(self.frame,.08,**self.args))

    def test_bounded_history(self):
        for i in range(100):
            self.fx.render(self.frame,i/30,**self.args)
            buffers = [v for v in vars(self.fx).values() if isinstance(v,np.ndarray)]
            self.assertEqual(len(buffers),1)
            self.assertLessEqual(buffers[0].nbytes,self.frame.size*4)
        self.fx.clear()
        self.assertIsNone(self.fx._prev)


def benchmark():
    print(platform.machine(), platform.python_version(), np.__version__, PIL.__version__)
    for w,h in ((320,180),(768,432),(1920,1080)):
        frame = np.random.default_rng(66).integers(0,256,(h,w,3),dtype=np.uint8)
        for preset in PRESETS:
            fx = Analog()
            samples = []
            for i in range(33):
                t = time.perf_counter()
                fx.render(frame, i/30, source='bench', preset=preset)
                samples.append((time.perf_counter()-t)*1000)
            mid,p95 = np.percentile(samples[3:],[50,95])
            print(f'{w}x{h} {preset:8} n=30 median {mid:.2f} ms p95 {p95:.2f} ms',flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--bench']:
        benchmark()
    else:
        unittest.main()
