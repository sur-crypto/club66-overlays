"""Programme live states (UX addendum 03, Programming: planned vs actual, extension, overlap): programme.slot_states.
On air means seen on the bus with the engine still carrying the slot, not the schedule's current slot (review, 24 Dec)."""
from datetime import datetime, timedelta, timezone

from club66_sync.programme import carrying, on_bus_as, slot_states

NOW = datetime(2026, 12, 24, 4, 0, tzinfo=timezone.utc)
m = lambda k: NOW + timedelta(minutes=k)


def slot(i, lane, a, b, a0=None, a1=None, name="", source=None):
    return {"id": i, "lane": lane, "starts_at": m(a), "ends_at": m(b), "actual_start": a0, "actual_end": a1, "revision": 1,
            "title": name if name != "" else i, "stage_name": None, "source": source or f"live/{i}"}


AIR = lambda **bus: {"stopped": False, **bus}


def test_closed_sets_against_the_plan():
    st = slot_states([
        slot("early", "music", -120, -60, m(-120), m(-66)),          # ended 6 min early
        slot("late", "music", -60, -10, m(-55), m(-10)),             # seen 5 min late, ended on time
        slot("onmin", "visual", -30, 20, m(-29.5), m(19.5)),         # half a minute either way: nothing said
        slot("gone", "visual", 20, 30),
    ], m(40), {}, None)
    assert st["early"]["early_min"] == 6 and "late_min" not in st["early"] and not st["early"].get("on")
    assert st["late"]["late_min"] == 5 and "over_min" not in st["late"]
    assert st["onmin"]["aired"] and not ({"late_min", "early_min", "over_min", "into"} & set(st["onmin"]))
    assert st["gone"]["missed"]


def test_running_over_is_said_only_while_seen_on_air():
    rows = [slot("over", "music", -10, -2, m(-10)), slot("next", "music", -2, 30)]
    tl = {"music": {"applied": "over:1", "held": "engine in Manual", "current": {"id": "next"}}}   # Extend: Manual
    st = slot_states(rows, NOW, tl, AIR(audio="live/over"))
    assert st["over"]["on"] and st["over"]["over_min"] == 2 and st["over"]["actual_to"] == NOW
    assert st["over"]["into"] == {"name": "next", "source": "live/next", "starts_at": m(-2), "by_min": 2}
    assert st["next"]["waiting"] and st["next"]["held"] == "engine in Manual" and not st["next"].get("on")
    # The same, but the bus no longer carries it (or output stopped, or no telemetry): its end was not seen.
    for tel, reporting in ((AIR(audio="safe:silence"), True), ({"stopped": True, "audio": "live/over"}, True), (None, False)):
        st = slot_states(rows, NOW, tl, tel)["over"]
        assert st["unseen"] and st["reporting"] is reporting and st["actual_to"] == m(-2)
        assert not ({"on", "over_min", "into"} & set(st))


def test_the_last_slot_of_a_show_is_not_running_over_for_good():
    st = slot_states([slot("last", "music", -60 * 24 * 30, -60 * 24 * 30 + 60, m(-60 * 24 * 30))], NOW, {"music": {"applied": "none"}},
                     AIR(audio="station:loop"))["last"]
    assert st["unseen"] and "over_min" not in st and st["actual_to"] == m(-60 * 24 * 30 + 60)


def test_into_needs_a_full_minute_and_stays_in_its_lane():
    st = slot_states([slot("a", "music", 0, 60, m(0), m(65.5)), slot("b", "music", 65, 120),
                      slot("v", "visual", 0, 50, m(0), m(80)), slot("m2", "music", 120, 150)], m(200), {}, None)
    assert st["a"]["over_min"] == 5 and "into" not in st["a"]            # 30 s into b: not reported as "0 min"
    assert st["v"]["over_min"] == 30 and "into" not in st["v"]            # music slots are another lane
    assert "into" not in st["b"]


def test_untitled_slots_keep_their_source_for_the_label():
    st = slot_states([slot("x", "visual", -30, -5, m(-30), m(0), name=None, source="visual:collection:calm"),
                      slot("y", "visual", -5, 30, name=None, source="visual:auto")], NOW, {}, None)
    assert st["x"]["name"] is None and st["x"]["source"] == "visual:collection:calm"
    assert st["x"]["into"]["name"] is None and st["x"]["into"]["source"] == "visual:auto"


def test_carrying_reads_the_bus_and_the_engine():
    v = slot("v1", "visual", -5, 30, m(-5), source="visual:collection:calm")
    assert on_bus_as("visual", "visual:collection:calm") == "visual:player" and on_bus_as("music", "visual:auto") == "visual:auto"
    assert carrying(v, {"visual": {"applied": "v1:1"}}, AIR(video="visual:player"))
    assert not carrying(v, {"visual": {"applied": "gap:none"}}, AIR(video="visual:player"))   # a gap plays the same bus
    assert not carrying(v, {"visual": {"applied": "v1:1"}}, {"video": "visual:player", "stopped": True})
    assert not carrying(v, {"visual": {"applied": "v1:1"}}, None)
