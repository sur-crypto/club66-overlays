"""Rights matrix: event x destination x use -> approved | blocked | pending (spec §11, §11A).

Fails closed: no grant, an expired grant, or a destination policy that does not
permit the format all resolve to BLOCKED. Any explicit block wins over grants.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .events import ProgrammeClass, ProgrammeEvent, SourceKind


class Use(str, Enum):
    LIVE = "live"
    RECORDING = "recording"           # prerecorded rebroadcast
    VISUALS = "visuals"
    ARCHIVE = "archive"               # VOD / public archive
    CLIP = "clip"
    SPONSORED_PLACEMENT = "sponsored_placement"
    INDEPENDENT_DISTRIBUTION = "independent_distribution"


class Decision(str, Enum):
    APPROVED = "approved"
    BLOCKED = "blocked"
    PENDING = "pending"


@dataclass(frozen=True)
class RightsGrant:
    event_id: str
    destination: str
    use: Use
    status: Decision
    basis: str                        # e.g. "artist release 2026-12-01", "Twitch DJ Program"
    rights_holder: str
    evidence_uri: str
    approval_owner: str
    valid_from: datetime
    valid_until: datetime | None = None
    territory: str = "worldwide"


@dataclass(frozen=True)
class DestinationPolicy:
    """What a destination allows by programme class and source kind, before grants.

    Starting values encode §11/§11A conservatively; the director must confirm them
    (spec §14) and they live in configuration, not code, in production.
    """

    destination: str
    allowed: frozenset[tuple[ProgrammeClass, SourceKind]]
    sponsored_ok: bool = False
    archive_ok: bool = False


TWITCH = DestinationPolicy(
    destination="twitch",
    allowed=frozenset({
        # DJ Program covers eligible *live* DJ performance only.
        (ProgrammeClass.DJ, SourceKind.LIVE),
        (ProgrammeClass.ORIGINALS, SourceKind.LIVE),
        (ProgrammeClass.ORIGINALS, SourceKind.RECORDED),
        (ProgrammeClass.ORIGINALS, SourceKind.AUDIO_ONLY),
        (ProgrammeClass.CLEARED, SourceKind.LIVE),
        (ProgrammeClass.CLEARED, SourceKind.RECORDED),
        (ProgrammeClass.STATION, SourceKind.CONTINUITY),
    }),
    sponsored_ok=True,   # placement/callouts only, with branded-content disclosure
    archive_ok=False,
)

MIXCLOUD = DestinationPolicy(
    destination="mixcloud",
    allowed=frozenset({
        (ProgrammeClass.DJ, SourceKind.LIVE),
        (ProgrammeClass.DJ, SourceKind.RECORDED),
        (ProgrammeClass.DJ, SourceKind.AUDIO_ONLY),
        (ProgrammeClass.ORIGINALS, SourceKind.LIVE),
        (ProgrammeClass.ORIGINALS, SourceKind.RECORDED),
        (ProgrammeClass.STATION, SourceKind.CONTINUITY),
    }),
    sponsored_ok=False,  # needs written commercial clearance from Mixcloud first
)

DEFAULT_POLICIES = {p.destination: p for p in (TWITCH, MIXCLOUD)}


def _use_for(event: ProgrammeEvent) -> Use:
    return Use.LIVE if event.source_kind is SourceKind.LIVE else Use.RECORDING


def resolve(
    event: ProgrammeEvent,
    destination: str,
    use: Use,
    grants: list[RightsGrant],
    at: datetime,
    policies: dict[str, DestinationPolicy] = DEFAULT_POLICIES,
) -> tuple[Decision, str]:
    policy = policies.get(destination)
    if policy is None:
        return Decision.BLOCKED, f"no policy for destination {destination}"
    if (event.programme_class, event.source_kind) not in policy.allowed:
        return Decision.BLOCKED, (
            f"{destination} policy does not permit {event.programme_class.value}/{event.source_kind.value}"
        )
    if use is Use.SPONSORED_PLACEMENT and not policy.sponsored_ok:
        return Decision.BLOCKED, f"{destination} sponsored output not cleared"
    if use in {Use.ARCHIVE, Use.CLIP} and not policy.archive_ok:
        return Decision.BLOCKED, f"{destination} automatic archive/clips disabled"

    # Station material is CLUB66-owned; it still needs grants for third-party footage,
    # which is modelled on the media asset, not the event.
    if event.programme_class is ProgrammeClass.STATION:
        return Decision.APPROVED, "station-owned continuity"

    relevant = [g for g in grants if g.event_id == event.id and g.destination == destination and g.use == use]
    if any(g.status is Decision.BLOCKED for g in relevant):
        return Decision.BLOCKED, "explicitly blocked"
    current = [
        g for g in relevant
        if g.valid_from <= at and (g.valid_until is None or at < g.valid_until)
    ]
    if any(g.status is Decision.APPROVED for g in current):
        return Decision.APPROVED, next(g.basis for g in current if g.status is Decision.APPROVED)
    if any(g.status is Decision.PENDING for g in current):
        return Decision.PENDING, "awaiting approval"
    if relevant:
        return Decision.BLOCKED, "grant expired or not yet valid"
    return Decision.BLOCKED, "no rights grant (fail closed)"


def eligible_for_air(event, destination, grants, at, policies=DEFAULT_POLICIES) -> tuple[bool, str]:
    decision, why = resolve(event, destination, _use_for(event), grants, at, policies)
    return decision is Decision.APPROVED, why
