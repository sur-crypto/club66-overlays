#!/usr/bin/env bash
# Monday's capacity test and engine stall investigation on show-size hardware (Sophia, 11 Dec: mandatory before
# Wednesday), on a separate test server: never on the show engine. Run in Cloud Shell:
#   bash capacity-test.sh start      create club66-capacity (n2-custom-10-40960, same OS image as the show engine,
#                                    no service account, so no secrets and no stream key), install, launch the run
#   bash capacity-test.sh status     progress
#   bash capacity-test.sh collect    summary; evidence to the archive bucket, verified; the test server is stopped
# The run (about 2 h, detached on the server; one run only, a restart is recorded and not repeated):
#   1. GL Visual Booth at 1280x720 and 1920x1080, 20 min each (tools/vj_capacity.py, stall_watch.py throughout),
#      VJ branch at VJ_SHA
#   2. picture-offset calibration, 3 runs (tools/vj_grid_engine_check.py --offset-ms 0), VJ branch
#   3. show engine CANDIDATE: speaker_check.py x8 (room feed timing, kill and restart) and restart_check.py x5;
#      a check that hangs past its limit gets gdb stacks of every engine process before it is stopped
set -euo pipefail
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; VM=club66-capacity
VJ_SHA="${VJ_SHA:-847c73e38cf3d55400c78721df397a8693100a5a}"
CANDIDATE="${CANDIDATE:-231c66618072d233ae82318b580848d2d2d1008a}"
REPO="${REPO:-$HOME/c66-tools}"; BUCKET="${BUCKET:-club66-broadcast-28540-archive}"
on() { gcloud compute ssh "$VM" --zone="$ZONE" --project="$PROJECT" --quiet --command="$*"; }

case "${1:-}" in
start)
  for sha in "$VJ_SHA" "$CANDIDATE"; do
    git -C "$REPO" cat-file -e "$sha^{commit}" 2>/dev/null || git -C "$REPO" fetch -q origin feature/smart-vj-booth "$sha" || true
    git -C "$REPO" cat-file -e "$sha^{commit}" || { echo "cannot fetch $sha"; exit 1; }
  done
  if ! gcloud compute instances describe "$VM" --zone="$ZONE" --project="$PROJECT" >/dev/null 2>&1; then
    img=$(gcloud compute disks describe club66-engine --zone="$ZONE" --project="$PROJECT" --format='value(sourceImage)')
    echo "  image: ${img##*/} (the show engine's)"
    gcloud compute instances create "$VM" --zone="$ZONE" --project="$PROJECT" --machine-type=n2-custom-10-40960 \
      --image="$img" --boot-disk-size=50GB --no-service-account --no-scopes --labels=purpose=capacity-test --quiet
  else
    gcloud compute instances start "$VM" --zone="$ZONE" --project="$PROJECT" --quiet
  fi
  for i in $(seq 40); do on true >/dev/null 2>&1 && break; sleep 5; done
  on 'sudo bash -s' <<'EOF'
set -e
# A test server must not upgrade or restart anything by itself mid-run (audit 38).
systemctl disable --now apt-daily-upgrade.timer apt-daily.timer >/dev/null 2>&1 || true
printf 'APT::Periodic::Update-Package-Lists "0";\nAPT::Periodic::Unattended-Upgrade "0";\n' > /etc/apt/apt.conf.d/99club66-no-auto-upgrade
mkdir -p /etc/needrestart/conf.d; echo "\$nrconf{restart} = 'l';" > /etc/needrestart/conf.d/90-club66-no-auto-restart.conf
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-gi python3-gst-1.0 python3-numpy python3-pil python3-requests python3-pytest ffmpeg gdb \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad \
  gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-x gstreamer1.0-gl libegl1 libegl-mesa0 libgl1-mesa-dri \
  fonts-inter fonts-texgyre fonts-jetbrains-mono >/dev/null
rm -rf /opt/vj /opt/cand; mkdir -p /opt/vj /opt/cand
EOF
  git -C "$REPO" archive "$VJ_SHA" platform | on 'sudo tar -x -C /opt/vj'
  git -C "$REPO" archive "$CANDIDATE" platform | on 'sudo tar -x -C /opt/cand'
  on "echo $VJ_SHA | sudo tee /opt/vj/REVISION >/dev/null; echo $CANDIDATE | sudo tee /opt/cand/REVISION >/dev/null"
  on 'sudo bash -s' <<'EOF'
