"""Smart VJ on the real engine: bar-quantised takes on a set's analysed beat grid, measured in the encoded recording.

    PYTHONPATH=. python3 tools/vj_grid_engine_check.py [--offset-ms N]      (from platform/engine)

A 40 s set of 1 kHz ticks at 120 BPM (louder on each downbeat) carries an exact beat-grid sidecar, so this measures the
engine path, not the analysis. The booth alternates a dark and a bright scene with instant takes quantised to the bar.
Afterwards each picture change in the recording is compared with the nearest downbeat tick in the recorded sound.
Prints GRID_ALIGNMENT with median, p95 and mean signed offset (picture minus sound, ms). To calibrate a host, run
with --offset-ms 0 and use minus the mean as --smart-vj-grid-offset-ms. Targets (Smart VJ addendum SVJ-02): median |offset| <= 50 ms, p95 <= 100 ms.
Frames are 33.3 ms at 30 fps, so a change can only be seen to within one frame.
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
import wave
from pathlib import Path

import numpy as np

from club66_engine.vj_grid import file_identity, sidecar_for

SR, BPM, DUR = 48000, 120.0, 40
BEAT = 60 / BPM


def make_set(path: Path) -> None:
    y = np.zeros(SR * DUR, np.float32)
    n = np.arange(480)
    tick = np.sin(2 * np.pi * 1000 * n / SR) * np.exp(-n / 120)
    for k in range(int(DUR / BEAT)):
        p = int(round(k * BEAT * SR))
        y[p:p + len(tick)] += tick * (0.8 if k % 4 == 0 else 0.25)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    beats = [round(k * BEAT, 4) for k in range(int(DUR / BEAT))]
    sidecar_for(path).write_text(json.dumps({"version": 1, "source": {"name": path.name, **file_identity(path)},
                                             "duration_s": DUR, "tempo_bpm": BPM, "beats": beats, "bars": beats[::4],
                                             "section_bars": [0]}))


def picture_changes(rec: Path) -> tuple[list[float], float, float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-f", "lavfi", "-i",
                          f"movie={rec},signalstats", "-show_entries", "frame=pts_time:frame_tags=lavfi.signalstats.YAVG",
                          "-of", "json"], capture_output=True, text=True, check=True).stdout
    frames = [(float(f["pts_time"]), float(f["tags"]["lavfi.signalstats.YAVG"]))
              for f in json.loads(out)["frames"] if "tags" in f]
    ys = np.array([y for _, y in frames])
    lo, hi = np.percentile(ys, 5), np.percentile(ys, 95)
    mid = (lo + hi) / 2
    changes = [t for (t0, y0), (t, y) in zip(frames, frames[1:]) if (y0 - mid) * (y - mid) < 0]
    return changes, float(lo), float(hi)


def downbeats(rec: Path) -> list[float]:
    start = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                                             "stream=start_time", "-of", "json", str(rec)], capture_output=True,
                                            text=True, check=True).stdout)["streams"][0].get("start_time") or 0)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(rec), "-map", "a:0", "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    a = np.abs(np.frombuffer(pcm, "<f4"))
    loud = a.max()
    out, i = [], 0
    idx = np.flatnonzero(a > 0.5 * loud)                  # downbeat ticks only (the others are at a third)
    for j in idx:
        if not out or j / SR - out[-1] > 0.2:
            out.append(j / SR)
    return [start + t for t in out]


def main() -> None:
    offset_ms = float(sys.argv[sys.argv.index("--offset-ms") + 1]) if "--offset-ms" in sys.argv else None
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        wav, rec, log = root / "bars.wav", root / "grid.flv", root / "engine.log"
        make_set(wav)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        token, url = "fixture-token", f"http://127.0.0.1:{port}"
        env = {**os.environ, "CLUB66_OPERATOR_TOKEN": token}
        for k in ("CLUB66_OUTPUT_2", "CLUB66_OUTPUT_3", "CLUB66_PORTAL_URL", "CLUB66_DESTINATION_ID", "CLUB66_ARCHIVE_DIR",
                  "CLUB66_VISUALS"):
            env.pop(k, None)
        cmd = [sys.executable, "-m", "club66_engine.playout", "--smart-vj", "--output", str(rec), "--assets", "",
               "--state-dir", "", "--file", f"bars={wav}", "--port", str(port), "--preset", "ultrafast",
               "--video-kbps", "1500", "--delay-seconds", "0"]
        if offset_ms is not None:                     # otherwise the engine's calibrated default
            cmd += ["--smart-vj-grid-offset-ms", str(offset_ms)]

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
            raise AssertionError("timed out: " + str(last)[:1200])

        takes = 0
        with log.open("w") as fh:
            proc = subprocess.Popen(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT)
            try:
                wait(lambda s: s["programme"]["frames"] > 20 and s["smart_vj"] is not None)
                assert post("/command", {"op": "select_audio", "source": "file:bars"})[0] == 200
                st = wait(lambda s: s["smart_vj"]["grid"] and s["smart_vj"]["clock"].get("locked"), 15)
                print("GRID_CLOCK", json.dumps(st["smart_vj"]["clock"]), flush=True)
                code, ack = post("/vj/command", {"op": "tempo", "bpm": 128})
                assert code >= 400 and not ack.get("accepted"), ack           # manual tempo refused on a grid
                layers = st["smart_vj"]["preview"]
                for i, l in enumerate(layers):
                    l.update(enabled=(i == 0), mode="normal", effect="none", key="none", opacity=0.0)
                layers[0]["source"] = "grid"
                assert post("/vj/command", {"op": "edit", "layers": layers})[0] == 200
                assert post("/vj/command", {"op": "take", "beats": 0})[0] == 200
                wait(lambda s: s["smart_vj"]["ready"])
                assert post("/command", {"op": "select_video", "source": "visual:booth"})[0] == 200
                wait(lambda s: s["engine"]["video_bus"] == "visual:booth")
                bright = True
                while get()["smart_vj"]["clock"]["bar"] < 17:                  # 8 takes, one every other bar
                    layers[0]["opacity"] = 1.0 if bright else 0.0
                    assert post("/vj/command", {"op": "edit", "layers": layers})[0] == 200
                    code, r = post("/vj/command", {"op": "take", "beats": 4, "fade": 0})
                    assert code == 200, r
                    wait(lambda s: s["smart_vj"]["pending_at"] is None if "pending_at" in s["smart_vj"]
                         else s["smart_vj"]["programme"][0]["opacity"] == layers[0]["opacity"], 4)
                    takes += 1
                    bright = not bright
                    time.sleep(1.2)                                            # into the next bar
                time.sleep(1.0)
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
                if proc.returncode not in (0, None) or "Traceback" in log.read_text():
                    print(log.read_text()[-6000:], flush=True)
        changes, lo, hi = picture_changes(rec)
        beats = downbeats(rec)
        offsets = []
        for t in changes:
            near = min(beats, key=lambda b: abs(b - t))
            if abs(near - t) < 2 * BEAT:
                offsets.append(t - near)
        assert takes >= 6 and len(offsets) >= 6, (takes, len(changes), len(beats))
        mags = sorted(abs(o) for o in offsets)
        res = {"takes": takes, "changes": len(changes), "matched": len(offsets),
               "median_abs_ms": round(1000 * mags[len(mags) // 2], 1),
               "p95_abs_ms": round(1000 * mags[min(len(mags) - 1, int(len(mags) * .95))], 1),
               "mean_signed_ms": round(1000 * float(np.mean(offsets)), 1),
               "offsets_ms": [round(1000 * o, 1) for o in offsets], "offset_setting_ms": offset_ms,
               "luma_dark_bright": [round(lo, 1), round(hi, 1)]}
        print("GRID_ALIGNMENT", json.dumps(res), flush=True)
        assert res["median_abs_ms"] <= 50 and res["p95_abs_ms"] <= 100, res


if __name__ == "__main__":
    main()
