"""
Idea 118 (REDESIGNED 2026-11-13): the gate, the config, the pins, the tree under moving boxes, the labels, the network, the
threshold, the guards, the seeded motion paths, the tables, the stage list and the rule-9 check, on hand cases. They run no
binaries and train no network beyond a few hand rows.
Run: python -m pytest -q playground/118_refit_or_rebuild/tests   (or python -m unittest discover playground/118_refit_or_rebuild/tests)
"""
from __future__ import annotations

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

import refit_or_rebuild_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_file  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_refit_or_rebuild.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x118_refit_or_rebuild.cpp"
TREE_SRC = IDEA / "cpp" / "src" / "x118_tree.cpp"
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

    def test_one_row_per_tier_and_three_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline", "median_quality_vs_baseline"})

    def test_declared_as_redesigned_and_tagged(self):
        self.assertTrue(Q.DECLARED.startswith("REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision]"))

    def test_reported_only_clause(self):
        self.assertIn("are reported only", Q.GATE)

    def test_network_must_decide_clause(self):
        self.assertIn("The network must decide", Q.GATE)
        self.assertIn("INCOMPLETE, recorded BLOCKED (degenerate)", Q.GATE)

    def test_quality_criterion_is_in_the_gate_sentence(self):
        self.assertIn("<= 1", Q.GATE)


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

    def test_candidates_are_inner_nodes_within_the_depth_cap(self):
        tree = _four_group_tree()
        np.testing.assert_array_equal(Q.candidate_nodes(tree, 4), [True, True, True, False, False, False, False])
        np.testing.assert_array_equal(Q.candidate_nodes(tree, 0), [True, False, False, False, False, False, False])

    def test_subtree_members(self):
        groups, inner = Q.subtree_members(_four_group_tree(), 1)
        np.testing.assert_array_equal(groups, [0, 1])
        np.testing.assert_array_equal(inner, [1])
        groups, inner = Q.subtree_members(_four_group_tree(), 0)
        np.testing.assert_array_equal(groups, [0, 1, 2, 3])
        np.testing.assert_array_equal(inner, [0, 1, 2])

    def test_resplit_sah_of_the_whole_hand_tree_is_its_sah(self):
        centres = 0.5 * (GROUP_BOXES[:, :3] + GROUP_BOXES[:, 3:])
        self.assertAlmostEqual(Q.resplit_sah(np.arange(4), centres, GROUP_BOXES[:, :3], GROUP_BOXES[:, 3:]), 148.0)

    def test_resplit_sah_of_one_group_is_zero(self):
        centres = 0.5 * (GROUP_BOXES[:, :3] + GROUP_BOXES[:, 3:])
        self.assertEqual(Q.resplit_sah(np.array([2]), centres, GROUP_BOXES[:, :3], GROUP_BOXES[:, 3:]), 0.0)

    def test_learned_roots_are_top_most_candidates(self):
        tree = _four_group_tree()
        self.assertEqual(Q.learned_rebuild_roots([0.1] * 7, 0.5, tree), [0])
        self.assertEqual(Q.learned_rebuild_roots([0.9, 0.1, 0.1, 0.0, 0.0, 0.0, 0.0], 0.5, tree), [1, 2])
        self.assertEqual(Q.learned_rebuild_roots([0.9] * 7, 0.5, tree), [])

    def test_learned_roots_respect_the_depth_cap(self):
        tree = _four_group_tree()
        self.assertEqual(Q.learned_rebuild_roots([0.1] * 7, 0.5, tree, max_depth=0), [0])
        self.assertEqual(Q.learned_rebuild_roots([0.9, 0.1, 0.1, 0.0, 0.0, 0.0, 0.0], 0.5, tree, max_depth=0), [])

    def test_build_tree_shape_depends_only_on_the_count(self):
        a = Q.build_tree(np.array([[0.0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]), np.ones(4, np.int64))
        b = Q.build_tree(np.array([[3.0, 9, 1], [0, 2, 5], [1, 1, 1], [7, 0, 0]]), np.ones(4, np.int64))
        np.testing.assert_array_equal(a.left, b.left)
        np.testing.assert_array_equal(a.right, b.right)


class TestNetwork(unittest.TestCase):
    def test_logistic_separates_a_line(self):
        x = np.linspace(-2.0, 2.0, 41)[:, None]
        good = x[:, 0] > 0.0
        w = Q.train_logistic(x, good, seed=1, steps=300)
        p = Q.predict_keep(w, np.array([[1.5], [-1.5]]))
        self.assertGreater(p[0], 0.5)
        self.assertLess(p[1], 0.5)

    def test_logistic_is_seeded(self):
        x = np.linspace(-2.0, 2.0, 41)[:, None]
        good = x[:, 0] > 0.0
        a = Q.train_logistic(x, good, seed=1, steps=50)
        b = Q.train_logistic(x, good, seed=1, steps=50)
        c = Q.train_logistic(x, good, seed=2024, steps=50)
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.allclose(a, c))

    def test_logistic_needs_both_classes(self):
        with self.assertRaises(ValueError):
            Q.train_logistic(np.ones((4, 2)), np.ones(4, bool), seed=1)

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


