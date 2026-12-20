"""Smart VJ on the real engine: the output flash monitor on the finished programme picture.

    PYTHONPATH=. python3 tools/vj_output_flash_check.py      (from platform/engine)

A recorded set whose picture flickers at 6 Hz (12 changes a second) is taken as the picture, with a 4 s safety delay.
Run twice, once per flash policy (CLUB66_FLASH_POLICY):
  block  the monitor must trip within two seconds, move the picture to safe, replace what the delay still holds,
         raise a critical alert and latch the booth, while the music selection stays as it was. An operator's Reset
         black clears the alert.
  warn   (the default; Director, 20 Dec) nothing is cut: the flickering picture stays on air, the delay is not
         replaced, the booth is not latched; a warning appears within two seconds and clears by itself once the
         picture has been calm for 15 s.
The booth's own gate never sees this source: this is the programme-level check (graphics included).
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def main() -> None:
    for policy in ("block", "warn"):
        check(policy)


def check(policy: str) -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        flicker, calm, rec, log = root / "flicker.mp4", root / "calm.wav", root / "out.flv", root / "engine.log"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=30",
                        "-f", "lavfi", "-i", "sine=frequency=330:duration=30", "-vf",
                        "format=gray,geq=lum='255*mod(floor(T*12),2)',format=yuv420p", "-c:v", "mpeg4", "-q:v", "3",
                        "-c:a", "aac", "-shortest", str(flicker)], check=True, timeout=60)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=40",
                        str(calm)], check=True, timeout=30)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        token, url = "fixture-token", f"http://127.0.0.1:{port}"
        env = {**os.environ, "CLUB66_OPERATOR_TOKEN": token, "CLUB66_FLASH_POLICY": policy}
        for k in ("CLUB66_OUTPUT_2", "CLUB66_OUTPUT_3", "CLUB66_PORTAL_URL", "CLUB66_DESTINATION_ID", "CLUB66_ARCHIVE_DIR",
                  "CLUB66_VISUALS"):
            env.pop(k, None)
        cmd = [sys.executable, "-m", "club66_engine.playout", "--smart-vj", "--output", str(rec), "--assets", "",
               "--state-dir", "", "--file", f"flicker={flicker}", "--file", f"calm={calm}", "--port", str(port),
               "--preset", "ultrafast", "--video-kbps", "1500", "--delay-seconds", "4"]

        def get():
            with urllib.request.urlopen(url + "/state", timeout=4) as r:
                return json.load(r)

        def post(path, body):
            if path == "/vj/command":
                st = get()["smart_vj"]
                body = {**body, "request_id": uuid.uuid4().hex, "session": st["session"], "expected_revision": st["revision"]}
            req = urllib.request.Request(url + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, json.load(r)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)

        def wait(pred, secs=20):
            end = time.monotonic() + secs
            last = None
            while time.monotonic() < end:
                if proc.poll() is not None:
                    raise AssertionError("engine exited")
                try:
                    last = get()
                    if pred(last):
                        return last
                except (OSError, ValueError):
                    pass
                time.sleep(0.1)
            raise AssertionError("timed out: " + json.dumps(last)[:2000] if last else "timed out")

        with log.open("w") as fh:
            proc = subprocess.Popen(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT)
            try:
                wait(lambda s: s["programme"]["frames"] > 20 and s["smart_vj"] is not None)
                assert post("/command", {"op": "select_audio", "source": "file:calm"})[0] == 200
                wait(lambda s: s["engine"]["audio_bus"] == "file:calm")
                time.sleep(1.5)
                before = get()
                assert not any(a["key"] == "output_flash" for a in before["alerts"]), before["alerts"]
                dumps_before = before["programme"]["delay"].get("dumps", 0)
                t0 = time.monotonic()
                assert post("/command", {"op": "select_video", "source": "file:flicker"})[0] == 200
                tripped = wait(lambda s: any(a["key"] == "output_flash" for a in s["alerts"]), 6)
                took = time.monotonic() - t0
                if policy == "warn":
                    alert = next(a for a in tripped["alerts"] if a["key"] == "output_flash")
                    time.sleep(5)
                    later = get()
                    trips = later["smart_vj"]["output_flash"]["trips_recent"]
                    res = {"warned_after_s": round(took, 2), "level": alert["level"], "video_now": later["engine"]["video_bus"],
                           "dumps": later["programme"]["delay"].get("dumps", 0) - dumps_before,
                           "booth_black": later["smart_vj"]["black"], "action": trips[-1].get("action") if trips else None,
                           "message": alert["message"][:120]}
                    print("OUTPUT_FLASH_WARN", json.dumps(res), flush=True)
                    assert took < 3.0 and alert["level"] == "warning", res
                    assert res["video_now"] == "file:flicker" and res["dumps"] == 0 and not res["booth_black"], res
                    assert res["action"] == "warned" and "nothing was cut" in alert["message"], res
                    assert post("/command", {"op": "select_video", "source": "file:calm"})[0] in (200, 409)
                    assert post("/command", {"op": "cut_video"})[0] == 200          # a calm picture: the slate
                    wait(lambda s: not any(a["key"] == "output_flash" for a in s["alerts"]), 25)
                    print("OUTPUT_FLASH_PASS warn", flush=True)
                    return
                after = wait(lambda s: s["engine"]["video_bus"] != "file:flicker", 3)
                trips = after["smart_vj"]["output_flash"]["trips_recent"]
                res = {"tripped_after_s": round(took, 2), "video_now": after["engine"]["video_bus"],
                       "audio_now": after["engine"]["audio_bus"], "dumps": after["programme"]["delay"].get("dumps", 0) - dumps_before,
                       "booth_black": after["smart_vj"]["black"], "reason": trips[-1]["reason"] if trips else None}
                print("OUTPUT_FLASH", json.dumps(res), flush=True)
                assert took < 3.0, res
                assert res["audio_now"] == "file:calm", res                   # music selection unchanged
                assert res["dumps"] >= 1, res                                  # held programme replaced
                assert res["booth_black"], res                                 # booth latched until a reset
                assert post("/vj/command", {"op": "reset_black"})[0] == 200
                cleared = wait(lambda s: not any(a["key"] == "output_flash" for a in s["alerts"]), 4)
                assert not cleared["smart_vj"]["black"]
                print("OUTPUT_FLASH_PASS block", flush=True)
            finally:
                if proc.poll() is None:
                    try:
                        post("/shutdown", {})
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        proc.kill(); proc.wait()
                text = log.read_text()
                if "OUTPUT_FLASH_PASS" not in text and ("Traceback" in text or proc.returncode not in (0, None)):
                    print(text[-6000:], flush=True)


if __name__ == "__main__":
    main()
