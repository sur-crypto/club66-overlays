#!/usr/bin/env bash
# Show-night technical watch (read-only): engineering's backup role for a one-operator show.
#   bash platform/infra/gcp/show-watch.sh [minutes=9] [interval_s=30]
# Every interval it reads the engine's confirmed state and the picture viewers receive (after the safety delay),
# over SSH, and prints one line: OK, or ALERT with the reasons. It never sends a command to the engine.
# Alerts: output not on (stopped or failing), programme below 27 fps, a destination that is on but not connected,
# an engine alert (frozen picture, dead air, input loss ...), the viewers' picture black or unchanged for 3 checks.
# Each viewer frame is saved under ~/c66-watch/ (last 40 kept) so a person, or engineering, can look at it.
#   bash platform/infra/gcp/show-watch.sh purge    delete every saved frame now, unopened (show-night rule, Section A:
#                                                  after a content emergency no frame of it may be kept)
set -uo pipefail
if [ "${1:-}" = purge ]; then
  n=$(find "$HOME/c66-watch" -maxdepth 1 -name '*.jpg' 2>/dev/null | wc -l)
  find "$HOME/c66-watch" -maxdepth 1 -name '*.jpg' -delete 2>/dev/null
  echo "$(date -u +%H:%M:%SZ) purged $n saved frame(s) from ~/c66-watch (not opened)"; exit 0
fi
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"
MINUTES="${1:-9}"; IV="${2:-30}"; PORT="${WATCH_PORT:-8700}"   # WATCH_PORT=8751 watches a running soak
OUT="$HOME/c66-watch"; mkdir -p "$OUT"
end=$(( $(date +%s) + MINUTES * 60 ))
while [ "$(date +%s)" -lt "$end" ]; do
  t=$(date -u +%H:%M:%S)
  raw=$(gcloud compute ssh club66-engine --zone="$ZONE" --project="$PROJECT" --quiet --command='sudo env CLUB66_PORT='"$PORT"' python3 - <<"PY"
import base64, hashlib, io, json, os, urllib.request
port = os.environ.get("CLUB66_PORT", "8700"); base = f"http://127.0.0.1:{port}"
try:
    s = json.load(urllib.request.urlopen(base + "/state", timeout=5))
except Exception as e:
    print(json.dumps({"error": f"engine not answering: {e}"})); raise SystemExit
pic, jpg = "n/a", b""
for path in ("/preview-delayed.jpg", "/preview.jpg"):
    try:
        jpg = urllib.request.urlopen(base + path, timeout=5).read(); break
    except Exception:
        pass
if jpg:
    try:
        from PIL import Image, ImageStat
        im = Image.open(io.BytesIO(jpg)).convert("L").resize((64, 36))
        st = ImageStat.Stat(im); mean, sd = st.mean[0], st.stddev[0]
        h = hashlib.sha1(im.tobytes()).hexdigest()
        prev = open("/var/tmp/c66-watch-prev", "r").read().split() if os.path.exists("/var/tmp/c66-watch-prev") else ["", "0"]
        same = int(prev[1]) + 1 if prev[0] == h else 0
        open("/var/tmp/c66-watch-prev", "w").write(f"{h} {same}")
        pic = "black" if mean < 20 and sd < 4 else ("frozen" if same >= 2 else "ok")   # dark AND flat: a dead screen
        pic += f" (brightness {mean:.0f}, detail {sd:.0f})"
    except Exception as e:
        pic = f"unchecked ({e})"
e, p = s["engine"], s["programme"]
dests = [(o["id"], "off" if o.get("off") else o.get("state")) for o in (p.get("outputs") or [])]
print(json.dumps({"output": e.get("output"), "video": e.get("video_bus"), "audio": e.get("audio_bus"), "fps": p.get("fps"),
                  "cpu": p.get("cpu_cores"), "dests": dests, "alerts": [a.get("kind") or a.get("key") for a in s.get("alerts", [])
                  ] if isinstance(s.get("alerts"), list) else list((s.get("alerts") or {}).keys()),
                  "picture": pic, "jpg": base64.b64encode(jpg).decode()}))
PY' 2>/dev/null | tail -1)
  python3 - "$t" "$OUT" <(printf '%s' "$raw") <<'PY'
import base64, json, os, sys, glob
t, out = sys.argv[1], sys.argv[2]
line = open(sys.argv[3]).read().strip()
try:
    d = json.loads(line)
except Exception:
    print(f"{t} ALERT no answer from the engine server (SSH or server down)"); sys.exit()
if "error" in d:
    print(f"{t} ALERT {d['error']}"); sys.exit()
why = []
if d["output"] != "on": why.append(f"output {d['output']}")
if d["fps"] is not None and d["fps"] < 27: why.append(f"fps {d['fps']}")
for i, st in d["dests"]:
    if st in ("failed", "retrying", "stopped"): why.append(f"{i} {st}")
if d["alerts"]: why.append("engine alerts: " + ", ".join(map(str, d["alerts"])))
if d["picture"].split()[0] in ("black", "frozen"): why.append("viewers' picture " + d["picture"])
if d.get("jpg"):
    open(os.path.join(out, f"{t.replace(':', '')}.jpg"), "wb").write(base64.b64decode(d["jpg"]))
    for f in sorted(glob.glob(os.path.join(out, "*.jpg")))[:-40]:
        os.remove(f)
status = "ALERT " + "; ".join(why) if why else "OK"
print(f"{t} {status} | on air {d['video']} / {d['audio']} | fps {d['fps']} | cpu {d['cpu']} | "
      + " ".join(f"{i}:{s}" for i, s in d["dests"]) + f" | picture {d['picture']}")
PY
  sleep "$IV"
done
