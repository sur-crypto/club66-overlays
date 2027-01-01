"""Camera feeds (geographic spec V0.2; Director, 24 Dec: Phase 1 and Phase 3 in development): the rules that do not
need a network or a pipeline. The end-to-end run with fixture cameras is engine/tools/camera_check.py."""
import json
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from club66_engine import acquire, cameras, visuals

NOW = datetime(2026, 12, 24, 22, 5, tzinfo=timezone.utc)          # 14:05 PST


def test_shared_hosts_are_pinned_to_the_operators_path():
    allowed = ["s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/", "wzmedia.dot.ca.gov", "*.hpwren.ucsd.edu"]
    ok = lambda u: acquire._url_ok(urllib.parse.urlparse(u), allowed)
    assert ok("https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/00001.06514.mp4")
    assert not ok("https://s3-eu-west-1.amazonaws.com/someone-elses-bucket/x.mp4")
    assert not ok("https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/../other/x.mp4")
    assert not ok("https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk%2F..%2Fother/x.mp4")
    assert not ok("https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.ukX/x.mp4")
    assert ok("https://wzmedia.dot.ca.gov/D7/CCTV-1.stream/playlist.m3u8") and ok("https://c1.hpwren.ucsd.edu/a.mp4")
    assert not ok("https://evil.example/jamcams.tfl.gov.uk/x.mp4")


def _frame(mean, sd=0.0, p99=None, flat=0.2, px=None):
    return {"mean": mean, "sd": sd, "p99": mean if p99 is None else p99, "flat": flat, "px": px or bytes(range(256)) * 9}


def test_picture_checks_tell_a_dark_camera_from_a_night_scene():
    lights = bytes((i * 37) % 256 for i in range(2304))
    assert "black" in cameras.picture_problem([_frame(0.01, p99=0.04, flat=0.99)] * 6)
    assert cameras.picture_problem([_frame(0.03, p99=0.7, flat=0.6, px=bytes(((i * 7 + k) % 256) for i in range(2304))) for k in range(6)]) is None
    assert "flat" in cameras.picture_problem([_frame(0.5, flat=0.97)] * 3)
    # A night street: one dark level almost everywhere, and its lights: kept (a person still looks at it).
    night = [{**_frame(0.04, p99=0.7, flat=0.95, px=bytes(((i * 3 + k) % 256) for i in range(2304))), "median": 0.03} for k in range(6)]
    assert cameras.picture_problem(night) is None
    assert "unchanging" in cameras.picture_problem([_frame(0.4, flat=0.3, px=lights)] * 6)
    moving = [_frame(0.4, flat=0.3, px=bytes(((i + 5 * k) % 256) for i in range(2304))) for k in range(6)]
    assert cameras.picture_problem(moving) is None


def test_the_caption_says_what_the_picture_is_and_never_more():
    base = {"place": "I-10 at I-110", "credit": "Caltrans", "tz": "America/Los_Angeles", "media": "clip",
            "freshness": "recorded", "captured_from": "2026-12-24T22:04:40Z", "captured_to": "2026-12-24T22:05:00Z"}
    assert visuals.camera_caption(base, NOW) == ("I-10 at I-110", "Caltrans · Recorded 24 Dec, 14:05 PST")
    near = {**base, "freshness": "near-live", "captured_to": (NOW - timedelta(minutes=6, seconds=20)).isoformat()}
    assert visuals.camera_caption(near, NOW)[1] == "Caltrans · Near-live · 6 min ago"
    assert visuals.camera_caption({**near, "approximate": True}, NOW)[1] == "Caltrans · Near-live · about 6 min ago"
    assert visuals.camera_caption({**near, "captured_to": NOW.isoformat()}, NOW)[1].endswith("under a minute ago")
    tl = {**base, "media": "timelapse", "captured_from": "2026-12-24T14:00:00Z", "captured_to": "2026-12-24T17:00:00Z"}
    assert visuals.camera_caption(tl, NOW)[1] == "Caltrans · Time-lapse · 24 Dec, 06:00–09:00 PST"
    tfl = {**base, "credit": "Powered by TfL Open Data", "tz": "Europe/London", "media": "still"}
    assert visuals.camera_caption(tfl, NOW)[1] == "Powered by TfL Open Data · Still · 24 Dec, 22:05 GMT"


