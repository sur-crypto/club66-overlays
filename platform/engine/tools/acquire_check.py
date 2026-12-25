"""Remote visual acquisition, end to end, with an authorised local fixture source (Remote Visual Sources RV-01..06).

    /usr/bin/python3.12 platform/engine/tools/acquire_check.py /tmp/c66-acquire-check

The creator connectors (Dropbox for Neb Motion, MediaFire for Beeple) are exercised separately on a machine
allowed to reach them; this check proves the worker, the library integration and the engine behaviour with
media served by a local fixture over the same code path (HTTP on loopback is allowed only in test mode).
"""
import http.server, json, os, shutil, subprocess, sys, threading, time, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from club66_engine import acquire  # noqa: E402

WORK = Path(sys.argv[1]).resolve()
if WORK.exists():
    shutil.rmtree(WORK / "visuals", ignore_errors=True)
WORK.mkdir(parents=True, exist_ok=True)
FX = WORK / "fixture"
FX.mkdir(exist_ok=True)
PORT, ENGINE = 8781, 8733
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def ff(out, *args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(out)], check=True)
    return out


# ---------------------------------------------------------------- fixture media
enc = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
tone = ["-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=6", "-c:a", "aac", "-shortest"]
a = ff(FX / "Tunnel_A.mp4", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=6", *tone, *enc)
b = ff(FX / "Geometry_B.mp4", "-f", "lavfi", "-i", "mandelbrot=s=1280x720:r=30", "-t", "6", *tone, *enc)
c = ff(FX / "Sunset_C.mp4", "-f", "lavfi", "-i", "gradients=s=1280x720:r=30:d=6:speed=0.02", *enc)
b2 = ff(FX / "Geometry_B_reencode.mp4", "-i", str(b), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-an")
strobe = ff(FX / "Strobe.mp4", "-f", "lavfi", "-i", "color=c=black:s=640x360:r=30:d=4", "-vf",
            "drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='lt(mod(n\\,6)\\,3)'", *enc)     # 5 flashes/s
single = ff(FX / "single_loop.mp4", "-f", "lavfi", "-i", "cellauto=s=1280x720:rate=30:rule=110", "-t", "6", *enc)
music = ff(WORK / "music.mp4", "-f", "lavfi", "-i", "color=c=0x202020:s=640x360:r=30:d=120", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=120", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-shortest")
with zipfile.ZipFile(FX / "pack.zip", "w") as z:
    for f in (a, b, c, b2, strobe):
        z.write(f, f"Pack Vol 1/{f.name}")
    z.write(a, "Pack Vol 1/Tunnel_A copy.mp4")             # exact duplicate under another name
    z.writestr("../../escape.mp4", b"x" * 100)               # unsafe path
    z.writestr("Pack Vol 1/install.sh", "#!/bin/sh\necho no\n")


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/pack.zip":
            return self._file(FX / "pack.zip", "application/zip")
        if p == "/single.mp4":
            return self._file(single, "video/mp4")
        if p == "/redirect":
            self.send_response(302); self.send_header("Location", "https://evil.example/x.mp4"); self.end_headers(); return
        if p == "/youtube/v3/channels":
            return self._json({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]})
        if p == "/youtube/v3/playlistItems":
            return self._json({"items": [{"snippet": {"title": f"Loop {i}", "publishedAt": "2020-01-01T00:00:00Z",
                                                      "resourceId": {"videoId": f"vid{i}"}}} for i in range(3)]})
        self.send_response(404); self.end_headers()

    def _file(self, f, ct):
        data = f.read_bytes()
        self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)

    def _json(self, d):
        data = json.dumps(d).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data)))
        self.end_headers(); self.wfile.write(data)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

# ---------------------------------------------------------------- library copy + registry
V = WORK / "visuals"
shutil.copytree(ROOT / "assets" / "visuals", V)
doc = json.loads((V / "library.json").read_text())
doc["programme"]["dwell_s"] = 5
(V / "library.json").write_text(json.dumps(doc, indent=2))
B = f"http://127.0.0.1:{PORT}"
grant = {"statement": "Fixture grant: commercial and non-commercial use in any form.", "url": B + "/grant", "checked": "2026-12-05",
         "uses": ["live", "recording"], "destinations": ["recording"]}
(V / "sources.json").write_text(json.dumps({"sources": [
    {"id": "fixture", "creator": "Fixture Studio", "status": "approved_source", "adapter": "direct_https", "delivery_hosts": ["127.0.0.1"],
     "grant": grant, "items": [{"id": "pack", "url": B + "/pack.zip", "tags": ["abstract"]},
                               {"id": "single", "url": B + "/single.mp4", "tags": ["generative"]},
                               {"id": "bounce", "url": B + "/redirect"},
                               {"id": "elsewhere", "url": "https://not-approved.example/clip.mp4"}]},
    {"id": "fixture-youtube", "creator": "Fixture Studio", "status": "discovery_only", "adapter": "youtube_discovery",
     "delivery_hosts": ["127.0.0.1"], "grant": {"statement": "discovery only", "url": "", "checked": "", "uses": [], "destinations": []},
     "items": [{"id": "uploads", "channel_id": "UCfixture", "api": B + "/youtube/v3"}]},
    {"id": "unverified", "creator": "Someone", "status": "pending", "adapter": "direct_https", "delivery_hosts": ["127.0.0.1"],
     "items": [{"id": "x", "url": B + "/single.mp4"}]}]}, indent=2))
