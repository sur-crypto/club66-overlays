#!/usr/bin/env bash
# One-shot setup of the CLUB66 Artist Sync portal (sync.club66.tv) on Google Cloud. Run in Cloud Shell:
#   bash <(curl -fsSL https://raw.githubusercontent.com/sur-crypto/club66-overlays/claude/club66-broadcast-platform-npwhhj/platform/infra/gcp/sync/bootstrap-sync.sh)
# Creates an always-free e2-micro server with a fixed address, the Resend key in Secret Manager,
# a private backup bucket, and installs the portal. Asks for the Resend key (hidden) and staff emails.
# Safe to re-run: existing pieces are reused.
set -euo pipefail
BRANCH="${BRANCH:-claude/club66-broadcast-platform-npwhhj}"
REPO="https://github.com/sur-crypto/club66-overlays"
REGION=us-west1; ZONE=us-west1-b; VM=club66-sync
say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
have() { "$@" >/dev/null 2>&1; }

PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
[[ "$PROJECT" == club66-* ]] || { echo "Run 'gcloud config set project <your club66 project>' first."; exit 1; }
echo "project: $PROJECT"
gcloud services enable compute.googleapis.com secretmanager.googleapis.com storage.googleapis.com

say "Resend API key"
if ! have gcloud secrets describe resend-api-key; then
  echo "Resend: resend.com > API Keys > Create (Sending access). It starts with re_"
  for attempt in 1 2 3; do
    read -rsp "Paste the Resend API key ONCE, then Enter (nothing will show): " K; echo
    K="$(printf '%s' "$K" | tr -d '[:space:]')"
    [[ "$K" =~ ^re_[A-Za-z0-9_]{10,}$ ]] && break
    echo "That doesn't look like a Resend key (re_...). Try again."; K=""
  done
  [ -n "$K" ] || { echo "No key entered."; exit 1; }
  printf '%s' "$K" | gcloud secrets create resend-api-key --replication-policy=automatic --data-file=- >/dev/null
  unset K
fi
echo "resend-api-key: present"

say "Staff"
read -rp "Staff emails who review signups (comma-separated): " STAFF
STAFF="$(printf '%s' "$STAFF" | tr -d '[:space:]')"
[ -n "$STAFF" ] || { echo "At least one staff email is needed."; exit 1; }

say "Server identity and backups"
SA="club66-sync@${PROJECT}.iam.gserviceaccount.com"
have gcloud iam service-accounts describe "$SA" || gcloud iam service-accounts create club66-sync --display-name="CLUB66 Artist Sync"
for i in 1 2 3 4 5; do have gcloud iam service-accounts describe "$SA" && break; sleep 3; done
gcloud secrets add-iam-policy-binding resend-api-key --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor >/dev/null
BUCKET="${PROJECT}-sync-backups"
have gcloud storage buckets describe "gs://$BUCKET" || gcloud storage buckets create "gs://$BUCKET" \
  --location="$REGION" --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$SA" \
  --role=roles/storage.objectCreator >/dev/null

say "Network"
have gcloud compute addresses describe club66-sync-ip --region="$REGION" \
  || gcloud compute addresses create club66-sync-ip --region="$REGION"
have gcloud compute firewall-rules describe club66-sync-web \
  || gcloud compute firewall-rules create club66-sync-web --network=default --direction=INGRESS \
       --action=allow --rules=tcp:80,tcp:443 --target-tags=club66-sync --source-ranges=0.0.0.0/0
IP="$(gcloud compute addresses describe club66-sync-ip --region="$REGION" --format='value(address)')"

say "Server (e2-micro, always-free tier)"
if ! have gcloud compute instances describe "$VM" --zone="$ZONE"; then
  gcloud compute instances create "$VM" --zone="$ZONE" --machine-type=e2-micro \
    --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
    --boot-disk-size=30GB --boot-disk-type=pd-standard \
    --address=club66-sync-ip --tags=club66-sync \
    --service-account="$SA" --scopes=cloud-platform
fi
remote() { gcloud compute ssh "$VM" --zone="$ZONE" --quiet --command="$1"; }
echo "waiting for SSH..."
for i in $(seq 1 30); do remote true >/dev/null 2>&1 && break; sleep 10; done

say "Install portal"
remote "set -e
sudo apt-get update -qq && sudo apt-get install -y -qq git >/dev/null
sudo test -d /opt/club66/.git || sudo git clone -q --branch '$BRANCH' '$REPO' /opt/club66
sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh '$BRANCH' '$STAFF' '$BUCKET'"

say "Done"
cat <<MSG
1. DNS: wherever club66.tv's DNS is managed (Netlify > Domains > club66.tv > DNS, or your registrar),
   add:   Type A   Name sync   Value $IP
   HTTPS starts by itself a few minutes after that record is live.
2. Email: in Resend, Domains > Add domain > club66.tv, then add the DNS records it shows
   (they let Resend send as sync@club66.tv). Until the domain is verified, Resend only
   delivers to your own Resend account address.
3. Test: open https://sync.club66.tv/join/2026-12-18 on your phone, sign up, confirm the email.
   Staff view: https://sync.club66.tv/staff (sign in with a staff email).
Server address: $IP
MSG
