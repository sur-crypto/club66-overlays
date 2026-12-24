"""Programme live states (UX addendum 03, Programming: planned vs actual, extension, overlap): programme.slot_states."""
from datetime import datetime, timedelta, timezone

from club66_sync.programme import slot_states

NOW = datetime(2026, 12, 24, 4, 0, tzinfo=timezone.utc)
m = lambda k: NOW + timedelta(minutes=k)


def slot(i, lane, a, b, a0=None, a1=None, name=None):
    return {"id": i, "lane": lane, "starts_at": m(a), "ends_at": m(b), "actual_start": a0, "actual_end": a1,
            "title": name or i, "stage_name": None, "source": "live/x"}


def test_what_aired_against_the_plan():
    st = slot_states([
        slot("early", "music", -120, -60, m(-120), m(-66)),          # ended 6 min early
        slot("late", "music", -60, -10, m(-55), m(-10)),             # started 5 min late, ended on time
        slot("over", "music", -10, -2, m(-10), None),                # still on, 2 min past its end ...
        slot("next", "music", -3, 30),                               # ... and so into the next slot, which has not started
        slot("gone", "visual", -90, -30),                            # never went out
        slot("onmin", "visual", -30, 20, m(-29.5), None),            # half a minute late: not reported
    ], NOW, {"music": {"held": "waiting for over to end"}})
    assert st["early"]["aired"] and st["early"]["early_min"] == 6 and "late_min" not in st["early"]
    assert st["late"]["late_min"] == 5 and "over_min" not in st["late"]
    assert st["over"]["on"] and st["over"]["over_min"] == 2 and st["over"]["actual_to"] == NOW
    assert st["over"]["into"] == {"name": "next", "starts_at": m(-3), "by_min": 3}
    assert st["next"]["waiting"] and st["next"]["held"] == "waiting for over to end"
    assert st["gone"]["missed"] and not st["gone"].get("aired")
    assert st["onmin"]["aired"] and "late_min" not in st["onmin"] and "into" not in st["onmin"]


def test_a_future_slot_has_no_state_and_lanes_never_mix():
    st = slot_states([slot("m", "music", 10, 70), slot("v", "visual", -5, 70, m(-5), None)], NOW, {})
    assert st["m"] == {"lane": "music", "name": "m"}
    assert st["v"]["aired"] and "into" not in st["v"]