def _lib(tmp_path: Path, assets: dict, rotation=None, programme=None) -> visuals.Library:
    clips = tmp_path / "clips"
    clips.mkdir(exist_ok=True)
    doc = {"assets": {}, "collections": {}, "programme": programme or {}}
    for aid, extra in assets.items():
        f = clips / f"{aid}.mp4"
        f.write_bytes(aid.encode())
        doc["assets"][aid] = {"file": f"clips/{aid}.mp4", "sha256": acquire.sha256(f), "approved": True,
                              "photosensitive_safe": True, "flashes_per_s": 0.1, "provenance": {"source": "cal"},
                              "rights": {"uses": ["live"], "destinations": ["twitch"], "expires": "2027-12-31T00:00:00Z",
                                         "credit_required": True, "commercial": True}, **extra}
    (tmp_path / "library.json").write_text(json.dumps(doc))
    if rotation is not None:
        (tmp_path / "rotation.json").write_text(rotation if isinstance(rotation, str) else json.dumps(rotation))
    lib = visuals.Library(tmp_path / "library.json", flash_policy="warn")
    lib.captions_ok = True
    lib.bar_ok = True               # the engine's state with the bar on (a stock clip's required credit can show)
    return lib


CAM = {"source": "cal", "camera_id": "D7-1", "media": "clip", "freshness": "recorded", "place": "x", "credit": "Caltrans",
       "captured_from": "2026-12-24T22:04:40Z", "captured_to": "2026-12-24T22:05:00Z", "tz": "America/Los_Angeles"}


def test_engine_rules_for_camera_pictures(tmp_path):
    near = {**CAM, "freshness": "near-live", "fresh_until": (NOW + timedelta(minutes=10)).isoformat()}
    lib = _lib(tmp_path, {"rec": {"camera": CAM}, "near": {"camera": near},
                          "old": {"camera": {**near, "fresh_until": (NOW - timedelta(seconds=1)).isoformat()}},
                          "repl": {"camera": near, "superseded": True}, "notime": {"camera": {**CAM, "captured_to": None}},
                          "plain": {}})
    el = lambda aid: lib.assets[aid].eligibility("twitch", NOW)
    assert el("rec") is None and el("near") is None and el("plain") is None
    assert el("old") == "near-live picture too old to air"
    assert el("repl") == "a newer capture of this camera replaced it"
    assert el("notime") == "no capture time recorded"
    lib.captions_ok = False                       # Clean picture: the caption cannot be shown, so the picture cannot air
    assert "cannot be shown" in el("rec") and el("plain") is None
    lib.captions_ok = True
    lib.edit("cameras", None, "off", "test", destination="twitch", now=NOW)        # the camera switch
    assert lib.cameras_on is False and el("rec") == "camera feeds are switched off" and el("plain") is None
    assert json.loads((tmp_path / "rotation.json").read_text())["cameras"] == "off"
    lib.edit("cameras", None, "on", "test", destination="twitch", now=NOW)
    assert lib.cameras_on and el("rec") is None
    with pytest.raises(visuals.Refused):
        lib.edit("cameras", None, "maybe", "test")


def test_camera_switch_fails_closed(tmp_path):
    lib = _lib(tmp_path, {"rec": {"camera": CAM}}, rotation="{not json")
    assert lib.cameras_on is False and "camera feeds off" in lib.rotation_error
    assert cameras.cameras_switched_on(tmp_path) is False                  # the refresh worker reads the same switch
    (tmp_path / "b").mkdir()
    lib2 = _lib(tmp_path / "b", {"rec": {"camera": CAM}}, programme={"cameras": "off"})     # the library's default: off
    assert lib2.cameras_on is False and cameras.cameras_switched_on(tmp_path / "b") is False


