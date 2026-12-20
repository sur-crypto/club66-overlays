"""Live loop programming from Master Control (show-night record, 18 Dec, action 3): dwell in 30 s steps, a clip in or
out of rotation, a weight, undo. Visual Programming addendum 05 (configurable dwell and weights, never outside the
cleared pool), Visual Curation 05 (pin/exclude), Dev Spec V2 09 (every change recorded: time, actor, before, after,
reason), UX Standards 03 (undo)."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone

import pytest

from club66_engine.visuals import DWELL_STEPS, Library, Refused, Selector

NOW = datetime(2026, 12, 20, 4, 0, tzinfo=timezone.utc)
VOCAB = ["neon", "city", "water", "space", "glitch", "grain", "mono", "warm"]


def asset(name, tmp, **kw):
    f = tmp / f"{name}.mp4"
    f.write_bytes(name.encode())
    a = {"file": f.name, "sha256": hashlib.sha256(name.encode()).hexdigest(), "title": name, "descriptors": [],
         "photosensitive_safe": True, "photosensitive_check": "0.40 flashes/s", "approved": True,
         "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-06-01T00:00:00Z"},
         "provenance": {"source": "director"}}
    a.update(kw)
    return a


@pytest.fixture()
def lib(tmp_path):
    def make(n=6, tags=None, **doc):
        assets = {f"c{i}": asset(f"c{i}", tmp_path, descriptors=(tags[i] if tags else [])) for i in range(n)}
        (tmp_path / "library.json").write_text(json.dumps({"assets": assets, "programme": {"dwell_s": 120}, **doc}))
        return Library(tmp_path / "library.json")
    return make


def run(sel, turns):
    cur, n = None, Counter()
    for _ in range(turns):
        cur = sel.choose(None, NOW, cur, {cur} - {None}).asset
        sel.played(cur)
        n[cur] += 1
    return n


# ------------------------------------------------------------------ out of rotation
def test_out_is_never_chosen_by_automation_but_stays_cleared(lib, tmp_path):
    L = lib(6, collections={"ordered": {"items": ["c0", "c1", "c2"]}, "mixed": {"items": ["c0", "c1"], "shuffle": True}},
            )
    L.edit("rotation", "c1", "out", "Director", "repeats too much", "twitch", NOW)
    assert L.assets["c1"].out and L.assets["c1"].eligibility("twitch", NOW) is None     # still cleared: a cue may play it
    sel = Selector(L, "twitch", seed=1)
    n = run(sel, 600)
    assert n["c1"] == 0 and len(n) == 5
    assert any("1 clip(s) out of rotation" in r for r in sel.choose(None, NOW).reasons)
    picks = [sel.from_collection("ordered", NOW) for _ in range(4)]
    assert [p.asset for p in picks] == ["c0", "c2", "c0", "c2"]
    assert "skipped c1: out of rotation" in picks[0].reasons + picks[1].reasons
    assert {sel.from_collection("mixed", NOW).asset for _ in range(50)} == {"c0"}


def test_back_in_returns_to_rotation(lib):
    L = lib(4)
    L.edit("rotation", "c2", "out", "op", "", "twitch", NOW)
    L.edit("rotation", "c2", "in", "op", "", "twitch", NOW)
    assert not L.assets["c2"].out and run(Selector(L, "twitch", seed=3), 200)["c2"] > 0


def test_last_cleared_clip_cannot_be_taken_out(lib, tmp_path):
    L = lib(2)
    L.edit("rotation", "c0", "out", "op", "", "twitch", NOW)
    with pytest.raises(Refused, match="last cleared clip"):
        L.edit("rotation", "c1", "out", "op", "", "twitch", NOW)
    assert not L.assets["c1"].out


def test_unknown_clip_and_bad_values_are_refused(lib):
    L = lib(3)
    for op, aid, value in (("rotation", "nope", "out"), ("rotation", "c0", "off"), ("weight", "c0", 4),
                           ("weight", "c0", 0), ("weight", "c0", 2.0), ("weight", "c0", True), ("colour", "c0", 1)):
        with pytest.raises(Refused):
            L.edit(op, aid, value, "op", "", "twitch", NOW)
    assert not (L.path.parent / "rotation.json").exists()          # nothing written


# ------------------------------------------------------------------ weight
def test_double_comes_up_about_twice_as_often_and_never_back_to_back(lib):
    import random
    rng = random.Random(4)
    L = lib(26, tags=[rng.sample(VOCAB, rng.choice([1, 2, 3])) for _ in range(26)])
    heavy = ["c3", "c8", "c12", "c17", "c21"]
    for h in heavy:
        L.edit("weight", h, 2, "op", "", "twitch", NOW)
    sel = Selector(L, "twitch", seed=4)
    n, last, gaps, cur = Counter(), {}, [], None
    for t in range(3000):
        cur = sel.choose(None, NOW, cur, {cur} - {None}).asset
        sel.played(cur)
        n[cur] += 1
        if cur in last:
            gaps.append(t - last[cur])
        last[cur] = t
    ratio = (sum(n[h] for h in heavy) / 5) / (sum(v for k, v in n.items() if k not in heavy) / 21)
    assert 1.8 <= ratio <= 2.2, ratio
    assert min(gaps) >= 7                     # repeat avoidance still holds: six other clips in between


def test_weight_one_everywhere_is_the_unweighted_programme(lib, tmp_path):
    L = lib(12, tags=[[VOCAB[i % 8]] for i in range(12)])
    plain = run(Selector(L, "twitch", seed=9), 500)
    L.edit("weight", "c5", 2, "op", "", "twitch", NOW)
    L.edit("weight", "c5", 1, "op", "", "twitch", NOW)
    assert json.loads((tmp_path / "rotation.json").read_text())["assets"] == {}
    assert run(Selector(L, "twitch", seed=9), 500) == plain


# ------------------------------------------------------------------ dwell
def test_dwell_in_30_second_steps(lib):
    L = lib(3)
    assert DWELL_STEPS == (30, 60, 90, 120, 150, 180, 210, 240, 270, 300)
    for bad in (0, 15, 45, 75, 330, 600, 60.0, "60"):
        with pytest.raises(Refused, match="30 s steps"):
            L.edit("dwell", None, bad, "op", "", "twitch", NOW)
    assert (L.dwell_s, L.dwell_set_by) == (120, "library")
    c = L.edit("dwell", None, 90, "Director", "even 90 now", "twitch", NOW)
    assert (L.dwell_s, L.dwell_set_by) == (90, "operator") and (c["before"], c["after"]) == (120, 90)
    L.edit("dwell", None, None, "op", "back to the library's", "twitch", NOW)
    assert (L.dwell_s, L.dwell_set_by) == (120, "library")


# ------------------------------------------------------------------ record, backup, undo
def test_every_change_is_recorded_and_library_json_never_written(lib, tmp_path):
    L = lib(4)
    before = (tmp_path / "library.json").read_bytes()
    L.edit("dwell", None, 60, "Director", "loops twice as long", "twitch", NOW)
    L.edit("rotation", "c0", "out", "Director", "moon out", "twitch", NOW)
    L.edit("weight", "c1", 2, "Director", "favour new", "twitch", NOW)
    assert (tmp_path / "library.json").read_bytes() == before            # rights, approval, flash: untouched
    log = L.changes()
    assert [(c["n"], c["op"], c["asset"], c["before"], c["after"], c["actor"], c["reason"]) for c in log] == [
        (1, "dwell", None, 120, 60, "Director", "loops twice as long"),
        (2, "rotation", "c0", "in", "out", "Director", "moon out"),
        (3, "weight", "c1", 1, 2, "Director", "favour new")]
    assert all(c["at"].startswith("2026-12-20T04:00:00") for c in log)
    assert len(list((tmp_path / "rotation-backups").glob("rotation-*.json"))) == 2    # one per write after the first
    assert L.edit("weight", "c1", 2, "op", "", "twitch", NOW).get("unchanged") and len(L.changes()) == 3


def test_undo_reverses_the_last_change_then_the_one_before(lib):
    L = lib(4)
    L.edit("dwell", None, 60, "op", "", "twitch", NOW)
    L.edit("rotation", "c2", "out", "op", "", "twitch", NOW)
    assert L.undoable()["n"] == 2
    u = L.undo("op", "twitch", NOW)
    assert (u["op"], u["asset"], u["before"], u["after"], u["undo_of"]) == ("rotation", "c2", "out", "in", 2)
    assert not L.assets["c2"].out
    L.undo("op", "twitch", NOW)
    assert (L.dwell_s, L.dwell_set_by) == (120, "library")
    with pytest.raises(Refused, match="nothing to undo"):
        L.undo("op", "twitch", NOW)
    assert [c.get("undo_of") for c in L.changes()] == [None, None, 2, 1]


def test_undo_is_checked_like_any_change(lib, tmp_path):
    L = lib(2)
    L.edit("rotation", "c1", "out", "op", "", "twitch", NOW)
    L.edit("rotation", "c1", "in", "op", "", "twitch", NOW)
    doc = json.loads((tmp_path / "library.json").read_text())       # c0's clearance lapses: c1 is all that is left
    doc["assets"]["c0"]["approved"] = False
    (tmp_path / "library.json").write_text(json.dumps(doc))
    L.load()
    with pytest.raises(Refused, match="last cleared clip"):          # undoing "c1 in" would leave nothing to play
        L.undo("op", "twitch", NOW)
    assert not L.assets["c1"].out and L.undoable()["n"] == 2        # refused: nothing changed, still undoable


# ------------------------------------------------------------------ robustness
def test_damaged_settings_file_is_ignored_reported_and_never_overwritten(lib, tmp_path):
    L = lib(3)
    L.edit("rotation", "c0", "out", "op", "", "twitch", NOW)
    (tmp_path / "rotation.json").write_text('{"assets": {"c0": {"rotation": "out"}')          # truncated
    assert L.changed()
    L.load()
    assert L.rotation_error.startswith("rotation settings unreadable")
    assert not L.assets["c0"].out and len(L.eligible("twitch", NOW)) == 3          # plainer, never empty
    with pytest.raises(Refused, match="unreadable"):
        L.edit("weight", "c1", 2, "op", "", "twitch", NOW)
    with pytest.raises(Refused, match="unreadable"):
        L.undo("op", "twitch", NOW)
    assert (tmp_path / "rotation.json").read_text().endswith('"out"}')              # left as found, for repair
    (tmp_path / "rotation.json").write_text('{"dwell_s": 45.5}')
    L.load()
    assert L.rotation_error and L.dwell_s == 120


def test_settings_for_clips_not_in_the_library_do_nothing(lib, tmp_path):
    L = lib(2)
    (tmp_path / "rotation.json").write_text(json.dumps({"assets": {"gone": {"rotation": "out"}, "c1": {"weight": 2}}}))
    L.load()
    assert not L.rotation_error and L.assets["c1"].weight == 2 and "gone" not in L.assets


def test_edits_reload_at_once_and_external_changes_are_seen(lib, tmp_path):
    L = lib(3)
    L.edit("rotation", "c2", "out", "op", "", "twitch", NOW)
    assert not L.changed()                                     # already applied: no second reload
    doc = json.loads((tmp_path / "rotation.json").read_text())
    doc["assets"] = {}
    import os
    (tmp_path / "rotation.json").write_text(json.dumps(doc))
    os.utime(tmp_path / "rotation.json", ns=(1, 1))
    assert L.changed()
    L.load()
    assert not L.assets["c2"].out


# ------------------------------------------------------------------ show-night libraries
def test_migration_of_show_night_workarounds(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    tool = Path(__file__).resolve().parents[1] / "engine" / "tools" / "migrate_show_rotation.py"
    assets = {"show-moon": asset("moon", tmp_path, descriptors=["show loop", "abstract"]),
              "show-sky": asset("sky", tmp_path, descriptors=["show loop"]),
              "show-city": asset("city", tmp_path, descriptors=["show loop"])}
    assets["show-sky-2"] = {**assets["show-sky"], "descriptors": ["night"]}              # same file: the doubling copy
    assets["show-city-2"] = {**asset("city2", tmp_path), "descriptors": ["night"]}      # different file: a real clip
    lib_path = tmp_path / "library.json"
    lib_path.write_text(json.dumps({"assets": assets, "programme": {"dwell_s": 120, "exclude": ["abstract"]},
                                    "collections": {"show-loops": {"items": list(assets)}}}))
    before = Library(lib_path)
    assert "show-moon" not in {i for i, a in before.eligible("twitch", NOW).items() if not (a.descriptors & before.programme.exclude)}
    dry = subprocess.run([sys.executable, str(tool), str(lib_path)], capture_output=True, text=True, check=True).stdout
    assert "dry run" in dry and not (tmp_path / "rotation.json").exists()
    subprocess.run([sys.executable, str(tool), str(lib_path), "--apply"], capture_output=True, text=True, check=True)
    L = Library(lib_path)
    assert set(L.assets) == {"show-moon", "show-sky", "show-city", "show-city-2"}
    assert L.assets["show-sky"].weight == 2 and L.assets["show-moon"].out and not L.programme.exclude
    assert json.loads(lib_path.read_text())["collections"]["show-loops"]["items"] == ["show-moon", "show-sky", "show-city", "show-city-2"]
    assert L.assets["show-moon"].eligibility("twitch", NOW) is None                   # rights and flash untouched
    assert len(list(tmp_path.glob("library.json.bak-migrate-*"))) == 1
    assert [(c["op"], c["asset"], c["actor"]) for c in L.changes()] == [("weight", "show-sky", "migration"),
                                                                          ("rotation", "show-moon", "migration")]
    L.undo("Director", "twitch", NOW)                                                   # reversible from Master Control
    assert not L.assets["show-moon"].out
    again = subprocess.run([sys.executable, str(tool), str(lib_path)], capture_output=True, text=True, check=True).stdout
    assert "nothing to migrate" in again
