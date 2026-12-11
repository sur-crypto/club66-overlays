"""S10 regression tests: PTS/DTS gaps within and across FLV segments, the 1 s limit, strict millisecond decoding."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from soak_timestamps import GAP_LIMIT_S, analyse_packets, evaluate, probe_segment  # noqa: E402

media = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")


def flv(path, seconds, offset=0.0, hole_at=None, hole_s=0.0, fps=30, bframes=2, jitter_s=0.0):
    """H.264 (with B-frames, so PTS != DTS) + AAC in FLV, as the soak receiver records, on a millisecond time base.
    jitter_s moves each frame by up to that much, as a live engine's clock does; hole_s opens a gap at hole_at."""
    hole = f"+gte(T\\,{hole_at})*{hole_s}/TB" if hole_at is not None else ""
    jitter = f"+{jitter_s}*sin(N*1.7)/TB" if jitter_s else ""
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=s=320x180:r={fps}:d={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=1000:sample_rate=48000:duration={seconds}",
                    "-vf", f"settb=1/1000,setpts=PTS{hole}{jitter}", "-af", f"asetpts=PTS{hole}",
                    "-fps_mode", "passthrough", "-enc_time_base:v", "1:1000",
                    "-c:v", "libx264", "-preset", "ultrafast", "-bf", str(bframes), "-g", str(2 * fps), "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-output_ts_offset", str(offset), "-f", "flv", str(path)], check=True)
    return path


def segmented(tmp, seconds, segment_s):
    """The soak's own recording path: RTMP-style copy into FLV segments with continuous timestamps."""
    src = flv(tmp / "src.flv", seconds)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-c", "copy", "-f", "segment",
                    "-segment_time", str(segment_s), "-segment_format", "flv", "-reset_timestamps", "0",
                    str(tmp / "seg%03d.flv")], check=True)
    return sorted(tmp.glob("seg*.flv"))


# ---------------------------------------------------------------- pure analysis

def pk(pts, dts, tb=0.001):
    return [{"pts": p, "dts": d, "pts_time": p * tb, "dts_time": d * tb} for p, d in zip(pts, dts)]


def test_limit_is_one_second():
    assert GAP_LIMIT_S == 1.0


def test_pts_gap_measured_in_presentation_order_dts_in_decode_order():
    a = analyse_packets(pk([0, 100, 33, 67, 1600], [-33, 0, 33, 67, 1567]))
    assert a["timestamps_ok"]
    assert a["max_pts_gap_s"] == pytest.approx(1.5)   # sorted PTS: 0 33 67 100 1600
    assert a["max_dts_gap_s"] == pytest.approx(1.5)   # DTS 67 -> 1567


def test_duplicate_pts_rejected():
    a = analyse_packets(pk([0, 33, 33], [0, 33, 34]))
    assert a["duplicate_pts"] == 1 and not a["timestamps_ok"]


def test_non_increasing_dts_rejected():
    a = analyse_packets(pk([0, 33, 67], [0, 33, 33]))
    assert a["nonincreasing_dts"] == 1 and not a["timestamps_ok"]


@pytest.mark.parametrize("bad", [{"pts": None}, {"dts": "N/A"}, {"pts_time": ""}])
def test_missing_timestamp_is_invalid(bad):
    packets = pk([0, 33], [0, 33]); packets[1].update(bad)
    with pytest.raises(ValueError):
        analyse_packets(packets)


def test_no_packets_is_invalid():
    with pytest.raises(ValueError):
        analyse_packets([])


def seg(name, first, last, gap=0.033, ok=True, decode=True):
    return {"name": name, "valid": True, "decode_ok": decode, "timestamps_ok": ok, "duplicate_pts": 0, "nonincreasing_dts": 0,
            "first_pts": first, "last_pts": last, "first_dts": first - 0.033, "last_dts": last - 0.033,
            "max_pts_gap_s": gap, "max_dts_gap_s": gap}


def test_evaluate_no_segments_is_blocked():
    assert evaluate([]) == (None, None)


