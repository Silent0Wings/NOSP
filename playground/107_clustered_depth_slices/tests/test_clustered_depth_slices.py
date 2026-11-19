"""
Idea 107: the gate, the slices, the cluster counts, the labels, the constant, the degenerate-network checks, the model and
the synthetic content. Pure tests: no binary is run and the flow module is read as text (it loads idea 96's flow, which is
not needed here).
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
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_const", "ci_upper_vs_const"})

    def test_redesign_is_tagged_for_the_owner(self):
        self.assertIn("REDESIGNED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)
        self.assertNotIn("PROPOSED", Q.DECLARED)

    def test_degenerate_rule_is_in_the_gate(self):
        self.assertIn("INCOMPLETE, recorded BLOCKED", Q.GATE)
        self.assertIn("standard deviation of log gamma below 0.1", Q.GATE)
        self.assertIn("(0.25 or 4) on every gate view", Q.GATE)
        self.assertIn("best constant gamma", Q.GATE)
        self.assertIn("fewer than 16 lights in view", Q.GATE)

    def test_reported_only_items(self):
        self.assertIn("are reported only", Q.GATE)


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
        self.assertEqual(len(Q.GAMMAS), 25)
        self.assertEqual(Q.GAMMA_MIN, 0.25)
        self.assertEqual(Q.GAMMA_MAX, 4.0)
        self.assertIn(Q.BASELINE_GAMMA, Q.GAMMAS)
        self.assertTrue(all(b > a for a, b in zip(Q.GAMMAS, Q.GAMMAS[1:])))


class TestLightTests(unittest.TestCase):
    def test_one_light_on_a_two_by_two_screen(self):
        # one slice [1, 2]; the light at depth 1.5 with radius 0.1 covers all four tiles of a 2 x 2 screen
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, 1.5, 0.1]])
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)
        self.assertEqual(out, {"tests": 4, "empty": 0, "overfull": 0, "occupied": 4})

    def test_off_screen_light_is_skipped_not_clamped(self):
        edges = np.array([1.0, 2.0])
        lights = np.array([[50.0, 0.0, 1.5, 0.1]])  # far off the right edge of the screen
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)
        self.assertEqual(out, {"tests": 0, "empty": 4, "overfull": 0, "occupied": 0})

    def test_light_behind_the_camera_is_skipped(self):
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, -1.5, 0.1]])
        self.assertEqual(Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)["tests"], 0)

    def test_slice_range_matches_the_overlap_definition(self):
        rng = np.random.default_rng(4)
        edges = Q.slice_edges(0.5, 6.0, 2.5, 16)
        z = rng.uniform(0.0, 7.0, 400)
        r = rng.uniform(0.01, 0.9, 400)
        k0, k1 = Q.slice_range(edges, z - r, z + r, 16)
        for i in range(400):
            direct = [k for k in range(16) if (z[i] + r[i]) >= edges[k] and (z[i] - r[i]) <= edges[k + 1]]
            got = list(range(int(k0[i]), int(k1[i]) + 1))
            self.assertEqual(got, direct)

    def test_occupied_and_memberships(self):
        edges = np.array([1.0, 2.0])
        lights = np.array([[0.0, 0.0, 1.5, 0.1]])
        out = Q.light_tests(edges, lights, 2, 2, 1.0, 1.0, 32)
        self.assertEqual(out["occupied"], 4)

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

    def test_lights_in_view_counts_only_the_screen(self):
        lights = np.array([[0.0, 0.0, 2.0, 0.1], [100.0, 0.0, 2.0, 0.1], [0.0, 0.0, -5.0, 0.1]])
        self.assertEqual(Q.lights_in_view(lights, 1.0, 1.0), 1)


class TestLabelConstantAndModel(unittest.TestCase):
    def test_label_is_on_the_grid(self):
        lights = Q.split_lights(7, [0.0, 0.0, 0.0], 16, 1.0)
        cam = np.array([0.0, 0.0, -3.0])
        fwd, rgt, up = Q.view_frame(cam, [0.0, 0.0, 0.0], [0.0, 1.0, 0.0])
        vl = np.column_stack([Q.to_view(lights[:, :3], cam, fwd, rgt, up), lights[:, 3]])
        band = Q.surface_band(cam, [0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0], 1.0)
        g = Q.label_gamma(vl, 1.0, 16, 4, 3, 1.0, 1.0, band, 1.0)
        self.assertIn(g, Q.GAMMAS)

    def test_grid_costs_has_one_cost_per_gamma(self):
        lights = Q.split_lights(7, [0.0, 0.0, 0.0], 16, 1.0)
        cam = np.array([0.0, 0.0, -3.0])
        fwd, rgt, up = Q.view_frame(cam, [0.0, 0.0, 0.0], [0.0, 1.0, 0.0])
        vl = np.column_stack([Q.to_view(lights[:, :3], cam, fwd, rgt, up), lights[:, 3]])
        band = Q.surface_band(cam, [0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0], 1.0)
        costs = Q.grid_costs(vl, 1.0, 16, 4, 3, 1.0, 1.0, band, 10.0)
        self.assertEqual(costs.shape, (len(Q.GAMMAS),))
        self.assertTrue(np.all(costs >= 0))

    def test_coarse_slices_cost_more_than_split_ones(self):
        # two lights at depth 1.5 and 2.5 (radius 0.1), a 2 x 2 screen, band [1, 3], kappa 1.
        # one slice [1, 3]: both lights in it, memberships 8 (4 tiles each), shading 1 * 8 -> cost 16.
        # two slices [1, 2, 3]: one light each, memberships 4 + 4, shares 0.5 and 0.5 -> shading 4 -> cost 12.
        lights = np.array([[0.0, 0.0, 1.5, 0.1], [0.0, 0.0, 2.5, 0.1]])
        one = Q.light_cost(np.array([1.0, 3.0]), lights, 2, 2, 1.0, 1.0, 32, (1.0, 3.0), 1.0)
        two = Q.light_cost(np.array([1.0, 2.0, 3.0]), lights, 2, 2, 1.0, 1.0, 32, (1.0, 3.0), 1.0)
        self.assertEqual(one["tests"], 8)
        self.assertEqual(two["tests"], 8)
        self.assertAlmostEqual(one["cost"], 16.0)
        self.assertAlmostEqual(two["cost"], 12.0)
        self.assertLess(two["cost"], one["cost"])

    def test_slice_shares_sum_to_one(self):
        shares = Q.slice_shares(Q.slice_edges(0.5, 9.0, 1.7, 16), (2.0, 5.0))
        self.assertAlmostEqual(float(shares.sum()), 1.0)
        self.assertEqual(len(shares), 16)

    def test_surface_band_is_one_unit_radius_either_side_of_the_rig(self):
        lo, hi = Q.surface_band([0.0, 0.0, -6.0], [0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0], 2.0)
        self.assertAlmostEqual(lo, 4.0)
        self.assertAlmostEqual(hi, 8.0)

    def test_constant_is_the_fewest_summed_tests(self):
        sums = np.full(len(Q.GAMMAS), 10.0)
        sums[5] = 3.0
        self.assertEqual(Q.constant_gamma(sums), Q.GAMMAS[5])
        with self.assertRaises(ValueError):
            Q.constant_gamma([1.0, 2.0])

    def test_degenerate_same_on_every_view(self):
        reason = Q.degenerate_gammas([1.2, 1.2, 1.2])
        self.assertIsNotNone(reason)
        self.assertIn("same on every gate view", reason)

    def test_degenerate_spread_below_threshold(self):
        # spread of log gamma about 0.05, below the 0.1 threshold
        self.assertIsNotNone(Q.degenerate_gammas([1.00, 1.05, 0.98, 1.03]))

    def test_degenerate_at_a_grid_end(self):
        reason = Q.degenerate_gammas([0.25, 0.25, 0.25, 0.25])
        self.assertIsNotNone(reason)
        self.assertIn("grid end", reason)

    def test_varied_gammas_are_not_degenerate(self):
        self.assertIsNone(Q.degenerate_gammas([0.7, 1.0, 1.6, 1.3]))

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

    def test_split_lights_are_anisotropic_clusters(self):
        lights = Q.split_lights(5, [0.0, 0.0, 0.0], 1024, 2.0)
        self.assertEqual(lights.shape, (1024, 4))
        # clumped on one side: the mean lies well away from the rig, and the radii stay in [0.02, 0.08] * unit
        self.assertGreater(float(np.linalg.norm(lights[:, :3].mean(axis=0))), 0.2 * 2.0)
        self.assertTrue(np.all(lights[:, 3] >= 0.02 * 2.0 - 1e-12) and np.all(lights[:, 3] <= 0.08 * 2.0 + 1e-12))
        self.assertTrue(np.all(np.linalg.norm(lights[:, :3], axis=1) <= 4.0 * 2.0))

    def test_split_train_views_cover_the_gate_shells(self):
        cams = Q.split_train_views(3, [0.0, 0.0, 0.0], 300, 2.0)
        dist = np.linalg.norm(cams, axis=1)
        # unit radius 2.0, shells 1.5 to 9 unit radii: distances 3.0 to 18.0
        self.assertTrue(np.all(dist >= 3.0 - 1e-9) and np.all(dist <= 18.0 + 1e-9))
        self.assertTrue(np.any(dist < 4.0) and np.any(dist > 12.0))  # both ends of the log range are drawn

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

    def test_stages_list_matches_the_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        start = text.index("STAGES = [")
        end = text.index("]", start)
        block = text[start:end]
        names = ["source_stage()", "tool_stage()", "data_stage()", "train_stage()", "plan_stage()", "time_stage()",
                 "score_stage()", "summary_stage()"]
        positions = [block.index(n) for n in names]
        self.assertEqual(positions, sorted(positions))

    def test_arms_are_declared(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('ARMS_FIXED = ("base", "const", "const_b")', text)


if __name__ == "__main__":
    unittest.main()
