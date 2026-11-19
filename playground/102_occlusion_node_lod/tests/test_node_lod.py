"""
Idea 102: the gate, the config, the cover walk, the image budget, the greedy labels, the distance-rule fit on the SSE table,
the full-mesh guard, the class weights, the PSNR floor and the stage list. No binary is run and torch is not imported; the
tree is idea 100's node_core, loaded by path.
Run: python -m unittest discover playground/102_occlusion_node_lod/tests
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import lod_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_node_lod.md"
README = IDEA / "README.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "lod_core.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x102_node_lod.cpp"
CFG = json.loads((IDEA / "configs" / "node_lod.json").read_text(encoding="utf-8"))

_spec = importlib.util.spec_from_file_location("idea100_node_core_test", IDEA.parent / "100_occlusion_node_pruning"
                                               / "scripts" / "node_core.py")
N100 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = N100
_spec.loader.exec_module(N100)


def _small_tree():
    """Four groups on a line: the tree's nodes are 0 (root), 1, 2 (its children), 3..6 (the leaves)."""
    centroid = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]])
    return N100.build_tree(centroid, np.array([5, 6, 7, 8]))


def _three_node_tree():
    """Node 0 (root) over node 1 (group 0) and node 2 (group 1); the triangles of a node are the sum over its groups."""
    return SimpleNamespace(left=np.array([1, -1, -1]), right=np.array([2, -1, -1]), group=np.array([-1, 0, 1]),
                           triangles=np.array([14, 4, 10]))


