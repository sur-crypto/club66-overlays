#!/usr/bin/env bash
# Set up the VJ music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1) on the engine server. Run in Cloud Shell:
#   bash platform/infra/gcp/vj-monitor.sh <monitor host> <portal host>      e.g. monitor.club66.tv sync.club66.tv
# Before: a DNS A record for <monitor host> pointing at the engine's address (club66-engine-ip).
# It: makes a publish secret in Secret Manager (club66-vj-monitor-secret) if there is none; installs MediaMTX v1.15.6
# (checksum-verified) and Caddy on the engine server as services; opens TCP 443 and UDP 8189 to the engine; prints the
# two settings to add, then nothing restarts by itself:
#   engine  /etc/club66/engine.env : CLUB66_VJ_MONITOR_URL=srt://127.0.0.1:8890 and CLUB66_VJ_MONITOR_SECRET=<secret>
#                                    (MediaMTX's API stays on 127.0.0.1:9997, the engine's default, to close sessions)
#   portal  /etc/club66/sync.env   : SYNC_VJ_MONITOR_URL=https://<monitor host> and SYNC_VJ_MONITOR_SECRET=<secret>
# The secret is never printed: the settings read it from Secret Manager on each server.
set -euo pipefail
set +x
MON="${1:-}"; PORTAL="${2:-}"
[[ "$MON" =~ ^[a-z0-9.-]+$ && "$PORTAL" =~ ^[a-z0-9.-]+$ ]] || { echo "usage: vj-monitor.sh <monitor host> <portal host>" >&2; exit 2; }
VER=v1.15.6; SHA=3993d26c45b65cf337d5baf400e0e68e2f14689bcd31333ad34fa549f47ea55e
PROJECT="$(gcloud config get-value project 2>/dev/null)"
SA="club66-engine@${PROJECT}.iam.gserviceaccount.com"
have() { "$@" >/dev/null 2>&1; }
if ! have gcloud secrets describe club66-vj-monitor-secret; then
  openssl rand -base64 36 | tr -d '\n/+=' | head -c 40 | gcloud secrets create club66-vj-monitor-secret --replication-policy=automatic --data-file=- >/dev/null
  echo "Created secret club66-vj-monitor-secret."
fi
gcloud secrets add-iam-policy-binding club66-vj-monitor-secret --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor >/dev/null
IP="$(gcloud compute addresses describe club66-engine-ip --region=us-west1 --format='value(address)')"
for rule in "club66-vj-monitor-https tcp:443" "club66-vj-monitor-media udp:8189"; do
  set -- $rule
  if have gcloud compute firewall-rules describe "$1"; then gcloud compute firewall-rules update "$1" --rules="$2" --no-disabled >/dev/null
  else gcloud compute firewall-rules create "$1" --network=default --direction=INGRESS --action=allow --rules="$2" \
         --target-tags=club66-engine --source-ranges=0.0.0.0/0 >/dev/null; fi
done
sed -e "s/PORTAL_HOST/$PORTAL/g" -e "s/ENGINE_IP/$IP/g" "$(dirname "$0")/vjmon/mediamtx.yml" > /tmp/club66-mediamtx.yml
gcloud compute scp /tmp/club66-mediamtx.yml club66-engine:/tmp/club66-mediamtx.yml --zone=us-west1-b >/dev/null
gcloud compute ssh club66-engine --zone=us-west1-b --command="set -euo pipefail
  cd /tmp && curl -fsSL -o mtx.tgz https://github.com/bluenviron/mediamtx/releases/download/$VER/mediamtx_${VER}_linux_amd64.tar.gz
  echo '$SHA  mtx.tgz' | sha256sum -c - && sudo mkdir -p /opt/mediamtx && sudo tar -xzf mtx.tgz -C /opt/mediamtx mediamtx
  sudo install -m 0644 /tmp/club66-mediamtx.yml /etc/club66/mediamtx.yml
  printf '[Unit]\nDescription=MediaMTX (CLUB66 VJ music monitor)\nAfter=network-online.target\n[Service]\nExecStart=/opt/mediamtx/mediamtx /etc/club66/mediamtx.yml\nRestart=always\nDynamicUser=yes\n[Install]\nWantedBy=multi-user.target\n' | sudo tee /etc/systemd/system/club66-mediamtx.service >/dev/null
  command -v caddy >/dev/null || (sudo apt-get update -qq && sudo apt-get install -y -qq caddy)
  printf '%s {\n  reverse_proxy 127.0.0.1:8889\n}\n' '$MON' | sudo tee /etc/caddy/Caddyfile >/dev/null
  sudo systemctl daemon-reload && sudo systemctl enable --now club66-mediamtx caddy && sudo systemctl reload caddy"
echo "MediaMTX and Caddy are running on the engine server for https://$MON (media on UDP 8189)."
echo "Add, then restart each service when no show is on:"
echo "  engine /etc/club66/engine.env: CLUB66_VJ_MONITOR_URL=srt://127.0.0.1:8890  CLUB66_VJ_MONITOR_SECRET from club66-vj-monitor-secret"
echo "  portal /etc/club66/sync.env:   SYNC_VJ_MONITOR_URL=https://$MON  SYNC_VJ_MONITOR_SECRET from club66-vj-monitor-secret"
