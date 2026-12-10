"""Offline preflight regression; no media or external services needed."""
import hashlib
import base64
from pathlib import Path
from uuid import uuid4
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from recording_preflight import verify


@pytest.fixture
def case(tmp_path):
    original, staged = tmp_path / "approved.wav", tmp_path / "staged.wav"
    data = b"synthetic approved bytes"
    original.write_bytes(data)
    staged.write_bytes(data)
    event = str(uuid4())
    snapshot = {
        "id": str(uuid4()), "registration_id": str(uuid4()), "event_id": event,
        "registration_status": "confirmed", "kind": "recording", "status": "received",
        "technical_status": "approved", "rights_status": "approved", "rights_live": True,
        "version": 2, "size_bytes": len(data), "md5": base64.b64encode(hashlib.md5(data).digest()).decode(),
        "object_name": "events/test/approved-v2.wav", "reviewed_at": "2026-12-09T12:00:00+00:00",
        "reviewed_by": "reviewer", "staff_uploaded_by": "operator",
        "permission_evidence": "synthetic permission record", "asset_provenance": "synthetic original",
        "destination_scope": "test-destination",
    }
    kwargs = dict(source="file:artist-a", destination="test-destination", event_id=event)
    return snapshot, original, staged, kwargs


def test_same_bytes_are_evidence_not_release(case):
    snapshot, original, staged, kwargs = case
    result = verify(snapshot, original, staged, **kwargs)
    assert result["result"] == "byte_match_only"
    assert result["sha256"] == hashlib.sha256(staged.read_bytes()).hexdigest()
    assert result["version"] == 2 and result["upload_id"] == snapshot["id"]
    assert "release" in result["limitations"]


@pytest.mark.parametrize("field,value", [
    ("kind", "artwork"), ("status", "superseded"), ("status", "uploading"),
    ("registration_status", "registered"), ("technical_status", "pending"),
    ("rights_status", "rejected"), ("rights_live", False), ("rights_live", 1),
    ("destination_scope", "different"), ("permission_evidence", ""),
    ("asset_provenance", ""), ("staff_uploaded_by", ""), ("reviewed_by", ""),
    ("version", 0), ("version", True), ("size_bytes", 1), ("md5", None),
    ("event_id", str(uuid4())),
])
def test_reject_ineligible_or_mismatched_snapshot(case, field, value):
    snapshot, original, staged, kwargs = case
    with pytest.raises(ValueError):
        verify({**snapshot, field: value}, original, staged, **kwargs)


def test_reject_same_length_substitution(case):
    snapshot, original, staged, kwargs = case
    staged.write_bytes(b"x" * snapshot["size_bytes"])
    with pytest.raises(ValueError, match="staged file"):
        verify(snapshot, original, staged, **kwargs)


def test_reject_unverified_original(case):
    snapshot, original, staged, kwargs = case
    original.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="upload receipt"):
        verify(snapshot, original, staged, **kwargs)


def test_reject_same_file(case):
    snapshot, original, staged, kwargs = case
    with pytest.raises(ValueError, match="independent"):
        verify(snapshot, original, original, **kwargs)


def test_reject_hard_link(case):
    snapshot, original, staged, kwargs = case
    staged.unlink()
    staged.hardlink_to(original)
    with pytest.raises(ValueError, match="independent"):
        verify(snapshot, original, staged, **kwargs)


@pytest.mark.parametrize("source", ["live/artist-a", "file:../escape", "file:"])
def test_reject_invalid_source(case, source):
    snapshot, original, staged, kwargs = case
    with pytest.raises(ValueError, match="source ID"):
        verify(snapshot, original, staged, **{**kwargs, "source": source})
