"""Checks for the booth clip manifest builder (vj_manifest.py): nothing is eligible without the Director's decision.

    python3 tools/vj_manifest_check.py      (from platform/engine)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vj_manifest import build  # noqa: E402


def asset(creator, uses=("live", "recording", "archive"), artists=(), ok=True):
    return {"file": "clips/x.mp4", "sha256": "x", "creator": creator, "credit": creator, "approved": ok,
            "photosensitive_safe": ok, "artists": list(artists),
            "rights": {"uses": list(uses), "destinations": ["twitch", "recording"], "expires": "2029-01-01T00:00:00Z",
                       "evidence": "record"}}


class Manifest(unittest.TestCase):
    def setUp(self):
        self.lib = {"assets": {"own": asset("CLUB66"), "neb": asset("Neb Motion"), "fos": asset("Fosfora", artists=["pxclb"]),
                               "unsafe": asset("CLUB66", ok=False)}}

    def test_no_decisions_nothing_eligible(self):
        m, left = build(self.lib, {"creators": {}})
        self.assertEqual(m["assets"], {})
        self.assertEqual(len(left), 4)

    def test_grant_makes_only_decided_safe_unrestricted_clips_eligible(self):
        dec = {"decided_by": "Director", "decided_at": "2026-12-11",
               "creators": {"CLUB66": {"grant": ["composite", "modify"], "evidence": "own work"}, "Neb Motion": None,
                            "Fosfora": {"grant": ["composite", "modify"], "evidence": "x"}}}
        m, left = build(self.lib, dec)
        self.assertEqual(list(m["assets"]), ["own"])
        r = m["assets"]["own"]["rights"]
        self.assertTrue({"live", "recording", "composite", "modify"} <= set(r["uses"]))
        self.assertEqual(r["credit_mode"], "metadata")
        self.assertIn("Director's decision 2026-12-11", r["evidence"])
        self.assertEqual(r["expires"], "2029-01-01T00:00:00Z")                 # nothing else changes
        self.assertTrue(any(x.startswith("neb:") for x in left))
        self.assertTrue(any(x.startswith("fos:") and "artists" in x for x in left))
        self.assertTrue(any(x.startswith("unsafe:") for x in left))

    def test_grant_without_composite_is_not_enough(self):
        m, _ = build(self.lib, {"creators": {"CLUB66": {"grant": ["modify"], "evidence": "x"}}})
        self.assertEqual(m["assets"], {})


if __name__ == "__main__":
    unittest.main(verbosity=1)
