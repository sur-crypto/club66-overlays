#!/usr/bin/env bash
# CLUB66 — rehearsal infrastructure validation, pinned deployment, precursor checks, sizing run and 8-hour soak.
# Cloud Shell, project club66-broadcast-28540. Two commands in all:
#
#   bash platform/infra/gcp/rehearsal.sh go       prices -> credit -> rollback revisions + backup/restore -> resize ->
#                                                 settings -> deploy + verify -> precursor checks -> 30-min sizing run
#                                                 (escalates once to n2-standard-16 if the sizing rule says so) -> starts
#                                                 the 8-hour soak on the server. About 75 minutes.
#   bash platform/infra/gcp/rehearsal.sh finish   after the soak (about 8 h 40 min later): verdicts, evidence bundle,
#                                                 server parked.
#
# Both are resumable: if Cloud Shell disconnects, run the same command again; finished steps are skipped and running
# jobs are waited for (they run on the server, not in Cloud Shell). Every check is automatic; any failure prints
# STOP with the reason and the summary to paste, and changes nothing further. A failed deployment check rolls the
# portal and engine back to the recorded previous revisions before stopping.
# Also: status (what is running), park (stop the engine server), rollback (redeploy the recorded previous revisions).
#
# Nothing here transmits publicly: checks and the soak stream to local receivers on the server; the deployed engine
# runs with Twitch in bandwidth-test mode. Logs, state and evidence: ~/c66-rehearsal/.
set -euo pipefail
SHA=e4073fe21567756a3a3b32401c9360fa418b8069           # the authorized release candidate (full SHA, never a branch)
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; REGION="${ZONE%-*}"
ENGINE=club66-engine; SYNC=club66-sync
BUDGET_USD=35; SHOW_DATE=2026-12-18
DELAY_S="${DELAY_S:-15}"                               # rehearsal safety delay (Director decision; 15 s as tested)
PLAN_HOURS=32     # engine hours to the show, parked between uses: sizing 1, checks 1, soak 8.5, rehearsals 8, show 10, margin
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../../.." && pwd)"
TOOLS="$(git -C "$repo" rev-parse HEAD)"               # this checkout: the test tools (deployed code identical to $SHA)
LOGDIR="$HOME/c66-rehearsal"; ST="$LOGDIR/state"; SUM="$LOGDIR/summary.txt"; mkdir -p "$ST"
cmd="${1:-}"
exec > >(tee -a "$LOGDIR/$(date -u +%Y%m%dT%H%M%SZ)-${cmd:-help}.log") 2>&1
gcloud config set -q project "$PROJECT" >/dev/null 2>&1

say()  { printf '\n== %s\n' "$*"; }
note() { echo "$*" | tee -a "$SUM"; }
paste_summary() { echo; echo "=================== PASTE FROM HERE TO ADRIAN ==================="; cat "$SUM"; echo "=================== END ==================="; }
die()  { note "STOP [$(date -u +%FT%TZ)]: $*"; paste_summary; exit 1; }
have() { [ -f "$ST/$1" ]; }
put()  { printf '%s\n' "$2" > "$ST/$1"; }
val()  { cat "$ST/$1" 2>/dev/null || true; }
on()   { local vm="$1"; shift; gcloud compute ssh "$vm" --zone="$ZONE" --quiet --command="$*"; }
onsh() { local vm="$1"; shift; gcloud compute ssh "$vm" --zone="$ZONE" --quiet --command="sudo env $* bash -s"; }
vmstatus() { gcloud compute instances describe "$1" --zone="$ZONE" --format='value(status)'; }
rev() { on "$1" 'sudo git -C /opt/club66 rev-parse HEAD' 2>&1 | tail -1; }   # the checkout belongs to root
fetchable() { git -C "$repo" fetch -q origin "$1" 2>/dev/null; }      # a rollback target must be installable again

