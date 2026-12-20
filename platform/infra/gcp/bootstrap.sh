#!/usr/bin/env bash
# One-shot setup of the CLUB66 engine on Google Cloud. Run in Cloud Shell:
#   bash <(curl -fsSL https://raw.githubusercontent.com/sur-crypto/club66-overlays/claude/club66-broadcast-platform-npwhhj/platform/infra/gcp/bootstrap.sh)
#
# Does docs/gcp-setup.md steps 2-9: project, billing link, APIs, secrets, service account,
# address, firewall, server, engine install, Gate I check on the server, and a Twitch
# BANDWIDTH TEST (not public). Safe to re-run: existing pieces are reused.
# The only thing it asks for is the Twitch stream key, at a hidden prompt.
set -euo pipefail

BRANCH="${BRANCH:-claude/club66-broadcast-platform-npwhhj}"
REPO="https://github.com/sur-crypto/club66-overlays"
REGION="${REGION:-us-west1}"
ZONE="${ZONE:-us-west1-b}"
MACHINE="${MACHINE:-e2-standard-4}"
VM=club66-engine
REPORT="$HOME/club66-setup-report.txt"

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
have() { "$@" >/dev/null 2>&1; }

# ---------------------------------------------------------------- project
say "Project"
PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
if [ -z "$PROJECT" ] || ! have gcloud projects describe "$PROJECT" || [[ "$PROJECT" != club66-* ]]; then
  PROJECT="club66-broadcast-$RANDOM"
  gcloud projects create "$PROJECT" --name="CLUB66 Broadcast"
fi
gcloud config set project "$PROJECT" >/dev/null
echo "project: $PROJECT"

if [ "$(gcloud billing projects describe "$PROJECT" --format='value(billingEnabled)')" != "True" ]; then
  BILLING="$(gcloud billing accounts list --filter=open=true --format='value(name.basename())' --limit=1)"
  [ -n "$BILLING" ] || { echo "No open billing account. Start the free trial at https://cloud.google.com/free first."; exit 1; }
  gcloud billing projects link "$PROJECT" --billing-account="$BILLING" >/dev/null
fi
gcloud services enable compute.googleapis.com secretmanager.googleapis.com

# ---------------------------------------------------------------- secrets
say "Secrets"
# A Twitch key is one "live_..." token: no spaces, no line breaks, no repeats.
key_ok() { python3 -c 'import re,sys; k=sys.stdin.read(); sys.exit(0 if re.fullmatch(r"live_[A-Za-z0-9_]{10,120}", k) and k.count("live_") == 1 else 1)'; }
stored_key_ok() { have gcloud secrets describe twitch-stream-key \
  && gcloud secrets versions access latest --secret=twitch-stream-key 2>/dev/null | key_ok; }
if ! stored_key_ok; then
  have gcloud secrets describe twitch-stream-key && echo "The stored Twitch key is malformed (pasted more than once?). Enter it again."
  echo "Twitch: Creator Dashboard > Settings > Stream > Primary Stream key > Copy"
  for attempt in 1 2 3; do
    read -rsp "Paste the Twitch stream key ONCE, then press Enter (nothing will show): " K; echo
    K="$(printf '%s' "$K" | tr -d '[:space:]')"
    if printf '%s' "$K" | key_ok; then break; fi
    echo "That doesn't look like one Twitch key (expected a single live_... value). Try again."
    K=""
  done
  [ -n "$K" ] || { unset K; echo "No valid key entered."; exit 1; }
  if have gcloud secrets describe twitch-stream-key; then
    printf '%s' "$K" | gcloud secrets versions add twitch-stream-key --data-file=- >/dev/null
  else
    printf '%s' "$K" | gcloud secrets create twitch-stream-key --replication-policy=automatic --data-file=- >/dev/null
  fi
  unset K
  echo "Twitch key stored."
fi
have gcloud secrets describe club66-operator-token || openssl rand -hex 24 | tr -d '\n' \
  | gcloud secrets create club66-operator-token --replication-policy=automatic --data-file=- >/dev/null
have gcloud secrets describe club66-srt-passphrase || openssl rand -hex 12 | tr -d '\n' \
  | gcloud secrets create club66-srt-passphrase --replication-policy=automatic --data-file=- >/dev/null
echo "twitch-stream-key, club66-operator-token, club66-srt-passphrase: present"