# The SSE table of one view: group 0 has error 1 at level 1 and 3 at level 2; group 1 has 2 and 5. So the node costs are
# root (3, 8), node 1 (1, 3) and node 2 (2, 5), as (level 1, level 2).
_SSE_3 = np.array([[[1.0, 3.0], [2.0, 5.0]]])


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_every(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_distance", "ci_upper_vs_distance"})

    def test_declared_by_the_owner_in_round_50(self):
        self.assertEqual(Q.DECLARED, "Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
                                     "(plan_occlusion_node_lod.md section 2)")

    def test_readme_uses_the_round_50_wording(self):
        self.assertIn("declared by the owner in round 50", README.read_text(encoding="utf-8"))


class TestCover(unittest.TestCase):
    def test_all_full_gives_group_zero(self):
        tree = _small_tree()
        own = np.zeros((2, tree.left.shape[0]), np.int64)
        levels, visited = Q._cover(own, tree)
        np.testing.assert_array_equal(levels, np.zeros((2, 4), np.uint8))
        self.assertTrue((visited == tree.left.shape[0]).all())

    def test_coarse_root_covers_every_group(self):
        tree = _small_tree()
        own = np.zeros((1, tree.left.shape[0]), np.int64)
        own[0, 0] = 2
        levels, visited = Q._cover(own, tree)
        np.testing.assert_array_equal(levels, [[2, 2, 2, 2]])
        self.assertEqual(int(visited[0]), 1)

    def test_mid_node_covers_its_subtree_only(self):
        tree = _small_tree()
        own = np.zeros((1, tree.left.shape[0]), np.int64)
        left_child = int(tree.left[0])
        own[0, left_child] = 1
        levels, _ = Q._cover(own, tree)
        np.testing.assert_array_equal(levels, [[1, 1, 0, 0]])

    def test_choose_levels_uses_argmax(self):
        tree = _small_tree()
        logits = np.zeros((1, tree.left.shape[0], 3))
        logits[0, 0, 1] = 5.0  # root prefers level 1
        levels, _ = Q.choose_levels(logits, tree)
        np.testing.assert_array_equal(levels, [[1, 1, 1, 1]])

    def test_bad_shape_and_level(self):
        tree = _small_tree()
        with self.assertRaises(ValueError):
            Q.choose_levels(np.zeros((1, 2, 3)), tree)
        with self.assertRaises(ValueError):
            Q._cover(np.full((1, tree.left.shape[0]), 3), tree)


class TestImageBudget(unittest.TestCase):
    def test_formula(self):
        # 3 * 2 * 3 pixel values, 255^2 each, over 10^(40 / 10) = 10^4
        self.assertAlmostEqual(Q.image_budget(40.0, 2, 3), 117.045, places=9)

    def test_budget_gives_exactly_the_floor(self):
        budget = Q.image_budget(40.0, 4, 5)
        self.assertAlmostEqual(10.0 * np.log10(3 * 4 * 5 * 255.0 ** 2 / budget), 40.0, places=9)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.image_budget(float("nan"), 4, 5)
        with self.assertRaises(ValueError):
            Q.image_budget(40.0, 0, 5)


class TestGroupCosts(unittest.TestCase):
    def test_group_matrix_of_the_three_node_tree(self):
        m = Q.node_group_matrix(_three_node_tree())
        np.testing.assert_array_equal(m, [[True, True], [True, False], [False, True]])

    def test_node_costs_sum_the_subtree(self):
        cost = Q.node_costs(_SSE_3, _three_node_tree())
        np.testing.assert_array_equal(cost[0], [[3.0, 8.0], [1.0, 3.0], [2.0, 5.0]])

    def test_sse_shape_is_checked(self):
        with self.assertRaises(ValueError):
            Q.node_costs(np.zeros((1, 3, 2)), _three_node_tree())
        with self.assertRaises(ValueError):
            Q.node_costs(-np.ones((1, 2, 2)), _three_node_tree())


class TestGreedyLabels(unittest.TestCase):
    def test_coarsest_root_fits(self):
        out = Q.labels_from_sse(_SSE_3, _three_node_tree(), 8.0)
        self.assertEqual(out.dtype, np.uint8)
        np.testing.assert_array_equal(out, [[2, 0, 0]])

    def test_root_at_level_1_decides_the_subtree(self):
        np.testing.assert_array_equal(Q.labels_from_sse(_SSE_3, _three_node_tree(), 6.0), [[1, 0, 0]])

    def test_walk_descends_and_takes_the_leaf_that_fits(self):
        # The root fits neither level, node 1 takes level 1 (cost 1), node 2 needs 2 more than the 1 left.
        np.testing.assert_array_equal(Q.labels_from_sse(_SSE_3, _three_node_tree(), 2.0), [[0, 1, 0]])

    def test_nothing_fits(self):
        np.testing.assert_array_equal(Q.labels_from_sse(_SSE_3, _three_node_tree(), 0.5), [[0, 0, 0]])

    def test_each_view_has_its_own_budget(self):
        sse = np.concatenate([_SSE_3, _SSE_3 * 10.0])
        out = Q.labels_from_sse(sse, _three_node_tree(), 8.0)
        np.testing.assert_array_equal(out, [[2, 0, 0], [0, 0, 0]])

    def test_bad_budget(self):
        with self.assertRaises(ValueError):
            Q.labels_from_sse(_SSE_3, _three_node_tree(), -1.0)


class TestDistanceRule(unittest.TestCase):
    def test_camera_inside_box_is_zero(self):
        tree = _small_tree()
        d = Q.node_distances(np.array([[0.5, 0.0, 0.0]]), tree)
        self.assertEqual(d.shape, (1, tree.left.shape[0]))
        self.assertEqual(float(d[0, 0]), 0.0)
        self.assertAlmostEqual(float(d[0, 2]), 9.5)

    def test_stop_mask_is_the_walk_stops(self):
        # Node 1 is above level 0, so it stops the walk; node 2 is a leaf that the walk reaches at level 0, so it stops too.
        stop = Q._stop_mask(np.array([[0, 1, 0]]), _three_node_tree())
        np.testing.assert_array_equal(stop, [[False, True, True]])

    def test_hand_case_takes_the_pair_that_removes_most(self):
        # Distances of the three nodes: root 0, node 1 at 5, node 2 at 9. Candidates 0, 5, 9 (grid 3).
        # (0, 9): node 1 at level 1 (cost 1), node 2 at level 1 (cost 2), total 3 <= 4; removes 4 * 0.5 + 10 * 0.5 = 7 (node 2 holds 10 triangles).
        # (5, 9): node 2 at level 1 only, removes 3. (0, 5) and (0, 0) and (5, 5) cost more than 4.
        rule = Q.fit_distance_rule({"distance": np.array([[0.0, 5.0, 9.0]]), "sse": _SSE_3}, _three_node_tree(), 4.0,
                                   grid=3)
        self.assertEqual((rule["t1"], rule["t2"]), (0.0, 9.0))
        self.assertAlmostEqual(rule["removed_triangles"], 7.0)
        self.assertEqual(rule["feasible_pairs"], 3)

    def test_zero_budget_gives_the_full_mesh(self):
        rule = Q.fit_distance_rule({"distance": np.array([[0.0, 5.0, 9.0]]), "sse": _SSE_3}, _three_node_tree(), 0.0,
                                   grid=3)
        self.assertEqual((rule["t1"], rule["t2"]), (9.0, 9.0))
        self.assertEqual(rule["removed_triangles"], 0.0)

    def test_fitted_rule_keeps_every_pose_in_budget(self):
        tree = _small_tree()
        cams = np.array([[0.5, 0.0, 0.0], [5.0, 0.0, 0.0], [20.0, 0.0, 0.0]])
        dist = Q.node_distances(cams, tree)
        sse = np.tile(np.array([[[1.0, 3.0], [2.0, 5.0], [4.0, 9.0], [1.0, 2.0]]]), (3, 1, 1))
        budget = 10.0
        rule = Q.fit_distance_rule({"distance": dist, "sse": sse}, tree, budget)
        own = np.where(dist > rule["t2"], 2, np.where(dist > rule["t1"], 1, 0))
        cost = Q.node_costs(sse, tree)
        stop = Q._stop_mask(own, tree)
        pick = np.take_along_axis(cost, np.maximum(own - 1, 0)[:, :, None], axis=2)[:, :, 0]
        spent = np.where(stop & (own > 0), pick, 0.0).sum(axis=1)
        self.assertTrue((spent <= budget).all())
        self.assertLessEqual(rule["t1"], rule["t2"])

    def test_distance_levels_thresholds_validated(self):
        tree = _small_tree()
        with self.assertRaises(ValueError):
            Q.distance_levels(np.zeros((1, 3)), tree, (5.0, 1.0))
        with self.assertRaises(ValueError):
            Q.distance_node_levels(np.zeros((1, 3)), tree, (5.0, 1.0))

    def test_distance_node_levels_are_the_tools_arm_file(self):
        tree = _small_tree()
        cams = np.array([[0.5, 0.0, 0.0], [5.0, 0.0, 0.0], [20.0, 0.0, 0.0]])
        own = Q.distance_node_levels(cams, tree, (3.0, 6.0))
        self.assertEqual(own.dtype, np.uint8)
        self.assertEqual(own.shape, (3, tree.left.shape[0]))
        self.assertEqual(int(own.max()), 2)
        np.testing.assert_array_equal(Q._cover(own, tree)[0], Q.distance_levels(cams, tree, (3.0, 6.0)))

    def test_node_levels_are_the_arg_max(self):
        logits = np.zeros((1, 2, 3))
        logits[0, 0, 2] = 4.0
        logits[0, 1, 1] = 3.0
        own = Q.node_levels(logits)
        self.assertEqual(own.dtype, np.uint8)
        np.testing.assert_array_equal(own, [[2, 1]])
        with self.assertRaises(ValueError):
            Q.node_levels(np.zeros((1, 2, 2)))


class TestGuardAndWeights(unittest.TestCase):
    def test_full_mesh_arm_is_all_zero_on_every_view(self):
        self.assertTrue(Q.full_mesh_arm(np.zeros((2, 3), np.uint8)))

    def test_one_coarse_node_is_not_the_full_mesh(self):
        own = np.zeros((2, 3), np.uint8)
        own[1, 2] = 1
        self.assertFalse(Q.full_mesh_arm(own))

    def test_class_weights_inverse_frequency(self):
        levels = np.array([0] * 6 + [1] * 3 + [2] * 1)
        np.testing.assert_allclose(Q.class_weights(levels), [1.0, 2.0, 6.0])

    def test_class_weights_clipped_to_20(self):
        levels = np.array([0] * 100 + [1])
        np.testing.assert_allclose(Q.class_weights(levels), [1.0, 20.0, 20.0])

    def test_class_weights_bad_labels(self):
        with self.assertRaises(ValueError):
            Q.class_weights(np.array([0, 3]))


class TestPsnrFloor(unittest.TestCase):
    def _rows(self):
        return [
            {"view": 0, "arm": "full", "median_ns": 100.0, "psnr_db": float("inf")},
            {"view": 0, "arm": "distance", "median_ns": 60.0, "psnr_db": 35.0},
            {"view": 1, "arm": "full", "median_ns": 200.0, "psnr_db": float("inf")},
            {"view": 1, "arm": "distance", "median_ns": 90.0, "psnr_db": 41.0},
            {"view": 1, "arm": "learned_seed1337", "median_ns": 80.0, "psnr_db": float("nan")},
        ]

    def test_below_floor_takes_full_time(self):
        out, n = Q.psnr_floor_rows(self._rows(), ["distance", "learned_seed1337"], "full", 40.0)
        self.assertEqual(n, 2)
        self.assertEqual(out[1]["median_ns"], 100.0)
        self.assertEqual(out[3]["median_ns"], 90.0)
        self.assertEqual(out[4]["median_ns"], 200.0)
        self.assertEqual(out[1]["psnr_db"], 35.0)

    def test_untouched_arms_keep_their_times(self):
        out, _ = Q.psnr_floor_rows(self._rows(), ["learned_seed1337"], "full", 40.0)
        self.assertEqual(out[1]["median_ns"], 60.0)

    def test_missing_full_row_is_an_error(self):
        rows = [{"view": 0, "arm": "distance", "median_ns": 1.0, "psnr_db": 10.0}]
        with self.assertRaises(ValueError):
            Q.psnr_floor_rows(rows, ["distance"], "full", 40.0)


class TestConfig(unittest.TestCase):
    def test_seeds_as_planned(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])

    def test_levels_and_psnr_as_planned(self):
        self.assertEqual(CFG["level_targets"], [1.0, 0.5, 0.2])
        self.assertEqual(CFG["psnr_min_db"], 40.0)
        self.assertEqual(CFG["distance_grid"], 64)
        self.assertEqual(Q.N_LEVELS, 3)

    def test_recipe(self):
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"]), (512, 5, 20))
        self.assertEqual(CFG["renderer_required"], "RTX 3080")

    def test_filled_pins_match_their_files(self):
        """A pin that is filled must match its file. Empty pins end the run INCOMPLETE until the main session fills them."""
        import hashlib
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins.update(run["group_pins"])
        for rel, want in pins.items():
            if not want:
                continue
            with self.subTest(rel=rel):
                self.assertEqual(hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), want)

    def test_tool_pin_matches_when_built(self):
        import hashlib
        if not (REPO / CFG["tool"]).is_file():
            self.skipTest("the tool is not built")
        self.assertEqual(hashlib.sha256((REPO / CFG["tool"]).read_bytes()).hexdigest(), CFG["tool_sha256"])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        flat = " ".join(text.split())
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), distance_stage(), "
                      "train_stage(), levels_stage(), draw_stage(), score_stage(), summary_stage()]", flat)
        self.assertIn("ctx.decide_gate(", text)
        self.assertNotIn("ctx.decide(", text)

    def test_tool_flags_used_by_the_flow(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ('"--self-check"', '"--mode", "labels"', '"--mode", "draw"', '"--draws"', '"--psnr-floor"',
                       '"--order-seed"', '"--tree"', "_sse.bin", "_cover.bin", "node_labels.bin", "levels:"):
            self.assertIn(needle, text)
        for gone in ('"--level-targets"', '"--psnr-min"', '"--target"', '"--shell-distances"', '"--directions"',
                     '"--margin"', "_levels.bin"):
            self.assertNotIn(gone, text)

    def test_every_flag_the_flow_passes_is_accepted_by_the_tool(self):
        """Every quoted --flag in the flow is a flag the tool's ParseArgs / SetArg accepts (its kValueFlags and bare flags)."""
        tool_flags = set(re.findall(r'"(--[a-z-]+)"', TOOL_SRC.read_text(encoding="utf-8")))
        flow_flags = set(re.findall(r'"(--[a-z-]+)"', RUN_FLOW.read_text(encoding="utf-8")))
        self.assertTrue(flow_flags)
        self.assertEqual(sorted(flow_flags - tool_flags), [])

    def test_flow_uses_the_new_functions(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ("Q.image_budget(", "Q.labels_from_sse(", "Q.fit_distance_rule(", "Q.full_mesh_arm(",
                       "pinned_sha256", "distance_grid"):
            self.assertIn(needle, text)

    def test_trainer_weights_the_loss(self):
        self.assertIn("weight=weight_t", CORE.read_text(encoding="utf-8"))

    def test_tree_text_is_the_tools_form(self):
        """A 7-node tree over 4 groups: root 0, inner 1 and 2, leaves 3..6 (groups 0..3) gives one line per node."""
        tree = SimpleNamespace(left=np.array([1, 3, 5, -1, -1, -1, -1]), right=np.array([2, 4, 6, -1, -1, -1, -1]),
                               group=np.array([-1, -1, -1, 0, 1, 2, 3]))
        self.assertEqual(Q.tool_tree_lines(tree), ["-1 0,1,2,3", "0 0,1", "0 2,3", "1 0", "1 1", "2 2", "2 3"])

    def test_tree_text_rejects_a_child_before_its_parent(self):
        tree = SimpleNamespace(left=np.array([-1, 0]), right=np.array([-1, 1]), group=np.array([-1, 0]))
        with self.assertRaises(ValueError):
            Q.tool_tree_lines(tree)

    def test_tool_source_has_the_planned_flags_once_written(self):
        if not TOOL_SRC.is_file():
            self.skipTest("the tool's source is written by the other worker")
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "--self-check"):
            self.assertIn(needle, text)

    def test_no_random_draw_outside_split(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("np.random", text)
        self.assertNotIn("default_rng", text)

    def test_no_torch_at_import(self):
        for line in CORE.read_text(encoding="utf-8").splitlines():
            self.assertFalse(line.startswith("import torch"), line)
            self.assertFalse(line.startswith("from torch"), line)


if __name__ == "__main__":
    unittest.main()