# Guard: the tools checkout must not differ from the candidate in anything that is deployed.
git -C "$repo" cat-file -e "$SHA^{commit}" 2>/dev/null || git -C "$repo" fetch -q origin "$SHA"
git -C "$repo" diff --quiet "$SHA" "$TOOLS" -- platform/engine/club66_engine platform/sync platform/control platform/db \
    platform/infra/gcp/install.sh platform/infra/gcp/start-engine.sh platform/infra/gcp/c66 platform/infra/gcp/sync \
  || die "tooling commit $TOOLS differs from candidate $SHA in deployed code"

# ---------------------------------------------------------------- 1. prices and budget
step_prices() {
  say "1. List prices ($REGION, Cloud Billing catalogue, USD on-demand) and plan cost against \$$BUDGET_USD"
  local out
  out=$(python3 - "$(gcloud auth print-access-token)" "$REGION" "$PLAN_HOURS" <<'PY'
import json, sys, urllib.request, urllib.parse
tok, region, hours = sys.argv[1], sys.argv[2], float(sys.argv[3])
want = {"core": "N2 Instance Core running in Americas", "ram": "N2 Instance Ram running in Americas", "pd": "Balanced PD Capacity"}
found, page = {}, ""
while True:
    q = urllib.parse.urlencode({"currencyCode": "USD", "pageSize": 5000, **({"pageToken": page} if page else {})})
    r = urllib.request.Request(f"https://cloudbilling.googleapis.com/v1/services/6F81-5844-456A/skus?{q}",
                               headers={"Authorization": f"Bearer {tok}"})
    d = json.load(urllib.request.urlopen(r))
    for s in d.get("skus", []):
        if s["category"].get("usageType") != "OnDemand" or region not in s.get("serviceRegions", []):
            continue
        for k, desc in want.items():
            if k not in found and s["description"].startswith(desc) and "Regional" not in s["description"]:
                e = s["pricingInfo"][0]["pricingExpression"]; u = e["tieredRates"][-1]["unitPrice"]
                found[k] = (int(u.get("units", 0)) + u.get("nanos", 0) / 1e9, e["usageUnitDescription"], s["description"], s["skuId"])
    page = d.get("nextPageToken")
    if not page:
        break
missing = [want[k] for k in want if k not in found]
if missing:
    print("PRICE_MISSING", "; ".join(missing)); sys.exit(0)
for k in want:
    p, unit, desc, sku = found[k]; print(f"  price: {desc} = {p:.6f} USD per {unit} (SKU {sku})")
core, ram, pd = found["core"][0], found["ram"][0], found["pd"][0]
h8, h16, disk = 8 * core + 32 * ram, 16 * core + 64 * ram, 100 * pd * 21 / 30      # disk: 100 GB to 31 Dec
t8, t16 = hours * h8 + disk, hours * h16 + disk
print(f"  n2-standard-8 {h8:.4f} USD/h; n2-standard-16 {h16:.4f} USD/h; 100 GB disk {100*pd:.2f} USD/month ({disk:.2f} to 31 Dec)")
print(f"  plan {hours:.0f} h: n2-standard-8 {t8:.2f} USD, n2-standard-16 {t16:.2f} USD (excl. egress to Twitch in rehearsals, ~2.2 GB/h)")
print(f"PLAN {t8:.2f} {t16:.2f}")
PY
) || die "price lookup failed (billing catalogue not reachable)"
  echo "$out" | grep -v '^PLAN' | tee -a "$SUM"
  grep -q '^PRICE_MISSING' <<<"$out" && die "price not found in the catalogue: $(grep '^PRICE_MISSING' <<<"$out")"
  read -r _ t8 t16 < <(grep '^PLAN' <<<"$out")
  put total8 "$t8"; put total16 "$t16"
  python3 -c "import sys; sys.exit(0 if float('$t8') <= $BUDGET_USD else 1)" \
    || die "plan on n2-standard-8 costs $t8 USD, over the approved \$$BUDGET_USD"
  note "  budget: n2-standard-8 plan $t8 USD within \$$BUDGET_USD; n2-standard-16 plan $t16 USD $(python3 -c "print('within' if float('$t16') <= $BUDGET_USD else 'OVER')") budget"
}

