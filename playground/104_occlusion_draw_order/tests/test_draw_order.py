"""
Idea 104: the gate, the config, the pins, the order rules and the stage list. No binary is run and no torch is imported;
the flow module is read as text and the pinned files are hashed.
Run: python -m unittest discover playground/104_occlusion_draw_order/tests
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import order_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_draw_order.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
README = IDEA / "README.md"
CFG = json.loads((IDEA / "configs" / "draw_order.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_node_core():
    """Idea 100's node_core by path (pure numpy); its tree builder makes the test trees."""
    name = "idea100_node_core_test"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / CFG["node_core"])
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


N100 = _load_node_core()


def _four_group_tree():
    """Groups 0..3 on the x axis at x = 0, 10, 20, 30. Nodes: 0 root, 1 = {g0, g1}, 2 = {g2, g3}, 3..6 the leaves g0..g3."""
    centroids = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [20.0, 0.0, 0.0], [30.0, 0.0, 0.0]])
    return N100.build_tree(centroids, np.ones(4, np.int64))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_front_to_back", "ci_upper_vs_front_to_back"})

    def test_declared_by_the_owner(self):
        self.assertIn("by the owner in the goal (round 50)", Q.DECLARED)
        self.assertNotIn("PROPOSED", Q.DECLARED)

    def test_holes_and_overdraw_reported_only(self):
        self.assertIn("Overdraw is reported", Q.GATE)


class TestOrders(unittest.TestCase):
    def test_front_to_back_nearest_first_from_the_left(self):
        tree = _four_group_tree()
        self.assertEqual(Q.front_to_back(tree, [-5.0, 0.0, 0.0]).tolist(), [0, 1, 2, 3])

    def test_front_to_back_nearest_first_from_the_right(self):
        tree = _four_group_tree()
        self.assertEqual(Q.front_to_back(tree, [35.0, 0.0, 0.0]).tolist(), [3, 2, 1, 0])

    def test_front_to_back_is_a_permutation(self):
        tree = _four_group_tree()
        order = Q.front_to_back(tree, [12.0, 4.0, -3.0])
        self.assertEqual(sorted(order.tolist()), [0, 1, 2, 3])

    def test_order_groups_by_descending_score(self):
        tree = _four_group_tree()
        # node ids: 0 root, 1 {g0, g1}, 2 {g2, g3}, 3 g0, 4 g1, 5 g2, 6 g3
        scores = np.array([0.0, 0.1, 0.8, 0.0, 0.0, 0.2, 0.9])
        self.assertEqual(Q.order_groups(scores, tree).tolist(), [3, 2, 0, 1])

    def test_order_groups_ties_keep_leaf_order(self):
        tree = _four_group_tree()
        self.assertEqual(Q.order_groups(np.zeros(7), tree).tolist(), [0, 1, 2, 3])

    def test_order_groups_rejects_wrong_node_count(self):
        tree = _four_group_tree()
        with self.assertRaises(ValueError):
            Q.order_groups(np.zeros(3), tree)

    def test_order_groups_rejects_non_finite(self):
        tree = _four_group_tree()
        scores = np.zeros(7)
        scores[2] = np.nan
        with self.assertRaises(ValueError):
            Q.order_groups(scores, tree)

    def test_nearest_box_distance_zero_inside_and_linear_outside(self):
        lo = np.zeros((1, 3))
        hi = np.full((1, 3), 2.0)
        self.assertEqual(Q.nearest_box_distance(lo, hi, [1.0, 1.0, 1.0])[0], 0.0)
        self.assertAlmostEqual(Q.nearest_box_distance(lo, hi, [5.0, 1.0, 1.0])[0], 3.0)

    def test_nearest_box_distance_rejects_shape(self):
        with self.assertRaises(ValueError):
            Q.nearest_box_distance(np.zeros((2, 3)), np.zeros((3, 3)), [0.0, 0.0, 0.0])

    def test_regression_targets_are_log1p(self):
        np.testing.assert_allclose(Q.regression_targets([0.0, 3.0, 99.0]),
                                   np.log1p([0.0, 3.0, 99.0]).astype(np.float32), rtol=1e-6)

    def test_regression_targets_reject_negative(self):
        with self.assertRaises(ValueError):
            Q.regression_targets([1.0, -1.0])

    def test_check_order(self):
        self.assertEqual(Q.check_order([3, 2, 1, 0], 4).tolist(), [3, 2, 1, 0])
        with self.assertRaises(ValueError):
            Q.check_order([0, 0, 2, 3], 4)
        with self.assertRaises(ValueError):
            Q.check_order([0, 1, 2], 4)

    def test_learned_arm_names(self):
        self.assertEqual(Q.learned_arm(1337), "learned_seed1337")
        self.assertEqual((Q.FRONT, Q.FRONT_B), ("front_to_back", "front_to_back_b"))

    def test_leaf_node_of_group(self):
        tree = _four_group_tree()
        self.assertEqual(Q.leaf_node_of_group(tree, 4).tolist(), [3, 4, 5, 6])
        with self.assertRaises(ValueError):
            Q.leaf_node_of_group(tree, 3)

    def test_subtree_pixel_sums(self):
        tree = _four_group_tree()
        # node ids: 0 root, 1 {g0, g1}, 2 {g2, g3}, 3..6 the leaves g0..g3
        sums = Q.subtree_pixel_sums(np.array([[1.0, 2.0, 4.0, 8.0], [0.0, 0.0, 1.0, 1.0]]), tree)
        np.testing.assert_array_equal(sums[0], np.array([15, 3, 12, 1, 2, 4, 8], np.float32))
        np.testing.assert_array_equal(sums[1], np.array([2, 0, 2, 0, 0, 1, 1], np.float32))
        with self.assertRaises(ValueError):
            Q.subtree_pixel_sums(np.zeros((2, 3)), tree)

    def test_no_random_draw_outside_split_functions(self):
        text = (IDEA / "scripts" / "order_core.py").read_text(encoding="utf-8")
        self.assertNotIn("default_rng", text)
        self.assertNotIn("np.random", text)


