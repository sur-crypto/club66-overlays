"""Pilot continuity policy: validation only, never emits playout commands.

A configured standby is not a cleared or staged source. The engine adapter must
supply fresh, authoritative evidence and recheck immediately before manual Take.
The engine remains responsible for Stop, Kill, Dump and manual-mode enforcement.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

class Disposition(str, Enum):
    BLOCK = "blocked"
    MANUAL_READY = "manual_ready"

@dataclass(frozen=True)
class Policy:
    event_id: str
    revision: int
    destinations: frozenset[str]
    standby_sources: tuple[str, ...]
    automatic_standby: bool = False

    def __post_init__(self):
        if self.automatic_standby is not False:
            raise ValueError("Automatic standby is forbidden for this pilot")
        if not self.event_id or self.revision < 1 or not self.destinations:
            raise ValueError("Event, positive revision and destination scope required")
        if any(not s.strip() for s in self.standby_sources):
            raise ValueError("Empty standby source")
        if len(set(self.standby_sources)) != len(self.standby_sources):
            raise ValueError("Duplicate standby source")

@dataclass(frozen=True)
class Evidence:
    event_id: str
    policy_revision: int
    source: str
    asset_revision: str
    staged_revision: str
    technical_approved: bool
    rights_approved: bool
    cleared_destinations: frozenset[str]
    valid_until: datetime
    observed_at: datetime
    locally_ready: bool
    registration_confirmed: bool

@dataclass(frozen=True)
class EngineSnapshot:
    event_id: str
    acknowledged_revision: int
    active_destinations: frozenset[str]
    stopped_latched: bool
    killed_sources: frozenset[str]
    observed_at: datetime

@dataclass(frozen=True)
class Decision:
    disposition: Disposition
    reason: str

def assess_manual_standby(
    policy: Policy,
    evidence: Evidence,
    engine: EngineSnapshot,
    *,
    now: datetime,
    operator_authorized: bool,
    explicit_take: bool,
    max_age_seconds: int,
) -> Decision:
    """Fail closed. A positive result is advisory, not an engine command or ack.

    The caller supplies an approved freshness threshold from rehearsal; no
    unmeasured production timing assumptions are embedded here.
    """
    def blocked(reason):
        return Decision(Disposition.BLOCK, reason)

    times = (now, evidence.valid_until, evidence.observed_at, engine.observed_at)
    if any(t.tzinfo is None or t.utcoffset() is None for t in times):
        return blocked("timezone-aware evidence required")
    if max_age_seconds <= 0:
        return blocked("invalid freshness threshold")
    if engine.stopped_latched:
        return blocked("output stopped; standby cannot resume it")
    if evidence.source in engine.killed_sources:
        return blocked("source killed; separate reauthorization required")
    if not operator_authorized or not explicit_take:
        return blocked("explicit authorized operator take required")
    if not (policy.event_id == evidence.event_id == engine.event_id):
        return blocked("event mismatch")
    if not (policy.revision == evidence.policy_revision == engine.acknowledged_revision):
        return blocked("policy not acknowledged at this revision")
    if evidence.source not in policy.standby_sources:
        return blocked("source absent from approved standby roster")
    if not engine.active_destinations or not (
        engine.active_destinations <= policy.destinations
        and engine.active_destinations <= evidence.cleared_destinations
    ):
        return blocked("destination scope not cleared")
    if now >= evidence.valid_until:
        return blocked("rights evidence expired")
    for observed in (evidence.observed_at, engine.observed_at):
        age = (now - observed).total_seconds()
        if not 0 <= age <= max_age_seconds:
            return blocked("stale or future-dated readiness evidence")
    if not (evidence.technical_approved and evidence.rights_approved
            and evidence.registration_confirmed):
        return blocked("technical, rights or registration approval missing")
    if (not evidence.locally_ready or not evidence.asset_revision
            or evidence.asset_revision != evidence.staged_revision):
        return blocked("approved asset revision not staged locally")
    return Decision(Disposition.MANUAL_READY, "eligible for operator take; engine must revalidate")
