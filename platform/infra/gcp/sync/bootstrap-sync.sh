#!/usr/bin/env bash
# One-shot setup of the CLUB66 Artist Sync portal (sync.club66.tv) on Google Cloud. Run in Cloud Shell:
#   bash <(curl -fsSL https://raw.githubusercontent.com/sur-crypto/club66-overlays/claude/club66-broadcast-platform-npwhhj/platform/infra/gcp/sync/bootstrap-sync.sh)
# Creates an always-free e2-micro server with a fixed address, sets up email (Resend) and DNS
# (Netlify), a private backup bucket, and installs the portal. Asks for staff emails, a Resend key
# with Full access and optionally a Netlify token (both hidden, used for setup only: the server gets
# its own send-only key). Safe to re-run: existing pieces are reused.
set -euo pipefail
BRANCH="${BRANCH:-claude/club66-broadcast-platform-npwhhj}"
REPO="https://github.com/sur-crypto/club66-overlays"
REGION=us-west1; ZONE=us-west1-b; VM=club66-sync
RAW="https://raw.githubusercontent.com/sur-crypto/club66-overlays/$BRANCH/platform/infra/gcp/sync"
say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
have() { "$@" >/dev/null 2>&1; }

PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
[[ "$PROJECT" == club66-* ]] || { echo "Run 'gcloud config set project <your club66 project>' first."; exit 1; }
echo "project: $PROJECT"
gcloud services enable compute.googleapis.com secretmanager.googleapis.com storage.googleapis.com

say "Staff"
read -rp "Staff emails who review signups (comma-separated): " STAFF
STAFF="$(printf '%s' "$STAFF" | tr -d '[:space:]')"
[ -n "$STAFF" ] || { echo "At least one staff email is needed."; exit 1; }

say "Network"
have gcloud compute addresses describe club66-sync-ip --region="$REGION" \
  || gcloud compute addresses create club66-sync-ip --region="$REGION"
have gcloud compute firewall-rules describe club66-sync-web \
  || gcloud compute firewall-rules create club66-sync-web --network=default --direction=INGRESS \
       --action=allow --rules=tcp:80,tcp:443 --target-tags=club66-sync --source-ranges=0.0.0.0/0
IP="$(gcloud compute addresses describe club66-sync-ip --region="$REGION" --format='value(address)')"

say "Email (Resend) and DNS (Netlify)"
HELPER="$(mktemp)"; curl -fsSL "$RAW/setup-mail-dns.py" -o "$HELPER"
python3 "$HELPER" --ip "$IP" ${RESEND_FORCE:+--force}
rm -f "$HELPER"
gcloud secrets describe resend-api-key >/dev/null 2>&1 || { echo "Email setup did not finish; run this again."; exit 1; }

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
# Engine link: one shared secret lets the engine fetch allowed artist codes and report what it receives.
have gcloud secrets describe club66-engine-link \
  || openssl rand -hex 32 | tr -d '\n' | gcloud secrets create club66-engine-link --replication-policy=automatic --data-file=- >/dev/null
gcloud secrets add-iam-policy-binding club66-engine-link --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor >/dev/null
ENGINE_SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
if have gcloud iam service-accounts describe "$ENGINE_SA"; then
  gcloud secrets add-iam-policy-binding club66-engine-link --member="serviceAccount:$ENGINE_SA" \
    --role=roles/secretmanager.secretAccessor >/dev/null
fi
# Confirmed live artists see the SRT passphrase in their green room, so the portal may read it.
have gcloud secrets describe club66-srt-passphrase && gcloud secrets add-iam-policy-binding club66-srt-passphrase \
  --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor >/dev/null
# Archived sets (engine's private archive bucket) can be published: the portal may read them.
have gcloud storage buckets describe "gs://${PROJECT}-archive" && gcloud storage buckets add-iam-policy-binding \
  "gs://${PROJECT}-archive" --member="serviceAccount:$SA" --role=roles/storage.objectViewer >/dev/null
ENGINE_HOST="$(gcloud compute addresses describe club66-engine-ip --region="$REGION" --format='value(address)' 2>/dev/null || true)"
# Artists' recordings and artwork: private, uploaded straight from their browsers (only from the portal's origin).
SUBS="${PROJECT}-sync-submissions"
have gcloud storage buckets describe "gs://$SUBS" || gcloud storage buckets create "gs://$SUBS" \
  --location="$REGION" --uniform-bucket-level-access --public-access-prevention
CORS="$(mktemp)"
cat > "$CORS" <<'JSON'
[{"origin": ["https://sync.club66.tv"], "method": ["PUT", "POST", "GET"],
  "responseHeader": ["Content-Type", "Content-Range", "Range", "x-goog-resumable"], "maxAgeSeconds": 3600}]
JSON
gcloud storage buckets update "gs://$SUBS" --cors-file="$CORS" >/dev/null; rm -f "$CORS"
gcloud storage buckets add-iam-policy-binding "gs://$SUBS" --member="serviceAccount:$SA" \
  --role=roles/storage.objectAdmin >/dev/null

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
# The server log (journal) holds visitors' IP addresses and the pages they asked for: keep 30 days, as the privacy
# notice says (privacy inventory, 20 Dec 2026). Sign-in secrets are already kept out of it by the portal.
sudo mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nMaxRetentionSec=30day\n' | sudo tee /etc/systemd/journald.conf.d/club66-retention.conf >/dev/null
sudo systemctl restart systemd-journald
sudo test -d /opt/club66/.git || sudo git clone -q --branch '$BRANCH' '$REPO' /opt/club66
sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh '$BRANCH' '$STAFF' '$BUCKET' '$SUBS' '$ENGINE_HOST'"

say "Done"
cat <<MSG
1. DNS and email: done above (or add the printed records by hand). HTTPS starts by itself a few
   minutes after sync.club66.tv points at $IP; Resend verifies club66.tv on its own once its
   records are live (Resend > Domains shows Verified).
2. Live artists: run the engine setup (or update) afterwards, so the engine picks up the portal link
   and artists connect with their own codes from their green room.
3. If you made a Netlify token for this, delete it: Netlify > User settings > Applications.
4. Artists' files land in the private bucket $SUBS. Staff open them from the staff page
   (Google sign-in with access to this project).
5. Test: open https://sync.club66.tv/join/2026-12-18 on your phone, sign up, confirm the email.
   Staff view: https://sync.club66.tv/staff (sign in with a staff email).
Server address: $IP
MSG
