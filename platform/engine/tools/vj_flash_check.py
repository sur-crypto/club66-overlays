"""Checks for the live photosensitivity gate (vj_flash.py) and its place in front of every booth frame.

    PYTHONPATH=. python3 tools/vj_flash_check.py           (from platform/engine)
"""
import unittest

import numpy as np

from club66_engine.vj_flash import FlashGate

H, W, FPS = 180, 320, 30


def solid(rgb):
    f = np.zeros((H, W, 3), np.uint8)
    f[:] = rgb
    return f


def run(gate, frames):
    """Frames until the gate withholds one; returns (frames sent, reason or None)."""
    for i, f in enumerate(frames):
        r = gate.check(f)
        if r:
            return i, r
    return len(frames), None


def alternate(a, b, every, seconds):
    return [a if (k // every) % 2 == 0 else b for k in range(int(seconds * FPS))]


class Gate(unittest.TestCase):
    def test_two_flashes_a_second_pass(self):
        n, r = run(FlashGate(FPS), alternate(solid(0), solid(255), 8, 4))      # a change every 8 frames: ~1.9/s
        self.assertIsNone(r)

    def test_five_flashes_a_second_withheld_within_two_seconds(self):
        g = FlashGate(FPS)
        n, r = run(g, alternate(solid(0), solid(255), 3, 4))                   # 5 Hz flicker
        self.assertIsNotNone(r)
        self.assertIn("flash", r)
        self.assertLess(n, 2 * FPS)
        self.assertEqual(g.trips, 1)

    def test_withheld_frame_does_not_change_history(self):
        g = FlashGate(FPS)
        frames = alternate(solid(0), solid(255), 3, 4)
        n, _ = run(g, frames)
        frames_before = g.frames
        self.assertIsNotNone(g.check(frames[n]))                              # still refused: nothing was committed
        self.assertEqual(g.frames, frames_before)

    def test_small_flicker_below_area_passes(self):
        frames = []
        for k in range(4 * FPS):
            f = solid(40)
            if k % 2:
                f[:10, :10] = 255                                              # well under a quarter of one cell
            frames.append(f)
        self.assertIsNone(run(FlashGate(FPS), frames)[1])

    def test_fades_pass(self):
        frames = [solid(int(255 * abs(np.sin(k / FPS * np.pi / 2)))) for k in range(8 * FPS)]  # one slow cycle in 2 s
        self.assertIsNone(run(FlashGate(FPS), frames)[1])

    def test_saturated_red_flicker_withheld_even_under_the_luminance_change(self):
        a, b = solid((200, 0, 0)), solid((110, 0, 0))                          # luminance change 0.075 (< 0.10)
        self.assertLess(abs(FlashGate.cells(a)[0][0] - FlashGate.cells(b)[0][0]), 0.10)
        n, r = run(FlashGate(FPS), alternate(a, b, 4, 4))                      # ~3.75 Hz
        self.assertIsNotNone(r)
        self.assertIn("red", r)

    def test_beat_cuts(self):
        """A cut between a dark and a bright scene on every beat at 128 BPM passes; every 16th note is withheld."""
        dark, bright = solid(20), solid(200)
        beat = 60 / 128

        def cuts(per_beat, seconds=6):
            return [bright if int(k / FPS / (beat / per_beat)) % 2 else dark for k in range(int(seconds * FPS))]
        self.assertIsNone(run(FlashGate(FPS), cuts(1))[1])                     # ~1.1 flashes/s
        self.assertIsNone(run(FlashGate(FPS), cuts(2))[1])                     # 8th notes: ~2.1 flashes/s
        self.assertIsNotNone(run(FlashGate(FPS), cuts(4))[1])                  # 16th notes: ~4.3 flashes/s

    def test_reset_clears_history(self):
        g = FlashGate(FPS)
        run(g, alternate(solid(0), solid(255), 3, 4))
        g.reset()
        self.assertIsNone(g.check(solid(0)))

    def test_rejects_non_rgb(self):
        with self.assertRaises(ValueError):
            FlashGate(FPS).check(np.zeros((H, W), np.uint8))


class BridgeWithholdsUnsafeFrames(unittest.TestCase):
    """In the engine bridge a withheld frame is never pushed: the booth latches a fault (safe-picture fallback)."""

    def test_render_latches_and_pushes_nothing(self):
        import types
        from club66_engine.vj_bridge import Bridge

        class App:
            def __init__(self): self.pushes = 0
            def emit(self, *a): self.pushes += 1; return 0
        app = App()

        class Pipe:
            def get_by_name(self, n): return app

        class Src:
            def __init__(self):
                import threading
                self.pipeline_lock, self.pipeline, self.stopped = threading.RLock(), Pipe(), False

        class Sink:
            def connect(self, *a): pass

        class Prog:
            pipeline = types.SimpleNamespace(get_by_name=lambda n: Sink())

        Gst = types.SimpleNamespace(Buffer=types.SimpleNamespace(new_wrapped=lambda d: d),
                                    FlowReturn=types.SimpleNamespace(OK=0))
        b = Bridge(Src(), Prog())
        frames = iter(alternate(solid(0), solid(255), 3, 4))
        b.booth.frame = lambda which: next(frames)
        for _ in range(2 * FPS):
            b.render_once(Gst)
            if b.error:
                break
        self.assertIn("Flash gate", b.error or "")
        pushed = app.pushes
        b.render_once(Gst)                                                     # latched: nothing more is sent
        self.assertEqual(app.pushes, pushed)
        self.assertTrue(b.status()["black"])
        self.assertEqual(b.status()["flash_gate"]["trips"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
