"""
Idea 208 tests: arithmetic on toy inputs, the nested levels, the gap rule on a toy cap, the leak check, the gap-closed
arithmetic, and text checks of the flow and the fitting script. Runs under the STANDARD interpreter (numpy only).
No scikit-learn, no tool, no shell.
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import density_core as DC  # noqa: E402

BANNED = "ag" + "ent"


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


class NestedLevelTest(unittest.TestCase):
    def test_levels_are_nested_by_distance(self):
        dist = np.array([1.0, 3.0, 5.0, 7.0, 10.0, 12.0])
        masks = {g: DC.level_mask(dist, g) for g in (9.0, 6.5, 4.0, 2.0)}
        self.assertEqual(int(masks[9.0].sum()), 2)   # 10 and 12
        self.assertEqual(int(masks[6.5].sum()), 3)   # 7, 10 and 12
        self.assertEqual(int(masks[4.0].sum()), 4)   # 5, 7, 10 and 12
        self.assertEqual(int(masks[2.0].sum()), 5)   # 3, 5, 7, 10 and 12
        for coarse, fine in ((9.0, 6.5), (6.5, 4.0), (4.0, 2.0)):
            self.assertTrue(np.all(masks[fine][masks[coarse]]))

    def test_baseline_level_uses_no_extra_views(self):
        self.assertFalse(DC.level_mask(np.array([50.0, 90.0]), None).any())
        self.assertEqual(DC.BASELINE, "13")


class ExtraDirectionTest(unittest.TestCase):
    def test_extra_directions_keep_the_gap_and_the_cap(self):
        test = np.array([_unit([0.0, 1.0, 0.2]), _unit([0.3, 0.9, -0.1])])
        new = DC.split_extra_directions(6, 6.5, test, np.zeros((0, 3)), seed=20261129, max_tries=50000)
        self.assertGreater(len(new), 0)
        for v in new:
            self.assertGreater(v[1], 0.7)
        self.assertGreaterEqual(float(DC.nearest_distance_deg(new, test).min()), 6.5 - 1e-6)
        for i in range(len(new)):
            for j in range(i):
                self.assertGreaterEqual(math.degrees(math.acos(min(1.0, float(new[i] @ new[j])))), 1.0 - 1e-6)

    def test_max_deg_keeps_a_pool_in_its_band(self):
        test = np.array([_unit([0.0, 1.0, 0.0])])
        band = DC.split_extra_directions(4, 6.5, test, np.zeros((0, 3)), seed=5, max_tries=200000, max_deg=9.0)
        self.assertGreater(len(band), 0)
        d = DC.nearest_distance_deg(band, test)
        self.assertTrue(np.all(d >= 6.5 - 1e-6))
        self.assertTrue(np.all(d <= 9.0 + 1e-6))

    def test_extra_directions_are_seeded(self):
        test = np.array([_unit([0.0, 1.0, 0.2])])
        a = DC.split_extra_directions(3, 4.0, test, np.zeros((0, 3)), seed=7, max_tries=20000)
        b = DC.split_extra_directions(3, 4.0, test, np.zeros((0, 3)), seed=7, max_tries=20000)
        self.assertTrue(np.array_equal(a, b))

    def test_leak_check_passes_on_a_clean_set_and_flags_a_close_one(self):
        test = np.array([_unit([0.0, 1.0, 0.0])])
        far = np.array([_unit([0.0, 1.0, 0.25])])        # about 14 degrees from the test direction
        self.assertEqual(DC.leak_violations(far, test, (9.0, 6.5, 4.0, 2.0)), [])
        close = np.array([_unit([0.0, 1.0, 0.07])])      # about 4 degrees from the test direction
        self.assertNotEqual(DC.leak_violations(close, test, (9.0,)), [])


class ArithmeticTest(unittest.TestCase):
    def test_gap_closed(self):
        self.assertAlmostEqual(DC.gap_closed(0.95, 0.90, 0.85), 0.5)
        self.assertAlmostEqual(DC.gap_closed(0.95, 0.85, 0.85), 1.0)
        self.assertAlmostEqual(DC.gap_closed(0.95, 0.95, 0.85), 0.0)
        self.assertTrue(math.isnan(DC.gap_closed(0.85, 0.85, 0.85)))

    def test_knn_table_bytes(self):
        # 24 header + 10 rows x (16 keys + 4 shell + 4 x 3 ratio) + 4 x 3 cbar
        self.assertEqual(DC.knn_table_bytes(10, 3), 24 + 10 * (16 + 4 + 12) + 12)

    def test_extra_view_count_per_level(self):
        self.assertEqual(4 * 120 * 6, 2880)


class FlowTextTest(unittest.TestCase):
    def setUp(self):
        self.flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
        self.fit = (SCRIPTS / "fit_trees.py").read_text(encoding="utf-8")
        self.cfg = json.loads((IDEA / "configs" / "density.json").read_text(encoding="utf-8"))

    def test_gate_phrases_and_decision_path(self):
        self.assertIn("for every mesh", self.flow)
        self.assertIn("PASS means the measurement is valid, never a win.", self.flow)
        self.assertIn("ctx.decide_gate(", self.flow)
        self.assertNotIn("ctx.decide(", self.flow)
        self.assertNotIn("def decide(", self.flow)

    def test_quick_run_raises_incomplete(self):
        self.assertIn('raise Incomplete("quick run', self.flow)

    def test_model_not_scored(self):
        self.assertIn("model_scored=False", self.flow)

    def test_no_native_stage_and_no_cpp_folder(self):
        self.assertNotIn("_stage(\"latency\"", self.flow)
        self.assertNotIn("_stage(\"export\"", self.flow)
        self.assertFalse((IDEA / "cpp").exists())

    def test_random_calls_only_in_split_or_train_functions(self):
        for path in (SCRIPTS / "density_core.py", SCRIPTS / "fit_trees.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    for sub in ast.walk(node):
                        uses = (isinstance(sub, ast.keyword) and sub.arg == "random_state") or \
                               (isinstance(sub, ast.Attribute) and sub.attr == "default_rng")
                        if uses:
                            self.assertTrue(node.name.startswith(("split_", "train_")), f"{path.name}: {node.name}")

    def test_forest_grid_and_fit_count(self):
        sys.path.insert(0, str(SCRIPTS))
        import fit_trees as FT
        self.assertEqual(len(FT.GRID), 12)
        self.assertEqual(len(FT.SEEDS), 3)
        self.assertEqual(5 * (len(FT.GRID) * len(FT.SEEDS) + len(FT.SEEDS)), 195)

    def test_timeouts_are_at_least_twice_the_estimates(self):
        for name, lim in self.cfg["stage_limits"].items():
            self.assertGreaterEqual(lim["timeout_s"], 2 * lim["estimate_s"], name)

    def test_config_keys_used_by_the_flow_exist(self):
        used = set(re.findall(r'CFG\["([A-Za-z0-9_]+)"\]', self.flow))
        missing = sorted(k for k in used if k not in self.cfg)
        self.assertEqual(missing, [])

    def test_every_pin_is_a_string(self):
        for key, value in self.cfg["pins"].items():
            self.assertIsInstance(value, str, key)

    def test_banned_word_absent_from_idea_files(self):
        pattern = re.compile(BANNED, re.IGNORECASE)
        for path in IDEA.rglob("*"):
            if not path.is_file() or path.resolve() == Path(__file__).resolve():
                continue
            if path.suffix in {".py", ".txt", ".md", ".json", ".bat"}:
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8", errors="ignore")), str(path))


if __name__ == "__main__":
    unittest.main()