# ---------------------------------------------------------------- 2. credit
step_credit() {
  say "2. Billing and credit"
  local acct en c e y
  acct=$(gcloud billing projects describe "$PROJECT" --format='value(billingAccountName)')
  en=$(gcloud billing projects describe "$PROJECT" --format='value(billingEnabled)')
  [ "$en" = True ] || die "billing is not enabled on $PROJECT"
  echo "  Open https://console.cloud.google.com/billing/${acct#billingAccounts/}/credits and answer from that page:"
  read -r -p "  Remaining credit in USD (number only): " c </dev/tty
  read -r -p "  Credit expiry date (YYYY-MM-DD): " e </dev/tty
  read -r -p "  Does it apply to Compute Engine (VMs and Persistent Disk)? yes/no: " y </dev/tty
  c=${c//[\$, ]/}; e=${e//\//-}; y=$(tr '[:upper:]' '[:lower:]' <<<"${y// /}")
  note "  credit (from the Billing page, entered by operator): ${c} USD, expires ${e}, applies to Compute Engine: ${y}; account ${acct#billingAccounts/}"
  python3 -c "import sys; sys.exit(0 if float('${c:-0}') >= float('$(val total8)') else 1)" 2>/dev/null \
    || die "credit ${c} USD does not cover the n2-standard-8 plan ($(val total8) USD)"
  [[ "$e" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && "$e" > "$SHOW_DATE" ]] || die "credit expires ${e}, before the show"
  [ "$y" = yes ] || die "credit does not apply to Compute Engine"
  put credit "$c"
}

# ---------------------------------------------------------------- 3. rollback revisions, backup, restore test
read_engine_p1() {
  local r; r=$(rev $ENGINE); [[ "$r" =~ ^[0-9a-f]{40}$ ]] || die "cannot read the engine revision: $r"
  fetchable "$r" || die "engine rollback target $r cannot be fetched from GitHub (not installable again)"
  put p1_engine "$r"; note "  P1 engine rollback target: $r (fetchable)"
}
step_preflight() {
  say "3. P1 rollback revisions, P2 backup integrity, P3 restore test"
  gcloud compute instances list --filter="name~^club66" --format="table(name,status,machineType.basename())"
  local r out
  r=$(rev $SYNC); [[ "$r" =~ ^[0-9a-f]{40}$ ]] || die "cannot read the portal revision: $r"
  fetchable "$r" || die "portal rollback target $r cannot be fetched from GitHub (not installable again)"
  put p1_sync "$r"; note "  P1 portal rollback target: $r (fetchable)"
  if [ "$(vmstatus $ENGINE)" = RUNNING ]; then
    read_engine_p1
    on $ENGINE "c66 state | python3 -c 'import json,sys; d=json.load(sys.stdin); e=d[\"engine\"]; p=d[\"programme\"]; print(\"  engine before: output\", e.get(\"output\"), \"| destination\", p.get(\"destination\"), \"| config\", d.get(\"config\"))'" \
      | tee -a "$SUM" || note "  engine before: service not answering"
  else
    note "  engine server stopped; its rollback target is read after it starts (step 4), before any deploy"
  fi
  out=$(onsh $SYNC <<'EOF'
set -euo pipefail
exec 2>&1; trap 'echo "  failed on the server: $BASH_COMMAND (line $LINENO)"' ERR
systemctl start club66-sync-backup
f=$(ls -t /var/backups/club66-*.sql.gz | head -1)
age=$(( $(date +%s) - $(date -r "$f" +%s) )); [ $age -lt 900 ] || { echo "  backup: newest file is ${age}s old, not fresh"; exit 1; }
echo "  backup: $f $(stat -c %s "$f") bytes $(date -u -r "$f" +%FT%TZ)"
gzip -t "$f"; echo "  backup gzip integrity: ok"
zcat "$f" | tail -5 | grep -q "PostgreSQL database dump complete" || { echo "  backup: dump-complete marker MISSING"; exit 1; }
echo "  backup dump-complete marker: ok; sha256 $(sha256sum "$f" | cut -c1-64)"
SYNC_BACKUP_BUCKET=$(sed -n 's/^SYNC_BACKUP_BUCKET=//p' /etc/club66/sync.env | tail -1 | tr -d "\"' ")
# the portal's account may only write to the bucket (it cannot read backups back): Cloud Shell checks the copy
[ -n "$SYNC_BACKUP_BUCKET" ] && echo "OFFSITE gs://$SYNC_BACKUP_BUCKET/$(basename "$f") $(stat -c %s "$f")" \
  || echo "  backup off-server copy: no bucket configured"
sudo -u postgres dropdb --if-exists club66_restore_test
sudo -u postgres createdb club66_restore_test
trap 'sudo -u postgres dropdb --if-exists club66_restore_test' EXIT
gunzip -c "$f" | sudo -u postgres psql -q -v ON_ERROR_STOP=1 club66_restore_test >/dev/null
bad=0; n=0
for t in $(sudo -u postgres psql -tAc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1" club66); do
  r=$(sudo -u postgres psql -tAc "SELECT count(*) FROM \"$t\"" club66_restore_test 2>/dev/null || echo MISSING)
  l=$(sudo -u postgres psql -tAc "SELECT count(*) FROM \"$t\"" club66); n=$((n+1))
  if [ "$r" = MISSING ] || [ "$r" -gt "$l" ]; then bad=1; echo "  table $t: restored $r live $l  FAIL"
  elif [ "$r" != "$l" ]; then echo "  table $t: restored $r live $l (changed since the backup)"; fi
done
[ $bad = 0 ] || { echo "  P3 restore test: FAIL"; exit 1; }
echo "  P3 restore test: PASS ($n tables restored into a scratch database, counts match the live portal; scratch dropped)"
EOF
) || { echo "$out" | grep -v '^OFFSITE' | tee -a "$SUM"; die "backup or restore test failed"; }
  echo "$out" | grep -v '^OFFSITE' | tee -a "$SUM"
  local o obj size osize; o=$(grep '^OFFSITE' <<<"$out" || true)
  if [ -n "$o" ]; then
    read -r _ obj size <<<"$o"
    osize=$(gcloud storage objects describe "$obj" --format='value(size)' 2>&1 | tail -1)
    [ "$osize" = "$size" ] || die "off-server backup copy $obj: size '$osize', expected $size bytes"
    note "  backup off-server copy: $obj, $osize bytes, matches (checked from Cloud Shell)"
  fi
}

# ---------------------------------------------------------------- 4. server size
step_resize() {
  local type="$1" cur size
  say "4. $ENGINE -> $type, disk 100 GB"
  cur=$(gcloud compute instances describe $ENGINE --zone="$ZONE" --format='value(machineType.basename())')
  size=$(gcloud compute disks describe $ENGINE --zone="$ZONE" --format='value(sizeGb)')
  have prev_type || put prev_type "$cur"
  if [ "$cur" != "$type" ] || [ "$size" -lt 100 ]; then
    [ "$(vmstatus $ENGINE)" = TERMINATED ] || gcloud compute instances stop $ENGINE --zone="$ZONE" --quiet
    [ "$cur" = "$type" ] || gcloud compute instances set-machine-type $ENGINE --zone="$ZONE" --machine-type="$type"
    [ "$size" -ge 100 ] || gcloud compute disks resize $ENGINE --zone="$ZONE" --size=100GB --quiet
  fi
  [ "$(vmstatus $ENGINE)" = RUNNING ] || gcloud compute instances start $ENGINE --zone="$ZONE"
  local i; for i in $(seq 36); do on $ENGINE true >/dev/null 2>&1 && break; sleep 5; done
  local hw; hw=$(on $ENGINE 'echo "$(nproc) $(free -g | awk "/Mem/{print \$2}") $(df -BG --output=size / | tail -1 | tr -dc 0-9)"') \
    || die "engine server not reachable after start"
  read -r cpus ram disk <<<"$hw"
  local want=8; [ "$type" = n2-standard-16 ] && want=16
  [ "$cpus" = "$want" ] && [ "$ram" -ge $((want * 4 - 3)) ] && [ "$disk" -ge 95 ] \
    || die "engine server is $cpus vCPU / ${ram} GB / ${disk} GB disk, expected $type with 100 GB"
  note "  engine server: $type, $cpus vCPU, ${ram} GB RAM, ${disk} GB disk (was $(val prev_type); rollback: set-machine-type $(val prev_type); disk cannot shrink)"
  have p1_engine || read_engine_p1
}

# ---------------------------------------------------------------- 5. settings
step_settings() {
  say "5. Rehearsal settings (bandwidth test, fades off, Twitch only, delay ${DELAY_S} s)"
  local out
  out=$(onsh $ENGINE "DELAY_S=$DELAY_S" <<'EOF'
set -euo pipefail
exec 2>&1; trap 'echo "  failed on the server: $BASH_COMMAND (line $LINENO)"' ERR
f=/etc/club66/engine.env
[ -f $f.pre-rehearsal ] || cp -p $f $f.pre-rehearsal
setv() { if grep -q "^$1=" $f; then sed -i "s|^$1=.*|$1=$2|" $f; else echo "$1=$2" >> $f; fi; }
setv TWITCH_BANDWIDTH_TEST 1; setv SECOND_DESTINATION ""; setv CLUB66_FADE_MS 0; setv CLUB66_DELAY_SECONDS "$DELAY_S"
for kv in TWITCH_BANDWIDTH_TEST=1 SECOND_DESTINATION= CLUB66_FADE_MS=0 "CLUB66_DELAY_SECONDS=$DELAY_S"; do
  grep -qx "$kv" $f || { echo "  setting $kv NOT applied"; exit 1; }
done
echo "  settings: TWITCH_BANDWIDTH_TEST=1 SECOND_DESTINATION=(none) CLUB66_FADE_MS=0 CLUB66_DELAY_SECONDS=$DELAY_S (previous file kept: $f.pre-rehearsal)"
EOF
) || { echo "$out"; die "rehearsal settings could not be applied"; }
  echo "$out" | tee -a "$SUM"
}

# ---------------------------------------------------------------- 6. deploy and verify
verify_engine() {   # running revision and effective configuration of the engine service
  local _; for _ in $(seq 12); do on $ENGINE "c66 state" >/dev/null 2>&1 && break; sleep 10; done
  on $ENGINE "c66 state" | python3 -c '
import json, sys
sha, delay = sys.argv[1], int(sys.argv[2]); d = json.load(sys.stdin); c = d.get("config") or {}; e, p = d["engine"], d["programme"]
want = {"revision": sha, "fade_ms": 0, "bandwidth_test": True, "delay_s": delay, "video_kbps": 4500, "audio_kbps": 256, "srt_latency_ms": 1500}
bad = [f"{k}={c.get(k)!r} (want {v!r})" for k, v in want.items() if c.get(k) != v]
dest = p.get("destination")
if dest and "bandwidth" not in str(dest).lower():
    bad.append(f"destination {dest!r} is not the bandwidth test")
rev, fade, dl, bw, out, fps = c.get("revision"), c.get("fade_ms"), c.get("delay_s"), c.get("bandwidth_test"), e.get("output"), p.get("fps")
print(f"  engine running: revision {rev}, fade {fade} ms, delay {dl} s, bandwidth test {bw}, output {out}, fps {fps}, destination {dest}")
sys.exit("  engine verification FAIL: " + "; ".join(bad) if bad else 0)' "$SHA" "$DELAY_S"
}
rollback() {
  say "ROLLBACK to the recorded previous revisions"
  local s e; s=$(val p1_sync); e=$(val p1_engine)
  [ -n "$s" ] && on $SYNC "sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh $s" && note "  portal rolled back to $s"
  [ -n "$e" ] && on $ENGINE "sudo bash /opt/club66/platform/infra/gcp/install.sh $e && sudo systemctl daemon-reload && sudo systemctl restart club66-engine" \
    && note "  engine rolled back to $e"
  rm -f "$ST/deploy"
}
step_deploy() {
  say "6. Deploy $SHA (portal, then engine) and verify"
  on $SYNC "sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh $SHA" || { rollback; die "portal install failed; rolled back"; }
  on $SYNC "curl -sf http://127.0.0.1:8080/healthz >/dev/null" || { rollback; die "portal health check failed after install; rolled back"; }
  local p; p=$(rev $SYNC)
  [ "$p" = "$SHA" ] || { rollback; die "portal revision $p is not $SHA; rolled back"; }
  note "  portal running revision: $p, health ok"
  on $ENGINE "sudo bash /opt/club66/platform/infra/gcp/install.sh $SHA && sudo systemctl daemon-reload && sudo systemctl restart club66-engine" \
    || { rollback; die "engine install failed; rolled back"; }
  local v; v=$(verify_engine 2>&1) && { echo "$v" | tee -a "$SUM"; } || { echo "$v" | tee -a "$SUM"; rollback; die "engine verification failed; rolled back"; }
  on $ENGINE "c66 dests" | sed 's/^/  /'
}

# ---------------------------------------------------------------- 7-9. jobs on the engine server
job_state() { on $ENGINE "if systemctl is-active -q c66-$1; then echo running; elif [ -f /var/tmp/c66-$1/finished ]; then echo done; else echo none; fi"; }
start_job() {   # name kind minutes warmup
  onsh $ENGINE "TOOLS=$TOOLS SHA=$SHA NAME=$1 KIND=$2 MINS=${3:-0} WARM=${4:-0}" <<'EOF'
set -euo pipefail
exec 2>&1; trap 'echo "  failed on the server: $BASH_COMMAND (line $LINENO)"' ERR
if [ "$(git -C /var/tmp/c66-tools rev-parse HEAD 2>/dev/null)" != "$TOOLS" ]; then
  git -C /opt/club66 fetch -q origin "$TOOLS"
  rm -rf /var/tmp/c66-tools; git -C /opt/club66 worktree prune
  git -C /opt/club66 worktree add -q --detach /var/tmp/c66-tools "$TOOLS"
fi
git -C /var/tmp/c66-tools diff --quiet "$SHA" -- platform/engine/club66_engine || { echo "engine code differs from $SHA"; exit 1; }
systemctl stop club66-engine          # tests and the soak never run next to a live engine
T=/var/tmp/c66-tools/platform; W=/var/tmp/c66-$NAME; rm -rf "$W"; mkdir -p "$W"
if [ "$KIND" = checks ]; then
  cat > "$W/run.sh" <<RUN
cd /var/tmp/c66-tools
for c in "engine/tools/gate1_check.py gate1" "engine/tools/delay_check.py delay" \
         "engine/tools/output_check.py output" "engine/tools/multi_output_check.py multi_output" "engine/tools/speaker_check.py speaker"; do
  set -- \$c; s=\$(date +%s)
  /usr/bin/python3 $T/\$1 $W/\$2 > $W/\$2.log 2>&1; rc=\$?
  echo "\$2 exit=\$rc seconds=\$((\$(date +%s)-s))" >> $W/exit-codes.txt
done
systemctl start club66-engine; touch $W/finished
RUN
else
  cat > "$W/run.sh" <<RUN
cd /var/tmp/c66-tools
SOAK_WARMUP_S=$WARM /usr/bin/python3 $T/tools/soak_check.py $W $MINS > $W/soak.log 2>&1; echo "exit=\$?" > $W/exit-code.txt
systemctl start club66-engine; touch $W/finished
RUN
fi
systemd-run -q --collect --unit=c66-$NAME bash "$W/run.sh"
echo "  started $NAME on the engine server ($(date -u +%FT%TZ))"
EOF
}
wait_job() {
  local t0=$SECONDS s
  while :; do
    s=$(job_state "$1") || { sleep 30; continue; }       # a dropped SSH connection is not a failure: ask again
    [ "$s" = running ] || break
    printf '  %s running, %d min waited  (%s)\n' "$1" $(( (SECONDS - t0) / 60 )) "$(date -u +%H:%M:%SZ)"; sleep 120
  done
  [ "$s" = done ] || die "job $1 is not running and left no result (server restarted?)"
}
run_job() { case "$(job_state "$1")" in none) start_job "$@" || die "could not start $1";; esac; wait_job "$1"; }

step_checks() {
  say "7. Precursor checks on the engine server (gate1, delay, output, multi-output, speaker; about 15 min)"
  run_job checks checks
  local out; out=$(on $ENGINE "cat /var/tmp/c66-checks/exit-codes.txt")
  echo "$out" | sed 's/^/  check /' | tee -a "$SUM"
  [ "$(grep -c ' exit=0 ' <<<"$out")" = 5 ] || {
    on $ENGINE 'for f in /var/tmp/c66-checks/*.log; do echo "-- $f"; tail -15 "$f"; done' | tee -a "$SUM"
    die "a precursor check failed (exit codes above)"; }
  note "  precursor checks on the server: 5/5 exit 0 (live, timeline and console checks need a database or a browser, which the show server does not carry: run by engineering on $SHA)"
}

soak_eval() {   # name mode -> prints verdicts; last line DECISION=OK|ESCALATE|STOP
  on $ENGINE "python3 - /var/tmp/c66-$1/soak.json $2" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1])); res = {r["id"]: r for r in d["results"]}
