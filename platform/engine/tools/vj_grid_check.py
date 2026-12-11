"""Checks for the analysed beat grid of a prerecorded set (vj_grid.py).

    PYTHONPATH=. python3 tools/vj_grid_check.py           (from platform/engine)
    C66_LIBROSA_TEST=1 PYTHONPATH=. <beatsync venv python> tools/vj_grid_check.py   (adds a real analysis of a click track)
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from club66_engine.vj_grid import Grid, GridClock, load_grid, make_grid, sidecar_for

ROOT = Path(__file__).resolve().parents[2]


def steady(bpm=120.0, bars=40, phase=0, sections=(0, 16, 24), start=0.0):
    beat = 60.0 / bpm
    beats = [round(start + k * beat, 4) for k in range(bars * 4 + phase)]
    bar_idx = ([0] if phase else []) + list(range(phase, len(beats), 4))
    return {"version": 1, "source": {"name": "fixture"}, "duration_s": round(beats[-1] + beat, 3), "tempo_bpm": bpm,
            "beats": beats, "bars": [beats[i] for i in bar_idx], "section_bars": list(sections)}


class GridTests(unittest.TestCase):
    def setUp(self):
        self.g = Grid.from_dict(steady())          # 120 BPM: beat 0.5 s, bar 2 s

    def test_beat_and_bar_boundaries(self):
        self.assertEqual(self.g.next_boundary(1.01, 1), 1.5)
        self.assertEqual(self.g.next_boundary(1.5, 1), 2.0)        # strictly after: never "now" for a beat take
        self.assertEqual(self.g.next_boundary(2.1, 4), 4.0)
        self.assertEqual(self.g.next_boundary(3.0, 0), 3.0)

    def test_phrases_restart_at_sections(self):
        # 8-bar phrases (32 beats) from bar 0: bars 8, 16; section at bar 16; then 24 (section) and 32.
        self.assertEqual(self.g.next_boundary(6.0, 32), 16.0)      # bar 3 -> bar 8 (16 s)
        self.assertEqual(self.g.next_boundary(34.0, 32), 48.0)     # bar 17 -> bar 24 (section)
        self.assertEqual(self.g.next_boundary(50.0, 32), 64.0)     # bar 25 -> bar 32 (8 bars after section 24)
        g = Grid.from_dict(steady(sections=(0, 13)))
        self.assertEqual(g.next_boundary(20.0, 64), 26.0)          # bar 10 -> section at bar 13 cuts the 16-bar phrase short

    def test_end_of_set(self):
        self.assertIsNone(self.g.next_boundary(self.g.beats[-1] + 0.01, 1))
        self.assertIsNone(self.g.next_boundary(self.g.bars[-1] + 0.01, 128))

    def test_position_readout(self):
        self.assertEqual(self.g.at(4.75), {"beat": 2, "bar": 3, "phase": 0.5, "bpm": 120.0})
        g = Grid.from_dict(steady(phase=2))                       # two pickup beats before the first downbeat
        self.assertEqual(g.at(1.0)["bar"], 2)
        self.assertEqual(g.at(1.0)["beat"], 1)

    def test_tempo_change_uses_actual_beats(self):
        beats, t = [], 0.0
        for k in range(160):                                       # 120 BPM, then 126 BPM from beat 64
            beats.append(round(t, 4)); t += 60 / (120 if k < 64 else 126)
        g = Grid.from_dict({"version": 1, "duration_s": t, "tempo_bpm": 123, "beats": beats, "bars": beats[::4]})
        b = g.next_boundary(beats[100] + 0.01, 4)
        self.assertEqual(b, beats[104])
        self.assertAlmostEqual(g.at(beats[120])["bpm"], 126.0, places=1)

    def test_validation(self):
        bad = steady(); bad["beats"][5] = bad["beats"][4]
        with self.assertRaises(ValueError): Grid.from_dict(bad)
        bad = steady(); bad["bars"][3] += 0.01
        with self.assertRaises(ValueError): Grid.from_dict(bad)
        bad = steady(); bad["version"] = 2
        with self.assertRaises(ValueError): Grid.from_dict(bad)
        with self.assertRaises(ValueError): self.g.next_boundary(1.0, 3)

    def test_sidecar_identity(self):
        with tempfile.TemporaryDirectory() as d:
            mix = Path(d) / "mix.mp3"; mix.write_bytes(b"x" * 4096)
            self.assertIsNone(load_grid(mix))
            a = steady(); a.pop("version"); a.pop("source")
            sidecar_for(mix).write_text(json.dumps(make_grid(a, mix)))
            self.assertEqual(len(load_grid(mix).beats), 160)
            mix.write_bytes(b"y" * 4096)                            # same size, different content
            with self.assertRaises(ValueError): load_grid(mix)

    def test_clock_follows_position_and_offset(self):
        reading = {"pos": 10.2, "at": 1000.0}
        clock = GridClock(self.g, lambda: (reading["pos"], reading["at"]), offset_s=0.1)
        # At monotonic 1000.3 the programme carries file time 10.2 + 0.3 - 0.1 = 10.4 -> next bar 12.0, 1.6 s away.
        self.assertAlmostEqual(clock.boundary(1000.3, 4), 1001.9, places=6)
        st = clock.status(1000.3)
        self.assertEqual((st["source"], st["locked"], st["bar"], st["beat"]), ("analysed grid", True, 6, 1))
        reading["pos"] = None
        self.assertIsNone(clock.boundary(1000.3, 4))
        self.assertFalse(clock.status(1000.3)["locked"])


class BoothFollowsGrid(unittest.TestCase):
    """The booth's takes land on the analysed grid of the set on air (vj_bridge.EngineBooth)."""

    def setUp(self):
        from club66_engine.vj_bridge import EngineBooth
        self.t = {"now": 1000.0, "pos": 10.2, "at": 1000.0}
        self.booth = EngineBooth(now=lambda: self.t["now"])
        self.clock = GridClock(Grid.from_dict(steady()), lambda: (self.t["pos"], self.t["at"]))
        self.booth.set_grid(self.clock)

    def test_take_on_next_bar_and_phrase(self):
        st = self.booth.command({"op": "take", "beats": 4, "fade": 1})
        self.assertAlmostEqual(self.booth.pending[0], 1001.8, places=6)       # file 10.2 -> bar at 12.0
        self.assertEqual(st["clock"]["source"], "analysed grid")
        self.booth.command({"op": "cancel"})
        self.booth.command({"op": "take", "beats": 32, "fade": 0})            # 8-bar phrase from bar 0 -> 16.0
        self.assertAlmostEqual(self.booth.pending[0], 1005.8, places=6)

    def test_manual_tempo_refused_while_following_a_grid(self):
        with self.assertRaises(ValueError):
            self.booth.command({"op": "tempo", "bpm": 128})

    def test_pending_take_cancelled_when_the_set_stops(self):
        self.booth.command({"op": "take", "beats": 4, "fade": 0})
        self.t["pos"] = None
        self.booth.tick()
        self.assertIsNone(self.booth.pending)
        self.assertIn("stopped playing", self.booth.clock_warning)

    def test_pending_take_cancelled_when_the_music_changes(self):
        self.booth.command({"op": "take", "beats": 4, "fade": 0})
        self.booth.set_grid(None)
        self.assertIsNone(self.booth.pending)

    def test_boundary_after_the_end_is_refused(self):
        self.t["pos"] = self.clock.grid.bars[-1] + 0.5
        with self.assertRaises(ValueError):
            self.booth.command({"op": "take", "beats": 128, "fade": 0})

    def test_instant_take_needs_no_grid(self):
        self.t["pos"] = None
        self.booth.command({"op": "take", "beats": 0, "fade": 0})
        self.assertIsNone(self.booth.pending)