# ---------------------------------------------------------------- identity
say "Server identity"
SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
have gcloud iam service-accounts describe "$SA" \
  || gcloud iam service-accounts create club66-engine --display-name="CLUB66 engine"
for i in 1 2 3 4 5; do have gcloud iam service-accounts describe "$SA" && break; sleep 3; done
for s in twitch-stream-key club66-operator-token club66-srt-passphrase; do
  gcloud secrets add-iam-policy-binding "$s" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
done
echo "$SA can read the three secrets"
# The Artist Sync portal's link secret, if the portal is set up (per-artist codes, green room).
if have gcloud secrets describe club66-engine-link; then
  gcloud secrets add-iam-policy-binding club66-engine-link --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null && echo "$SA can read the portal link secret"
fi

# Private bucket for the broadcast archive (recordings move here after each show: c66 archive-upload).
ARCHIVE_BUCKET="${PROJECT}-archive"
have gcloud storage buckets describe "gs://$ARCHIVE_BUCKET" || gcloud storage buckets create "gs://$ARCHIVE_BUCKET" \
  --location="$REGION" --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets add-iam-policy-binding "gs://$ARCHIVE_BUCKET" --member="serviceAccount:$SA" \
  --role=roles/storage.objectAdmin >/dev/null && echo "archive bucket: gs://$ARCHIVE_BUCKET (private)"
# The whole-broadcast recording holds sets of artists who did not allow keeping theirs. With ARCHIVE_PROGRAMME_DAYS
# set (the Director's decision, recommended 30), the bucket deletes those programme recordings that many days after
# upload; cut sets of artists who allowed it are not touched. Unset, nothing changes (privacy inventory, 20 Dec 2026).
if [ -n "${ARCHIVE_PROGRAMME_DAYS:-}" ]; then
  case "$ARCHIVE_PROGRAMME_DAYS" in ''|*[!0-9]*) echo "ARCHIVE_PROGRAMME_DAYS must be a number of days" >&2; exit 1 ;; esac
  printf '{"rule":[{"action":{"type":"Delete"},"condition":{"age":%s,"matchesPrefix":["programme-"],"matchesSuffix":[".flv",".segments.jsonl"]}}]}\n' \
    "$ARCHIVE_PROGRAMME_DAYS" > /tmp/c66-archive-lifecycle.json
  gcloud storage buckets update "gs://$ARCHIVE_BUCKET" --lifecycle-file=/tmp/c66-archive-lifecycle.json >/dev/null \
    && echo "archive bucket: whole-broadcast recordings deleted after $ARCHIVE_PROGRAMME_DAYS days"
fi

# ---------------------------------------------------------------- network
say "Network"
have gcloud compute addresses describe club66-engine-ip --region="$REGION" \
  || gcloud compute addresses create club66-engine-ip --region="$REGION"
# Artist inputs A/B on 9001-9002, picture-only guest VJ inputs on 9003-9004.
if have gcloud compute firewall-rules describe club66-srt-ingest; then
  gcloud compute firewall-rules update club66-srt-ingest --rules=udp:9001-9004 >/dev/null
else
  gcloud compute firewall-rules create club66-srt-ingest --network=default --direction=INGRESS \
       --action=allow --rules=udp:9001-9004 --target-tags=club66-engine --source-ranges=0.0.0.0/0
fi
IP="$(gcloud compute addresses describe club66-engine-ip --region="$REGION" --format='value(address)')"
echo "public address: $IP"

# ---------------------------------------------------------------- server
say "Server"
if ! have gcloud compute instances describe "$VM" --zone="$ZONE"; then
  gcloud compute instances create "$VM" --zone="$ZONE" --machine-type="$MACHINE" \
    --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
    --boot-disk-size=30GB --boot-disk-type=pd-balanced \
    --address=club66-engine-ip --tags=club66-engine \
    --service-account="$SA" --scopes=cloud-platform
fi
[ "$(gcloud compute instances describe "$VM" --zone="$ZONE" --format='value(status)')" = RUNNING ] \
  || gcloud compute instances start "$VM" --zone="$ZONE"

remote() { gcloud compute ssh "$VM" --zone="$ZONE" --quiet --command="$1"; }
echo "waiting for SSH..."
for i in $(seq 1 30); do remote true >/dev/null 2>&1 && break; sleep 10; done

# ---------------------------------------------------------------- install
say "Install engine"
remote "set -e
sudo apt-get update -qq && sudo apt-get install -y -qq git >/dev/null
sudo test -d /opt/club66/.git || sudo git clone -q --branch '$BRANCH' '$REPO' /opt/club66
sudo bash /opt/club66/platform/infra/gcp/install.sh '$BRANCH'"

