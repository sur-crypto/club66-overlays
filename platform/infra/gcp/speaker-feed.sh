#!/usr/bin/env bash
# Set up the speaker feed (F-13): a private high-fidelity programme audio stream for CLUB66's own speakers.
# Cloud Shell:
#   bash platform/infra/gcp/speaker-feed.sh <public IPv4>   open the feed's port to the speakers' address only
#   bash platform/infra/gcp/speaker-feed.sh open            open it to any address, passphrase-only (show hours;
#                                                           used when the room's address is not known)
#   bash platform/infra/gcp/speaker-feed.sh close           close the port again (the rule is kept, disabled)
# Creates a random passphrase in Secret Manager (club66-speaker-passphrase) if there is none, lets the engine server
# read it, and opens the feed's port (UDP 9010). The stream is AES-128 encrypted with the passphrase in every mode.
# The artists' SRT inputs (UDP 9001-9004) are open the same way. Then set SPEAKER_FEED_PORT=9010 in
# /etc/club66/engine.env on the server and restart the engine. The passphrase is shown once here for setting up the receiver: keep it out of chat,
# email and documents; read it again any time with
#   gcloud secrets versions access latest --secret=club66-speaker-passphrase
set -euo pipefail
set +x
ARG="${1:-}"
PORT=9010
have() { "$@" >/dev/null 2>&1; }
if [ "$ARG" = close ]; then
  have gcloud compute firewall-rules describe club66-speaker-feed || { echo "no speaker feed rule: nothing to close"; exit 0; }
  gcloud compute firewall-rules update club66-speaker-feed --disabled >/dev/null
  echo "Speaker feed port $PORT closed (rule club66-speaker-feed disabled)."; exit 0
elif [ "$ARG" = open ]; then
  SRC=0.0.0.0/0
elif [[ "$ARG" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
  SRC="$ARG/32"
else
  echo "usage: speaker-feed.sh <public IPv4> | open | close" >&2; exit 2
fi
PROJECT="$(gcloud config get-value project 2>/dev/null)"
SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
if ! have gcloud secrets describe club66-speaker-passphrase; then
  openssl rand -base64 24 | tr -d '\n/+=' | head -c 32 | gcloud secrets create club66-speaker-passphrase --replication-policy=automatic --data-file=- >/dev/null
  echo "Created passphrase secret club66-speaker-passphrase."
fi
gcloud secrets add-iam-policy-binding club66-speaker-passphrase --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor >/dev/null
if have gcloud compute firewall-rules describe club66-speaker-feed; then
  gcloud compute firewall-rules update club66-speaker-feed --rules=udp:$PORT --source-ranges="$SRC" --no-disabled >/dev/null
else
  gcloud compute firewall-rules create club66-speaker-feed --network=default --direction=INGRESS --action=allow \
    --rules=udp:$PORT --target-tags=club66-engine --source-ranges="$SRC" >/dev/null
fi
IP="$(gcloud compute addresses describe club66-engine-ip --region=us-west1 --format='value(address)')"
if [ "$SRC" = 0.0.0.0/0 ]; then
  echo "Speaker feed port $PORT is open to any address; only the passphrase admits a listener. Close it after the show:"
  echo "  bash platform/infra/gcp/speaker-feed.sh close"
else
  echo "Speaker feed port $PORT is open to ${SRC%/32} only."
fi
echo
echo "Receiver at the speakers (VLC: Media > Open Network Stream; or ffplay):"
echo "  srt://$IP:$PORT?mode=caller&passphrase=<passphrase>&pbkeylen=16&latency=200000"
echo "Passphrase (shown once; do not paste into chat or email):"
gcloud secrets versions access latest --secret=club66-speaker-passphrase; echo
echo "On the server: set SPEAKER_FEED_PORT=$PORT in /etc/club66/engine.env, then restart the engine."
