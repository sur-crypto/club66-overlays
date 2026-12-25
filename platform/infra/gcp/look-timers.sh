#!/usr/bin/env bash
# On-air look by set (Director, 17 Dec): white for the first three sets and the last, red from smpl. + Elmasan
# through PXCLB. The engine changes look live (POST /graphics/style, the same as Master Control) but not on a
# schedule, so this sets one-shot timers on the engine server that switch the look at given times.
# Run in Cloud Shell or on the Director's Mac (gcloud signed in).
#
#   bash look-timers.sh set <plan-file>   plan lines: "YYYY-MM-DD HH:MM:SS <look>" in Pacific time, e.g.
#                                         2026-12-18 21:59:30 red     (look: red, type, line, glass, light, dark, classic)
#   bash look-timers.sh now <look>        switch the look now (a test of the same path the timers use)
#   bash look-timers.sh list              the timers waiting on the server
#   bash look-timers.sh clear             remove them all (the operator then switches by hand in Master Control)
#
# Each timer runs /usr/local/sbin/c66-look once: it posts the look with the operator token read on the server
# (never printed) and logs the engine's reply to the journal (units c66-look-*). Master Control can still change
# the look at any time; the next timer then sets its own look.
set -euo pipefail
P=club66-broadcast-28540; Z=us-west1-b; E=club66-engine
on()  { gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*" < /dev/null; }
onin(){ gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*"; }
LOOKS='^(red|type|line|glass|light|dark|classic)$'
helper() {   # installs /usr/local/sbin/c66-look on the engine server
  onin "sudo tee /usr/local/sbin/c66-look > /dev/null && sudo chmod 755 /usr/local/sbin/c66-look" <<'EOF'
#!/usr/bin/env bash
# c66-look <look>: switch the on-air look, as Master Control does (installed by look-timers.sh).
set -euo pipefail
[[ "${1:-}" =~ ^(red|type|line|glass|light|dark|classic)$ ]] || { echo "usage: c66-look red|type|line|glass|light|dark|classic"; exit 2; }
source /opt/club66/platform/infra/gcp/secrets.sh
club66_secret club66-operator-token | python3 -c '
import json, sys, urllib.request, urllib.error
token, look = sys.stdin.read(), sys.argv[1]
req = urllib.request.Request("http://127.0.0.1:8700/graphics/style", data=json.dumps({"style": look}).encode(),
                             method="POST", headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
try:
    body = urllib.request.urlopen(req, timeout=10).read().decode()
except urllib.error.HTTPError as e:
    body = e.read().decode()
print("look", look, "->", body[:300])' "$1"
EOF
}
case "${1:-}" in
set)
  [ -f "${2:-}" ] || { echo "usage: look-timers.sh set <plan-file>"; exit 2; }
  helper; n=0
  while read -r d t look; do
    { [ -z "${d:-}" ] || [ "${d:0:1}" = "#" ]; } && continue
    [[ "$d $t" =~ ^20[0-9]{2}-[0-9]{2}-[0-9]{2}\ [0-9]{2}:[0-9]{2}:[0-9]{2}$ ]] || { echo "bad time: $d $t"; exit 1; }
    [[ "$look" =~ $LOOKS ]] || { echo "bad look: $look"; exit 1; }
    unit="c66-look-$(echo "$d$t" | tr -dc 0-9)"
    on "sudo systemd-run -q --collect --unit=$unit --on-calendar='$d $t America/Los_Angeles' /usr/local/sbin/c66-look $look" \
      && echo "  $d $t PT -> $look ($unit)" && n=$((n + 1))
  done < "$2"
  echo "$n timer(s) set"; on "systemctl list-timers 'c66-look-*' --all --no-pager | head -20" ;;
now)  [[ "${2:-}" =~ $LOOKS ]] || { echo "usage: look-timers.sh now <look>"; exit 2; }; helper; on "sudo /usr/local/sbin/c66-look $2" ;;
list) on "systemctl list-timers 'c66-look-*' --all --no-pager | head -20" ;;
clear) on "systemctl list-timers 'c66-look-*' --all --no-legend | grep -o 'c66-look-[0-9]*\.timer' | xargs -r sudo systemctl stop; echo cleared" ;;
*) sed -n '2,15p' "$0"; exit 2 ;;
esac
