"""Visual Booth capacity on show-size hardware (Monday 14 Dec), with the stall watcher running throughout.

    python3 tools/vj_capacity.py --gl 1280x720 --minutes 20 --out DIR       (from platform/engine)

Starts a private engine: no stream (the programme is encoded to a local file, removed at the end), no portal,
no secrets.
Show encoder settings: veryfast, 4500 kb/s, 15 s delay. The GL booth runs at --gl with three 1080p H.264 clips.
The booth goes on programme and the scene changes every 2 s: sources, effects and blend modes, each with a 0.5 s
dissolve, nothing strobing. tools/stall_watch.py watches the engine for the whole run.
Every 5 s it samples programme fps, renderer fps, engine CPU and RSS, and the /state response time.
At the end it prints CAPACITY <json> and exits non-zero if a criterion fails:
  programme >= 29 fps in >= 99 % of samples; renderer >= 25 fps in >= 99 %; engine CPU p95 <= 70 % of the vCPUs;
  no stall (no 10 s without a /state answer); no render error; booth still on programme; engine alive at the end.
Also reports the start-up time (process start to the first /state answer, and to 30 programme frames).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EFFECTS = ("none", "monochrome", "mirror", "pixelate", "fold", "kaleidoscope", "invert")
MODES = ("normal", "screen", "add", "overlay", "soft_light", "lighten", "multiply", "difference")
CLIPS = {"clipa": "testsrc2=size=1920x1080:rate=30",
         "clipb": "testsrc=size=1920x1080:rate=30",
         "clipc": "smptehdbars=size=1920x1080:rate=30,hue=H=2*PI*t/10"}


def pct(xs, q):
    return float(np.percentile(np.array(xs, float), q)) if xs else None


def fixtures(root: Path) -> tuple[Path, Path]:
    wav = root / "pulse.wav"; sr = 48000
    y = np.zeros(sr * 32, np.float32)
    click = .48 * np.sin(2 * np.pi * 90 * np.arange(3840) / sr) * np.exp(-np.arange(3840) / 1000)
    for p in range(0, len(y) - len(click), round(sr * 60 / 124)):
        y[p:p + len(click)] = click
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((y * 32767).astype("<i2").tobytes())
    assets = {}
    for cid, src in CLIPS.items():
        clip = root / f"{cid}.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-t", "10", "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", "-b:v", "8M", str(clip)], check=True, timeout=300)
        assets[cid] = {"file": clip.name, "sha256": hashlib.sha256(clip.read_bytes()).hexdigest(),
                       "title": f"Generated capacity fixture {cid}", "credit": "CLUB66 test fixture", "duration_s": 10,
                       "approved": True, "photosensitive_safe": True,
                       "rights": {"uses": ["live", "recording", "composite", "modify"], "destinations": ["recording"],
                                  "expires": "2099-12-31T00:00:00Z", "credit_mode": "metadata",
                                  "evidence": "generated test fixture, no external rights"}}
    manifest = root / "staging-clips.json"; manifest.write_text(json.dumps({"assets": assets}))
    return wav, manifest


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gl", required=True, help="GL booth size, e.g. 1280x720 or 1920x1080")
    p.add_argument("--minutes", type=float, default=20.0)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    wav, manifest = fixtures(out)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    url, token = f"http://127.0.0.1:{port}", uuid.uuid4().hex
    env = {**os.environ, "CLUB66_OPERATOR_TOKEN": token}
    for k, v in {"GST_GL_PLATFORM": "egl", "GST_GL_WINDOW": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1"}.items():
        env.setdefault(k, v)
    for k in ("CLUB66_OUTPUT", "CLUB66_OUTPUT_2", "CLUB66_OUTPUT_3", "CLUB66_PORTAL_URL", "CLUB66_DESTINATION_ID",
              "CLUB66_ARCHIVE_DIR", "CLUB66_VISUALS"):
        env.pop(k, None)
    cmd = [sys.executable, "-m", "club66_engine.playout", "--smart-vj", "--smart-vj-library", str(manifest),
           "--smart-vj-clip", "clipa", "--smart-vj-clip", "clipb", "--smart-vj-clip", "clipc", "--smart-vj-gl", a.gl,
           "--output", str(out / "programme.flv"), "--assets", "", "--state-dir", "", "--file", f"pulse={wav}", "--port", str(port),
           "--preset", "veryfast", "--video-kbps", "4500", "--delay-seconds", "15"]
    ncpu = os.cpu_count() or 1; tick = os.sysconf("SC_CLK_TCK")
    res = {"gl": a.gl, "minutes": a.minutes, "vcpus": ncpu, "samples": 0, "programme_fps": [], "renderer_fps": [],
           "cpu_cores": [], "rss_mb": [], "state_ms": [], "state_failures": 0, "refused": [], "errors": []}

    def get(path="/state", timeout=4):
        with urllib.request.urlopen(url + path, timeout=timeout) as r:
            return json.load(r)

    def post(path, body):
        if path == "/vj/command" and "request_id" not in body:
            st = get()["smart_vj"]
            body = {**body, "request_id": uuid.uuid4().hex, "session": st["session"], "expected_revision": st["revision"]}
        req = urllib.request.Request(url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def cpu_s(pid):
        f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / tick

    def rss_mb(pid):
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
        return None

    log = (out / "engine.log").open("w")
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=str(HERE.parent), env=env, stdout=log, stderr=subprocess.STDOUT)
    watch = subprocess.Popen([sys.executable, str(HERE / "stall_watch.py"), "--pid", str(proc.pid), "--url", url + "/state",
                              "--out", str(out / "stall-watch"), "--stall-s", "10", "--seconds", str(a.minutes * 60 + 120)],
                             stdout=(out / "stall-watch.txt").open("w"), stderr=subprocess.STDOUT)
    ok = False
    try:
        first = None
        while time.monotonic() - t0 < 120:
            if proc.poll() is not None:
                raise RuntimeError("engine exited during start-up")
            try:
                st = get(timeout=2)
                first = first or time.monotonic() - t0
                if st["programme"]["frames"] >= 30 and st.get("smart_vj") is not None:
                    res["startup_s"] = {"first_state": round(first, 2), "frames_30": round(time.monotonic() - t0, 2)}
                    break
            except (OSError, ValueError):
                pass
            time.sleep(.1)
        else:
            raise RuntimeError("engine not ready within 120 s")
        for body in ({"op": "select_audio", "source": "file:pulse"}, {"op": "select_video", "source": "visual:booth"}):
            code, r = post("/command", body)
            if code != 200:
                raise RuntimeError(f"{body} refused: {code} {r}")
        st = get()["smart_vj"]
        res["layers"] = len(st["preview"])
        srcs = [f"clip:{c}" for c in CLIPS] + ["rings", "grid", "grain", "signal"]
        end = t0 + a.minutes * 60; k = 0; next_sample = time.monotonic() + 20;  # 20 s to settle on the booth
        c_prev = (time.monotonic(), cpu_s(proc.pid))
        while time.monotonic() < end:
            if proc.poll() is not None:
                raise RuntimeError("engine exited during the run")
            k += 1
            try:
                st = get()["smart_vj"]
            except (OSError, ValueError):
                res["state_failures"] += 1; time.sleep(1); continue
            layers = [dict(l) for l in st["preview"]]
            layers[0].update(source=srcs[k % len(srcs)], speed=1, enabled=True, opacity=1, mode="normal",
                             effect=EFFECTS[k % len(EFFECTS)], key="none")
            if len(layers) > 1:
                layers[1].update(source=f"clip:{list(CLIPS)[(k + 1) % 3]}", speed=1, enabled=True, opacity=.6,
                                 mode=MODES[k % len(MODES)], effect=EFFECTS[(k + 3) % len(EFFECTS)], key="none")
            if len(layers) > 2:
                layers[2].update(source=srcs[(k + 4) % len(srcs)], speed=1, enabled=k % 2 == 0, opacity=.4,
                                 mode=MODES[(k + 2) % len(MODES)], effect="none", key="none")
            for body in ({"op": "edit", "layers": layers}, {"op": "take", "beats": 0, "fade": .5}):
                try:
                    code, r = post("/vj/command", body)
                except (OSError, ValueError) as e:
                    code, r = 0, {"error": type(e).__name__}
                if code != 200:
                    res["refused"].append({"t": round(time.monotonic() - t0), "op": body["op"], "code": code,
                                           "error": r.get("error")})
            pause_until = time.monotonic() + 2
            while time.monotonic() < pause_until:
                if time.monotonic() >= next_sample:
                    next_sample += 5
                    q = time.monotonic()
                    try:
                        s = get()
                    except (OSError, ValueError):
                        res["state_failures"] += 1; continue
                    res["state_ms"].append(round((time.monotonic() - q) * 1000, 1))
                    res["samples"] += 1
                    res["programme_fps"].append(s["programme"]["fps"] or 0)
                    vj = s.get("smart_vj") or {}
                    res["renderer_fps"].append(((vj.get("renderer") or {}).get("fps")) or 0)
                    now, c = time.monotonic(), cpu_s(proc.pid)
                    res["cpu_cores"].append(round((c - c_prev[1]) / (now - c_prev[0]), 2)); c_prev = (now, c)
                    res["rss_mb"].append(round(rss_mb(proc.pid), 1))
                    if vj.get("render_error") and vj["render_error"] not in res["errors"]:
                        res["errors"].append(vj["render_error"])
                    res["video_bus"] = s["engine"]["video_bus"]
                time.sleep(.1)
        ok = True
    except Exception as e:
        res["errors"].append(f"{type(e).__name__}: {e}")
    finally:
        res["alive_at_end"] = proc.poll() is None
        try:
            post("/command", {"op": "kill_source", "source": "visual:booth"})
        except Exception:
            pass
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(30)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait()
        try:
            watch.wait(30)
        except subprocess.TimeoutExpired:
            watch.terminate()
    rec = out / "programme.flv"
    res["recording_mb"] = round(rec.stat().st_size / 1e6, 1) if rec.exists() else None
    rec.unlink(missing_ok=True)                       # size only: the picture is generated test patterns
    wlog = (out / "stall-watch" / "watch.log")
    stalls = sum(" STALL " in l for l in wlog.read_text().splitlines()) if wlog.exists() else None
    pf, rf, cc = res["programme_fps"], res["renderer_fps"], res["cpu_cores"]
    summary = {
        "gl": a.gl, "vcpus": ncpu, "samples": res["samples"], "startup_s": res.get("startup_s"),
        "programme_fps": {"min": min(pf, default=None), "share_29": round(sum(f >= 29 for f in pf) / len(pf), 4) if pf else None},
        "renderer_fps": {"min": min(rf, default=None), "p5": pct(rf, 5), "share_25": round(sum(f >= 25 for f in rf) / len(rf), 4) if rf else None},
        "cpu_cores": {"p50": pct(cc[1:], 50), "p95": pct(cc[1:], 95), "p95_pct": round(100 * pct(cc[1:], 95) / ncpu, 1) if cc[1:] else None},
        "rss_mb": {"start": res["rss_mb"][0] if res["rss_mb"] else None, "end": res["rss_mb"][-1] if res["rss_mb"] else None},
        "state_ms": {"p95": pct(res["state_ms"], 95), "max": max(res["state_ms"], default=None), "failures": res["state_failures"]},
        "stalls": stalls, "refused": len(res["refused"]), "recording_mb": res["recording_mb"], "errors": res["errors"],
        "video_bus_at_end": res.get("video_bus"), "alive_at_end": res["alive_at_end"]}
    checks = {
        "programme >= 29 fps in >= 99 %": (summary["programme_fps"]["share_29"] or 0) >= .99,
        "renderer >= 25 fps in >= 99 %": (summary["renderer_fps"]["share_25"] or 0) >= .99,
        "engine CPU p95 <= 70 %": summary["cpu_cores"]["p95_pct"] is not None and summary["cpu_cores"]["p95_pct"] <= 70,
        "no stall": stalls == 0, "no render error": not res["errors"], "booth on programme": res.get("video_bus") == "visual:booth",
        "engine alive at the end": res["alive_at_end"], "ran the full time": ok}
    summary["checks"] = checks; summary["pass"] = all(checks.values())
    (out / "samples.json").write_text(json.dumps(res))
    (out / "capacity.json").write_text(json.dumps(summary, indent=1))
    print("CAPACITY " + json.dumps(summary), flush=True)
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
