#!/usr/bin/env bash
# Start the Artist Sync portal with the Resend key from Secret Manager. Run by systemd.
set -euo pipefail
set +x
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../secrets.sh
source "$here/../secrets.sh"
RESEND_API_KEY="$(club66_secret resend-api-key || true)"
[ -n "$RESEND_API_KEY" ] || { echo "resend-api-key missing in Secret Manager" >&2; exit 1; }
export RESEND_API_KEY
# Engine link (per-artist codes, green room) and the SRT passphrase shown to confirmed live artists.
SYNC_LINK_TOKEN="$(club66_secret club66-engine-link || true)"
SYNC_SRT_PASSPHRASE="$(club66_secret club66-srt-passphrase || true)"
export SYNC_LINK_TOKEN SYNC_SRT_PASSPHRASE
# Mixcloud: automatic uploads when the account is connected (mixcloud-connect.sh); operator path otherwise.
SYNC_MIXCLOUD_TOKEN="$(club66_secret mixcloud-access-token 2>/dev/null || true)"
export SYNC_MIXCLOUD_TOKEN
# Sign in with Google: on only when both are in Secret Manager (an OAuth client in the station's Google Cloud project,
# redirect URI https://sync.club66.tv/auth/google/callback). Without them the portal offers email links only.
SYNC_GOOGLE_CLIENT_ID="$(club66_secret google-signin-client-id 2>/dev/null || true)"
SYNC_GOOGLE_CLIENT_SECRET="$(club66_secret google-signin-client-secret 2>/dev/null || true)"
export SYNC_GOOGLE_CLIENT_ID SYNC_GOOGLE_CLIENT_SECRET
cd /opt/club66/platform/sync
exec /usr/bin/python3 -m uvicorn --factory club66_sync.app:app_from_env \
  --host 127.0.0.1 --port 8080 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-server-header
