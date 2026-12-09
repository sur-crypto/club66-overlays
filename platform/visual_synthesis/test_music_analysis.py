"""Synthetic signal checks; never claims automatic tempo detection."""
import math
import unittest
import numpy as np
from music_analysis import AudioAnalyzer

RATE=48000
def tone(hz, seconds=2):
    t=np.arange(round(seconds*RATE),dtype=np.float64)/RATE
    return (.25*np.sin(2*np.pi*hz*t)).astype(np.float32)[:,None]

class MusicalTests(unittest.TestCase):
    def test_silence(self):
        a=AudioAnalyzer(RATE,120)
        for i in range(30):
            m=a.analyze(np.zeros((RATE,1),np.float32),i)
            self.assertFalse(m.fresh)
            self.assertEqual((m.low,m.mid,m.high,m.energy,m.onset),(0,0,0,0,0))
    def test_independent_band_response(self):
        # Fresh analyzer per signal; leakage must not dominate.
        for hz,k in ((70,0),(440,1),(5000,2)):
            a=AudioAnalyzer(RATE,120)
            p=tone(hz)
            for i in range(45): m=a.analyze(p,i)
            vals=(m.low,m.mid,m.high)
            self.assertTrue(m.fresh)
            self.assertGreater(vals[k],.5)
            for j,v in enumerate(vals):
                if j!=k: self.assertLess(v,.2)
    def test_stereo_antiphase(self):
        x=tone(70)
        a=AudioAnalyzer(RATE,120)
        for i in range(30): m=a.analyze(np.concatenate([x,-x],axis=1),i)
        self.assertGreater(m.low,.5)
    def test_grid_and_reset(self):
        a=AudioAnalyzer(RATE,120,beat_zero=0)
        x=tone(70,9)
        for i in range(241):
            m=a.analyze(x,i)
            if i==60:
                self.assertEqual((m.beat_index,m.bar,m.beat_phase),(4,1,0))
        self.assertEqual((m.beat_index,m.bar,m.phrase_phase),(16,4,0))
        with self.assertRaises(ValueError): a.analyze(x,243)
        a.reset()
        self.assertEqual(a.analyze(x,0).beat_index,0)
if __name__=="__main__": unittest.main(verbosity=2)