except Exception as e:
    print(f"  no results ({e!r})"); print("DECISION=STOP"); sys.exit()
mode = sys.argv[2]
for r in d["results"]:
    print(f"  {r['verdict']:<7} {r['id']:<4} {r['name']}  {json.dumps(r['value'], default=str)[:300]}")
bad = {k for k, r in res.items() if r["verdict"] != "PASS"}
if mode == "soak":
    print("DECISION=" + ("OK" if not bad else "STOP")); sys.exit()
s4 = res.get("S4", {}).get("value"); p95 = s4.get("engine_p95_pct") if isinstance(s4, dict) else None
print(f"  sizing: engine CPU p95 {p95} % of vCPUs (escalation above 60 %)")
size_bad = bool(bad & {"S3", "S4"}) or (p95 is not None and p95 > 60)
other = bad - {"S3", "S4", "S6"}        # S6 needs the 30-minute warm-up of the full soak
print("DECISION=" + ("STOP" if other else "ESCALATE" if size_bad else "OK"))
PY
}
step_sizing() {
  local name=sizing; [ "$(val type)" = n2-standard-16 ] && name=sizing16
  say "8. 30-minute show-equivalent sizing run on $(val type) (about 40 min with analysis)"
  run_job $name soak 30 300
  local out dec; out=$(soak_eval $name sizing); echo "$out" | grep -v '^DECISION' | tee -a "$SUM"
  dec=$(grep '^DECISION=' <<<"$out" | cut -d= -f2)
  case "$dec" in
    OK) note "  sizing on $(val type): accepted";;
    ESCALATE)
      [ "$(val type)" = n2-standard-16 ] && die "sizing fails on n2-standard-16 as well: a material failure for Eron"
      python3 -c "import sys; sys.exit(0 if float('$(val total16)') <= $BUDGET_USD and float('$(val credit)') >= float('$(val total16)') else 1)" \
        || die "sizing requires n2-standard-16, whose plan ($(val total16) USD) exceeds the budget or credit"
      note "  sizing rule met on n2-standard-8: escalating once to n2-standard-16 (approved direction)"
      put type n2-standard-16; step_resize n2-standard-16
      local v; v=$(verify_engine 2>&1) && { echo "$v" | tee -a "$SUM"; } || { echo "$v"; die "engine verification failed after resize"; }
      step_sizing;;
    *) die "sizing run failed a criterion that more CPU does not fix (verdicts above)";;
  esac
}