def _learned(rebuilt_roots, rebuilt_nodes, sah, lo, hi):
    return {"rebuilt_roots": np.asarray(rebuilt_roots), "rebuilt_nodes": np.asarray(rebuilt_nodes),
            "sah_sum": np.asarray(sah, float), "refit_min": np.asarray(lo, float), "refit_max": np.asarray(hi, float)}


class TestGuards(unittest.TestCase):
    """The network-must-decide guard on hand rows (2 held paths, 2 frames, a 7-node tree)."""

    def _base(self):
        return {"rebuilt_nodes": np.array([[7, 0], [0, 7]]), "sah_sum": np.array([[10.0, 11.0], [12.0, 13.0]])}

    def test_a_real_decision_passes(self):
        learned = _learned([[1, 0], [0, 2]], [[3, 0], [0, 5]], [[9.0, 11.0], [12.0, 12.5]],
                           [[0.1, 0.2], [0.3, 0.4]], [[0.9, 0.8], [0.7, 0.6]])
        self.assertEqual(Q.network_guard(learned, self._base(), 7), [])

    def test_never_rebuilding_is_blocked(self):
        learned = _learned(np.zeros((2, 2)), np.zeros((2, 2)), [[10.0, 11.0], [12.0, 13.0]], [[0.1, 0.2], [0.3, 0.4]],
                           [[0.9, 0.8], [0.7, 0.6]])
        reasons = Q.network_guard(learned, self._base(), 7)
        self.assertTrue(any("never rebuilds" in r for r in reasons))

    def test_rebuilding_everything_every_frame_is_blocked(self):
        learned = _learned([[1, 1], [1, 1]], [[7, 7], [7, 7]], [[9.0, 9.0], [9.0, 9.0]], [[0.1, 0.2], [0.3, 0.4]],
                           [[0.9, 0.8], [0.7, 0.6]])
        self.assertTrue(any("whole tree on every frame" in r for r in Q.network_guard(learned, self._base(), 7)))

    def test_a_constant_probability_is_blocked(self):
        learned = _learned([[1, 0], [0, 2]], [[3, 0], [0, 5]], [[9.0, 11.0], [12.0, 12.5]],
                           [[0.5, 0.5], [0.5, 0.5]], [[0.5, 0.5], [0.5, 0.5]])
        self.assertTrue(any("same refit-ok probability" in r for r in Q.network_guard(learned, self._base(), 7)))

    def test_changing_nothing_beyond_the_baseline_is_blocked(self):
        base = self._base()
        learned = _learned([[1, 0], [0, 1]], base["rebuilt_nodes"], base["sah_sum"], [[0.1, 0.2], [0.3, 0.4]],
                           [[0.9, 0.8], [0.7, 0.6]])
        self.assertTrue(any("beyond the baseline" in r for r in Q.network_guard(learned, base, 7)))

    def test_baseline_that_never_rebuilds_is_blocked(self):
        self.assertTrue(Q.baseline_guard(np.zeros((2, 2))))
        self.assertEqual(Q.baseline_guard(np.array([[0, 1], [0, 0]])), [])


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
    def test_frame_tables_shapes_and_candidates(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tri = np.array([1, 2, 3, 4], np.int64)
        tree = Q.build_tree(centres, tri)
        base = Q.group_boxes_from_table(centres, np.ones(4))
        frames = np.stack([base, base + 0.5 * np.arange(4)[:, None] * np.array([1, 0, 0, 1, 0, 0]),
                           base + np.arange(4)[:, None] * np.array([0, 0.4, 0, 0, 0.4, 0])])
        out = Q.frame_tables(tree, frames, max_depth=4, labels=True, fresh=True)
        cand = out["candidates"]
        self.assertEqual(cand.size, int(Q.candidate_nodes(tree, 4).sum()))
        self.assertEqual(out["features"].shape, (3, cand.size, 5))
        self.assertEqual(out["good"].shape, (3, cand.size))
        self.assertEqual(out["sa_refit_total"].shape, (3,))
        self.assertTrue((out["sa_fresh_total"] > 0).all())

    def test_labels_are_off_without_the_flag(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tree = Q.build_tree(centres, np.ones(4, np.int64))
        base = Q.group_boxes_from_table(centres, np.ones(4))
        out = Q.frame_tables(tree, np.stack([base, base]), max_depth=4, labels=False)
        self.assertFalse(out["good"].any())
        self.assertFalse(np.any(out["sa_fresh_total"]))

    def test_a_refit_that_equals_the_resplit_is_refit_ok(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tree = Q.build_tree(centres, np.ones(4, np.int64))
        base = Q.group_boxes_from_table(centres, np.ones(4))
        out = Q.frame_tables(tree, np.stack([base]), max_depth=4, labels=True)
        self.assertTrue(out["good"].all())


class TestUnearned(unittest.TestCase):
    def test_an_ablation_as_fast_with_no_worse_sah_marks_the_pass(self):
        abl = {"always_refit": {"time": 0.5, "quality": 1.2}, "interval_8": {"time": 0.9, "quality": 0.99},
               "always_rebuild": {"time": 1.5, "quality": 0.9}}
        self.assertEqual(Q.unearned_pass(0.95, 1.0, abl), ["interval_8"])

    def test_no_ablation_no_mark(self):
        self.assertEqual(Q.unearned_pass(0.8, 1.0, {"a": {"time": 0.9, "quality": 1.1}}), [])
        self.assertEqual(Q.unearned_pass(0.8, 1.0, {"a": {"time": float("nan"), "quality": 0.5}}), [])


class TestConfig(unittest.TestCase):
    def test_recipe(self):
        # 50 -> 150 timed rounds after full run 1 (A/A, owner_decisions item 47)
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (5, 150, 20261318))
        self.assertEqual((CFG["split"]["train"], CFG["split"]["calib"], CFG["split"]["paths"]), (12, 4, 24))
        self.assertEqual(CFG["frames"], 32)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))

    def test_redesigned_scene_and_rules(self):
        self.assertEqual(CFG["max_root_depth"], 4)
        self.assertEqual(CFG["interval_frames"], 8)
        self.assertEqual(CFG["motion"], {"slab_share": 0.25, "turn": 0.6, "shift": 0.1})
        self.assertEqual(CFG["renderer_required"], "RTX 3080")

    def test_pins_are_empty_or_sha256_shaped(self):
        hex64 = re.compile(r"^[0-9a-f]{64}$")
        self.assertTrue(CFG["pins"])
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertTrue(want == "" or hex64.match(want))
        self.assertTrue(CFG["tool_sha256"] == "" or hex64.match(CFG["tool_sha256"]))

    def test_full_run_names_9_meshes(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)

    def test_tool_path_is_idea_118s(self):
        self.assertEqual(CFG["tool"], "build-variants/x118/bin/nosp_x118_refit_or_rebuild.exe")


