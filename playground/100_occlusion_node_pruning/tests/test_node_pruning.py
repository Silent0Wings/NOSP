"""
Idea 100: the gate, the tree, the labels, the walk, the threshold, the camera features, the removal rows, the split, the
config and the stage list. Pure tests: no binary is run, no torch is imported, the flow module is read as text only.
Run: python -m unittest discover playground/100_occlusion_node_pruning/tests
"""
from __future__ import annotations

import hashlib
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

import node_core as Q  # noqa: E402
import train_nodes as TN  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_node_pruning.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TRAIN_NODES = IDEA / "scripts" / "train_nodes.py"
NODE_CORE = IDEA / "scripts" / "node_core.py"
CFG = json.loads((IDEA / "configs" / "node_pruning.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _line_tree() -> Q.Tree:
    """Four groups on a line at x = 0, 1, 2, 3: root 0; nodes 1 ([0, 1]) and 2 ([2, 3]); leaves 3 (g0), 4 (g1), 5 (g2), 6 (g3)."""
    centroids = np.array([[0.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0], [3.0, 0, 0]])
    return Q.build_tree(centroids, np.array([10, 20, 30, 40]))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_declared_in_round_50(self):
        self.assertIn("round 50", Q.DECLARED)

    def test_one_row_per_tier_against_back_face(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_backface", "ci_upper_vs_backface"})

    def test_holes_reported_only(self):
        self.assertIn("Holes are reported only", Q.GATE)


class TestTree(unittest.TestCase):
    def test_every_group_in_exactly_one_leaf(self):
        rng = np.random.default_rng(5)  # test data only, not a flow draw
        tree = Q.build_tree(rng.random((9, 3)), np.arange(1, 10))
        leaves = tree.group[tree.left < 0]
        self.assertEqual(sorted(leaves.tolist()), list(range(9)))

    def test_boxes_contain_children(self):
        rng = np.random.default_rng(6)
        tree = Q.build_tree(rng.random((11, 3)), np.ones(11, np.int64))
        for k in np.flatnonzero(tree.left >= 0):
            for child in (tree.left[k], tree.right[k]):
                self.assertTrue((tree.box_min[k] <= tree.box_min[child] + 1e-12).all())
                self.assertTrue((tree.box_max[k] >= tree.box_max[child] - 1e-12).all())

    def test_breadth_first_and_triangle_sums(self):
        tree = _line_tree()
        self.assertEqual(tree.left.tolist(), [1, 3, 5, -1, -1, -1, -1])
        self.assertEqual(tree.right.tolist(), [2, 4, 6, -1, -1, -1, -1])
        self.assertEqual(tree.group.tolist(), [-1, -1, -1, 0, 1, 2, 3])
        self.assertEqual(tree.triangles.tolist(), [100, 30, 70, 10, 20, 30, 40])

    def test_deterministic_with_ties(self):
        same = np.zeros((5, 3))
        a, b = Q.build_tree(same, np.ones(5, np.int64)), Q.build_tree(same, np.ones(5, np.int64))
        np.testing.assert_array_equal(a.group, b.group)
        self.assertEqual(sorted(a.group[a.left < 0].tolist()), list(range(5)))

    def test_single_group_is_one_leaf(self):
        tree = Q.build_tree(np.zeros((1, 3)), np.array([7]))
        self.assertEqual(tree.left.tolist(), [-1])
        self.assertEqual(tree.triangles.tolist(), [7])

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            Q.build_tree(np.zeros((0, 3)), np.zeros(0))
        with self.assertRaises(ValueError):
            Q.build_tree(np.zeros((2, 3)), np.ones(3))


class TestNodeLabels(unittest.TestCase):
    def test_inner_node_visible_when_any_group_under_it_is(self):
        lab = Q.node_labels(np.array([[0, 1, 0, 0], [0, 0, 0, 0]], bool), _line_tree())
        self.assertEqual(lab[0].tolist(), [True, True, False, False, True, False, False])
        self.assertEqual(lab[1].tolist(), [False] * 7)

    def test_shape_check(self):
        with self.assertRaises(ValueError):
            Q.node_labels(np.zeros((1, 3), bool), _line_tree())


class TestWalk(unittest.TestCase):
    def test_tau_zero_keeps_everything(self):
        kept, tested = Q.walk(np.full(7, 0.5), 0.0, _line_tree())
        self.assertTrue(kept.all())
        self.assertEqual(tested, 7)

    def test_dropped_node_removes_its_whole_subtree(self):
        keep = np.array([0.9, 0.1, 0.9, 0.9, 0.9, 0.9, 0.9])  # node 1 (groups 0 and 1) is below tau
        kept, tested = Q.walk(keep, 0.5, _line_tree())
        self.assertEqual(kept.tolist(), [False, False, True, True])
        self.assertEqual(tested, 5)  # root, node 1 (dropped: its children are not read), node 2, leaves 5 and 6

    def test_tau_above_every_probability_keeps_nothing(self):
        kept, tested = Q.walk(np.full(7, 0.5), 2.0, _line_tree())
        self.assertFalse(kept.any())
        self.assertEqual(tested, 1)

    def test_batch_equals_single(self):
        tree = _line_tree()
        rng = np.random.default_rng(3)
        keep = rng.random((4, 7))
        kept, tested = Q.walk_batch(keep, 0.4, tree)
        for i in range(4):
            k1, t1 = Q.walk(keep[i], 0.4, tree)
            self.assertEqual(kept[i].tolist(), k1.tolist())
            self.assertEqual(int(tested[i]), t1)


class TestChooseTau(unittest.TestCase):
    def test_hand_case_budget_quarter(self):
        probs = np.array([[0.9, 0.2, 0.8, 0.9, 0.9, 0.9, 0.9]])
        vis = np.array([[True, True, True, True]])
        # tau 0.8 drops groups 0 and 1 (half of the visible groups), 0.2 drops none: the largest within 0.25 is 0.2
        self.assertEqual(Q.choose_tau(probs, vis, _line_tree(), 0.25), 0.2)

    def test_hand_case_budget_half(self):
        probs = np.array([[0.9, 0.2, 0.8, 0.9, 0.9, 0.9, 0.9]])
        vis = np.array([[True, True, True, True]])
        self.assertEqual(Q.choose_tau(probs, vis, _line_tree(), 0.5), 0.8)

    def test_non_removable_groups_make_no_hole(self):
        probs = np.array([[0.9, 0.2, 0.8, 0.9, 0.9, 0.9, 0.9]])
        vis = np.array([[True, True, True, True]])
        # tau 0.8 drops groups 0 and 1; both are non-removable (always drawn), so no hole: 0.8 is allowed at budget 0,
        # where without the removable flags only 0.2 is (a larger tau drops a removable group)
        removable = np.array([False, False, True, True])
        self.assertEqual(Q.choose_tau(probs, vis, _line_tree(), 0.0, removable), 0.8)
        self.assertEqual(Q.choose_tau(probs, vis, _line_tree(), 0.0), 0.2)

    def test_no_visible_group_returns_largest_candidate(self):
        probs = np.array([[0.9, 0.2, 0.8, 0.9, 0.9, 0.9, 0.9]])
        self.assertEqual(Q.choose_tau(probs, np.zeros((1, 4), bool), _line_tree(), 0.0), 0.9)

    def test_negative_budget_rejected(self):
        with self.assertRaises(ValueError):
            Q.choose_tau(np.zeros((1, 7)), np.zeros((1, 4), bool), _line_tree(), -0.1)


class TestCameraAndRows(unittest.TestCase):
    def test_camera_features(self):
        f = Q.camera_features(np.array([[3.0, 0, 0], [0, 0, -2.0]]), np.zeros(3), 1.0)
        self.assertEqual(f.shape, (2, 5))
        self.assertEqual(f.dtype, np.float32)
        np.testing.assert_allclose(f[0], [1.0, 0.0, 0.0, np.log(3.0), 1.0], rtol=1e-6)
        np.testing.assert_allclose(f[1], [0.0, 0.0, -1.0, np.log(2.0), 1.0], rtol=1e-6)

    def test_camera_features_reject_rig_centre(self):
        with self.assertRaises(ValueError):
            Q.camera_features(np.zeros((1, 3)), np.zeros(3), 1.0)

    def test_viewmask_rows_remove_only_removable_unkept(self):
        kept = np.array([[True, False, False], [False, False, True]])
        removable = np.array([True, True, False])
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.viewmask_rows(Path(tmp) / "m.bin", kept, removable)
            raw = np.fromfile(path, np.uint8).reshape(2, 3)
        self.assertEqual(raw.tolist(), [[0, 1, 0], [1, 1, 0]])


class TestSplitAndNet(unittest.TestCase):
    def test_split_holdout_partitions_rows(self):
        fit, held = TN.split_holdout(50, 1337)
        self.assertEqual(held.size, 5)
        self.assertEqual(sorted(np.concatenate([fit, held]).tolist()), list(range(50)))
        self.assertEqual(set(fit.tolist()) & set(held.tolist()), set())

    def test_split_holdout_is_seeded(self):
        a, b = TN.split_holdout(40, 7), TN.split_holdout(40, 7)
        np.testing.assert_array_equal(a[1], b[1])
        self.assertNotEqual(TN.split_holdout(40, 7)[1].tolist(), TN.split_holdout(40, 8)[1].tolist())

    def test_train_module_imports_no_torch_at_top(self):
        text = TRAIN_NODES.read_text(encoding="utf-8")
        head = text.split("def split_holdout", 1)[0]
        self.assertNotIn("import torch", head)
        self.assertNotIn("import onnxruntime", head)

    def test_node_core_is_numpy_only(self):
        text = NODE_CORE.read_text(encoding="utf-8")
        for name in ("torch", "onnxruntime", "run_flow", "idea"):
            self.assertNotIn(f"import {name}", text)


class TestConfig(unittest.TestCase):
    def test_plan_settings(self):
        self.assertEqual(CFG["rays"], 128)
        self.assertEqual(CFG["hidden"], [256, 256, 256])
        self.assertEqual(CFG["learning_rate"], 0.001)
        self.assertEqual((CFG["max_steps"], CFG["patience"]), (3000, 300))
        self.assertEqual(CFG["hole_budget"], 0.001)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"], CFG["quick_repeats"]), (512, 5, 20, 3))
        self.assertEqual(CFG["order_seed"], 20261300)
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))

    def test_filled_pins_match_their_files(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins[f"{run['idea95_root']}/state.json"] = run["idea95_state_sha256"]
            pins.update(run["group_pins"])
        for rel, want in pins.items():
            if want:
                with self.subTest(rel=rel):
                    self.assertEqual(_sha(REPO / rel), want)

    def test_tool_path(self):
        self.assertEqual(CFG["tool"], "build-variants/x100/bin/nosp_x100_node_pruning.exe")


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), "
                      "masks_stage(), early_guards_stage(), draw_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_draw_arms(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("backface=backface_point", text)
        self.assertIn("net_seed{int(s)}=viewmask:", text)
        self.assertIn('"--mode", "labels"', text)


if __name__ == "__main__":
    unittest.main()
