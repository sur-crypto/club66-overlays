#!/usr/bin/env bash
# CLUB66 — rehearsal infrastructure validation, deployment, precursor checks, sizing run and 8-hour soak.
# Run in Cloud Shell (project club66-broadcast-28540), one stage at a time, from a checkout of the tooling commit:
#
#   git clone -q https://github.com/sur-crypto/club66-overlays c66 && cd c66 && git checkout -q <tooling commit>
#   bash platform/infra/gcp/rehearsal.sh <stage>
#
# Stages, in order (docs/release/rehearsal-deployment.md, show-server-sizing.md, soak-acceptance.md):
#   prices      exact list prices (N2, Balanced PD) from the billing catalogue; plan cost vs the $35 budget; credits
#   preflight   P1 current revisions (rollback targets), P2 fresh portal backup + integrity, P3 restore test   (read-only
#               except the backup and a scratch database that is dropped again)
#   resize      P5 engine server -> n2-standard-8 (or the type given) and disk -> 100 GB; engine rollback revision
#   settings    P4 rehearsal settings in /etc/club66/engine.env (bandwidth test, fades off, Twitch only, delay)
#   deploy      the pinned candidate on portal and engine; verifies the running revision and effective configuration
#   checks      precursor checks on the engine server (engine service stopped), each with its exit code
#   sizing      30-minute show-equivalent run (detached; read it with `status`, `report sizing`)
#   soak        the 8-hour soak (detached; survives Cloud Shell disconnecting)
#   status      what is running on the engine server and the latest soak sample
#   report <sizing|soak|checks>   the verdicts
#   park        stop the engine server (no compute billing; the disk is still billed)
#
# Nothing here transmits publicly: the soak and checks stream to local receivers; the deployed engine runs with
# Twitch in bandwidth-test mode. Every stage writes a log under ~/c66-rehearsal/ for the evidence record.
set -euo pipefail
SHA=e4073fe21567756a3a3b32401c9360fa418b8069           # the authorized release candidate (full SHA, never a branch)
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; REGION="${ZONE%-*}"
ENGINE=club66-engine; SYNC=club66-sync
BUDGET_USD=35
DELAY_S="${DELAY_S:-15}"                               # safety delay for the rehearsal (Director decision; 15 as tested)
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../../.." && pwd)"
TOOLS="$(git -C "$repo" rev-parse HEAD)"               # this checkout: the test tools (engine code identical to $SHA)
LOGDIR="$HOME/c66-rehearsal"; mkdir -p "$LOGDIR"
stage="${1:-}"; shift || true
exec > >(tee -a "$LOGDIR/$(date -u +%Y%m%dT%H%MZ)-${stage:-help}.log") 2>&1
gcloud config set -q project "$PROJECT" >/dev/null 2>&1

say()  { printf '\n== %s\n' "$*"; }
die()  { printf 'STOP: %s\n' "$*"; exit 1; }
on()   { local vm="$1"; shift; gcloud compute ssh "$vm" --zone="$ZONE" --quiet --command="$*"; }
onsh() { local vm="$1"; shift; gcloud compute ssh "$vm" --zone="$ZONE" --quiet --command="sudo env $* bash -s"; }
vmstatus() { gcloud compute instances describe "$1" --zone="$ZONE" --format='value(status)'; }
confirm() { read -r -p "Type $1 to continue: " a; [ "$a" = "$1" ] || die "not confirmed"; }

# The tools checkout must not differ from the candidate in anything that runs on air.
git -C "$repo" cat-file -e "$SHA^{commit}" 2>/dev/null || git -C "$repo" fetch -q origin "$SHA"
git -C "$repo" diff --quiet "$SHA" "$TOOLS" -- platform/engine/club66_engine platform/sync platform/control platform/infra/gcp/install.sh platform/infra/gcp/start-engine.sh platform/infra/gcp/sync platform/db \
  || die "tooling commit $TOOLS differs from candidate $SHA in deployed code"

