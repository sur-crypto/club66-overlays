"""Running order fitted to the sets' real lengths (Director, 17 Dec): next half-minute, at least 15 s of card."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from fit_timetable import fit, next_mark  # noqa: E402

PT = timezone(timedelta(hours=-8))


def slot(name, h, m=0):
    s = datetime(2026, 12, 18, h, m, tzinfo=PT) if h >= 12 else datetime(2026, 12, 19, h, m, tzinfo=PT)
    return {"id": name, "source": f"file:{name}", "starts_at": s, "ends_at": s + timedelta(hours=1), "name": name}


def hms(t):
    return t.astimezone(PT).strftime("%H:%M:%S")


def test_director_example():
    # Principleasure 59:47, PXCLB 58:33, Rubnoise 65:29 (the files of 16 Dec)
    rows = fit([slot("principleasure", 23), slot("pxclb", 0), slot("rubnoise", 1)],
               {"principleasure": 3587.27, "pxclb": 3512.99, "rubnoise": 3929.31})
    assert [hms(r["start"]) for r in rows] == ["23:00:00", "00:00:30", "00:59:30"]
    assert all(15 <= r["card_s"] <= 45 for r in rows)
    # a set's slot ends 3-4 s after its file (never cut by the clock); the intermission slot fills the rest
    assert all(3 <= (r["end"] - r["file_end"]).total_seconds() < 4 for r in rows)
    assert all(a["gap"] == (a["end"], b["start"]) for a, b in zip(rows, rows[1:]))
    assert rows[-1]["gap"] is None and hms(rows[-1]["end"]) == "02:05:03"


def test_marks_and_minimum_card():
    t = datetime(2026, 12, 18, 20, 0, 0, tzinfo=timezone.utc)
    assert next_mark(t) == t and next_mark(t + timedelta(seconds=1)) == t + timedelta(seconds=30)
    # a file ending 10 s before a mark gets the next mark, so the card is never under 15 s
    rows = fit([slot("a", 19), slot("b", 20)], {"a": 3600 - 10, "b": 60})
    assert hms(rows[1]["start"]) == "20:00:30" and rows[0]["card_s"] == 40
    assert hms(rows[0]["end"]) == "19:59:53" and hms(rows[0]["gap"][1]) == "20:00:30"


def test_missing_file_refused():
    with pytest.raises(ValueError, match="file:b"):
        fit([slot("a", 19), slot("b", 20)], {"a": 3600})
