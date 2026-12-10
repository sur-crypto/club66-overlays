"""Offline operator evidence check for a staff-loaded recording.

Reads an approved upload snapshot, an independently obtained copy of that
private upload, and a file from the intended engine launch mapping. No
network, writes, engine commands or authority to take a source.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID


def digest(path):
    """Bounded memory; reject nonregular or changing files."""
    sha, md5 = hashlib.sha256(), hashlib.md5(usedforsecurity=False)
    # Linux staging workstation: refuse symlinks and avoid blocking on a FIFO.
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as fp:
        before = os.fstat(fp.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("regular files required")
        while chunk := fp.read(1024 * 1024):
            sha.update(chunk)
            md5.update(chunk)
        after = os.fstat(fp.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("file changed during hashing")
        if not os.path.samestat(after, os.stat(path, follow_symlinks=False)):
            raise ValueError("file identity changed during hashing")
    return {"size": after.st_size, "sha256": sha.hexdigest(),
            "md5": base64.b64encode(md5.digest()).decode()}


def verify(snapshot, approved_copy, staged, *, source, destination, event_id):
    """Compare bytes, not title or source name. Snapshot authenticity is external."""
    if not isinstance(snapshot, dict):
        raise ValueError("upload snapshot must be an object")
    for name in ("id", "registration_id", "event_id"):
        UUID(snapshot[name])
    if snapshot["event_id"] != str(UUID(event_id)):
        raise ValueError("event mismatch")
    if not re.fullmatch(r"file:[A-Za-z0-9_.-]{1,100}", source):
        raise ValueError("invalid recorded source ID")
    if not destination.strip():
        raise ValueError("explicit destination required")
    if (snapshot.get("kind") != "recording" or snapshot.get("status") != "received"
            or snapshot.get("registration_status") != "confirmed"
            or snapshot.get("technical_status") != "approved"
            or snapshot.get("rights_status") != "approved"
            or snapshot.get("rights_live") is not True):
        raise ValueError("current confirmed recording and separate approvals required")
    if type(snapshot.get("version")) is not int or snapshot["version"] < 1:
        raise ValueError("upload version required")
    if type(snapshot.get("size_bytes")) is not int or snapshot["size_bytes"] <= 0:
        raise ValueError("upload size required")
    for field in ("object_name", "reviewed_at", "reviewed_by", "staff_uploaded_by", "permission_evidence", "asset_provenance"):
        if not isinstance(snapshot.get(field), str) or not snapshot[field].strip():
            raise ValueError(f"missing {field}")
    # Staff-assisted scope is stored as text. Do not infer broader permission.
    if snapshot.get("destination_scope") != destination:
        raise ValueError("destination scope not an exact match; operator review required")
    if Path(approved_copy).resolve() == Path(staged).resolve() or os.path.samefile(approved_copy, staged):
        raise ValueError("independent approved copy and staged file required")
    approved, local = digest(approved_copy), digest(staged)
    if approved["size"] != snapshot["size_bytes"] or approved["md5"] != snapshot.get("md5"):
        raise ValueError("approved copy does not match upload receipt")
    if local != approved:
        raise ValueError("staged file does not match approved copy")
    return {"result": "byte_match_only", "event_id": snapshot["event_id"],
            "upload_id": snapshot["id"], "registration_id": snapshot["registration_id"],
            "version": snapshot["version"], "source": source, "destination": destination,
            "sha256": local["sha256"], "size_bytes": local["size"],
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "limitations": "Snapshot provenance, current rights, actual launch mapping, engine readiness and release require separate verification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--approved-copy", required=True, type=Path)
    parser.add_argument("--staged", required=True, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--event-id", required=True)
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.snapshot.read_text())
        result = verify(snapshot, args.approved_copy, args.staged, source=args.source,
                        destination=args.destination, event_id=args.event_id)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"BLOCKED: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
