"""
Idea 118: the gate, the config, the pins, the tree under moving boxes, the network and the threshold on hand cases, the seeded
motion paths, the per-path tables, the stage list and the rule-9 check. They run no binaries and train no network beyond a few
hand rows.
Run: python -m unittest discover playground/118_refit_or_rebuild/tests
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

import refit_or_rebuild_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_file  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_refit_or_rebuild.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x118_refit_or_rebuild.cpp"
CFG = json.loads((IDEA / "configs" / "refit_or_rebuild.json").read_text(encoding="utf-8"))


def _four_group_tree():
    """Root 0 -> (1, 2); 1 -> (3, 4); 2 -> (5, 6); leaves 3..6 hold groups 0..3, the same shape as the tool's self-check."""
    left = np.array([1, 3, 5, -1, -1, -1, -1], np.int64)
    right = np.array([2, 4, 6, -1, -1, -1, -1], np.int64)
    group = np.array([-1, -1, -1, 0, 1, 2, 3], np.int64)
    triangles = np.array([4, 2, 2, 1, 1, 1, 1], np.int64)
    return Q.Tree(left=left, right=right, group=group, box_min=np.zeros((7, 3)), box_max=np.zeros((7, 3)),
                  triangles=triangles)


GROUP_BOXES = np.array([
    [0.0, 0.0, 0.0, 1.0, 1.0, 1.0],
    [5.0, 0.0, 0.0, 6.0, 1.0, 1.0],
    [0.0, 5.0, 0.0, 1.0, 6.0, 1.0],
    [5.0, 5.0, 0.0, 6.0, 6.0, 1.0],
])


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_declared_as_proposed(self):
        self.assertTrue(Q.DECLARED.startswith("PROPOSED 2026-11-13, not yet confirmed by the owner"))

    def test_reported_only_clause(self):
        self.assertIn("are reported only", Q.GATE)


