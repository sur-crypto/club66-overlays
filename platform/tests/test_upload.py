"""Loops uploaded from Master Control (show-night record, action 3; Visual Curation 05: rights review, quarantine,
checksum, preview, approval, then the pool; E15: true author, licence code and expiry recorded; E12 rule 5)."""

import json
import multiprocessing
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from club66_engine import acquire
from club66_engine.acquire import Manifest, Refused, admit_upload, check_upload_meta, run_upload_job

TODAY = datetime(2026, 12, 20, tzinfo=timezone.utc)
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def meta(**kw):
    return {"source": "envato", "creator": "Real Author", "licence": "ABCD-1234", "expires": "2029-12-31", **kw}


# ------------------------------------------------------------------ the details, before a byte is stored
def test_details_are_checked_before_anything_is_stored():
    assert check_upload_meta({"source": "director", "expires": "2029-01-01"}, TODAY)["creator"] == "CLUB66"
    for bad, why in (({"source": "nowhere"}, "where the loop comes from"),
                     (meta(creator=""), "creator"),
                     (meta(licence=""), "licence code"),
                     ({"source": "other", "creator": "X", "expires": "2029-01-01"}, "licence or the page"),
                     (meta(expires=""), "date the rights end"),
                     (meta(expires="2026-12-01"), "future"),
                     (meta(expires="2040-01-01"), "at most 10 years"),
                     (meta(uses=["archive"]), "live use"),
                     (meta(source_url="http://example.com/x"), "https://")):
        with pytest.raises(Refused, match=why):
            check_upload_meta(bad, TODAY)
    m = check_upload_meta(meta(tags=["Night Sky", "city", "<script>", "x" * 50], source_url="https://elements.envato.com/x"), TODAY)
    assert m["tags"] == ["city", "night sky", "x" * 30] and m["expires"] == "2029-12-31T00:00:00Z"
    assert m["evidence"] == "Envato licence ABCD-1234: Real Author · https://elements.envato.com/x"
    assert m["uses"] == ["live", "recording", "archive"]


# ------------------------------------------------------------------ admission
def clip(path: Path, src: str, seconds=3):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", str(seconds), "-r", "25",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(path)], check=True)
    return path


@pytest.fixture()
def lib(tmp_path):
    (tmp_path / "library.json").write_text(json.dumps({"assets": {}, "collections": {}}))
    return tmp_path / "library.json"


@needs_ffmpeg
def test_an_upload_waits_for_review_with_its_rights_recorded(lib, tmp_path):
    f = clip(tmp_path / "Night Sky Seascape.mov", "testsrc2=s=1920x1080")
    r = admit_upload(lib, f, meta(tags=["night sky"]), "Master Control", ["recording", "twitch"], f.name)
    assert r["result"] == "review"
    a = Manifest(lib).doc["assets"][r["asset"]]
    assert r["asset"] == "loop-night-sky-seascape" and a["approved"] is False and a["photosensitive_safe"] is True
    assert a["creator"] == "Real Author" and a["credit"] == "Footage: Real Author" and "night sky" in a["descriptors"]
    assert a["rights"] == {"uses": ["live", "recording", "archive"], "destinations": ["recording", "twitch"],
                           "expires": "2029-12-31T00:00:00Z", "evidence": "Envato licence ABCD-1234: Real Author"}
    pv = a["provenance"]
    assert (pv["source"], pv["kind"], pv["licence"], pv["item"], pv["uploaded_by"], pv["approval"]) == \
        ("envato", "upload", "ABCD-1234", "Night Sky Seascape.mov", "Master Control", "awaiting review")
    out = lib.parent / a["file"]
    assert out.exists() and acquire.sha256(out) == a["sha256"]
    info = acquire.probe(out)
    assert (info["codec"], info["width"], info["height"], info["had_audio"]) == ("h264", 1920, 1080, False)
    assert not (lib.parent / "previews" / f"{r['asset']}.jpg").exists()      # no still for the portal: stays on the server
    assert not list((lib.parent / "clips").glob(".upload-*"))
    # Review then approval: the existing path, and the engine's eligibility still applies.
    assert acquire.review(lib, r["asset"], "approve", "Director")
    assert Manifest(lib).doc["assets"][r["asset"]]["approved"] is True


