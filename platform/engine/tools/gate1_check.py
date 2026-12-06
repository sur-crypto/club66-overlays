"""Gate I check: run the real playout engine against synthetic sources and verify the output.

Each source has a unique colour and tone so the recording can be checked:
    live/a       SRT, red,     440 Hz     (remote artist A)
    live/b       SRT, blue,    880 Hz     (remote artist B)
    file:set1    file, green,  660 Hz     (recorded set)
    station:loop file, magenta, 330 Hz    (continuity; its audio must never air in visual override)
    safe         near-black slate, silence

Scenario covers AT-01 (two simultaneous inputs), AT-02 (live/recorded alternation
without restarting the encoder), AT-03 (visual override keeps music), AT-04
(input loss -> fallback), AT-05/06 at logic level on the real pipeline (kill,
latched stop, explicit resume restores nothing).

usage: python3 gate1_check.py <workdir> [overlay.png]
Needs: gst-launch-1.0, ffmpeg/ffprobe, numpy; engine runs on /usr/bin/python3.12 (python3-gi).
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

ENGINE_DIR = Path(__file__).resolve().parents[1]
TOKEN = "gate1-local-test-token"
PORT = 8711
COLOURS = {"red": (192, 32, 32), "blue": (32, 64, 192), "green": (32, 160, 32),
           "magenta": (192, 32, 192), "slate": (6, 6, 6)}
TONES = {"live/a": 440, "live/b": 880, "file:set1": 660, "station:loop": 330}


def sh(*a, **kw):
    return subprocess.run(a, check=True, capture_output=True, text=True, **kw)


def make_media(w: Path):
    for name, colour, hz in (("set1", "0x20a020", 660), ("loop", "0xc020c0", 330)):
        sh("ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={colour}:s=640x360:r=30:d=12",
           "-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000:duration=12",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
           str(w / f"{name}.mp4"))


def publisher(port: int, argb: str, hz: int):
    return subprocess.Popen([
        "gst-launch-1.0", "-q",
        "videotestsrc", "is-live=true", "pattern=solid-color", f"foreground-color={argb}", "!",
        "video/x-raw,width=640,height=360,framerate=30/1", "!",
        "x264enc", "tune=zerolatency", "speed-preset=ultrafast", "bitrate=600", "key-int-max=30", "!",
        # Repeat SPS/PPS on every keyframe, as OBS does for SRT, so a late joiner can decode.
        "h264parse", "config-interval=-1", "!", "queue", "!", "mux.",
        "audiotestsrc", "is-live=true", "wave=sine", f"freq={hz}", "volume=0.5", "!",
        "audioconvert", "!", "avenc_aac", "!", "aacparse", "!", "queue", "!", "mux.",
        # 7 x 188-byte TS packets = 1316 bytes, the SRT live-mode payload size (OBS/FFmpeg do this).
        "mpegtsmux", "name=mux", "alignment=7", "!", "srtsink", f"uri=srt://127.0.0.1:{port}?mode=caller", "latency=200",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def api(method, path, body=None, auth=True):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    if auth:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def cpu_seconds(pid: int) -> float:
    f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")


def frame_rgb(flv: Path, t: float) -> tuple[int, int, int]:
    """Mean RGB of the top-right region (clear of the lower-third overlay)."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(flv), "-frames:v", "1",
                          "-vf", "crop=480:260:1400:40", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    px = np.frombuffer(raw, np.uint8).reshape(-1, 3)
    return tuple(int(x) for x in px.mean(axis=0))


def classify(rgb) -> str:
    return min(COLOURS, key=lambda k: sum((a - b) ** 2 for a, b in zip(rgb, COLOURS[k])))


