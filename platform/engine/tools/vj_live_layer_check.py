"""End to end: a guest's live picture as a Visual Booth layer (Smart VJ review PB-3), on a real engine with a real SRT
guest and a stand-in portal that grants, then withdraws, the guest's permission to mix their picture.

    cd platform/engine && python3.12 tools/vj_live_layer_check.py

Loopback only: nothing leaves this machine. The guest sends solid magenta, so the booth's output shows whether their
picture is in it. Checks, in order: refused without permission (with the reason); mixed once allowed, credited on air
and in the booth; out of the mix and the credit within seconds of a withdrawal, with the change logged; black at once
on Kill.
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

ENGINE_DIR = Path(__file__).resolve().parents[1]
PASS, LINK, TOKEN = "vjlive-check-passphrase", "vjlive-check-link", "vjlive-check-operator"
CODE = "c66-" + "7" * 32
results: list[tuple[bool, str, object]] = []


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def check(ok, name, detail=""):
    results.append((bool(ok), name, detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)
    return ok


mix = {"on": False}


class Portal(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        ok = self.headers.get("Authorization") == "Bearer " + LINK
        now = time.time()
        body = json.dumps({"grants": {"live/vj-a": [{"sha256": hashlib.sha256(CODE.encode()).hexdigest(), "from": now - 60,
                                                     "until": now + 3600, "name": "Lumen", "mix": mix["on"]}]}}
                          if ok else {"error": "unauthorized"}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    root = Path(tempfile.mkdtemp(prefix="c66vjlive"))
    ep, pp, srt = free_port(), free_port(), free_port()
    url = f"http://127.0.0.1:{ep}"
    portal = ThreadingHTTPServer(("127.0.0.1", pp), Portal)
    threading.Thread(target=portal.serve_forever, daemon=True).start()
    wav = root / "pulse.wav"
    sr = 48000
    y = np.zeros(sr * 40, np.float32)
    y[:: sr // 2] = 0.5
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((y * 32767).astype("<i2").tobytes())
    env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "CLUB66_SRT_PASSPHRASE": PASS, "CLUB66_LINK_TOKEN": LINK,
           "PYTHONPATH": str(ENGINE_DIR)}
    for k in ("CLUB66_OUTPUT_2", "CLUB66_OUTPUT_3", "CLUB66_DESTINATION_ID", "CLUB66_ARCHIVE_DIR", "CLUB66_VISUALS"):
        env.pop(k, None)
    log = (root / "engine.log").open("w")
    engine = subprocess.Popen([sys.executable, "-m", "club66_engine.playout", "--smart-vj", "--smart-vj-broadcast",
                               "--output", str(root / "out.flv"), "--assets", "", "--state-dir", str(root / "state"),
                               "--file", f"pulse={wav}", "--srt-vj", f"vj-a={srt}", "--portal-url", f"http://127.0.0.1:{pp}",
                               "--port", str(ep), "--preset", "ultrafast"],
                              cwd=ENGINE_DIR, env=env, stdout=log, stderr=subprocess.STDOUT)
    sender = None

    def get(path="/state"):
        with urllib.request.urlopen(url + path, timeout=4) as r:
            return json.load(r) if path == "/state" else r.read()

    def post(path, body):
        if path == "/vj/command":
            st = get()["smart_vj"]
            body = {**body, "request_id": uuid.uuid4().hex, "session": st["session"], "expected_revision": st["revision"]}
        req = urllib.request.Request(url + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def wait(pred, secs=20):
        end = time.monotonic() + secs
        last = None
        while time.monotonic() < end:
            if engine.poll() is not None:
                raise AssertionError("engine exited")
            try:
                last = get()
                if pred(last):
                    return last
            except (OSError, ValueError):
                pass
            time.sleep(0.25)
        return last

    def layer(st):
        return st["smart_vj"]["live_layers"].get("live:live/vj-a", {})

    def composite():
        im = np.asarray(Image.open(BytesIO(get("/vj/composite.jpg"))).convert("RGB")).astype(float)
        return im.reshape(-1, 3).mean(axis=0)

    # Close to (255, 0, 255): the old loose test passed a picture read with the wrong layout (226, 21, 178; desktop review)
    magenta = lambda c: c[0] > 240 and c[2] > 240 and c[1] < 15
    try:
        st = wait(lambda s: s.get("smart_vj") is not None, 40)
        check(st and "live:live/vj-a" in st["smart_vj"]["sources"], "the booth offers the live input as a source")
        sender = subprocess.Popen([
            "gst-launch-1.0", "-q", "videotestsrc", "is-live=true", "pattern=solid-color", "foreground-color=0xffff00ff", "!",
            "video/x-raw,width=640,height=360,framerate=30/1", "!", "x264enc", "tune=zerolatency", "speed-preset=ultrafast",
            "bitrate=600", "key-int-max=30", "!", "h264parse", "config-interval=-1", "!", "mpegtsmux", "alignment=7", "!",
            "srtsink", f"uri=srt://127.0.0.1:{srt}?streamid={CODE}&passphrase={PASS}&pbkeylen=16", "latency=200"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        st = wait(lambda s: layer(s).get("problem") == "Lumen has not allowed mixing", 30)
        check(layer(st).get("problem") == "Lumen has not allowed mixing", "connected, but not allowed: said so, by name",
              layer(st))
        scene = [{"source": "live:live/vj-a", "mode": "normal", "opacity": 1, "enabled": True, "key": "none",
                  "threshold": .35, "softness": .12, "effect": "none", "speed": 1},
                 {"source": "grid", "mode": "screen", "opacity": .4, "enabled": False, "key": "none", "threshold": .35,
                  "softness": .12, "effect": "none", "speed": 1},
                 {"source": "rings", "mode": "normal", "opacity": .2, "enabled": False, "key": "none", "threshold": .35,
                  "softness": .12, "effect": "none", "speed": 1}]
        code, r = post("/vj/command", {"op": "edit", "layers": scene})
        check(code == 200, "the scene with the live layer goes into the booth's preview", code)
        code, r = post("/vj/command", {"op": "take"})
        check(code == 400 and "has not allowed mixing" in json.dumps(r), "taking it is refused, with the reason", r)
        mix["on"] = True
        st = wait(lambda s: layer(s).get("problem") is None, 15)
        check(layer(st).get("problem") is None and layer(st).get("label") == "Live: Lumen",
              "allowed at the portal: mixable within seconds", layer(st))
        code, r = post("/vj/command", {"op": "take"})
        check(code == 200, "now the take is accepted", code)
        time.sleep(1.0)
        c = composite()
        check(magenta(c), "the guest's picture is in the booth's output", [round(x) for x in c])
        code, r = post("/command", {"op": "select_video", "source": "visual:booth", "origin": "operator", "actor": "check",
                                    "idempotency_key": uuid.uuid4().hex})
        st = wait(lambda s: s["engine"]["video_bus"] == "visual:booth" and s.get("visual_credit") == "Lumen", 10)
        check(st["smart_vj"]["live_programme"] == ["Lumen"] and st.get("visual_credit") == "Lumen",
              "on air: the booth names the guest in its mix, and the visuals credit is theirs",
              {"in mix": st["smart_vj"]["live_programme"], "credit": st.get("visual_credit")})
        t0 = time.monotonic()
        mix["on"] = False                                          # the guest stops it, during the set
        st = wait(lambda s: s["smart_vj"]["live_programme"] == [] and s.get("visual_credit") is None, 15)
        took = time.monotonic() - t0
        c = composite()
        check(st["smart_vj"]["live_programme"] == [] and st.get("visual_credit") is None and max(c) < 12,
              "withdrawn: out of the mix and the credit within seconds", {"s": round(took, 1), "rgb": [round(x) for x in c]})
        logged = (root / "engine.log").read_text()
        check("booth mix: Lumen (was no guest)" in logged and "booth mix: no guest (was Lumen)" in logged,
              "each change of who is in the mix is logged")
        mix["on"] = True
        wait(lambda s: layer(s).get("problem") is None, 15)
        time.sleep(0.6)
        check(magenta(composite()), "allowed again: back in the mix (the scene still names the layer)")
        code, r = post("/command", {"op": "kill_source", "source": "live/vj-a", "origin": "operator", "actor": "check",
                                    "idempotency_key": uuid.uuid4().hex})
        time.sleep(0.4)
        c = composite()
        st = get()
        check(max(c) < 12 and str(layer(st).get("problem", "")).startswith("killed"),
              "Kill: black at once, and the reason is shown", {"rgb": [round(x) for x in c], "why": layer(st).get("problem")})
        changes = [l.split("booth mix: ", 1)[1].strip() for l in (root / "engine.log").read_text().splitlines() if "booth mix: " in l]
        check(changes == ["Lumen (was no guest)", "no guest (was Lumen)", "Lumen (was no guest)", "no guest (was Lumen)"],
              "exactly four changes: allowed, withdrawn, allowed, killed (the layer never flaps)", changes)
    finally:
        if sender is not None:
            sender.terminate()
        try:
            post("/shutdown", {})
        except Exception:
            pass
        try:
            engine.wait(timeout=12)
        except subprocess.TimeoutExpired:
            engine.kill(); engine.wait()
        portal.shutdown()
        log.close()
    bad = [n for ok, n, _ in results if not ok]
    print("ALL PASS" if not bad else f"{len(bad)} FAILED: " + "; ".join(bad), flush=True)
    if bad:
        print((root / "engine.log").read_text()[-6000:])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
