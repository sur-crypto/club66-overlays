#!/usr/bin/env bash
# Combined challenger for Friday (Director, 16 Dec; audit 48): rc/challenger-vj = 231c666 + red look + Cori + 2.0 cards
# with motion + Visual Booth on broadcast (--smart-vj-broadcast) + early-end bed + one-screen Master Control.
# Run in Cloud Shell.
#   bash challenger-vj.sh deploy    server on; booth GL libraries if missing (freeze exception, these only, no update of
#                                   others); backups; booth clip list (3 clips) in /var/lib/club66/vj; default look red;
#                                   engine.env booth settings; code -> rc/challenger-vj; restart; verify
#   bash challenger-vj.sh restore   code -> 231c666, engine.env from the backup, restart, verify
#   bash challenger-vj.sh status
set -euo pipefail
P=club66-broadcast-28540; Z=us-west1-b; E=club66-engine
BASE=231c66618072d233ae82318b580848d2d2d1008a
CHAL=${CHAL:-6df17d7f92af649c2806f813c9843c77d389402f}
CLIPS="${CLIPS:-show-pexels-11471509-loop show-pexels-14022691-loop show-club-continues-textmode-loop}"   # booth: <= 20 s loops
on()  { gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*" < /dev/null 2>/dev/null; }
onin(){ gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*" 2>/dev/null; }
up()  { [ "$(gcloud compute instances describe $E --zone=$Z --project=$P --format='value(status)')" = RUNNING ] ||
          gcloud compute instances start $E --zone=$Z --project=$P --quiet > /dev/null 2>&1
        for i in $(seq 40); do on true && return 0; sleep 5; done; echo "STOP: engine server not reachable"; exit 1; }
check() {   # expected revision prefix
  local s=""
  for i in $(seq 48); do s=$(on "curl -sf --max-time 5 http://127.0.0.1:8700/state" || true); [ -n "$s" ] && break; sleep 5; done
  sleep 10; s=$(on "curl -sf --max-time 5 http://127.0.0.1:8700/state" || true)
  printf '%s' "$s" | python3 -c '
import json, sys
try:
    s = json.load(sys.stdin)
except Exception:
    print("  engine: no state"); sys.exit(1)
r, f = s["config"]["revision"], s["programme"]["fps"]
vj = s.get("smart_vj") or {}
look = s.get("card_style"); booth = "present" if vj else "absent"
print(f"  engine: {r[:7]} at {f} fps; look {look}; booth {booth}")
sys.exit(0 if r.startswith(sys.argv[1]) and f >= 29 else 1)' "$1"
}
case "${1:-}" in
deploy)
  up
  echo "== booth GL libraries"
  onin "sudo bash -s" <<'EOF'
need=""
for p in gstreamer1.0-gl libegl1 libgl1-mesa-dri libgles2; do dpkg -s $p > /dev/null 2>&1 || need="$need $p"; done
if [ -n "$need" ]; then echo "  installing (from the frozen package lists, no update):$need"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $need > /tmp/c66-gl-install.log 2>&1 && echo "  installed" || { echo "  INSTALL FAILED"; tail -5 /tmp/c66-gl-install.log; exit 1; }
else echo "  already installed"; fi
EOF
  echo "== booth clip list and default look (harmless to the running show version)"
  onin "sudo env CLIPS='$CLIPS' bash -s" <<'EOF'
set -euo pipefail
mkdir -p /var/lib/club66/vj/clips
python3 - <<'PY'
import hashlib, json, os, shutil
clips = os.environ["CLIPS"].split()
src = json.load(open("/var/tmp/c66-vj/staging-clips.json"))
out = {k: v for k, v in src.items() if k != "assets"}
out["assets"] = {}
for aid in clips:
    a = src["assets"][aid]
    f = "/var/tmp/c66-vj/" + a["file"]; d = f"/var/lib/club66/vj/clips/{aid}.mp4"
    shutil.copyfile(f, d)
    assert hashlib.sha256(open(d, "rb").read()).hexdigest() == a["sha256"], aid
    # The booth records a credit for every clip (metadata only, never on screen): the creator where the library
    # has no on-screen credit (public-domain and Pexels clips, no attribution required).
    out["assets"][aid] = {**a, "file": f"clips/{aid}.mp4", "credit": a.get("credit") or a.get("creator")}
json.dump(out, open("/var/lib/club66/vj/booth.json", "w"), indent=1)
print("  booth clip list: /var/lib/club66/vj/booth.json:", ", ".join(clips))
PY
chown -R club66:club66 /var/lib/club66/vj
echo red > /var/lib/club66/card-style && chown club66:club66 /var/lib/club66/card-style && echo "  default look: red"
EOF
  echo "== preflight: the challenger's code loads the booth clips on the server (the running engine is not touched)"
  if ! onin "sudo env CLIPS='$CLIPS' CHAL=$CHAL bash -s" <<'EOF'
set -euo pipefail
git -C /opt/club66 fetch -q origin "$CHAL"
rm -rf /var/tmp/c66-pre && mkdir -p /var/tmp/c66-pre && git -C /opt/club66 archive "$CHAL" platform/engine | tar -x -C /var/tmp/c66-pre
D=$(grep -h '^CLUB66_DESTINATION_ID=' /etc/club66/engine.env | cut -d= -f2 || true)
cd /var/tmp/c66-pre/platform/engine
sudo -u club66 python3 - "${D:-twitch}" $CLIPS <<'PY'
import sys
from club66_engine.vj_media import ClipBank
ClipBank("/var/lib/club66/vj/booth.json", sys.argv[2:], sys.argv[1], strict=True)
print("  preflight: booth clips accepted for", sys.argv[1])
PY
EOF
  then echo "STOP: preflight refused; the engine and its settings were not touched"; exit 1; fi
  echo "== settings backup and booth settings"
  onin "sudo env CLIPS='$CLIPS' bash -s" <<'EOF'
set -euo pipefail
st=$(date -u +%Y%m%dT%H%M%SZ)
cp -p /etc/club66/engine.env /etc/club66/engine.env.pre-challenger-$st
ln -sfn /etc/club66/engine.env.pre-challenger-$st /etc/club66/engine.env.pre-challenger
echo "  engine.env backup: engine.env.pre-challenger-$st"
args="--smart-vj --smart-vj-broadcast --smart-vj-library /var/lib/club66/vj/booth.json --smart-vj-gl 1280x720 --smart-vj-grid-offset-ms -88"
for c in $CLIPS; do args="$args --smart-vj-clip $c"; done
# Keep every other engine argument (the --file sets above all): deploy 3 replaced the line and dropped the sets.
keep=$(python3 - <<'PY'
import shlex
old = ""
for l in open("/etc/club66/engine.env").read().splitlines():
    if l.startswith("CLUB66_ENGINE_ARGS="):
        old = l.split("=", 1)[1].strip().strip('"')
t, out, i = shlex.split(old), [], 0
while i < len(t):
    if t[i].startswith("--smart-vj"):
        i += 1 if ("=" in t[i] or t[i] in ("--smart-vj", "--smart-vj-broadcast")) else 2; continue
    out.append(t[i]); i += 1
print(" ".join(out))
PY
)
[ -n "$keep" ] && args="$keep $args" && echo "  kept: $(printf '%s' "$keep" | grep -o -E -- '--file [^=]+' | tr '\n' ' ')"
sed -i -e '/^CLUB66_ENGINE_ARGS=/d' -e '/^GST_GL_PLATFORM=/d' -e '/^GST_GL_WINDOW=/d' -e '/^LIBGL_ALWAYS_SOFTWARE=/d' /etc/club66/engine.env
printf 'CLUB66_ENGINE_ARGS="%s"\nGST_GL_PLATFORM=egl\nGST_GL_WINDOW=surfaceless\nLIBGL_ALWAYS_SOFTWARE=1\n' "$args" >> /etc/club66/engine.env
echo "  engine.env: booth settings set"
EOF
  echo "== code -> $CHAL"
  on "sudo git -C /opt/club66 fetch -q origin $CHAL && sudo git -C /opt/club66 checkout -q --detach $CHAL && sudo systemctl restart club66-engine"
  if check ${CHAL:0:7}; then echo "  CHALLENGER (combined) LIVE on the show server. Output stays stopped until Resume."
  else echo "  check FAILED: restoring 231c666"; bash "$0" restore; exit 1; fi ;;
restore)
  up
  on "sudo test -e /etc/club66/engine.env.pre-challenger && sudo cp -p \$(sudo readlink -f /etc/club66/engine.env.pre-challenger) /etc/club66/engine.env; sudo git -C /opt/club66 checkout -q --detach $BASE && sudo systemctl restart club66-engine"
  check ${BASE:0:7} && echo "  RESTORED: 231c666 with the pre-challenger settings" || { echo "STOP: restore check failed"; exit 1; } ;;
status) up; check "$(on 'sudo git -C /opt/club66 rev-parse HEAD' | tail -1 | cut -c1-7)" || true ;;
*) echo "usage: challenger-vj.sh deploy|restore|status"; exit 2 ;;
esac
