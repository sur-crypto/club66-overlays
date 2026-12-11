#!/usr/bin/env python3
"""Fade evidence on the running show engine (Sophia / Marcus, 11 December, after E-1).

    sudo python3 fade-evidence.py <out dir>        (on the engine server, engine service running)

Sizing runs with fades forced off (S12), so it cannot show how picture changes look at the show's fade setting.
This drives a few takes on the real engine service at its configured fade, through its own command API (the
operator token is read from Secret Manager and never printed), and records for each take:
  - the programme picture's brightness about every 0.1 s for 2.5 s (a fade through black shows ONE dip; a double fade
    or a hitch shows two dips or a hold),
  - programme.picture_lag_s and fps around the take (E-1: the picture must follow at once),
  - a still of each station screen (framing: title-safe, nothing in the corners on station screens).
It ends on Starting soon. Output only to the bandwidth-test destination; run it only in rehearsal, never in a show.
"""
import io, json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

E = os.environ.get("C66_ENGINE", "http://127.0.0.1:8700")
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
TOKEN = os.environ.get("C66_TEST_TOKEN") or subprocess.run(["bash", "-c", "source /opt/club66/platform/infra/gcp/secrets.sh && club66_secret club66-operator-token"],
                       capture_output=True, text=True).stdout.strip()
if not TOKEN:
    sys.exit("no operator token (Secret Manager)")


def get(path):
    return urllib.request.urlopen(E + path, timeout=5).read()


def cmd(op, source=None, value=None):
    body = json.dumps({"op": op, "source": source, "value": value, "actor": "engineering/fade-evidence",
                       "idempotency_key": str(uuid.uuid4())}).encode()
    req = urllib.request.Request(E + "/command", data=body, method="POST",
                                 headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def luma(jpeg):
    from PIL import Image, ImageStat
    return round(ImageStat.Stat(Image.open(io.BytesIO(jpeg)).convert("L")).mean[0], 1)


st = json.loads(get("/state"))
cfg = st.get("config", {})
if not cfg.get("bandwidth_test") and not os.environ.get("C66_TEST_TOKEN"):
    sys.exit("refused: the engine is not in bandwidth-test mode (rehearsal only)")
report = {"revision": cfg.get("revision"), "fade_ms": cfg.get("fade_ms"), "takes": []}
print(f"engine {cfg.get('revision')} fade {cfg.get('fade_ms')} ms, bandwidth test {cfg.get('bandwidth_test')}")
print(cmd("set_mode", value="manual").get("accepted"))
plan = ["station:starting", "station:loop", "visual:player", "station:loop", "station:starting", "visual:player", "station:starting"]
for i, target in enumerate(plan):
    time.sleep(4)                                        # settle on the previous picture
    before = json.loads(get("/state"))["programme"]
    t0 = time.monotonic()
    ack = cmd("select_video", target) if target == "visual:player" else cmd("take_source", target)
    series, lags = [], []
    while time.monotonic() - t0 < 2.5:
        series.append((round(time.monotonic() - t0, 2), luma(get("/preview.jpg"))))
        time.sleep(0.08)
    after = json.loads(get("/state"))["programme"]
    # dips: separate runs at the black floor. A fade through black is ONE run; two runs = a double fade.
    ys = [y for _, y in series]; floor = min(ys) if ys else 0
    dips, inside, black = 0, False, 0
    if ys and floor < 0.6 * min(ys[0], ys[-1]):
        for y in ys:
            at_floor = y <= floor + 2
            if at_floor:
                black += 1
            if at_floor and not inside: dips += 1
            inside = at_floor
    take = {"to": target, "accepted": ack.get("accepted"), "reason": ack.get("reason"), "dips": dips,
            "black_s": round(black * 2.5 / max(1, len(ys)), 2),
            "lag_before_s": before.get("picture_lag_s"), "lag_after_s": after.get("picture_lag_s"),
            "fps_after": after.get("fps"), "luma_series": series}
    report["takes"].append(take)
    print(f"{i + 1}. -> {target}: accepted {take['accepted']}, dips {dips}, black {take['black_s']} s, lag {take['lag_after_s']} s, fps {take['fps_after']}")
    if target.startswith("station:") and target not in [t["to"] for t in report["takes"][:-1]]:
        time.sleep(3)
        (OUT / f"{target.split(':')[1]}.jpg").write_bytes(get("/preview.jpg"))
(OUT / "fade-evidence.json").write_text(json.dumps(report, indent=1))
ok = all(t["accepted"] and t["dips"] == 1 and (t["lag_after_s"] or 0) <= 0.5 for t in report["takes"])
print("FADE EVIDENCE:", "PASS" if ok else "CHECK", "(exactly one fade through black per take, lag <= 0.5 s, all accepted)")