def test_approving_a_near_live_capture_retires_the_older_ones(tmp_path):
    lib = tmp_path / "library.json"
    cap = lambda t: {"provenance": {"source": "cal"}, "approved": False, "sha256": "s" + t,
                     "camera": {**CAM, "freshness": "near-live", "captured_to": t}}
    lib.write_text(json.dumps({"assets": {"a": cap("2026-12-24T22:00:00Z"), "b": cap("2026-12-24T22:02:00Z"),
                                          "c": cap("2026-12-24T22:04:00Z"), "other": {**cap("2026-12-24T21:00:00Z"),
                                          "camera": {**CAM, "camera_id": "D7-2", "freshness": "near-live"}}}}))
    ok = lambda aid: acquire.review(lib, aid, "approve", "t", seen_sha256=json.loads(lib.read_text())["assets"][aid]["sha256"])
    assert ok("a") and ok("c")
    d = json.loads(lib.read_text())["assets"]
    assert d["a"].get("superseded") and d["b"].get("superseded") and not d["c"].get("superseded")
    assert not d["other"].get("superseded")                       # another camera is untouched
    assert ok("b")                                                # an older one approved later: replaced at once
    assert json.loads(lib.read_text())["assets"]["b"]["superseded"] is True


def test_retention_keeps_the_newest_and_never_what_could_be_on_air(tmp_path):
    (tmp_path / "clips").mkdir()
    (tmp_path / "previews").mkdir()
    (tmp_path / "sources.json").write_text(json.dumps({"sources": []}))
    assets = {}
    for i in range(6):
        aid = f"cap{i}"
        (tmp_path / "clips" / f"{aid}.mp4").write_bytes(b"x" * 1000)
        assets[aid] = {"file": f"clips/{aid}.mp4", "provenance": {"source": "cal"}, "approved": i >= 4,
                       "camera": {**CAM, "freshness": "near-live", "captured_to": f"2026-12-24T22:0{i}:00Z",
                                  "fresh_until": "2099-01-01T00:00:00Z"}}
    assets["cap0"]["rejected"] = True
    assets["cap1"]["camera"]["fresh_until"] = "2020-01-01T00:00:00Z"        # too old for near-live
    (tmp_path / "library.json").write_text(json.dumps({"assets": assets}))
    lw = cameras.LiveWorker(tmp_path / "library.json", engine_state_url=None, keep=2, log=lambda *a: None)
    removed = lw.retain(NOW.timestamp())
    left = set(json.loads((tmp_path / "library.json").read_text())["assets"])
    assert left == {"cap4", "cap5"} and removed == 4
    assert not (tmp_path / "clips" / "cap0.mp4").exists() and (tmp_path / "clips" / "cap5.mp4").exists()


def test_a_grant_must_allow_what_is_done_with_the_pictures():
    src = {"id": "cal", "grant": {"transform": ["record"]}}
    cameras.needs(src, "record")
    for what in ("still_hold", "timelapse", "process"):
        with pytest.raises(acquire.Refused):
            cameras.needs(src, what)
    with pytest.raises(acquire.Refused):
        cameras.needs({"id": "x", "grant": {}}, "record")          # default: nothing


def test_a_camera_capture_is_approved_only_by_someone_who_played_all_of_it(tmp_path):
    lib = tmp_path / "library.json"
    lib.write_text(json.dumps({"assets": {"cap": {"provenance": {"source": "cal"}, "approved": False, "sha256": "abc",
                                                  "camera": CAM}, "loop": {"provenance": {"source": "x"}, "approved": False}}}))
    assert not acquire.review(lib, "cap", "approve", "t")                                 # nothing played
    assert not acquire.review(lib, "cap", "approve", "t", seen_sha256="other")            # not this capture
    assert not acquire.review(lib, "cap", "approve", "staff", seen_sha256="abc", via="portal")   # one still, not all of it
    assert acquire.review(lib, "cap", "reject", "staff", via="portal")                     # rejecting needs nothing
    assert acquire.review(lib, "cap", "approve", "t", seen_sha256="abc")
    assert acquire.review(lib, "loop", "approve", "t")                                     # other clips as before