step_soak_start() {
  say "9. Starting the 8-hour soak on $(val type)"
  case "$(job_state soak)" in
    none) start_job soak soak 480 1800 || die "could not start the soak"
          note "  8-hour soak started $(date -u +%FT%TZ) on $(val type); run 'rehearsal.sh finish' after $(date -u -d '+8 hours 40 minutes' +%FT%H:%MZ)";;
    running) note "  8-hour soak already running; run 'rehearsal.sh finish' when it has ended";;
    *) note "  8-hour soak already finished; run 'rehearsal.sh finish'";;
  esac
}

# ---------------------------------------------------------------- finish
evidence() {
  say "Evidence bundle"
  local b; b="c66-evidence-$(date -u +%Y%m%dT%H%MZ)"
on $ENGINE "cd /var/tmp; sudo find c66-checks c66-sizing c66-sizing16 c66-soak -type f -size -50M 2>/dev/null > /tmp/$b.list; sudo tar czf /tmp/$b-server.tgz -T /tmp/$b.list; sudo cp /etc/club66/engine.env /tmp/$b-engine.env; sudo chmod a+r /tmp/$b-*" \
    || die "could not bundle the server evidence"
  gcloud compute scp --zone="$ZONE" --quiet "$ENGINE:/tmp/$b-server.tgz" "$ENGINE:/tmp/$b-engine.env" "$LOGDIR/"
  tar czf "$HOME/$b.tgz" -C "$HOME" c66-rehearsal
  on $ENGINE "sudo find /var/tmp/c66-sizing /var/tmp/c66-sizing16 /var/tmp/c66-soak -type f -size +50M -delete 2>/dev/null; sudo rm -f /tmp/$b*; true"
  note "  evidence: $HOME/$b.tgz (logs, summary, results; media deleted from the server). Download: Cloud Shell menu -> Download -> $b.tgz"
}
step_finish() {
  case "$(job_state soak)" in
    running) on $ENGINE "tail -1 /var/tmp/c66-soak/soak.log" || true; echo "  the soak is still running; run 'finish' again later"; exit 0;;
    none) die "no soak has run on the engine server";;
  esac
  say "10. 8-hour soak verdicts"
  local out; out=$(soak_eval soak soak); echo "$out" | grep -v '^DECISION' | tee -a "$SUM"
  evidence
  gcloud compute instances stop $ENGINE --zone="$ZONE" --quiet && note "  engine server parked (compute billing stopped)"
  grep -q '^DECISION=OK' <<<"$out" || die "8-hour soak NOT ACCEPTED (verdicts above)"
  note "  8-hour soak: ALL PASS on $(val type) at $SHA"
}

