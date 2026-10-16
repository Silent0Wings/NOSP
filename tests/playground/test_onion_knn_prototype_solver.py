"""
Unit tests for playground idea 32 (onion-knn-prototype-solver) calibrate_hit.py.

Covers the one-sided Clopper-Pearson bound (defining equation, closed form, bad input),
the margin / quantile grids, the signal-CSV reader (columns, calib-only folds), the
feasible / infeasible selection, the maximum-hit-rate choice, the tie-break order, the
exclusion of flat and non-eligible rows, null thresholds for disabled signals, the
precision / hit-rate curve, the thresholds.json shape, and the CLI exit codes.

Fixtures are tiny synthetic tables built in the test (no C++ binary, no subprocess).
Each expected value is derived by hand from the grid and rule in calibrate_hit.py.
"""

from __future__ import annotations

import csv
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[2] / "playground" / "32_onion_knn_prototype_solver" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import calibrate_hit as ch  # noqa: E402

NONE_PLANE = ch.NONE_PLANE
NONE_PROTOTYPE = ch.NONE_PROTOTYPE


def _make(groups):
    """Signal table (the arrays read_calib_signals returns) from groups of identical rows.

    Group keys: n (rows), agree, margin, dist (default 0.9, 1.0, 0.1), passed, flat (default
    True / False), plane, prototype (default 3 and 0; 65535 / 4294967295 mark 'no hit')."""
    cols = {key: [] for key in ("plane", "prototype", "s_agree", "s_margin", "s_dist", "flat", "passed")}
    for g in groups:
        for _ in range(int(g["n"])):
            cols["plane"].append(g.get("plane", 3))
            cols["prototype"].append(g.get("prototype", 0))
            cols["s_agree"].append(g.get("agree", 0.9))
            cols["s_margin"].append(g.get("margin", 1.0))
            cols["s_dist"].append(g.get("dist", 0.1))
            cols["flat"].append(g.get("flat", False))
            cols["passed"].append(g.get("passed", True))
    return {
        "plane": np.array(cols["plane"], dtype=np.int64),
        "prototype": np.array(cols["prototype"], dtype=np.int64),
        "s_agree": np.array(cols["s_agree"], dtype=np.float32),
        "s_margin": np.array(cols["s_margin"], dtype=np.float32),
        "s_dist": np.array(cols["s_dist"], dtype=np.float32),
        "flat": np.array(cols["flat"], dtype=bool),
        "passed": np.array(cols["passed"], dtype=bool),
    }


def _write_csv(path: Path, groups, fold="calib", drop=()):
    """A signals CSV in the C++ column layout (id,fold,plane,...,headroom_pct)."""
    t = _make(groups)
    header = ["id", "fold", "plane", "prototype", "s_agree", "s_margin", "s_dist",
              "rho_stored", "flat_stored", "pass_stored", "headroom_pct"]
    header = [h for h in header if h not in drop]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for i in range(t["plane"].shape[0]):
            row = {
                "id": i, "fold": fold, "plane": int(t["plane"][i]), "prototype": int(t["prototype"][i]),
                "s_agree": float(t["s_agree"][i]), "s_margin": float(t["s_margin"][i]),
                "s_dist": float(t["s_dist"][i]), "rho_stored": 0.99,
                "flat_stored": int(t["flat"][i]), "pass_stored": int(t["passed"][i]),
                "headroom_pct": 1.0,
            }
            w.writerow([row[h] for h in header])


def _tail(x, n, p):
    """P(X >= x) for X ~ Binomial(n, p), by exact summation (independent of the bisection)."""
    return sum(math.comb(n, k) * p ** k * (1.0 - p) ** (n - k) for k in range(x, n + 1))


class ClopperPearsonTests(unittest.TestCase):
    def test_zero_successes_is_zero(self):
        self.assertEqual(ch.cp_lower_bound(0, 50), 0.0)

    def test_no_trials_claims_nothing(self):
        self.assertEqual(ch.cp_lower_bound(0, 0), 0.0)

    def test_all_successes_closed_form(self):
        for n in (1, 10, 100):
            with self.subTest(n=n):
                self.assertAlmostEqual(ch.cp_lower_bound(n, n, 0.95), 0.05 ** (1.0 / n), places=9)

    def test_bound_solves_the_defining_equation(self):
        for x, n in ((1, 5), (7, 10), (90, 100), (200, 200)):
            with self.subTest(x=x, n=n):
                p = ch.cp_lower_bound(x, n, 0.95)
                self.assertAlmostEqual(_tail(x, n, p), 0.05, places=9)

    def test_bound_is_below_the_empirical_rate(self):
        for x, n in ((1, 5), (7, 10), (90, 100)):
            with self.subTest(x=x, n=n):
                self.assertLess(ch.cp_lower_bound(x, n, 0.95), x / n)

    def test_increasing_in_successes(self):
        self.assertGreater(ch.cp_lower_bound(8, 10, 0.95), ch.cp_lower_bound(7, 10, 0.95))

    def test_hundred_passes_clear_the_target(self):
        # 0.05 ** (1 / 100) = 0.9705 >= 0.97: a hit rule with 100 passing accepts can be feasible.
        self.assertGreaterEqual(ch.cp_lower_bound(100, 100, 0.95), 0.97)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            ch.cp_lower_bound(11, 10, 0.95)
        with self.assertRaises(ValueError):
            ch.cp_lower_bound(1, 10, 1.0)


