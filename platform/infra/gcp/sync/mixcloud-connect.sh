#!/usr/bin/env bash
# Connect the CLUB66 Mixcloud account to the portal for automatic uploads (brief 08A). Run in Cloud Shell:
#   bash <(curl -fsSL https://raw.githubusercontent.com/sur-crypto/club66-overlays/claude/club66-broadcast-platform-npwhhj/platform/infra/gcp/sync/mixcloud-connect.sh)
# Before: on mixcloud.com, signed in as the CLUB66 account, Settings > Developers (mixcloud.com/developers) >
# Create new application, with Redirect URI  https://sync.club66.tv/
# The client secret and the one-time code are typed at hidden prompts; the resulting access token goes
# straight into Secret Manager (mixcloud-access-token) and is never shown. Without it, publishing still
# works through the operator path.
set -euo pipefail
set +x
REDIRECT="https://sync.club66.tv/"
VM=club66-sync; ZONE=us-west1-b
PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
[[ "$PROJECT" == club66-* ]] || { echo "Run 'gcloud config set project <your club66 project>' first."; exit 1; }

read -rp "Mixcloud account name (as in mixcloud.com/<name>/): " ACCOUNT
read -rp "Client ID: " CID
read -rsp "Client secret (hidden): " CSECRET; echo
enc() { python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$1"; }
echo
echo "Open this link, approve access, then copy the 'code' value from the address bar you land on:"
echo "  https://www.mixcloud.com/oauth/authorize?client_id=$(enc "$CID")&redirect_uri=$(enc "$REDIRECT")"
read -rsp "Code (hidden): " CODE; echo
TOKEN="$(CID="$CID" CSECRET="$CSECRET" CODE="$CODE" REDIRECT="$REDIRECT" python3 - <<'PY'
import json, os, urllib.parse, urllib.request
q = urllib.parse.urlencode({"client_id": os.environ["CID"], "redirect_uri": os.environ["REDIRECT"],
                            "client_secret": os.environ["CSECRET"], "code": os.environ["CODE"]})
try:
    with urllib.request.urlopen("https://www.mixcloud.com/oauth/access_token?" + q, timeout=20) as r:
        print(json.loads(r.read()).get("access_token", ""))
except Exception as e:
    print("")
PY
)"
unset CSECRET CODE
[ -n "$TOKEN" ] || { echo "Mixcloud did not give a token (the code works once and expires quickly). Run this again."; exit 1; }
if gcloud secrets describe mixcloud-access-token >/dev/null 2>&1; then
  printf '%s' "$TOKEN" | gcloud secrets versions add mixcloud-access-token --data-file=- >/dev/null
else
  printf '%s' "$TOKEN" | gcloud secrets create mixcloud-access-token --replication-policy=automatic --data-file=- >/dev/null
fi
unset TOKEN
SA="club66-sync@${PROJECT}.iam.gserviceaccount.com"
gcloud secrets add-iam-policy-binding mixcloud-access-token --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor >/dev/null
gcloud compute ssh "$VM" --zone="$ZONE" --quiet --command="sudo sed -i 's|^SYNC_MIXCLOUD_ACCOUNT=.*|SYNC_MIXCLOUD_ACCOUNT=$ACCOUNT|' /etc/club66/sync.env \
  && (grep -q '^SYNC_MIXCLOUD_ACCOUNT=' /etc/club66/sync.env || echo 'SYNC_MIXCLOUD_ACCOUNT=$ACCOUNT' | sudo tee -a /etc/club66/sync.env >/dev/null) \
  && sudo systemctl restart club66-sync"
echo "Mixcloud connected: automatic uploads are on for mixcloud.com/$ACCOUNT. If the account has Pro,"
echo "add SYNC_MIXCLOUD_PRO=1 to /etc/club66/sync.env on the portal server for Mixcloud's own scheduling."
