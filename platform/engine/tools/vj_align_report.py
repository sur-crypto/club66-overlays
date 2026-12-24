"""A real VJ's lag, in rehearsal (CLUB66-ADD-VJ-AUDIO-2026-V1 §05, VJA-02/VJA-03): read a running staging engine.

    python3.12 platform/engine/tools/vj_align_report.py <engine url> <VJ input, e.g. live/vj-a> [seconds, default 120]

The engine must run with CLUB66_VJ_PROBE=1 and the click track as the programme music (a 10 ms click every 4 s; the
fixture vj_align_check.py makes). The VJ hears it in their green room's music monitor and has their software show a
small light square in the top-left corner of their output on each sound onset (a tenth of the picture's height, mid-
grey or brighter, on a dark corner; nothing that flashes the whole picture). See "Measuring a VJ's lag" in
docs/smart-vj/vj-music-monitor.md.

Prints, from the engine's own stamps on one clock: how many clicks were answered, p50, p95, max, standard deviation
and drift of music-to-picture (as the picture enters the programme), and the alignment value to use (the p50), with
whether the spread is inside the proposed fallback threshold (p95 - p50 <= 150 ms).
"""
import json, statistics, sys, time, urllib.request

import numpy as np

url, vj = sys.argv[1].rstrip("/"), sys.argv[2]
secs = int(sys.argv[3]) if len(sys.argv) > 3 else 120
PERIOD = 4.0


def cal():
    s = json.loads(urllib.request.urlopen(url + "/state", timeout=5).read())
    if not s.get("calibration"):
        sys.exit("the engine's calibration probes are off: run it with CLUB66_VJ_PROBE=1")
    return s["calibration"]


t0 = time.time()
print(f"listening to {vj} for {secs} s: the VJ's corner square should light on each click", flush=True)
time.sleep(secs)
c = cal()
clicks = sorted(x for x in c["clicks"] if x >= t0)
marks = sorted(x for x in c["markers"].get("programme:" + vj, []) if x >= t0)
pairs = []
for m in marks:
    prior = [x for x in clicks if x <= m]
    if prior and m - prior[-1] < PERIOD - 0.05:
        pairs.append((prior[-1], (m - prior[-1]) * 1000))
if len(pairs) < 5:
    sys.exit(f"only {len(pairs)} answered clicks of {len(clicks)}: is the square lighting on the clicks, top-left?"
             + (f" ({c['marker_errors'].get('programme:' + vj)})" if c.get("marker_errors", {}).get("programme:" + vj) else ""))
d = [x for _, x in pairs]
t = np.array([p for p, _ in pairs]) - pairs[0][0]
p50, p95 = statistics.median(d), float(np.percentile(d, 95))
out = {"vj": vj, "clicks": len(clicks), "answered": len(pairs), "p50_ms": round(p50), "p95_ms": round(p95), "max_ms": round(max(d)),
       "sd_ms": round(statistics.pstdev(d), 1), "drift_ms_per_min": round(float(np.polyfit(t, d, 1)[0] * 60), 2) if len(d) > 2 else 0,
       "alignment_to_use_ms": round(p50), "spread_ms": round(p95 - p50), "within_fallback_threshold": p95 - p50 <= 150}
print(json.dumps(out, indent=1))