class TestArms(unittest.TestCase):
    def test_the_gate_and_ablation_arms_are_named_in_the_flow(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ('ABLATIONS = ["always_refit", "always_rebuild", f"interval_{INTERVAL}", GROWTH]',
                       '"baseline=baseline", "baseline_b=baseline"', '"always_refit=always_refit"',
                       '"always_rebuild=always_rebuild"', 'f"interval_{INTERVAL}=interval:{INTERVAL}"',
                       'f"{GROWTH}=growth:{_num(growth_tau)}"',
                       "f\"{name}=learned:{w}:{_num(info['tau'])}\""):
            self.assertIn(needle, text)

    def test_the_growth_arm_is_one_more_ablation_in_the_tool_and_the_flow(self):
        self.assertIn("GrowthUpdate", TOOL_SRC.read_text(encoding="utf-8"))
        self.assertIn('spec.rfind("growth:", 0) == 0', TOOL_SRC.read_text(encoding="utf-8"))
        self.assertEqual(Q.GROWTH_GRID, tuple(CFG["growth_grid"]))

    def test_growth_threshold_is_chosen_on_the_training_paths_only(self):
        text = re.sub(r"\s+", " ", RUN_FLOW.read_text(encoding="utf-8"))
        self.assertIn('for p in sp["train"]: sums = Q.growth_path_sums(tree, motion[p], grid, MAX_DEPTH)', text)
        self.assertNotIn('for p in sp["calib"]: sums = Q.growth_path_sums', text)
        self.assertIn("Q.choose_growth_tau(grid, acc_time, acc_sah, base_time, base_sah)", text)


class TestGrowthRule(unittest.TestCase):
    def test_candidates_and_their_parents_on_the_four_group_tree(self):
        tree = _four_group_tree()
        cand, parent = Q.candidate_parents(tree, 1)
        self.assertEqual(cand.tolist(), [0, 1, 2])
        self.assertEqual(parent.tolist(), [-1, 0, 0])

    def test_a_grown_root_is_the_only_rebuild_root_and_covers_its_children(self):
        roots, covered = Q.growth_rebuild_roots([3.0, 1.5, 0.5], [1.0, 1.0, 1.0], 1.2, [-1, 0, 0])
        self.assertEqual(roots, [0])
        self.assertEqual(covered.tolist(), [True, True, True])

    def test_a_grown_child_alone_is_a_root_and_its_sibling_is_not(self):
        roots, covered = Q.growth_rebuild_roots([1.0, 1.5, 0.5], [1.0, 1.0, 1.0], 1.2, [-1, 0, 0])
        self.assertEqual(roots, [1])
        self.assertEqual(covered.tolist(), [False, True, False])

    def test_nothing_grown_past_the_threshold_means_no_rebuild(self):
        roots, covered = Q.growth_rebuild_roots([1.1, 1.0, 0.9], [1.0, 1.0, 1.0], 1.2, [-1, 0, 0])
        self.assertEqual(roots, [])
        self.assertFalse(covered.any())

    def test_the_threshold_is_relative_to_the_reference(self):
        roots, _ = Q.growth_rebuild_roots([2.0], [1.0], 1.5, [-1])
        self.assertEqual(roots, [0])
        roots, _ = Q.growth_rebuild_roots([2.0], [1.5], 1.5, [-1])
        self.assertEqual(roots, [])

    def test_mismatched_shapes_are_refused(self):
        with self.assertRaises(ValueError):
            Q.growth_rebuild_roots([1.0, 2.0], [1.0], 1.2, [-1, 0])

    def test_training_threshold_is_the_cheapest_that_keeps_the_quality(self):
        grid = [1.05, 1.2, 2.0]
        out = Q.choose_growth_tau(grid, time=[90.0, 80.0, 70.0], sah=[99.0, 101.0, 98.0], baseline_time=100.0,
                                  baseline_sah=100.0)
        self.assertEqual(out["tau"], 2.0)
        self.assertEqual(out["eligible"].tolist(), [True, False, True])

    def test_training_threshold_ties_take_the_smaller_value(self):
        out = Q.choose_growth_tau([1.05, 1.2], time=[70.0, 70.0], sah=[90.0, 90.0], baseline_time=100.0, baseline_sah=100.0)
        self.assertEqual(out["tau"], 1.05)

    def test_training_threshold_without_quality_takes_the_lowest_sah_ratio(self):
        out = Q.choose_growth_tau([1.05, 1.2], time=[50.0, 40.0], sah=[120.0, 110.0], baseline_time=100.0,
                                  baseline_sah=100.0)
        self.assertEqual(out["tau"], 1.2)
        self.assertFalse(out["eligible"].any())

    def test_static_scene_never_rebuilds_and_costs_the_refit_only(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tree = Q.build_tree(centres, np.ones(4, np.int64))
        base = Q.group_boxes_from_table(centres, np.ones(4))
        sums = Q.growth_path_sums(tree, np.stack([base, base, base]), [1.05, 2.0], max_depth=4)
        self.assertTrue((sums["rebuilt_nodes"] == 0).all())
        self.assertEqual(sums["baseline_rebuilt_nodes"], 0.0)
        n = int(tree.left.shape[0])
        np.testing.assert_allclose(sums["time"], [3 * n, 3 * n])
        np.testing.assert_allclose(sums["sah"], [sums["baseline_sah"]] * 2)

    def test_a_growing_scene_makes_the_smallest_threshold_rebuild(self):
        centres = np.array([[0.0, 0, 0], [3, 0, 0], [0, 3, 0], [3, 3, 0]])
        tree = Q.build_tree(centres, np.ones(4, np.int64))
        base = Q.group_boxes_from_table(centres, np.ones(4))
        frames = np.stack([np.concatenate([base[:, :3] * s, base[:, 3:] * s], axis=1) for s in (1.0, 1.5, 2.0, 2.5)])
        sums = Q.growth_path_sums(tree, frames, [1.05, 3.0], max_depth=4)
        self.assertGreater(float(sums["rebuilt_nodes"][0]), 0.0)
        self.assertLessEqual(float(sums["rebuilt_nodes"][1]), float(sums["rebuilt_nodes"][0]))
        self.assertTrue(np.isfinite(sums["sah"]).all())

    def test_growth_grid_is_positive_and_ascending(self):
        grid = list(Q.GROWTH_GRID)
        self.assertEqual((grid[0], grid[-1]), (1.05, 3.0))
        self.assertEqual(grid, sorted(grid))
        with self.assertRaises(ValueError):
            Q.growth_path_sums(_four_group_tree(), np.zeros((1, 4, 6)), [0.0])

    def test_growth_unearned_mark_applies_to_the_growth_arm(self):
        self.assertEqual(Q.unearned_pass(0.95, 1.0, {"growth_threshold": {"time": 0.9, "quality": 0.99}}),
                         ["growth_threshold"])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = re.sub(r"\s+", " ", RUN_FLOW.read_text(encoding="utf-8"))
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), motion_stage(), train_stage(), timing_stage(), "
                      "score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_has_the_rebuild_the_order_rule_and_the_two_files(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("RebuildSubtree", "ChooseRoots", "DrawOrder", "LearnedUpdate", "_timing.csv", "_update.csv",
                       "steady_clock", "always_rebuild", "RefreshTriangles", "BoxSah"):
            self.assertIn(needle, text)
        self.assertIn("MakeShape", TREE_SRC.read_text(encoding="utf-8"))

    def test_rule9_is_clean_for_the_core_and_the_flow(self):
        self.assertEqual(check_file(IDEA / "scripts" / "refit_or_rebuild_core.py"), [])
        self.assertEqual(check_file(RUN_FLOW), [])


if __name__ == "__main__":
    unittest.main()