class SmartMode(unittest.TestCase):
    """Smart VJ: automatic looks on phrase boundaries of the analysed grid, paced by the music's energy."""

    def booth(self, energy):
        from club66_engine.vj_bridge import EngineBooth
        self.t = {"now": 1000.0, "pos": 10.2, "at": 1000.0}
        d = steady()
        d["bar_energy"] = [energy] * len(d["bars"])
        b = EngineBooth(now=lambda: self.t["now"])
        b.set_grid(GridClock(Grid.from_dict(d), lambda: (self.t["pos"], self.t["at"])))
        return b

    def test_loud_music_cuts_every_8_bars(self):
        b = self.booth(0.9)
        st = b.command({"op": "smart", "on": True})
        self.assertAlmostEqual(b.pending[0], 1005.8, places=6)     # file 10.2 -> bar 8 at 16.0 s
        self.assertEqual(b.pending[2], 0)                          # a cut
        self.assertTrue(st["smart"]["on"])
        self.assertIn("8-bar", st["smart"]["why"])

    def test_quiet_music_dissolves_on_32_bar_phrases_cut_short_by_sections(self):
        b = self.booth(0.1)
        b.command({"op": "smart", "on": True})
        self.assertAlmostEqual(b.pending[0], 1021.8, places=6)     # the section at bar 16 (32.0 s) comes first
        self.assertEqual(b.pending[2], 8.0)                        # four bars (8 s at 120 BPM), capped at 8 s

    def test_looks_change_and_rotate(self):
        b = self.booth(0.9)
        b.command({"op": "smart", "on": True})
        seen = []
        for _ in range(4):
            at, scene, _ = b.pending
            self.assertNotEqual(scene, b.programme)
            seen.append(b.smart_info["next"])
            self.t["now"] = at + 0.01
            self.t["pos"] += at + 0.01 - self.t["at"]; self.t["at"] = self.t["now"]
            b.tick()                                               # applies the take and plans the next one
        self.assertEqual(len(set(seen)), 4)

    def test_saved_scenes_are_the_looks_when_there_are_two(self):
        b = self.booth(0.9)
        for name, src in (("dusk", "rings"), ("lines", "grid")):
            layers = b.status()["preview"]
            layers[0]["source"] = src
            b.command({"op": "edit", "layers": layers})
            b.command({"op": "save", "name": name})
        b.command({"op": "smart", "on": True})
        self.assertIn(b.smart_info["next"], ("dusk", "lines"))

    def test_manual_take_and_black_stop_smart(self):
        b = self.booth(0.9)
        b.command({"op": "smart", "on": True})
        b.command({"op": "take", "beats": 0})
        self.assertFalse(b.smart)
        b.command({"op": "smart", "on": True})
        b.invalidate("Output flash gate", black=True)
        self.assertFalse(b.smart)
        self.assertIsNone(b.pending)
        with self.assertRaises(ValueError):
            b.command({"op": "smart", "on": True})                # black: reset first

    def test_nothing_planned_when_the_set_is_not_playing(self):
        b = self.booth(0.9)
        self.t["pos"] = None
        b.command({"op": "smart", "on": True})
        self.assertIsNone(b.pending)

    def test_energy_must_match_bars(self):
        d = steady(); d["bar_energy"] = [0.5]
        with self.assertRaises(ValueError):
            Grid.from_dict(d)


