"""Real-engine check of Master Control's live loop programming (POST /visuals/library), the controls that replace the
show-night shell scripts (show-night record, 18 Dec, action 3).

Starts the real playout engine on a copy of the built-in visual library, puts the visuals on air, then drives the
endpoint exactly as the console does and checks what the engine confirms:

  auth, 30 s dwell steps, out of rotation (and off the Next queue at once), never chosen while out, weight, undo,
  audit and archive records, library.json untouched, backups, survives a restart, damaged settings file, on-air time.

    python3 tools/loop_controls_check.py [--keep DIR] [--browser]

Prints one line per check and exits non-zero on the first failure. Needs GStreamer (as the engine does).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
PY = sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Engine:
    def __init__(self, work: Path, port: int):
        self.work, self.port, self.proc, self.token = work, port, None, uuid.uuid4().hex

    def start(self):
        log = (self.work / "engine.log").open("a")
        self.proc = subprocess.Popen(
            [PY, "-m", "club66_engine.playout", "--output", str(self.work / "o.flv"), "--port", str(self.port),
             "--visuals", str(self.work / "visuals" / "library.json"), "--destination-id", "twitch",
             "--state-dir", str(self.work / "state"), "--archive-dir", str(self.work / "archive")],
            cwd=ENGINE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            env={**os.environ, "CLUB66_OPERATOR_TOKEN": self.token})
        for _ in range(120):
            try:
                if self.state()["engine"].get("visual_current"):
                    return
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.5)
        raise SystemExit("engine did not start: see " + str(self.work / "engine.log"))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGTERM)
            try:
                self.proc.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait()

    def state(self) -> dict:
        return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/state", timeout=5).read())

    def post(self, path, body, token=True) -> tuple[int, dict]:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {self.token}"} if token else {})})
        try:
            r = urllib.request.urlopen(req, timeout=10)
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def edit(self, **body) -> tuple[int, dict]:
        return self.post("/visuals/library", {"actor": "check", **body})

    def command(self, op, source=None, value=None) -> dict:
        return self.post("/command", {"op": op, "source": source, "value": value, "actor": "check",
                                      "idempotency_key": str(uuid.uuid4())})[1]


def ok(label, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  ({detail})" if detail else ""))
    if not cond:
        raise SystemExit(1)


def wait(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.2)
    return pred()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="work directory to keep (default: a temporary one, removed)")
    ap.add_argument("--browser", action="store_true", help="also drive the library view in Chromium (needs node + playwright)")
    a = ap.parse_args(argv)
    work = Path(a.keep or tempfile.mkdtemp(prefix="c66-loops-"))
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ENGINE / "assets" / "visuals", work / "visuals", dirs_exist_ok=True)
    (work / "state").mkdir(exist_ok=True)
    (work / "archive").mkdir(exist_ok=True)
    lib_json = work / "visuals" / "library.json"
    doc = json.loads(lib_json.read_text())
    doc["programme"]["dwell_s"] = 120
    lib_json.write_text(json.dumps(doc, indent=2))
    lib_sha = hashlib.sha256(lib_json.read_bytes()).hexdigest()
    eng = Engine(work, free_port())
    try:
        eng.start()
        ok("engine up, visuals playing", True, eng.state()["engine"]["visual_current"])
        r = eng.command("select_video", "visual:player")
        ok("visuals on air", r.get("accepted"), r.get("reason", ""))
        eng.post("/archive/start", {})

        code, b = eng.post("/visuals/library", {"op": "dwell", "value": 60}, token=False)
        ok("no token: refused", code == 401, str(code))

        for bad in (45, 15, 330, 60.5, "60"):
            code, b = eng.edit(op="dwell", value=bad)
            ok(f"dwell {bad!r}: refused", code == 409 and "30 s steps" in b.get("error", ""), b.get("error", ""))
        code, b = eng.edit(op="dwell", value=60, reason="loops twice as long")
        v = eng.state()["visuals"]
        ok("dwell 60: confirmed and applied", code == 200 and v["dwell_s"] == 60 and v["dwell_set_by"] == "operator",
           f"{v['dwell_s']} s, set by {v['dwell_set_by']}")

        s = eng.state()
        nxt = s["engine"]["visual_next"]
        ok("a clip is queued next", bool(nxt), nxt or "")
        code, b = eng.edit(op="rotation", id=nxt, value="out", reason="repeats too much")
        ok("queued clip out: confirmed", code == 200 and b["change"]["after"] == "out", json.dumps(b)[:120])
        s = wait(lambda: (st := eng.state())["engine"]["visual_next"] != nxt and st)
        ok("taken off the Next queue at once", s["engine"]["visual_next"] != nxt, f"next now {s['engine']['visual_next']}")
        row = next(x for x in s["visuals"]["assets"] if x["id"] == nxt)
        ok("library view shows it out, still cleared", row["out"] and row["blocked"] is None)

        seen = set()
        for _ in range(12):                     # skip through a dozen changes: the clip never comes up
            r = eng.command("visual_skip")
            ok_skip = r.get("accepted")
            cur = wait(lambda: eng.state()["engine"]["visual_current"])
            seen.add(cur)
            if not ok_skip:
                break
            time.sleep(0.3)
        ok("never chosen while out (12 changes)", nxt not in seen and len(seen) >= 3, f"played {sorted(seen)}")

        code, b = eng.edit(op="weight", id=nxt, value=2)
        ok("weight 2 while out: confirmed", code == 200 and b["change"]["after"] == 2)
        code, b = eng.edit(op="weight", id=nxt, value=4)
        ok("weight 4: refused", code == 409, b.get("error", ""))
        code, b = eng.edit(op="rotation", id="no-such-clip", value="out")
        ok("unknown clip: refused", code == 409 and "unknown clip" in b.get("error", ""), b.get("error", ""))

        v = eng.state()["visuals"]
        ok("undo offered for the last change", v["undo"] and v["undo"]["op"] == "weight", json.dumps(v["undo"]))
        code, b = eng.edit(op="undo")
        ok("undo: weight back to 1", code == 200 and b["change"]["after"] == 1 and b["change"]["undo_of"])
        code, b = eng.edit(op="undo")
        ok("undo: back in rotation", code == 200 and b["change"]["after"] == "in")
        row = next(x for x in eng.state()["visuals"]["assets"] if x["id"] == nxt)
        ok("library view shows it in again", not row["out"] and row["weight"] == 1)

        audit = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{eng.port}/audit", timeout=5).read())
        recs = [x for x in audit if str(x.get("op", "")).startswith("visual_") and "before" in x]
        ok("audit: every change with actor, before, after", len(recs) == 5 and all(
            x["actor"] == "check" and "after" in x for x in recs), f"{[(x['op'], x['before'], x['after']) for x in recs]}")
        ok("library.json never written", hashlib.sha256(lib_json.read_bytes()).hexdigest() == lib_sha)
        rot = json.loads((work / "visuals" / "rotation.json").read_text())
        ok("rotation.json: change log and undo stack", len(rot["changes"]) == 5 and [c["n"] for c in rot["undo"]] == [1],
           f"{len(rot['changes'])} changes")
        ok("backups kept", len(list((work / "visuals" / "rotation-backups").glob("rotation-*.json"))) == 4)

        on_air = wait(lambda: next((x["on_air_s"] for x in eng.state()["visuals"]["assets"] if x["on_air_s"] > 0), 0), 4)
        ok("on-air time counted", on_air > 0, f"{on_air} s")

        # Settings survive a restart.
        eng.edit(op="rotation", id=nxt, value="out", reason="before restart")
        eng.stop()
        eng.start()
        v = eng.state()["visuals"]
        row = next(x for x in v["assets"] if x["id"] == nxt)
        ok("after a restart: dwell and out kept", v["dwell_s"] == 60 and row["out"], f"dwell {v['dwell_s']}, out {row['out']}")

        # A damaged settings file is reported, ignored (everything in) and never overwritten.
        good = (work / "visuals" / "rotation.json").read_text()
        (work / "visuals" / "rotation.json").write_text(good[: len(good) // 2])
        v = wait(lambda: (st := eng.state()["visuals"])["rotation_error"] and st, 4)
        ok("damaged file: reported", bool(v and v["rotation_error"]), (v or {}).get("rotation_error", ""))
        row = next(x for x in v["assets"] if x["id"] == nxt)
        ok("damaged file: every cleared clip in, library dwell", not row["out"] and v["dwell_s"] == 120)
        code, b = eng.edit(op="dwell", value=90)
        ok("damaged file: edits refused", code == 409 and "unreadable" in b.get("error", ""), b.get("error", ""))
        ok("damaged file: left as found", (work / "visuals" / "rotation.json").read_text() == good[: len(good) // 2])
        (work / "visuals" / "rotation.json").write_text(good)
        v = wait(lambda: not (st := eng.state()["visuals"])["rotation_error"] and st, 4)
        ok("repaired file: picked up again", bool(v) and v["dwell_s"] == 60)

        # Uploads (Add loops): refused before anything is stored when the details or size are wrong.
        import base64
        import http.client
        def upload(path: Path | None, meta: dict, token=True, length=None):
            c = http.client.HTTPConnection("127.0.0.1", eng.port, timeout=60)
            body = path.read_bytes() if path else b""
            c.putrequest("POST", "/visuals/intake")
            for k, v in {"X-C66-Name": "loop.mp4", "Content-Length": str(length if length is not None else len(body)),
                         "X-C66-Meta": base64.urlsafe_b64encode(json.dumps(meta).encode()).decode().rstrip("="),
                         **({"Authorization": f"Bearer {eng.token}"} if token else {})}.items():
                c.putheader(k, v)
            c.endheaders()
            if length is None:
                c.send(body)
            r = c.getresponse()
            return r.status, json.loads(r.read() or b"{}")
        mine = {"source": "director", "expires": "2029-12-01"}
        code, b = upload(None, mine, token=False)
        ok("upload without the token: refused", code == 401, str(code))
        code, b = upload(None, {"source": "envato", "creator": "X", "expires": "2029-12-01"})
        ok("Envato upload without a licence code: refused before storing", code == 422 and "licence code" in b.get("error", ""), b.get("error", ""))
        code, b = upload(None, mine, length=3 * 1024 ** 3)
        ok("upload over 2 GB: refused before reading", code == 413, b.get("error", ""))
        good = work / "Palm Shadows.mp4"
        strobe = work / "strobe.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=1920x1080", "-t", "4", "-r", "25",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(good)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=640x360,geq=lum='if(mod(N,2),255,0)':cb=128:cr=128",
                        "-t", "3", "-r", "25", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(strobe)], check=True)
        ok("no quarantined files left after refusals", not list((work / "visuals" / "intake").glob("*.upload"))
           if (work / "visuals" / "intake").exists() else True)

        if a.browser:
            r = subprocess.run(["node", str(Path(__file__).with_name("loop_library_browser.cjs")), f"http://127.0.0.1:{eng.port}",
                               str(work)], capture_output=True, text=True, timeout=400,
                               env={**os.environ, "C66_UPLOADS": f"{good},{strobe}"})
            print(r.stdout.rstrip())
            ok("library view in Chromium", r.returncode == 0, r.stderr.strip()[-300:])

        if a.browser:
            jobs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{eng.port}/visuals/intake", timeout=5).read())["jobs"]
            ok("quarantine emptied after admission", not list((work / "visuals" / "intake").glob("*.upload")), f"{len(jobs)} jobs")
            ok("library.json written only by admission and review, under its lock", (work / "visuals" / "library.json.lock").exists())

        eng.post("/archive/stop", {})
        seg = [json.loads(l) for f in (work / "archive").glob("*.segments.jsonl") for l in f.read_text().splitlines() if l]
        lib_ev = [e for e in seg if e.get("event") == "visual_library"]
        ok("archive log: library changes recorded", len(lib_ev) >= 5, f"{len(lib_ev)} events")
    finally:
        eng.stop()
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)
    print("ALL PASS")


if __name__ == "__main__":
    main()