class TestTree(unittest.TestCase):
    def test_refit_takes_the_union_of_the_groups(self):
        tree = _four_group_tree()
        bmin, bmax = Q.refit_boxes(tree, GROUP_BOXES[:, :3], GROUP_BOXES[:, 3:])
        np.testing.assert_allclose(bmin[0], [0.0, 0.0, 0.0])
        np.testing.assert_allclose(bmax[0], [6.0, 6.0, 1.0])
        np.testing.assert_allclose(bmax[1], [6.0, 1.0, 1.0])

    def test_sah_sum_of_the_hand_tree(self):
        tree = _four_group_tree()
        bmin, bmax = Q.refit_boxes(tree, GROUP_BOXES[:, :3], GROUP_BOXES[:, 3:])
        sa = Q.sah_per_node(tree, bmin, bmax)
        self.assertAlmostEqual(float(sa.sum()), 148.0)
        self.assertEqual(float(sa[3]), 0.0)  # a leaf has no SAH term

    def test_refit_rejects_a_wrong_group_count(self):
        with self.assertRaises(ValueError):
            Q.refit_boxes(_four_group_tree(), GROUP_BOXES[:3, :3], GROUP_BOXES[:3, 3:])

    def test_node_depths(self):
        np.testing.assert_array_equal(Q.node_depths(_four_group_tree()), [0, 1, 1, 2, 2, 2, 2])

    def test_learned_roots_are_top_most_inner_nodes(self):
        tree = _four_group_tree()
        self.assertEqual(Q.learned_rebuild_roots([0.1] * 7, 0.5, tree), [0])
        self.assertEqual(Q.learned_rebuild_roots([0.9, 0.1, 0.1, 0.0, 0.0, 0.0, 0.0], 0.5, tree), [1, 2])
        self.assertEqual(Q.learned_rebuild_roots([0.9] * 7, 0.5, tree), [])

    def test_build_tree_shape_depends_only_on_the_count(self):
        a = Q.build_tree(np.array([[0.0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]), np.ones(4, np.int64))
        b = Q.build_tree(np.array([[3.0, 9, 1], [0, 2, 5], [1, 1, 1], [7, 0, 0]]), np.ones(4, np.int64))
        np.testing.assert_array_equal(a.left, b.left)
        np.testing.assert_array_equal(a.right, b.right)


class TestNetwork(unittest.TestCase):
    def test_logistic_separates_a_line(self):
        x = np.linspace(-2.0, 2.0, 41)[:, None]
        good = x[:, 0] > 0.0
        w = Q.fit_logistic(x, good, steps=300)
        p = Q.predict_keep(w, np.array([[1.5], [-1.5]]))
        self.assertGreater(p[0], 0.5)
        self.assertLess(p[1], 0.5)

    def test_logistic_needs_both_classes(self):
        with self.assertRaises(ValueError):
            Q.fit_logistic(np.ones((4, 2)), np.ones(4, bool))

    def test_tau_on_a_hand_case(self):
        probs = np.array([[0.1, 0.4, 0.6, 0.9]])
        good = np.array([[True, True, True, True]])
        self.assertAlmostEqual(Q.choose_refit_tau(probs, good, 0.25), 0.4)

    def test_tau_with_no_budget(self):
        probs = np.array([[0.1, 0.4, 0.6, 0.9]])
        good = np.array([[True, True, True, True]])
        self.assertAlmostEqual(Q.choose_refit_tau(probs, good, 0.0), 0.1)

    def test_tau_rejects_a_negative_budget(self):
        with self.assertRaises(ValueError):
            Q.choose_refit_tau(np.zeros((1, 2)), np.ones((1, 2), bool), -0.1)


class TestInputs(unittest.TestCase):
    def test_group_box_is_a_cube_of_side_root_area(self):
        boxes = Q.group_boxes_from_table(np.array([[0.0, 0.0, 0.0]]), np.array([4.0]))
        np.testing.assert_allclose(boxes, [[-1.0, -1.0, -1.0, 1.0, 1.0, 1.0]])

    def test_group_box_rejects_a_zero_area(self):
        with self.assertRaises(ValueError):
            Q.group_boxes_from_table(np.zeros((1, 3)), np.array([0.0]))

    def test_motion_paths_are_seeded_and_frame0_is_the_input(self):
        boxes0 = np.vstack([GROUP_BOXES, GROUP_BOXES + np.array([0.0, 0.0, 2.0, 0.0, 0.0, 2.0])])
        a = Q.split_motion_paths(boxes0, paths=3, frames=4, seed=5)
        b = Q.split_motion_paths(boxes0, paths=3, frames=4, seed=5)
        np.testing.assert_array_equal(a, b)
        for p in range(3):
            np.testing.assert_allclose(a[p, 0], boxes0)

    def test_motion_paths_move_a_slab_and_keep_the_rest(self):
        boxes0 = np.vstack([GROUP_BOXES, GROUP_BOXES + np.array([0.0, 0.0, 2.0, 0.0, 0.0, 2.0])])
        out = Q.split_motion_paths(boxes0, paths=2, frames=4, seed=9)
        for p in range(2):
            moved = np.any(np.abs(out[p, -1] - out[p, 0]) > 1e-9, axis=1)
            self.assertTrue(moved.any())
            self.assertFalse(moved.all())


class TestTables(unittest.TestCase):
    def test_frame_tables_shapes_and_leaf_labels(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tri = np.array([1, 2, 3, 4], np.int64)
        tree = Q.build_tree(centres, tri)
        base = Q.group_boxes_from_table(centres, np.ones(4))
        frames = np.stack([base, base + 0.5 * np.arange(4)[:, None] * np.array([1, 0, 0, 1, 0, 0]),
                           base + np.arange(4)[:, None] * np.array([0, 0.4, 0, 0, 0.4, 0])])
        out = Q.frame_tables(tree, frames)
        n = int(tree.left.shape[0])
        self.assertEqual(out["sa_refit"].shape, (3, n))
        self.assertEqual(out["sa_fresh"].shape, (3, n))
        self.assertEqual(out["features"].shape, (3, n, 5))
        self.assertFalse(out["good"][:, tree.left < 0].any())
        np.testing.assert_array_equal(out["inner"], tree.left >= 0)


class TestConfig(unittest.TestCase):
    def test_recipe(self):
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (5, 20, 20261318))
        self.assertEqual((CFG["split"]["train"], CFG["split"]["calib"], CFG["split"]["paths"]), (12, 4, 24))
        self.assertEqual(CFG["frames"], 32)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))

    def test_pins_are_declared_and_empty(self):
        self.assertEqual(CFG["tool_sha256"], "")
        self.assertTrue(CFG["pins"])
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")

    def test_full_run_names_9_meshes(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)

    def test_tool_path_is_idea_118s(self):
        self.assertEqual(CFG["tool"], "build-variants/x118/bin/nosp_x118_refit_or_rebuild.exe")


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), motion_stage(), train_stage(), timing_stage(), "
                      "score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_has_the_rebuild_and_the_order_rule(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("RebuildSubtree", "ChooseRoots", "DrawOrder", "_update.csv", "steady_clock"):
            self.assertIn(needle, text)

    def test_rule9_is_clean_for_the_core_and_the_flow(self):
        self.assertEqual(check_file(IDEA / "scripts" / "refit_or_rebuild_core.py"), [])
        self.assertEqual(check_file(RUN_FLOW), [])


if __name__ == "__main__":
    unittest.main()