case "$stage" in
prices)
  say "List prices, $REGION, from the Cloud Billing catalogue (USD, on-demand)"
  python3 - "$(gcloud auth print-access-token)" "$REGION" "$BUDGET_USD" <<'PY'
import json, sys, urllib.request, urllib.parse
tok, region, budget = sys.argv[1], sys.argv[2], float(sys.argv[3])
want = {"core": "N2 Instance Core running in Americas", "ram": "N2 Instance Ram running in Americas", "pd": "Balanced PD Capacity"}
found, page = {}, ""
while True:
    q = urllib.parse.urlencode({"currencyCode": "USD", "pageSize": 5000, **({"pageToken": page} if page else {})})
    r = urllib.request.Request(f"https://cloudbilling.googleapis.com/v1/services/6F81-5844-456A/skus?{q}", headers={"Authorization": f"Bearer {tok}"})
    d = json.load(urllib.request.urlopen(r))
    for s in d.get("skus", []):
        if s["category"].get("usageType") != "OnDemand" or region not in s.get("serviceRegions", []):
            continue
        for k, desc in want.items():
            if s["description"].startswith(desc) and "Regional" not in s["description"] and k not in found:
                rate = s["pricingInfo"][0]["pricingExpression"]["tieredRates"][-1]["unitPrice"]
                found[k] = (int(rate.get("units", 0)) + rate.get("nanos", 0) / 1e9, s["pricingInfo"][0]["pricingExpression"]["usageUnitDescription"], s["description"], s["skuId"])
    page = d.get("nextPageToken")
    if not page:
        break
for k in want:
    if k not in found:
        sys.exit(f"STOP: no catalogue price found for {want[k]} in {region}")
    p, unit, desc, sku = found[k]
    print(f"  {desc:45s} {p:.6f} USD per {unit}   (SKU {sku})")
core, ram, pd = found["core"][0], found["ram"][0], found["pd"][0]
h8, h16 = 8 * core + 32 * ram, 16 * core + 64 * ram
# Engine hours to 18 Dec, server parked between uses: sizing 1, checks 1, soak 8.5, two rehearsals 2x4, show day 10, margin 3.5
hours = 32
disk = 100 * pd * 21 / 30            # 100 GB through 31 Dec (billed while the disk exists, server running or not)
print(f"\n  n2-standard-8   {h8:.4f} USD/hour   n2-standard-16  {h16:.4f} USD/hour")
print(f"  100 GB disk     {100*pd:.2f} USD/month ({disk:.2f} to 31 Dec)")
for name, h in (("n2-standard-8", h8), ("n2-standard-16", h16)):
    total = hours * h + disk
    print(f"  plan on {name:15s} {hours} h x {h:.4f} + disk {disk:.2f} = {total:6.2f} USD   budget {budget:.0f}: {'within' if total <= budget else 'OVER'}")
print("  Not included: internet egress to Twitch in bandwidth-test rehearsals (~2.2 GB/hour at 4.8 Mb/s, at the"
      "\n  billing account's egress rate). The soak and checks send nothing off the server.")
PY
  say "Billing account and credits"
  acct="$(gcloud billing projects describe "$PROJECT" --format='value(billingAccountName)')"
  echo "  billing account: ${acct:-NONE}   billing enabled: $(gcloud billing projects describe "$PROJECT" --format='value(billingEnabled)')"
  echo "  Credits cannot be read through the API. Open https://console.cloud.google.com/billing/${acct#billingAccounts/}/credits"
  echo "  and record: remaining credit, expiry, and whether it applies to Compute Engine (N2 and Persistent Disk)."
  ;;

