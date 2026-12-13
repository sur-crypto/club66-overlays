#!/usr/bin/env bash
# S6 follow-up (open items: a memory profile before go/no-go when the soak's RSS trend is above 100 MB/h; the
# 231c666 re-run measured 224 MB/h). Runs on the show engine server, with the same guards as rehearsal.sh's jobs:
#   bash memprofile-run.sh start    start the engine server if parked; a 100-minute soak-like run of the candidate
#                                   (soak_check.py, the soak's own workload) with the read-only memory profile of
#                                   engine-memory-profile.sh over minutes 35-95; detached, one run only
#   bash memprofile-run.sh status
#   bash memprofile-run.sh finish   the profile and the run's verdicts; evidence archived and verified; server parked
# The service engine is stopped for the run and started again at the end, as for the soak.
set -euo pipefail
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; ENGINE=club66-engine
TOOLS="${TOOLS:-c784c89fa1d039f028fbe020a2075a196b0b94ca}"
CANDIDATE="${CANDIDATE:-231c66618072d233ae82318b580848d2d2d1008a}"
BUCKET="${BUCKET:-club66-broadcast-28540-archive}"; W=/var/tmp/c66-memprof-${CANDIDATE:0:7}
on()   { gcloud compute ssh "$ENGINE" --zone="$ZONE" --project="$PROJECT" --quiet --command="$*"; }
onsh() { on "sudo env $* bash -s"; }

case "${1:-}" in
start)
  [ "$(gcloud compute instances describe $ENGINE --zone="$ZONE" --project="$PROJECT" --format='value(status)')" = RUNNING ] ||
    gcloud compute instances start $ENGINE --zone="$ZONE" --project="$PROJECT" --quiet
  for i in $(seq 40); do on true >/dev/null 2>&1 && break; sleep 5; done
  onsh "TOOLS=$TOOLS SHA=$CANDIDATE W=$W" <<'EOF'
set -e
T=/var/tmp/c66-tools/platform
[ "$(git -C /var/tmp/c66-tools rev-parse HEAD 2>/dev/null)" = "$TOOLS" ] || { echo "  tools worktree is not at $TOOLS"; exit 1; }
git -C /var/tmp/c66-tools diff --quiet "$SHA" -- platform/engine/club66_engine || { echo "  engine code differs from $SHA"; exit 1; }
bad=""
for t in apt-daily-upgrade.timer apt-daily.timer; do
  case "$(systemctl is-enabled $t 2>/dev/null || true)" in disabled|masked|"") ;; *) bad="$bad $t:enabled";; esac
  systemctl is-active -q $t && bad="$bad $t:active"
done
UU=0; eval "$(apt-config shell UU APT::Periodic::Unattended-Upgrade)"; [ "$UU" = 0 ] || bad="$bad unattended-upgrade:$UU"
[ -f /etc/needrestart/conf.d/90-club66-no-auto-restart.conf ] || bad="$bad needrestart"
[ -z "$bad" ] || { echo "  automatic upgrades or restarts are on (${bad# }): rehearsal.sh freeze-updates first"; exit 1; }
systemctl list-units "c66-*" --state=active --no-legend | grep -q . && { echo "  another job is running"; exit 1; }
[ -e "$W/started" ] && { echo "  $W already ran; use status / finish"; exit 0; }
free=$(df --output=avail -BG /var/tmp | tail -1 | tr -dc 0-9); [ "$free" -ge 13 ] || { echo "  only ${free} GB free"; exit 1; }
systemctl stop club66-engine          # never next to a live engine
sleep 2; stale=$(pgrep -af 'club66_engine\.playout|soak_check\.py|_check\.py|gst-launch-1\.0|ffmpeg .*srt://' || true)
[ -z "$stale" ] || { echo "  STALE processes (nothing started):"; echo "$stale" | sed 's/^/    /'; systemctl start club66-engine; exit 1; }
rm -rf "$W"; mkdir -p "$W"
sed -n "/<<'PY'/,/^PY\$/p" $T/infra/gcp/engine-memory-profile.sh | sed '1d;$d' > $W/memprofile.py
grep -q 'smaps' $W/memprofile.py || { echo "  could not extract the profiler"; systemctl start club66-engine; exit 1; }
cat > $W/run.sh <<RUN
[ -e $W/started ] && { echo "run.sh started again \$(date -u +%FT%TZ): interrupted, not repeated" >> $W/interrupted.txt; systemctl start club66-engine; touch $W/finished; exit 0; }
touch $W/started
cd /var/tmp/c66-tools
SOAK_WARMUP_S=1800 /usr/bin/python3 $T/tools/soak_check.py $W 100 > $W/soak.log 2>&1 &
s=\$!
sleep 2100
MINUTES=60 INTERVAL=30 /usr/bin/python3 $W/memprofile.py > $W/memprofile.txt 2>&1
wait \$s; echo "exit=\$?" > $W/exit-code.txt
systemctl start club66-engine; touch $W/finished
RUN
systemd-run -q --collect --unit=c66-memprof bash $W/run.sh
echo "  memory profile run started $(date -u +%FT%TZ) on $(curl -s -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/machine-type | sed 's#.*/##'); about 100 min"
EOF
  ;;
status)
  onsh "W=$W" <<'EOF'
date -u +%H:%M:%SZ; systemctl is-active c66-memprof || true; [ -e $W/finished ] && echo FINISHED
cat $W/interrupted.txt 2>/dev/null; tail -2 $W/soak.log 2>/dev/null; tail -3 $W/memprofile.txt 2>/dev/null; true
EOF
  ;;
finish)
  onsh "W=$W" <<'EOF' || exit 1
[ -e $W/finished ] || { echo "  not finished yet"; exit 1; }
cat $W/interrupted.txt 2>/dev/null; cat $W/exit-code.txt
echo "== verdicts (100-minute run, information only)"; grep -E '^  (PASS|FAIL|BLOCK)|accepted' $W/soak.log | cut -c1-220
echo "== memory profile"; cat $W/memprofile.txt
EOF
  onsh "W=$W BUCKET=$BUCKET" <<'EOF'
set -e
p=$(ls -d /var/tmp/c66-memprofile-* 2>/dev/null | tail -1); [ -n "$p" ] && cp -r "$p" $W/
n=$(find $W -type f | wc -l); b=$(du -sb $W | cut -f1)
CLOUDSDK_STORAGE_PARALLEL_COMPOSITE_UPLOAD_ENABLED=False gcloud storage cp -r --no-clobber $W gs://$BUCKET/rehearsal-evidence/ >/dev/null
rn=$(gcloud storage ls "gs://$BUCKET/rehearsal-evidence/$(basename $W)/**" | grep -c .)
rb=$(gcloud storage du -s "gs://$BUCKET/rehearsal-evidence/$(basename $W)" | awk '{print $1}')
[ "$n" = "$rn" ] && [ "$b" = "$rb" ] || { echo "  archive mismatch: $n files $b bytes here, $rn files $rb bytes in the bucket"; exit 1; }
echo "  evidence: gs://$BUCKET/rehearsal-evidence/$(basename $W) ($n files, $b bytes, verified by count and size)"
EOF
  on 'systemctl list-units "c66-*" --state=active --no-legend | grep -q .' && { echo "  a job is active: not parked"; exit 0; }
  gcloud compute instances stop $ENGINE --zone="$ZONE" --project="$PROJECT" --quiet >/dev/null && echo "  engine server parked"
  ;;
*) sed -n '2,10p' "$0"; exit 2;;
esac