os.environ["YOUTUBE_API_KEY"] = "fixture-key"
before_files = set((V / "clips").iterdir())

# ---------------------------------------------------------------- RV-01, RV-02, RV-05: worker
w = acquire.Worker(V / "library.json", engine_state_url=None, test_loopback=True, budget_bytes=10 ** 12)
rep = w.run()
st = acquire.status(V / "library.json")
check("RV-01 registry: sources with their own states; pending source untouched",
      {s["id"]: s["status"] for s in st["sources"]} == {"fixture": "approved_source", "fixture-youtube": "discovery_only", "unverified": "pending"}
      and st["sources"][2]["items"] == {"x": "new"}, st["sources"])
man = acquire.Manifest(V / "library.json")
acq = man.acquired()
check("RV-02 acquired automatically: 4 distinct clips (pack of 7 + single), 2 duplicates caught", len(acq) == 5 and rep["duplicates"] == 2,
      (len(acq), rep["duplicates"], sorted(acq)))
check("nothing acquired is approved until reviewed", not any(x["approved"] for x in acq.values()))
strobe_ids = [k for k, x in acq.items() if "strobe" in k]
check("strobe clip fails photosensitivity (never eligible)", strobe_ids and acq[strobe_ids[0]]["photosensitive_safe"] is False,
      strobe_ids and acq[strobe_ids[0]]["photosensitive_check"])
fine = [k for k in acq if k not in strobe_ids]
x = acq[fine[0]]
probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(V / x["file"])],
                                  capture_output=True, text=True).stdout)["streams"]
check("normalised: H.264, 16:9, source audio removed", [s["codec_type"] for s in probe] == ["video"] and probe[0]["codec_name"] == "h264"
      and probe[0]["width"] * 9 == probe[0]["height"] * 16, [(s["codec_type"], s.get("width"), s.get("height")) for s in probe])
check("checksum, preview, grant evidence, credit and provenance recorded",
      x["sha256"] == acquire.sha256(V / x["file"]) and (V / "previews" / f"{fine[0]}.jpg").exists() and "Fixture grant" in x["rights"]["evidence"]
      and x["credit"] == "Visuals: Fixture Studio" and x["provenance"]["delivery"].endswith(("/pack.zip", "/single.mp4"))
      and x["rights"]["audio"].startswith("source audio removed"))
log = (V / "acquisition.jsonl").read_text()
check("unsafe archive members and scripts refused", "unsafe path ../../escape.mp4" in log and "not a video: Pack Vol 1/install.sh" in log
      and not (WORK / "escape.mp4").exists() and not list(V.rglob("*.sh")))
check("redirect to an unapproved host and an unapproved host refused",
      any("bounce" in r and "evil.example" in r for r in rep["refused"]) and any("elsewhere" in r and "not an approved" in r for r in rep["refused"]),
      rep["refused"])
disc = json.loads((V / "discovery.json").read_text())["candidates"]
check("RV-05 YouTube: discovery candidates only, never playable, no media fetched",
      len(disc) == 3 and all(c["playable"] is False for c in disc.values()) and not any("vid" in p.name for p in (V / "clips").iterdir()))
rep2 = acquire.Worker(V / "library.json", test_loopback=True, budget_bytes=10 ** 12).run()
check("second run fetches nothing new (done items skipped, dedupe holds)", rep2["acquired"] == 0 and len(acquire.Manifest(V / "library.json").acquired()) == 5)

# ---------------------------------------------------------------- cache budget
man = acquire.Manifest(V / "library.json")
man.doc["collections"]["acquired"] = {"label": "Acquired", "items": fine[:2], "shuffle": False}
for i, k in enumerate(fine):
    man.doc["assets"][k]["last_used"] = 1000 + i
man.save()
sizes = {k: (V / man.doc["assets"][k]["file"]).stat().st_size for k in acq}
budget = sum(sizes.values()) - min(sizes[k] for k in fine[2:]) // 2
ev = acquire.Worker(V / "library.json", test_loopback=True, budget_bytes=budget).enforce_budget()
man = acquire.Manifest(V / "library.json")
check("cache over budget: least recently used unpinned clip evicted, pinned kept, CLUB66 clips untouched",
      ev >= 1 and all(man.doc["assets"][k]["cached"] for k in fine[:2]) and not man.doc["assets"][fine[2]]["cached"]
      and not (V / man.doc["assets"][fine[2]]["file"]).exists() and before_files <= set((V / "clips").iterdir()), ev)

