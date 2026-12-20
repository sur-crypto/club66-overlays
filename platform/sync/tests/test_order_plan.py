"""Running order from the staff page: the pure planner (programme.order_plan), no database."""

import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from club66_sync.programme import PT, order_plan, set_name, set_slug, valid_source

SHOW = datetime(2026, 12, 18, 19, 0, tzinfo=PT)          # 7 PM Pacific
NOW = SHOW - timedelta(days=3)
EVENT = {"id": uuid4(), "starts_at": SHOW, "ends_at": None}


def reg(name, minutes=60, status="confirmed", fmt="prerecorded_mix"):
    return {"id": uuid4(), "stage_name": name, "requested_minutes": minutes, "status": status, "format": fmt}


def slot(r, start, minutes=60, source="live/artist-a", **kw):
    return {"id": uuid4(), "starts_at": start, "ends_at": start + timedelta(minutes=minutes), "source": source,
            "registration_id": r["id"] if r else None, "revision": 1, "actual_start": None, "actual_end": None,
            "title": None, "stage_name": r["stage_name"] if r else None, **kw}


def times(plan):
    return [(r["start"].astimezone(PT).strftime("%H:%M"), r["end"].astimezone(PT).strftime("%H:%M")) for r in plan["rows"]]


def plan(regs, slots=(), start=SHOW, gap=0, intermission=None, now=NOW, cancel=False, event=EVENT):
    return order_plan(event, regs, list(slots), start, gap, intermission, now, cancel)


def test_back_to_back_from_the_start_with_new_file_sources():
    p = plan([reg("Kerri Chandler", 60), reg("Honey Dijon", 45), reg("Ben UFO", 30)])
    assert not p["refusals"] and not p["warnings"]
    assert times(p) == [("19:00", "20:00"), ("20:00", "20:45"), ("20:45", "21:15")]
    assert [r["change"] for r in p["rows"]] == ["new"] * 3
    assert [r["source"] for r in p["rows"]] == ["file:kerri-chandler", "file:honey-dijon", "file:ben-ufo"]
    assert [r["position"] for r in p["rows"]] == [1, 2, 3] and p["end"] == SHOW + timedelta(minutes=135)


def test_gap_between_sets_and_a_later_start():
    p = plan([reg("A", 60), reg("B", 45), reg("C", 30)], start=SHOW + timedelta(minutes=30), gap=10)
    assert times(p) == [("19:30", "20:30"), ("20:40", "21:25"), ("21:35", "22:05")]
    assert "0 to 30" in plan([reg("A")], gap=31)["refusals"][0]
    assert plan([reg("A")], start=SHOW - timedelta(minutes=5))["refusals"]          # never before the show


def test_intermission_replaces_the_gap_after_its_position():
    p = plan([reg("A", 60), reg("B", 45), reg("C", 30)], gap=5, intermission=(1, 30))
    assert times(p) == [("19:00", "20:00"), ("20:30", "21:15"), ("21:20", "21:50")]
    assert p["intermission"]["after"] == 1 and p["intermission"]["start"] == SHOW + timedelta(minutes=60)
    assert plan([reg("A"), reg("B")], intermission=(2, 30))["refusals"]                # not after the last set
    assert plan([reg("A"), reg("B")], intermission=(1, 0))["refusals"]


def test_existing_slot_keeps_its_id_source_and_length():
    a, b = reg("Kerri Chandler", 60), reg("Honey Dijon", 60)
    sa = slot(a, SHOW + timedelta(hours=1), 45, "live/artist-a")                       # resized to 45 on Programme
    p = plan([a, b], [sa])
    first, second = p["rows"]
    assert first["slot_id"] == str(sa["id"]) and first["source"] == "live/artist-a" and first["change"] == "moved"
    assert (first["minutes"], first["old_start"]) == (45, sa["starts_at"])
    assert second["change"] == "new" and second["start"] == SHOW + timedelta(minutes=45)
    assert any("45 min" in w for w in p["warnings"])
    # Already at the planned time: unchanged; nothing at all to change is refused as a no-op.
    p = plan([a], [slot(a, SHOW, 60, "file:kept")])
    assert p["rows"][0]["change"] == "unchanged" and p["rows"][0]["source"] == "file:kept"
    assert "Nothing to save" in p["refusals"][0]


