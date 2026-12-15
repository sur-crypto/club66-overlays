#!/usr/bin/env bash
# Tuesday 15 Dec: admitted loops into show-loops and the Visual Booth (audits 44, 45). Run in Cloud Shell, engine up.
#   bash tuesday-loops.sh gate   red-look contrast gate on the engine server over the 11 conditional loops; changes nothing
#   bash tuesday-loops.sh load   library backup; the 5 admitted + the conditional loops that passed (load-loops.sh 023e106,
#                                with provenance files); then the Director's booth grants and a fresh booth clip list
# Staged in Cloud Shell, SHA-256 lists beside them: ~/c66-loops-seamless (5, ADMIT), ~/c66-loops-pd (4) and
# ~/c66-loops-pexels (7) (CONDITIONAL on this gate). Nothing is deleted; every change has a backup beside it.
set -euo pipefail
P=club66-broadcast-28540; Z=us-west1-b; E=club66-engine; REPO="${REPO:-$HOME/c66-tools}"
BRANCH=claude/club66-broadcast-platform-npwhhj
GATE_SHA=26357ece6c14b36ee6cbe6ea75f45b8be83b7106
LOADER_SHA=023e1063d17f5a96c52654423d90bab53b776cec; LOADER_MD5=54c8f6cd672af73c73295f7db7eda9c6
VJ_SHA=847c73e38cf3d55400c78721df397a8693100a5a
ADMITTED="$HOME/c66-loops-seamless"; COND=("$HOME/c66-loops-pd" "$HOME/c66-loops-pexels")
R="$HOME/c66-tue"; mkdir -p "$R"
on()   { gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*" < /dev/null; }
onin() { gcloud compute ssh $E --zone=$Z --project=$P --quiet --command="$*"; }
need() { git -C "$REPO" cat-file -e "$1^{commit}" 2>/dev/null || git -C "$REPO" fetch -q origin "$2"; git -C "$REPO" cat-file -e "$1^{commit}"; }
verify() { for d in "$ADMITTED" "${COND[@]}"; do (cd "$d" && sha256sum -c --quiet ./*.sha256) || { echo "STOP: checksum in $d"; exit 1; }; done; echo "  staged loops: checksums OK"; }

case "${1:-}" in
gate)
  verify; need $GATE_SHA $BRANCH
  on "sudo rm -rf /var/tmp/c66-gate && sudo mkdir -p /var/tmp/c66-gate/loops && sudo chmod 777 /var/tmp/c66-gate/loops"
  git -C "$REPO" archive $GATE_SHA platform/engine | onin "sudo tar -x -C /var/tmp/c66-gate"
  gcloud compute scp --zone=$Z --project=$P --quiet "${COND[0]}"/*.mp4 "${COND[0]}"/*.sha256 "${COND[1]}"/*.mp4 "${COND[1]}"/*.sha256 $E:/var/tmp/c66-gate/loops/
  on "cd /var/tmp/c66-gate/loops && for f in *.sha256; do sha256sum -c --quiet --ignore-missing \$f || exit 1; done && echo '  on the server: checksums OK' && cd /var/tmp/c66-gate/platform/engine && nice -n 10 python3 tools/loop_contrast_gate.py --style red --json /var/tmp/c66-gate/loops/gate.json /var/tmp/c66-gate/loops/*.mp4"
  gcloud compute scp --zone=$Z --project=$P --quiet $E:/var/tmp/c66-gate/loops/gate.json "$R/gate.json"
  on "sudo rm -rf /var/tmp/c66-gate"
  echo "  gate report: $R/gate.json"
  ;;
load)
  verify; [ -s "$R/gate.json" ] || { echo "STOP: run 'gate' first"; exit 1; }
  need $LOADER_SHA $BRANCH; need $VJ_SHA feature/smart-vj-booth
  git -C "$REPO" show $LOADER_SHA:platform/infra/gcp/load-loops.sh > "$R/load-loops.sh"
  echo "$LOADER_MD5  $R/load-loops.sh" | md5sum -c --quiet - || { echo "STOP: loader checksum"; exit 1; }
  rm -rf "$R/pass"; mkdir -p "$R/pass"
  python3 - "$R/gate.json" "$R/pass" "${COND[@]}" <<'PY'
import json, os, shutil, sys
gate, dst = json.load(open(sys.argv[1]))['loops'], sys.argv[2]
for d in sys.argv[3:]:
    for f in sorted(x for x in os.listdir(d) if x.endswith('.mp4')):
        ok = gate.get(f, {}).get('pass') is True
        side = os.path.join(d, f[:-4] + '.provenance.json')
        if ok and not os.path.exists(side):
            sys.exit(f'STOP: {f} passed the gate but has no provenance file')
        print(('  LOAD  ' if ok else '  HOLD  (gate)  ') + f)
        if ok:
            shutil.copy2(os.path.join(d, f), dst); shutil.copy2(side, dst)
PY
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  on "sudo cp -p /var/lib/club66/visuals/library.json /var/lib/club66/visuals/library.json.pre-tue-$stamp && echo '  backup: library.json.pre-tue-$stamp'"
  bash "$R/load-loops.sh" "$ADMITTED" show-loops < /dev/null
  if ls "$R/pass"/*.mp4 >/dev/null 2>&1; then bash "$R/load-loops.sh" "$R/pass" show-loops < /dev/null; fi
  # Visual Booth: the Director's grants (audit 45, 14 Dec), then a fresh clip list in /var/tmp/c66-vj. The booth only
  # accepts clips inside its manifest's folder, so each eligible clip is copied there, checked against its library SHA-256.
  on "sudo rm -rf /var/tmp/c66-booth && sudo mkdir -p /var/tmp/c66-booth"
  git -C "$REPO" archive $VJ_SHA platform/engine/tools/vj_manifest.py | onin "sudo tar -x -C /var/tmp/c66-booth"
  onin "sudo env VJ_TOOLS=/var/tmp/c66-booth/platform/engine/tools BOOTH=/var/tmp/c66-vj LIBS=/opt/club66/platform/engine/assets/visuals/library.json:/var/lib/club66/visuals/library.json python3 -" <<'PY'
import hashlib, json, os, shutil, sys
sys.path.insert(0, os.environ['VJ_TOOLS'])
from vj_manifest import build
B, libs = os.environ['BOOTH'], os.environ['LIBS'].split(':')
os.makedirs(f'{B}/clips', exist_ok=True)
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()
dp = f'{B}/decisions.json'
dec = json.load(open(dp)) if os.path.exists(dp) else {'decided_by': 'Eron Surdam', 'decided_at': '2026-12-11', 'creators': {}}
if os.path.exists(dp):
    shutil.copy2(dp, dp + '.pre-tue')
ev_pd = 'US public domain (US government work, 17 U.S.C. 105); Director 14 Dec (audit 45)'
ev_px = 'Pexels Free License (Director-confirmed Free to use, 13 Dec); Sophia provenance ruling 13 Dec; Director 14 Dec (audit 45)'
for c in ('NPS / Kristi Rugg', 'NPS / Jesmira Bonoan', 'NPS / Hannah Schwalbe', 'Chad Douglas / BLM California'):
    dec['creators'][c] = {'grant': ['composite', 'modify'], 'evidence': ev_pd, 'credit_mode': 'metadata'}
dec['creators']['Pexels contributor'] = {'grant': ['composite', 'modify'], 'evidence': ev_px, 'credit_mode': 'metadata'}
json.dump(dec, open(dp, 'w'), indent=1)
out, left, meta = {}, [], {}
for lp in libs:
    if not os.path.exists(lp):
        left.append(f'{lp}: not found'); continue
    m, lo = build(json.load(open(lp)), dec)
    left += lo; base = os.path.dirname(lp); meta = {k: v for k, v in m.items() if k != 'assets'}
    for aid, a in m['assets'].items():
        src, dst = os.path.join(base, a['file']), f'{B}/clips/{aid}.mp4'
        if aid in out:
            left.append(f'{aid}: id in two libraries, second left out'); continue
        if not os.path.isfile(src):
            left.append(f'{aid}: file missing'); continue
        s = sha(src)
        if a.get('sha256') and s != a['sha256']:
            left.append(f'{aid}: file differs from its library SHA-256, left out'); continue
        if not os.path.exists(dst) or sha(dst) != s:
            shutil.copyfile(src, dst)
        out[aid] = {**a, 'file': f'clips/{aid}.mp4', 'sha256': s}
mp = f'{B}/staging-clips.json'
if os.path.exists(mp):
    shutil.copy2(mp, mp + '.pre-tue')
json.dump({**meta, 'assets': out}, open(mp, 'w'), indent=1)
for root, dirs, files in os.walk(B):
    for n in dirs + files:
        try:
            shutil.chown(os.path.join(root, n), 'club66', 'club66')
        except (LookupError, PermissionError):
            pass
by = {}
for a in out.values():
    by[a.get('creator')] = by.get(a.get('creator'), 0) + 1
print(f'  booth clip list: {mp}: {len(out)} clips eligible ({", ".join(f"{k} {v}" for k, v in sorted(by.items()))}); grants backed up as decisions.json.pre-tue')
for line in left:
    print('  left out:', line)
PY
  on "sudo rm -rf /var/tmp/c66-booth; curl -s --max-time 5 http://127.0.0.1:8700/state | python3 -c 'import json,sys; s=json.load(sys.stdin); print(\"  engine:\", s[\"config\"][\"revision\"][:7], s[\"programme\"][\"fps\"], \"fps, picture_lag_s\", s[\"programme\"][\"picture_lag_s\"])'"
  ;;
*) echo "usage: tuesday-loops.sh gate|load"; exit 2;;
esac
