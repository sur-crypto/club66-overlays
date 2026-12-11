"""S10 recording continuity: maximum PTS and DTS gaps within and across recording segments, and a strict decode.

Used by soak_check.py. A recording passes when, for every segment and every boundary between consecutive segments:
  - every video packet has a PTS and a DTS; no PTS repeats; DTS strictly increases (in file order);
  - the largest PTS gap (presentation order) and the largest DTS gap (decode order) are <= the limit (1 s);
  - across a boundary, the next segment's first DTS is after the previous segment's last DTS, and the DTS step and
    the PTS step (next minimum PTS - previous maximum PTS) are both > 0 and <= the limit;
  - ffmpeg decodes the whole segment with -xerror and prints nothing at error level. FLV timestamps are in
    milliseconds, so the decode keeps millisecond precision (-fps_mode passthrough, encoder time base 1/1000):
    the default null-output time base (1/fps) rounds distinct 30 fps timestamps onto the same tick and reports
    errors the recording does not contain.
A segment whose timestamps cannot be read is invalid, never a pass.
"""
import json
import subprocess
from pathlib import Path

GAP_LIMIT_S = 1.0


def _num(v):
    if v in (None, "", "N/A"):
        raise ValueError("missing timestamp")
    return v


def analyse_packets(packets: list[dict]) -> dict:
    """Pure analysis of one segment's video packets in file order (ffprobe fields pts, dts, pts_time, dts_time)."""
    if not packets:
        raise ValueError("no video packets")
    pts = [int(_num(p.get("pts"))) for p in packets]
    dts = [int(_num(p.get("dts"))) for p in packets]
    pts_t = [float(_num(p.get("pts_time"))) for p in packets]
    dts_t = [float(_num(p.get("dts_time"))) for p in packets]
    dup_pts = len(pts) - len(set(pts))
    nonincreasing_dts = sum(1 for a, b in zip(dts, dts[1:]) if b <= a)
    sp = sorted(pts_t)
    return {
        "packets": len(packets),
        "first_pts": sp[0], "last_pts": sp[-1], "first_dts": dts_t[0], "last_dts": dts_t[-1],
        "max_pts_gap_s": max((b - a for a, b in zip(sp, sp[1:])), default=0.0),
        "max_dts_gap_s": max((b - a for a, b in zip(dts_t, dts_t[1:])), default=0.0),
        "duplicate_pts": dup_pts, "nonincreasing_dts": nonincreasing_dts,
        "timestamps_ok": dup_pts == 0 and nonincreasing_dts == 0,
    }


def probe_segment(path) -> dict:
    """Read one segment's packet timestamps and decode it strictly. Never raises: errors make the segment invalid."""
    path = Path(path)
    out = {"name": path.name, "valid": False, "decode_ok": False}
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "packet=pts,dts,pts_time,dts_time", "-of", "json", str(path)],
                           capture_output=True, text=True)
    try:
        if probe.returncode or probe.stderr.strip():
            raise ValueError(probe.stderr.strip()[:300] or f"ffprobe exit {probe.returncode}")
        out.update(analyse_packets(json.loads(probe.stdout).get("packets", [])))
        out["valid"] = True
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        out["error"] = f"invalid or missing packet timestamps: {exc}"
    dec = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
                          "-fps_mode:v", "passthrough", "-enc_time_base:v", "1:1000", "-f", "null", "-"],
                         capture_output=True, text=True)
    out["decode_ok"] = dec.returncode == 0 and not dec.stderr.strip()
    if not out["decode_ok"]:
        out["decode_error"] = f"exit {dec.returncode}: {dec.stderr.strip()[:300]}"
    return out


def evaluate(segs: list[dict], limit: float = GAP_LIMIT_S):
    """S10 over probed segments in recording order -> (ok, value). ok is None (BLOCKED) when there are no segments."""
    if not segs:
        return None, None
    valid = [s for s in segs if s["valid"]]
    within_pts = max((s["max_pts_gap_s"] for s in valid), default=None)
    within_dts = max((s["max_dts_gap_s"] for s in valid), default=None)
    boundaries = []
    for a, b in zip(segs, segs[1:]):
        if a["valid"] and b["valid"]:
            boundaries.append({"from": a["name"], "to": b["name"],
                               "dts_step_s": round(b["first_dts"] - a["last_dts"], 3),
                               "pts_step_s": round(b["first_pts"] - a["last_pts"], 3)})
        else:
            boundaries.append({"from": a["name"], "to": b["name"], "dts_step_s": None, "pts_step_s": None})
    across_ok = all(x["dts_step_s"] is not None and 0 < x["dts_step_s"] <= limit and 0 < x["pts_step_s"] <= limit
                    for x in boundaries)
    problems = []
    for s in segs:
        if not s["valid"]:
            problems.append(f"{s['name']}: {s.get('error')}")
        elif not s["timestamps_ok"]:
            problems.append(f"{s['name']}: {s['duplicate_pts']} duplicate PTS, {s['nonincreasing_dts']} non-increasing DTS")
        if not s["decode_ok"]:
            problems.append(f"{s['name']}: strict decode failed ({s.get('decode_error')})")
    problems += [f"{x['from']} -> {x['to']}: DTS step {x['dts_step_s']} s, PTS step {x['pts_step_s']} s"
                 for x in boundaries if not (x["dts_step_s"] is not None and 0 < x["dts_step_s"] <= limit
                                             and 0 < x["pts_step_s"] <= limit)]
    rnd = lambda v: None if v is None else round(v, 3)
    ok = (len(valid) == len(segs) and all(s["timestamps_ok"] and s["decode_ok"] for s in segs)
          and within_pts <= limit and within_dts <= limit and across_ok)
    if valid and within_pts > limit:
        problems.append(f"largest PTS gap within a segment {within_pts:.3f} s > {limit} s")
    if valid and within_dts > limit:
        problems.append(f"largest DTS gap within a segment {within_dts:.3f} s > {limit} s")
    value = {"segments": len(segs), "limit_s": limit,
             "max_pts_gap_s": rnd(within_pts), "max_dts_gap_s": rnd(within_dts),
             "max_across_pts_s": rnd(max((x["pts_step_s"] for x in boundaries if x["pts_step_s"] is not None), default=None)),
             "max_across_dts_s": rnd(max((x["dts_step_s"] for x in boundaries if x["dts_step_s"] is not None), default=None)),
             "decode_ok": all(s["decode_ok"] for s in segs), "timestamps_ok": all(s.get("timestamps_ok") for s in segs),
             "problems": problems[:10]}
    return ok, value
