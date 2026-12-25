"""The Next set card says what the next set is (Live / Recorded / Archive), from the running order.

Found in the 11 Dec dry run: over Starting soon the card for a prerecorded set read "TYPE: LIVE" because the
Next set card was always drawn as live. All TWO YEARS sets are prerecorded.
"""
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
from club66_engine.playout import Worker  # noqa: E402


def worker(slots, audio_bus="safe:silence", sources=None):
    w = SimpleNamespace(next_override=None, engine=SimpleNamespace(state=SimpleNamespace(audio_bus=audio_bus)),
                        timeline=SimpleNamespace(slots=slots), sources=sources or {})
    w._slot_kind = lambda slot: Worker._slot_kind(w, slot)
    return w


def slot(name, source, start, fmt=None):
    return {"lane": "music", "name": name, "source": source, "start": start, "end": start + 660, "format": fmt}


def test_recorded_set_is_recorded():
    now = time.time()
    w = worker([slot("hurricane richard", "file:mock-c", now + 600, "exclusive_recorded")])
    assert Worker._next_info(w)["kind"] == "recorded"


def test_live_and_archive_formats():
    now = time.time()
    assert Worker._next_info(worker([slot("a", "live/artist-a", now + 60, "remote_live")]))["kind"] == "live"
    assert Worker._next_info(worker([slot("a", "file:x", now + 60, "archive_recorded")]))["kind"] == "archive"


def test_current_slot_off_air_keeps_its_type():
    now = time.time()
    w = worker([slot("hurricane richard", "file:mock-c", now - 60, "exclusive_recorded")], audio_bus="station:starting")
    info = Worker._next_info(w)
    assert info["at"] is None and info["kind"] == "recorded"


def test_without_format_a_file_source_is_recorded():
    now = time.time()
    w = worker([slot("x", "file:mock-a", now + 60)], sources={"file:mock-a": SimpleNamespace(kind="file")})
    assert Worker._next_info(w)["kind"] == "recorded"


def test_operator_entry_unchanged():
    w = worker([])
    w.next_override = {"name": "Someone", "at": None}
    assert Worker._next_info(w) == {"name": "Someone", "at": None}


def test_station_screens_are_never_next():
    """18 Dec: titled intermission and end slots sat between sets; Up next must skip them and name the next set."""
    now = time.time()
    w = worker([slot("Intermission", "station:loop", now + 30), slot("Jackie C", "file:jackie-c", now + 65, "exclusive_recorded"),
                slot("Thank you", "station:end", now + 4000)])
    info = Worker._next_info(w)
    assert info["name"] == "Jackie C" and info["at"] == now + 65
    only_end = worker([slot("Thank you", "station:end", now + 120)])
    assert Worker._next_info(only_end) is None


def test_station_screen_on_air_now_is_not_the_current_set():
    now = time.time()
    w = worker([slot("Intermission", "station:loop", now - 10), slot("Rubnoise", "file:rubnoise", now + 20, "exclusive_recorded")],
               audio_bus="station:loop")
    assert Worker._next_info(w)["name"] == "Rubnoise"
