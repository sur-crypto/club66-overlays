#!/usr/bin/env bash
# Rehearsal fault injection on the engine server (R08 portal unreachable, R11 destination loss). Run from Cloud Shell.
#
#   rehearsal-faults.sh portal-off [seconds]   engine cannot reach the portal (default 180 s), then restored
#   rehearsal-faults.sh twitch-off [seconds]   engine cannot reach Twitch ingest (default 240 s: the 10 bounded
#                                             reconnects take about 3 min, so they are exhausted and the engine
#                                             waits for Reconnect in Master Control), then restored
#   rehearsal-faults.sh restore                remove every rule this script added, now
#   rehearsal-faults.sh status                 list active rules and pending automatic restores
#
# Only outgoing traffic FROM the engine server is blocked (iptables REJECT, tagged c66-rehearsal). The live portal,
# Twitch and everything else are untouched. Every block restores itself (systemd-run timer) even if this shell dies.
# Refuses to run unless the engine is in Twitch bandwidth-test mode (TWITCH_BANDWIDTH_TEST=1): never during a show.
set -euo pipefail
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"; VM="${VM:-club66-engine}"
cmd="${1:-status}"; secs="${2:-}"
case "$cmd" in
  portal-off) secs="${secs:-180}" ;;
  twitch-off) secs="${secs:-240}" ;;
  restore|status) ;;
  *) echo "usage: $0 portal-off|twitch-off [seconds] | restore | status" >&2; exit 2 ;;
esac
[[ -z "$secs" || "$secs" =~ ^[0-9]+$ && "$secs" -ge 10 && "$secs" -le 900 ]] || { echo "seconds: 10..900" >&2; exit 2; }

gcloud compute ssh "$VM" --zone="$ZONE" --project="$PROJECT" --quiet --command="sudo bash -s -- $cmd ${secs:-0}" <<'REMOTE'
set -euo pipefail
cmd="$1"; secs="$2"; TAG=c66-rehearsal; ENV=/etc/club66/engine.env
val() { sed -n "s/^$1=//p" "$ENV" | tail -1 | tr -d '"'"'"' '; }
ips() { getent ahostsv4 "$1" | awk '{print $1}' | sort -u; }
clear_rules() {
  while read -r n; do iptables -D OUTPUT "$n"; done < <(iptables -L OUTPUT --line-numbers -n | awk -v t="$TAG" '$0 ~ t {print $1}' | sort -rn)
}
show() {
  echo "active rules:"; iptables -L OUTPUT -n | grep "$TAG" || echo "  none"
  echo "automatic restores pending:"; systemctl list-timers --all --no-legend 'c66-fault-restore*' 2>/dev/null | sed 's/^/  /' || true
}
if [ "$cmd" = status ]; then show; exit 0; fi
if [ "$cmd" = restore ]; then clear_rules; systemctl stop 'c66-fault-restore*.timer' 2>/dev/null || true; echo "restored"; show; exit 0; fi

[ "$(val TWITCH_BANDWIDTH_TEST)" = 1 ] || { echo "REFUSED: engine is not in Twitch bandwidth-test mode (rehearsal only)"; exit 3; }
case "$cmd" in
  portal-off)
    url=$(val CLUB66_PORTAL_URL); host=${url#*://}; host=${host%%/*}; host=${host%%:*}
    [ -n "$host" ] || { echo "no CLUB66_PORTAL_URL in engine.env"; exit 3; }
    targets=$(ips "$host"); what="portal ($host)"; ports="80,443" ;;
  twitch-off)
    host=$(val TWITCH_INGEST); host=${host:-ingest.global-contribute.live-video.net}
    # the ingest address the engine is connected to now, plus whatever the name resolves to (a reconnect re-resolves)
    pid=$(systemctl show -p MainPID --value club66-engine)
    # (none while the relay is between connections: an empty answer must not end the script under set -e/pipefail)
    live=$(ss -tnpH state established "( dport = :1935 or dport = :443 )" 2>/dev/null | grep "pid=$pid," | awk '{print $4}' | sed 's/:[0-9]*$//' | sort -u || true)
    targets=$(printf '%s\n%s\n' "$(ips "$host")" "$live" | grep -E '^[0-9.]+$' | sort -u); what="Twitch ingest ($host)"; ports="1935,443" ;;
esac
[ -n "$targets" ] || { echo "could not resolve $what"; exit 3; }
systemctl stop 'c66-fault-restore*.timer' 2>/dev/null || true     # an older restore must not lift this block early
clear_rules
unit="c66-fault-restore-$cmd-$(date +%s%N)"
# the automatic restore exists BEFORE anything is blocked; if it cannot be created, nothing is blocked
systemd-run --quiet --unit="$unit" --on-active="${secs}s" --timer-property=AccuracySec=1s \
  /bin/bash -c "iptables -L OUTPUT --line-numbers -n | awk '/$TAG/ {print \$1}' | sort -rn | xargs -r -n1 iptables -D OUTPUT" \
  || { echo "could not schedule the automatic restore: nothing blocked"; exit 3; }
for ip in $targets; do
  iptables -I OUTPUT -d "$ip" -p tcp -m multiport --dports "$ports" -m comment --comment "$TAG" -j REJECT --reject-with tcp-reset
done
if [ "$cmd" = twitch-off ]; then
  # Twitch's ingest name rotates across many addresses (11 Dec dry run: the relay reconnected after 6 attempts to one
  # outside the list above). So also refuse every RTMP/RTMPS connection the engine's own user opens, to anything but
  # the portal, whose telemetry keeps flowing. The rules carry the same tag: the automatic restore removes them too.
  owner=$(id -u club66 2>/dev/null || true)
  [ -n "$owner" ] || { echo "no club66 user: owner block skipped (address block only)"; }
  if [ -n "$owner" ]; then
    purl=$(val CLUB66_PORTAL_URL); phost=${purl#*://}; phost=${phost%%/*}; phost=${phost%%:*}
    iptables -I OUTPUT -p tcp -m owner --uid-owner "$owner" -m multiport --dports 1935,443 -m comment --comment "$TAG" -j REJECT --reject-with tcp-reset
    for ip in $( [ -n "$phost" ] && ips "$phost" ); do
      iptables -I OUTPUT -d "$ip" -p tcp -m owner --uid-owner "$owner" -m comment --comment "$TAG" -j ACCEPT
    done
    what="$what, and every RTMP/RTMPS connection of the engine (user club66) except to the portal"
  fi
fi
echo "$(date -u +%H:%M:%SZ) BLOCKED $what: $(echo $targets | wc -w) address(es), ports $ports; automatic restore in ${secs}s ($unit)"
echo "  restore now: rehearsal-faults.sh restore"
REMOTE
