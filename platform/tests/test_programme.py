"""Event lifecycle, rights matrix and scheduler — AT-02, AT-04, AT-08, AT-12 (logic level)."""

from datetime import datetime, timedelta, timezone

import pytest

from club66_control.events import (
    EventState, IllegalTransition, ProgrammeClass, ProgrammeEvent, SourceKind, VisualMode, find_conflicts,
)
from club66_control.rights import Decision, RightsGrant, Use, eligible_for_air, resolve
from club66_control.scheduler import Context, plan

T0 = datetime(2026, 12, 12, 2, 0, tzinfo=timezone.utc)  # Fri 18:00 Pacific


def ev(id="e1", start=T0, hours=1, kind=SourceKind.LIVE, cls=ProgrammeClass.DJ, state=EventState.READY, **kw):
    return ProgrammeEvent(
        id=id, title=id, start=start, end=start + timedelta(hours=hours), source_kind=kind,
        programme_class=cls, source_id=f"live/{id}", fallback_id="asset:backup", state=state, **kw,
    )


def grant(event_id="e1", use=Use.LIVE, status=Decision.APPROVED, until=None, dest="twitch"):
    return RightsGrant(event_id, dest, use, status, "artist release", "Artist", "s3://evidence", "director",
                       valid_from=T0 - timedelta(days=30), valid_until=until)


# ------------------------------------------------------------------ lifecycle
def test_naive_times_rejected():
    with pytest.raises(ValueError):
        ev(start=datetime(2026, 12, 12, 18, 0))


def test_cannot_schedule_without_both_approvals():
    e = ev(state=EventState.APPROVED)
    with pytest.raises(IllegalTransition):
        e.transition(EventState.SCHEDULED)
    ok = ProgrammeEvent(**{**e.__dict__, "technical_approved": True, "rights_approved": True})
    assert ok.transition(EventState.SCHEDULED).state is EventState.SCHEDULED


def test_conflicts():
    assert find_conflicts([ev("a"), ev("b", start=T0 + timedelta(minutes=30))]) == [("a", "b")]
    assert find_conflicts([ev("a"), ev("b", start=T0 + timedelta(hours=1))]) == []


# ------------------------------------------------------------------ rights
def test_rights_fail_closed():
    assert resolve(ev(), "twitch", Use.LIVE, [], T0)[0] is Decision.BLOCKED
    assert resolve(ev(), "unknown-dest", Use.LIVE, [grant()], T0)[0] is Decision.BLOCKED


def test_rights_expiry_and_explicit_block():
    assert resolve(ev(), "twitch", Use.LIVE, [grant(until=T0 - timedelta(minutes=1))], T0)[0] is Decision.BLOCKED
    assert resolve(ev(), "twitch", Use.LIVE, [grant(), grant(status=Decision.BLOCKED)], T0)[0] is Decision.BLOCKED
    assert resolve(ev(), "twitch", Use.LIVE, [grant(status=Decision.PENDING)], T0)[0] is Decision.PENDING
    assert resolve(ev(), "twitch", Use.LIVE, [grant()], T0)[0] is Decision.APPROVED


def test_twitch_blocks_prerecorded_dj_sets_even_with_grant():
    rec = ev(kind=SourceKind.RECORDED)
    ok, why = eligible_for_air(rec, "twitch", [grant(use=Use.RECORDING)], T0)
    assert not ok and "policy" in why
    # Same set as Originals is permitted with a grant.
    orig = ev(kind=SourceKind.RECORDED, cls=ProgrammeClass.ORIGINALS)
    assert eligible_for_air(orig, "twitch", [grant(use=Use.RECORDING)], T0)[0]


def test_destination_specific_commercial_and_archive():
    assert resolve(ev(), "mixcloud", Use.SPONSORED_PLACEMENT, [grant(dest="mixcloud", use=Use.SPONSORED_PLACEMENT)], T0)[0] is Decision.BLOCKED
    assert resolve(ev(), "twitch", Use.ARCHIVE, [grant(use=Use.ARCHIVE)], T0)[0] is Decision.BLOCKED


# ------------------------------------------------------------------ scheduler
def ctx(now, events, **kw):
    kw.setdefault("done", set())
    return Context(now=now, events=events, **kw)


def test_t15_and_t1_phases():
    e = ev()
    acts = plan(ctx(T0 - timedelta(minutes=14), [e]))
    assert {a.kind for a in acts} == {"alert", "test_source"}
    acts = plan(ctx(T0 - timedelta(seconds=30), [e]))
    assert {a.source for a in acts if a.kind == "prepare"} == {"live/e1", "asset:backup"}


def test_take_ready_eligible_source_at_boundary():
    acts = plan(ctx(T0, [ev()], source_ready={"live/e1": True}, eligible={"e1": True}))
    assert [(a.kind, a.source) for a in acts] == [("take", "live/e1")]


@pytest.mark.parametrize("ready,eligible,state", [
    (False, True, EventState.READY),
    (True, False, EventState.READY),
    (True, True, EventState.SCHEDULED),
])
def test_fallback_when_not_ready_or_eligible(ready, eligible, state):
    acts = plan(ctx(T0, [ev(state=state)], source_ready={"live/e1": ready}, eligible={"e1": eligible}))
    take = next(a for a in acts if a.key == "e1:take")
    assert take.source == "asset:backup"
    assert any(a.kind == "alert" for a in acts)


def test_visual_override_routes_audio_and_video_separately():
    e = ev(visual_mode=VisualMode.VISUAL_OVERRIDE, kind=SourceKind.AUDIO_ONLY, cls=ProgrammeClass.ORIGINALS)
    acts = plan(ctx(T0, [e], source_ready={"live/e1": True}, eligible={"e1": True}, visual_for={"e1": "playlist:night"}))
    assert [(a.kind, a.source) for a in acts] == [("select_audio", "live/e1"), ("select_video", "playlist:night")]


def test_end_fills_continuity_unless_held_or_next_slot_starts():
    a, b = ev("a"), ev("b", start=T0 + timedelta(hours=1))
    at_end = T0 + timedelta(hours=1)
    c = ctx(at_end, [a, b], done={"a:take", "a:t15", "a:t15:test", "a:t1", "a:t1:fallback"})
    assert next(x for x in plan(c) if x.key == "a:end").kind == "noop"

    solo = ctx(at_end, [a], done={"a:take"})
    assert next(x for x in plan(solo) if x.key == "a:end").kind == "continuity"

    held = ctx(at_end, [a], done={"a:take"}, held={"a"})
    assert not any(x.key == "a:end" for x in plan(held))


def test_replayed_tick_is_idempotent():
    c = ctx(T0, [ev()], source_ready={"live/e1": True}, eligible={"e1": True})
    first = plan(c)
    c.done |= {a.key for a in first}
    assert plan(c) == []
