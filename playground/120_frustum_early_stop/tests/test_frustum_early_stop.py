"""
Idea 120: the gate, the frustum math, the triangle groups, the walk semantics, the threshold rule, the distance ablation, the
network-must-decide guard, the features, the binary layouts and the stage list. Pure tests: no binary is run, no training,
no GL. The C++ tool's self-check is run by the flow, not here.
Run: python -m unittest discover playground/120_frustum_early_stop/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import frustum_early_stop_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_frustum_early_stop.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x120_frustum_early_stop.cpp"
WALK_SRC = IDEA / "cpp" / "src" / "x120_walk.hpp"
CFG = json.loads((IDEA / "configs" / "frustum_early_stop.json").read_text(encoding="utf-8"))


def _tiny_tree():
    """Root 0 over leaves 1 (group 0) and 2 (group 1). Boxes: root [-2, 2]^3, leaf 1 z in [1, 2], leaf 2 z in [-2, -1]."""
    left = np.array([1, -1, -1])
    right = np.array([2, -1, -1])
    group = np.array([-1, 0, 1])
    lo = np.array([[-2, -2, -2], [-1, -1, 1], [-1, -1, -2]], float)
    hi = np.array([[2, 2, 2], [1, 1, 2], [1, 1, -1]], float)
    return left, right, group, lo, hi


def _z_plane():
    """Six planes: z >= 0 and five that contain everything."""
    pl = np.zeros((6, 4))
    pl[0] = [0, 0, 1, 0]
    pl[1:] = [0, 0, 0, 1]
    return pl


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_and_four_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_exact", "ci_upper_vs_exact", "median_ratio_vs_hier", "ci_upper_vs_hier"})

    def test_gate_gates_the_network_against_both_baselines(self):
        self.assertIn("the same two numbers for the standard hierarchical frustum walk", Q.GATE)
        self.assertIn("exact early stop alone", Q.GATE)

    def test_gate_band_is_the_exact_walk_share(self):
        self.assertIn("exact early-stop walk tests between 5 % and 80 %", Q.GATE)
        self.assertNotIn("20 %", Q.GATE)

    def test_unearned_marks(self):
        self.assertEqual(Q.unearned_flags(1.02, 0.9, 0.85), ["saving", "ablation"])
        self.assertEqual(Q.unearned_flags(1.02, 0.9, 0.95), ["saving"])
        self.assertEqual(Q.unearned_flags(0.8, 0.9, 1.0), [])
        self.assertEqual(Q.unearned_flags(float("nan"), 0.9, 0.5), ["ablation"])

    def test_tree_bin_round_trip(self):
        left, right, group, lo, hi = _tiny_tree()
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_tree_bin(Path(d) / "tree.bin", left, right, group, lo, hi)
            l2, r2, g2, lo2, hi2 = Q.read_tree_bin(path)
        np.testing.assert_array_equal(l2, left)
        np.testing.assert_array_equal(g2, group)
        np.testing.assert_allclose(lo2, lo)
        np.testing.assert_allclose(hi2, hi)

    def test_gate_names_the_degenerate_guard_and_reports_the_rest(self):
        self.assertIn("degenerate on any mesh and seed", Q.GATE)
        self.assertIn("reported only", Q.GATE)


class TestFrustum(unittest.TestCase):
    def setUp(self):
        self.planes = Q.frustum_planes(Q.view_proj((0, 0, 5), (0, 0, -1), 90.0, 1.0, 0.1, 100.0))

    def test_planes_are_unit_and_six(self):
        self.assertEqual(self.planes.shape, (6, 4))
        np.testing.assert_allclose(np.linalg.norm(self.planes[:, :3], axis=1), 1.0)

    def test_points_in_and_out(self):
        def inside(p):
            return bool(np.all(self.planes[:, :3] @ np.asarray(p, float) + self.planes[:, 3] >= 0.0))

        self.assertTrue(inside((0, 0, 0)))
        self.assertFalse(inside((0, 0, 10)))  # behind the camera
        self.assertFalse(inside((100, 0, 0)))  # far to the side

    def test_classify_box_three_ways(self):
        f = Q.frustum_planes(np.eye(4))  # clip volume is the cube |x|, |y|, |z| <= w: planes give -1 <= x, y, z <= 1 (and more)
        cls = Q.classify_nodes(np.stack([f]), np.array([[-0.5, -0.5, -0.5], [5, 5, 5]]),
                               np.array([[0.5, 0.5, 0.5], [6, 6, 6]]))
        self.assertEqual(cls[0, 0], Q.INSIDE)
        self.assertEqual(cls[0, 1], Q.OUTSIDE)
        cls2 = Q.classify_nodes(np.stack([f]), np.array([[0.5, 0.5, 0.5]]), np.array([[2.0, 0.5, 0.5]]))
        self.assertEqual(cls2[0, 0], Q.INTERSECT)

    def test_look_forward_points_at_the_target(self):
        fwd = Q.look_forward([[0, 0, 5.0], [3.0, 0, 0]], [[0, 0, 0], [0, 0, 0]])
        np.testing.assert_allclose(fwd, [[0, 0, -1], [-1, 0, 0]], atol=1e-12)


class TestViewsAndPicks(unittest.TestCase):
    def test_split_views_is_seeded_and_radii_in_range(self):
        cams, fwd = Q.split_views([1.0, 2.0, 3.0], 2.0, 0.5, 1.5, 0.5, 300, 11)
        r = np.linalg.norm(cams - np.array([1.0, 2.0, 3.0]), axis=1) / 2.0
        self.assertTrue(np.all((r >= 0.5 - 1e-9) & (r <= 1.5 + 1e-9)))
        np.testing.assert_allclose(np.linalg.norm(fwd, axis=1), 1.0)
        cams2, fwd2 = Q.split_views([1.0, 2.0, 3.0], 2.0, 0.5, 1.5, 0.5, 300, 11)
        np.testing.assert_array_equal(cams, cams2)
        np.testing.assert_array_equal(fwd, fwd2)

    def test_split_views_seed_changes_the_views(self):
        a, _ = Q.split_views([0, 0, 0], 1.0, 1.0, 2.0, 0.5, 50, 1)
        b, _ = Q.split_views([0, 0, 0], 1.0, 1.0, 2.0, 0.5, 50, 2)
        self.assertFalse(np.allclose(a, b))

    def test_split_views_bad_range_rejected(self):
        with self.assertRaises(ValueError):
            Q.split_views([0, 0, 0], 1.0, 2.0, 1.0, 0.5, 5, 1)

    def test_pick_views_sorted_unique_and_seeded(self):
        a = Q.pick_views(100, 10, 7)
        np.testing.assert_array_equal(a, Q.pick_views(100, 10, 7))
        self.assertEqual(len(set(a.tolist())), 10)
        self.assertTrue(np.all(np.diff(a) > 0))
        with self.assertRaises(ValueError):
            Q.pick_views(5, 6, 1)

    def test_features_shape_and_rig_rejected(self):
        feats = Q.frustum_features([[0, 0, 4.0], [4.0, 0, 0]], [[0, 0, -1.0], [-1.0, 0, 0]], [0, 0, 0], 2.0)
        self.assertEqual(feats.shape, (2, Q.N_FEATURES))
        self.assertEqual(Q.N_FEATURES, 8)
        self.assertEqual(feats.dtype, np.float32)
        with self.assertRaises(ValueError):
            Q.frustum_features([[0, 0, 0.0]], [[0, 0, -1.0]], [0, 0, 0], 2.0)

    def test_unit_radius_from_shell_distances(self):
        self.assertAlmostEqual(Q.unit_radius_from_distances([7.9432435, 15.886487, 31.772974]), 3.97162175)
        with self.assertRaises(ValueError):
            Q.unit_radius_from_distances([1.0, 3.0, 4.0])


class TestTriangleGroups(unittest.TestCase):
    def _grid(self, n=6):
        """A flat n x n grid of quads split into 2 n^2 triangles, in the z = 0 plane."""
        xs = np.linspace(0.0, 1.0, n + 1)
        verts = np.array([[x, y, 0.0] for y in xs for x in xs])
        tris = []
        for j in range(n):
            for i in range(n):
                a = j * (n + 1) + i
                b, c, d = a + 1, a + n + 1, a + n + 2
                tris += [[a, b, d], [a, d, c]]
        return verts, np.array(tris, np.int64)

    def test_groups_cover_every_triangle_once_with_fixed_size(self):
        verts, tris = self._grid(6)
        group_of, centroid, counts, glo, ghi = Q.morton_groups(verts, tris, 5)
        self.assertEqual(group_of.shape, (tris.shape[0],))
        self.assertEqual(int(counts.sum()), tris.shape[0])
        self.assertTrue(np.all(counts[:-1] == 5))
        self.assertEqual(np.bincount(group_of, minlength=counts.size).tolist(), counts.tolist())

    def test_group_bounds_contain_their_triangles(self):
        verts, tris = self._grid(4)
        group_of, _, counts, glo, ghi = Q.morton_groups(verts, tris, 4)
        pts = verts[tris]
        for t in range(tris.shape[0]):
            g = group_of[t]
            self.assertTrue(np.all(pts[t].min(axis=0) >= glo[g] - 1e-12))
            self.assertTrue(np.all(pts[t].max(axis=0) <= ghi[g] + 1e-12))

    def test_morton_is_deterministic(self):
        verts, tris = self._grid(5)
        a = Q.morton_groups(verts, tris, 3)
        b = Q.morton_groups(verts, tris, 3)
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)

    def test_read_obj_triangles_and_bad_face(self):
        with tempfile.TemporaryDirectory() as d:
            ok = Path(d) / "ok.obj"
            ok.write_text("# c\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
            v, t = Q.read_obj(ok)
            self.assertEqual(v.shape, (3, 3))
            np.testing.assert_array_equal(t, [[0, 1, 2]])
            quad = Path(d) / "quad.obj"
            quad.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_obj(quad)

    def test_boxes_bound_children(self):
        left, right, group, _, _ = _tiny_tree()
        glo = np.array([[-1, -1, 1], [-1, -1, -2]], float)
        ghi = np.array([[1, 1, 2], [1, 1, -1]], float)
        lo, hi = Q.bound_boxes(left, right, group, glo, ghi)
        np.testing.assert_allclose(lo[0], [-1, -1, -2])
        np.testing.assert_allclose(hi[0], [1, 1, 2])


class TestWalk(unittest.TestCase):
    def test_walk_hier_and_exact_agree_on_the_tiny_tree(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        self.assertEqual(list(cls), [Q.INTERSECT, Q.INSIDE, Q.OUTSIDE])
        kept_h, tests_h, acc_h, pa_h = Q.walk_frustum(cls, left, right, group, 2, exact_stop=False)
        kept_e, tests_e, acc_e, pa_e = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True)
        self.assertEqual(list(kept_h), [True, False])
        self.assertEqual(list(kept_e), [True, False])
        self.assertEqual((tests_h, acc_h, pa_h), (3, 0, 0))
        self.assertEqual((tests_e, acc_e, pa_e), (3, 1, 0))

    def test_probability_accept_costs_no_test_and_keeps_extra(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        prob = np.array([0.9, 0.1, 0.1])
        kept, tests, acc, pa = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True, prob=prob, tau_hi=0.5)
        self.assertEqual((tests, acc, pa), (0, 1, 1))
        self.assertEqual(list(kept), [True, True])  # group 1 is outside the view but sits under the accepted root

    def test_walk_never_misses_a_hierarchical_keep(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        ref, _, _, _ = Q.walk_frustum(cls, left, right, group, 2, exact_stop=False)
        kept, _, _, _ = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True, prob=np.array([0.2, 0.9, 0.2]),
                                       tau_hi=0.5)
        self.assertTrue(np.all(kept[ref]))


class TestThresholdDistanceAndGuard(unittest.TestCase):
    def test_hand_case(self):
        probs = np.array([[0.9, 0.8], [0.3, 0.1]])
        inside = np.array([[True, False], [True, False]])
        # Accepted in order: 0.9 (inside), 0.8 (wrong), 0.3 (inside), 0.1 (wrong): wrong shares 0, 0.5, 1/3, 0.5.
        self.assertEqual(Q.choose_accept_tau(probs, inside, 0.0), 0.9)
        self.assertEqual(Q.choose_accept_tau(probs, inside, 0.34), 0.3)
        self.assertEqual(Q.choose_accept_tau(probs, inside, 0.5), 0.1)

    def test_nothing_meets_the_budget(self):
        probs = np.array([[0.9, 0.8]])
        inside = np.array([[False, False]])
        self.assertEqual(Q.choose_accept_tau(probs, inside, 0.001), float("inf"))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            Q.choose_accept_tau(np.ones((1, 2)), np.ones((1, 2), bool), -0.1)
        with self.assertRaises(ValueError):
            Q.choose_accept_tau(np.ones((1, 2)), np.ones((2, 2), bool), 0.1)

    def test_distance_rule_scores_near_nodes_higher(self):
        centres = np.array([[0.0, 0, 0], [0, 0, 5.0], [0, 0, 10.0]])
        p = Q.distance_probs([[0, 0, -1.0]], centres)
        self.assertEqual(p.dtype, np.float32)
        self.assertTrue(p[0, 0] > p[0, 1] > p[0, 2])
        self.assertAlmostEqual(float(p[0, 2]), 0.0, places=6)

    def test_guard_flags_output_that_is_the_same_on_every_view(self):
        same = np.tile(np.array([[0.9, 0.2, 0.1]]), (5, 1))
        reasons = Q.degenerate_reasons(same, 0.5)
        self.assertTrue(any("same on every view" in r for r in reasons))

    def test_guard_flags_keep_everything_and_drop_everything(self):
        varied = np.array([[0.9, 0.2], [0.1, 0.7]])
        self.assertTrue(any("keeps or drops everything" in r for r in Q.degenerate_reasons(varied, float("inf"))))
        self.assertTrue(any("keeps or drops everything" in r for r in Q.degenerate_reasons(varied, 0.0)))

    def test_guard_passes_a_network_that_decides(self):
        varied = np.array([[0.9, 0.2], [0.1, 0.7]])
        self.assertEqual(Q.degenerate_reasons(varied, 0.5), [])


class TestBinaryLayouts(unittest.TestCase):
    def test_tree_file_size_and_layout(self):
        left, right, group, lo, hi = _tiny_tree()
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_tree_bin(Path(d) / "tree.bin", left, right, group, lo, hi)
            raw = path.read_bytes()
        self.assertEqual(len(raw), 4 + 36 * 3)  # int32 N, 3 int32 arrays, 2 float32 (N, 3) arrays
        self.assertEqual(int(np.frombuffer(raw[:4], "<i4")[0]), 3)

    def test_planes_file_size(self):
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_planes_bin(Path(d) / "planes.bin", np.zeros((5, 6, 4)))
            self.assertEqual(path.stat().st_size, 5 * 24 * 4)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), views_stage(), train_stage(), probs_stage(), "
                      "timing_stage(),\n          score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_network_width_override_is_on_the_private_instance(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("NET.N_FEATURES = Q.N_FEATURES", text)
        self.assertNotIn("N_FEATURES = 5", text)

    def test_tool_arms_and_csv_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("learned:", "exact", "hier", "_walk.csv", "cpu_ns_median", "missed_groups", "prob_accepts",
                       "--self-check", "# power,", "prev_last"):
            self.assertIn(needle, text)

    def test_walk_has_no_push_back(self):
        self.assertNotIn("push_back", WALK_SRC.read_text(encoding="utf-8"))

    def test_walk_does_not_clear_kept_inside_the_timed_walk(self):
        text = WALK_SRC.read_text(encoding="utf-8")
        walk = text[text.index("WalkCounts Walk("):text.index("private:")]
        self.assertNotIn("fill_n", walk)

    def test_config_pins_are_digests_or_empty(self):
        # Pins are empty until the main session reads each file; once filled each must be a sha256 hex digest.
        for value in list(CFG["pins"].values()) + [CFG["tool_sha256"]] + [r["state_sha256"] for r in CFG["source_runs"].values()]:
            self.assertTrue(value == "" or (len(value) == 64 and all(c in "0123456789abcdef" for c in value)), value)
        self.assertNotIn("unit_radius", CFG)
        self.assertNotIn("min_free_gb", CFG)  # unused keys removed (re-audit S3-7)

    def test_config_matches_the_second_redesign(self):
        self.assertEqual(CFG["band"], [0.05, 0.8])  # exact early-stop walk share, chosen from geometry (re-audit S0-1)
        self.assertEqual(CFG["target_frac"], 0.0)  # second re-audit: evaluated poses look at the rig
        self.assertEqual(CFG["eval_views"], 48)
        self.assertEqual(CFG["walks"], 64)
        self.assertGreater(CFG["calib_views_per_mesh"], 0)
        self.assertNotEqual(CFG["calib_seed"], CFG["train_seed"])

    def test_views_read_tree_bin_and_the_flow_reports_inference(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("Q.read_tree_bin(", text)
        self.assertIn("inference_ns", text)
        self.assertIn("plus_vs_exact", text)
        self.assertIn("UNEARNED", text)
        self.assertIn("prob_accepts_dist", text)
        self.assertIn("Incomplete(f\"BLOCKED: {mesh}: power", text)

    def test_random_draws_only_in_the_split_and_pick_functions(self):
        text = (IDEA / "scripts" / "frustum_early_stop_core.py").read_text(encoding="utf-8")
        draws = [line for line in text.splitlines() if "rng = np.random.default_rng(" in line]
        self.assertEqual(len(draws), 2)  # split_views and pick_views only (repo rule 9)


if __name__ == "__main__":
    unittest.main()