def test_evaluate_across_boundary_gap_and_overlap():
    assert evaluate([seg("a", 0, 10), seg("b", 10.033, 20)])[0] is True
    ok, v = evaluate([seg("a", 0, 10), seg("b", 11.5, 20)])
    assert ok is False and v["max_across_dts_s"] == pytest.approx(1.5) and v["problems"]
    assert evaluate([seg("a", 0, 10), seg("b", 9.0, 20)])[0] is False          # timestamps went backwards


def test_evaluate_invalid_segment_never_passes():
    bad = {"name": "b", "valid": False, "decode_ok": True, "error": "invalid or missing packet timestamps"}
    ok, v = evaluate([seg("a", 0, 10), bad])
    assert ok is False and any("b:" in p for p in v["problems"])


# ---------------------------------------------------------------- real FLV media

@media
def test_continuous_segmented_recording_passes(tmp_path):
    segs = segmented(tmp_path, 12, 4)
    assert len(segs) >= 3
    ok, v = evaluate([probe_segment(p) for p in segs])
    assert ok is True, v
    assert v["max_pts_gap_s"] < 0.05 and v["max_dts_gap_s"] < 0.05
    assert 0 < v["max_across_dts_s"] < 0.05 and 0 < v["max_across_pts_s"] < 0.05


@media
def test_strict_decode_keeps_millisecond_precision_at_30fps(tmp_path):
    """A valid 30 fps recording whose millisecond timestamps jitter (as the live engine's do) must decode cleanly.
    The previous verifier decoded onto a 1/30 s grid, where two distinct timestamps land on one tick and ffmpeg
    reports non-monotonic DTS errors that are not in the recording: the S10 failure seen in the n2-standard-8 sizing."""
    p = flv(tmp_path / "a.flv", 20, jitter_s=0.012)
    s = probe_segment(p)
    assert s["valid"] and s["timestamps_ok"] and s["decode_ok"], s
    old = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(p), "-f", "null", "-"],
                         capture_output=True, text=True)
    assert "non monotonically increasing dts" in old.stderr     # the artefact the corrected decode removes


@media
@pytest.mark.parametrize("hole, passes", [(1.5, False), (0.9, True)])
def test_gap_within_segment_against_the_one_second_limit(tmp_path, hole, passes):
    s = probe_segment(flv(tmp_path / "a.flv", 6, hole_at=3, hole_s=hole))
    assert s["max_pts_gap_s"] == pytest.approx(hole + 1 / 30, abs=0.02)
    assert s["max_dts_gap_s"] == pytest.approx(hole + 1 / 30, abs=0.02)
    assert evaluate([s])[0] is passes


@media
def test_gap_across_segments_fails(tmp_path):
    a = probe_segment(flv(tmp_path / "seg000.flv", 3))
    b = probe_segment(flv(tmp_path / "seg001.flv", 3, offset=4.5))
    ok, v = evaluate([a, b])
    assert ok is False and v["max_across_dts_s"] > 1 and v["max_across_pts_s"] > 1
    assert v["max_pts_gap_s"] < 0.05     # each segment on its own is continuous


@media
def test_overlapping_segments_fail(tmp_path):
    a = probe_segment(flv(tmp_path / "seg000.flv", 3))
    b = probe_segment(flv(tmp_path / "seg001.flv", 3, offset=1.0))
    assert evaluate([a, b])[0] is False


@media
def test_truncated_segment_fails_strict_decode(tmp_path):
    src = flv(tmp_path / "a.flv", 6).read_bytes()
    bad = tmp_path / "bad.flv"; bad.write_bytes(src[: len(src) // 2] + b"\x00" * 4096 + src[len(src) // 2 + 4096:])
    s = probe_segment(bad)
    assert evaluate([s])[0] is False


@media
def test_audio_only_segment_is_invalid(tmp_path):
    p = tmp_path / "a.flv"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac",
                    "-f", "flv", str(p)], check=True)
    s = probe_segment(p)
    assert not s["valid"] and evaluate([s])[0] is False
