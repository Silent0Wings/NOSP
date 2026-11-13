"""
Idea 120: the gate, the frustum math, the walk semantics, the threshold rule, the features, the binary layouts and the stage
list. Pure tests: no binary is run, no training, no GL. The C++ tool's self-check is run by the flow, not here.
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

    def test_gate_is_declared_as_proposed(self):
        self.assertIn("PROPOSED 2026-11-13, not yet confirmed by the owner", Q.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_and_two_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_hier", "ci_upper_vs_hier"})

    def test_holes_and_correctness_reported_only(self):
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

    def test_look_at_forwards_point_at_the_rig(self):
        fwd = Q.look_at_forwards([[0, 0, 5.0], [3.0, 0, 0]], [0, 0, 0])
        np.testing.assert_allclose(fwd, [[0, 0, -1], [-1, 0, 0]], atol=1e-12)


class TestOrientationsAndCameras(unittest.TestCase):
    def test_split_orientations_is_seeded(self):
        f = np.tile([[0.0, 0.0, -1.0]], (50, 1))
        a = Q.split_orientations(f, 20.0, 7)
        b = Q.split_orientations(f, 20.0, 7)
        c = Q.split_orientations(f, 20.0, 8)
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.allclose(a, c))

    def test_split_orientations_stays_near_the_forward(self):
        f = np.tile([[0.0, 1.0, 0.0]], (200, 1))  # up: the helper axis changes
        out = Q.split_orientations(f, 20.0, 3)
        angle = np.degrees(np.arccos(np.clip(out @ np.array([0.0, 1.0, 0.0]), -1, 1)))
        self.assertTrue(np.all(angle <= 30.0))
        np.testing.assert_allclose(np.linalg.norm(out, axis=1), 1.0)

    def test_split_train_cameras_radii_in_range(self):
        cams = Q.split_train_cameras([1.0, 2.0, 3.0], 2.0, 1.0, 3.0, 300, 11)
        r = np.linalg.norm(cams - np.array([1.0, 2.0, 3.0]), axis=1) / 2.0
        self.assertTrue(np.all((r >= 1.0 - 1e-9) & (r <= 3.0 + 1e-9)))
        np.testing.assert_array_equal(cams, Q.split_train_cameras([1.0, 2.0, 3.0], 2.0, 1.0, 3.0, 300, 11))

    def test_features_shape_and_rig_rejected(self):
        feats = Q.frustum_features([[0, 0, 4.0], [4.0, 0, 0]], [[0, 0, -1.0], [-1.0, 0, 0]], [0, 0, 0], 2.0)
        self.assertEqual(feats.shape, (2, Q.N_FEATURES))
        self.assertEqual(feats.dtype, np.float32)
        with self.assertRaises(ValueError):
            Q.frustum_features([[0, 0, 0.0]], [[0, 0, -1.0]], [0, 0, 0], 2.0)


class TestTreeAndWalk(unittest.TestCase):
    def test_bound_boxes_cover_children(self):
        left, right, group, _, _ = _tiny_tree()
        glo = np.array([[-1, -1, 1], [-1, -1, -2]], float)
        ghi = np.array([[1, 1, 2], [1, 1, -1]], float)
        lo, hi = Q.bound_boxes(left, right, group, glo, ghi)
        np.testing.assert_allclose(lo[0], [-1, -1, -2])
        np.testing.assert_allclose(hi[0], [1, 1, 2])

    def test_walk_hier_and_exact_agree_on_the_tiny_tree(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        self.assertEqual(list(cls), [Q.INTERSECT, Q.INSIDE, Q.OUTSIDE])
        kept_h, tests_h, acc_h = Q.walk_frustum(cls, left, right, group, 2, exact_stop=False)
        kept_e, tests_e, acc_e = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True)
        self.assertEqual(list(kept_h), [True, False])
        self.assertEqual(list(kept_e), [True, False])
        self.assertEqual((tests_h, acc_h), (3, 0))
        self.assertEqual((tests_e, acc_e), (3, 1))

    def test_learned_accept_costs_no_test_and_keeps_extra(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        prob = np.array([0.9, 0.1, 0.1])
        kept, tests, acc = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True, prob=prob, tau_hi=0.5)
        self.assertEqual((tests, acc), (0, 1))
        self.assertEqual(list(kept), [True, True])  # group 1 is outside the view but sits under the accepted root

    def test_walk_never_misses_a_hierarchical_keep(self):
        left, right, group, lo, hi = _tiny_tree()
        cls = Q.classify_nodes(np.stack([_z_plane()]), lo, hi)[0]
        ref, _, _ = Q.walk_frustum(cls, left, right, group, 2, exact_stop=False)
        kept, _, _ = Q.walk_frustum(cls, left, right, group, 2, exact_stop=True, prob=np.array([0.2, 0.9, 0.2]), tau_hi=0.5)
        self.assertTrue(np.all(kept[ref]))


class TestThreshold(unittest.TestCase):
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

    def test_tool_arms_and_csv_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("learned:", "exact", "hier", "_walk.csv", "cpu_ns_median", "missed_groups", "--self-check"):
            self.assertIn(needle, text)

    def test_walk_has_no_push_back(self):
        self.assertNotIn("push_back", WALK_SRC.read_text(encoding="utf-8"))

    def test_config_pins_empty_until_confirmed(self):
        self.assertEqual(CFG["tool_sha256"], "")
        self.assertTrue(all(v == "" for v in CFG["pins"].values()))
        self.assertIsNone(CFG["unit_radius"])

    def test_random_draws_only_in_the_split_functions(self):
        text = (IDEA / "scripts" / "frustum_early_stop_core.py").read_text(encoding="utf-8")
        draws = [line for line in text.splitlines() if "rng = np.random.default_rng(" in line]
        self.assertEqual(len(draws), 2)  # split_orientations and split_train_cameras only (repo rule 9)


if __name__ == "__main__":
    unittest.main()
