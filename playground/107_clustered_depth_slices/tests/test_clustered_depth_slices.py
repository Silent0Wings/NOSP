"""
Idea 107: the gate, the slices, the cluster counts, the model and the synthetic content. Pure tests: no binary is run and
the flow module is read as text (it loads idea 96's flow, which is not needed here).
Run: python -m unittest discover playground/107_clustered_depth_slices/tests
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import clustered_depth_slices_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_clustered_depth_slices.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_proposed_not_declared(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("not yet confirmed", Q.DECLARED)

    def test_reported_only_items(self):
        self.assertIn("Image quality and correctness are reported only", Q.GATE)


class TestSlices(unittest.TestCase):
    def test_gamma_one_is_logarithmic(self):
        edges = Q.slice_edges(1.0, 4.0, Q.BASELINE_GAMMA, 2)
        np.testing.assert_allclose(edges, [1.0, 2.0, 4.0])

    def test_edges_are_increasing_and_bounded(self):
        for g in Q.GAMMAS:
            edges = Q.slice_edges(0.5, 9.0, g, 16)
            self.assertTrue(np.all(np.diff(edges) > 0.0))
            self.assertAlmostEqual(edges[0], 0.5)
            self.assertAlmostEqual(edges[-1], 9.0)

    def test_bad_range_is_refused(self):
        with self.assertRaises(ValueError):
            Q.slice_edges(2.0, 1.0, 1.0, 4)

    def test_grid(self):
        self.assertEqual(len(Q.GAMMAS), 16)
        self.assertEqual(Q.GAMMA_MIN, 0.5)
        self.assertEqual(Q.GAMMA_MAX, 2.0)
        self.assertIn(Q.BASELINE_GAMMA, Q.GAMMAS)


class TestLightTests(unittest.TestCase):
    def test_one_light_on_a_two_by_two_screen(self):
        # one slice [1, 2]; the light at depth 1.5 with radius 0.1 covers all four tiles of a 2 x 2 screen
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, 1.5, 0.1]])
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)
        self.assertEqual(out, {"tests": 4, "empty": 0, "overfull": 0})

    def test_capacity_zero_makes_every_occupied_cluster_overfull(self):
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, 1.5, 0.1]])
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 0)
        self.assertEqual(out["overfull"], 4)

    def test_light_outside_the_slices_costs_nothing(self):
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, 5.0, 0.1]])
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)
        self.assertEqual(out["tests"], 0)

    def test_view_range_keeps_every_light(self):
        lights = np.array([[0.0, 0.0, 2.0, 0.5], [0.0, 0.0, 4.0, 1.0]])
        near, far = Q.view_range(lights, 1.0)
        self.assertLessEqual(near, 1.5)
        self.assertGreaterEqual(far, 5.0)
        self.assertGreater(far, near)


class TestLabelAndModel(unittest.TestCase):
    def test_label_is_on_the_grid(self):
        lights = Q.split_lights(7, [0.0, 0.0, 0.0], 16, 1.0)
        cam = np.array([0.0, 0.0, -3.0])
        fwd, rgt, up = Q.view_frame(cam, [0.0, 0.0, 0.0], [0.0, 1.0, 0.0])
        vl = np.column_stack([Q.to_view(lights[:, :3], cam, fwd, rgt, up), lights[:, 3]])
        g = Q.label_gamma(vl, 1.0, 16, 4, 3, 1.0, 1.0, 32)
        self.assertIn(g, Q.GAMMAS)

    def test_ridge_recovers_a_line_without_penalty(self):
        x = np.column_stack([np.linspace(-1.0, 1.0, 50), np.sin(np.arange(50.0))])
        feats = np.column_stack([x, np.ones(50)])
        target = 0.5 * x[:, 0] - 0.2 * x[:, 1] + 0.3
        w = Q.ridge_fit(feats, target, 0.0)
        np.testing.assert_allclose(w, [0.5, -0.2, 0.3], atol=1e-8)

    def test_predict_is_clipped_to_the_grid(self):
        w = np.array([0.0, 0.0, 10.0])
        out = Q.predict_gamma(w, np.array([[0.0, 0.0, 1.0]]))
        self.assertAlmostEqual(float(out[0]), Q.GAMMA_MAX)

    def test_camera_features_shape(self):
        feats = Q.camera_features(np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 3.0]]), [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(feats.shape, (2, 5))
        np.testing.assert_allclose(feats[:, -1], 1.0)


class TestSyntheticContent(unittest.TestCase):
    def test_split_lights_is_deterministic(self):
        a = Q.split_lights(11, [1.0, 2.0, 3.0], 20, 1.0)
        b = Q.split_lights(11, [1.0, 2.0, 3.0], 20, 1.0)
        self.assertEqual(a.shape, (20, 4))
        np.testing.assert_array_equal(a, b)

    def test_split_train_views_are_on_shells(self):
        cams = Q.split_train_views(3, [0.0, 0.0, 0.0], 30, 2.0)
        dist = np.linalg.norm(cams, axis=1)
        self.assertTrue(np.all(dist >= 2.0 - 1e-9) and np.all(dist <= 6.0 + 1e-9))

    def test_direction_sums(self):
        out = Q.direction_sums([1.0, 2.0, 4.0], [7, 9, 7], [9, 7])
        np.testing.assert_allclose(out, [2.0, 5.0])


class TestStages(unittest.TestCase):
    def test_stage_list_in_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        names = ["source_stage()", "tool_stage()", "data_stage()", "train_stage()", "plan_stage()", "time_stage()",
                 "score_stage()", "summary_stage()"]
        positions = [text.index(n) for n in names]
        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