# ---------------------------------------------------------------- prove + start
say "Gate I check on the server (about 1 minute)"
remote "sudo systemctl stop club66-engine 2>/dev/null || true
python3 /opt/club66/platform/engine/tools/gate1_check.py /tmp/gate1 2>&1 | sed -n '/^OUTPUT/,\$p'" | tee /tmp/club66-gate1.txt || true

say "Start engine: Twitch BANDWIDTH TEST (not public)"
remote "sudo systemctl enable --now club66-engine >/dev/null 2>&1
for i in \$(seq 1 30); do curl -sf http://127.0.0.1:8700/state >/dev/null && break; sleep 2; done
if curl -sf http://127.0.0.1:8700/state >/dev/null; then
  journalctl -u club66-engine -n 12 --no-pager -o cat
  c66 take station:loop || true
  sleep 20
  c66 state
else
  echo 'ENGINE NOT RESPONDING. Service status and log:'
  systemctl status club66-engine --no-pager | head -6
  journalctl -u club66-engine -n 40 --no-pager -o cat
fi" 2>&1 | sed -E 's/live_[A-Za-z0-9_]+/live_[REDACTED]/g' | tee /tmp/club66-start.txt || true

# ---------------------------------------------------------------- Cloud Shell shortcuts
say "Cloud Shell shortcuts (c66, c66-log, c66-console)"
if ! grep -q "CLUB66 engine shortcuts" ~/.bashrc 2>/dev/null; then
  cat >> ~/.bashrc <<'C66RC'
# CLUB66 engine shortcuts
c66()         { gcloud compute ssh club66-engine --zone=us-west1-b --quiet --command="c66 $*"; }
c66-log()     { gcloud compute ssh club66-engine --zone=us-west1-b --quiet --command="journalctl -u club66-engine -n ${1:-40} --no-pager -o cat" | sed -E 's/live_[A-Za-z0-9_]+/live_[REDACTED]/g'; }
c66-ssh()     { gcloud compute ssh club66-engine --zone=us-west1-b; }
c66-console() {
  pkill -f "8080:localhost:8700" 2>/dev/null
  gcloud compute ssh club66-engine --zone=us-west1-b --quiet -- -f -N -o ExitOnForwardFailure=yes -L 8080:localhost:8700 \
    && echo "Master Control: $(cloudshell get-web-preview-url -p 8080 2>/dev/null || echo 'Web Preview button > Preview on port 8080')"
}
C66RC
  echo "added to ~/.bashrc"
fi
# Older setups have the shortcuts but not the console: add just that function.
if ! grep -q "^c66-console()" ~/.bashrc 2>/dev/null; then
  cat >> ~/.bashrc <<'C66RC'
c66-console() {
  pkill -f "8080:localhost:8700" 2>/dev/null
  gcloud compute ssh club66-engine --zone=us-west1-b --quiet -- -f -N -o ExitOnForwardFailure=yes -L 8080:localhost:8700 \
    && echo "Master Control: $(cloudshell get-web-preview-url -p 8080 2>/dev/null || echo 'Web Preview button > Preview on port 8080')"
}
C66RC
  echo "added c66-console to ~/.bashrc"
fi

# ---------------------------------------------------------------- report (no secrets)
{
  echo "CLUB66 setup report $(date -u +%FT%TZ)"
  echo "project=$PROJECT zone=$ZONE machine=$MACHINE address=$IP branch=$BRANCH"
  echo "commit=$(remote 'sudo git -C /opt/club66 rev-parse --short HEAD' 2>/dev/null)"
  echo "--- gate1"; cat /tmp/club66-gate1.txt
  echo "--- engine"; cat /tmp/club66-start.txt
} > "$REPORT"

say "Done"
cat <<EOF
Next:
  1. Open https://inspector.twitch.tv (sign in as the CLUB66 channel) and check the newest session:
     ~4.6 Mbps, 1920x1080 30 fps, steady graph. It is a bandwidth test: nobody can watch it.
  2. Open Master Control:   source ~/.bashrc && c66-console   (then open the link it prints)
  3. Paste the report back to Claude:   cat $REPORT
  4. Stop the server when you're done for the day (about \$3/day while running):
     gcloud compute instances stop $VM --zone=$ZONE
EOF