@unittest.skipUnless(os.environ.get("C66_LIBROSA_TEST") == "1", "optional: needs librosa in its own environment")
class RealAnalysis(unittest.TestCase):
    def test_click_track(self):
        """A 124 BPM kick track, accented downbeats, an 8-bar breakdown without kick: beats within 10 ms (median)
        and 25 ms (p95) of the kicks, bars on the accents."""
        import numpy as np
        import soundfile as sf
        sys.path.insert(0, str(ROOT / "visuals" / "beatsync"))
        import beatsync
        sr, bpm, n, t0 = 22050, 124.0, 4 * 48, 0.5
        beat = 60 / bpm
        y = np.zeros(int(sr * (t0 + n * beat + 1)), np.float32)
        tt = np.arange(int(0.25 * sr)) / sr
        for k in range(n):
            if 24 <= k // 4 < 32:
                continue
            s0 = int((t0 + k * beat) * sr)
            hit = (0.9 if k % 4 == 0 else 0.6) * np.sin(2 * np.pi * 55 * tt) * np.exp(-25 * tt)
            y[s0:s0 + len(hit)] += hit[:len(y) - s0]
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "kicks.wav"
            sf.write(wav, y, sr)
            g = Grid.from_dict({"version": 1, **beatsync.analyse(str(wav))})
        truth = [t0 + k * beat for k in range(n) if not 24 <= k // 4 < 32]
        errs = sorted(min(abs(b - t) for b in g.beats) for t in truth)
        med, p95 = errs[len(errs) // 2], errs[int(len(errs) * .95)]
        print(f"\nreal analysis: median {med * 1000:.1f} ms, p95 {p95 * 1000:.1f} ms over {len(errs)} kicks")
        self.assertLess(med, 0.010)
        self.assertLess(p95, 0.025)
        downbeats = [t0 + k * 4 * beat for k in range(48)]
        hits = sum(1 for t in downbeats if min(abs(b - t) for b in g.bars) < 0.03)
        self.assertGreaterEqual(hits, 44, hits)              # breakdown bars are interpolated, not detected

if __name__ == "__main__":
    unittest.main(verbosity=1)