preflight)
  say "Servers"
  gcloud compute instances list --filter="name~^club66" --format="table(name,status,machineType.basename(),disks[0].diskSizeGb)"
  gcloud compute disks list --filter="name~^club66" --format="table(name,sizeGb,type.basename(),status)"
  say "P1 rollback targets (current revisions)"
  echo "  portal ($SYNC): $(on $SYNC 'git -C /opt/club66 rev-parse HEAD')"
  if [ "$(vmstatus $ENGINE)" = RUNNING ]; then
    echo "  engine ($ENGINE): $(on $ENGINE 'git -C /opt/club66 rev-parse HEAD')"
    on $ENGINE "c66 state | python3 -c 'import json,sys; d=json.load(sys.stdin); e=d[\"engine\"]; r=d[\"programme\"].get(\"output\") or {}; print(\"  engine now: output\", e.get(\"output\"), \"| relay\", r.get(\"state\"), \"| destination\", d[\"programme\"].get(\"destination\"), \"| config\", d.get(\"config\"))' || echo '  engine service not answering'"
  else
    echo "  engine ($ENGINE): server stopped; its revision is read by 'resize' after the server starts, before any deploy"
  fi
  say "P2 fresh portal backup and integrity"
  onsh $SYNC <<'EOF'
set -euo pipefail
systemctl start club66-sync-backup
f=$(ls -t /var/backups/club66-*.sql.gz | head -1)
echo "  backup: $f  $(stat -c %s "$f") bytes  $(date -u -r "$f" +%FT%TZ)"
gzip -t "$f" && echo "  gzip integrity: ok"
zcat "$f" | tail -3 | grep -q "PostgreSQL database dump complete" && echo "  dump complete marker: ok" || { echo "  dump complete marker: MISSING"; exit 1; }
echo "  sha256: $(sha256sum "$f" | cut -c1-64)"
. /etc/club66/sync.env 2>/dev/null || true
if [ -n "${SYNC_BACKUP_BUCKET:-}" ]; then
  gcloud storage ls -l "gs://$SYNC_BACKUP_BUCKET/$(basename "$f")" | head -1 | sed 's/^/  off-server copy: /'
fi
echo "== P3 restore test into a scratch database (the live database is only read)"
sudo -u postgres dropdb --if-exists club66_restore_test
sudo -u postgres createdb club66_restore_test
gunzip -c "$f" | sudo -u postgres psql -q -v ON_ERROR_STOP=1 club66_restore_test >/dev/null
bad=0
for t in $(sudo -u postgres psql -tAc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1" club66_restore_test); do
  r=$(sudo -u postgres psql -tAc "SELECT count(*) FROM \"$t\"" club66_restore_test)
  l=$(sudo -u postgres psql -tAc "SELECT count(*) FROM \"$t\"" club66)
  m=ok; [ "$r" = "$l" ] || m="differs (live changed since the backup?)"; [ "$r" -le "$l" ] || { m="RESTORED HAS MORE"; bad=1; }
  printf '  %-32s restored %8s  live %8s  %s\n' "$t" "$r" "$l" "$m"
done
sudo -u postgres dropdb club66_restore_test
[ $bad = 0 ] && echo "  restore test: PASS (scratch database dropped)" || { echo "  restore test: FAIL"; exit 1; }
EOF
  ;;

resize)
  type="${1:-n2-standard-8}"
  case "$type" in n2-standard-8|n2-standard-16) ;; *) die "type must be n2-standard-8 or n2-standard-16";; esac
  say "P5 $ENGINE -> $type, disk -> 100 GB (approved direction; costs confirmed by 'prices')"
  gcloud compute instances describe $ENGINE --zone="$ZONE" --format="value(machineType.basename(),status)"
  echo "  rollback: set-machine-type back to the type above; the disk cannot be shrunk"
  confirm RESIZE
  [ "$(vmstatus $ENGINE)" = TERMINATED ] || gcloud compute instances stop $ENGINE --zone="$ZONE"
  gcloud compute instances set-machine-type $ENGINE --zone="$ZONE" --machine-type="$type"
  size=$(gcloud compute disks describe $ENGINE --zone="$ZONE" --format='value(sizeGb)')
  [ "$size" -ge 100 ] || gcloud compute disks resize $ENGINE --zone="$ZONE" --size=100GB --quiet
  gcloud compute instances start $ENGINE --zone="$ZONE"
  for i in $(seq 30); do on $ENGINE true 2>/dev/null && break; sleep 5; done
  on $ENGINE 'echo "  vCPUs $(nproc)  RAM $(free -g | awk "/Mem/{print \$2}") GB  root $(df -h / | awk "NR==2{print \$2}")"'
  echo "  P1 engine rollback target: $(on $ENGINE 'git -C /opt/club66 rev-parse HEAD')"
  ;;

