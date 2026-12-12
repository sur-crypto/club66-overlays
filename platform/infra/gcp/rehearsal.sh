#!/usr/bin/env bash
# CLUB66 — rehearsal infrastructure validation, pinned deployment, precursor checks, sizing run and 8-hour soak.
# Cloud Shell, project club66-broadcast-28540. Two commands in all:
#
#   bash platform/infra/gcp/rehearsal.sh go       prices -> credit -> rollback revisions + backup/restore -> resize ->
#                                                 settings -> deploy + verify -> precursor checks -> 30-min sizing run
#                                                 (escalates once to $ESCALATE_TO if the sizing rule says so) -> starts
#                                                 the 8-hour soak on the server. About 75 minutes.
#   bash platform/infra/gcp/rehearsal.sh finish   after the soak (about 8 h 40 min later): verdicts, evidence bundle,
#                                                 server parked.
#
# Both are resumable: if Cloud Shell disconnects, run the same command again; finished steps are skipped and running
# jobs are waited for (they run on the server, not in Cloud Shell). Every check is automatic; any failure prints
# STOP with the reason and the summary to paste, and changes nothing further. A failed deployment check rolls the
# portal and engine back to the recorded previous revisions before stopping.
#
# Sizing acceptance is 13/13. Only a pure CPU shortfall (S3/S4, or engine CPU p95 > 60 %) escalates, once, to
# $ESCALATE_TO (default n2-custom-10-40960: the project's 12-vCPU quota excludes n2-standard-16), and only if the spend reconciled from the audit log plus the remaining plan stays within the budget
# and credit; the precursor checks and the sizing run are then repeated on the larger server before the soak starts.
#
# Evidence is never deleted here. finish screens it for credentials, copies a private bundle (settings redacted) to
# Cloud Shell, uploads the raw evidence to the archive bucket and verifies every file by size and MD5.
# Also:
#   reanalyse [dir]   the corrected verifier on a COPY of the original sizing (default /var/tmp/c66-sizing); the
#                     original is hashed before and after and never written to; go then uses the reanalysis
#   archive <dir>     screen, upload and verify one evidence directory on the engine server
#   spend             spend since authorization (audit log x list prices) and the projection against the budget
#   status, park (stop the engine server), rollback (redeploy the recorded previous revisions)
#   freeze-updates    no automatic package upgrades or service restarts on either server until after the show
#                     (audit 38); every job refuses to start until this holds; thaw-updates after the show
#   SOAK_RUN=2 go     a re-run of the soak on the same candidate, in its own folder and archive path
#
# Nothing here transmits publicly: checks and the soak stream to local receivers on the server; the deployed engine
# runs with Twitch in bandwidth-test mode. Logs, state and evidence: ~/c66-rehearsal/.
set -euo pipefail
SHA="${CANDIDATE:-e4073fe21567756a3a3b32401c9360fa418b8069}"   # the authorized candidate (full SHA, never a branch)
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "STOP: CANDIDATE must be a full 40-character commit ID"; exit 1; }
SOAK_RUN="${SOAK_RUN:-}"  # a re-run on the same candidate (2, 3, ...) gets its own job, folder and archive path (audit 38)
[[ -z "$SOAK_RUN" || "$SOAK_RUN" =~ ^[2-9]$ ]] || { echo "STOP: SOAK_RUN must be a single digit from 2"; exit 1; }
SOAKJ="soak-${SHA:0:7}${SOAK_RUN:+-r$SOAK_RUN}"   # one soak per candidate and run: earlier soaks are never reused or overwritten
FADE_MS="${FADE_MS:-0}"                                 # picture fades for the rehearsal (D-04: 600 once accepted)
SECOND_DEST="${SECOND_DEST:-}"                          # mixcloud (D-08); it always starts switched OFF
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; REGION="${ZONE%-*}"
ENGINE=club66-engine; SYNC=club66-sync
BUDGET_USD=50; SHOW_DATE=2026-12-18     # Director: $50 per show, from that show's authorization
# Escalation target after a pure CPU shortfall on n2-standard-8. n2-standard-16 does not fit the project's 12-vCPU
# global quota (raise refused 10 Dec); a 10-vCPU custom N2 does (Director, 10 Dec). Override with ESCALATE_TO=.
ESCALATE_TO="${ESCALATE_TO:-n2-custom-10-40960}"
DELAY_S="${DELAY_S:-15}"                               # rehearsal safety delay (Director decision; 15 s as tested)
AUTH_TS=2026-12-10T18:18:00Z    # Director's rehearsal authorization: spend is reconciled from here
ARCHIVE_BUCKET="${ARCHIVE_BUCKET:-club66-broadcast-28540-archive}"   # off-server evidence (private)
REMAIN_HOURS=28      # after escalation: sizing 1, checks 0.5, soak 8.7, rehearsals 8, show 10
EGRESS_USD_GB=0.12   # internet egress list price used for the estimate only; the Billing console is authoritative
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
vcpus_of() { case "$1" in n2-standard-*) echo "${1##*-}";; n2-custom-*) local x="${1#n2-custom-}"; echo "${x%%-*}";; *) echo 0;; esac; }
ram_gb_of() { case "$1" in n2-standard-*) echo $(( ${1##*-} * 4 ));; n2-custom-*) echo $(( ${1##*-} / 1024 ));; *) echo 0;; esac; }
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
  out=$(python3 - "$(gcloud auth print-access-token)" "$REGION" "$PLAN_HOURS" "$ESCALATE_TO" <<'PY'
import json, sys, urllib.request, urllib.parse
tok, region, hours = sys.argv[1], sys.argv[2], float(sys.argv[3])
want = {"core": "N2 Instance Core running in Americas", "ram": "N2 Instance Ram running in Americas", "pd": "Balanced PD Capacity",
        "ccore": "N2 Custom Instance Core running in Americas", "cram": "N2 Custom Instance Ram running in Americas",
        "ecore": "E2 Instance Core running in Americas", "eram": "E2 Instance Ram running in Americas"}
required = ("core", "ram", "pd")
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
missing = [want[k] for k in required if k not in found]
if missing:
    print("PRICE_MISSING", "; ".join(missing)); sys.exit(0)
for k in want:
    if k in found:
        p, unit, desc, sku = found[k]; print(f"  price: {desc} = {p:.6f} USD per {unit} (SKU {sku})")
core, ram, pd = found["core"][0], found["ram"][0], found["pd"][0]
h8, h16, disk = 8 * core + 32 * ram, 16 * core + 64 * ram, 100 * pd * 21 / 30      # disk: 100 GB to 31 Dec
t8, t16 = hours * h8 + disk, hours * h16 + disk
print(f"  n2-standard-8 {h8:.4f} USD/h; n2-standard-16 {h16:.4f} USD/h; 100 GB disk {100*pd:.2f} USD/month ({disk:.2f} to 31 Dec)")
print(f"  plan {hours:.0f} h: n2-standard-8 {t8:.2f} USD, n2-standard-16 {t16:.2f} USD (excl. egress to Twitch in rehearsals, ~2.2 GB/h)")
print(f"PLAN {t8:.2f} {t16:.2f}")
rate = lambda k, fb: found[k][0] if k in found else fb
esc = sys.argv[4]; n, mb = (int(x) for x in esc.split("-")[2:4]) if esc.startswith("n2-custom-") else (16, 65536)
hourly = {"n2-standard-8": h8, "n2-standard-16": h16, "e2-standard-8": 8 * rate("ecore", core) + 32 * rate("eram", ram),
          esc: n * rate("ccore", core * 1.05) + mb / 1024 * rate("cram", ram * 1.05)}
print(f"  {esc} {hourly[esc]:.4f} USD/h: plan {hours * hourly[esc] + disk:.2f} USD")
print("RATESJSON " + json.dumps({"hourly": hourly, "pd": pd}))
PY
) || die "price lookup failed (billing catalogue not reachable)"
  echo "$out" | grep -v '^PLAN\|^RATESJSON' | tee -a "$SUM"
  grep -q '^PRICE_MISSING' <<<"$out" && die "price not found in the catalogue: $(grep '^PRICE_MISSING' <<<"$out")"
  read -r _ t8 t16 < <(grep '^PLAN' <<<"$out")
  put total8 "$t8"; put total16 "$t16"; put rates.json "$(grep '^RATESJSON' <<<"$out" | cut -d' ' -f2-)"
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
  local want wram; want=$(vcpus_of "$type"); wram=$(ram_gb_of "$type")
  [ "$want" -gt 0 ] || die "unsupported machine type $type"
  [ "$cpus" = "$want" ] && [ "$ram" -ge $((wram - 3)) ] && [ "$disk" -ge 95 ] \
    || die "engine server is $cpus vCPU / ${ram} GB / ${disk} GB disk, expected $type with 100 GB"
  note "  engine server: $type, $cpus vCPU, ${ram} GB RAM, ${disk} GB disk (was $(val prev_type); rollback: set-machine-type $(val prev_type); disk cannot shrink)"
  have p1_engine || read_engine_p1
}

# ---------------------------------------------------------------- 5. settings
step_settings() {
  say "5. Rehearsal settings (bandwidth test, fades ${FADE_MS} ms, second destination ${SECOND_DEST:-none} (off), delay ${DELAY_S} s)"
  local out
  out=$(onsh $ENGINE "DELAY_S=$DELAY_S FADE_MS=$FADE_MS SECOND_DEST=$SECOND_DEST" <<'EOF'
set -euo pipefail
exec 2>&1; trap 'echo "  failed on the server: $BASH_COMMAND (line $LINENO)"' ERR
f=/etc/club66/engine.env
[ -f $f.pre-rehearsal ] || cp -p $f $f.pre-rehearsal
setv() { if grep -q "^$1=" $f; then sed -i "s|^$1=.*|$1=$2|" $f; else echo "$1=$2" >> $f; fi; }
setv TWITCH_BANDWIDTH_TEST 1; setv SECOND_DESTINATION "$SECOND_DEST"; setv CLUB66_FADE_MS "$FADE_MS"; setv CLUB66_DELAY_SECONDS "$DELAY_S"
for kv in TWITCH_BANDWIDTH_TEST=1 "SECOND_DESTINATION=$SECOND_DEST" "CLUB66_FADE_MS=$FADE_MS" "CLUB66_DELAY_SECONDS=$DELAY_S"; do
  grep -qx "$kv" $f || { echo "  setting $kv NOT applied"; exit 1; }
done
echo "  settings: TWITCH_BANDWIDTH_TEST=1 SECOND_DESTINATION=${SECOND_DEST:-(none)} (starts OFF) CLUB66_FADE_MS=$FADE_MS CLUB66_DELAY_SECONDS=$DELAY_S (previous file kept: $f.pre-rehearsal)"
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
want = {"revision": sha, "fade_ms": int(sys.argv[3]), "bandwidth_test": True, "delay_s": delay, "video_kbps": 4500, "audio_kbps": 256, "srt_latency_ms": 1500}
bad = [f"{k}={c.get(k)!r} (want {v!r})" for k, v in want.items() if c.get(k) != v]
dest = p.get("destination")
if dest and "bandwidth" not in str(dest).lower():
    bad.append(f"destination {dest!r} is not the bandwidth test")
rev, fade, dl, bw, out, fps = c.get("revision"), c.get("fade_ms"), c.get("delay_s"), c.get("bandwidth_test"), e.get("output"), p.get("fps")
print(f"  engine running: revision {rev}, fade {fade} ms, delay {dl} s, bandwidth test {bw}, output {out}, fps {fps}, destination {dest}")
sys.exit("  engine verification FAIL: " + "; ".join(bad) if bad else 0)' "$SHA" "$DELAY_S" "$FADE_MS"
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
TOOLS_SETUP='if [ "$(git -C /var/tmp/c66-tools rev-parse HEAD 2>/dev/null)" != "$TOOLS" ]; then
  git -C /opt/club66 fetch -q origin "$TOOLS"
  rm -rf /var/tmp/c66-tools; git -C /opt/club66 worktree prune
  git -C /opt/club66 worktree add -q --detach /var/tmp/c66-tools "$TOOLS"
fi
git -C /var/tmp/c66-tools diff --quiet "$SHA" -- platform/engine/club66_engine || { echo "engine code differs from $SHA"; exit 1; }'
BUSY='systemctl list-units "c66-*" --state=active --no-legend | grep -q . && { echo "  another rehearsal job is running on the engine server:"; systemctl list-units "c66-*" --state=active --no-legend; exit 1; }; true'

# Audit 38: unattended-upgrades + needrestart restarted the 231c666 soak mid-run, and the daily upgrade timer fires
# 22:00-23:00 PT, inside the show. Until after the show: no automatic package lists, upgrades or service restarts.
FROZEN_CHECK=$(cat <<'EOF'
bad=""
for t in apt-daily-upgrade.timer apt-daily.timer; do
  case "$(systemctl is-enabled $t 2>/dev/null || true)" in disabled|masked|"") ;; *) bad="$bad $t:enabled";; esac
  systemctl is-active -q $t && bad="$bad $t:active"
done
UU=0; eval "$(apt-config shell UU APT::Periodic::Unattended-Upgrade)"; [ "$UU" = 0 ] || bad="$bad unattended-upgrade:$UU"
if command -v needrestart >/dev/null; then
  r=$(cat /etc/needrestart/needrestart.conf /etc/needrestart/conf.d/*.conf 2>/dev/null | grep -E '^[^#]*nrconf[{]restart[}]' | tail -1)
  case "$r" in *"'l'"*) ;; *) bad="$bad needrestart:automatic";; esac
fi
EOF
)
frozen() { { echo "$FROZEN_CHECK"; echo '[ -z "$bad" ] && echo frozen || echo "NOT frozen:$bad"'; } | onsh "$1" "X=1" | tail -1; }
freeze_updates() {   # <vm>: list-only needrestart, periodic apt off, both apt timers disabled; nothing is upgraded here
  onsh "$1" <<'EOF'
set -e
mkdir -p /etc/needrestart/conf.d
cat > /etc/needrestart/conf.d/90-club66-no-auto-restart.conf <<'CONF'
# CLUB66 (audit 38): list services that need a restart; never restart them automatically. Remove after the show.
$nrconf{restart} = 'l';
CONF
cat > /etc/apt/apt.conf.d/99club66-no-auto-upgrade <<'CONF'
// CLUB66 (audit 38): no automatic package lists or upgrades until after the show. Remove after the show.
APT::Periodic::Update-Package-Lists "0";
APT::Periodic::Unattended-Upgrade "0";
CONF
systemctl disable --now apt-daily-upgrade.timer apt-daily.timer 2>&1 | grep -v "^Removed" || true
EOF
}
thaw_updates() {     # <vm>: after the show only: Ubuntu's defaults back
  onsh "$1" <<'EOF'
set -e
rm -f /etc/needrestart/conf.d/90-club66-no-auto-restart.conf /etc/apt/apt.conf.d/99club66-no-auto-upgrade
systemctl enable --now apt-daily-upgrade.timer apt-daily.timer
EOF
}

job_state() { on $ENGINE "if systemctl is-active -q c66-$1; then echo running; elif [ -f /var/tmp/c66-$1/finished ]; then echo done; else echo none; fi"; }
start_job() {   # name kind minutes warmup
  { echo "$TOOLS_SETUP"; echo "$FROZEN_CHECK"; cat; } <<'EOF' | onsh $ENGINE "TOOLS=$TOOLS SHA=$SHA NAME=$1 KIND=$2 MINS=${3:-0} WARM=${4:-0}"
# Audit 38: no job starts while the server can upgrade or restart services by itself, or without room to finish.
[ -z "$bad" ] || { echo "  automatic upgrades or restarts are on (${bad# }): run 'rehearsal.sh freeze-updates' first"; exit 1; }
need=5; [ "$KIND" = checks ] || need=$(( ${MINS%.*} * 44 / 600 + 5 ))   # ~2.2 GB/h of receiver segments + ~2.2 GB/h of archive
free=$(df --output=avail -BG /var/tmp | tail -1 | tr -dc 0-9)
[ "$free" -ge "$need" ] || { echo "  only ${free} GB free in /var/tmp; $NAME needs ${need} GB (archive and remove old evidence first)"; exit 1; }
echo "  automatic upgrades and restarts off; ${free} GB free (${need} GB needed)"
systemctl stop club66-engine          # tests and the soak never run next to a live engine
# Clean process table (Sophia, 11 Dec, after E-1): a leftover engine, probe, check or soak skews CPU, fps and S13.
sleep 2; stale=$(pgrep -af 'club66_engine\.playout|soak_check\.py|_check\.py|gst-launch-1\.0|ffmpeg .*srt://' || true)
[ -z "$stale" ] || { echo "  STALE processes on the engine server (stop them first; nothing started):"; echo "$stale" | sed 's/^/    /'; exit 1; }
echo "  process table clean: no engine, probe, check or soak processes"
T=/var/tmp/c66-tools/platform; W=/var/tmp/c66-$NAME; rm -rf "$W"; mkdir -p "$W"
if [ "$KIND" = checks ]; then
  cat > "$W/run.sh" <<RUN
[ -e $W/started ] && { echo "run.sh started again \$(date -u +%FT%TZ): the run was interrupted and is not repeated" >> $W/interrupted.txt; systemctl start club66-engine; touch $W/finished; exit 0; }
touch $W/started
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
[ -e $W/started ] && { echo "run.sh started again \$(date -u +%FT%TZ): the run was interrupted and is not repeated" >> $W/interrupted.txt; systemctl start club66-engine; touch $W/finished; exit 0; }
touch $W/started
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

step_checks() {   # checks | checks-<vCPUs> (repeated on the escalated server)
  say "7. Precursor checks on $(val type) (gate1, delay, output, multi-output, speaker; about 15 min)"
  run_job "$1" checks
  local out; out=$(on $ENGINE "cat /var/tmp/c66-$1/exit-codes.txt")
  echo "$out" | sed 's/^/  check /' | tee -a "$SUM"
  [ "$(grep -c ' exit=0 ' <<<"$out")" = 5 ] || {
    on $ENGINE "for f in /var/tmp/c66-$1/*.log; do echo \"-- \$f\"; tail -15 \"\$f\"; done" | tee -a "$SUM"
    die "a precursor check failed on $(val type) (exit codes above)"; }
  note "  precursor checks on $(val type): 5/5 exit 0 (live, timeline and console checks need a database or a browser, which the show server does not carry: run by engineering on $SHA)"
  put "$1" ok
}

soak_eval() {   # results dir, mode (sizing|soak) -> verdicts; last line DECISION=OK|ESCALATE|STOP
  on $ENGINE "python3 - $1/soak.json $2" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1])); res = {r["id"]: r for r in d["results"]}
except Exception as e:
    print(f"  no results ({e!r})"); print("DECISION=STOP"); sys.exit()
mode = sys.argv[2]
for r in d["results"]:
    print(f"  {r['verdict']:<7} {r['id']:<4} {r['name']}  {json.dumps(r['value'], default=str)[:300]}")
bad = {k for k, r in res.items() if r["verdict"] != "PASS"}
passed = sum(1 for r in res.values() if r["verdict"] == "PASS")
N = 13                                  # S1-S13 (S13 picture follows takes, added after E-1)
print(f"  accepted criteria: {passed}/{N} (acceptance requires {N}/{N})")
if len(res) != N or mode == "soak":
    print("DECISION=" + ("OK" if not bad and len(res) == N else "STOP")); sys.exit()
s4 = res.get("S4", {}).get("value"); p95 = s4.get("engine_p95_pct") if isinstance(s4, dict) else None
print(f"  sizing: engine CPU p95 {p95} % of vCPUs (escalation above 60 %)")
cpu_bound = bool(bad & {"S3", "S4"}) or (p95 is not None and p95 > 60)
# all or nothing: only a pure CPU shortfall (S3/S4 or p95 > 60 %) is fixed by a larger server
print("DECISION=" + ("OK" if not bad and not cpu_bound else "ESCALATE" if cpu_bound and bad <= {"S3", "S4"} else "STOP"))
PY
}

# ---------------------------------------------------------------- spend reconciliation
step_spend() {   # [target type]: spend since authorization and the projection on that type; exit 1 if over budget or credit
  say "Spend reconciliation (since $AUTH_TS)"
  have rates.json || step_prices
  local target="${1:-$(val type)}"
  local logs out
  logs=$(gcloud logging read "resource.type=\"gce_instance\" AND protoPayload.resourceName:\"instances/$ENGINE\" AND (protoPayload.methodName:\"instances.start\" OR protoPayload.methodName:\"instances.stop\" OR protoPayload.methodName:\"instances.setMachineType\") AND timestamp>=\"$AUTH_TS\"" \
         --project="$PROJECT" --format=json --order=asc --limit=500) || die "cannot read the Compute Engine audit log"
  out=$(python3 - "$AUTH_TS" "$(val rates.json)" "$(val prev_type)" "$(vmstatus $ENGINE)" "$target" "$BUDGET_USD" "$REMAIN_HOURS" "$EGRESS_USD_GB" <(printf '%s' "$logs") "$(val credit)" <<'PY'
import json, sys
from datetime import datetime, timezone
auth, rates, prev, status_now, plan_type, budget, remain, egress, logfile, credit = sys.argv[1:11]
r = json.loads(rates); hourly, pd = r["hourly"], r["pd"]
t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
now = datetime.now(timezone.utc); t0 = t(auth)
ev, types = {}, {}
for e in json.load(open(logfile)):
    pp = e.get("protoPayload", {}); m = pp.get("methodName", "").rsplit(".", 1)[-1]
    op = (e.get("operation") or {}).get("id") or e.get("insertId")
    if e.get("severity") == "ERROR" or (pp.get("status") or {}).get("code"):
        continue
    when = t(e["timestamp"])
    key = (m, op)
    if (pp.get("request") or {}).get("machineType"):        # only on the operation's first log entry
        types[key] = pp["request"]["machineType"].rsplit("/", 1)[-1]
    if key not in ev or ((e.get("operation") or {}).get("last") and when > ev[key][0]):
        ev[key] = (when, m, key)
events = sorted(ev.values(), key=lambda x: x[0])
mtype, running, since, hours, egress_h = prev or "e2-standard-4", False, None, {}, 0.0
for when, m, key in events:
    if m == "setMachineType":
        mtype = types.get(key, mtype)
        print(f"  {when:%m-%d %H:%M}Z machine type -> {mtype}")
    elif m == "start" and not running:
        running, since = True, when; print(f"  {when:%m-%d %H:%M}Z started ({mtype})")
    elif m == "stop" and running:
        hours[mtype] = hours.get(mtype, 0) + (when - since).total_seconds() / 3600; running = False
        print(f"  {when:%m-%d %H:%M}Z stopped")
if running or status_now == "RUNNING":
    hours[mtype] = hours.get(mtype, 0) + (now - (since or t0)).total_seconds() / 3600
compute = sum(h * hourly.get(k, hourly["n2-standard-16"]) for k, h in hours.items())
disk_days = (now - t0).total_seconds() / 86400
disk = 100 * pd * disk_days / 30
egress_gb = sum(hours.values()) * 2.2              # upper bound: bandwidth-test stream while the engine idles
egress_usd = egress_gb * float(egress)
spent = compute + disk + egress_usd
for k, h in hours.items():
    note = "" if k in hourly else " (NO RATE for this type: counted at the n2-standard-16 rate)"
    print(f"  running {h:.2f} h on {k} = {h * hourly.get(k, hourly['n2-standard-16']):.2f} USD{note}")
print(f"  disk 100 GB for {disk_days:.2f} days = {disk:.2f} USD; egress estimate (upper bound) {egress_gb:.1f} GB = {egress_usd:.2f} USD")
print(f"  spent since authorization (estimate from the audit log and list prices): {spent:.2f} USD")
end = datetime(2026, 12, 31, tzinfo=timezone.utc)
rest_disk = 100 * pd * max(0, (end - now).total_seconds() / 86400) / 30
rest = float(remain) * hourly[plan_type] + rest_disk + float(remain) * 0.5 * 2.2 * float(egress)
total = spent + rest
print(f"  remaining plan on {plan_type} ({remain} h, disk to 31 Dec, rehearsal egress): {rest:.2f} USD")
print(f"  projected total: {total:.2f} USD against the {float(budget):.0f} USD budget: {'within' if total <= float(budget) else 'OVER'}; "
      f"credit {float(credit):.2f} USD: {'covers it' if total <= float(credit) else 'DOES NOT cover it'}")
print(f"SPEND {spent:.2f} {total:.2f}")
PY
) || die "spend reconciliation failed"
  echo "$out" | grep -v '^SPEND' | tee -a "$SUM"
  local spent total; read -r _ spent total < <(grep '^SPEND' <<<"$out")
  put spent "$spent"
  note "  Billing console is authoritative and lags by up to a day: compare with Billing > Reports, project $PROJECT"
  python3 -c "import sys; sys.exit(0 if float('$total') <= $BUDGET_USD and float('$total') <= float('$(val credit)') else 1)"
}

# ---------------------------------------------------------------- 8. sizing (13/13 or nothing)
step_sizing() {
  local type name dir out dec
  type=$(val type); name=sizing
  if [ "$type" != n2-standard-8 ]; then                     # the escalated server: rehearsal checks repeated first
    name=sizing-$(vcpus_of "$type")
    if ! have "checks-$(vcpus_of "$type")"; then
      local v; v=$(verify_engine 2>&1) && { echo "$v" | tee -a "$SUM"; } || { echo "$v"; die "engine verification failed after resize"; }
      step_checks "checks-$(vcpus_of "$type")"
    fi
  fi
  say "8. 30-minute show-equivalent sizing run on $type (about 40 min with analysis); acceptance is 13/13"
  dir=/var/tmp/c66-$name
  if [ "$name" = sizing ] && on $ENGINE "test -f /var/tmp/c66-sizing-reanalysed/soak.json" 2>/dev/null; then
    dir=/var/tmp/c66-sizing-reanalysed; note "  using the reanalysis of the original n2-standard-8 sizing (original evidence unchanged)"
  else
    run_job $name soak 30 300
  fi
  out=$(soak_eval "$dir" sizing); echo "$out" | grep -v '^DECISION' | tee -a "$SUM"
  dec=$(grep '^DECISION=' <<<"$out" | cut -d= -f2)
  case "$dec" in
    OK) note "  sizing on $type: 13/13 accepted";;
    ESCALATE)
      [ "$type" = n2-standard-8 ] || die "sizing fails on $type as well: a material failure for Eron"
      step_spend "$ESCALATE_TO" || die "escalation to $ESCALATE_TO would exceed the \$$BUDGET_USD budget or the credit (projection above)"
      note "  CPU shortfall on n2-standard-8 and nothing else failing: escalating once to $ESCALATE_TO (Director-approved)"
      put type "$ESCALATE_TO"; step_resize "$ESCALATE_TO"
      step_sizing;;
    *) die "sizing on $type is not 13/13 and the failures are not a CPU shortfall alone (verdicts above)";;
  esac
}

step_soak_start() {
  say "9. Starting the 8-hour soak on $(val type) (job $SOAKJ, /var/tmp/c66-$SOAKJ)"
  case "$(job_state $SOAKJ)" in
    none) start_job $SOAKJ soak 480 1800 || die "could not start the soak"
          note "  8-hour soak started $(date -u +%FT%TZ) on $(val type); run 'rehearsal.sh finish' after $(date -u -d '+8 hours 40 minutes' +%FT%H:%MZ)";;
    running) note "  8-hour soak already running; run 'rehearsal.sh finish' when it has ended";;
    *) note "  8-hour soak already finished; run 'rehearsal.sh finish'";;
  esac
}

# ---------------------------------------------------------------- evidence: screened, private, preserved
# Credential screening: patterns only, never values. Text files of the given paths; exit 1 on any match.
SCREEN='screen() {
  local hits; hits=$(find "$@" -type f -size -50M -print0 2>/dev/null | xargs -0 -r grep -HIcP \
    "live_[0-9]{6,}_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\"private_key_id\"|AIza[0-9A-Za-z_-]{35}|ya29\\.[0-9A-Za-z_-]{20,}|\\bre_[A-Za-z0-9]{8,}_[A-Za-z0-9]{16,}|(passphrase|PASSPHRASE)=(?!soak-speaker-passphrase|<redacted>)[^&\\s]{6,}" \
    2>/dev/null | grep -v ":0$" || true)
  if [ -n "$hits" ]; then echo "  credential screening: MATCHES (file: count; values not shown)"; echo "$hits" | sed "s/^/    /"; return 1; fi
  echo "  credential screening: NO_MATCHES"
}'

evidence() {     # small results and logs to Cloud Shell; private on the server, redacted settings, screened
  say "Evidence bundle"
  local b d out; b="c66-evidence-$(date -u +%Y%m%dT%H%MZ)"
  out=$({ echo "$SCREEN"; cat; } <<'EOF' | onsh $ENGINE "B=$b"
umask 077; d=$(mktemp -d /var/tmp/c66-bundle.XXXXXX)
cd /var/tmp
find c66-checks* c66-sizing* c66-soak* -type f -size -50M 2>/dev/null > "$d/list" || true
# settings without secrets: values of secret-like keys, URL credentials and stream paths removed; comments dropped
awk '/^[[:space:]]*#/ || !/=/ {next} { i=index($0,"="); k=substr($0,1,i-1); v=substr($0,i+1); u=toupper(k)
  if (u ~ /(KEY|TOKEN|SECRET|PASS|PASSWORD|PASSPHRASE|CREDENTIAL|AUTH|PRIVATE)/) v="<redacted>"
  else { gsub(/:\/\/[^\/@]*@/, "://<redacted>@", v); if (v ~ /^rtmps?:\/\//) sub(/\/[^\/]*$/, "/<redacted>", v) }
  print k "=" v }' /etc/club66/engine.env > "$d/engine.env.redacted"
screen "$d/engine.env.redacted" $(cat "$d/list") || { rm -rf "$d"; exit 1; }
tar czf "$d/server.tgz" -T "$d/list"
chown -R "$SUDO_USER" "$d"; chmod 700 "$d"; chmod 600 "$d"/*
echo "BUNDLE $d"
EOF
) || { echo "$out" | tee -a "$SUM"; die "evidence bundle refused (credential screening or server error)"; }
  echo "$out" | grep -v '^BUNDLE' | tee -a "$SUM"
  d=$(grep '^BUNDLE' <<<"$out" | cut -d' ' -f2)
  (umask 077; mkdir -p "$LOGDIR/$b")
  gcloud compute scp --zone="$ZONE" --quiet "$ENGINE:$d/server.tgz" "$ENGINE:$d/engine.env.redacted" "$LOGDIR/$b/" \
    || die "could not copy the evidence bundle"
  on $ENGINE "sudo rm -rf $d"                        # the temporary bundle only; raw evidence is untouched
  (umask 077; tar czf "$HOME/$b.tgz" -C "$HOME" c66-rehearsal)
  note "  evidence bundle: $HOME/$b.tgz (private; settings redacted). Download: Cloud Shell menu -> Download -> $b.tgz"
}

archive() {      # <server dir>: screened, uploaded to the archive bucket, verified file by file from Cloud Shell
  local src="$1" base out obj listing
  base=$(basename "$src"); obj="gs://$ARCHIVE_BUCKET/rehearsal-evidence/$base"
  say "Off-server archive: $src -> $obj"
  out=$({ echo "$SCREEN"; cat; } <<'EOF' | onsh $ENGINE "SRC=$src OBJ=$obj"
[ -d "$SRC" ] || { echo "  $SRC does not exist on the engine server"; exit 1; }
screen "$SRC" || exit 1
cd "$SRC"; find . -type f -printf '%P\n' | sort | while read -r f; do echo "M $(md5sum "$f" | cut -c1-32) $(stat -c %s "$f") $f"; done
du -sh "$SRC" | sed 's/^/  size: /'
CLOUDSDK_STORAGE_PARALLEL_COMPOSITE_UPLOAD_ENABLED=False gcloud storage cp -r --no-clobber "$SRC" "$(dirname "$OBJ")/" >/dev/null
echo "  uploaded"
EOF
) || { echo "$out" | grep -v '^M ' | tee -a "$SUM"; die "archive of $src refused or failed (above; a 403 means the engine server's account cannot write to gs://$ARCHIVE_BUCKET)"; }
  echo "$out" | grep -v '^M ' | tee -a "$SUM"
  listing=$(gcloud storage objects list "$obj/**" --format=json) || die "cannot list $obj"
  python3 - "$obj" <(grep '^M ' <<<"$out") <(printf '%s' "$listing") <<'PY' | tee -a "$SUM" || die "off-server copy of $src does not match the server (above)"
import base64, json, sys
obj, manifest = sys.argv[1], open(sys.argv[2]).read().splitlines()
listing = json.load(open(sys.argv[3]))
have = {}
for o in listing:
    name = o.get("name") or o.get("storage_url", "")
    md5 = o.get("md5_hash") or o.get("md5Hash")
    have[name.split(obj.split("/", 3)[3] + "/", 1)[-1]] = (int(o.get("size", -1)), base64.b64decode(md5).hex() if md5 else None)
bad = []
for line in manifest:
    _, md5, size, path = line.split(" ", 3)
    if have.get(path) != (int(size), md5):
        bad.append(f"{path}: server {size} B {md5}, bucket {have.get(path)}")
print(f"  verified: {len(manifest) - len(bad)}/{len(manifest)} files match by size and MD5 at {obj}")
for b in bad[:10]:
    print("   MISMATCH " + b)
sys.exit(1 if bad or not manifest else 0)
PY
  on $ENGINE "sudo mkdir -p /var/tmp/c66-archived && echo '$obj $(date -u +%FT%TZ)' | sudo tee /var/tmp/c66-archived/$base >/dev/null"
  note "  $src preserved on the server; verified copy at $obj (deletion only by a separate, authorized step)"
}

reanalyse() {    # <original dir>: the corrected verifier on a copy; the original is never written to
  local src="${1:-/var/tmp/c66-sizing}" out
  say "Reanalysis of $src with tools $TOOLS (on a copy)"
  out=$({ echo "$TOOLS_SETUP"; echo "$BUSY"; cat; } <<'EOF' | onsh $ENGINE "TOOLS=$TOOLS SHA=$SHA SRC=$src"
[ -f "$SRC/soak.json" ] || { echo "  $SRC/soak.json not found"; exit 1; }
DST=/var/tmp/c66-sizing-reanalysed
before=$(cd "$SRC" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-64)
rm -rf "$DST"; cp -a "$SRC" "$DST"
cd /var/tmp/c66-tools && SOAK_WARMUP_S=300 /usr/bin/python3 platform/tools/soak_check.py "$DST" analyse > "$DST/reanalysis.log" 2>&1 || true
after=$(cd "$SRC" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-64)
[ "$before" = "$after" ] || { echo "  ORIGINAL EVIDENCE CHANGED during reanalysis"; exit 1; }
echo "  original $SRC unchanged (tree sha256 $before); reanalysis in $DST"
grep -E "^(PASS|FAIL|BLOCKED)" "$DST/soak-report.txt" | sed 's/^/  /' | cut -c1-200
EOF
) || { echo "$out" | tee -a "$SUM"; die "reanalysis failed"; }
  echo "$out" | tee -a "$SUM"
  out=$(soak_eval /var/tmp/c66-sizing-reanalysed sizing)
  note "  reanalysis decision: $(grep '^DECISION=' <<<"$out" | cut -d= -f2) ($(grep 'accepted criteria' <<<"$out" | xargs))"
}

step_finish() {
  case "$(job_state $SOAKJ)" in
    running) on $ENGINE "tail -1 /var/tmp/c66-$SOAKJ/soak.log" || true; echo "  the soak is still running; run 'finish' again later"; exit 0;;
    none) die "no soak has run on the engine server";;
  esac
  say "10. 8-hour soak verdicts ($SOAKJ)"
  local out d why
  why=$(on $ENGINE "cd /var/tmp/c66-$SOAKJ && { cat interrupted.txt 2>/dev/null; grep -m1 -E '^[A-Za-z]+Error:|No space left' soak.log 2>/dev/null; } | head -3" || true)
  if [ -n "$why" ]; then           # audit 38: an interrupted or crashed run has no valid verdicts
    note "  soak run INCOMPLETE: $(echo "$why" | tr '\n' ' ')"; out="DECISION=STOP"
  else
    out=$(soak_eval /var/tmp/c66-$SOAKJ soak); echo "$out" | grep -v '^DECISION' | tee -a "$SUM"
  fi
  evidence
  for d in $(on $ENGINE 'cd /var/tmp && ls -d c66-checks* c66-sizing* c66-soak* 2>/dev/null'); do
    on $ENGINE "! test -f /var/tmp/c66-archived/$d" 2>/dev/null && archive "/var/tmp/$d"
  done
  gcloud compute instances stop $ENGINE --zone="$ZONE" --quiet && note "  engine server parked (compute billing stopped; raw evidence kept on its disk)"
  step_spend || note "  WARNING: projected spend above the budget or credit (above)"
  grep -q '^DECISION=OK' <<<"$out" || die "8-hour soak NOT ACCEPTED (verdicts above)"
  note "  8-hour soak: 13/13 on $(val type) at $SHA"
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
  have checks    || step_checks checks
  have sizing    || { step_sizing;    put sizing ok; }
  step_soak_start
  note "  go complete: every gate passed"; paste_summary;;
new-candidate)
  # Re-run deploy, precursor checks and sizing for a new candidate (CANDIDATE=<full SHA>). Earlier results on the
  # server are kept under a suffix of the old revision (archived by finish); nothing is deleted.
  [ -n "${CANDIDATE:-}" ] || die "set CANDIDATE=<full commit ID> (and FADE_MS / SECOND_DEST as approved)"
  note "---- new-candidate $(date -u +%FT%TZ)  candidate $SHA  fade ${FADE_MS} ms  second destination ${SECOND_DEST:-none}"
  old=$(on $ENGINE 'sudo git -C /opt/club66 rev-parse --short HEAD' 2>/dev/null | tail -1)
  on $ENGINE "cd /var/tmp && for d in c66-checks-* c66-sizing-[0-9]*; do [ -d \"\$d\" ] && [[ \"\$d\" != *-at-* ]] && sudo mv -n \"\$d\" \"\$d-at-${old:-previous}\"; done; ls -d c66-checks* c66-sizing* 2>/dev/null" | sed 's/^/  kept: /'
  rm -f "$ST/settings" "$ST/deploy" "$ST"/checks-* "$ST/sizing"
  note "  next: CANDIDATE=$SHA FADE_MS=$FADE_MS SECOND_DEST=$SECOND_DEST bash platform/infra/gcp/rehearsal.sh go"
  paste_summary;;
finish)    note "---- finish $(date -u +%FT%TZ)"; step_finish; paste_summary;;
reanalyse) note "---- reanalyse $(date -u +%FT%TZ)  tools $TOOLS"; reanalyse "${2:-}"; paste_summary;;
archive)   [ -n "${2:-}" ] || die "usage: rehearsal.sh archive <directory on the engine server>"
           note "---- archive $(date -u +%FT%TZ)"; archive "$2"; paste_summary;;
spend)     note "---- spend $(date -u +%FT%TZ)"; step_spend "${2:-}" || note "  projected spend is OVER the budget or credit"; paste_summary;;
status) on $ENGINE 'systemctl list-units "c66-*" --all --no-legend; echo "engine service: $(systemctl is-active club66-engine)"; for d in /var/tmp/c66-*/; do echo "-- $d"; tail -2 $d/soak.log $d/exit-codes.txt 2>/dev/null; done; ls /var/tmp/c66-archived 2>/dev/null | sed "s/^/archived: /"';;
park)   on $ENGINE "$BUSY" && gcloud compute instances stop $ENGINE --zone="$ZONE" --quiet;;
freeze-updates)   # audit 38: on both servers; nothing is upgraded or restarted by this command
  note "---- freeze-updates $(date -u +%FT%TZ)"
  for vm in $ENGINE $SYNC; do freeze_updates $vm >/dev/null || die "could not freeze updates on $vm"; note "  $vm: $(frozen $vm)"; done
  paste_summary;;
thaw-updates)     # after the show only
  for vm in $ENGINE $SYNC; do thaw_updates $vm; echo "  $vm: $(frozen $vm)"; done;;
rollback) rollback; note "  rollback done; verify with 'status'"; paste_summary;;
*) sed -n '2,35p' "$0"; exit 2;;
esac
