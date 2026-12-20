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
def test_flash_policy_block_a_flashing_loop_is_recorded_and_can_never_play(lib, tmp_path):
    f = clip(tmp_path / "strobe.mp4", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128")
    r = admit_upload(lib, f, meta(), "Master Control", ["twitch"], f.name, flash_policy="block")
    a = Manifest(lib).doc["assets"][r["asset"]]
    assert r["result"] == "unsafe" and a["photosensitive_safe"] is False and a["approved"] is False
    assert "not approvable" in a["provenance"]["approval"]
    from club66_engine.visuals import Library
    L = Library(lib, "block")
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


@needs_ffmpeg
def test_a_standing_grant_never_approves_a_flashing_clip(lib, tmp_path):
    """Finding from the engineering peer review: under warn a standing-approved strobe would have aired unseen."""
    (tmp_path / "sources.json").write_text(json.dumps({"sources": []}))
    w = acquire.Worker(lib, budget_bytes=10 ** 9, engine_state_url=None)
    src = {"id": "fx", "creator": "Fixture", "grant": {"uses": ["live"], "destinations": ["twitch"], "statement": "ok",
                                                       "url": "https://example.com/grant", "checked": "2026-12-01",
                                                       "expires": "2029-01-01T00:00:00Z"},
           "standing_approval": {"approved_by": "Sophia", "items": ["pack"]}}
    item = {"id": "pack", "url": "https://example.com/pack.zip"}
    calm = clip(tmp_path / "calm.mp4", "testsrc2=s=640x360")
    strobe = clip(tmp_path / "strobe.mp4", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128")
    for f in (calm, strobe):
        assert w.add_clip(src, item, f, {"sha256": "x"}) == "added"
    doc = Manifest(lib).doc["assets"]
    assert doc["fx-calm"]["approved"] is True and doc["fx-calm"]["provenance"]["approval"].startswith("standing grant")
    assert doc["fx-strobe"]["approved"] is False and doc["fx-strobe"]["provenance"]["approval"] == "awaiting review"
    assert doc["fx-strobe"]["flashes_per_s"] >= 3.0


@needs_ffmpeg
def test_a_job_without_a_recorded_policy_follows_the_engine(lib, tmp_path, monkeypatch):
    monkeypatch.setenv("CLUB66_FLASH_POLICY", "warn")
    intake = tmp_path / "intake"
    intake.mkdir()
    shutil.copy(clip(tmp_path / "s.mp4", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128"), intake / "old.upload")
    (intake / "old.json").write_text(json.dumps({"id": "old", "name": "s.mp4", "meta": meta(), "actor": "op",
                                                 "destinations": ["twitch"], "state": "queued"}))
    j = run_upload_job(lib, intake / "old.json")
    assert j["state"] == "review" and j["flashing"] is True


@needs_ffmpeg
def test_a_short_burst_of_strobing_in_a_longer_loop_is_caught(tmp_path):
    """Standards peer review, 20 Dec: the rate was averaged over the clip, so a 6 s burst at 8 Hz in a 30 s loop read
    1.6/s and passed. Now the worst one-second window counts, and saturated red is counted on its own."""
    from club66_engine.photosafe import analyse
    burst = clip(tmp_path / "burst.mp4", "color=c=gray:s=320x180:r=30:d=30,format=gray,"
                                         "geq=lum='if(between(T\\,10\\,16)\\,255*mod(floor(T*16)\\,2)\\,128)'", seconds=30)
    m = analyse(burst)
    assert m["mean_flashes_per_s"] < 3.0 <= m["flashes_per_s"] and m["seconds"] == 30.0
    import numpy as np
    frames = b"".join(np.full((180, 320, 3), (255, 0, 0) if (i // 4) % 2 == 0 else (0, 76, 0), np.uint8).tobytes()
                      for i in range(120))
    red = tmp_path / "red.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "320x180", "-r", "30", "-i", "-",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv444p", str(red)], input=frames, check=True)
    m = analyse(red)
    assert m["luma_flashes_per_s"] < 3.0 <= m["red_flashes_per_s"] == m["flashes_per_s"]


@needs_ffmpeg
def test_remeasure_corrects_old_averaged_measurements(lib, tmp_path):
    (tmp_path / "clips").mkdir()
    f = clip(tmp_path / "clips" / "burst.mp4",
             "color=c=gray:s=320x180:r=30:d=30,format=gray,geq=lum='if(between(T\\,10\\,16)\\,255*mod(floor(T*16)\\,2)\\,128)'",
             seconds=30)
    lib.write_text(json.dumps({"assets": {"show-burst": {"file": "clips/burst.mp4", "sha256": acquire.sha256(f), "approved": True,
        "photosensitive_safe": True, "photosensitive_check": "max 1.63 flashes/s in any grid cell", "provenance": {"source": "director"},
        "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2029-01-01T00:00:00Z"}}}}))
    dry = acquire.remeasure(lib, apply=False, log=lambda *_: None)
    assert dry[0]["safe_before"] and not dry[0]["safe_now"] and Manifest(lib).doc["assets"]["show-burst"]["photosensitive_safe"]
    acquire.remeasure(lib, apply=True, log=lambda *_: None)
    a = Manifest(lib).doc["assets"]["show-burst"]
    assert a["photosensitive_safe"] is False and a["flashes_per_s"] >= 3.0 and a["approved"] is True
    assert len(list(tmp_path.glob("library.json.bak-remeasure-*"))) == 1