def test_camera_times_never_raise_and_fail_closed(tmp_path):
    lib = _lib(tmp_path, {"nozone": {"camera": {**CAM, "captured_from": "2026-12-24T10:00:00"}},
                          "garbage": {"camera": {**CAM, "captured_to": "soon"}},
                          "tl-near": {"camera": {**CAM, "media": "timelapse", "freshness": "near-live",
                                                 "fresh_until": (NOW + timedelta(hours=1)).isoformat()}},
                          "nocredit": {"camera": CAM, "rights": {"uses": ["live"], "destinations": ["twitch"],
                                                                 "expires": "2027-12-31T00:00:00Z", "credit_required": False,
                                                                 "commercial": True}},
                          "noncommercial": {"camera": CAM, "rights": {"uses": ["live"], "destinations": ["twitch"],
                                                                      "expires": "2027-12-31T00:00:00Z"}}})
    el = lambda aid: lib.assets[aid].eligibility("twitch", NOW)
    assert el("nozone") == "no capture time recorded" and el("garbage") == "no capture time recorded"
    assert el("tl-near") == "near-live picture too old to air"          # a time-lapse is never near-live
    assert el("nocredit") is None
    assert el("noncommercial") == "its grant does not allow commercial use"      # checked on air too, not only at fetch
    lib.captions_ok = False
    assert "cannot be shown" in el("nocredit")      # no credit needed, but the caption (what and when) still is
    # The caption itself never raises, whatever the entry holds.
    assert visuals.camera_caption({"place": "x", "credit": "y", "captured_to": "soon", "tz": "Nowhere/Never"}, NOW) == ("x", "y")
    assert cameras.parse_time("2026-12-24T10:00:00") is None and cameras.parse_time("2026-12-24T10:00:00Z") is not None


def test_engine_and_worker_read_the_camera_switch_the_same_way(tmp_path):
    def setup(rotation, programme):
        d = tmp_path / str(len(list(tmp_path.iterdir())))
        d.mkdir()
        lib = _lib(d, {"rec": {"camera": CAM}}, rotation=rotation, programme=programme)
        return lib.cameras_on, cameras.cameras_switched_on(d)
    for rotation, programme, want in ((None, {}, True), ({"cameras": "off"}, {}, False), (None, {"cameras": False}, False),
                                      (None, {"cameras": "off"}, False), ({"cameras": "on"}, {"cameras": "off"}, True),
                                      ({"assets": {"x": {"weight": 9}}, "cameras": "on"}, {}, False)):
        assert setup(rotation, programme) == (want, want), (rotation, programme)


def test_the_camera_switch_is_not_on_the_undo_stack(tmp_path):
    lib = _lib(tmp_path, {"rec": {"camera": CAM}, "plain": {}})
    lib.edit("weight", "plain", 2, "t", destination="twitch", now=NOW)
    lib.edit("cameras", None, "off", "t", destination="twitch", now=NOW)
    lib.undo("t", destination="twitch", now=NOW)                    # undoes the weight, never the switch
    assert lib.cameras_on is False and lib.assets["plain"].weight == 1


def test_retention_with_the_engine_playing_and_unreachable(tmp_path):
    (tmp_path / "clips").mkdir()
    (tmp_path / "previews").mkdir()
    (tmp_path / "sources.json").write_text(json.dumps({"sources": []}))
    def build():
        assets = {}
        for i in range(5):
            aid = f"cap{i}"
            (tmp_path / "clips" / f"{aid}.mp4").write_bytes(b"x" * 1000)
            assets[aid] = {"file": f"clips/{aid}.mp4", "provenance": {"source": "cal"}, "approved": i == 0,
                           "camera": {**CAM, "freshness": "near-live", "captured_to": f"2026-12-24T22:0{i}:00Z",
                                      "fresh_until": "2099-01-01T00:00:00Z"}}
        assets["cap1"]["rejected"] = True
        (tmp_path / "library.json").write_text(json.dumps({"assets": assets}))
    left = lambda: set(json.loads((tmp_path / "library.json").read_text())["assets"])
    lw = cameras.LiveWorker(tmp_path / "library.json", engine_state_url=None, keep=2, log=lambda *a: None)
    # The approved one is the oldest: it is the camera's picture on air, so it stays; keep counts it.
    build(); lw._engine_pins = lambda: set(); lw.retain(NOW.timestamp())
    assert left() == {"cap0", "cap4"}
    # What the engine has queued is never removed.
    build(); lw._engine_pins = lambda: {"cap2"}; lw.retain(NOW.timestamp())
    assert left() == {"cap0", "cap4", "cap2"}
    # The engine cannot be asked: what cannot be on air still goes (no unbounded growth); approved ones stay.
    build(); lw._engine_pins = lambda: None; lw.retain(NOW.timestamp())
    assert left() == {"cap0", "cap4"}


