"""Idea 210: the native table lookup gives the same picks as idea 76's fit_predict, and its file reader is strict."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
for p in (SCRIPTS, IDEA.parent / "76_fair_knn_lookup" / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import knn_core as KNN  # noqa: E402  (idea 76, read only)
import native_lookup as NL  # noqa: E402

EXE = REPO / "build-variants" / "x210" / "bin" / "nosp_x210_lookup.exe"


def grid_data(rows: int = 90, planes: int = 7):
    """A deterministic small table: directions on a spiral, three shells, costs from a fixed formula, some rejected."""
    i = np.arange(rows, dtype=np.float64)
    theta, phi = 0.37 * i, 0.11 * i + 0.3
    direction = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1) * (1.0 + 0.01 * i[:, None])
    shell = (np.arange(rows) % 3).astype(np.int64)
    log_radius = 0.5 * shell + 0.001 * i
    sah = 100.0 + 3.0 * np.sin(i)
    c = np.arange(planes, dtype=np.float64)
    cost = sah[:, None] * (1.0 + 0.2 * np.sin(0.7 * i[:, None] + 1.3 * c[None, :]))
    cost[(np.arange(rows)[:, None] + np.arange(planes)[None, :]) % 5 == 0] = np.inf
    cost[:, planes - 1] = np.inf  # a plane with no evidence at all
    data = SimpleNamespace(key_direction=direction, key_log_radius=log_radius, shell_id=shell, sah=sah)
    return data, cost


class NativeLookup(unittest.TestCase):
    def test_table_constants_match_the_formula(self):
        data, cost = grid_data()
        fit = np.arange(0, 60)
        a = NL.table_arrays(data, fit, np.arange(60, 90), cost, 3, 0.5, 0.25)
        finite = np.isfinite(cost[fit])
        self.assertEqual(a["finite"].sum(), finite.sum())
        self.assertTrue(np.isinf(a["const"][-1]))
        c0 = cost[fit][:, 1]
        ok = np.isfinite(c0)
        self.assertAlmostEqual(a["const"][1], c0[ok].sum() / data.sah[fit][ok].sum(), places=12)
        self.assertTrue(np.allclose(np.linalg.norm(a["fd"], axis=1), 1.0))

    def test_parse_result_needs_every_line(self):
        with self.assertRaises(ValueError):
            NL.parse_result("picks 1 2 3\nmedian_ns_per_view 5.0\n")
        r = NL.parse_result("picks 1 2 3\nmedian_ns_per_view 5.0\nmin_ns_per_view 4.0\nrepeats 3\nsink 9\n")
        self.assertEqual(list(r["picks"]), [1, 2, 3])
        self.assertEqual(r["median_ns_per_view"], 5.0)

    def test_bad_settings_are_refused(self):
        data, cost = grid_data()
        with self.assertRaises(ValueError):
            NL.table_arrays(data, np.arange(10), np.arange(10, 20), cost, 0, 1.0, 0.0)
        with self.assertRaises(ValueError):
            NL.table_arrays(data, np.arange(10), np.arange(10, 20), cost, 1, "other", 0.0)

    @unittest.skipUnless(EXE.is_file(), "the lookup tool is not built (cpp\\build_tool.bat)")
    def test_native_picks_equal_idea_76(self):
        data, cost = grid_data()
        fit, query = np.arange(0, 60), np.arange(60, 90)
        with tempfile.TemporaryDirectory() as tmp:
            for k in (1, 3, 5, 200):
                for beta in (0.0, 0.5, 2.0, "same_shell"):
                    for lam in (0.0, 0.25):
                        want = np.asarray(KNN.fit_predict(data, fit, query, cost, k, beta, lam), np.int64)
                        table = Path(tmp) / "t.bin"
                        NL.write_table(table, NL.table_arrays(data, fit, query, cost, k, beta, lam), 3)
                        got = NL.run_tool(EXE, table, Path(tmp) / "o.txt", 60.0)
                        self.assertTrue(np.array_equal(got["picks"], want), f"k={k} beta={beta} lam={lam}")
                        self.assertGreater(got["median_ns_per_view"], 0.0)


if __name__ == "__main__":
    unittest.main()