def test_slug_rule_is_deterministic_and_valid():
    assert set_slug("Kerri Chandler") == "kerri-chandler"
    assert set_slug("  --DJ Kóse & Friends!--  ") == "dj-k-se-friends"
    assert set_slug("Ben UFO (b2b) Joy O") == "ben-ufo-b2b-joy-o"
    assert set_slug("A__B..C") == "a-b-c" and set_slug("2manydjs") == "2manydjs"
    assert set_slug("東京") == "" and set_slug("DJ A") == set_slug("dj-a") == "dj-a"
    assert valid_source("music", "file:" + set_slug("Kerri Chandler"))
    # A name with no a-z or 0-9 gets a set name from its signup id: placeable, stable, and loadable by the set loader.
    tokyo = reg("東京")
    p = plan([tokyo])
    assert not p["refusals"] and p["rows"][0]["source"] == "file:set-" + str(tokyo["id"]).replace("-", "")[:12]
    assert set_name(tokyo) == set_name(dict(tokyo)) and valid_source("music", p["rows"][0]["source"])
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    import set_loader
    assert set_loader.set_name(p["rows"][0]["source"]) == p["rows"][0]["source"][5:]
    assert set_name(reg("Kerri Chandler")) == "kerri-chandler"                          # Latin names: unchanged
    p = plan([reg("DJ A"), reg("dj-a")])                                               # two sets, one file name
    assert any("file:dj-a" in m for m in p["refusals"])


def test_locked_slots_never_move():
    a, b = reg("A"), reg("B")
    now = SHOW + timedelta(minutes=30)
    on_air = slot(a, SHOW, 60, "live/artist-a", actual_start=SHOW)
    p = plan([b, a], [on_air], now=now)                                                 # A would have to move
    assert any("cannot move" in m for m in p["refusals"])
    imminent = slot(a, SHOW, 60)                                                       # starts in 30 seconds
    assert any("cannot move" in m for m in plan([b, a], [imminent], now=SHOW - timedelta(seconds=30))["refusals"])
    # Kept where it is, the started set is fine and the next one is planned after it.
    p = plan([a, b], [on_air], now=now)
    assert not p["refusals"] and [r["change"] for r in p["rows"]] == ["unchanged", "new"]
    # A new set in the past is refused too.
    assert any("has passed" in m for m in plan([reg("C")], now=SHOW + timedelta(hours=2))["refusals"])


def test_slots_not_in_the_order_are_refused_unless_cancelled():
    a, gone = reg("A"), reg("Gone")
    loop_slot = slot(None, SHOW + timedelta(hours=3), 30, "station:loop", title="Station loop")
    theirs = slot(gone, SHOW + timedelta(hours=2), 60, "file:gone")
    p = plan([a], [loop_slot, theirs])
    assert len(p["refusals"]) == 1 and "Gone" in p["refusals"][0] and "Station loop" in p["refusals"][0]
    assert not p["cancelled"]
    p = plan([a], [loop_slot, theirs], cancel=True)
    assert not p["refusals"]
    assert [x["name"] for x in p["cancelled"]] == ["Gone", "Station loop"]
    assert p["cancelled"][0]["registration_id"] == str(gone["id"])
    played = slot(gone, SHOW, 60, "file:gone", actual_start=SHOW, actual_end=SHOW + timedelta(hours=1))
    p = plan([a], [played], start=SHOW + timedelta(hours=2), now=SHOW + timedelta(hours=1, minutes=30), cancel=True)
    assert any("cannot be cancelled" in m for m in p["refusals"])


def test_overrun_refused_against_the_event_end_else_warned_after_eight_hours():
    ends = {**EVENT, "ends_at": SHOW + timedelta(hours=2)}
    assert not plan([reg("A", 60), reg("B", 60)], event=ends)["refusals"]
    p = plan([reg("A", 60), reg("B", 60)], gap=1, event=ends)
    assert any("past the show's end" in m for m in p["refusals"])
    long = [reg(f"Artist {i}", 120) for i in range(4)]
    assert not plan(long)["warnings"]                                                 # exactly 8 hours
    p = plan(long + [reg("One more", 30)])
    assert not p["refusals"] and any("8.5 hours" in w for w in p["warnings"])


def test_unconfirmed_and_live_signups_are_flagged():
    p = plan([reg("Review me", status="registered"), reg("Live act", fmt="live_av_set")])
    assert not p["refusals"]
    assert any("not confirmed" in w for w in p["warnings"]) and any("play live" in w for w in p["warnings"])
    assert plan([reg("Declined", status="declined")])["refusals"]
    assert plan([])["refusals"] and plan([reg("A")] * 2)["refusals"]


def test_sets_keep_their_length_across_the_clock_change():
    night = datetime(2026, 10, 31, 23, 30, tzinfo=PT)                             # clocks go back at 2 AM
    p = plan([reg("A", 120), reg("B", 120)], start=night, event={**EVENT, "starts_at": night},
             now=night - timedelta(days=1))
    assert [r["end"] - r["start"] for r in p["rows"]] == [timedelta(hours=2)] * 2
    assert p["rows"][1]["start"] == p["rows"][0]["end"] and p["end"] - night == timedelta(hours=4)