# ---------------------------------------------------------------- engine: review, playout, fallback (RV-03, RV-04, RV-06)
st_dir = WORK / "state"
shutil.rmtree(st_dir, ignore_errors=True); st_dir.mkdir()
eng = subprocess.Popen(["/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(WORK / "out.flv"), "--port", str(ENGINE),
                        "--preset", "ultrafast", "--state-dir", str(st_dir), "--visuals", str(V / "library.json"), "--file", f"m={music}"],
                       cwd=ROOT, env={**os.environ, "CLUB66_OPERATOR_TOKEN": "t", "CLUB66_FLASH_POLICY": "block"}, stdout=open(WORK / "engine.log", "w"), stderr=subprocess.STDOUT)
E = f"http://127.0.0.1:{ENGINE}"
get = lambda p: json.loads(urllib.request.urlopen(E + p, timeout=3).read())


def post(p, body):
    req = urllib.request.Request(E + p, method="POST", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer t", "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=5).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


cmd = lambda op, source=None, value=None: post("/command", {"op": op, "source": source, "value": value, "actor": "check",
                                                            "idempotency_key": str(uuid.uuid4())})
try:
    for _ in range(60):
        try:
            get("/state"); break
        except Exception:
            time.sleep(0.5)
    rv = get("/visuals/review")
    check("RV-06 review list shows candidates with evidence, checksum and source states",
          len(rv["candidates"]) == 5 and all(c["evidence"] and c["sha256"] for c in rv["candidates"]) and len(rv["sources"]) == 3)
    subprocess.run(["node", str(ROOT.parent / "tools" / "console_shot.cjs"), E + "/", "#review", str(WORK / "review.png")],
                   capture_output=True, timeout=60)
    check("preview images served for review", urllib.request.urlopen(E + f"/visuals/preview/{fine[0]}.jpg", timeout=3).status == 200)
    cmd("select_audio", "file:m")
    cmd("visual_collection", value="acquired"); cmd("visual_mode", value="curated")
    time.sleep(3); cmd("select_video", "visual:player"); time.sleep(3)    # select once the player has a picture
    s = get("/state")
    check("unreviewed clips never play: curated pool of unapproved clips falls back to CLUB66 visuals",
          (s["visuals"]["current"] or {}).get("id", "").startswith("c66-"), (s["visuals"]["current"] or {}).get("id"))
    for k in fine[:2]:
        post("/visuals/review", {"id": k, "decision": "approve", "actor": "check"})
    post("/visuals/review", {"id": strobe_ids[0], "decision": "approve", "actor": "check"})     # refused by eligibility anyway
    time.sleep(6)
    seen, buses = set(), set()
    t_end = time.time() + 16
    while time.time() < t_end:
        s = get("/state")
        cur = (s["visuals"]["current"] or {}).get("id")
        if cur:
            seen.add(cur)
        buses.add((s["engine"]["audio_bus"], s["engine"]["video_bus"]))
        time.sleep(0.5)
    check("RV-03 approved acquired clips play and loop/transition on the visual bus; music unchanged, no restart",
          set(fine[:2]) <= seen and buses == {("file:m", "visual:player")} and eng.poll() is None, (sorted(seen), buses))
    check("flash policy block: approving a strobe clip still never puts it on air", strobe_ids[0] not in seen)
    # RV-04: a cached clip is corrupted, then all acquired files vanish (network sources gone): local fallback.
    f0 = V / acquire.Manifest(V / "library.json").doc["assets"][fine[0]]["file"]
    f0.write_bytes(b"corrupt")
    time.sleep(12)
    seen2 = set()
    for _ in range(16):
        s = get("/state"); seen2.add((s["visuals"]["current"] or {}).get("id")); time.sleep(0.5)
    check("RV-04 corrupted clip (checksum mismatch) is not re-entered", fine[0] not in seen2, sorted(x for x in seen2 if x))
    f1 = V / acquire.Manifest(V / "library.json").doc["assets"][fine[1]]["file"]
    f1.unlink()
    time.sleep(12)
    s = get("/state")
    check("all acquired sources gone: picture falls back to approved local visuals, sound untouched, no restart",
          (s["visuals"]["current"] or {}).get("id", "").startswith("c66-") and s["engine"]["audio_bus"] == "file:m"
          and s["engine"]["output"] == "on" and eng.poll() is None, ((s["visuals"]["current"] or {}).get("id"), s["engine"]["audio_bus"]))
    audit = (V / "acquisition.jsonl").read_text()
    check("RV-06 reviews recorded in the acquisition audit", audit.count('"result": "approve"') == 3)
    clk = json.loads(subprocess.run(["node", str(ROOT.parent / "tools" / "console_clock.cjs"), E + "/", str(WORK / "console.png")],
                                    capture_output=True, text=True, timeout=60).stdout or "{}")
    check("Master Control renders with the review panel (no render errors)", clk and not clk.get("errors"), clk.get("errors"))
finally:
    if eng.poll() is None:
        eng.terminate(); eng.wait(10)
    srv.shutdown()
used = sum(p.stat().st_size for p in (V / "clips").iterdir() if not p.name.startswith("c66-"))
print(f"acquired bytes on disk: {used}")
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