def audio_hz(flv: Path, t: float) -> tuple[float, float]:
    """Dominant frequency and RMS dBFS of half a second of programme audio."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-t", "0.5", "-i", str(flv),
                          "-vn", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / 48000)[spec.argmax()]), float(rms)


def nearest_tone(hz, rms):
    if rms < -60:
        return "silence"
    return min(TONES, key=lambda k: abs(TONES[k] - hz))


def main(work: str, overlay: str | None = None):
    w = Path(work)
    w.mkdir(parents=True, exist_ok=True)
    flv = w / "programme.flv"
    flv.unlink(missing_ok=True)
    make_media(w)

    def fresh_state(w):
        d = w / "state"
        d.mkdir(exist_ok=True)
        for f in d.iterdir():
            if f.is_file():
                f.unlink()
        return d

    env = {**os.environ, "CLUB66_OPERATOR_TOKEN": TOKEN, "PYTHONPATH": str(ENGINE_DIR)}
    engine = subprocess.Popen([
        "/usr/bin/python3.12", "-m", "club66_engine.playout", "--output", str(flv), "--port", str(PORT),
        "--srt", "a=9101", "--srt", "b=9102", "--file", f"set1={w/'set1.mp4'}",
        "--station-loop", str(w / "loop.mp4"), *(["--overlay", overlay] if overlay else []),
        # Its own, empty state folder: a stop or kill from an earlier run is remembered by design and would leak in.
        "--state-dir", str(fresh_state(w)),
    ], env=env, stdout=open(w / "engine.log", "w"), stderr=subprocess.STDOUT)
    pubs = {}
    marks: list[tuple[float, str, str]] = []   # (programme time, expected video, expected audio)
    results = {}
    try:
        for _ in range(50):
            time.sleep(0.2)
            try:
                api("GET", "/state")
                break
            except OSError:
                pass
        pubs["a"] = publisher(9101, "0xffc02020", 440)
        pubs["b"] = publisher(9102, "0xff2040c0", 880)

        def wait_live(ids, timeout=15):
            end = time.time() + timeout
            while time.time() < end:
                src = api("GET", "/state")[1]["sources"]
                if all((src[i]["video_age_s"] or 99) < 0.5 and (src[i]["audio_age_s"] or 99) < 0.5 for i in ids):
                    return True
                time.sleep(0.2)
            return False

        results["AT-01 two live inputs connected at once"] = wait_live(["live/a", "live/b"])
        cpu0, wall0 = cpu_seconds(engine.pid), time.time()

        def t():
            return api("GET", "/state")[1]["programme"]["uptime_s"]

        def cmd(op, expect=True, auth=True, **kw):
            code, body = api("POST", "/command", {"op": op, "actor": "gate1", **kw}, auth=auth)
            ok = body.get("accepted") is expect
            if not ok:
                print(f"  unexpected ack for {op} {kw}: {body}")
            return ok

        def hold(seconds, video, audio):
            start = t()
            time.sleep(seconds)
            marks.append((start + seconds / 2, video, audio))

        steps = []
        first_take = t()   # engine uptime at the first TAKE; calibrated against the recording below
        steps.append(cmd("take_source", source="live/a")); hold(4, "red", "live/a")
        steps.append(cmd("select_video", source="station:loop")); hold(4, "magenta", "live/a")      # AT-03
        steps.append(cmd("take_source", source="live/b")); hold(4, "blue", "live/b")
        steps.append(cmd("take_source", source="file:set1")); hold(4, "green", "file:set1")         # AT-02
        steps.append(cmd("take_source", source="live/a")); hold(4, "red", "live/a")
        results["AT-02/03 routing commands accepted"] = all(steps)

        # AT-04: artist A's connection dies while on air.
        # Freshest of three looks over ~0.6 s: one status read can land between two frames
        # when this machine is busy; the engine's own stale threshold is 2 s.
        samples = []
        for _ in range(3):
            pre = api("GET", "/state")[1]
            samples.append(pre["sources"]["live/a"]["video_age_s"] or 99)
            time.sleep(0.2)
        a_on_air = (pre["engine"]["video_bus"], pre["engine"]["audio_bus"]) == ("live/a", "live/a") \
            and min(samples) < 0.5
        results["live/a on air and healthy before loss"] = a_on_air
        pubs["a"].send_signal(signal.SIGKILL)
        lost = time.time()
        switched_video = switched_audio = None
        while time.time() - lost < 12 and not (switched_video and switched_audio):
            e = api("GET", "/state")[1]["engine"]
            if switched_video is None and e["video_bus"] == "station:loop":
                switched_video = time.time() - lost
            if switched_audio is None and e["audio_bus"] == "safe:silence":
                switched_audio = time.time() - lost
            time.sleep(0.1)
        results[f"AT-04 video fallback on input loss ({switched_video and round(switched_video,1)} s)"] = bool(switched_video)
        results[f"AT-04 audio fallback on input loss ({switched_audio and round(switched_audio,1)} s)"] = bool(switched_audio)
        hold(3, "magenta", "silence")

        # AT-05 (logic on real pipeline): kill B while on air, then it must not come back.
        cmd("take_source", source="live/b"); hold(3, "blue", "live/b")
        results["kill requires authorization"] = cmd("kill_source", expect=False, auth=False, source="live/b")
        results["kill accepted"] = cmd("kill_source", source="live/b")
        hold(3, "slate", "silence")
        results["killed source blocked"] = cmd("take_source", expect=False, source="live/b")
        killed_state = api("GET", "/state")[1]["sources"]["live/b"]
        results["killed source pipeline torn down"] = not killed_state["running"]

        # AT-06: latched stop; nothing restarts output until authorized resume.
        cmd("take_source", source="file:set1"); hold(3, "green", "file:set1")
        results["stop accepted"] = cmd("stop_all_output")
        stop_t = t()
        time.sleep(3)
        results["take refused while stopped"] = cmd("take_source", expect=False, source="file:set1")
        results["unauthorized resume refused"] = cmd("resume", expect=False, auth=False)
        results["authorized resume accepted"] = cmd("resume")
        resume_t = t()
        e = api("GET", "/state")[1]["engine"]
        results["resume restores no source"] = (e["video_bus"], e["audio_bus"]) == ("safe:slate", "safe:silence")
        hold(3, "slate", "silence")

        status = api("GET", "/state")[1]
        cpu = (cpu_seconds(engine.pid) - cpu0) / (time.time() - wall0)
        frames, uptime = status["programme"]["frames"], status["programme"]["uptime_s"]
        api("POST", "/shutdown")
        engine.wait(timeout=20)
    finally:
        for p in pubs.values():
            p.kill()
        if engine.poll() is None:
            engine.kill()

    # ------------------------------------------------------------------ analyse the recording
    probe = json.loads(sh("ffprobe", "-v", "error", "-show_streams", "-of", "json", str(flv)).stdout)["streams"]
    v = next(s for s in probe if s["codec_type"] == "video")
    a = next(s for s in probe if s["codec_type"] == "audio")
    keys = [float(x.strip(",")) for x in sh("ffprobe", "-v", "error", "-select_streams", "v", "-skip_frame", "nokey",
                                  "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(flv)).stdout.split() if x.strip(",")]
    gaps = np.diff(keys)
    pts = np.array([float(x.strip(",")) for x in sh("ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                         "packet=pts_time", "-of", "csv=p=0", str(flv)).stdout.split() if x.strip(",")])
    big_gap = float(np.diff(np.sort(pts)).max())

    print("\nOUTPUT")
    # Measured frame rate from packet timestamps (outside the stop gap). FLV's nominal rate
    # (r_frame_rate) is guessed from 1 ms timestamps and differs between ffprobe versions.
    d = np.diff(np.sort(pts))
    fps = 1 / float(np.median(d[d < 1]))
    print(f"  video {v['codec_name']} {v.get('profile')} {v['width']}x{v['height']} @ {fps:.2f} fps measured"
          f" (container nominal {v['r_frame_rate']})")
    print(f"  audio {a['codec_name']} {a['sample_rate']} Hz {a['channels']} ch")
    print(f"  keyframe interval: median {np.median(gaps):.2f} s (min {gaps.min():.2f}, max {gaps.max():.2f}) excluding stop gap")
    print(f"  engine CPU {cpu*100:.0f}% of one core (4 available); frames {frames} in {uptime:.0f}s = {frames/uptime:.1f} fps")
    print(f"  largest gap in video packets: {big_gap:.1f} s (stop held {resume_t - stop_t:.1f} s)")
    spec_ok = (v["codec_name"] == "h264" and (v["width"], v["height"]) == (1920, 1080) and abs(fps - 30) < 0.5
               and a["codec_name"] == "aac" and a["sample_rate"] == "48000" and a["channels"] == 2)
    results["output format matches spec §10"] = spec_ok
    results["2 s keyframes"] = abs(float(np.median(gaps)) - 2.0) < 0.05
    results["sustained 30 fps encode (above 29 fps; CPU headroom)"] = frames / uptime > 29
    results["output dropped while stopped (AT-06)"] = big_gap >= (resume_t - stop_t) - 0.5

    print("\nTIMELINE  (programme time: expected -> measured)")
    timeline_ok = True
    # Engine uptime and recording time differ by a startup offset that varies run to run.
    # Calibrate it: find the first frame of artist A (red) after the first TAKE.
    offset = 0.0
    for k in range(0, 40):
        probe_t = max(first_take - 1.0, 0) + k * 0.1
        if classify(frame_rgb(flv, probe_t)) == "red":
            offset = probe_t - first_take
            break
    print(f"  uptime -> recording offset: {offset:+.1f} s")
    for at, ev, ea in marks:
        at += offset
        rgb = frame_rgb(flv, at)
        hz, rms = audio_hz(flv, at - 0.25)   # 1 s window would straddle 3 s segments; use 0.5 s
        mv, ma = classify(rgb), nearest_tone(hz, rms)
        ok = mv == ev and ma == ea
        timeline_ok &= ok
        print(f"  {at:6.1f}s  video {ev:8} -> {mv:8} {rgb}   audio {ea:12} -> {ma:12} ({hz:.0f} Hz, {rms:.0f} dBFS)  {'OK' if ok else 'FAIL'}")
    results["every segment shows the expected picture and sound"] = timeline_ok

    print("\nRESULTS")
    for k, ok in results.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {k}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
