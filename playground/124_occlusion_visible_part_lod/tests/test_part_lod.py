"""
Idea 124: the gate sentence, the GateSpec, the per-group labels, the distance-rule fit, the learned, constant and pruning arms,
the network-must-decide guard, the holes, the class weights, the PSNR floor, the cost estimate, the stage list and the
no-random rule. No binary is run and torch is not imported; the tree is idea 100's node_core, loaded by path.
Run: python -m pytest -q playground/124_occlusion_visible_part_lod/tests
"""
from __future__ import annotations

import ast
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

import part_lod_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_visible_part_lod.md"
README = IDEA / "README.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "part_lod_core.py"
RUN_ALL = IDEA / "run_all.bat"
CFG = json.loads((IDEA / "configs" / "visible_part_lod.json").read_text(encoding="utf-8"))

N100 = Q.N100


def _small_tree():
    """Four groups on a line (group g at x = 0, 1, 10, 11 in the order given), built by idea 100's build_tree."""
    centroid = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]])
    return centroid, np.array([5, 6, 7, 8]), N100.build_tree(centroid, np.array([5, 6, 7, 8]))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_every(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_distance", "ci_upper_vs_distance"})

    def test_gate_is_declared_by_the_owner(self):
        self.assertTrue(Q.DECLARED.startswith("Gate DECLARED 2026-11-14 by the owner"))
        self.assertNotIn("not declared", Q.DECLARED)

    def test_unearned_worst_seed(self):
        self.assertTrue(Q.unearned_worst_seed(1.0))
        self.assertTrue(Q.unearned_worst_seed(1.02))
        self.assertFalse(Q.unearned_worst_seed(0.98))
        self.assertFalse(Q.unearned_worst_seed(float("nan")))

    def test_draw_columns_match_the_tool(self):
        tool = (Path(__file__).resolve().parents[1] / "cpp" / "src" / "nosp_x124_part_lod.cpp").read_text(encoding="utf-8")
        flow = (Path(__file__).resolve().parents[1] / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertIn("view,entry,arm,kept_triangles,median_ns,min_ns,psnr_db,triangles,level_counts", tool)
        self.assertIn('DRAW_EXTRA_COLUMNS = ("psnr_db", "triangles", "level_counts")', flow)

    def test_readme_carries_the_gate_and_status(self):
        text = README.read_text(encoding="utf-8")
        self.assertIn(Q.GATE, text)
        self.assertIn("PLANNED", text)
        self.assertIn("<!-- idea-card:start", text)
        self.assertIn("<!-- idea-card:end -->", text)


class TestLevels(unittest.TestCase):
    def test_four_levels_and_kept_fractions(self):
        self.assertEqual(Q.N_LEVELS, 4)
        self.assertEqual(Q.DROPPED, 3)
        self.assertEqual(list(Q.LEVEL_KEPT), [1.0, 0.5, 0.2, 0.0])

    def test_bad_kept_fractions_are_refused(self):
        sse = np.zeros((1, 2, 3))
        with self.assertRaises(ValueError):
            Q.labels_from_sse(sse, [1, 1], 1.0, kept=(1.0, 0.2, 0.5, 0.0))  # rises
        with self.assertRaises(ValueError):
            Q.labels_from_sse(sse, [1, 1], 1.0, kept=(1.0, 0.5, 0.2, 0.1))  # level 3 keeps something
        with self.assertRaises(ValueError):
            Q.labels_from_sse(sse, [1, 1], 1.0, kept=(0.9, 0.5, 0.2, 0.0))  # level 0 is not the full mesh


class TestLabels(unittest.TestCase):
    def test_hidden_group_takes_level_3_and_visible_group_stays_full_on_zero_budget(self):
        sse = np.array([[[0.0, 0.0, 0.0], [2.0, 3.0, 4.0]]])  # group 0 hidden, group 1 costs something at every level
        out = Q.labels_from_sse(sse, [10, 10], 0.0)
        self.assertEqual(out.tolist(), [[3, 0]])

    def test_greedy_order_and_budget(self):
        # Group 0: saves 5, 8, 10 triangles for 1, 2, 4 error. Group 1: saves 5, 8, 10 for 5, 6, 8.
        sse = np.array([[[1.0, 2.0, 4.0], [5.0, 6.0, 8.0]]])
        out = Q.labels_from_sse(sse, [10, 10], 4.0)
        self.assertEqual(out.tolist(), [[1, 0]])  # group 0 at level 1 (best ratio, 5 per error), then nothing else fits

    def test_summed_error_never_exceeds_the_budget(self):
        rng = np.random.default_rng(3)
        sse = rng.uniform(0.0, 10.0, size=(25, 7, 3))
        tri = rng.integers(1, 50, size=7)
        for budget in (0.0, 5.0, 20.0, 1000.0):
            out = Q.labels_from_sse(sse, tri, budget)
            self.assertEqual(out.shape, (25, 7))
            for v in range(25):
                spent = sum(sse[v, g, out[v, g] - 1] for g in range(7) if out[v, g] > 0)
                self.assertLessEqual(spent, budget + 1e-9)

    def test_large_budget_drops_everything(self):
        sse = np.ones((2, 3, 3))
        out = Q.labels_from_sse(sse, [4, 4, 4], 1e9)
        self.assertTrue((out == 3).all())

    def test_shape_and_budget_errors(self):
        with self.assertRaises(ValueError):
            Q.labels_from_sse(np.zeros((1, 2, 2)), [1, 1], 1.0)
        with self.assertRaises(ValueError):
            Q.labels_from_sse(np.zeros((1, 2, 3)), [1, 1, 1], 1.0)
        with self.assertRaises(ValueError):
            Q.labels_from_sse(np.zeros((1, 2, 3)), [1, 1], -1.0)


class TestDistanceRule(unittest.TestCase):
    def test_group_distance_is_to_the_group_centroid(self):
        centroid, tri, tree = _small_tree()
        cam = np.array([[0.0, 3.0, 4.0]])
        dist = Q.group_distances(cam, tree)
        self.assertEqual(dist.shape, (1, 4))
        for g in range(4):
            self.assertAlmostEqual(dist[0, g], float(np.linalg.norm(centroid[g] - cam[0])), places=9)

    def test_rule_levels_are_never_3_and_follow_thresholds(self):
        dist = np.array([[0.5, 1.5, 3.0]])
        out = Q.distance_levels(dist, (1.0, 2.0))
        self.assertEqual(out.tolist(), [[0, 1, 2]])
        with self.assertRaises(ValueError):
            Q.distance_levels(dist, (2.0, 1.0))

    def test_fit_matches_brute_force_and_stays_in_budget(self):
        rng = np.random.default_rng(11)
        dist = rng.uniform(0.0, 20.0, size=(12, 5))
        sse = rng.uniform(0.0, 3.0, size=(12, 5, 3))
        tri = rng.integers(1, 40, size=5)
        budget = 9.0
        fit = Q.fit_distance_rule(dist, sse, tri, budget, grid=16)
        self.assertLessEqual(fit["t1"], fit["t2"])
        levels = Q.distance_levels(dist, (fit["t1"], fit["t2"]))
        self.assertLessEqual(int(levels.max()), 2)  # never level 3
        for v in range(12):
            spent = sum(sse[v, g, levels[v, g] - 1] for g in range(5) if levels[v, g] > 0)
            self.assertLessEqual(spent, budget + 1e-9)
        removed = float(np.where(levels > 0, tri[None, :] * (1.0 - np.array([1.0, 0.5, 0.2])[levels]), 0.0).sum())
        self.assertAlmostEqual(fit["removed_triangles"], removed, places=9)
        # Brute force over the same candidates: the best feasible pair removes the same triangles.
        cands = np.unique(np.quantile(dist, np.linspace(0.0, 1.0, 16)))
        best = None
        for t1 in cands:
            for t2 in cands:
                if t1 > t2:
                    continue
                lv = Q.distance_levels(dist, (t1, t2))
                spent = np.array([sum(sse[v, g, lv[v, g] - 1] for g in range(5) if lv[v, g] > 0) for v in range(12)])
                if (spent > budget).any():
                    continue
                r = float(np.where(lv > 0, tri[None, :] * (1.0 - np.array([1.0, 0.5, 0.2])[lv]), 0.0).sum())
                best = r if best is None else max(best, r)
        self.assertAlmostEqual(fit["removed_triangles"], best, places=9)

    def test_zero_budget_removes_nothing_with_positive_error(self):
        dist = np.array([[1.0, 2.0], [3.0, 4.0]])
        sse = np.full((2, 2, 3), 1.0)
        fit = Q.fit_distance_rule(dist, sse, [5, 5], 0.0, grid=8)
        self.assertEqual(fit["removed_triangles"], 0.0)

    def test_shape_errors(self):
        with self.assertRaises(ValueError):
            Q.fit_distance_rule(np.ones((2, 2)), np.ones((2, 3, 3)), [1, 1], 1.0)


class TestArms(unittest.TestCase):
    def test_learned_levels_are_the_argmax(self):
        logits = np.array([[[0.1, 2.0, 0.0, -1.0], [3.0, 0.0, 0.0, 0.0]]])
        self.assertEqual(Q.learned_levels(logits).tolist(), [[1, 0]])
        with self.assertRaises(ValueError):
            Q.learned_levels(np.zeros((1, 2, 3)))

    def test_constant_map_is_the_rounded_training_mean_on_every_view(self):
        lab = np.array([[0, 3], [2, 3]], np.uint8)
        out = Q.constant_levels(lab, 4)
        self.assertEqual(out.shape, (4, 2))
        self.assertEqual(out[0].tolist(), [1, 3])
        self.assertTrue((out == out[0]).all())

    def test_drawn_groups_keep_the_non_removable(self):
        drawn = Q.drawn_groups(np.array([[True, False]]), np.array([False, True]))
        self.assertEqual(drawn.tolist(), [[True, False]])

    def test_pruned_levels_drop_the_groups_that_are_not_drawn(self):
        out = Q.pruned_levels(np.array([[True, False]]), np.array([[2, 1]], np.uint8))
        self.assertEqual(out.tolist(), [[2, 3]])
        zeros = Q.pruned_levels(np.array([[True, False]]), np.zeros((1, 2), np.uint8))
        self.assertEqual(zeros.tolist(), [[0, 3]])

    def test_arm_names_per_seed(self):
        names = Q.arm_names([1337, 2024, 7])
        self.assertEqual(len(names), 1 + 3 + 1)
        self.assertEqual(len(set(names)), len(names))
        for want in ("distance", "learned_seed1337", "learned_seed7", "constant"):
            self.assertIn(want, names)
        for absent in ("pruned_seed1337", "pruned_distance_seed1337"):
            self.assertNotIn(absent, names)


class TestGuard(unittest.TestCase):
    def test_a_varied_network_passes_the_guard(self):
        learned = np.array([[0, 1, 2], [1, 2, 0], [2, 0, 1]], np.uint8)
        distance = np.zeros((3, 3), np.uint8)
        self.assertEqual(Q.network_problems(learned, distance), [])

    def test_one_level_everywhere_is_refused(self):
        learned = np.zeros((4, 3), np.uint8)
        distance = np.array([[0, 1, 2]] * 4, np.uint8)
        problems = Q.network_problems(learned, distance)
        self.assertTrue(any("one level for every group" in p for p in problems))
        self.assertTrue(any("the same levels on every view" in p for p in problems))

    def test_equal_to_the_distance_rule_is_refused(self):
        distance = np.array([[0, 1, 2], [2, 1, 0]], np.uint8)
        learned = distance.copy()
        problems = Q.network_problems(learned, distance)
        self.assertTrue(any("equal to the distance rule" in p for p in problems))

    def test_full_mesh_arm(self):
        self.assertTrue(Q.full_mesh_arm(np.zeros((2, 3), np.uint8)))
        self.assertFalse(Q.full_mesh_arm(np.array([[0, 3]], np.uint8)))


class TestReportedFigures(unittest.TestCase):
    def test_hole_shares_count_only_visible_groups(self):
        visible = np.ones((2, 2), bool)
        levels = np.array([[3, 0], [0, 0]], np.uint8)
        shares = Q.hole_shares(visible, levels)
        self.assertAlmostEqual(shares["pooled"], 0.25)
        self.assertAlmostEqual(shares["worst_view"], 0.5)
        hidden = Q.hole_shares(np.array([[False, True]]), np.array([[3, 3]], np.uint8))
        self.assertAlmostEqual(hidden["pooled"], 1.0)

    def test_psnr_floor_takes_the_full_time_below_40_db(self):
        rows = [{"view": 0, "arm": "full", "median_ns": 100.0, "psnr_db": 99.0},
                {"view": 0, "arm": "distance", "median_ns": 60.0, "psnr_db": 39.0},
                {"view": 1, "arm": "full", "median_ns": 100.0, "psnr_db": 99.0},
                {"view": 1, "arm": "distance", "median_ns": 60.0, "psnr_db": 41.0}]
        out, count = Q.psnr_floor_rows(rows, ["distance"], "full")
        self.assertEqual(count, 1)
        self.assertEqual(out[1]["median_ns"], 100.0)
        self.assertEqual(out[3]["median_ns"], 60.0)

    def test_class_weights_inverse_frequency_clipped(self):
        self.assertEqual(Q.class_weights([0, 0, 0, 1]).tolist(), [1.0, 3.0, 20.0, 20.0])
        with self.assertRaises(ValueError):
            Q.class_weights([4])

    def test_unearned_marks_seeds_at_most_one(self):
        self.assertEqual(Q.unearned_seeds({"1337": 0.99, "2024": 1.02, "7": 1.0}), ["1337", "7"])

    def test_estimate_scales_idea_102s_measured_run(self):
        self.assertAlmostEqual(Q.estimate_hours(10, 13, 5, 6, 2.4), 2.4 * 130 / 30)
        with self.assertRaises(ValueError):
            Q.estimate_hours(0, 13, 5, 6, 2.4)

    def test_level_shares_sum_to_one(self):
        shares = Q.level_shares(np.array([[0, 1, 2, 3]]))
        self.assertEqual(shares, [0.25, 0.25, 0.25, 0.25])

    def test_image_budget_gives_the_floor(self):
        b = Q.image_budget(40.0, 10, 10)
        mse = b / (3 * 10 * 10)
        self.assertAlmostEqual(10.0 * np.log10(255.0 ** 2 / mse), 40.0, places=9)


class TestConfig(unittest.TestCase):
    def test_pins_and_tool_hash_are_empty_until_the_main_session_fills_them(self):
        self.assertTrue(CFG["tool_sha256"] == "" or len(CFG["tool_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
        self.assertTrue(all(v == "" or len(v) == 64 for v in CFG["pins"].values()))  # empty until pinned (main session 2026-11-16)
        for run in CFG["source_runs"].values():
            self.assertTrue(run["state_sha256"] == "" or len(run["state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
            self.assertTrue(all(v == "" or len(v) == 64 for v in run["group_pins"].values()))  # empty until pinned (main session 2026-11-16)

    def test_own_and_loaded_files_exist(self):
        for rel in CFG["pins"]:
            self.assertTrue((REPO / rel).is_file(), rel)

    def test_settings_match_the_plan(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["threads"], 8)
        self.assertEqual(CFG["psnr_min_db"], 40.0)
        self.assertEqual(CFG["draws"], 512)
        self.assertEqual(CFG["renderer_required"], "RTX 3080")
        self.assertEqual(CFG["level_kept"], [1.0, 0.5, 0.2, 0.0])
        self.assertEqual(CFG["hours_limit"], 6.0)

    def test_tool_is_this_ideas_own_binary(self):
        self.assertIn("x124", CFG["tool"])

    def test_pruning_runs_are_idea_136s(self):
        for run in CFG["pruning_runs"].values():
            self.assertIn("136_occlusion_node_pruning_cap_usable", run["root"])
            self.assertTrue(run["state_sha256"] == "" or len(run["state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)

    def test_train_seed_lookup(self):
        self.assertEqual(Q.train_seed_of({"train_seed": 1340}, 1337), 1340)
        self.assertEqual(Q.train_seed_of({"train_seed": 1337}, 1337), 1337)
        self.assertEqual(Q.train_seed_of({"tau": 0.1}, 2024), 2024)

    def test_recorded_train_seeds_of_idea_136(self):
        path = REPO / "playground/_output/136_occlusion_node_pruning_cap_usable/full/state.json"
        if not path.is_file():
            self.skipTest("idea 136's full output is not on disk")
        trained = json.loads(path.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        self.assertEqual(Q.train_seed_of(trained["T100k_1"]["1337"], 1337), 1340)
        for mesh, per_seed in trained.items():
            for s, rec in per_seed.items():
                if (mesh, s) != ("T100k_1", "1337"):
                    self.assertEqual(Q.train_seed_of(rec, int(s)), int(s), (mesh, s))


class TestFlowShape(unittest.TestCase):
    def test_stage_list_is_the_plan_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        names = re.findall(r'Stage\("(\w+)"', text)
        self.assertEqual(names, ["source", "tool", "tree", "labels", "train", "levels", "draw", "score", "summary"])

    def test_run_flow_declares_the_gate_from_the_core(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("GATE = Q.GATE", text)
        self.assertIn("GATE_SPEC = Q.GATE_SPEC", text)
        self.assertIn("Pipeline(IDEA, gate=GATE", text)

    def test_draw_stage_guards_before_any_timed_draw(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        draw = text[text.index("def draw_stage"):text.index("def score_stage")]
        self.assertLess(draw.index("_guard(ctx)"), draw.index("fc.run(args"))
        self.assertIn("BLOCKED: degenerate network", text)

    def test_run_all_bat_calls_the_flow_and_the_integrity_check(self):
        text = RUN_ALL.read_text(encoding="utf-8")
        self.assertIn("run_flow.py", text)
        self.assertIn("check_integrity.bat", text)
        self.assertIn("--list", text)


class TestRandomRule(unittest.TestCase):
    def test_numpy_random_is_only_used_in_split_functions(self):
        for path in (CORE, RUN_FLOW):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                if fn.name.startswith("split_"):
                    continue
                for node in ast.walk(fn):
                    if isinstance(node, ast.Attribute) and node.attr == "random":
                        self.fail(f"{path.name}: {fn.name} uses .random outside a split_ function")


if __name__ == "__main__":
    unittest.main()
