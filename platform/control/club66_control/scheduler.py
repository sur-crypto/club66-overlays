"""Scheduler tick (spec §07).

`plan()` is a pure function: given the clock, the published schedule and which
phases have already been executed, it returns the actions due now. Each action
has a stable key so a restarted scheduler that replays a tick does not repeat
work (idempotent), and the engine also dedupes by idempotency key.

The scheduler never issues safety commands, and the engine rejects its on-air
commands while an operator holds MANUAL mode.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .events import EventState, ProgrammeEvent, VisualMode

ALERT_LEAD = timedelta(minutes=15)
PREPARE_LEAD = timedelta(minutes=1)


@dataclass(frozen=True)
class Action:
    key: str                     # idempotency key, also used as engine command key
    kind: str                    # alert | test_source | prepare | take | select_audio | select_video | continuity
    event_id: str | None
    source: str | None = None
    message: str = ""


@dataclass
class Context:
    now: datetime
    events: list[ProgrammeEvent]
    done: set[str]                                   # action keys already executed
    source_ready: dict[str, bool] = field(default_factory=dict)
    eligible: dict[str, bool] = field(default_factory=dict)   # event_id -> rights eligibility
    held: set[str] = field(default_factory=set)      # event ids an operator is holding/extending
    visual_for: dict[str, str] = field(default_factory=dict)  # event_id -> visual playlist source
    continuity_source: str = "station:loop"


def _due(ctx: Context, key: str) -> bool:
    return key not in ctx.done


def plan(ctx: Context) -> list[Action]:
    acts: list[Action] = []
    active = [e for e in ctx.events if e.state not in {EventState.CANCELLED, EventState.FAILED, EventState.DRAFT}]
    active.sort(key=lambda e: e.start)

    for e in active:
        # T-15: warn operator and test the source.
        if e.start - ALERT_LEAD <= ctx.now < e.start and _due(ctx, f"{e.id}:t15"):
            acts.append(Action(f"{e.id}:t15", "alert", e.id, message=f"{e.title} starts in 15 min"))
            acts.append(Action(f"{e.id}:t15:test", "test_source", e.id, e.source_id))

        # T-1: arm the selected input and its fallback.
        if e.start - PREPARE_LEAD <= ctx.now < e.start and _due(ctx, f"{e.id}:t1"):
            acts.append(Action(f"{e.id}:t1", "prepare", e.id, e.source_id))
            acts.append(Action(f"{e.id}:t1:fallback", "prepare", e.id, e.fallback_id))

        # Boundary: take only ready + eligible sources; otherwise the approved backup.
        if e.start <= ctx.now < e.end and _due(ctx, f"{e.id}:take"):
            ok = (
                e.state is EventState.READY
                and ctx.eligible.get(e.id, False)
                and ctx.source_ready.get(e.source_id, False)
            )
            if ok:
                acts.extend(_take(e, ctx))
            else:
                acts.append(Action(f"{e.id}:take", "take", e.id, e.fallback_id, "fallback: source not ready/eligible"))
                acts.append(Action(f"{e.id}:take:alert", "alert", e.id,
                                   message=f"{e.title}: started approved backup"))

    # End of slot: continuity unless held or the next slot starts now.
    for e in active:
        if ctx.now >= e.end and e.id not in ctx.held and _due(ctx, f"{e.id}:end"):
            next_starts = any(o.start <= ctx.now < o.end for o in active if o.id != e.id)
            if not next_starts:
                acts.append(Action(f"{e.id}:end", "continuity", e.id, ctx.continuity_source))
            else:
                acts.append(Action(f"{e.id}:end", "noop", e.id, message="next slot takes over"))
    return acts


def _take(e: ProgrammeEvent, ctx: Context) -> list[Action]:
    if e.visual_mode is VisualMode.ORIGINAL:
        return [Action(f"{e.id}:take", "take", e.id, e.source_id)]
    visual = ctx.visual_for.get(e.id, ctx.continuity_source)
    return [
        Action(f"{e.id}:take", "select_audio", e.id, e.source_id),
        Action(f"{e.id}:take:video", "select_video", e.id, visual),
    ]
