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
sys.path.insert(0, str(IDEA / "scripts"))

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

    def test_redesign_is_tagged_for_the_owner(self):
        self.assertIn("round 51", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)
        self.assertNotIn("PROPOSED", Q.DECLARED)

    def test_clear_per_draw_is_in_the_gate_sentence(self):
        self.assertIn("the depth buffer cleared before each draw in every arm", Q.GATE)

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

    def test_degenerate_same_on_every_view(self):
        front = [[0, 1, 2, 3], [3, 2, 1, 0]]
        learned = [[1, 0, 2, 3], [1, 0, 2, 3]]
        problems = Q.degenerate_problems(learned, front)
        self.assertEqual(len(problems), 1)
        self.assertIn("share one learned order", problems[0])

    def test_degenerate_equal_to_front_to_back(self):
        front = [[0, 1, 2, 3], [3, 2, 1, 0]]
        learned = [[0, 1, 2, 3], [3, 2, 1, 0]]
        problems = Q.degenerate_problems(learned, front)
        self.assertEqual(len(problems), 1)
        self.assertIn("equal to front-to-back", problems[0])

    def test_decided_order_passes_the_guard(self):
        front = [[0, 1, 2, 3], [3, 2, 1, 0]]
        learned = [[0, 1, 2, 3], [1, 0, 3, 2]]
        self.assertEqual(Q.degenerate_problems(learned, front), [])

    def test_degenerate_guard_rejects_shape(self):
        with self.assertRaises(ValueError):
            Q.degenerate_problems([[0, 1]], [[0, 1], [1, 0]])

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
        stages = re.search(r"STAGES = \[(.*?)\]", text, re.S).group(1)
        self.assertEqual(" ".join(stages.split()),
                         "source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), orders_stage(), "
                         "draw_stage(), score_stage(), summary_stage()")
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
        self.assertIn('_overdraw.csv"', text)
        self.assertNotIn("G.tool_arguments", text)

    def test_readme_status_line(self):
        self.assertIn("gate redesigned by the owner (round 51)", README.read_text(encoding="utf-8"))
        self.assertIn("not built, not run", README.read_text(encoding="utf-8"))

    def test_no_stale_round_50_gate_wording(self):
        text = README.read_text(encoding="utf-8")
        self.assertNotIn("gate proposed", text)
        self.assertNotIn("not confirmed by the owner", text)

    def test_overdraw_is_a_separate_file_not_a_draw_column(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn('value="overdraw"', text)
        self.assertIn('_overdraw.csv"', text)

    def test_summary_text_says_512_draws_not_one(self):
        self.assertNotIn("One draw per timer query", RUN_FLOW.read_text(encoding="utf-8"))

    def test_trainer_is_wired_and_guard_is_called(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("TM.train_score_net(", text)
        self.assertIn("Q.degenerate_problems(learned, front)", text)
        self.assertNotIn("not written yet", text)
        self.assertNotIn("TODO(main session)", text)

    def test_no_stale_train_nodes_pin(self):
        self.assertNotIn("train_nodes.py", json.dumps(CFG["pins"]))


class TestCpp(unittest.TestCase):
    def test_depth_is_cleared_before_every_draw_of_the_timed_query(self):
        text = (IDEA / "cpp" / "src" / "nosp_x104_draw_order.cpp").read_text(encoding="utf-8")
        start = text.index("std::uint64_t DrawUnit(")
        body = text[start:text.index("timer.End();", start)]
        loop = body.index("for (std::uint32_t d = 0; d < draws; ++d)")
        clear = body.index("GlClearDepth();")
        draw = body.index("DrawMesh(mesh, material")
        self.assertGreater(clear, loop)
        self.assertLess(clear, draw)
        self.assertGreater(body.index("timer.Begin(slot);"), body.index("ClearBackground(BLACK);"))

    def test_overdraw_is_written_to_its_own_file(self):
        text = (IDEA / "cpp" / "src" / "nosp_x104_draw_order.cpp").read_text(encoding="utf-8")
        self.assertIn('"_overdraw.csv"', text)
        self.assertIn('"view,entry,arm,kept_triangles,median_ns,min_ns\\n"', text)

    def test_initializer_list_is_included(self):
        text = (IDEA / "cpp" / "src" / "nosp_x104_draw_order.cpp").read_text(encoding="utf-8")
        self.assertIn("#include <initializer_list>", text)


class TestTrainer(unittest.TestCase):
    def test_split_is_disjoint_sorted_and_repeatable(self):
        import train_mse as TM
        fit, held = TM.split_holdout(50, 1337, 0.1)
        self.assertEqual(held.size, 5)
        self.assertEqual(sorted(set(fit.tolist()) | set(held.tolist())), list(range(50)))
        self.assertEqual(set(fit.tolist()) & set(held.tolist()), set())
        fit2, held2 = TM.split_holdout(50, 1337, 0.1)
        np.testing.assert_array_equal(held, held2)

    def test_split_rejects_too_few_rows(self):
        import train_mse as TM
        with self.assertRaises(ValueError):
            TM.split_holdout(1, 1337, 0.1)


class TestReaudit(unittest.TestCase):
    """Owner re-audit items (2026-11-13): the 90 % guard, the reported rank distance, the constant arm, the clear query."""

    def test_ninety_percent_shared_order_blocks(self):
        front = [[0, 1, 2, 3]] * 11
        learned = [[1, 0, 2, 3]] * 10 + [[0, 2, 1, 3]]  # 10 of 11 views (90.9 %) share one order
        problems = Q.degenerate_problems(learned, front)
        self.assertTrue(any("share one learned order" in p for p in problems))

    def test_ninety_percent_front_match_blocks(self):
        front = [[0, 1, 2, 3], [3, 2, 1, 0]] * 6  # 12 views, all distinct rows within the pattern
        learned = [list(r) for r in front]
        learned[0] = [1, 0, 2, 3]
        learned[1] = [2, 3, 0, 1]  # 10 of 12 (83 %) match front-to-back: not above 90 %
        self.assertEqual(Q.degenerate_problems(learned, front), [])
        learned[1] = list(front[1])  # 11 of 12 (92 %) match front-to-back
        problems = Q.degenerate_problems(learned, front)
        self.assertTrue(any("equal to front-to-back" in p for p in problems))

    def test_exactly_ninety_percent_is_not_degenerate(self):
        front = [[0, 1, 2, 3]] * 10
        learned = [[1, 0, 2, 3]] * 9 + [[0, 2, 1, 3]]  # 9 of 10 = 90 %, the limit is "more than 90 %"
        self.assertEqual(Q.degenerate_problems(learned, front), [])

    def test_mean_rank_distance(self):
        front = [[0, 1, 2, 3]]
        self.assertEqual(Q.mean_rank_distance(front, front), 0.0)
        # order [1, 0, 2, 3]: group 0 sits at rank 1 (front rank 0), group 1 at rank 0 (front rank 1): mean |d| = 0.5
        self.assertAlmostEqual(Q.mean_rank_distance([[1, 0, 2, 3]], front), 0.5)

    def test_constant_order_is_the_leaf_order_for_every_view(self):
        tree = _four_group_tree()
        rows = Q.constant_order(tree, 3)
        self.assertEqual(rows.shape, (3, 4))
        self.assertEqual(rows.tolist(), [[0, 1, 2, 3]] * 3)

    def test_constant_arm_is_drawn_and_reported_not_gated(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("Q.CONSTANT", text)
        self.assertIn('"constant"', (IDEA / "scripts" / "order_core.py").read_text(encoding="utf-8"))
        self.assertNotIn("Q.CONSTANT)]", text.split("def summary_stage")[0].split("def score_stage")[1].split("criteria")[0])

    def test_unearned_mark_is_in_the_summary(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('constant["median"]) <= float(gate["median"])', text)
        self.assertIn("UNEARNED PASS", text)

    def test_clear_only_query_is_written_per_view(self):
        text = (IDEA / "cpp" / "src" / "nosp_x104_draw_order.cpp").read_text(encoding="utf-8")
        self.assertIn('"_clear.csv"', text)
        self.assertIn('"view,median_ns,min_ns\\n"', text)
        self.assertIn("timer.Begin(0);", text)

    def test_threads_match_idea_100(self):
        self.assertEqual(CFG["threads"], 8)

    def test_run_all_bat_has_no_stale_proposed_text(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertNotIn("proposed", text)
        self.assertIn("round 51", text)

    def test_readme_run_paths_are_intact(self):
        text = README.read_text(encoding="utf-8")
        self.assertIn(r"playground\104_occlusion_draw_order\cpp\build_tool.bat", text)
        self.assertIn(r"playground\104_occlusion_draw_order\run_all.bat --quick", text)
        self.assertFalse(any(ord(c) < 32 and c not in "\r\n\t" for c in text))


if __name__ == "__main__":
    unittest.main()
