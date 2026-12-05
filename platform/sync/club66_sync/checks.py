"""Automatic technical checks on uploaded files (brief 05).

Runs ffprobe/ffmpeg on the stored file (read in place from private storage, never copied
to the portal's disk) and reports what a producer would check by ear and eye: format,
length against the requested set length, sample rate and channels, loudness (EBU R128
integrated loudness and true peak), long silence at the start or end, and for pictures
the size and shape. Results are advice for staff, who still approve sound and rights;
a file that cannot be decoded at all fails.
"""

from __future__ import annotations

import json
import re
import subprocess

AUDIO_RULES = {
    "min_rate": 44100,
    "loud_lufs": -6.0,          # louder than this: likely to be squashed or distorted on air
    "quiet_lufs": -20.0,        # quieter than this: will sound weak next to other sets
    "peak_dbtp": -1.0,          # true peak above -1 dBTP risks clipping after encoding (usual delivery spec)
    "silent_lufs": -60.0,       # at or below this the recording is effectively silent
    "lead_silence_s": 10.0,
    "tail_silence_s": 30.0,
    "min_mp3_kbps": 256,
}


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def _input(src: str, token: str | None) -> list[str]:
    # A bearer token for private storage goes in a header; it lives for minutes, on a server
    # that runs nothing else.
    return (["-headers", f"Authorization: Bearer {token}\r\n"] if token else []) + ["-i", src]


def probe(src: str, token: str | None = None) -> dict | None:
    r = _run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json",
              *(["-headers", f"Authorization: Bearer {token}\r\n"] if token else []), src], 120)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def audio_analysis(src: str, token: str | None, duration: float | None) -> dict:
    """One decode pass: integrated loudness, true peak, silences, decode errors."""
    r = _run(["ffmpeg", "-nostats", "-hide_banner", "-v", "info", *_input(src, token), "-vn",
              "-af", "silencedetect=noise=-50dB:d=3,ebur128=peak=true", "-f", "null", "-"],
             timeout=max(600, int((duration or 0) / 4) + 300))
    err = r.stderr
    out = {"decoded": r.returncode == 0}
    summary = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    m = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    out["lufs"] = float(m.group(1)) if m and m.group(1) != "-inf" else None
    m = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    out["true_peak_dbtp"] = float(m.group(1)) if m and m.group(1) != "-inf" else None
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [(float(a), float(b)) for a, b in re.findall(r"silence_end: (-?[\d.]+) \| silence_duration: ([\d.]+)", err)]
    out["lead_silence_s"] = round(ends[0][1], 1) if ends and starts and starts[0] <= 0.05 else 0.0
    # Silence running to the end of the file: either it never ends, or (newer ffmpeg) it is
    # closed at end of stream, ending at the file's duration.
    if starts and len(starts) > len(ends) and duration:
        out["tail_silence_s"] = round(duration - starts[-1], 1)
    elif ends and duration and abs(ends[-1][0] - duration) < 0.5 and not (len(ends) == 1 and out["lead_silence_s"]):
        out["tail_silence_s"] = round(ends[-1][1], 1)
    else:
        out["tail_silence_s"] = 0.0
    out["errors"] = len(re.findall(r"\b(Error|error while decoding|Invalid data)\b", err))
    return out


