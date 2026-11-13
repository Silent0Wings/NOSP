"""
Idea 115: the gate, the config, the pure helpers and the stage list. No binaries are run; the flow module is read as text.
Run: python -m unittest discover playground/115_gameplay_ray_skip/tests
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gameplay_ray_skip_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_gameplay_ray_skip.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x115_gameplay_ray_skip.cpp"
CFG = json.loads((IDEA / "configs" / "gameplay_ray_skip.json").read_text(encoding="utf-8"))


def _squash(text: str) -> str:
    return " ".join(text.split())


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(_squash(Q.GATE), _squash(PLAN.read_text(encoding="utf-8")))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_declared_as_proposed(self):
        self.assertEqual(Q.DECLARED, "PROPOSED 2026-11-13, not yet confirmed by the owner (plan_gameplay_ray_skip.md section 2)")

    def test_holes_reported_only(self):
        self.assertIn("are reported only", Q.GATE)


class TestArms(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 7]), ["full", "full_b", "gameplay_seed1337", "gameplay_seed7"])

    def test_gameplay_arm(self):
        self.assertEqual(Q.gameplay_arm(2024), "gameplay_seed2024")


class TestTargets(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.centroids = rng.uniform(-1.0, 1.0, size=(40, 3))

    def test_count_and_dtype(self):
        pts = Q.split_targets(self.centroids, 12, 20261115)
        self.assertEqual(pts.shape, (12, 3))
        self.assertEqual(pts.dtype, np.float32)

    def test_deterministic_for_a_seed(self):
        a = Q.split_targets(self.centroids, 12, 20261115)
        b = Q.split_targets(self.centroids, 12, 20261115)
        np.testing.assert_array_equal(a, b)

    def test_without_replacement(self):
        pts = Q.split_targets(self.centroids, 40, 5)
        self.assertEqual(len({tuple(p) for p in pts.tolist()}), 40)

    def test_points_are_centroids(self):
        pts = Q.split_targets(self.centroids, 10, 9)
        for p in pts.astype(np.float64):
            self.assertTrue(np.any(np.all(np.isclose(self.centroids, p, atol=1e-6), axis=1)))

    def test_count_out_of_range(self):
        with self.assertRaises(ValueError):
            Q.split_targets(self.centroids, 41, 1)
        with self.assertRaises(ValueError):
            Q.split_targets(self.centroids, 0, 1)

    def test_bad_centroids(self):
        with self.assertRaises(ValueError):
            Q.split_targets(np.zeros((4, 2)), 2, 1)
        with self.assertRaises(ValueError):
            Q.split_targets(np.array([[np.nan, 0.0, 0.0]]), 1, 1)


class TestRemoval(unittest.TestCase):
    def test_below_tau_is_removed(self):
        out = Q.removed_groups(np.array([0.1, 0.5, 0.9]), 0.5)
        np.testing.assert_array_equal(out, [1, 0, 0])
        self.assertEqual(out.dtype, np.uint8)

    def test_tau_zero_removes_nothing(self):
        np.testing.assert_array_equal(Q.removed_groups(np.array([0.0, 0.3]), 0.0), [0, 0])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.removed_groups(np.array([0.5]), float("nan"))
        with self.assertRaises(ValueError):
            Q.removed_groups(np.array([1.5]), 0.5)


class TestBlocked(unittest.TestCase):
    def test_hit_before_the_end_blocks(self):
        out = Q.blocked(np.array([0.5, 1.5, 0.2]), np.array([3, 3, 4294967295]), 4294967295)
        np.testing.assert_array_equal(out, [True, False, False])

    def test_segment_end_is_below_one(self):
        self.assertLess(Q.SEGMENT_END, 1.0)
        self.assertGreater(Q.SEGMENT_END, 0.9)

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.blocked(np.zeros(2), np.zeros(3), 0)


class TestConfig(unittest.TestCase):
    def test_pins_are_declared_empty_until_filled(self):
        # Empty pins end the run INCOMPLETE (plan section 4); this file must not invent a digest.
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")

    def test_queries_and_recipe(self):
        self.assertEqual(CFG["queries"], Q.RAYS)
        self.assertEqual((CFG["warmup"], CFG["repeats"]), (5, 20))
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)

    def test_seeds_are_the_reference_three(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [F103.source_stage(), run103_stage(), tool_stage(), targets_stage(), timing_stage(), "
                      "score_stage(),\n          summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_loads_idea_103_by_path(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_load("idea103_flow", CFG["idea103_flow"])', text)

    def test_tool_times_the_walk(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("trees[u].Pass(", "MarkDisabled", "MarkGroupRemoval", "--targets", "_trace.csv", "kSegmentEnd"):
            self.assertIn(needle, text)
        self.assertNotIn("GpuDrawTimer", text)


if __name__ == "__main__":
    unittest.main()