case "$cmd" in
go)
  note "---- go $(date -u +%FT%TZ)  candidate $SHA  tools $TOOLS"
  have prices    || { step_prices;    put prices ok; }
  have credit    || { step_credit; }
  have preflight || { step_preflight; put preflight ok; }
  have type      || put type n2-standard-8
  step_resize "$(val type)"          # idempotent: changes only what differs, always verifies vCPU, RAM and disk
  have settings  || { step_settings;  put settings ok; }
  have deploy    || { step_deploy;    put deploy ok; }
  have checks    || { step_checks;    put checks ok; }
  have sizing    || { step_sizing;    put sizing ok; }
  step_soak_start
  note "  go complete: every gate passed"; paste_summary;;
finish) note "---- finish $(date -u +%FT%TZ)"; step_finish; paste_summary;;
status) on $ENGINE 'systemctl list-units "c66-*" --all --no-legend; echo "engine service: $(systemctl is-active club66-engine)"; for d in /var/tmp/c66-*/; do echo "-- $d"; tail -2 $d/soak.log $d/exit-codes.txt 2>/dev/null; done';;
park)   on $ENGINE 'systemctl is-active -q c66-soak c66-sizing c66-sizing16 c66-checks && { echo "a run is in progress"; exit 1; } || true' \
          && gcloud compute instances stop $ENGINE --zone="$ZONE" --quiet;;
rollback) rollback; note "  rollback done; verify with 'status'"; paste_summary;;
*) sed -n '2,20p' "$0"; exit 2;;
esac
