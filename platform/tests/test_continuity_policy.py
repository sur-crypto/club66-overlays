from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from club66_control.continuity import (
    Disposition, EngineSnapshot, Evidence, Policy, assess_manual_standby,
)

NOW = datetime(2026, 12, 19, 3, tzinfo=timezone.utc)
POLICY = Policy("event", 2, frozenset({"twitch", "mixcloud"}), ("file:standby",))
EVIDENCE = Evidence("event", 2, "file:standby", "asset-v2", "asset-v2",
                    True, True, frozenset({"twitch", "mixcloud"}),
                    NOW + timedelta(minutes=5), NOW, True, True)
ENGINE = EngineSnapshot("event", 2, frozenset({"twitch"}), False, frozenset(), NOW)

def check(policy=POLICY, evidence=EVIDENCE, engine=ENGINE, **kwargs):
    options = dict(now=NOW, operator_authorized=True, explicit_take=True, max_age_seconds=10)
    options.update(kwargs)
    return assess_manual_standby(policy, evidence, engine, **options)

def test_manual_take_is_advisory_only():
    assert check().disposition is Disposition.MANUAL_READY

@pytest.mark.parametrize("options", [
    {"explicit_take": False}, {"operator_authorized": False}, {"max_age_seconds": 0},
    {"engine": replace(ENGINE, stopped_latched=True)},
    {"engine": replace(ENGINE, killed_sources=frozenset({"file:standby"}))},
    {"engine": replace(ENGINE, acknowledged_revision=1)},
    {"engine": replace(ENGINE, active_destinations=frozenset())},
    {"engine": replace(ENGINE, active_destinations=frozenset({"other"}))},
    {"engine": replace(ENGINE, observed_at=NOW-timedelta(seconds=11))},
    {"evidence": replace(EVIDENCE, event_id="other")},
    {"evidence": replace(EVIDENCE, policy_revision=1)},
    {"evidence": replace(EVIDENCE, source="file:unknown")},
    {"evidence": replace(EVIDENCE, cleared_destinations=frozenset({"mixcloud"}))},
    {"evidence": replace(EVIDENCE, valid_until=NOW)},
    {"evidence": replace(EVIDENCE, observed_at=NOW+timedelta(seconds=1))},
    {"evidence": replace(EVIDENCE, technical_approved=False)},
    {"evidence": replace(EVIDENCE, rights_approved=False)},
    {"evidence": replace(EVIDENCE, registration_confirmed=False)},
    {"evidence": replace(EVIDENCE, locally_ready=False)},
    {"evidence": replace(EVIDENCE, staged_revision="asset-v1")},
    {"evidence": replace(EVIDENCE, asset_revision="")},
    {"now": NOW.replace(tzinfo=None)},
])
def test_fail_closed(options):
    assert check(**options).disposition is Disposition.BLOCK

def test_pilot_policy_rejects_automatic_standby_on_reconstruction():
    with pytest.raises(ValueError, match="forbidden"):
        replace(POLICY, automatic_standby=True)

def test_policy_rejects_duplicates():
    with pytest.raises(ValueError, match="Duplicate"):
        replace(POLICY, standby_sources=("file:standby", "file:standby"))

def test_all_active_destinations_must_be_cleared():
    engine = replace(ENGINE, active_destinations=frozenset({"twitch", "mixcloud"}))
    evidence = replace(EVIDENCE, cleared_destinations=frozenset({"twitch"}))
    assert check(engine=engine, evidence=evidence).disposition is Disposition.BLOCK