settings)
  say "P4 rehearsal settings on $ENGINE (no secrets in this file)"
  onsh $ENGINE "DELAY_S=$DELAY_S" <<'EOF'
set -euo pipefail
f=/etc/club66/engine.env
[ -f $f.pre-rehearsal ] || cp -p $f $f.pre-rehearsal
setv() { if grep -q "^$1=" $f; then sed -i "s|^$1=.*|$1=$2|" $f; else echo "$1=$2" >> $f; fi; }
setv TWITCH_BANDWIDTH_TEST 1
setv SECOND_DESTINATION ""
setv CLUB66_FADE_MS 0
setv CLUB66_DELAY_SECONDS "$DELAY_S"
grep -v '^\s*#' $f | grep -v '^\s*$' | sed 's/^/  /'
echo "  previous file kept as $f.pre-rehearsal"
EOF
  ;;

deploy)
  say "Deploy $SHA (portal, then engine)"
  confirm DEPLOY
  on $SYNC "sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh $SHA"
  [ "$(vmstatus $ENGINE)" = RUNNING ] || die "engine server is stopped: run 'resize' first"
  on $ENGINE "sudo bash /opt/club66/platform/infra/gcp/install.sh $SHA && sudo systemctl daemon-reload && sudo systemctl restart club66-engine"
  sleep 20
  say "Verify running revision and effective configuration"
  p=$(on $SYNC 'git -C /opt/club66 rev-parse HEAD'); echo "  portal revision $p"
  on $ENGINE "c66 state" | python3 -c '
import json, sys
sha, delay = sys.argv[1], int(sys.argv[2]); d = json.load(sys.stdin); c = d.get("config") or {}
want = {"revision": sha, "fade_ms": 0, "bandwidth_test": True, "delay_s": delay, "video_kbps": 4500, "audio_kbps": 256, "srt_latency_ms": 1500}
bad = [f"{k}={c.get(k)!r} (want {v!r})" for k, v in want.items() if c.get(k) != v]
print("  engine config:", json.dumps(c)); e, p = d["engine"], d["programme"]
print("  output:", e.get("output"), "| relay:", (p.get("output") or {}).get("state"), "| fps:", p.get("fps"),
      "| destination:", p.get("destination"), "| killed:", e.get("killed_sources"))
sys.exit("  VERIFY FAIL: " + ", ".join(bad)) if bad else print("  engine configuration: PASS")' "$SHA" "$DELAY_S"
  [ "$p" = "$SHA" ] && echo "  portal revision: PASS" || die "portal revision $p is not $SHA"
  on $ENGINE "c66 dests"
  ;;

checks|sizing|soak)
  [ "$(vmstatus $ENGINE)" = RUNNING ] || die "engine server is stopped"
  say "Preparing the test tools at $TOOLS on $ENGINE (engine code identical to $SHA; checked above)"
  onsh $ENGINE "TOOLS=$TOOLS SHA=$SHA STAGE=$stage" <<'EOF'