set -e
R=/var/tmp/c66-capacity
[ -e $R/started ] && { echo "  a run already started on this server; use status / collect"; exit 0; }
mkdir -p $R
cat > $R/run.sh <<'RUN'
R=/var/tmp/c66-capacity
[ -e $R/started ] && { echo "run.sh started again $(date -u +%FT%TZ): interrupted, not repeated" >> $R/interrupted.txt; touch $R/finished; exit 0; }
touch $R/started
{ date -u +%FT%TZ; uname -r; nproc; free -m | sed -n 2p; cat /opt/vj/REVISION /opt/cand/REVISION; /usr/bin/python3 --version; } > $R/host.txt
guard() {   # seconds name cmd...: run with a limit; on a hang, gdb stacks of every engine process, then stop it
  local lim=$1 name=$2; shift 2; local s=$(date +%s)
  "$@" > $R/$name.log 2>&1 & local p=$!
  while kill -0 $p 2>/dev/null && [ $(( $(date +%s) - s )) -lt $lim ]; do sleep 5; done
  if kill -0 $p 2>/dev/null; then
    echo "$name HUNG after ${lim} s" >> $R/exit-codes.txt
    for e in $(pgrep -f club66_engine.playout); do gdb -p $e -batch -ex 'thread apply all bt 40' > $R/$name-hang-gdb-$e.txt 2>&1; kill -USR1 $e 2>/dev/null; done
    sleep 3; pkill -TERM -P $p; kill $p; sleep 5; pkill -KILL -f club66_engine.playout
  fi
  wait $p; echo "$name exit=$? seconds=$(( $(date +%s) - s ))" >> $R/exit-codes.txt
}
cd /opt/vj/platform/engine
for gl in 1280x720 1920x1080; do guard 1800 gl-$gl /usr/bin/python3 tools/vj_capacity.py --gl $gl --minutes 20 --out $R/gl-$gl; done
for i in 1 2 3; do guard 600 offset-$i env PYTHONPATH=. /usr/bin/python3 tools/vj_grid_engine_check.py --offset-ms 0; done
cd /opt/cand
for i in 1 2 3 4 5 6 7 8; do guard 900 speaker-$i /usr/bin/python3 platform/engine/tools/speaker_check.py $R/speaker-$i; done
for i in 1 2 3 4 5; do guard 900 restart-$i /usr/bin/python3 platform/tools/restart_check.py $R/restart-$i; done
touch $R/finished
RUN
systemd-run -q --collect --unit=c66-capacity bash $R/run.sh
echo "  capacity run started $(date -u +%FT%TZ); about 2 h; then: capacity-test.sh collect"
EOF
  ;;
status)
  on 'R=/var/tmp/c66-capacity; date -u +%H:%M:%SZ; systemctl is-active c66-capacity || true; [ -e $R/finished ] && echo FINISHED; cat $R/exit-codes.txt 2>/dev/null; cat $R/interrupted.txt 2>/dev/null; grep -h STALL $R/gl-*/stall-watch/watch.log 2>/dev/null; true'
  ;;
collect)
  on '[ -e /var/tmp/c66-capacity/finished ]' || { echo "  not finished yet (capacity-test.sh status)"; exit 1; }
  stamp=$(on 'stat -c %Y /var/tmp/c66-capacity/started' | tr -dc 0-9); stamp=$(date -u -d "@$stamp" +%Y%m%dT%H%MZ)
  out="$HOME/c66-capacity-$stamp.tgz"; obj="gs://$BUCKET/rehearsal-evidence/c66-capacity-$stamp/c66-capacity.tgz"
  on 'sudo bash -s' > "$HOME/c66-capacity-summary.txt" <<'EOF'
R=/var/tmp/c66-capacity
echo "== host"; cat $R/host.txt; echo "== exit codes"; cat $R/exit-codes.txt; cat $R/interrupted.txt 2>/dev/null
echo "== GL booth"; for f in $R/gl-*.log; do grep -h '^CAPACITY' $f || echo "$(basename $f): no result"; done
echo "== stalls"; cat $R/gl-*/stall-watch/watch.log 2>/dev/null | grep -E 'STALL|done:'
echo "== offset calibration"; grep -h -E 'GRID_ALIGNMENT|PASS|FAIL' $R/offset-*.log
echo "== speaker (room feed timing; restart)"; for f in $R/speaker-*.log; do echo "$(basename $f): $(grep -c '^PASS' $f) pass, $(grep -c '^FAIL' $f) fail | $(grep -h 'room hears' $f | tr '\n' ' ')"; done
echo "== restart"; for f in $R/restart-*.log; do echo "$(basename $f): $(grep -c '^PASS' $f) pass, $(grep -c '^FAIL' $f) fail"; grep -h '^FAIL' $f; done
ls $R/*hang-gdb* 2>/dev/null | sed 's/^/hang capture: /'
EOF
  cat "$HOME/c66-capacity-summary.txt"
  on 'sudo tar -C /var/tmp -czf - c66-capacity' > "$out"
  # Large files go up as composite objects, which have no MD5: verify by CRC32C and size (13 Dec, audit 43).
  gcloud storage cp --no-clobber "$out" "$obj" >/dev/null
  gcloud storage cp --no-clobber "$HOME/c66-capacity-summary.txt" "$(dirname "$obj")/summary.txt" >/dev/null
  for pair in "$out $obj" "$HOME/c66-capacity-summary.txt $(dirname "$obj")/summary.txt"; do
    set -- $pair
    lc=$(gcloud storage hash "$1" --skip-md5 --format='value(crc32c_hash)'); rc=$(gcloud storage objects describe "$2" --format='value(crc32c_hash)')
    ls=$(stat -c %s "$1"); rs=$(gcloud storage objects describe "$2" --format='value(size)')
    [ -n "$lc" ] && [ "$lc" = "$rc" ] && [ "$ls" = "$rs" ] || { echo "  archive copy does not match ($1: $lc/$rc, $ls/$rs): server left running"; exit 1; }
  done
  echo "  evidence: $obj ($(du -h "$out" | cut -f1)), verified by MD5"
  gcloud compute instances stop "$VM" --zone="$ZONE" --project="$PROJECT" --quiet >/dev/null
  echo "  $VM stopped (its disk is kept; deleting it needs the Director's authorization)"
  ;;
*) sed -n '2,15p' "$0"; exit 2;;
esac
