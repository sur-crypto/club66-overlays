"""The blacklist (Director, 1 Jan 2027: "those graphic ones that are black and grey generated are ass and need to be
blacklisted"): clips that never air and cannot come back in, matched by id, checksum or picture fingerprint."""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from club66_engine import acquire, visuals

LIB = Path(__file__).resolve().parents[1] / "engine" / "assets" / "visuals"
NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)


def test_the_black_and_grey_generated_loops_never_air():
    lib = visuals.Library(LIB / "library.json")
    gen = [a for a in lib.assets.values() if a.id.startswith("c66-")]
    assert len(gen) == 6 and all(a.blacklisted for a in gen)
    for a in gen:
        assert a.eligibility("twitch", NOW).startswith("blacklisted: black-and-grey generated loop")
        assert a.public()["blacklisted"]


def test_matched_by_id_checksum_or_the_same_picture(tmp_path):
    black = visuals.load_blacklist(LIB)
    one = next(i for i in black if i["id"] == "c66-tide")
    assert visuals.blacklisted_reason(black, aid="c66-tide")
    assert visuals.blacklisted_reason(black, sha=one["sha256"])
    assert visuals.blacklisted_reason(black, fp=list(one["fingerprint"]))                 # the same picture, another file
    near = [min(255, v + 3) for v in one["fingerprint"]]                                   # a re-render, slightly different
    assert visuals.blacklisted_reason(black, fp=near)
    assert not visuals.blacklisted_reason(black, aid="other", sha="0" * 64, fp=[128] * 576)
    # a broken file takes nothing off air (fail open for a list of exclusions, never fail closed on every clip)
    (tmp_path / "blacklist.json").write_text("{not json")
    assert visuals.load_blacklist(tmp_path) == []


def test_an_upload_of_a_blacklisted_loop_is_refused(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg missing")
    V = tmp_path / "visuals"
    shutil.copytree(LIB, V)
    doc = json.loads((V / "library.json").read_text())
    src = V / doc["assets"]["c66-tide"]["file"]
    up = tmp_path / "tide-again.mp4"
    shutil.copy(src, up)
    meta = acquire.check_upload_meta({"source": "director", "title": "Tide again", "uses": ["live"], "expires": "2027-12-31"},
                                     today=NOW)
    r = acquire.admit_upload(V / "library.json", up, meta, "test", ["twitch"])
    assert r["result"] == "blacklisted" and "black-and-grey" in r["why"]