set -euo pipefail
if systemctl list-units 'c66-*' --state=active --no-legend | grep -q .; then echo "STOP: a run is already in progress"; systemctl list-units 'c66-*' --no-legend; exit 1; fi
git -C /opt/club66 fetch -q origin "$TOOLS"
rm -rf /var/tmp/c66-tools; git -C /opt/club66 worktree prune
git -C /opt/club66 worktree add -q --detach /var/tmp/c66-tools "$TOOLS"
git -C /var/tmp/c66-tools diff --quiet "$SHA" -- platform/engine/club66_engine || { echo "STOP: engine code differs from $SHA"; exit 1; }
systemctl stop club66-engine          # tests and the soak never run next to a live engine
T=/var/tmp/c66-tools/platform; W=/var/tmp/c66-$STAGE; rm -rf "$W"; mkdir -p "$W"
case "$STAGE" in
checks)
  cat > "$W/run.sh" <<RUN
cd /var/tmp/c66-tools
: > $W/exit-codes.txt
for c in "engine/tools/gate1_check.py gate1" "engine/tools/delay_check.py delay" "tools/live_check.py live" \
         "engine/tools/output_check.py output" "engine/tools/multi_output_check.py multi_output" "engine/tools/speaker_check.py speaker"; do
  set -- \$c; s=\$(date +%s)
  /usr/bin/python3 $T/\$1 $W/\$2 > $W/\$2.log 2>&1; rc=\$?
  echo "\$2 exit=\$rc seconds=\$((\$(date +%s)-s))" | tee -a $W/exit-codes.txt
done
systemctl start club66-engine
RUN
  systemd-run -q --unit=c66-checks --collect bash "$W/run.sh"
  echo "  started: precursor checks (about 15 minutes). Follow with: rehearsal.sh status; results: rehearsal.sh report checks";;
sizing|soak)
  mins=30; warm=300; [ "$STAGE" = soak ] && { mins=480; warm=1800; }
  cat > "$W/run.sh" <<RUN
cd /var/tmp/c66-tools
SOAK_WARMUP_S=$warm /usr/bin/python3 $T/tools/soak_check.py $W $mins > $W/soak.log 2>&1; echo "exit=\$?" > $W/exit-code.txt
systemctl start club66-engine
RUN
  systemd-run -q --unit=c66-$STAGE --collect bash "$W/run.sh"
  echo "  started: $STAGE, $mins minutes plus analysis. The engine service restarts by itself afterwards."
  echo "  Cloud Shell can disconnect. Follow with: rehearsal.sh status; results: rehearsal.sh report $STAGE";;
esac
EOF
  ;;

status)
  on $ENGINE 'systemctl list-units "c66-*" --all --no-legend; echo "engine service: $(systemctl is-active club66-engine)";
    for d in /var/tmp/c66-sizing /var/tmp/c66-soak /var/tmp/c66-checks; do [ -d $d ] || continue; echo "-- $d"; tail -3 $d/soak.log $d/exit-codes.txt 2>/dev/null; done'
  ;;

report)
  what="${1:-soak}"; d=/var/tmp/c66-$what
  case "$what" in
    checks) on $ENGINE "cat $d/exit-codes.txt; for f in $d/*.log; do echo \"-- \$f\"; tail -5 \$f; done" ;;
    sizing|soak) on $ENGINE "cat $d/exit-code.txt 2>/dev/null || echo 'still running'; cat $d/soak-report.txt 2>/dev/null"
      echo; echo "  Sizing rule: move to n2-standard-16 if S3 or S4 fails, or engine CPU p95 exceeds 60 % of vCPUs." ;;
    *) die "report sizing|soak|checks" ;;
  esac
  ;;

park)
  on $ENGINE 'systemctl list-units "c66-*" --state=active --no-legend | grep -q . && { echo "STOP: a run is in progress"; exit 1; } || true'
  gcloud compute instances stop $ENGINE --zone="$ZONE"
  echo "  engine server stopped: compute billing paused (disk still billed)"
  ;;

*) sed -n '2,23p' "$0"; exit 2 ;;
esac
