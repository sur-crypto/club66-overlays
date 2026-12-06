#!/usr/bin/env bash
# Store a second destination's stream address in Secret Manager and let the engine server read it. Cloud Shell:
#   bash platform/infra/gcp/add-destination.sh mixcloud      (or youtube)
# Asks for the address at a hidden prompt; nothing is printed, logged or kept in shell history. Then set
# SECOND_DESTINATION=mixcloud in /etc/club66/engine.env on the server and restart the engine.
set -euo pipefail
set +x
name="${1:-}"
case "$name" in
  mixcloud) hint="Mixcloud: Live > Stream settings: Server URL and Stream key";;
  youtube)  hint="YouTube Studio > Go live > Stream: Stream URL and Stream key";;
  *) echo "usage: add-destination.sh mixcloud|youtube" >&2; exit 2;;
esac
secret="${name}-stream-url"
have() { "$@" >/dev/null 2>&1; }
PROJECT="$(gcloud config get-value project 2>/dev/null)"
SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
echo "$hint"
read -rsp "Server URL (rtmp:// or rtmps://, nothing will show): " U; echo
read -rsp "Stream key (nothing will show): " K; echo
U="$(printf '%s' "$U" | tr -d '[:space:]')"; K="$(printf '%s' "$K" | tr -d '[:space:]')"
case "$U" in rtmp://*|rtmps://*) ;; *) unset U K; echo "The server URL must start with rtmp:// or rtmps://" >&2; exit 1;; esac
[ -n "$K" ] || { unset U K; echo "No stream key entered." >&2; exit 1; }
if have gcloud secrets describe "$secret"; then
  printf '%s/%s' "${U%/}" "$K" | gcloud secrets versions add "$secret" --data-file=- >/dev/null
else
  printf '%s/%s' "${U%/}" "$K" | gcloud secrets create "$secret" --replication-policy=automatic --data-file=- >/dev/null
fi
unset U K
gcloud secrets add-iam-policy-binding "$secret" --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor >/dev/null
echo "Stored as $secret; the engine server can read it."
echo "On the server: set SECOND_DESTINATION=$name in /etc/club66/engine.env, then: sudo systemctl restart club66-engine"
