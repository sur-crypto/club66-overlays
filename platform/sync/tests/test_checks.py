"""Automatic technical checks on uploads (brief 05), on real generated media."""

import subprocess
from pathlib import Path

import pytest

from club66_sync.checks import check


def ff(out: Path, *args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(out)], check=True)
    return str(out)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    tone = "sine=f=220:sample_rate=48000:duration=90"
    return {
        # -18 dBFS sine +4 dB: about -14 LUFS, peaks well below 0
        "good": ff(d / "good.wav", "-f", "lavfi", "-i", f"{tone},volume=4dB", "-ac", "2"),
        "clipped": ff(d / "clipped.wav", "-f", "lavfi", "-i", f"{tone},volume=24dB", "-ac", "2"),
        "quiet": ff(d / "quiet.wav", "-f", "lavfi", "-i", f"{tone},volume=-12dB", "-ac", "2"),
        "mono22": ff(d / "mono22.wav", "-f", "lavfi", "-i", "sine=f=220:sample_rate=22050:duration=90,volume=4dB", "-ac", "1"),
        "low_mp3": ff(d / "low.mp3", "-f", "lavfi", "-i", f"{tone},volume=4dB", "-ac", "2", "-b:a", "128k"),
        "silences": ff(d / "silences.wav", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=15",
                       "-f", "lavfi", "-i", "sine=f=330:sample_rate=48000:duration=40,volume=4dB",
                       "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=35",
                       "-filter_complex", "[1]aformat=channel_layouts=stereo[s];[0][s][2]concat=n=3:v=0:a=1"),
        "silent": ff(d / "silent.wav", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=20"),
        "small_video": ff(d / "small.mp4", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=5", "-f", "lavfi", "-i",
                          "sine=f=440:sample_rate=48000:duration=5,volume=4dB", "-c:v", "libx264", "-preset", "ultrafast",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"),
        "art_ok": ff(d / "art.png", "-f", "lavfi", "-i", "color=c=black:s=1600x1600", "-frames:v", "1"),
        "art_small": ff(d / "small.png", "-f", "lavfi", "-i", "color=c=red:s=800x600", "-frames:v", "1"),
        "junk": (lambda p: (p.write_bytes(bytes(range(256)) * 800), str(p))[1])(d / "junk.wav"),
    }


def test_good_recording_passes(media):
    r = check("recording", media["good"], requested_minutes=1)
    assert r["status"] == "ok", r
    assert -20 < r["facts"]["lufs"] < -12 and r["facts"]["sample_rate"] == 48000 and r["facts"]["channels"] == 2


def test_problems_are_reported_in_plain_words(media):
    clip = check("recording", media["clipped"])
    assert clip["status"] == "warn" and any("clip" in p for p in clip["problems"]) and any("loud" in p.lower() for p in clip["problems"])
    assert any("quiet" in p for p in check("recording", media["quiet"])["problems"])
    m = check("recording", media["mono22"])["problems"]
    assert any("22.05 kHz" in p for p in m) and any("mono" in p for p in m)
    assert any("128 kbps" in p for p in check("recording", media["low_mp3"])["problems"])
    s = check("recording", media["silences"])["problems"]
    assert any("silence at the start" in p for p in s) and any("silence at the end" in p for p in s)
    assert check("recording", media["good"], requested_minutes=60)["problems"] == ["It runs 1.5 minutes; the set is booked for 60."]
    assert any("720" in p for p in check("recording", media["small_video"])["problems"])


def test_unusable_files_fail(media):
    assert check("recording", media["junk"])["status"] == "fail"
    silent = check("recording", media["silent"])
    assert silent["status"] == "fail" and any("silent" in p for p in silent["problems"])


def test_artwork(media):
    assert check("artwork", media["art_ok"])["status"] == "ok"
    small = check("artwork", media["art_small"])
    assert small["status"] == "warn" and len(small["problems"]) == 2


def test_vj_video_is_checked_for_picture_only(media, tmp_path):
    vj = ff(tmp_path / "vj.mp4", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=4", "-c:v", "libx264",
            "-preset", "ultrafast", "-pix_fmt", "yuv420p")                      # no sound at all: fine for a VJ
    r = check("recording", vj, picture_only=True)
    assert r["status"] == "ok" and r["facts"]["width"] == 1920 and r["facts"]["fps"] == 30
    r = check("recording", media["small_video"], picture_only=True)             # has sound: ignored, not a problem
    assert r["status"] == "warn" and any("640 × 360" in p for p in r["problems"])
    assert r["facts"]["sound_ignored"] and not any("sound" in p.lower() or "LUFS" in p for p in r["problems"])
    assert check("recording", media["good"], picture_only=True)["status"] == "fail"   # sound only: no picture
