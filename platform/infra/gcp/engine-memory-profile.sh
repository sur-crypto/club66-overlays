#!/usr/bin/env bash
# Read-only memory profile of the running CLUB66 engine (S6 follow-up: profile when the RSS trend exceeds 100 MB/h).
# Run from Cloud Shell or any machine with gcloud access to the project:
#   bash platform/infra/gcp/engine-memory-profile.sh [minutes=10] [interval_s=30]
# It changes nothing on the server: it reads /proc for the engine process (the soak's engine when a soak is running,
# otherwise the club66-engine service), samples RSS and the memory breakdown every interval, and prints the growth per
# category (native heap, anonymous mappings, file-backed libraries, stacks) with an hourly rate, plus the largest
# growing mappings. Output is also saved on the server under /var/tmp/c66-memprofile-<UTC time>/.
set -euo pipefail
PROJECT="${PROJECT:-club66-broadcast-28540}"; ZONE="${ZONE:-us-west1-b}"
MINUTES="${1:-10}"; INTERVAL="${2:-30}"
gcloud compute ssh club66-engine --zone="$ZONE" --project="$PROJECT" --quiet \
  --command="sudo env MINUTES=$MINUTES INTERVAL=$INTERVAL python3 -" <<'PY'
import collections, os, re, subprocess, sys, time
MIN, IV = float(os.environ["MINUTES"]), int(os.environ["INTERVAL"])
out = time.strftime("/var/tmp/c66-memprofile-%Y%m%dT%H%M%SZ", time.gmtime()); os.makedirs(out, exist_ok=True)
pids = subprocess.run(["pgrep", "-f", "club66_engine.playout"], capture_output=True, text=True).stdout.split()
pids = [p for p in pids if p != str(os.getpid())]
if not pids:
    sys.exit("no engine process found")
# The soak's engine runs from /var/tmp/c66-tools; prefer it when present, else the service's engine.
def cmd(p): return open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
pid = next((p for p in pids if "/var/tmp/c66-soak" in cmd(p)), pids[0])
print(f"engine pid {pid}: {cmd(pid)[:160]}")

def snapshot():
    cats, maps, cur = collections.Counter(), collections.Counter(), None
    for line in open(f"/proc/{pid}/smaps"):
        m = re.match(r"^([0-9a-f]+)-([0-9a-f]+) \S+ \S+ \S+ \d+\s*(.*)$", line)
        if m:
            name = m.group(3).strip()
            cur = ("[heap]" if name == "[heap]" else "[stack]" if name.startswith("[stack") else
                   "anonymous" if not name else "file:" + os.path.basename(name) if name.startswith("/") else name)
            continue
        if line.startswith("Rss:") and cur:
            kb = int(line.split()[1])
            cats["native heap [heap]" if cur == "[heap]" else "anonymous (malloc arenas, GStreamer buffers)" if cur == "anonymous"
                 else "stacks" if cur == "[stack]" else "file-backed (libraries, fonts)" if cur.startswith("file:") else "other " + cur] += kb
            maps[cur] += kb
    st = dict(l.split(":", 1) for l in open(f"/proc/{pid}/status") if ":" in l)
    return time.time(), cats, maps, int(st["VmRSS"].split()[0]), int(st["Threads"])

t0, c0, m0, r0, th0 = snapshot()
log = open(f"{out}/samples.tsv", "w"); log.write("t_s\trss_kb\tthreads\n")
print(f"start: RSS {r0/1024:.0f} MB, threads {th0}; sampling every {IV} s for {MIN:g} min")
t, c, m, r, th = t0, c0, m0, r0, th0
while t - t0 < MIN * 60:
    time.sleep(IV)
    try:
        t, c, m, r, th = snapshot()
    except (FileNotFoundError, ProcessLookupError):
        print(f"engine process {pid} ended after {(time.time() - t0)/60:.1f} min; reporting up to the last sample")
        break
    log.write(f"{t - t0:.0f}\t{r}\t{th}\n"); log.flush()
h = max(t - t0, 1) / 3600
print(f"end:   RSS {r/1024:.0f} MB, threads {th}; change {(r - r0)/1024:+.1f} MB in {h*60:.1f} min = {(r - r0)/1024/h:+.0f} MB/h")
print("\nby category (MB now, change, MB/h):")
for k in sorted(set(c) | set(c0), key=lambda k: -(c[k] - c0[k])):
    print(f"  {k:48s} {c[k]/1024:8.1f}  {(c[k]-c0[k])/1024:+7.1f}  {(c[k]-c0[k])/1024/h:+7.0f}")
print("\nlargest growing mappings:")
for k, d in sorted(((k, m[k] - m0[k]) for k in set(m) | set(m0)), key=lambda x: -x[1])[:8]:
    if d > 0:
        print(f"  {k:48s} {d/1024:+7.1f} MB")
if os.path.exists(f"/proc/{pid}/smaps_rollup"):
    open(f"{out}/smaps_rollup.txt", "w").write(open(f"/proc/{pid}/smaps_rollup").read())
print(f"\nsaved: {out}/samples.tsv, smaps_rollup.txt")
PY