def test_camera_grants_must_allow_commercial_use():
    """CLUB66 is commercial (Director, 24 Dec): unset or false means refused, before anything is fetched."""
    item = {"id": "x"}
    for grant in ({}, {"commercial": False}, {"commercial": "yes"}):
        with pytest.raises(acquire.Refused, match="commercial"):
            cameras.check_item({"id": "s", "status": "approved_source", "grant": grant}, item)
    cameras.check_item({"id": "s", "status": "approved_source", "grant": {"commercial": True}}, item)


def test_the_refresh_worker_keeps_to_its_cpu_ceiling(tmp_path):
    """Over its share of a core (averaged over 10 min), a due camera waits: nothing is fetched."""
    (tmp_path / "sources.json").write_text(json.dumps({"sources": [
        {"id": "cal", "creator": "C", "status": "approved_source", "adapter": "camera_still", "delivery_hosts": ["127.0.0.1"],
         "grant": {"commercial": True, "transform": ["still_hold"]},
         "items": [{"id": "x", "url": "http://127.0.0.1:9/never", "near_live": True}]}]}))
    (tmp_path / "library.json").write_text(json.dumps({"assets": {}, "programme": {"stills": "on"}}))   # stills stand in for any camera here
    lw = cameras.LiveWorker(tmp_path / "library.json", engine_state_url=None, cpu_budget=0.25, log=lambda *a: None)
    import time as _t
    monkey_disk = lambda base: None                          # the disk here is not what this test is about
    cameras_check_disk, cameras.check_disk = cameras.check_disk, monkey_disk
    try:
        lw._cpu = [(_t.monotonic(), 200.0)]                  # 200 s of CPU in the last 10 min: a third of a core
        rep = lw.tick()
        assert rep.get("deferred") == 1 and rep["failed"] == [] and "last_try" not in lw.state["items"].get("cal:x", {})
        assert lw.state["items"]["cal:x"]["deferred_since"]
        lw._cpu = []
        rep = lw.tick()                                      # under the ceiling: tried (refused: plain http, not test mode)
        assert rep.get("deferred") is None and any("not https" in f for f in rep["failed"])
        assert "deferred_since" not in lw.state["items"]["cal:x"]
        # The window is kept across a restart (saved by wall time, read back on the monotonic clock).
        lw._cpu = [(_t.monotonic(), 200.0)]
        lw.save()
        lw2 = cameras.LiveWorker(tmp_path / "library.json", engine_state_url=None, cpu_budget=0.25, log=lambda *a: None)
        assert 0.3 < lw2.cpu_share() < 0.35
    finally:
        cameras.check_disk = cameras_check_disk


def test_under_the_cpu_ceiling_every_camera_gets_its_turn(tmp_path, monkeypatch):
    """The most overdue camera goes first, so no camera is starved by the ones listed before it (review, 24 Dec)."""
    import time as _t
    srcs = [{"id": f"c{i}", "creator": "C", "status": "approved_source", "adapter": "camera_still", "delivery_hosts": ["x"],
             "grant": {"commercial": True, "transform": ["still_hold"]},
             "items": [{"id": "x", "url": "https://x/s.jpg", "near_live": True, "refresh_s": 60}]} for i in range(5)]
    (tmp_path / "sources.json").write_text(json.dumps({"sources": srcs}))
    (tmp_path / "library.json").write_text(json.dumps({"assets": {}, "programme": {"stills": "on"}}))   # stills stand in for any camera here
    clock = [1000.0]
    lw = cameras.LiveWorker(tmp_path / "library.json", engine_state_url=None, cpu_budget=0.25, log=lambda *a: None,
                            clock=lambda: clock[0])
    taken = []
    monkeypatch.setattr(cameras, "check_disk", lambda base: None)

    def fake_capture(w, src, item, near_live=False, previous=None, abort=None):
        taken.append(src["id"])
        lw._cpu.append((_t.monotonic(), 150.0))              # each capture "costs" enough that only one fits per round
        return 1, 0, {}
    monkeypatch.setattr(cameras, "capture", fake_capture)
    for _ in range(10):
        lw._cpu = []
        lw.tick()
        clock[0] += 61
    assert set(taken) == {f"c{i}" for i in range(5)}, taken          # every camera captured
    assert max(taken.count(f"c{i}") for i in range(5)) - min(taken.count(f"c{i}") for i in range(5)) <= 1


