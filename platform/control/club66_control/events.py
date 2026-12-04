"""Programme events and their lifecycle (spec §07)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum


class EventState(str, Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    READY = "ready"
    ON_AIR = "on_air"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TRANSITIONS: dict[EventState, set[EventState]] = {
    EventState.DRAFT: {EventState.SUBMITTED, EventState.CANCELLED},
    EventState.SUBMITTED: {EventState.APPROVED, EventState.DRAFT, EventState.CANCELLED},
    EventState.APPROVED: {EventState.SCHEDULED, EventState.CANCELLED},
    EventState.SCHEDULED: {EventState.READY, EventState.FAILED, EventState.CANCELLED, EventState.APPROVED},
    EventState.READY: {EventState.ON_AIR, EventState.SCHEDULED, EventState.FAILED, EventState.CANCELLED},
    EventState.ON_AIR: {EventState.COMPLETED, EventState.FAILED},
    EventState.COMPLETED: set(),
    EventState.FAILED: set(),
    EventState.CANCELLED: set(),
}


class SourceKind(str, Enum):
    LIVE = "live"
    RECORDED = "recorded"
    AUDIO_ONLY = "audio_only"
    CONTINUITY = "continuity"   # station IDs, loops, intermission


class ProgrammeClass(str, Enum):
    DJ = "dj"
    ORIGINALS = "originals"
    CLEARED = "cleared"
    STATION = "station"         # CLUB66-owned identity material


class VisualMode(str, Enum):
    ORIGINAL = "original"
    VISUAL_OVERRIDE = "visual_override"
    HYBRID = "hybrid"
    INTERMISSION = "intermission"


class IllegalTransition(ValueError):
    pass


@dataclass(frozen=True)
class ProgrammeEvent:
    id: str
    title: str
    start: datetime                 # timezone-aware UTC
    end: datetime
    source_kind: SourceKind
    programme_class: ProgrammeClass
    source_id: str                  # ingest path or media asset id
    fallback_id: str                # approved backup asset id
    visual_mode: VisualMode = VisualMode.ORIGINAL
    state: EventState = EventState.DRAFT
    operator: str | None = None
    technical_approved: bool = False
    rights_approved: bool = False

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("event times must be timezone-aware (store UTC)")
        if self.end <= self.start:
            raise ValueError("event must end after it starts")
        if self.source_kind is SourceKind.LIVE and self.end - self.start > timedelta(hours=12):
            raise ValueError("live slot longer than 12h is almost certainly a data error")

    def transition(self, to: EventState) -> "ProgrammeEvent":
        if to not in TRANSITIONS[self.state]:
            raise IllegalTransition(f"{self.state.value} -> {to.value}")
        if to is EventState.SCHEDULED and not (self.technical_approved and self.rights_approved):
            raise IllegalTransition("scheduling requires technical and rights approval")
        return replace(self, state=to)


def find_conflicts(events: list[ProgrammeEvent]) -> list[tuple[str, str]]:
    """Overlapping non-cancelled events on the single programme channel."""
    live = sorted(
        (e for e in events if e.state not in {EventState.CANCELLED, EventState.FAILED, EventState.DRAFT}),
        key=lambda e: e.start,
    )
    out = []
    for a, b in zip(live, live[1:]):
        if b.start < a.end:
            out.append((a.id, b.id))
    return out