class GridTests(unittest.TestCase):
    def test_margin_grid_all_values_for_small_k(self):
        grid = ch.margin_grid(5)
        self.assertEqual(grid.shape[0], 6)
        np.testing.assert_allclose(grid, [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], atol=1e-6)

    def test_margin_grid_capped_and_contains_zero(self):
        grid = ch.margin_grid(8)
        self.assertLessEqual(grid.shape[0], ch.MARGIN_GRID_MAX)
        self.assertEqual(float(grid[0]), 0.0)
        self.assertAlmostEqual(float(grid[-1]), 1.0, places=6)

    def test_margin_grid_rejects_k_below_one(self):
        with self.assertRaises(ValueError):
            ch.margin_grid(0)

    def test_quantile_grid_holds_observed_values_only(self):
        values = np.array([0.1, 0.2, 0.3, 0.4], dtype=np.float32)
        grid = ch.quantile_grid(values, 20)
        for v in grid:
            self.assertIn(float(v), [float(x) for x in values])
        self.assertEqual(float(grid[0]), float(np.float32(0.1)))
        self.assertEqual(float(grid[-1]), float(np.float32(0.4)))


class ReaderTests(unittest.TestCase):
    def test_missing_column_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "calib.csv"
            _write_csv(p, [{"n": 3}], drop=("s_dist",))
            with self.assertRaises(ValueError):
                ch.read_calib_signals(p)

    def test_test_fold_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "mixed.csv"
            _write_csv(p, [{"n": 3}], fold="test")
            with self.assertRaises(ValueError):
                ch.read_calib_signals(p)

    def test_reads_calib_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "calib.csv"
            _write_csv(p, [{"n": 4, "passed": True}, {"n": 2, "flat": True, "passed": False}])
            t = ch.read_calib_signals(p)
            self.assertEqual(t["plane"].shape[0], 6)
            self.assertEqual(int(np.count_nonzero(t["flat"])), 2)
            self.assertEqual(int(np.count_nonzero(t["passed"])), 4)


