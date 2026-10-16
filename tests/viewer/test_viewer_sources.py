"""Viewer source adapters on a fixture repo (plan Stage 3 Item 1)."""
import json
import tempfile
import unittest
from pathlib import Path

import _fixture as F

import sources
from sources.playground import Playground
from sources.step_examples import StepExamples, parse_verify_log


class StepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = F.make_repo(Path(self.tmp.name))
        self.src = StepExamples(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def item(self, target):
        return next(i for i in self.src.discover() if i.key == f"step:{target}")

    def _log(self, target, name, text, code):
        d = self.repo / "build/viewer_runs" / target
        F.write(d / name, text)
        F.write(d / (name + ".exit"), f"{code}\n")

    def test_discovery_and_actions(self):
        items = self.src.discover()
        self.assertEqual([i.key for i in items], ["step:fake_verify", "step:fake_sleep", "step:fake_legacy"])
        self.assertEqual([a.id for a in self.src.actions(self.item("fake_verify"))], ["verify", "snapshot", "open_live"])
        self.assertEqual([a.id for a in self.src.actions(self.item("fake_legacy"))], ["smoke", "open_live"])
        self.assertFalse(self.src.actions(self.item("fake_verify"))[-1].queued)

    def test_missing_manifest_is_unavailable(self):
        (self.repo / "build/examples/examples_manifest.json").unlink()
        with self.assertRaises(sources.SourceUnavailable):
            self.src.discover()

    def test_parse_ok(self):
        p = parse_verify_log(F.VERIFY_OK)
        self.assertEqual(p["final"], "ok")
        self.assertEqual(p["step_count0"], 3)
        self.assertEqual(p["metrics"]["checks"], 6)
        self.assertEqual({c.name: c.status for c in p["checks"]},
                         {"partition is complete (level 0)": "pass", "cost is finite (level 0)": "pass"})

    def test_statuses(self):
        it = self.item("fake_verify")
        self.assertEqual(self.src.collect(it).status, "not_run")
        self._log("fake_verify", "verify.log", F.VERIFY_OK, 0)
        self.assertEqual(self.src.collect(it).status, "good")
        self._log("fake_verify", "verify.log", F.VERIFY_FAILED, 1)
        r = self.src.collect(it)
        self.assertEqual(r.status, "bad")
        fail = [c for c in r.checks if c.status == "fail"]
        self.assertEqual(fail[0].where, "level 0 step 12")
        self.assertIn("level 0 step 12", r.why)
        self._log("fake_verify", "verify.log", F.VERIFY_TRUNCATED, 0)
        self.assertEqual(self.src.collect(it).status, "error")  # exit 0 without a VERIFY line is never good
        self._log("fake_verify", "verify.log", F.VERIFY_OK, 3)
        self.assertEqual(self.src.collect(it).status, "error")

    def test_legacy_smoke_needs_smoke_ok(self):
        it = self.item("fake_legacy")
        self._log("fake_legacy", "smoke.log", "window opened\n", 0)
        self.assertEqual(self.src.collect(it).status, "error")
        self._log("fake_legacy", "smoke.log", "SMOKE OK\n", 0)
        r = self.src.collect(it)
        self.assertEqual(r.status, "good")
        self.assertIn("unverified", r.variant)

    def test_snapshot_visual_and_narration(self):
        d = self.repo / "build/viewer_runs/fake_verify"
        F.write(d / "fake_step3.png", F.PNG_1x1, binary=True)
        F.write(d / "fake_step3.json", json.dumps({"narration": ["the plane splits the mesh", {"text": "cost 1"}]}))
        r = self.src.collect(self.item("fake_verify"))
        self.assertEqual([v.path.name for v in r.visuals], ["fake_step3.png"])
        self.assertEqual(r.narration, ["the plane splits the mesh", "cost 1"])

    def test_snapshot_uses_verify_step_count(self):
        self._log("fake_verify", "verify.log", F.VERIFY_FAILED, 1)
        spec = self.src.command(self.item("fake_verify"), "snapshot")
        self.assertEqual(spec.argv[1:3], ["--smoke", "20"])

    def test_fingerprint_changes_with_exe_and_run(self):
        it = self.item("fake_verify")
        a = self.src.fingerprint(it)
        self._log("fake_verify", "verify.log", F.VERIFY_OK, 0)
        self.assertNotEqual(a, self.src.fingerprint(it))


class PlaygroundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = F.make_repo(Path(self.tmp.name))
        self.src = Playground(self.repo)
        self.items = {i.key.split(":")[1]: i for i in self.src.discover()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_discovery(self):
        self.assertEqual(sorted(self.items), ["01_pass", "02_fail", "03_quick", "04_ni", "05_none"])
        self.assertEqual(self.items["01_pass"].title, "Passing idea")

    def test_statuses(self):
        c = {k: self.src.collect(i) for k, i in self.items.items()}
        self.assertEqual(c["01_pass"].status, "good")
        self.assertEqual(c["02_fail"].status, "bad")
        self.assertIn("G1 below", c["02_fail"].why)
        self.assertEqual(c["03_quick"].status, "good")
        self.assertIn("smoke, not a verdict", c["03_quick"].variant)
        self.assertEqual(c["04_ni"].status, "incomplete")
        self.assertEqual(c["05_none"].status, "not_run")

    def test_visuals_grouped_and_reports(self):
        r = self.src.collect(self.items["01_pass"])
        self.assertEqual([(v.group, v.path.name) for v in r.visuals], [("02_plots", "a.png"), ("02_plots", "b.png")])
        self.assertEqual([p.title for p in r.reports], ["02_plots/notes.md"])
        self.assertEqual([t.name for t in r.timeline], ["dataset", "plots"])

    def test_exit_mismatch_is_a_failing_check(self):
        F.write(self.repo / "build/viewer_runs/playground/02_fail/full.log.exit", "0\n")
        r = self.src.collect(self.items["02_fail"])
        self.assertEqual(r.checks[0].status, "fail")
        self.assertIn("bat 0 != verdict 4", r.checks[0].detail)

    def test_full_run_needs_confirm_with_estimate(self):
        full = [a for a in self.src.actions(self.items["01_pass"]) if a.id == "run_full"][0]
        self.assertTrue(full.needs_confirm)
        self.assertEqual(full.est_seconds, 4.0)
        unknown = [a for a in self.src.actions(self.items["05_none"]) if a.id == "run_full"][0]
        self.assertIsNone(unknown.est_seconds)
        self.assertIn("unknown", unknown.label)


class RegistryTests(unittest.TestCase):
    def test_real_package_loads_both_sources(self):
        with tempfile.TemporaryDirectory() as t:
            ids = [s.id for s in sources.load_all(Path(t))]
        self.assertEqual(ids, ["playground", "step"])

    def test_broken_and_new_adapters(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            F.write(d / "zz_broken.py", "raise RuntimeError('boom')\n")
            F.write(d / "aa_new.py",
                    "from sources import Item, Result\n"
                    "class S:\n    id='new'; label='New'\n"
                    "    def discover(self): return [Item('new:1','one','g','',1)]\n"
                    "    def actions(self, i): return []\n"
                    "    def collect(self, i): return Result(status='not_run')\n"
                    "    def fingerprint(self, i): return None\n"
                    "    def allowed_roots(self): return []\n"
                    "def make_source(repo): return S()\n")
            loaded = sources.load_all(d, path=[str(d)])
        self.assertEqual([s.id for s in loaded], ["new", "zz_broken"])
        self.assertIsInstance(loaded[1], sources.BrokenSource)
        self.assertIn("boom", loaded[1].error)


if __name__ == "__main__":
    unittest.main()
