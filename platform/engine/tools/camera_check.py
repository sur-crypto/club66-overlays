"""Camera feeds end to end with fixture cameras on loopback (geographic spec V0.2: Phase 1 and Phase 3, development).

    python3.12 platform/engine/tools/camera_check.py <work dir> [--soak SECONDS]

No real camera is contacted: a local fixture server plays the operators (a live HLS stream with a moving window and
its own clock, a recorded one, renditions, stills with Last-Modified, a TfL-style clip on a shared host, an operator
time-lapse), and every failure the spec lists (offline camera, 404, stale, placeholder, black, flat, frozen, oversized,
off-host and off-path redirects, encrypted, broken stream). Phase 1: one batch (at most 12 clips, a fresh library,
nothing approved). Phase 3: the near-live worker's schedule, backoff, frozen still, retention, replacement on approval,
CLUB66's own time-lapse from stills, and the camera switch. Then the engine: a camera picture on air with its credit,
off at once for Clean picture, the camera switch and the freshness ceiling; a flashing camera clip never airs under
the block policy; the caption's contrast over the captures and white.
"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from club66_engine import acquire, cameras  # noqa: E402

WORK = Path(sys.argv[1]).resolve()
SOAK = int(sys.argv[sys.argv.index("--soak") + 1]) if "--soak" in sys.argv else 0
shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir(parents=True)
FX = WORK / "fixture"
FX.mkdir()
PORT, DEAD, ENGINE = 8791, 8792, 8735
B = f"http://127.0.0.1:{PORT}"
ok = True
results = []


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    results.append({"ok": bool(cond), "name": name, "detail": str(detail)[:300]})
    print(("PASS " if cond else "FAIL ") + name + (f"  [{str(detail)[:240]}]" if detail else ""), flush=True)


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


# ---------------------------------------------------------------- fixture media (synthetic: no real camera picture)
lanes = ",".join(f"drawbox=x='mod(t*{200 + 70 * i}+{i * 300},1280)':y={380 + i * 40}:w=26:h=10:color=0xfff2cc:t=fill"
                 for i in range(5))
night = f"color=c=0x0a0c12:s=1280x720:r=15,{lanes},noise=alls=6:allf=t"
ff("-f", "lavfi", "-i", night, "-t", "40", "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p",
   "-f", "hls", "-hls_time", "2", "-hls_list_size", "0", "-hls_segment_filename", str(FX / "seg%03d.ts"), str(FX / "all.m3u8"))
SEGS = sorted(FX.glob("seg*.ts"))
day = "gradients=s=1280x720:c0=0x8fb6e0:c1=0xdfe8f2:speed=0.001:d=1,drawbox=y=430:h=290:color=0x5a5e66:t=fill"
ff("-f", "lavfi", "-i", day, "-frames:v", "1", str(FX / "day.jpg"))
ff("-f", "lavfi", "-i", f"{night}", "-frames:v", "1", str(FX / "night.jpg"))
ff("-f", "lavfi", "-i", "color=c=0x020202:s=320x260", "-frames:v", "1", str(FX / "black.jpg"))
ff("-f", "lavfi", "-i", "color=c=0x6b6b6b:s=320x260,drawbox=x=120:y=120:w=80:h=14:color=0x303030:t=fill", "-frames:v", "1", str(FX / "flat.jpg"))
ff("-f", "lavfi", "-i", "testsrc2=s=320x260", "-frames:v", "1", str(FX / "placeholder.jpg"))     # the operator's own card
for k in range(12):         # one camera's stills over time, for CLUB66's own time-lapse
    ff("-f", "lavfi", "-i", day + f",drawbox=x={40 + k * 90}:y=520:w=60:h=24:color=0xffffff:t=fill", "-frames:v", "1",
       str(FX / f"seq{k:02d}.jpg"))
ff("-f", "lavfi", "-i", "testsrc=s=352x288:r=25:d=10", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
   str(FX / "jamcam.mp4"))                                                                       # TfL-like 352x288
ff("-f", "lavfi", "-i", day.replace(":d=1", ":d=12") + ",drawbox=x='t*80':y=500:w=60:h=30:color=white:t=fill", "-t", "12",
   "-r", "4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(FX / "timelapse.mp4"))   # HPWREN-like
ff("-f", "lavfi", "-i", day.replace(":d=1", ":d=12") + ",drawbox=x='900-t*60':y=470:w=90:h=40:color=0xffeeaa:t=fill", "-t", "12",
   "-r", "4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(FX / "timelapse2.mp4"))  # another window
# Emergency lights washing the scene: red and blue alternating at 5 Hz over most of the picture (a flashing picture a
# camera can show). Over half the screen: well above the WCAG flash-area threshold (about 11%); a small light is not.
ff("-f", "lavfi", "-i", "color=c=0x0a0c12:s=1280x720:r=30:d=20", "-vf",
   "drawbox=x=190:y=80:w=900:h=560:color=0xff1010:t=fill:enable='lt(mod(t\\,0.2)\\,0.1)',"
   "drawbox=x=190:y=80:w=900:h=560:color=0x1030ff:t=fill:enable='gte(mod(t\\,0.2)\\,0.1)'",
   "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p",
   "-f", "hls", "-hls_time", "2", "-hls_list_size", "0", "-hls_segment_filename", str(FX / "fl%03d.ts"), str(FX / "fl.m3u8"))
FLS = sorted(FX.glob("fl*.ts"))
PLACEHOLDER_SHA = acquire.sha256(FX / "placeholder.jpg")
T0 = time.time()
hits: dict[str, int] = {}
seq_n = [0]


SHIFT = [0.0]           # the near-live part advances the fixture's clock with the worker's own


def live_playlist(segs, pdt=True, window=5, target=2, relative=False, ahead_s=0):
    k = int((time.time() + SHIFT[0] - T0) / 2) + window
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{target}", f"#EXT-X-MEDIA-SEQUENCE:{k - window}"]
    now = time.time()
    for n in range(k - window, k):
        if pdt:      # the live edge at real time (SHIFT moves the content on, never the clock), plus any skew under test
            at = now - (k - n) * 2 + ahead_s
            lines.append("#EXT-X-PROGRAM-DATE-TIME:" + datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z"))
        # relative: names beside the playlist, as Wowza-style servers (Caltrans) publish them
        lines += ["#EXTINF:2.0,", segs[n % len(segs)].name if relative else f"/seg/{segs[n % len(segs)].name}"]
    return "\n".join(lines) + "\n"


def vod(names, disc_at=None, key=False, target=2):
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{target}", "#EXT-X-MEDIA-SEQUENCE:0",
             "#EXT-X-PROGRAM-DATE-TIME:" + datetime.fromtimestamp(T0 - 3600, timezone.utc).isoformat().replace("+00:00", "Z")]
    if key:
        lines.append('#EXT-X-KEY:METHOD=AES-128,URI="/key.bin"')
    for i, n in enumerate(names):
        if disc_at is not None and i == disc_at:
            lines.append("#EXT-X-DISCONTINUITY")
        lines += [f"#EXTINF:{target}.0,", n]
    return "\n".join(lines + ["#EXT-X-ENDLIST"]) + "\n"


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body: bytes, ct: str, lm: float | None = None, code: int = 200, headers=()):
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        if lm is not None:
            self.send_header("Last-Modified", format_datetime(datetime.fromtimestamp(lm, timezone.utc), usegmt=True))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        hits[p] = hits.get(p, 0) + 1
        m3u = "application/vnd.apple.mpegurl"
        seg_names = [f"/seg/{s.name}" for s in SEGS]
        routes = {
            "/cal/live.m3u8": lambda: self.send(live_playlist(SEGS).encode(), m3u),
            "/cal/nopdt.m3u8": lambda: self.send(live_playlist(SEGS, pdt=False).encode(), m3u),
            "/cal/D7/CCTV-1.stream/playlist.m3u8": lambda: self.send(
                b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720\nchunklist_w1.m3u8\n", m3u),
            "/cal/D7/CCTV-1.stream/chunklist_w1.m3u8": lambda: self.send(live_playlist(SEGS, relative=True).encode(), m3u),
            "/cal/ahead.m3u8": lambda: self.send(live_playlist(SEGS, ahead_s=3600).encode(), m3u),
            "/cal/master.m3u8": lambda: self.send(("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\n/cal/nopdt.m3u8\n"
                                                   "#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720\n/cal/live.m3u8\n"
                                                   "#EXT-X-STREAM-INF:BANDWIDTH=20000000,RESOLUTION=3840x2160\n/cal/uhd.m3u8\n").encode(), m3u),
            "/cal/disc.m3u8": lambda: self.send(vod(seg_names[:10], disc_at=3).encode(), m3u),
            "/cal/enc.m3u8": lambda: self.send(vod(seg_names[:5], key=True).encode(), m3u),
            "/cal/offhost.m3u8": lambda: self.send(vod(["https://evil.example/seg000.ts"] * 5).encode(), m3u),
            "/cal/redirect.m3u8": lambda: self.send(vod(["/bounce.ts"] * 5).encode(), m3u),
            "/cal/long.m3u8": lambda: self.send(vod(seg_names[:3], target=30).encode(), m3u),
            "/cal/flash.m3u8": lambda: self.send(vod([f"/fl/{s.name}" for s in FLS]).encode(), m3u),
            "/cal/notm3u.m3u8": lambda: self.send(b"<html>camera page</html>", "text/html"),
            "/still/day.jpg": lambda: self.send((FX / "day.jpg").read_bytes(), "image/jpeg", time.time() - 60),
            "/still/night.jpg": lambda: self.send((FX / "night.jpg").read_bytes(), "image/jpeg", time.time() - 60),
            "/still/black.jpg": lambda: self.send((FX / "black.jpg").read_bytes(), "image/jpeg", time.time() - 60),
            "/still/flat.jpg": lambda: self.send((FX / "flat.jpg").read_bytes(), "image/jpeg", time.time() - 60),
            "/still/placeholder.jpg": lambda: self.send((FX / "placeholder.jpg").read_bytes(), "image/jpeg", time.time()),
            "/still/stale.jpg": lambda: self.send((FX / "day.jpg").read_bytes(), "image/jpeg", time.time() - 7200),
            "/still/future.jpg": lambda: self.send((FX / "day.jpg").read_bytes(), "image/jpeg", time.time() + 7200),
            "/still/notimage.jpg": lambda: self.send(b"<html>no</html>", "image/jpeg", time.time()),
            "/jamcams.tfl/00001.mp4": lambda: self.send((FX / "jamcam.mp4").read_bytes(), "video/mp4", time.time() - 300),
            "/jamcams.tfl/old.mp4": lambda: self.send((FX / "jamcam.mp4").read_bytes(), "video/mp4", time.time() - 7200),
            "/elsewhere/00001.mp4": lambda: self.send((FX / "jamcam.mp4").read_bytes(), "video/mp4", time.time()),
            "/hpwren/timelapse.mp4": lambda: self.send((FX / "timelapse.mp4").read_bytes(), "video/mp4", time.time() - 600),
            "/hpwren/timelapse2.mp4": lambda: self.send((FX / "timelapse2.mp4").read_bytes(), "video/mp4", time.time() - 600),
        }
        if p in routes:
            return routes[p]()
        if p == "/still/seq.jpg":          # a camera that updates every 100 s (Last-Modified advances per fetch)
            k = seq_n[0]
            seq_n[0] += 1
            return self.send((FX / f"seq{k % 12:02d}.jpg").read_bytes(), "image/jpeg", time.time() - 1500 + k * 100)
        if p == "/bounce.ts":
            return self.send(b"", "text/plain", code=302, headers=[("Location", "https://evil.example/seg.ts")])
        if p.startswith("/seg/") and (FX / p[5:]).exists():
            return self.send((FX / p[5:]).read_bytes(), "video/mp2t")
        if p.startswith("/cal/D7/CCTV-1.stream/seg") and (FX / p.rsplit("/", 1)[1]).exists():
            return self.send((FX / p.rsplit("/", 1)[1]).read_bytes(), "video/mp2t")
        if p.startswith("/fl/") and (FX / p[4:]).exists():
            return self.send((FX / p[4:]).read_bytes(), "video/mp2t")
        self.send(b"not found", "text/plain", code=404)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

# ---------------------------------------------------------------- registry and a fresh library
V = WORK / "visuals"
shutil.copytree(ROOT / "assets" / "visuals", V, ignore=shutil.ignore_patterns("library.json.bak*"))
(V / "blacklist.json").unlink(missing_ok=True)   # the check uses a CLUB66 loop as the non-camera picture (mechanics, not content)
doc = json.loads((V / "library.json").read_text())
doc["programme"]["dwell_s"] = 8
doc["programme"]["stills"] = "on"      # the check exercises the still pipeline too; on air stills are off by default (1 Jan 2027)
(V / "library.json").write_text(json.dumps(doc, indent=2))
before_clips = set(p.name for p in (V / "clips").iterdir())
G = lambda transform, credit, **kw: {"statement": "Fixture grant for the check (not a real operator)", "url": B + "/terms",
                                     "checked": "2026-12-24", "uses": ["live", "recording"], "destinations": ["recording"],
                                     "credit_required": True, "credit": credit, "transform": transform, "commercial": True, **kw}
H_ = ["127.0.0.1"]
it = lambda i, url, **kw: {"id": i, "url": B + url, "camera_id": i.upper(), "title": kw.pop("title", f"Fixture {i}"), **kw}
reg = {"sources": [
    {"id": "fx-cal", "creator": "Fixture Caltrans", "status": "approved_source", "adapter": "hls_clip", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["record"], "Fixture Caltrans"),
     "items": [it("live", "/cal/live.m3u8", title="I-10 at I-110 (fixture)", seconds=10),
               it("wowza", "/cal/D7/CCTV-1.stream/playlist.m3u8", seconds=6),
               it("nopdt", "/cal/nopdt.m3u8", seconds=6), it("master", "/cal/master.m3u8", seconds=6),
               it("disc", "/cal/disc.m3u8", seconds=20), it("enc", "/cal/enc.m3u8"), it("offhost", "/cal/offhost.m3u8"),
               it("redirect", "/cal/redirect.m3u8"), it("long", "/cal/long.m3u8"), it("notm3u", "/cal/notm3u.m3u8"),
               it("bytes", "/cal/live.m3u8", seconds=10, max_bytes=20_000), it("flash", "/cal/flash.m3u8", seconds=10),
               it("outage", "/cal/live.m3u8", in_service=False),
               {"id": "offline", "url": f"http://127.0.0.1:{DEAD}/x.m3u8", "camera_id": "OFF"}]},
    {"id": "fx-still", "creator": "Fixture stills", "status": "approved_source", "adapter": "camera_still", "delivery_hosts": H_,
     "camera": {"territory": "CA", "placeholders": [PLACEHOLDER_SHA]}, "grant": G(["still_hold", "timelapse"], "Fixture stills"),
     "items": [it("day", "/still/day.jpg", seconds=6), it("night", "/still/night.jpg", seconds=6), it("black", "/still/black.jpg"),
               it("flat", "/still/flat.jpg"), it("placeholder", "/still/placeholder.jpg"), it("stale", "/still/stale.jpg"),
               it("future", "/still/future.jpg"), it("notimage", "/still/notimage.jpg"), it("missing", "/still/missing.jpg")]},
    {"id": "fx-nostill", "creator": "Fixture record-only", "status": "approved_source", "adapter": "camera_still",
     "delivery_hosts": H_, "grant": G(["record"], "Fixture"), "items": [it("day2", "/still/day.jpg")]},
    {"id": "fx-tfl", "creator": "Fixture TfL", "status": "approved_source", "adapter": "camera_file",
     "delivery_hosts": ["127.0.0.1/jamcams.tfl/"], "camera": {"territory": "UK"},
     "grant": G(["record"], "Powered by TfL Open Data (fixture)", max_age_s=1800),
     "items": [it("jam", "/jamcams.tfl/00001.mp4", title="Tower Bridge (fixture)"), it("jamold", "/jamcams.tfl/old.mp4"),
               it("offpath", "/elsewhere/00001.mp4")]},
    {"id": "fx-hpwren", "creator": "Fixture HPWREN", "status": "approved_source", "adapter": "camera_file", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["record"], "Fixture HPWREN"),
     "items": [it("tl", "/hpwren/timelapse.mp4", media="timelapse", title="Mt Wilson looking south (fixture)",
                  window_from=(datetime.now(timezone.utc) - timedelta(hours=4)).isoformat(),
                  window_to=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat())]},
    {"id": "fx-noncommercial", "creator": "Non-commercial operator", "status": "approved_source", "adapter": "camera_still",
     "delivery_hosts": H_, "grant": G(["still_hold"], "Fixture", commercial=False), "items": [it("nc", "/still/day.jpg")]},
    {"id": "fx-held", "creator": "Held operator", "status": "pending", "adapter": "hls_clip", "delivery_hosts": H_,
     "grant": G(["record"], "x"), "items": [it("held", "/cal/live.m3u8")]},
]}
(V / "sources.json").write_text(json.dumps(reg, indent=2))

# ---------------------------------------------------------------- Phase 1: one batch, nothing approved
w = acquire.Worker(V / "library.json", test_loopback=True, budget_bytes=10 ** 12, log=lambda *a: None)
rep = w.run()
man = acquire.Manifest(V / "library.json")
caps = {a["camera"]["item"]: (aid, a) for aid, a in man.doc["assets"].items() if a.get("camera")}
refused = {r.split(":")[1]: r.split(":", 2)[2].strip() for r in rep["refused"]}
check("Phase 1 batch: the expected clips, at most 12, from a fresh library", set(caps) == {"live", "wowza", "nopdt", "master", "disc",
      "flash", "day", "night", "jam", "tl"} and len(caps) <= 12, sorted(caps))
check("relative addresses resolve beside their playlist (a Wowza-style .../CCTV-1.stream/ variant and chunklist)",
      caps["wowza"][1]["provenance"]["capture"]["playlist"].endswith("/cal/D7/CCTV-1.stream/chunklist_w1.m3u8"),
      caps["wowza"][1]["provenance"]["capture"].get("playlist"))
check("nothing from a camera is approved (no standing approval for unseen pictures)",
      not any(a.get("approved") for _, a in caps.values()) and all(a["provenance"]["approval"] == "awaiting review" for _, a in caps.values()))
live = caps["live"][1]["camera"]
check("live HLS: 10 s from the live edge, timed by the stream's own clock", caps["live"][1]["provenance"]["capture"]["seconds"] >= 9.5
      and live["time_source"].startswith("the stream's own clock") and not live["approximate"] and live["media"] == "clip"
      and live["freshness"] == "recorded" and live["territory"] == "CA" and live["tz"] == "America/Los_Angeles", live)
check("no program date-time: our fetch time, marked approximate", caps["nopdt"][1]["camera"]["approximate"] is True
      and caps["nopdt"][1]["camera"]["time_source"] == "our fetch time")
check("variants: the best rendition at or under 1080p and 8 Mb/s (720p, not 4K)",
      caps["master"][1]["provenance"]["capture"]["playlist"].endswith("/cal/live.m3u8"), caps["master"][1]["provenance"]["capture"])
check("a discontinuity splits the stream: the longest unbroken run is kept (7 segments, 14 s)",
      caps["disc"][1]["provenance"]["capture"]["segments"] == 7, caps["disc"][1]["provenance"]["capture"])
expect = {"enc": "encrypted", "offhost": "not an approved delivery host", "redirect": "not an approved delivery host",
          "long": "too long", "notm3u": "not an HLS playlist", "bytes": "byte limit", "outage": "out of service",
          "offline": "Connection refused", "black": "black picture", "flat": "flat, single-colour", "placeholder": "camera unavailable",
          "stale": "stale", "future": "in the future", "notimage": "not a camera still", "missing": "HTTP 404",
          "day2": "does not allow showing a held still", "jamold": "stale", "offpath": "outside the path approved",
          "nc": "does not allow commercial use"}
bad = {k: refused.get(k) for k, v in expect.items() if v.lower() not in (refused.get(k) or "").lower()}
check("every failure refused, for its own reason (offline, 404, stale, future-dated, placeholder, black, flat, encrypted, "
      "off-host and off-path, redirect, oversized, too-long segments, not a playlist, out of service, grant, non-commercial)", not bad, bad or "")
check("a held (pending) source is never fetched", "/cal/live.m3u8" in hits and not any(i["id"] == "held" and i.get("state")
      for s in json.loads((V / "sources.json").read_text())["sources"] for i in s["items"]))
night_ok = "night" in caps and "black" in refused
check("a night scene keeps its lights and is kept; a dark camera is refused", night_ok)
fl = caps["flash"][1]
check("emergency lights (red and blue at 5 Hz) are measured as flashing", fl["photosensitive_safe"] is False and fl["flashes_per_s"] >= 3,
      fl["photosensitive_check"])
x = caps["live"][1]
pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(V / x["file"])],
                               capture_output=True, text=True).stdout)["streams"]
check("normalised: H.264, 16:9, 30 fps, no audio; contact sheet and preview made",
      [s_["codec_type"] for s_ in pr] == ["video"] and pr[0]["codec_name"] == "h264" and pr[0]["width"] * 9 == pr[0]["height"] * 16
      and pr[0]["r_frame_rate"] == "30/1" and (V / "previews" / f"{caps['live'][0]}-sheet.jpg").exists()
      and (V / "previews" / f"{caps['live'][0]}.jpg").exists(), [(s_.get("width"), s_.get("height"), s_.get("r_frame_rate")) for s_ in pr])
tl = caps["tl"][1]["camera"]
check("operator time-lapse: its window recorded, a still held for its seconds, a TfL-style clip on a pinned shared host",
      tl["media"] == "timelapse" and caps["day"][1]["camera"]["media"] == "still" and 5.5 <= caps["day"][1]["duration_s"] <= 6.5
      and caps["jam"][1]["camera"]["tz"] == "Europe/London" and caps["jam"][1]["credit"] == "Powered by TfL Open Data (fixture)")
check("credit required and processing recorded from the grant (the booth reads rights.process)",
      all(a["rights"]["credit_required"] is True and a["rights"]["process"] is False for _, a in caps.values()))
check("CLUB66's own clips untouched", before_clips <= set(p.name for p in (V / "clips").iterdir()))

# ---------------------------------------------------------------- Phase 3: near-live worker
reg2 = json.loads((V / "sources.json").read_text())
reg2["sources"] += [
    {"id": "nl-cal", "creator": "Fixture Caltrans", "status": "approved_source", "adapter": "hls_clip", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["record"], "Fixture Caltrans", max_age_s=600),
     "items": [{"id": "edge", "url": B + "/cal/live.m3u8", "camera_id": "NL-1", "title": "PCH at Topanga (fixture)", "near_live": True,
                "refresh_s": 60, "seconds": 6},
               {"id": "down", "url": f"http://127.0.0.1:{DEAD}/x.m3u8", "camera_id": "NL-DOWN", "near_live": True, "refresh_s": 60},
               {"id": "ahead", "url": B + "/cal/ahead.m3u8", "camera_id": "NL-AHEAD", "near_live": True, "refresh_s": 60, "seconds": 6}]},
    {"id": "nl-hpwren", "creator": "Fixture HPWREN", "status": "approved_source", "adapter": "camera_file", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["record"], "Fixture HPWREN"),
     "items": [{"id": "tl", "url": B + "/hpwren/timelapse2.mp4", "camera_id": "NL-TL", "media": "timelapse", "near_live": True,
                "refresh_s": 60}]},
    {"id": "nl-still", "creator": "Fixture stills", "status": "approved_source", "adapter": "camera_still", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["still_hold"], "Fixture stills"),
     "items": [{"id": "frozen", "url": B + "/still/day.jpg", "camera_id": "NL-2", "near_live": True, "refresh_s": 60, "seconds": 5}]},
    {"id": "nl-seq", "creator": "Fixture stills", "status": "approved_source", "adapter": "still_sequence", "delivery_hosts": H_,
     "camera": {"territory": "CA"}, "grant": G(["still_hold", "timelapse"], "Fixture stills"),
     "items": [{"id": "seq", "url": B + "/still/seq.jpg", "camera_id": "NL-3", "title": "Griffith Park (fixture)", "near_live": True,
                "refresh_s": 60, "window_s": 600, "min_frames": 6, "fps": 8}]}]
(V / "sources.json").write_text(json.dumps(reg2, indent=2))
clock = [time.time()]
# The schedule test runs 12 refreshes back to back in real time, so it gets a whole core (the CPU ceiling would rightly
# make cameras wait); the soak below runs the worker at its default ceiling, a quarter of a core.
lw = cameras.LiveWorker(V / "library.json", engine_state_url=None, keep=2, test_loopback=True, log=lambda *a: None,
                        clock=lambda: clock[0], cpu_budget=1.0)
reps = []
for i in range(12):
    reps.append(lw.tick())
    clock[0] += 67            # past the refresh and its jitter (60 s +-10%): every camera is due at every tick
    SHIFT[0] += 67
st = lw.state["items"]
nl = {aid: a for aid, a in acquire.Manifest(V / "library.json").doc["assets"].items()
      if (a.get("camera") or {}).get("source", "").startswith("nl-")}
edge = sorted((a["camera"]["captured_to"], aid) for aid, a in nl.items() if a["camera"]["camera_id"] == "NL-1")
aud = [json.loads(x_) for x_ in (V / "acquisition.jsonl").read_text().splitlines()]
edge_tries = sum(1 for a_ in aud if a_.get("source") == "nl-cal" and a_.get("item") == "edge" and str(a_.get("result", "")).startswith("camera "))
check("near-live: a capture at each refresh (a repeat of the same bytes is a duplicate), each waiting for review; "
      "retention keeps the newest 2 of that camera",
      edge_tries == 12 and sum(r["captured"] for r in reps) >= 6 and len(edge) == 2 and all(nl[a]["camera"]["freshness"] == "near-live" and not nl[a]["approved"]
                                                                    for _, a in edge), (edge_tries, sum(r["captured"] for r in reps), edge))
fu = nl[edge[-1][1]]["camera"]
fetched_at = cameras.parse_time(nl[edge[-1][1]]["provenance"]["capture"].get("fetched"))
want_fu = min(cameras.parse_time(fu["captured_to"]), fetched_at or cameras.parse_time(fu["captured_to"])) + timedelta(seconds=600)
check("near-live freshness ceiling recorded (filmed + the operator's 10 min, never past fetched + 10 min)",
      abs((cameras.parse_time(fu["fresh_until"]) - want_fu).total_seconds()) < 1, fu)
check("a still that has not changed is refused (frozen camera), and the camera backs off",
      "has not updated" in st["nl-still:frozen"]["last_error"] and st["nl-still:frozen"]["failures"] >= 1, st["nl-still:frozen"])
dn = st["nl-cal:down"]
# Refresh 60 s, doubling from the first failure: tried at 0, ~2 min and ~6.7 min (ticks every 67 s), then waits 8 min.
check("an offline camera backs off, doubling (3 tries in 12 refreshes, then a wait of 60 s x 2^3)",
      dn["failures"] == 3 and dn["next_due"] - dn["last_try"] >= 60 * 2 ** 3 * 0.9, dn)
tls = [a for a in nl.values() if a["camera"]["camera_id"] == "NL-3"]
check("CLUB66's own time-lapse from one camera's stills (grant allows it): recorded, never near-live",
      len(tls) == 1 and tls[0]["camera"]["media"] == "timelapse" and tls[0]["camera"]["freshness"] == "recorded"
      and tls[0]["provenance"]["capture"]["stills"] >= 6, [t["provenance"].get("capture") for t in tls])
ah = [a for a in nl.values() if a["camera"]["camera_id"] == "NL-AHEAD"]
check("a stream clock an hour ahead is not trusted: our fetch time, approximate, and the ceiling from when we fetched it",
      ah and all(a["camera"]["approximate"] and "ahead" in a["camera"]["time_source"]
                 and (cameras.parse_time(a["camera"]["fresh_until"]) - datetime.now(timezone.utc)).total_seconds() < 601 for a in ah),
      [a["camera"].get("time_source") for a in ah])
tln = [a for a in nl.values() if a["camera"]["camera_id"] == "NL-TL"]
check("an operator time-lapse refreshed by the worker is never labelled near-live", tln and all(
      a["camera"]["freshness"] == "recorded" and a["camera"]["fresh_until"] is None for a in tln), [a["camera"]["freshness"] for a in tln])
sha_of = lambda aid: acquire.Manifest(V / "library.json").doc["assets"][aid]["sha256"]
appr = lambda aid: acquire.review(V / "library.json", aid, "approve", "check", seen_sha256=sha_of(aid))
newest, older = edge[-1][1], edge[0][1]
check("a camera capture cannot be approved without playing it whole (no checksum), nor from the portal",
      not acquire.review(V / "library.json", newest, "approve", "check")
      and not acquire.review(V / "library.json", newest, "approve", "staff", seen_sha256=sha_of(newest), via="portal"))
appr(older)
appr(newest)
d = acquire.Manifest(V / "library.json").doc["assets"]
check("approving the newer capture retires the older one in the same write", d[older].get("superseded") and not d[newest].get("superseded"))
lw.tick()
check("retention removes the replaced capture (file and entry)", older not in acquire.Manifest(V / "library.json").doc["assets"]
      and not (V / "clips" / f"{older}.mp4").exists())
# The camera switch stops a capture in the middle (a 20 s capture that has to wait for the live edge), and a one-off
# run fetches no camera at all while it is off.
reg3 = json.loads((V / "sources.json").read_text())
reg3["sources"].append({"id": "nl-abort", "creator": "Fixture Caltrans", "status": "approved_source", "adapter": "hls_clip",
                        "delivery_hosts": H_, "camera": {"territory": "CA"}, "grant": G(["record"], "Fixture Caltrans"),
                        "items": [{"id": "long", "url": B + "/cal/nopdt.m3u8", "camera_id": "NL-ABORT", "near_live": True,
                                   "refresh_s": 60, "seconds": 30}]})
(V / "sources.json").write_text(json.dumps(reg3, indent=2))
rot = V / "rotation.json"
def switch(v):
    d_ = json.loads(rot.read_text()) if rot.exists() else {}
    d_["cameras"] = v
    rot.write_text(json.dumps(d_))
lw_a = cameras.LiveWorker(V / "library.json", engine_state_url=None, keep=2, test_loopback=True, log=lambda *a: None, cpu_budget=1.0)
lw_a.state["items"] = {k: {**v, "next_due": 1e12} for k, v in lw.state["items"].items()}     # only the long capture is due
threading.Timer(3.0, lambda: switch("off")).start()
t_a = time.time()
rep_a = lw_a.tick()
check("the camera switch stops a capture already under way (within a second or two)",
      any("switched off" in f for f in rep_a["failed"]) and time.time() - t_a < 10
      and not any((a.get("camera") or {}).get("camera_id") == "NL-ABORT" for a in acquire.Manifest(V / "library.json").doc["assets"].values()),
      (rep_a["failed"], round(time.time() - t_a, 1)))
lw_a.state = {"items": {}}
lw_a.save()
before = dict(hits)
for s_ in reg3["sources"]:
    for i_ in s_.get("items", []):
        i_.pop("state", None)
(V / "sources.json").write_text(json.dumps(reg3, indent=2))
rep_p1 = acquire.Worker(V / "library.json", test_loopback=True, budget_bytes=10 ** 12, log=lambda *a: None).run(only="fx-cal")
check("a one-off run fetches no camera while the switch is off", hits == before and any("switched off" in r for r in rep_p1["refused"]),
      rep_p1["refused"][:2])
switch("on")

# ---------------------------------------------------------------- engine: on air, with its credit, and the switches
music = WORK / "music.mp4"
ff("-f", "lavfi", "-i", "color=c=0x202020:s=640x360:r=30:d=300", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=300",
   "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(music))
rec_id = caps["live"][0]
appr(rec_id)
appr(caps["flash"][0])
m = acquire.Manifest(V / "library.json")
# The near-live camera is named, not one capture: the collection follows its current approved capture.
m.doc["collections"]["cams"] = {"label": "Cameras", "items": [rec_id, "camera:nl-cal/NL-1", caps["flash"][0]], "shuffle": False}
m.save()
st_dir = WORK / "state"
st_dir.mkdir()
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(ENGINE),
                        "--preset", "ultrafast", "--state-dir", str(st_dir), "--visuals", str(V / "library.json"),
                        "--assets", str(ROOT / "assets"), "--destination-id", "recording", "--file", f"m={music}"],
                       cwd=ROOT, env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_FLASH_POLICY": "block"},
                       stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
E = f"http://127.0.0.1:{ENGINE}"
get = lambda p: json.loads(urllib.request.urlopen(E + p, timeout=5).read())


def post(p, body):
    req = urllib.request.Request(E + p, method="POST", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer t", "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=8).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


cmd = lambda op, source=None, value=None: post("/command", {"op": op, "source": source, "value": value, "actor": "check",
                                                            "idempotency_key": str(uuid.uuid4())})


def wait(pred, s=20):
    end = time.time() + s
    while time.time() < end:
        v = get("/state")
        if pred(v):
            return v
        time.sleep(0.25)
    return get("/state")


try:
    for _ in range(80):
        try:
            get("/state"); break
        except Exception:
            time.sleep(0.5)
    cmd("select_audio", "file:m"); cmd("visual_collection", value="cams"); cmd("visual_mode", value="curated")
    time.sleep(2); cmd("select_video", "visual:player")
    cam_ids = {rec_id, newest}
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") in cam_ids and v["visuals"].get("camera_credit"))
    cc = s["visuals"].get("camera_credit") or {}
    check("a curated collection that names a camera plays its current capture",
          newest in {x[1] for x in [(0, (get("/state")["visuals"]["current"] or {}).get("id"))]} or
          wait(lambda v: (v["visuals"]["current"] or {}).get("id") == newest, 30)["visuals"]["current"]["id"] == newest)
    check("a camera picture plays with its credit on air (the place, the operator and when it was filmed)",
          (s["visuals"]["current"] or {}).get("id") in cam_ids and cc.get("asset") == (s["visuals"]["current"] or {}).get("id")
          and cc.get("lines") and "Fixture Caltrans" in cc["lines"][1] and ("Recorded" in cc["lines"][1] or "Near-live" in cc["lines"][1]), cc)
    on_air_at = []            # (programme uptime, the asset feeding the picture, credit shown)
    seen, t_end = set(), time.time() + 30
    while time.time() < t_end:
        v = get("/state"); cur = (v["visuals"]["current"] or {}).get("id"); seen.add(cur)
        on_air_at.append((v["programme"]["uptime_s"], cur, (v["visuals"].get("camera_credit") or {}).get("asset"),
                          (v["visuals"].get("camera_credit") or {}).get("lines")))
        time.sleep(0.5)
    check("a flashing camera clip never airs under the block policy", caps["flash"][0] not in seen and cam_ids <= seen,
          sorted(x_ for x_ in seen if x_))
    # Clean picture hides every overlay, so a camera picture whose grant needs the credit comes off at once.
    t = time.time(); post("/graphics/clean", {"on": True})
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") not in cam_ids, 5)
    check("Clean picture on: the camera picture comes off at once (its credit cannot be shown)",
          (s["visuals"]["current"] or {}).get("id") not in cam_ids, f"{time.time() - t:.1f} s, now {(s['visuals']['current'] or {}).get('id')}")
    post("/graphics/clean", {"on": False})
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") in cam_ids, 30)
    # Replacing the near-live picture on air does not blank it: it finishes its turn, and never airs again.
    cmd("visual_cue", value=newest)
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") == newest, 8)
    m_ = acquire.Manifest(V / "library.json").doc["assets"]
    successor = sorted((a["camera"]["captured_to"], aid) for aid, a in m_.items() if (a.get("camera") or {}).get("camera_id") == "NL-1"
                       and aid != newest and a["camera"]["captured_to"] > m_[newest]["camera"]["captured_to"])
    if not successor:          # make a newer capture of that camera to approve
        SHIFT[0] += 67
        cameras.capture(acquire.Worker(V / "library.json", test_loopback=True, log=lambda *a: None),
                        next(s_ for s_ in json.loads((V / "sources.json").read_text())["sources"] if s_["id"] == "nl-cal"),
                        {"id": "edge", "url": B + "/cal/live.m3u8", "camera_id": "NL-1", "title": "PCH at Topanga (fixture)", "seconds": 6},
                        near_live=True)
        m_ = acquire.Manifest(V / "library.json").doc["assets"]
        successor = sorted((a["camera"]["captured_to"], aid) for aid, a in m_.items() if (a.get("camera") or {}).get("camera_id") == "NL-1"
                           and aid != newest and a["camera"]["captured_to"] > m_[newest]["camera"]["captured_to"])
    succ = successor[-1][1]
    appr(succ)
    time.sleep(4)
    still = get("/state")
    check("approving a newer capture does not blank the one on air (it finishes its turn)",
          (still["visuals"]["current"] or {}).get("id") == newest, (still["visuals"]["current"] or {}).get("id"))
    cmd("visual_cue", value=succ)
    seen2, t_end = set(), time.time() + 6
    while time.time() < t_end:
        seen2.add((get("/state")["visuals"]["current"] or {}).get("id")); time.sleep(0.5)
    r_ = cmd("visual_cue", value=newest)
    time.sleep(2)
    check("...and the replaced capture never airs again (a cue of it is refused)",
          newest not in seen2 and (get("/state")["visuals"]["current"] or {}).get("id") != newest, r_)
    cmd("visual_mode", value="curated")
    newest = succ
    t = time.time()
    r = post("/visuals/library", {"op": "cameras", "value": "off", "actor": "check"})
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") not in cam_ids and v["visuals"].get("cameras") == "off", 5)
    check("the camera switch: off takes the camera picture off air at once", r.get("ok") and (s["visuals"]["current"] or {}).get("id")
          not in cam_ids and s["visuals"]["cameras"] == "off", f"{time.time() - t:.1f} s")
    before = dict(hits)
    rep_off = lw.tick()
    check("...and the refresh worker stops fetching while it is off", rep_off["switch"] == "off" and hits == before)
    for _ in range(12):        # a CLUB66 loop on air meanwhile: no camera credit over it
        v = get("/state"); cur = (v["visuals"]["current"] or {}).get("id")
        on_air_at.append((v["programme"]["uptime_s"], cur, (v["visuals"].get("camera_credit") or {}).get("asset"),
                          (v["visuals"].get("camera_credit") or {}).get("lines")))
        time.sleep(0.5)
    post("/visuals/library", {"op": "cameras", "value": "on", "actor": "check"})
    # The freshness ceiling: the near-live capture's time runs out while it may be on air.
    def expire(d_):
        d_["assets"][newest]["camera"]["fresh_until"] = (datetime.now(timezone.utc) + timedelta(seconds=12)).isoformat()
    acquire.Manifest.update(V / "library.json", expire)
    time.sleep(3)
    cmd("visual_cue", value=newest)                    # on air by hand, then its time runs out while it is on
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") == newest, 8)
    on_air = (s["visuals"]["current"] or {}).get("id") == newest
    s = wait(lambda v: (v["visuals"]["current"] or {}).get("id") != newest, 16)
    rv = get("/visuals/review")
    row = next((c for c in rv["candidates"] if c["id"] == newest), {})
    check("near-live: past its freshness ceiling the picture comes off at once and cannot air again",
          on_air and (s["visuals"]["current"] or {}).get("id") != newest and row.get("camera_problem") == "near-live picture too old to air",
          row.get("camera_problem"))
    check("Master Control review: camera rows carry where, when, the contact sheet and the switch",
          rv.get("cameras") == "on" and any(c.get("camera") and c.get("sheet") for c in rv["candidates"]))
    shot = subprocess.run(["node", str(ROOT.parent / "tools" / "console_shot.cjs"), E + "/", "#review", str(WORK / "review.png")],
                          capture_output=True, timeout=90)
    check("Master Control renders the review panel with camera captures", shot.returncode == 0 and (WORK / "review.png").exists(),
          shot.stderr[-200:])
    if SOAK:
        # The refresh worker running beside the show for SOAK seconds: the programme's frame rate and the engine's CPU.
        def sample(n_s):
            out = []
            for _ in range(n_s // 5):
                v = get("/state"); out.append((v["programme"].get("fps"), v["programme"].get("cpu_cores"))); time.sleep(5)
            return out
        base = sample(120)
        stop = [False]
        lw2 = cameras.LiveWorker(V / "library.json", engine_state_url=E + "/state", keep=3, test_loopback=True, log=lambda *a: None)
        import resource
        worker_cpu = {}

        def run_worker():
            t0 = time.thread_time()
            lw2.run(stop=lambda: stop[0], idle_s=5)
            worker_cpu["thread_s"] = time.thread_time() - t0
        kids0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        th = threading.Thread(target=run_worker, daemon=True)
        th.start()
        t_soak = time.time()
        during = sample(SOAK)
        stop[0] = True
        th.join(120)
        kids1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        # The worker's own CPU: its thread, plus every ffmpeg and ffprobe it ran (finished children of this process; the
        # engine, still running, is not among them), as a share of one core over the soak.
        w_s = worker_cpu.get("thread_s", 0) + (kids1.ru_utime + kids1.ru_stime) - (kids0.ru_utime + kids0.ru_stime)
        worker_share = round(w_s / max(1.0, time.time() - t_soak), 3)
        worker_rss_mb = round(kids1.ru_maxrss / 1024)
        fps = [f for f, _ in during if f]
        cpu_b = sorted(c for _, c in base if c is not None)
        cpu_d = sorted(c for _, c in during if c is not None)
        med = lambda xs: xs[len(xs) // 2] if xs else None
        caps_n = sum(1 for a in acquire.Manifest(V / "library.json").doc["assets"].values()
                     if (a.get("camera") or {}).get("freshness") == "near-live")
        check(f"soak {SOAK} s with the refresh worker: programme at 29 fps or more throughout, engine CPU about unchanged, "
              "the worker itself within its ceiling (a quarter of a core; at most 0.35 measured)",
              fps and min(fps) >= 29 and (med(cpu_d) or 0) <= (med(cpu_b) or 0) + 0.1 and worker_share <= 0.35,
              {"fps_min": min(fps) if fps else None, "engine_cpu_before": med(cpu_b), "engine_cpu_during": med(cpu_d),
               "worker_cpu_share_of_a_core": worker_share, "largest_child_rss_mb": worker_rss_mb, "near_live_kept": caps_n})
finally:
    if eng.poll() is None:
        eng.terminate(); eng.wait(15)
    srv.shutdown()

# ---------------------------------------------------------------- the composited picture: the credit is on the camera picture
# The caption's own letter shapes (as drawn for those lines) looked for in the programme's top left: on the camera
# picture nearly all of them are bright; over a CLUB66 loop only as many as the loop's own picture happens to light.
from club66_engine.cards import CANVAS_W as CAP_W, TOP_LAYER_H as CAP_H, render_camera_caption  # noqa: E402
import numpy as np  # noqa: E402


def glyph_share(t, lines):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(WORK / "out.flv"), "-frames:v", "1", "-vf",
                          f"scale=1920:1080,crop={CAP_W}:{CAP_H}:0:0,format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout
    if len(raw) != CAP_W * CAP_H:              # the caption layer's own size (cards.TOP_LAYER_H), not a literal
        return -1.0
    frame = np.frombuffer(raw, np.uint8).reshape(CAP_H, CAP_W)
    cap = np.asarray(render_camera_caption(lines[0], lines[1], "dark"))
    glyph = (cap[..., 3] > 240) & (cap[..., :3].min(axis=2) > 230)
    return round(float((frame[glyph] > 160).mean()), 2)


def steady(pred):
    """Middles of stretches of 5 samples (2.5 s) with the same picture and the same credit text: away from cuts and
    from a minutes-ago line changing, whatever small offset there is between the engine's uptime and the file."""
    out = []
    for i in range(2, len(on_air_at) - 2):
        win = on_air_at[i - 2:i + 3]
        if all(pred(w) and (w[1], w[3]) == (win[0][1], win[0][3]) for w in win):
            out.append(on_air_at[i])
    return out[::4][:3]


