#!/usr/bin/env bash
# Wednesday 16 Dec new-feature rehearsal (audit 47): the red look and the station voice (Cori) on the show server,
# then back to the soaked show build. Run in Cloud Shell. Director's approval: "yes on the new feature rehearsal".
#   bash challenger.sh deploy    engine 231c666 -> challenger 959f013 (231c666 + red look + Cori; 3 engine files differ),
#                                verified; if the check fails, 231c666 is put back at once
#   bash challenger.sh restore   back to 231c666, verified (revision and >= 29 fps)
#   bash challenger.sh status    which build the engine runs, fps, picture lag
# Only the engine's code checkout is switched (git checkout of a pinned commit, then a service restart): no apt, no
# pip, no settings change, so the update freeze holds. install.sh is NOT used: it refreshes and installs packages.
# The Visual Booth is not part of this: its build refuses any network or portal output ("private local recording
# only"), so it cannot go on air on the 18th; it was proven on show-size hardware on 13 Dec (audit 43).
set -euo pipefail
P=club66-broadcast-28540; Z=us-west1-b; E=club66-engine
BASE=231c66618072d233ae82318b580848d2d2d1008a
CHAL=959f01379396557464bf47998e533f98103d4194
on()  { gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*" < /dev/null 2>/dev/null; }
up()  { [ "$(gcloud compute instances describe $E --zone=$Z --project=$P --format='value(status)')" = RUNNING ] ||
          gcloud compute instances start $E --zone=$Z --project=$P --quiet > /dev/null 2>&1
        for i in $(seq 40); do on true && return 0; sleep 5; done; echo "STOP: engine server not reachable"; exit 1; }
rev() { on 'sudo git -C /opt/club66 rev-parse HEAD' | tail -1; }
swap() { on "sudo git -C /opt/club66 fetch -q origin $1 && sudo git -C /opt/club66 checkout -q --detach $1 && sudo systemctl restart club66-engine"; }
check() {   # expected revision: the engine answers /state, reports it, and runs at >= 29 fps
  local s=""
  for i in $(seq 36); do s=$(on "curl -sf --max-time 5 http://127.0.0.1:8700/state" || true); [ -n "$s" ] && break; sleep 5; done
  sleep 10; s=$(on "curl -sf --max-time 5 http://127.0.0.1:8700/state" || true)
  printf '%s' "$s" | python3 -c '
import json, sys
try:
    s = json.load(sys.stdin)
except Exception:
    print("  engine: no state"); sys.exit(1)
r, f, l = s["config"]["revision"], s["programme"]["fps"], s["programme"]["picture_lag_s"]
print(f"  engine: {r[:7]} at {f} fps, picture_lag_s {l}")
sys.exit(0 if r == sys.argv[1] and f >= 29 else 1)' "$1"
}
case "${1:-}" in
deploy)
  up
  [ "$(rev)" = "$BASE" ] || { echo "STOP: the engine is not on 231c666 ($(rev)); nothing changed"; exit 1; }
  echo "  switching to the challenger $CHAL"; swap $CHAL
  if check $CHAL; then echo "  CHALLENGER LIVE on the show server (rehearsal only). Restore with: bash challenger.sh restore"
  else echo "  challenger failed its check: putting 231c666 back"; swap $BASE; check $BASE; exit 1; fi ;;
restore)
  up; swap $BASE
  check $BASE && echo "  RESTORED: the show build 231c666" || { echo "STOP: restore check failed; see the engine log"; exit 1; } ;;
status) up; check "$(rev)" || true ;;
*) echo "usage: challenger.sh deploy|restore|status"; exit 2 ;;
esac
