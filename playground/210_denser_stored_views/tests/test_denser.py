"""
Idea 210 tests: the arithmetic of the variant gate on toy inputs, the config against the gate text and the stage budget,
and text checks of this folder. Runs under the STANDARD interpreter (numpy only). No tool, no shell, no scikit-learn.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import arm_core as A  # noqa: E402

CFG = json.loads((IDEA / "configs" / "denser.json").read_text(encoding="utf-8"))
BANNED = "ag" + "ent"
DASHES = (chr(0x2014), chr(0x2013))


class ArmRowsTest(unittest.TestCase):
    def picks(self, n=4):
        base = np.arange(n) % 7
        return {"w81": base, "dense": base + 1, "forest": base + 2}

    def test_six_arms_per_view_and_consecutive(self):
        rows = A.arm_rows([0, 1, 2, 3], self.picks())
        self.assertEqual(len(rows), 24)
        for k in range(0, 24, 6):
            self.assertEqual([r[1] for r in rows[k:k + 6]], list(A.ARMS))
            self.assertEqual(len({r[0] for r in rows[k:k + 6]}), 1)

    def test_fixed_arms_use_their_trees_and_plane_arms_their_pick(self):
        rows = A.arm_rows([0, 1], self.picks(2))
        by = {(v, a): t for v, a, t in rows}
        for v in (0, 1):
            self.assertEqual(by[(v, "sah")], A.SAH_TREE)
            self.assertEqual(by[(v, "sah_b")], A.SAH_TREE)
            self.assertEqual(by[(v, "plain")], A.PLAIN_TREE)
        self.assertEqual(by[(0, "w81")], 0)
        self.assertEqual(by[(0, "dense")], 1)

    def test_all_three_picks_equal_still_gives_six_rows_per_view(self):
        same = {"w81": np.array([5, 5]), "dense": np.array([5, 5]), "forest": np.array([5, 5])}
        rows = A.arm_rows([0, 1], same)
        self.assertEqual(len(rows), 12)
        self.assertEqual(sum(1 for r in rows if r[2] == 5), 6)

    def test_the_arm_names_are_the_tool_convention(self):
        self.assertEqual(A.ARMS, ("sah", "sah_b", "plain", "w81", "dense", "forest"))
        self.assertEqual(A.SAH_ARMS, ("sah", "sah_b"))
        self.assertEqual(A.NO_PICK_ARMS, ("sah", "sah_b", "plain"))
        self.assertEqual(A.SAH_TREE, -2)
        self.assertEqual(A.PLAIN_TREE, -1)

    def test_plane_out_of_range_is_refused(self):
        p = self.picks(2)
        p["dense"] = np.array([0, 153])
        with self.assertRaises(ValueError):
            A.arm_rows([0, 1], p)

    def test_wrong_length_is_refused(self):
        p = self.picks(2)
        p["forest"] = np.array([0])
        with self.assertRaises(ValueError):
            A.arm_rows([0, 1], p)


class RejectedAndTotalsTest(unittest.TestCase):
    def test_rejected_is_a_non_finite_cost(self):
        joined = np.zeros((3, 5))
        joined[1, 2] = np.inf
        flags = A.rejected_flags(joined, [0, 1, 2], [0, 2, 4])
        self.assertEqual(flags.tolist(), [False, True, False])

    def test_total_adds_the_pick_time_to_every_view(self):
        total = A.total_ns([10.0, 20.0], 5.0)
        self.assertEqual(total.tolist(), [15.0, 25.0])


class RatioAndBootstrapTest(unittest.TestCase):
    def test_equal_arms_give_ratio_one(self):
        x = np.linspace(10, 20, 36)
        g = np.repeat(np.arange(6), 6)
        vals = np.tile(x[:6], 6)
        point, lo, hi = A.bootstrap_ratio(vals, vals, g, 200, 1)
        self.assertAlmostEqual(point, 1.0)
        self.assertLessEqual(lo, 1.0)
        self.assertGreaterEqual(hi, 1.0)

    def test_faster_arm_has_ratio_below_one(self):
        g = np.repeat(np.arange(6), 6)
        base = np.full(36, 100.0)
        fast = np.full(36, 90.0)
        point, lo, hi = A.bootstrap_ratio(fast, base, g, 200, 1)
        self.assertAlmostEqual(point, 0.9)
        self.assertLess(hi, 1.0)

    def test_bootstrap_is_reproducible(self):
        rng = np.random.default_rng(5)
        a = rng.uniform(1, 2, 36)
        b = rng.uniform(1, 2, 36)
        g = np.repeat(np.arange(6), 6)
        self.assertEqual(A.bootstrap_ratio(a, b, g, 300, 9), A.bootstrap_ratio(a, b, g, 300, 9))

    def test_lengths_must_match(self):
        with self.assertRaises(ValueError):
            A.bootstrap_ratio([1.0, 2.0], [1.0], [0, 0], 10, 1)


class GateRowTest(unittest.TestCase):
    def test_row_names_the_gated_metrics(self):
        m = {"point": 1.0, "lo": 0.99, "hi": 1.01}
        vs = {"plain": 0.95, "w81": 0.9, "dense": 0.8, "forest": 0.85}
        row = A.gate_row("mesh_a", m, m, m, vs)
        self.assertEqual(row["unit"], "mesh_a")
        self.assertIn("ratio_vs_w81", row)
        self.assertIn("ci_upper_vs_w81", row)
        self.assertEqual(row["plain_vs_sah"], 0.95)
        self.assertEqual(row["w81_vs_sah"], 0.9)
        self.assertEqual(row["dense_vs_sah"], 0.8)
        self.assertEqual(row["forest_vs_sah"], 0.85)

    def test_store_summary_reports_bytes_and_growth(self):
        levels = {"13": {"table_bytes": 100, "extra_views": 0, "stored_rows_refit_all": 50},
                  "9": {"table_bytes": 250, "extra_views": 720, "stored_rows_refit_all": 90}}
        s = A.store_summary(levels, "13", "9")
        self.assertAlmostEqual(s["table_bytes_ratio"], 2.5)
        self.assertEqual(s["extra_views_denser"], 720.0)

    def test_shares_sum_to_one_hundred(self):
        sh = A.shares({"a": 1.0, "b": 3.0})
        self.assertAlmostEqual(sum(sh.values()), 100.0)
        self.assertAlmostEqual(sh["b"], 75.0)


class GateTextAndConfigTest(unittest.TestCase):
    def test_gate_text_states_the_threshold_and_the_quantifier(self):
        self.assertIn("1.015", A.GATE)
        self.assertIn("for every mesh", A.GATE)
        self.assertIn("faster or equal", A.GATE)
        self.assertIn("stored", A.GATE)

    def test_config_threshold_matches_the_gate_text(self):
        self.assertEqual(CFG["gate"]["ratio_max"], 1.015)
        self.assertEqual(CFG["gate"]["ci_upper_max"], 1.015)
        self.assertIn("1.015", A.GATE)

    def test_gate_meshes_are_listed_with_their_paths_and_hashes(self):
        for m in CFG["gate_meshes"]:
            entry = CFG["meshes"][m]
            self.assertEqual(len(entry["sha256"]), 64)
            self.assertTrue(entry["path"])

    def test_gate_meshes_are_the_three_idea_208_and_winner_81_share(self):
        self.assertEqual(sorted(CFG["gate_meshes"]),
                         sorted(["high_depth_complexity", "curved_torus", "suzane_lvl_1"]))

    def test_timeouts_are_about_twice_the_estimates(self):
        total = 0
        for name, lim in CFG["stage_limits"].items():
            self.assertEqual(lim["timeout_s"], 2 * lim["estimate_s"], name)
            total += lim["estimate_s"]
        self.assertEqual(total, CFG["estimate_total_s"])

    def test_every_pin_is_filled(self):
        for rel, digest in CFG["pins"].items():
            self.assertTrue(digest, rel)
            self.assertEqual(len(digest), 64, rel)

    def test_arms_cover_the_six_arms(self):
        names = sorted(k for k in CFG["arms"] if not k.startswith("_"))
        self.assertEqual(names, sorted(A.ARMS))
        self.assertEqual(CFG["arms"]["sah"]["tree"], -2)
        self.assertEqual(CFG["arms"]["sah_b"]["tree"], -2)
        self.assertEqual(CFG["arms"]["plain"]["tree"], -1)


class TextChecksTest(unittest.TestCase):
    def files(self):
        out = []
        for path in IDEA.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix in (".py", ".md", ".json", ".bat", ".csv"):
                out.append(path)
        return out

    def test_no_banned_word_and_no_dashes(self):
        for path in self.files():
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertIsNone(re.search(BANNED, text, re.IGNORECASE), path.name)
            for d in DASHES:
                self.assertNotIn(d, text, path.name)

    def test_flow_declares_a_module_level_pipeline(self):
        text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
        self.assertTrue(re.search(r"^PIPE = Pipeline\(", text, re.MULTILINE))
        self.assertIn("timed_stages=", text)

    def test_flow_stage_order(self):
        text = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
        names = re.findall(r'_stage\("([a-z_]+)"', text)
        self.assertEqual(names, ["pins", "build", "inputs", "pick_time", "forest_time", "time", "score", "summary"])

    def test_run_all_returns_the_flow_exit_code(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("run_flow.py", text)
        self.assertIn("exit /b %errorlevel%", text)
        self.assertIn("--quick", text)


if __name__ == "__main__":
    unittest.main()
