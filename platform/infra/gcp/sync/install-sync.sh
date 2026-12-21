#!/usr/bin/env bash
# Install or update the Artist Sync portal on an Ubuntu 24.04 VM. Run with sudo. Safe to re-run.
#   sudo bash /opt/club66/platform/infra/gcp/sync/install-sync.sh [branch] [staff emails] [backup bucket]
set -euo pipefail
BRANCH="${1:-claude/club66-broadcast-platform-npwhhj}"
STAFF="${2:-}"
BUCKET="${3:-}"
SUBS="${4:-}"
ENGINE_HOST="${5:-}"
REPO="https://github.com/sur-crypto/club66-overlays"
export DEBIAN_FRONTEND=noninteractive

# 1. Latest code first, then continue with the new copy of this script.
if [ -z "${CLUB66_INSTALL_UPDATED:-}" ]; then
  command -v git >/dev/null || { apt-get update -qq; apt-get install -y -qq --no-install-recommends git ca-certificates; }
  if [ -d /opt/club66/.git ]; then
    git -C /opt/club66 fetch -q origin "$BRANCH"
    git -C /opt/club66 checkout -q -f -B "$BRANCH" FETCH_HEAD
  else
    git clone -q --branch "$BRANCH" "$REPO" /opt/club66
  fi
  CLUB66_INSTALL_UPDATED=1 exec bash /opt/club66/platform/infra/gcp/sync/install-sync.sh "$BRANCH" "$STAFF" "$BUCKET" "$SUBS" "$ENGINE_HOST"
fi

# 2. Packages: Ubuntu's own builds, nothing from pip.
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  postgresql caddy curl ca-certificates ffmpeg \
  python3 python3-fastapi python3-uvicorn python3-psycopg python3-jinja2 python3-multipart python3-pil python3-jwt python3-cryptography fonts-inter fonts-jetbrains-mono fonts-noto-cjk

# 3. Service user, settings, database.
id club66sync >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin club66sync
install -d /etc/club66 /var/backups
[ -f /etc/club66/sync.env ] || install -m 0644 /opt/club66/platform/infra/gcp/sync/sync.env.example /etc/club66/sync.env
[ -n "$STAFF" ] && sed -i "s|^SYNC_STAFF_EMAILS=.*|SYNC_STAFF_EMAILS=$STAFF|" /etc/club66/sync.env
[ -n "$BUCKET" ] && sed -i "s|^SYNC_BACKUP_BUCKET=.*|SYNC_BACKUP_BUCKET=$BUCKET|" /etc/club66/sync.env
grep -q '^SYNC_SUBMISSIONS_BUCKET=' /etc/club66/sync.env || echo 'SYNC_SUBMISSIONS_BUCKET=' >> /etc/club66/sync.env
[ -n "$SUBS" ] && sed -i "s|^SYNC_SUBMISSIONS_BUCKET=.*|SYNC_SUBMISSIONS_BUCKET=$SUBS|" /etc/club66/sync.env
grep -q '^SYNC_ENGINE_HOST=' /etc/club66/sync.env || echo 'SYNC_ENGINE_HOST=' >> /etc/club66/sync.env
[ -n "$ENGINE_HOST" ] && sed -i "s|^SYNC_ENGINE_HOST=.*|SYNC_ENGINE_HOST=$ENGINE_HOST|" /etc/club66/sync.env
systemctl enable --now postgresql >/dev/null
bash /opt/club66/platform/infra/gcp/sync/migrate.sh

# 4. Services: portal, HTTPS front door, nightly backup.
chmod +x /opt/club66/platform/infra/gcp/sync/*.sh /opt/club66/platform/infra/gcp/secrets.sh 2>/dev/null || true
install -m 0644 /opt/club66/platform/infra/gcp/sync/club66-sync.service /etc/systemd/system/
install -m 0644 /opt/club66/platform/infra/gcp/sync/club66-sync-backup.service /etc/systemd/system/
install -m 0644 /opt/club66/platform/infra/gcp/sync/club66-sync-backup.timer /etc/systemd/system/
install -m 0644 /opt/club66/platform/infra/gcp/sync/Caddyfile /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable --now club66-sync >/dev/null
systemctl restart club66-sync
[ -n "$(grep '^SYNC_BACKUP_BUCKET=.\+' /etc/club66/sync.env)" ] && systemctl enable --now club66-sync-backup.timer >/dev/null
systemctl reload caddy || systemctl restart caddy

for i in $(seq 1 20); do curl -sf http://127.0.0.1:8080/healthz >/dev/null && break; sleep 1; done
echo "portal health: $(curl -sf http://127.0.0.1:8080/healthz || echo NOT RESPONDING)"
echo "installed $(git -C /opt/club66 rev-parse --short HEAD) on $BRANCH"