class SelectionTests(unittest.TestCase):
    def test_feasible_when_every_accepted_row_passes(self):
        # 100 non-flat rows, all pass, all alike: every grid triple accepts all 100.
        fit = ch.fit_hit_rule(_make([{"n": 100}]), k=5, target=0.97)
        self.assertTrue(fit["feasible"])
        self.assertAlmostEqual(fit["agree"], 0.9, places=6)
        self.assertAlmostEqual(fit["dist"], 0.1, places=6)
        self.assertAlmostEqual(fit["margin"], 1.0, places=6)  # tie-break: largest margin
        self.assertEqual(fit["hit_rate"], 1.0)
        self.assertEqual(fit["precision"], 1.0)

    def test_infeasible_when_nothing_passes(self):
        fit = ch.fit_hit_rule(_make([{"n": 100, "passed": False}]), k=5, target=0.97)
        self.assertFalse(fit["feasible"])
        self.assertIsNone(fit["agree"])
        self.assertIsNone(fit["margin"])
        self.assertIsNone(fit["dist"])
        self.assertIsNone(fit["hit_rate"])

    def test_infeasible_thresholds_document_is_all_null(self):
        fit = ch.fit_hit_rule(_make([{"n": 100, "passed": False}]), k=5, target=0.97)
        doc = ch.thresholds_document(fit, k=5, eps_flat=0.005, retention=0.97)
        arm = doc["arms"]["knn_proto"]
        self.assertFalse(arm["feasible"])
        self.assertIsNone(arm["agree_min"])
        self.assertIsNone(arm["margin_min"])
        self.assertIsNone(arm["dist_max"])

    def test_picks_max_hit_rate_among_feasible_triples(self):
        # 200 good rows at dist 0.1 (feasible alone: CP(200, 200) = 0.985 >= 0.97) and 50 bad
        # rows at dist 0.5 (precision 200 / 250 = 0.8 is infeasible). Max hit rate: 200 / 250.
        table = _make([{"n": 200, "dist": 0.1, "passed": True},
                       {"n": 50, "dist": 0.5, "passed": False}])
        fit = ch.fit_hit_rule(table, k=5, target=0.97)
        self.assertTrue(fit["feasible"])
        self.assertAlmostEqual(fit["dist"], 0.1, places=6)
        self.assertAlmostEqual(fit["hit_rate"], 0.8, places=9)
        self.assertEqual(fit["precision"], 1.0)

    def test_flat_rows_are_not_accepted_nor_counted(self):
        # 100 non-flat passing rows and 50 flat rows with the same signals: flat rows are
        # outside both the accepted set and the non-flat denominator.
        table = _make([{"n": 100}, {"n": 50, "flat": True}])
        fit = ch.fit_hit_rule(table, k=5, target=0.97)
        self.assertTrue(fit["feasible"])
        self.assertEqual(fit["n_nonflat"], 100)
        self.assertEqual(fit["accepted"], 100)
        self.assertEqual(fit["hit_rate"], 1.0)

    def test_nan_and_unassigned_rows_are_never_accepted(self):
        # 100 good rows; 30 rows with NaN s_dist; 20 rows with no prototype. All 150 are
        # non-flat (denominator), only the 100 good rows can be accepted.
        table = _make([{"n": 100},
                       {"n": 30, "dist": float("nan")},
                       {"n": 20, "prototype": NONE_PROTOTYPE}])
        fit = ch.fit_hit_rule(table, k=5, target=0.97)
        self.assertTrue(fit["feasible"])
        self.assertEqual(fit["n_nonflat"], 150)
        self.assertEqual(fit["accepted"], 100)
        self.assertAlmostEqual(fit["hit_rate"], 100 / 150, places=9)

    def test_plane_none_rows_are_never_accepted(self):
        table = _make([{"n": 100}, {"n": 10, "plane": NONE_PLANE}])
        fit = ch.fit_hit_rule(table, k=5, target=0.97)
        self.assertEqual(fit["accepted"], 100)
        self.assertAlmostEqual(fit["hit_rate"], 100 / 110, places=9)

    def test_disabled_signals_are_null(self):
        table = _make([{"n": 100}])
        fit = ch.fit_hit_rule(table, k=5, target=0.97, enabled=("dist",))
        self.assertTrue(fit["feasible"])
        self.assertIsNone(fit["agree"])
        self.assertIsNone(fit["margin"])
        self.assertAlmostEqual(fit["dist"], 0.1, places=6)
        doc = ch.thresholds_document(fit, k=5, eps_flat=0.005, retention=0.97)
        self.assertIsNone(doc["arms"]["knn_proto"]["agree_min"])
        self.assertIsNone(doc["arms"]["knn_proto"]["margin_min"])

    def test_margin_tie_breaks_toward_the_larger_floor(self):
        # Every margin value in the grid accepts the same 100 rows, so all six candidates tie
        # on hit rate and precision: the largest margin_min must win.
        fit = ch.fit_hit_rule(_make([{"n": 100, "margin": 1.0}]), k=5, target=0.97)
        self.assertAlmostEqual(fit["margin"], 1.0, places=6)

    def test_curve_is_non_increasing_in_hit_rate_as_target_rises(self):
        table = _make([{"n": 200, "dist": 0.1, "passed": True},
                       {"n": 50, "dist": 0.5, "passed": False}])
        rows = ch.curve(table, 5, [0.90, 0.97, 0.999], 0.95)
        self.assertTrue(rows[0]["feasible"])
        self.assertTrue(rows[1]["feasible"])
        self.assertFalse(rows[2]["feasible"])  # 0.985 < 0.999
        self.assertGreaterEqual(rows[0]["hit_rate"], rows[1]["hit_rate"])

    def test_rejects_target_outside_unit_interval(self):
        with self.assertRaises(ValueError):
            ch.fit_hit_rule(_make([{"n": 10}]), k=5, target=1.0)


class CliTests(unittest.TestCase):
    def test_writes_thresholds_curve_and_stats(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            sig = root / "calib.csv"
            _write_csv(sig, [{"n": 100}])
            out, curve_csv, stats = root / "t.json", root / "curve.csv", root / "stats.json"
            code = ch.main(["--signals", str(sig), "--k", "5", "--out", str(out),
                            "--curve-out", str(curve_csv), "--stats-out", str(stats)])
            self.assertEqual(code, 0)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["k"], 5)
            self.assertTrue(doc["arms"]["knn_proto"]["feasible"])
            self.assertAlmostEqual(doc["arms"]["knn_proto"]["dist_max"], 0.1, places=6)
            with curve_csv.open(newline="", encoding="utf-8") as f:
                header = next(csv.reader(f))
            self.assertEqual(tuple(header), ch.CURVE_COLUMNS)
            self.assertIn("fit", json.loads(stats.read_text(encoding="utf-8")))

    def test_fold_other_than_calib_exits_1(self):
        with tempfile.TemporaryDirectory() as d:
            sig = Path(d) / "test.csv"
            _write_csv(sig, [{"n": 100}], fold="test")
            code = ch.main(["--signals", str(sig), "--k", "5", "--out", str(Path(d) / "t.json")])
            self.assertEqual(code, 1)

    def test_unknown_signal_name_exits_1(self):
        with tempfile.TemporaryDirectory() as d:
            sig = Path(d) / "calib.csv"
            _write_csv(sig, [{"n": 100}])
            code = ch.main(["--signals", str(sig), "--k", "5", "--out", str(Path(d) / "t.json"),
                            "--signals-enabled", "agree,bogus"])
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