def test_no_capture_when_the_disk_is_low(tmp_path, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": 500 * 1024 ** 2})())
    with pytest.raises(acquire.Refused, match="disk low"):
        cameras.check_disk(tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": 50 * 1024 ** 3})())
    cameras.check_disk(tmp_path)


def test_a_collection_can_name_a_camera_and_follow_its_current_capture(tmp_path):
    near = lambda t, **kw: {"camera": {**CAM, "freshness": "near-live", "captured_to": t,
                                       "fresh_until": (NOW + timedelta(minutes=10)).isoformat()}, **kw}
    lib = _lib(tmp_path, {"a": near("2026-12-24T22:00:00Z"), "b": near("2026-12-24T22:04:00Z"),
                          "c": near("2026-12-24T22:05:00Z", approved=False), "plain": {}})
    lib.collections = {"cams": {"label": "Cameras", "items": ["camera:cal/D7-1", "plain"], "shuffle": False}}
    sel = visuals.Selector(lib, "twitch")
    assert lib.resolve("camera:cal/D7-1", "twitch", NOW) == "b"          # newest that may air (c is not approved)
    assert sel.from_collection("cams", NOW).asset == "b" and sel.from_collection("cams", NOW).asset == "plain"
    lib.assets["b"].superseded = True                                       # replaced: the camera's next best
    assert lib.resolve("camera:cal/D7-1", "twitch", NOW) == "a"
    lib.cameras_on = False                                                  # switched off: nothing for the camera
    assert lib.resolve("camera:cal/D7-1", "twitch", NOW) == "camera:cal/D7-1"
    assert sel.from_collection("cams", NOW).asset == "plain"


def test_a_crop_keeps_most_of_the_picture_and_needs_the_grant():
    """Director, 31 Dec ("do it"): GOES-West with NOAA's stamped emblem and caption strip cropped off."""
    src = {"id": "goes", "grant": {"transform": ["still_hold", "crop"]}, "camera": {"crop": {"y": 0.34, "h": 0.5625}}}
    assert cameras.crop_for(src, {}) == {"x": 0, "y": 0.34, "w": 1, "h": 0.5625}
    assert cameras.crop_for(src, {"crop": {"x": 0.1, "w": 0.9}}) == {"x": 0.1, "y": 0, "w": 0.9, "h": 1}   # the item's own
    assert cameras.crop_for({"id": "x", "grant": {}}, {}) is None                                         # none asked for
    with pytest.raises(acquire.Refused, match="does not allow cropping"):
        cameras.crop_for({**src, "grant": {"transform": ["still_hold"]}}, {})                            # default deny
    for bad in ({"h": 0.4}, {"y": 0.6, "h": 0.5}, {"x": "left"}, {"w": 1.2}, ["x"]):
        with pytest.raises(acquire.Refused):
            cameras.crop_for({**src, "camera": {"crop": bad}}, {})


def test_the_crop_takes_the_operators_strip_off_stills_and_time_lapses(tmp_path):
    import shutil, subprocess
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg missing")
    from PIL import Image
    im = Image.new("RGB", (400, 400), (20, 40, 120)); im.paste((255, 255, 255), (0, 360, 400, 400))   # a white strip below
    still = tmp_path / "s.jpg"; im.save(still)
    box = {"x": 0, "y": 0, "w": 1, "h": 0.9}
    def look(f):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True)
        w, h = (int(v) for v in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                "stream=width,height", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip().split(","))
        return w, h, max(r.stdout[-w * 3:])                     # the brightest value on the bottom row
    cameras.still_to_clip(still, 4, tmp_path / "held.mp4", box)
    w, h, top = look(tmp_path / "held.mp4")
    assert (w, h) == (400, 360) and top < 200                    # the strip is gone
    frames = []
    for k in range(6):
        f = tmp_path / f"f{k}.jpg"; im.save(f); frames.append(f)
    (tmp_path / "td").mkdir()
    cameras.assemble_timelapse(frames, 8, tmp_path / "tl.mp4", tmp_path / "td", box)
    assert look(tmp_path / "tl.mp4")[:2] == (400, 360)


def test_a_camera_credit_is_micro_meta():
    """Director, 31 Dec: "the date and time of the clips should be micro meta", then "this is huge onscreen". In the
    2027 looks the whole credit is micro meta: two stepped tabs, the place, then the credit with the date and time.
    As first drawn it was 673 x 112 px."""
    from club66_engine import cards27
    assert cards27.split_when("NOAA/NESDIS STAR · Still · 15 min ago") == ("NOAA/NESDIS STAR", "Still · 15 min ago")
    assert cards27.split_when("A · B · Time-lapse · 24 Dec, 06:00–09:00 PST") == ("A · B", "Time-lapse · 24 Dec, 06:00–09:00 PST")
    assert cards27.split_when("Recorded 24 Dec, 14:05 PST") == ("", "Recorded 24 Dec, 14:05 PST")
    assert cards27.split_when("Caltrans") == ("Caltrans", "")
    assert cards27.MICRO[1] < cards27.LABEL[1] and cards27.MICRO[2] <= 0          # small, and not tracked open
    assert cards27.MICRO_PAD[0] < cards27.PAD_Y and cards27.MICRO_PAD[1] < cards27.PAD_X   # tabs that hug micro type
    for style in ("fog", "window", "spectrum"):
        im = cards27.render_camera27("Southern California from space", "NOAA/NESDIS STAR · Still · 15 min ago", style)
        b = im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
        assert b[2] - b[0] <= 480 and b[3] - b[1] <= 64, (style, b)                  # was 673 x 112, then 503 x 96
        a = im.getchannel("A")
        ys = [y for y in range(im.height) if a.getpixel((40, y)) > 200]
        bands = sum(1 for k, y in enumerate(ys) if k == 0 or y != ys[k - 1] + 1)
        assert bands in (1, 2), (style, bands)                                       # two tabs (one where they touch)


def test_no_stills_on_air_unless_the_library_turns_them_on(tmp_path):
    """Director, 1 Jan 2027: "i don't want stills on air". A camera's held still is refused at air time; a time-lapse
    made from stills moves, so it airs; "stills": "on" in the library's programme is the only way back."""
    still = {**CAM, "media": "still"}
    lib = _lib(tmp_path, {"still": {"camera": still}, "tl": {"camera": {**CAM, "media": "timelapse"}}, "clip": {"camera": CAM}})
    el = lambda aid: lib.assets[aid].eligibility("twitch", NOW)
    assert el("still") == "stills don't go on air" and el("tl") is None and el("clip") is None
    on = _lib(tmp_path / "on", {"still": {"camera": still}}, programme={"stills": "on"}) if (tmp_path / "on").mkdir() is None else None
    assert on.assets["still"].eligibility("twitch", NOW) is None
    # and the refresh worker does not fetch what cannot air
    V = tmp_path / "w"; V.mkdir()
    (V / "library.json").write_text(json.dumps({"assets": {}, "collections": {}, "programme": {}}))
    src = lambda sid, adapter: {"id": sid, "status": "approved_source", "adapter": adapter, "items": [{"id": "i", "near_live": True}]}
    (V / "sources.json").write_text(json.dumps({"sources": [src("s", "camera_still"), src("q", "still_sequence"), src("h", "hls_clip")]}))
    lw = cameras.LiveWorker(V / "library.json", log=lambda *a: None)
    assert sorted(s["id"] for s, _ in lw.items()) == ["h", "q"]
    (V / "library.json").write_text(json.dumps({"assets": {}, "collections": {}, "programme": {"stills": "on"}}))
    assert sorted(s["id"] for s, _ in lw.items()) == ["h", "q", "s"]
