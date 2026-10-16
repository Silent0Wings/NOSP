"""Unit tests for the idea-29 kNN confidence gate calibrator (playground/29_knn_confidence_gate/scripts/fit_gate.py).

Pure functions only: Clopper-Pearson bounds, the margin grid, the grid search on a tiny
synthetic table, infeasible arms, JSON serialization of disabled signals, resplits."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
FIT_GATE_DIR = REPO_ROOT / "playground" / "29_knn_confidence_gate" / "scripts"
if str(FIT_GATE_DIR) not in sys.path:
    sys.path.insert(0, str(FIT_GATE_DIR))

import fit_gate as fg  # noqa: E402


def _table(n_pass, n_fail, *, dist_pass=0.1, dist_fail=3.0, n_flat=0, flat_dist=0.1):
    """Non-flat rows with s_agree = s_margin = 1 (both constraints always met) and a distance
    split: n_pass rows accepted and passing at dist_pass, n_fail failing at dist_fail, plus
    n_flat flat rows that the gate must never count."""
    dist = [dist_pass] * n_pass + [dist_fail] * n_fail + [flat_dist] * n_flat
    passed = [True] * n_pass + [False] * n_fail + [True] * n_flat
    flat = [False] * (n_pass + n_fail) + [True] * n_flat
    n = len(dist)
    return {
        "plane": np.zeros(n, dtype=np.int64),
        "s_agree": np.ones(n, dtype=np.float32),
        "s_margin": np.ones(n, dtype=np.float32),
        "s_dist": np.asarray(dist, dtype=np.float32),
        "flat": np.asarray(flat, dtype=bool),
        "passed": np.asarray(passed, dtype=bool),
    }


class TestClopperPearson(unittest.TestCase):
    def test_all_successes_closed_form(self):
        # x = n gives alpha ** (1 / n).
        for n in (1, 10, 200):
            self.assertAlmostEqual(fg.cp_lower_bound(n, n, 0.95), 0.05 ** (1.0 / n), places=9)

    def test_zero_successes_is_zero(self):
        self.assertEqual(fg.cp_lower_bound(0, 50, 0.95), 0.0)
        self.assertEqual(fg.cp_lower_bound(0, 0, 0.95), 0.0)

    def test_monotone_in_successes(self):
        bounds = [fg.cp_lower_bound(x, 50, 0.95) for x in range(0, 51)]
        self.assertTrue(all(b2 >= b1 for b1, b2 in zip(bounds, bounds[1:])))
        self.assertLess(bounds[25], bounds[50])

    def test_matches_two_sided_reference(self):
        # Textbook exact 95 % two-sided interval for 9 of 10 is [0.5550, 0.9975]; its lower
        # end is the one-sided bound at alpha = 0.025.
        self.assertAlmostEqual(fg.cp_lower_bound(9, 10, 0.975), 0.5550, places=3)

    def test_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            fg.cp_lower_bound(11, 10, 0.95)
        with self.assertRaises(ValueError):
            fg.cp_lower_bound(1, 10, 1.0)


class TestMarginGrid(unittest.TestCase):
    def test_small_k_uses_every_value(self):
        grid = fg.margin_grid(5)
        self.assertEqual(len(grid), 6)
        np.testing.assert_allclose(grid, [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], atol=1e-6)

    def test_large_k_caps_at_six_including_smallest(self):
        grid = fg.margin_grid(8)
        self.assertLessEqual(len(grid), fg.MARGIN_GRID_MAX)
        self.assertEqual(float(grid[0]), 0.0)
        self.assertAlmostEqual(float(grid[-1]), 1.0, places=6)


class TestReadSignals(unittest.TestCase):
    def test_parses_inf_nan_and_flags(self):
        text = ("id,fold,plane,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct\n"
                "0,calib,3,0.95,0.4,0.5,0.99,0,1,2.5\n"
                "1,calib,65535,-inf,0,nan,-inf,1,0,0.1\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signals.csv"
            path.write_text(text, encoding="utf-8")
            t = fg.read_signals(path)
        self.assertEqual(t["plane"].tolist(), [3, 65535])
        self.assertEqual(t["flat"].tolist(), [False, True])
        self.assertEqual(t["passed"].tolist(), [True, False])
        self.assertTrue(np.isneginf(t["s_agree"][1]))
        self.assertTrue(np.isnan(t["s_dist"][1]))


class TestSearch(unittest.TestCase):
    def test_distance_only_picks_max_coverage_under_bound(self):
        # 200 accepted rows all pass (lower bound 0.985 >= 0.97); adding the 100 failing rows
        # drops precision to 2/3, which is infeasible. The 50 flat rows never count.
        table = _table(200, 100, n_flat=50)
        grids = fg.build_grids(table, 5)
        result = fg.search_arm(table, "distance_only", grids, 5, 0.97, 0.95)
        self.assertTrue(result["feasible"])
        self.assertAlmostEqual(result["dist_max"], 0.1, places=6)
        self.assertAlmostEqual(result["calib_coverage_nonflat"], 200 / 300, places=9)
        self.assertEqual(result["calib_accepted_nonflat"], 200)
        self.assertIsNone(result["agree_min"])
        self.assertIsNone(result["margin_min"])

    def test_infeasible_when_every_row_fails(self):
        table = _table(0, 100)
        table["passed"][:] = False
        grids = fg.build_grids(table, 5)
        result = fg.search_arm(table, "distance_only", grids, 5, 0.97, 0.95)
        self.assertFalse(result["feasible"])
        for key in ("agree_min", "margin_min", "dist_max", "calib_cp_lower"):
            self.assertIsNone(result[key])
        # An infeasible arm accepts nothing.
        self.assertEqual(int(fg.accept_mask(table, None).sum()), 0)

    def test_null_serialization_for_disabled_signals(self):
        table = _table(200, 100)
        arms = fg.fit_all_arms(table, 5, 0.97, 0.95)
        doc = fg.thresholds_document(arms, k=5, eps_flat=0.005, retention=0.97,
                                     confidence=0.95, precision=0.97)
        dumped = json.loads(json.dumps(doc))
        dist_only = dumped["arms"]["distance_only"]
        self.assertIsNone(dist_only["agree_min"])
        self.assertIsNone(dist_only["margin_min"])
        self.assertIsInstance(dist_only["dist_max"], float)
        self.assertEqual(list(dumped["arms"].keys()), list(fg.ARMS))
        self.assertEqual(dumped["precision_target"], 0.97)

    def test_margin_grid_respects_float32_comparison(self):
        # A margin of exactly 3/5 must be accepted by the threshold 3/5 (both in float32).
        table = _table(10, 0)
        table["s_margin"][:] = np.float32(3 / 5)
        self.assertTrue(bool(fg.accept_mask(table, {"agree": None, "margin": 3 / 5, "dist": None}).all()))


class TestSplitResplits(unittest.TestCase):
    def test_halves_are_disjoint_and_cover_range(self):
        n = 41
        for fit_idx, eval_idx in fg.split_resplits(n, seed=7, count=3):
            self.assertEqual(len(set(fit_idx.tolist()) & set(eval_idx.tolist())), 0)
            self.assertEqual(sorted(fit_idx.tolist() + eval_idx.tolist()), list(range(n)))

    def test_seeded_and_deterministic(self):
        a = fg.split_resplits(30, seed=11, count=2)
        b = fg.split_resplits(30, seed=11, count=2)
        for (fa, ea), (fb, eb) in zip(a, b):
            np.testing.assert_array_equal(fa, fb)
            np.testing.assert_array_equal(ea, eb)


class TestFlowSplits(unittest.TestCase):
    """split_interleaved / split_cap_holdout from scripts/run_flow.py on in-memory positions."""

    @classmethod
    def setUpClass(cls):
        import run_flow  # noqa: E402  (imports only; the Pipeline is declared, not run)
        cls.rf = run_flow

    def test_interleaved_counts_and_determinism(self):
        fold = self.rf.split_interleaved(1000, 7)
        labels, counts = np.unique(fold, return_counts=True)
        self.assertEqual(dict(zip(labels.tolist(), counts.tolist())),
                         {"calib": 150, "test": 150, "train": 700})
        np.testing.assert_array_equal(fold, self.rf.split_interleaved(1000, 7))
        self.assertFalse(np.array_equal(fold, self.rf.split_interleaved(1000, 8)))

    def test_cap_holdout_counts_and_determinism(self):
        rng = np.random.default_rng(0)
        pos = rng.normal(size=(1000, 3))
        center = np.zeros(3)
        fold = self.rf.split_cap_holdout(pos, center, 11)
        labels, counts = np.unique(fold, return_counts=True)
        self.assertEqual(dict(zip(labels.tolist(), counts.tolist())),
                         {"calib": 150, "test": 150, "train": 700})
        np.testing.assert_array_equal(fold, self.rf.split_cap_holdout(pos, center, 11))

    def test_cap_holdout_geometry_along_seeded_axis(self):
        rng = np.random.default_rng(0)
        pos = rng.normal(size=(1000, 3)) + np.array([0.2, -0.1, 0.3])
        center = np.array([0.2, -0.1, 0.3])
        seed = 11
        fold = self.rf.split_cap_holdout(pos, center, seed)
        # Re-derive the axis exactly as split_cap_holdout does (same seeded draw).
        axis = np.random.default_rng(seed).normal(size=3)
        axis = axis / np.linalg.norm(axis)
        u = pos - center
        u = u / np.linalg.norm(u, axis=1)[:, None]
        s = u @ axis
        test, calib, train = s[fold == "test"], s[fold == "calib"], s[fold == "train"]
        self.assertGreater(test.min(), train.max())   # test = cap on +a
        self.assertLess(calib.max(), train.min())     # calib = cap on -a
        self.assertLess(calib.max(), test.min())


if __name__ == "__main__":
    unittest.main()