class TestConfig(unittest.TestCase):
    def test_recipe(self):
        self.assertEqual(CFG["shader_steps"], 64)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))
        self.assertEqual(CFG["renderer_required"], "RTX 3080")

    def test_recorded_pins_match_their_files(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins.update(run["group_pins"])
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
        pins[CFG["tool"]] = CFG["tool_sha256"]
        for rel, want in pins.items():
            if not want:
                continue  # an empty pin is INCOMPLETE in the flow until the main session fills it
            with self.subTest(rel=rel):
                self.assertEqual(_sha(REPO / rel), want)

    def test_full_run_names_9_group_files(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)

    def test_tool_path(self):
        self.assertEqual(CFG["tool"], "build-variants/x104/bin/nosp_x104_draw_order.exe")


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), "
                      "orders_stage(), draw_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_cli_names(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ('"--mode", "labels"', '"--mode", "draw"', '"--order"', '"--shader-steps"', '"--self-check"',
                       '"--draws"', '"--order-seed"', '"--node-of-group"', '"--nodes"', '"--allow-battery"'):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)

    def test_every_flow_flag_is_one_the_tool_accepts(self):
        # The value flags and switches of nosp_x104_draw_order's ParseArgs (kValueFlags and the three switches).
        accepted = {"--mode", "--mesh", "--poses", "--view-rows", "--out", "--width", "--height", "--fovy", "--warmup",
                    "--repeats", "--draws", "--order-seed", "--max-group", "--shader-steps", "--order", "--node-of-group",
                    "--nodes", "--self-check", "--no-discrete", "--allow-battery"}
        flags = set(re.findall(r'"(--[a-z-]+)"', RUN_FLOW.read_text(encoding="utf-8")))
        self.assertTrue(flags)
        self.assertEqual(flags - accepted, set())

    def test_labels_and_draw_read_the_tool_output_names(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_group_pixels.bin"', text)
        self.assertIn('_rows.txt"', text)
        self.assertIn('f"{prefix}_node_pixels.f32"', text)
        self.assertNotIn("G.tool_arguments", text)

    def test_readme_status_line(self):
        self.assertIn("PLANNED, implementation only; gate proposed, not confirmed; not built, not run",
                      README.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
