"""Beat-synced picture planner (platform/visuals/beatsync): cuts only on bar lines, frame-exact, energy-aware, varied."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "beatsync", Path(__file__).resolve().parents[1] / "visuals" / "beatsync" / "beatsync.py")
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)

BAR = 60 / 124 * 4                                   # 124 BPM, 4/4


def analysis(quiet_bars=16, loud_bars=32):
    n = quiet_bars + loud_bars
    bars = [round(i * BAR, 4) for i in range(n)]
    energy = [0.2] * quiet_bars + [0.9] * loud_bars
    return {"bars": bars, "bar_energy": energy, "duration_s": round(n * BAR, 3)}


CLIPS = {f"c{i}": {"file": f"c{i}.mp4", "looks": ["geo" if i % 2 else "calm"], "energy": i / 6} for i in range(7)}


def test_cuts_only_on_bar_lines_and_frame_exact():
    a = analysis()
    segs = bs.plan(a, CLIPS, None)
    bar_set = set(a["bars"])
    assert all(s["t0"] in bar_set for s in segs)
    # contiguous, no gaps or overlaps, and the frame counts add up to the whole mix
    for x, y in zip(segs, segs[1:]):
        assert x["t1"] == y["t0"]
    assert sum(s["frames"] for s in segs) == round(a["duration_s"] * bs.FPS)


def test_quiet_sections_cut_per_phrase_loud_every_four_bars():
    segs = bs.plan(analysis(), CLIPS, None)
    quiet = [s for s in segs if s["section_energy"] < 0.6]
    loud = [s for s in segs if s["section_energy"] >= 0.6]
    assert all(s["t1"] - s["t0"] >= bs.BARS_PER_PHRASE * BAR - 0.01 for s in quiet[:-1])
    assert all(abs((s["t1"] - s["t0"]) - 4 * BAR) < 0.01 for s in loud[:-1])


def test_energy_follows_section_and_no_immediate_repeats():
    segs = bs.plan(analysis(), CLIPS, None)
    quiet_e = [CLIPS[s["clip"]]["energy"] for s in segs if s["section_energy"] < 0.6]
    loud_e = [CLIPS[s["clip"]]["energy"] for s in segs if s["section_energy"] >= 0.6]
    assert max(quiet_e) < min(loud_e) or sum(quiet_e) / len(quiet_e) < sum(loud_e) / len(loud_e)
    assert all(a["clip"] != b["clip"] for a, b in zip(segs, segs[1:]))


def test_looks_restrict_the_pool():
    segs = bs.plan(analysis(), CLIPS, ["geo"])
    assert {CLIPS[s["clip"]]["looks"][0] for s in segs} == {"geo"}
