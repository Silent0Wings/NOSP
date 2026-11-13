"""
Idea 99: the gate, the gate's spec, the config's recipe, the camera paths, the frame sums, the composite sums and the stage
list. No binary is run; the flow module is read as text. Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md.
Run: python -m unittest discover playground/99_occlusion_live_onion_cache/tests
"""
from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import live_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_live_onion_cache.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
LIVE_CORE = IDEA / "scripts" / "live_core.py"
CFG = json.loads((IDEA / "configs" / "live_cache.json").read_text(encoding="utf-8"))

RIG = (0.1, -0.2, 0.3)
DISTANCES = (1.5, 2.0, 3.0)
CAP_MIN_Y = 0.3


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_declared(self):
        self.assertIn("round 50", Q.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.UNITS_EXPECTED, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_holes_reported_only(self):
        self.assertIn("Holes are reported only", Q.GATE)


class TestPaths(unittest.TestCase):
    def setUp(self):
        self.rows = Q.split_camera_paths(RIG, DISTANCES, CAP_MIN_Y, seed=20261299, paths=8, frames=240)

    def test_shape_and_ids(self):
        self.assertEqual(self.rows.shape, (8 * 240, 5))
        np.testing.assert_array_equal(self.rows[:, 0], np.tile(np.arange(240), 8))
        np.testing.assert_array_equal(self.rows[:, 1], np.repeat(np.arange(8), 240))

    def test_directions_stay_above_the_cap(self):
        offset = self.rows[:, 2:5] - np.asarray(RIG)
        unit = offset / np.linalg.norm(offset, axis=1)[:, None]
        self.assertTrue((unit[:, 1] >= CAP_MIN_Y - 1e-9).all())

    def test_distances_stay_within_the_shells(self):
        dist = np.linalg.norm(self.rows[:, 2:5] - np.asarray(RIG), axis=1)
        self.assertTrue((dist >= min(DISTANCES) - 1e-9).all())
        self.assertTrue((dist <= max(DISTANCES) + 1e-9).all())

    def test_steps_are_smooth(self):
        for path in range(8):
            pos = self.rows[path * 240:(path + 1) * 240, 2:5]
            a = (pos[:-1] - np.asarray(RIG)) / np.linalg.norm(pos[:-1] - np.asarray(RIG), axis=1)[:, None]
            b = (pos[1:] - np.asarray(RIG)) / np.linalg.norm(pos[1:] - np.asarray(RIG), axis=1)[:, None]
            angle = np.arccos(np.clip(np.sum(a * b, axis=1), -1.0, 1.0))
            self.assertLess(float(angle.max()), 0.5)

    def test_deterministic_per_seed(self):
        again = Q.split_camera_paths(RIG, DISTANCES, CAP_MIN_Y, seed=20261299, paths=8, frames=240)
        np.testing.assert_array_equal(self.rows, again)
        other = Q.split_camera_paths(RIG, DISTANCES, CAP_MIN_Y, seed=1, paths=8, frames=240)
        self.assertFalse(np.array_equal(self.rows, other))

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            Q.split_camera_paths(RIG, [], CAP_MIN_Y, seed=1)
        with self.assertRaises(ValueError):
            Q.split_camera_paths(RIG, DISTANCES, 1.0, seed=1)

    def test_random_draws_only_in_split_functions(self):
        tree = ast.parse(LIVE_CORE.read_text(encoding="utf-8"))
        draws = {"default_rng", "normal", "uniform", "random", "integers"}
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            calls = {sub.attr for sub in ast.walk(node) if isinstance(sub, ast.Attribute)}
            if node.name.startswith("split"):
                self.assertIn("default_rng", calls)
            else:
                self.assertFalse(calls & draws, f"{node.name} draws random numbers")


class TestFrameSums(unittest.TestCase):
    def test_sums_per_path(self):
        out = Q.frame_sums([1.0, 2.0, 3.0, 4.0], [0, 1, 0, 2], np.array([0, 1, 2]))
        np.testing.assert_allclose(out, [4.0, 2.0, 4.0])

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [0, 1], np.array([0, 1]))

    def test_path_outside_the_ids(self):
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [5], np.array([0, 1]))

    def test_id_without_a_frame(self):
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0, 2.0], [0, 0], np.array([0, 1]))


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
    def test_recipe(self):
        self.assertEqual((CFG["live_radius_scale"], CFG["shell_ratio"], CFG["cache_directions"]), (1.0, 1.25, 256))
        self.assertEqual((CFG["reuse_angle_scale"], CFG["cache_slots"]), (0.5, 512))
        self.assertEqual((CFG["paths"], CFG["frames"], CFG["path_seed"]), (8, 240, 20261299))
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["quick_repeats"], CFG["order_seed"]),
                         (5, 20, 3, 20261299))
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), paths_stage(), live_stage(), score_stage(), summary_stage()]",
                      text)
        self.assertIn("ctx.decide_gate(", text)


if __name__ == "__main__":
    unittest.main()
