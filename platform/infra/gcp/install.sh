#!/usr/bin/env bash
# Install or update the CLUB66 engine on an Ubuntu 24.04 VM. Run with sudo. Safe to re-run.
#   sudo /opt/club66/platform/infra/gcp/install.sh [branch]
set -euo pipefail
BRANCH="${1:-claude/club66-broadcast-platform-npwhhj}"
REPO="https://github.com/sur-crypto/club66-overlays"

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  git curl ca-certificates ffmpeg fonts-dejavu-core \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-x \
  python3 python3-gi python3-gst-1.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 python3-numpy

id club66 >/dev/null 2>&1 || useradd --system --home-dir /var/lib/club66 --create-home --shell /usr/sbin/nologin club66
install -d -o club66 -g club66 /var/lib/club66/media

if [ -d /opt/club66/.git ]; then
  git -C /opt/club66 fetch -q origin "$BRANCH"
  git -C /opt/club66 checkout -q -B "$BRANCH" FETCH_HEAD
else
  git clone -q --branch "$BRANCH" "$REPO" /opt/club66
fi
chmod +x /opt/club66/platform/infra/gcp/{start-engine.sh,c66,install.sh}
ln -sf /opt/club66/platform/infra/gcp/c66 /usr/local/bin/c66

install -d /etc/club66
[ -f /etc/club66/engine.env ] || install -m 0644 /opt/club66/platform/infra/gcp/engine.env.example /etc/club66/engine.env
install -m 0644 /opt/club66/platform/infra/gcp/club66-engine.service /etc/systemd/system/club66-engine.service
systemctl daemon-reload

echo "Installed $(git -C /opt/club66 rev-parse --short HEAD) on $BRANCH."
echo "Settings: /etc/club66/engine.env   Start: sudo systemctl enable --now club66-engine"