@needs_ffmpeg
def test_a_flashing_loop_is_recorded_and_can_never_play(lib, tmp_path):
    f = clip(tmp_path / "strobe.mp4", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128")
    r = admit_upload(lib, f, meta(), "Master Control", ["twitch"], f.name)
    a = Manifest(lib).doc["assets"][r["asset"]]
    assert r["result"] == "unsafe" and a["photosensitive_safe"] is False and a["approved"] is False
    assert "not approvable" in a["provenance"]["approval"]
    from club66_engine.visuals import Library
    L = Library(lib)
    assert L.assets[r["asset"]].eligibility("twitch", TODAY) is not None


@needs_ffmpeg
def test_the_same_loop_twice_is_a_duplicate(lib, tmp_path):
    f = clip(tmp_path / "a.mp4", "testsrc2=s=1280x720")
    first = admit_upload(lib, f, meta(), "op", ["twitch"], "a.mp4")
    again = admit_upload(lib, f, meta(), "op", ["twitch"], "copy of a.mp4")
    assert again == {"result": "duplicate", "of": first["asset"]} and len(Manifest(lib).doc["assets"]) == 1


@needs_ffmpeg
def test_a_job_always_ends_in_a_visible_state_and_the_quarantined_file_goes(lib, tmp_path):
    intake = tmp_path / "intake"
    intake.mkdir()
    for name, m, want in (("ok", meta(), "review"), ("bad", meta(licence=""), "refused"), ("junk", meta(), "refused")):
        up = intake / f"{name}.upload"
        if name == "junk":
            up.write_bytes(b"not a video")
        else:
            shutil.copy(clip(tmp_path / f"{name}.mp4", f"testsrc2=s=640x360:alpha={len(name) * 40}"), up)
        (intake / f"{name}.json").write_text(json.dumps({"id": name, "name": f"{name}.mp4", "meta": m, "actor": "op",
                                                          "destinations": ["twitch"], "state": "queued"}))
        j = run_upload_job(lib, intake / f"{name}.json")
        assert j["state"] == want, j
        assert not up.exists()
    assert "licence code" in json.loads((intake / "bad.json").read_text())["step"]


def test_uploads_and_hand_loaded_loops_are_never_evicted(lib, tmp_path):
    (tmp_path / "clips").mkdir()
    (tmp_path / "sources.json").write_text(json.dumps({"sources": []}))
    doc = {"assets": {}, "collections": {}}
    for aid, pv in (("loop-mine", {"source": "director", "kind": "upload"}), ("show-moon", {"source": "director"}),
                    ("fx-a", {"source": "fx", "delivery": "https://example.com/a.zip"})):
        (tmp_path / "clips" / f"{aid}.mp4").write_bytes(b"x" * 1000)
        doc["assets"][aid] = {"file": f"clips/{aid}.mp4", "cached": True, "provenance": pv, "last_used": 0}
    lib.write_text(json.dumps(doc))
    w = acquire.Worker(lib, budget_bytes=0, engine_state_url=None)
    assert w.enforce_budget() == 1
    assert (tmp_path / "clips" / "loop-mine.mp4").exists() and (tmp_path / "clips" / "show-moon.mp4").exists()
    assert not (tmp_path / "clips" / "fx-a.mp4").exists()
    assert Manifest(lib).doc["assets"]["fx-a"]["cached"] is False


def _writer(path, prefix, n):
    for i in range(n):
        Manifest.update(Path(path), lambda doc, i=i: doc["assets"].__setitem__(f"{prefix}{i}", {"n": i}))


def test_concurrent_library_writes_are_never_lost(lib):
    ps = [multiprocessing.Process(target=_writer, args=(str(lib), p, 40)) for p in ("a", "b", "c")]
    for p in ps:
        p.start()
    for p in ps:
        p.join(60)
    assert len(Manifest(lib).doc["assets"]) == 120


@needs_ffmpeg
def test_flash_policy_warn_a_flashing_loop_waits_for_review_marked_flashing(lib, tmp_path):
    intake = tmp_path / "intake"
    intake.mkdir()
    shutil.copy(clip(tmp_path / "s.mp4", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128"), intake / "s.upload")
    (intake / "s.json").write_text(json.dumps({"id": "s", "name": "strobe.mp4", "meta": meta(), "actor": "op",
                                               "destinations": ["twitch"], "flash_policy": "warn", "state": "queued"}))
    j = run_upload_job(lib, intake / "s.json")
    assert j["state"] == "review" and j["flashing"] is True and "warning applies" in j["step"]
    a = Manifest(lib).doc["assets"][j["asset"]]
    assert a["photosensitive_safe"] is False and a["approved"] is False and a["provenance"]["approval"] == "awaiting review"
    assert acquire.review(lib, j["asset"], "approve", "Director")
    from club66_engine.visuals import Library
    L = Library(lib, "warn")
    assert L.assets[j["asset"]].eligibility("twitch", TODAY) is None and L.assets[j["asset"]].flashing