def check(kind: str, src: str, token: str | None = None, requested_minutes: int | None = None,
          picture_only: bool = False) -> dict:
    """Returns {"status": ok|warn|fail, "problems": [...], "facts": {...}}.

    picture_only: a guest VJ's file. Only the picture matters (any sound is never aired)."""
    info = probe(src, token)
    if info is None or not info.get("streams"):
        return {"status": "fail", "problems": ["The file could not be read. It may be damaged or not a supported format."],
                "facts": {}}
    streams = info["streams"]
    fmt = info.get("format", {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    video = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    duration = float(fmt.get("duration") or 0) or None
    facts = {"format": fmt.get("format_name"), "duration_s": round(duration, 1) if duration else None}
    problems, fail = [], False

    if kind == "artwork":
        if video is None:
            return {"status": "fail", "problems": ["This doesn't look like an image."], "facts": facts}
        w, h = int(video.get("width", 0)), int(video.get("height", 0))
        facts.update(width=w, height=h)
        if min(w, h) < 1400:
            problems.append(f"The image is {w} × {h}; at least 1400 × 1400 looks sharp everywhere.")
        if w and h and abs(w - h) / max(w, h) > 0.02:
            problems.append("The image isn't square; it may be cropped.")
        return {"status": "warn" if problems else "ok", "problems": problems, "facts": facts}

    if picture_only:
        if video is None:
            return {"status": "fail", "problems": ["No picture found in this file."], "facts": facts}
        w, h = int(video.get("width", 0)), int(video.get("height", 0))
        rate = video.get("avg_frame_rate") or "0/1"
        try:
            num, den = (int(x) for x in rate.split("/"))
            fps = round(num / den, 2) if den else None
        except ValueError:
            fps = None
        facts.update(width=w, height=h, fps=fps, codec=video.get("codec_name"))
        if min(w, h) < 720:
            problems.append(f"The picture is {w} × {h}; 1920 × 1080 (or at least 1280 × 720) looks sharp on air.")
        if w and h and abs(w / h - 16 / 9) > 0.05:
            problems.append("The picture isn't 16:9; it will be fitted with black bars.")
        if fps and fps < 24:
            problems.append(f"{fps} frames per second will look jerky; 25 or 30 is best.")
        if requested_minutes and duration and duration < requested_minutes * 60 * 0.5 and kind == "recording":
            problems.append(f"It runs {duration / 60:.0f} minutes; we'll loop it to fill the slot.")
        if audio is not None:
            facts["sound_ignored"] = True                  # said nowhere as a problem: it is simply not used
        return {"status": "warn" if problems else "ok", "problems": problems, "facts": facts}

    # Recordings
    if audio is None:
        return {"status": "fail", "problems": ["No sound found in this file."], "facts": facts}
    rate, ch = int(audio.get("sample_rate", 0) or 0), int(audio.get("channels", 0) or 0)
    facts.update(codec=audio.get("codec_name"), sample_rate=rate, channels=ch,
                 bitrate_kbps=round(int(audio.get("bit_rate") or fmt.get("bit_rate") or 0) / 1000) or None)
    if video is not None:
        facts.update(width=video.get("width"), height=video.get("height"), video_codec=video.get("codec_name"))
        if int(video.get("height", 0) or 0) < 720:
            problems.append(f"The picture is {video.get('width')} × {video.get('height')}; 1280 × 720 or larger is needed.")
    if rate and rate < AUDIO_RULES["min_rate"]:
        problems.append(f"Sample rate is {rate / 1000:g} kHz; please send 44.1 or 48 kHz.")
    if ch == 1:
        problems.append("The recording is mono; stereo is expected.")
    if audio.get("codec_name") == "mp3" and facts["bitrate_kbps"] and facts["bitrate_kbps"] < AUDIO_RULES["min_mp3_kbps"]:
        problems.append(f"The MP3 is {facts['bitrate_kbps']} kbps; 320 kbps (or WAV) keeps the quality.")
    if duration and requested_minutes:
        mins = duration / 60
        if mins < 0.8 * requested_minutes or mins > requested_minutes + 15:
            n = f"{mins:.1f}".rstrip("0").rstrip(".") if mins < 10 else f"{mins:.0f}"
            problems.append(f"It runs {n} minute{'' if n == '1' else 's'}; the set is booked for {requested_minutes}.")

    a = audio_analysis(src, token, duration)
    facts.update(lufs=a["lufs"], true_peak_dbtp=a["true_peak_dbtp"], lead_silence_s=a["lead_silence_s"],
                 tail_silence_s=a["tail_silence_s"])
    if not a["decoded"] or a["errors"] > 5:
        fail = True
        problems.append("Parts of the file could not be decoded; it may be damaged. Please export it again.")
    if a["lufs"] is None or a["lufs"] <= AUDIO_RULES["silent_lufs"]:
        fail = True
        problems.append("The recording appears to be silent.")
        a["lead_silence_s"] = a["tail_silence_s"] = 0.0          # said once, not three times
    else:
        if a["lufs"] > AUDIO_RULES["loud_lufs"]:
            problems.append(f"Very loud ({a['lufs']:.1f} LUFS); a little less limiting will sound better on air.")
        elif a["lufs"] < AUDIO_RULES["quiet_lufs"]:
            problems.append(f"Quite quiet ({a['lufs']:.1f} LUFS); it will sound weak next to other sets.")
    if a["true_peak_dbtp"] is not None and a["true_peak_dbtp"] > AUDIO_RULES["peak_dbtp"]:
        problems.append(f"Peaks reach {a['true_peak_dbtp']:+.1f} dBTP and may clip on air; please leave at least 1 dB of headroom.")
    if a["lead_silence_s"] > AUDIO_RULES["lead_silence_s"]:
        problems.append(f"{a['lead_silence_s']:.0f} seconds of silence at the start.")
    if a["tail_silence_s"] > AUDIO_RULES["tail_silence_s"]:
        problems.append(f"{a['tail_silence_s']:.0f} seconds of silence at the end.")
    status = "fail" if fail else ("warn" if problems else "ok")
    return {"status": status, "problems": problems, "facts": facts}
