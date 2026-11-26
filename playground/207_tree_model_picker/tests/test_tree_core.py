"""
Idea 207 tests: arithmetic on toy inputs, the flat-array tree walk against a hand-built tree, the float32 threshold rule,
the leave-one-out candidate builder, the smallest-model rule, and text checks of the flow and the fitting script.
Runs under the STANDARD interpreter (numpy only). No scikit-learn, no LightGBM, no torch, no tool, no shell.
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import tree_core as TC  # noqa: E402
import fit_trees as FT  # noqa: E402  (imports numpy and tree_core only at module level)

BANNED = "ag" + "ent"


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


class FeatureTest(unittest.TestCase):
    def test_axis_directions_give_the_angles(self):
        f = TC.tree_features(np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]), np.zeros(3))
        self.assertEqual(f.shape, (3, 8))
        self.assertAlmostEqual(float(f[0, 4]), 0.0, places=6)          # azimuth of +x
        self.assertAlmostEqual(float(f[0, 5]), 0.0, places=6)          # elevation of +x
        self.assertAlmostEqual(float(f[1, 5]), math.pi / 2, places=6)  # elevation of +y (the up axis)
        self.assertAlmostEqual(float(f[2, 4]), math.pi / 2, places=6)  # azimuth of +z
        self.assertAlmostEqual(float(f[2, 7]), 0.0, places=6)          # cos(azimuth of +z)
        self.assertAlmostEqual(float(f[2, 6]), 1.0, places=6)          # sin(azimuth of +z)

    def test_log_radius_is_column_three(self):
        f = TC.tree_features(np.array([[0.0, 0.0, 2.0]]), np.array([0.75]))
        self.assertAlmostEqual(float(f[0, 3]), 0.75, places=6)
        self.assertEqual(f.dtype, np.float32)


class ThresholdTest(unittest.TestCase):
    def test_float64_just_above_a_float32_value_gives_that_value(self):
        v = np.float32(0.3)
        t = np.array([float(v) + 1e-12])
        self.assertEqual(float(TC.float32_below(t)[0]), float(v))

    def test_float64_just_below_a_float32_value_gives_the_next_one_down(self):
        v = np.float32(0.3)
        t = np.array([float(v) - 1e-12])
        f = TC.float32_below(t)[0]
        self.assertLess(float(f), float(v))
        self.assertLessEqual(float(f), float(t[0]))

    def test_comparison_matches_the_double_rule(self):
        rng = np.random.default_rng(3)
        t = rng.normal(size=200)
        f = TC.float32_below(t)
        x = rng.normal(size=400).astype(np.float32)
        for thr_f, thr in zip(f[:40], t[:40]):
            want = x.astype(np.float64) <= thr
            got = x <= thr_f
            self.assertTrue(np.array_equal(want, got))


class FlatTreeTest(unittest.TestCase):
    def _tree(self):
        # root: x0 <= 0.5 -> left leaf A ([1, 0]); else node 1: x1 <= 0.25 -> leaf B ([0, 1]), else leaf C ([0, 0.5]).
        feat = np.array([0, -1, 1, -1, -1])
        thr = np.array([0.5, 0.0, 0.25, 0.0, 0.0])
        left = np.array([1, -1, 3, -1, -1])
        right = np.array([2, -1, 4, -1, -1])
        val = np.array([[0, 0], [1, 0], [0, 0], [0, 1], [0, 0.5]], np.float64)
        return {"feature": feat, "threshold": thr, "left": left, "right": right, "value": val, "tree_class": 0}

    def test_walk_reaches_the_hand_built_leaves(self):
        a = TC.build_flat(TC.KIND_RF_COST, [self._tree()], [10, 11], 8, 2)
        X = np.zeros((3, 8), np.float32)
        X[0, 0] = 0.2                      # left leaf A: payload [1, 0]
        X[1, 0] = 0.7
        X[1, 1] = 0.1                      # right, then x1 <= 0.25: leaf B [0, 1]
        X[2, 0] = 0.7
        X[2, 1] = 0.9                      # right, then else: leaf C [0, 0.5]
        rows = TC.leaf_rows(a, X)[0]
        self.assertEqual(rows.tolist(), [0, 1, 2])
        picks = TC.flat_pick(a, X)
        self.assertEqual(picks.tolist(), [11, 10, 10])  # argmin of the leaf cost vectors

    def test_threshold_equal_to_the_split_goes_left(self):
        a = TC.build_flat(TC.KIND_RF_COST, [self._tree()], [10, 11], 8, 2)
        X = np.zeros((1, 8), np.float32)
        X[0, 0] = np.float32(0.5)
        self.assertEqual(int(TC.leaf_rows(a, X)[0, 0]), 0)

    def test_file_size_matches_the_layout(self):
        a = TC.build_flat(TC.KIND_RF_COST, [self._tree()], [10, 11], 8, 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.bin"
            size = TC.write_flat(path, a)
            T, N, L, C, M = 1, 5, 3, 2, 2
            want = 8 + 7 * 4 + 4 * T + 4 * T + 2 * N + 4 * N + 4 * N + 4 * N + 4 * L * C + 4 * M
            self.assertEqual(size, want)
            back = TC.read_flat(path)
            self.assertEqual(back["kind"], TC.KIND_RF_COST)
            self.assertTrue(np.array_equal(back["out_plane"], np.array([10, 11], np.int32)))
            self.assertTrue(np.array_equal(TC.leaf_rows(back, np.zeros((1, 8), np.float32)),
                                           TC.leaf_rows(a, np.zeros((1, 8), np.float32))))

    def test_rerank_table_size_matches_the_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.bin"
            size = TC.write_rerank_table(path, np.eye(3)[:, :3].astype(np.float32), np.zeros(3, np.float32),
                                         np.array([0, 1, 2], np.int32), np.zeros(5, np.int32),
                                         np.zeros(5, np.float32), 4)
            self.assertEqual(size, 8 + 8 + 4 + 3 * 12 + 3 * 4 + 3 * 4 + 5 * 4 + 5 * 4)


class CandidateTest(unittest.TestCase):
    def test_leave_one_out_never_proposes_the_rows_own_label(self):
        rng = np.random.default_rng(11)
        n = 12
        dirs = TC.unit_rows(rng.normal(size=(n, 3)))
        logr = rng.normal(size=n)
        labels = np.arange(n, dtype=np.int64)  # every row has its own plane id, so a proposal shows the proposer
        fixed = 999                            # a plane no row carries: it is added as the fixed candidate
        cand, ang, gap, count = TC.propose_candidates(dirs, logr, dirs, logr, labels, fixed,
                                                      self_index=np.arange(n))
        for i in range(n):
            own = [int(c) for c in cand[i, :count[i]] if int(c) == i]
            self.assertEqual(own, [], f"row {i} proposes its own label")
            self.assertIn(fixed, cand[i, :count[i]].tolist())
            self.assertEqual(int(count[i]), len(set(cand[i, :count[i]].tolist())))

    def test_candidates_are_distinct_and_nearest_first(self):
        dirs = np.array([[0, 0, 1.0], [0, 0.01, 1.0], [1.0, 0, 0], [0, 0, 1.0]])
        dirs = TC.unit_rows(dirs)
        logr = np.zeros(4)
        labels = np.array([5, 5, 7, 9], np.int64)
        cand, ang, gap, count = TC.propose_candidates(dirs[:1], logr[:1], dirs, logr, labels, 3)
        got = cand[0, :count[0]].tolist()
        # rows 0 and 3 are both at distance zero; the stable order keeps row 0 first, so label 5 comes first
        self.assertEqual(got[0], 5)
        self.assertIn(9, got)                     # row 3 proposes its label 9 as well
        self.assertIn(7, got)                     # row 2, the far one, is still among the 8 nearest
        self.assertEqual(len(got), len(set(got)))  # label 5 (row 1, the same plane) is not repeated
        self.assertEqual(got[-1], 3)              # the fixed plane is appended last

    def test_pair_matrix_one_hot_and_rank(self):
        vf = np.arange(16, dtype=np.float32).reshape(2, 8)
        cand = np.array([[0, 1, -1], [2, -1, -1]], np.int64)
        ang = np.ones((2, 3)) * 2.0
        gap = np.ones((2, 3)) * 0.5
        axis = np.array([0, 1, 2], np.int64)
        offset = np.array([0.1, 0.2, 0.3])
        X, vi, si, p = TC.pair_matrix(vf, cand, ang, gap, axis, offset)
        self.assertEqual(X.shape, (3, TC.PAIR_FEATURES))
        self.assertEqual(X[0, 8:11].tolist(), [1.0, 0.0, 0.0])
        self.assertEqual(X[1, 8:11].tolist(), [0.0, 1.0, 0.0])
        self.assertEqual(X[2, 8:11].tolist(), [0.0, 0.0, 1.0])
        self.assertEqual(si.tolist(), [0, 1, 0])  # rank = slot


class RuleTest(unittest.TestCase):
    def test_prefer_smallest_takes_the_small_model_within_the_tolerance(self):
        self.assertEqual(TC.prefer_smallest([0.4900, 0.4905, 0.6000], [100, 10, 50]), 1)

    def test_prefer_smallest_takes_the_best_when_others_are_far(self):
        self.assertEqual(TC.prefer_smallest([0.4900, 0.4950, 0.6000], [100, 10, 50]), 0)

    def test_pick_per_view_takes_the_lowest_prediction(self):
        pred = np.array([0.5, 0.2, 0.9, 0.1])
        vi = np.array([0, 0, 1, 1])
        plane = np.array([4, 5, 6, 7])
        self.assertEqual(TC.pick_per_view(pred, vi, plane, 2).tolist(), [5, 7])

    def test_pooled_ratio(self):
        self.assertAlmostEqual(TC.pooled_ratio([1.0, 3.0], [2.0, 2.0]), 1.0)

    def test_leak_check_raises_when_a_fresh_direction_is_too_close(self):
        old_cap = np.array([_unit([0.0, 1.0, 0.2])])
        known = np.array([_unit([0.0, 1.0, 0.25])])
        close = np.array([_unit([0.0, 1.0, 0.22])])
        with self.assertRaises(ValueError):
            TC.check_fresh_leak(close, known, old_cap, 5.0, 2.0)

    def test_fresh_directions_keep_the_gaps(self):
        old_cap = np.array([_unit([0.0, 1.0, 0.2])])
        known = np.array([_unit([1.0, 0.0, 0.0]), _unit([0.0, 0.0, 1.0])])
        new = TC.split_fresh_cap_directions(4, old_cap, known, 20.0, 2.0, seed=1)
        self.assertEqual(len(new), 4)
        info = TC.check_fresh_leak(new, known, old_cap, 20.0, 2.0)
        self.assertGreaterEqual(info["closest_known_deg"], 20.0 - 1e-6)


class FitterRulesTest(unittest.TestCase):
    def test_grid_sizes_and_fit_count(self):
        sizes = {"rf_pick": len(FT.RF_PICK_GRID), "rf_cost": len(FT.RF_COST_GRID),
                 "gbt_pick": len(FT.GBT_PICK_GRID), "gbt_rerank": len(FT.GBT_RERANK_GRID)}
        self.assertEqual(sizes, {"rf_pick": 12, "rf_cost": 4, "gbt_pick": 8, "gbt_rerank": 8})
        per_mesh = sum(sizes.values()) * len(FT.SEEDS) + len(sizes) * len(FT.SEEDS)
        self.assertEqual(per_mesh, 108)

    def test_seeds_are_the_three_fixed_ones(self):
        self.assertEqual(FT.SEEDS, (1337, 2024, 7))


class FlowTextTest(unittest.TestCase):
    def setUp(self):
        self.flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
        self.fit = (SCRIPTS / "fit_trees.py").read_text(encoding="utf-8")
        self.core = (SCRIPTS / "tree_core.py").read_text(encoding="utf-8")
        self.cfg = json.loads((IDEA / "configs" / "trees.json").read_text(encoding="utf-8"))

    def test_gate_phrase_and_decision_path(self):
        self.assertIn("for every mesh", self.flow)
        self.assertIn("high_depth_complexity", self.flow)
        self.assertIn("ctx.decide_gate(", self.flow)
        self.assertNotIn("ctx.decide(", self.flow)
        self.assertNotIn("def decide(", self.flow)

    def test_quick_run_raises_incomplete(self):
        self.assertIn('raise Incomplete("quick run', self.flow)

    def test_no_sklearn_or_lightgbm_import_in_the_flow_or_core(self):
        pattern = re.compile(r"^\s*(import|from)\s+(sklearn|lightgbm)", re.MULTILINE)
        self.assertIsNone(pattern.search(self.flow))
        self.assertIsNone(pattern.search(self.core))

    def test_fitter_imports_no_flow_or_shared_module(self):
        pattern = re.compile(r"^\s*(import|from)\s+(flow_common|pipeline|gate_spec|gpu_train|picker_core|run_flow)",
                             re.MULTILINE)
        self.assertIsNone(pattern.search(self.fit))

    def test_random_state_only_inside_train_or_split_functions(self):
        tree = ast.parse(self.fit)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.keyword) and sub.arg == "random_state":
                        self.assertTrue(node.name.startswith(("train_", "split_")), node.name)

    def test_timeouts_are_at_least_twice_the_estimates(self):
        for name, lim in self.cfg["stage_limits"].items():
            self.assertGreaterEqual(lim["timeout_s"], 2 * lim["estimate_s"], name)

    def test_config_keys_used_by_the_flow_exist(self):
        used = set(re.findall(r'CFG\["([A-Za-z0-9_]+)"\]', self.flow))
        missing = sorted(k for k in used if k not in self.cfg)
        self.assertEqual(missing, [])

    def test_every_pin_key_is_a_string(self):
        for key, value in self.cfg["pins"].items():
            self.assertIsInstance(value, str, key)

    def test_banned_word_absent_from_idea_files(self):
        pattern = re.compile(BANNED, re.IGNORECASE)
        for path in IDEA.rglob("*"):
            if not path.is_file() or path.resolve() == Path(__file__).resolve():
                continue
            if path.suffix in {".py", ".cpp", ".txt", ".md", ".json", ".bat", ".cmake"} or path.name == "CMakeLists.txt":
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8", errors="ignore")), str(path))


if __name__ == "__main__":
    unittest.main()
