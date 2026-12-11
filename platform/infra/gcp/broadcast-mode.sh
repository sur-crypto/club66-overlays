#!/usr/bin/env bash
# Twitch: public broadcast or private bandwidth test, switched safely on show day.
#   bash platform/infra/gcp/broadcast-mode.sh status
#   bash platform/infra/gcp/broadcast-mode.sh public     (asks you to type GO PUBLIC; Director's go/no-go first)
#   bash platform/infra/gcp/broadcast-mode.sh private    (back to the bandwidth test, e.g. after the show)
# Sets TWITCH_BANDWIDTH_TEST in /etc/club66/engine.env (previous file kept), restarts the engine (about 20 s; do it
# before doors, with the intermission on air) and confirms what the engine itself reports. A Stop latch survives
# the restart on purpose. Mixcloud is separate: it always starts OFF and is switched on in Master Control.
set -euo pipefail
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"
mode="${1:-status}"
on() { gcloud compute ssh club66-engine --zone="$ZONE" --project="$PROJECT" --quiet --command="$*"; }
report() {
  on 'c66 state' | python3 -c '
import json, sys
d = json.load(sys.stdin); c, e, p = d.get("config") or {}, d["engine"], d["programme"]
test = c.get("bandwidth_test")
mode = "PRIVATE (bandwidth test, not broadcast)" if test else "PUBLIC (live on the channel)"
dest, out, rev = p.get("destination"), e.get("output"), str(c.get("revision"))[:12]
outs = ", ".join("%s %s" % (o["id"], "OFF" if o.get("off") else o.get("state")) for o in p.get("outputs") or [])
print("  Twitch: %s | destination %s | output %s | revision %s" % (mode, dest, out, rev))
print("  destinations: " + outs)
sys.exit(0 if test is not None else 1)'
}
case "$mode" in
  status) report ;;
  public|private)
    want=$([ "$mode" = public ] && echo 0 || echo 1)
    if [ "$mode" = public ]; then
      echo "This makes the stream PUBLIC on Twitch. Only after the Director's go/no-go (rights and safety sign-off)."
      read -r -p "Type GO PUBLIC to continue: " a </dev/tty; [ "$a" = "GO PUBLIC" ] || { echo "not confirmed: nothing changed"; exit 1; }
    fi
    on "sudo cp -p /etc/club66/engine.env /etc/club66/engine.env.before-$mode-\$(date -u +%Y%m%dT%H%M%SZ) &&
        sudo sed -i 's/^TWITCH_BANDWIDTH_TEST=.*/TWITCH_BANDWIDTH_TEST=$want/' /etc/club66/engine.env &&
        grep -qx 'TWITCH_BANDWIDTH_TEST=$want' /etc/club66/engine.env && sudo systemctl restart club66-engine"
    for _ in $(seq 20); do sleep 3; on 'c66 state' >/dev/null 2>&1 && break; done
    report
    on "c66 state" | python3 -c "import json,sys; c=json.load(sys.stdin)['config']; sys.exit(0 if c.get('bandwidth_test') is ($want == 1) else 1)" \
      && echo "  confirmed: Twitch is now $( [ "$mode" = public ] && echo PUBLIC || echo PRIVATE )" \
      || { echo "  NOT CONFIRMED: the engine reports a different mode — check before going further"; exit 1; } ;;
  *) echo "usage: broadcast-mode.sh status|public|private"; exit 2 ;;
esac