cam_s = steady(lambda w: w[1] in cam_ids and w[2] == w[1] and w[3])
loop_s = steady(lambda w: bool(w[1]) and w[1].startswith("c66-") and w[2] is None)
lit = max((glyph_share(t, ln) for t, _, _, ln in cam_s), default=None)
dark = max((glyph_share(t, cam_s[0][3]) for t, _, _, _ in loop_s), default=None) if cam_s else None
check("in the programme itself: the credit's letters are on the camera picture, and not over a CLUB66 loop",
      lit is not None and dark is not None and lit > 0.8 and dark < 0.4, {"camera picture": lit, "CLUB66 loop": dark})

# ---------------------------------------------------------------- caption contrast over the captures and white
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
from club66_engine.cards import render_camera_caption  # noqa: E402


def lum(rgb):
    c = rgb / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


dil = lambda m_, k: np.asarray(Image.fromarray((m_ * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))) > 0
bgs = {"white": Image.new("RGBA", (CAP_W, CAP_H), (255, 255, 255, 255))}
for name in ("day.jpg", "seq05.jpg"):
    bgs[name] = Image.open(FX / name).convert("RGBA").resize((CAP_W, CAP_H))
worst = {}
for style in ("dark", "red", "white", "line"):
    cap = render_camera_caption("I-10 at I-110, Los Angeles", "Caltrans · Recorded 24 Dec, 14:05 PST", style)
    A = np.asarray(cap); a = A[..., 3]; rgb = A[..., :3].astype(float)
    rows = np.arange(cap.height)[:, None]
    for part, need, msk in (("place", 3.0, (a > 230) & (rows < 83)), ("line", 4.5, (a > 230) & (rows >= 83))):
        col = rgb[msk]; bright = col.max(axis=1) > 200
        fg = np.median(col[bright], axis=0); m2 = msk.copy(); m2[msk] = bright
        ring = dil(m2, 11) & ~dil(m2, 3); Lf = lum(fg[None])[0]
        for bn, bg in bgs.items():
            o = bg.copy(); o.alpha_composite(cap)
            Lb = np.percentile(lum(np.asarray(o)[..., :3].astype(float)[ring]), 90)
            r = (max(Lf, Lb) + 0.05) / (min(Lf, Lb) + 0.05)
            k = f"{style}/{part}"
            worst[k] = min(worst.get(k, 99), round(r, 2))
            if r < need:
                worst[k + " FAIL over " + bn] = round(r, 2)
check("camera credit contrast over the captures and over white: place 3:1, small line 4.5:1, in every look",
      not any("FAIL" in k for k in worst), worst)
(WORK / "camera-check.json").write_text(json.dumps(results, indent=2))
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
