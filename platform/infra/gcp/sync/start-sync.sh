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
cd /opt/club66/platform/sync
exec /usr/bin/python3 -m uvicorn --factory club66_sync.app:app_from_env \
  --host 127.0.0.1 --port 8080 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-server-header
