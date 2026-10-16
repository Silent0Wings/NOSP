"""decisions.json store (plan Stage 3 Item 1)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _fixture  # noqa: F401  (puts tools/viewer on sys.path)

import decisions


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "decisions.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_and_format(self):
        s = decisions.Store(self.path)
        s.set("step:a", "keep", "fine", "fp1", "good")
        s2 = decisions.Store(self.path)
        rec = s2.get("step:a")
        self.assertEqual((rec["decision"], rec["note"], rec["fingerprint"], rec["status_seen"]), ("keep", "fine", "fp1", "good"))
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "nosp.viewer.decisions")
        self.assertTrue(self.path.read_text(encoding="utf-8").startswith('{\n  "decisions"'))  # sorted keys, indent 2

    def test_no_temp_file_left_and_crash_keeps_old_file(self):
        s = decisions.Store(self.path)
        s.set("k", "keep", "", "fp", "good")
        before = self.path.read_text(encoding="utf-8")
        with mock.patch("os.replace", side_effect=OSError("crash")):
            with self.assertRaises(OSError):
                s.set("k", "omit", "", "fp", "good")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["decisions.json"])

    def test_stale_clear_and_orphans(self):
        s = decisions.Store(self.path)
        s.set("a", "keep", "", "fp1", "good")
        s.set("gone", "omit", "", "x", "bad")
        self.assertFalse(s.stale(s.get("a"), "fp1"))
        self.assertTrue(s.stale(s.get("a"), "fp2"))
        self.assertFalse(s.stale(None, "fp2"))
        md = s.export("md", [{"key": "a", "title": "A", "stale": True}])
        self.assertIn("| a | A | keep | yes |", md)
        self.assertIn("(orphaned)", md)
        csv = s.export("csv", [{"key": "a", "title": "A", "stale": False}])
        self.assertTrue(csv.startswith("key,title,decision"))
        s.clear("a")
        self.assertIsNone(decisions.Store(self.path).get("a"))
        self.assertIsNotNone(decisions.Store(self.path).get("gone"))

    def test_invalid_json_raises_and_is_not_overwritten(self):
        self.path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(decisions.DecisionsError):
            decisions.Store(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{ not json")

    def test_bad_decision_value(self):
        with self.assertRaises(ValueError):
            decisions.Store(self.path).set("a", "maybe", "", None, "good")


if __name__ == "__main__":
    unittest.main()
