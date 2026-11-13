"""
Idea 97: the gate, the config, the pins, the composite sums and the stage list. No binaries are run; the flow module is
read as text and the pinned files are hashed.
Run: python -m unittest discover playground/97_occlusion_pick_cost/tests
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pick_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_pick_cost.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x97_pick_cost.cpp"
CFG = json.loads((IDEA / "configs" / "pick_cost.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_holes_reported_only(self):
        self.assertIn("Holes are reported only", Q.GATE)


class TestComposite(unittest.TestCase):
    def test_adds_arm_by_arm(self):
        out = Q.composite({"a": np.array([1.0, 2.0])}, {"a": np.array([0.5, 0.25])}, ["a"])
        np.testing.assert_allclose(out["a"], [1.5, 2.25])

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.composite({"a": np.ones(2)}, {"a": np.ones(3)}, ["a"])

    def test_not_finite(self):
        with self.assertRaises(ValueError):
            Q.composite({"a": np.array([np.inf])}, {"a": np.array([1.0])}, ["a"])


class TestConfig(unittest.TestCase):
    def test_every_pin_filled_and_current(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins.update(run["draw_pins"])
            pins.update(run["input_pins"])
        pins[CFG["tool"]] = CFG["tool_sha256"]
        for rel, want in pins.items():
            with self.subTest(rel=rel):
                self.assertTrue(want)
                self.assertEqual(_sha(REPO / rel), want)

    def test_full_run_pins_9_meshes(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["draw_pins"]), 18)  # draw and upload CSV per mesh

    def test_recipe(self):
        self.assertEqual((CFG["picks"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (512, 5, 20, 20261249))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), pick_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_times_the_pick(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("FindEntry(bucket, p)", "rlEnableVertexArray", "--picks", "_pick.csv"):
            self.assertIn(needle, text)
        self.assertNotIn("GpuDrawTimer timer", text)


if __name__ == "__main__":
    unittest.main()
