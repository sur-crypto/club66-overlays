#!/usr/bin/env bash
# Install or update the CLUB66 engine on an Ubuntu 24.04 VM. Run with sudo. Safe to re-run.
#   sudo bash /opt/club66/platform/infra/gcp/install.sh [branch | full 40-character commit SHA]
set -euo pipefail
BRANCH="${1:-claude/club66-broadcast-platform-npwhhj}"
REPO="https://github.com/sur-crypto/club66-overlays"
export DEBIAN_FRONTEND=noninteractive

# 1. Get the latest code first, then continue with the NEW copy of this script,
#    so package lists and steps always match the code being installed.
if [ -z "${CLUB66_INSTALL_UPDATED:-}" ]; then
  command -v git >/dev/null || { apt-get update -qq; apt-get install -y -qq --no-install-recommends git ca-certificates; }
  [ -d /opt/club66/.git ] || git clone -q --no-checkout "$REPO" /opt/club66
  git -C /opt/club66 fetch -q origin "$BRANCH"
  if [[ "$BRANCH" =~ ^[0-9a-f]{40}$ ]]; then
    # A pinned deploy: check the commit out detached, and stop unless exactly that commit is now in place.
    # (Before 19 Dec this made a local branch named after the commit.)
    git -C /opt/club66 checkout -q -f --detach FETCH_HEAD
    [ "$(git -C /opt/club66 rev-parse HEAD)" = "$BRANCH" ] || { echo "install: checked-out commit is not $BRANCH" >&2; exit 1; }
  else
    git -C /opt/club66 checkout -q -f -B "$BRANCH" FETCH_HEAD
  fi
  CLUB66_INSTALL_UPDATED=1 exec bash /opt/club66/platform/infra/gcp/install.sh "$BRANCH"
fi

# 2. Packages.
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  git curl ca-certificates ffmpeg fonts-dejavu-core \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-x \
  python3 python3-gi python3-gst-1.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 python3-numpy \
  python3-pil python3-m3u8 fonts-inter fonts-texgyre fonts-jetbrains-mono

# 3. Service user, files, systemd unit.
id club66 >/dev/null 2>&1 || useradd --system --home-dir /var/lib/club66 --create-home --shell /usr/sbin/nologin club66
install -d -o club66 -g club66 /var/lib/club66/media /var/lib/club66/archive
# Visual library: lives outside the code checkout (which every update force-resets), so acquired creator
# clips and review decisions survive deploys. CLUB66's own clips and settings are merged in from the repo;
# acquired entries, review decisions and collections are kept. Private to the club66 user (licences forbid
# making acquired files available online).
install -d -o club66 -g club66 -m 0750 /var/lib/club66/visuals /var/lib/club66/visuals/clips
install -o club66 -g club66 -m 0640 /opt/club66/platform/engine/assets/visuals/clips/c66-*.mp4 /var/lib/club66/visuals/clips/
sudo -u club66 python3 - /opt/club66/platform/engine/assets/visuals /var/lib/club66/visuals <<'PY'
import json, os, sys
repo, live = sys.argv[1], sys.argv[2]
new = json.load(open(f"{repo}/library.json"))
path = f"{live}/library.json"
old = json.load(open(path)) if os.path.exists(path) else {}
assets = {k: v for k, v in old.get("assets", {}).items() if v.get("provenance")}      # acquired: kept
assets.update(new["assets"])                                                           # CLUB66's own: from the repo
cols = {**new.get("collections", {}), **old.get("collections", {})}
doc = {**new, **{k: old[k] for k in ("programme", "profiles") if k in old}, "assets": assets, "collections": cols}
tmp = path + ".tmp"; json.dump(doc, open(tmp, "w"), indent=2); os.replace(tmp, path)
src = json.load(open(f"{repo}/sources.json"))                                         # registry: repo is the source
live_src = f"{live}/sources.json"
if os.path.exists(live_src):                                                            # keep item progress
    state = {(s["id"], i["id"]): i for s in json.load(open(live_src))["sources"] for i in s.get("items", [])}
    for s in src["sources"]:
        for i in s.get("items", []):
            for k in ("state", "last_ok", "error", "retries"):
                if k in state.get((s["id"], i["id"]), {}):
                    i[k] = state[(s["id"], i["id"])][k]
json.dump(src, open(live_src + ".tmp", "w"), indent=2, ensure_ascii=False); os.replace(live_src + ".tmp", live_src)
print(f"visual library: {len(assets)} assets ({sum(1 for v in assets.values() if v.get('provenance'))} acquired)")
PY
# Drop any GStreamer plugin cache built before packages changed.
rm -rf /var/lib/club66/.cache/gstreamer-1.0

chmod +x /opt/club66/platform/infra/gcp/{start-engine.sh,c66,install.sh,bootstrap.sh}
ln -sf /opt/club66/platform/infra/gcp/c66 /usr/local/bin/c66

install -d /etc/club66
[ -f /etc/club66/engine.env ] || install -m 0644 /opt/club66/platform/infra/gcp/engine.env.example /etc/club66/engine.env
# Settings added since this server was first set up (kept if already present):
grep -q '^CLUB66_ARCHIVE_DIR=' /etc/club66/engine.env || printf '\n# Broadcast archive (switched on per show)\nCLUB66_ARCHIVE_DIR=/var/lib/club66/archive\n' >> /etc/club66/engine.env
grep -q '^CLUB66_PORTAL_URL=' /etc/club66/engine.env || printf '\n# Artist Sync portal link (per-artist codes)\nCLUB66_PORTAL_URL=https://sync.club66.tv\n' >> /etc/club66/engine.env
install -m 0644 /opt/club66/platform/infra/gcp/club66-engine.service /etc/systemd/system/club66-engine.service
systemctl daemon-reload

# 4. Verify the engine's GStreamer elements are all present, as the service user would see them.
sudo -u club66 /usr/bin/python3 - <<'EOF'
import sys
sys.path.insert(0, "/opt/club66/platform/engine")
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst
Gst.init(None)
from club66_engine.playout import REQUIRED_ELEMENTS
missing = [e for e in REQUIRED_ELEMENTS if Gst.ElementFactory.find(e) is None]
print("GStreamer elements: " + ("all present" if not missing else "MISSING " + ", ".join(missing)))
sys.exit(1 if missing else 0)
EOF

echo "Installed $(git -C /opt/club66 rev-parse --short HEAD) on $BRANCH."
echo "Settings: /etc/club66/engine.env   Start: sudo systemctl enable --now club66-engine"
