"""
Idea 117: the gate, the config, the grid geometry, the query paths, the loss and the stage list. Pure tests only: no binary
is run, no torch is imported, the flow module is read as text and the pinned files are hashed.
Run: python -m unittest discover playground/117_proximity_query_radius/tests
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import proximity_query_radius_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_proximity_query_radius.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x117_proximity_query_radius.cpp"
CFG = json.loads((IDEA / "configs" / "proximity_query_radius.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_declared_by_the_owner_in_round_51(self):
        self.assertTrue(Q.DECLARED.startswith("DECLARED 2026-11-13 by the owner (round 51, item 1)"))
        self.assertNotIn("PROPOSED", Q.DECLARED)
        self.assertNotIn("PROPOSED", Q.GATE)

    def test_correctness_reported_only(self):
        self.assertIn("are reported only", Q.GATE)


class TestGrid(unittest.TestCase):
    def test_dims_and_centres_flat_order(self):
        self.assertEqual(Q.grid_dims([0, 0, 0], [1, 1, 1], 0.5), (3, 3, 3))
        centres = Q.cell_centres([0, 0, 0], 0.5, (3, 3, 3))
        self.assertEqual(centres.shape, (27, 3))
        np.testing.assert_allclose(centres[0], [0.25, 0.25, 0.25])
        np.testing.assert_allclose(centres[1], [0.25, 0.25, 0.75])  # z is the fastest index
        np.testing.assert_allclose(centres[9], [0.75, 0.25, 0.25])  # (ix * ny + iy) * nz + iz with ix = 1

    def test_cell_counts_clip_to_the_grid(self):
        counts = Q.cell_counts([[0.1, 0.1, 0.1], [0.9, 0.9, 0.9], [5.0, 0.0, 0.0]], [0, 0, 0], 0.5, (2, 2, 2))
        self.assertEqual(counts.sum(), 3)
        self.assertEqual(counts[0], 1)
        self.assertEqual(counts[-1], 1)
        self.assertEqual(counts[4], 1)  # the far point is clipped into the cell at x = 1, y = 0, z = 0

    def test_local_counts_over_neighbourhood(self):
        counts = np.zeros((3, 3, 3))
        counts[1, 1, 1] = 1.0
        np.testing.assert_allclose(Q.local_counts(counts, (3, 3, 3)), np.ones(27))
        counts = np.zeros((4, 1, 1))
        counts[0, 0, 0] = 1.0
        np.testing.assert_allclose(Q.local_counts(counts, (4, 1, 1)), [1, 1, 0, 0])

    def test_box_distance(self):
        d = Q.box_distance(np.array([[2.0, 0.5, 0.5], [0.5, 0.5, 0.5]]), [0, 0, 0], [1, 1, 1])
        np.testing.assert_allclose(d, [1.0, 0.0])

    def test_cell_features_shape_and_bias(self):
        f = Q.cell_features(np.array([[0.5, 0.5, 0.5]]), [0, 0, 0], [1, 1, 1], [3.0])
        self.assertEqual(f.shape, (1, 5))
        np.testing.assert_allclose(f[0], [0.5, 0.5, 0.5, np.log1p(3.0), 1.0])


class TestRadiusAndLoss(unittest.TestCase):
    def test_radius_is_clipped_fraction(self):
        np.testing.assert_allclose(Q.radius_from_fraction([-0.5, 0.5, 2.0], 0.2), [0.0, 0.1, 0.2])

    def test_pinball_at_99_percent(self):
        tau = 0.99
        np.testing.assert_allclose(Q.pinball([1.0], [0.5], tau), [0.495])
        np.testing.assert_allclose(Q.pinball([0.0], [0.5], tau), [0.005])


class TestQueryPaths(unittest.TestCase):
    def test_deterministic_and_inside_the_box(self):
        a = Q.split_query_paths("test", 20261117, [0, 0, 0], [1, 2, 3], 5, 20, 0.01)
        b = Q.split_query_paths("test", 20261117, [0, 0, 0], [1, 2, 3], 5, 20, 0.01)
        np.testing.assert_array_equal(a, b)
        self.assertEqual(a.shape, (5, 20, 3))
        self.assertTrue(np.all(a >= 0) and np.all(a[..., 0] <= 1) and np.all(a[..., 2] <= 3))

    def test_splits_do_not_share_a_stream(self):
        a = Q.split_query_paths("train", 20261117, [0, 0, 0], [1, 1, 1], 4, 10, 0.01)
        b = Q.split_query_paths("test", 20261117, [0, 0, 0], [1, 1, 1], 4, 10, 0.01)
        self.assertFalse(np.allclose(a, b))

    def test_unknown_split_refused(self):
        with self.assertRaises(ValueError):
            Q.split_query_paths("val", 1, [0, 0, 0], [1, 1, 1], 1, 1, 0.01)

    def test_steps_have_the_given_length_before_clipping(self):
        walk = Q.split_query_paths("test", 7, [-10, -10, -10], [10, 10, 10], 2, 30, 0.05)
        steps = np.linalg.norm(np.diff(walk, axis=1), axis=2)
        self.assertTrue(np.all(steps <= 0.05 + 1e-9))


class TestTables(unittest.TestCase):
    def test_path_values_one_per_path(self):
        rows = [{"path": "0", "arm": "a", "x": "1.5"}, {"path": "1", "arm": "a", "x": "2.5"}]
        np.testing.assert_allclose(Q.path_values(rows, "a", "x", 2), [1.5, 2.5])

    def test_path_values_refuses_missing_and_repeated(self):
        with self.assertRaises(ValueError):
            Q.path_values([{"path": "0", "arm": "a", "x": "1"}], "a", "x", 2)
        with self.assertRaises(ValueError):
            Q.path_values([{"path": "0", "arm": "a", "x": "1"}, {"path": "0", "arm": "a", "x": "1"}], "a", "x", 1)

    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 7]), ["baseline", "baseline_b", "learned_seed1337", "learned_seed7",
                                                  "ablation_constant", "ablation_distance", "ablation_quantile"])

    def test_constant_ablation_is_the_quantile(self):
        need = np.linspace(0.0, 1.0, 101)
        self.assertAlmostEqual(Q.constant_fraction(need, 0.01), 0.99, places=9)
        with self.assertRaises(ValueError):
            Q.constant_fraction([], 0.01)

    def test_distance_rule_reaches_r_within_r_plus_a_cell(self):
        # 6 cells in a row, cell 0.5, radius 1: a gap g reaches R when g * 0.5 <= R + 0.5, i.e. gaps 0 to 3
        frac = Q.distance_rule_fraction([1, 0, 0, 0, 0, 0], (6, 1, 1), 0.5, 1.0)
        np.testing.assert_allclose(frac, [1.0, 1.0, 1.0, 1.0, 0.0, 0.0])

    def test_distance_rule_on_a_grid_is_flat_order(self):
        counts = np.zeros((3, 3, 3))
        counts[1, 1, 1] = 4
        frac = Q.distance_rule_fraction(counts.ravel(), (3, 3, 3), 0.5, 1.0)
        self.assertEqual(frac.shape, (27,))
        self.assertEqual(frac[13], 1.0)  # the occupied centre cell (flat index 13) reaches R
        self.assertEqual(frac[0], 1.0)   # a corner is one cell away (gap 1): reaches R too

    def test_guard_names_each_degenerate_output(self):
        ok = np.array([0.2, 0.5, 0.9])
        flat = np.array([0.3, 0.3, 0.3])
        cells_a = np.array([10.0, 12.0, 9.0])
        cells_b = np.array([11.0, 12.0, 9.0])
        q = np.array([200.0, 200.0, 200.0])
        self.assertEqual(Q.network_guard(ok, ok * 0.5, ok * 2 - 0.1, cells_a, cells_b, q), [])
        self.assertIn("the same on every view", Q.network_guard(flat, flat, flat, cells_a, cells_b, q))
        full = np.ones(3)
        self.assertIn("keeps everything", Q.network_guard(full, full, full, cells_a, cells_b, q))
        zero = np.zeros(3)
        self.assertIn("drops everything", Q.network_guard(zero, zero, zero, cells_a, cells_b, q))
        # a float32 sigmoid collapsed to about 1e-5 of the radius is still dropping everything
        tiny = np.full(3, 1e-5)
        self.assertIn("drops everything", Q.network_guard(tiny * 1.0001, tiny, tiny * 1.0002, cells_a, cells_b, q))
        self.assertIn("changes nothing beyond the baseline",
                      Q.network_guard(ok, ok * 0.5, ok, cells_a, cells_a, q))
        one_cell = np.array([200.0, 200.0, 200.0])
        self.assertIn("scans one cell per query", Q.network_guard(ok, ok * 0.5, ok, one_cell, cells_b, q))


class TestQuantileArm(unittest.TestCase):
    def test_quantile_fit_per_cell_at_the_network_target(self):
        # cell 0 has needs 0.1, 0.2, 0.3, 0.9; cell 1 has 0.5, 0.5; cell 2 has no train label and takes the fallback.
        # budget 0.25 -> tau 0.75: np.quantile of cell 0 is 0.3 + 0.25 * (0.9 - 0.3) = 0.45.
        table = Q.quantile_fraction([0, 0, 0, 0, 1, 1], [0.1, 0.2, 0.3, 0.9, 0.5, 0.5], 3, 0.25, 0.07)
        np.testing.assert_allclose(table, [0.45, 0.5, 0.07])
        # the target covers 3 of the 4 train needs of cell 0 (the 1 - budget share, as the network's table)
        needs0 = np.array([0.1, 0.2, 0.3, 0.9])
        self.assertAlmostEqual(float(np.mean(needs0 <= table[0] + 1e-12)), 0.75)

    def test_quantile_fit_is_flat_order_and_refuses_bad_input(self):
        table = Q.quantile_fraction([2, 2], [0.4, 0.8], 4, 0.5, 0.0)
        self.assertEqual(table.shape, (4,))
        self.assertAlmostEqual(table[2], 0.6)  # the median of 0.4 and 0.8
        self.assertEqual(table[0], 0.0)
        with self.assertRaises(ValueError):
            Q.quantile_fraction([], [], 3, 0.25, 0.0)
        with self.assertRaises(ValueError):
            Q.quantile_fraction([3], [0.5], 3, 0.25, 0.0)  # outside the grid
        with self.assertRaises(ValueError):
            Q.quantile_fraction([0, 1], [0.5], 3, 0.25, 0.0)  # cells and needs differ

    def test_quantile_fit_uses_only_the_labels_given(self):
        # the table is a function of the train labels alone: the same train labels give the same table, whatever else exists
        a = Q.quantile_fraction([0, 1, 1], [0.2, 0.6, 0.8], 2, 0.1, 0.0)
        b = Q.quantile_fraction(np.array([0, 1, 1]), np.array([0.2, 0.6, 0.8]), 2, 0.1, 0.0)
        np.testing.assert_array_equal(a, b)

    def test_unearned_rule(self):
        # an ablation at least as fast (median no larger) and finding at least as much as the arm's worst seed: unearned
        self.assertTrue(Q.unearned(0.9, 0.8, 0.99, 0.98))
        self.assertTrue(Q.unearned(0.9, 0.9, 0.98, 0.98))  # ties count as matching
        self.assertFalse(Q.unearned(0.9, 0.95, 0.99, 0.98))  # slower: earned
        self.assertFalse(Q.unearned(0.9, 0.8, 0.97, 0.98))  # finds less: earned

    def test_quantile_is_an_ablation_arm_in_the_flow(self):
        self.assertIn("ablation_quantile", Q.ABLATIONS)
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"ablation_quantile": "quantile"', flow)  # the arm list the timing stage reads
        self.assertIn('"quantile": Q.quantile_fraction(cells, need,', flow)  # written by the train stage
        self.assertIn('ABLATION_TABLE.values()', flow)
        self.assertIn('Q.unearned(', flow)  # the unearned rule of the summary
        self.assertIn('for a in Q.ABLATIONS', flow)  # applied to every ablation, the quantile arm included

    def test_quantile_fit_is_train_only_in_the_flow(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        # the labels are the tool's labels on the TRAIN paths only
        self.assertIn('ctx.out["queries"][mesh]["train"]', flow)
        # the train stage reads the labels table for both the network and the quantile table
        self.assertIn('Q.read_table(ctx.root / ctx.out["labels"][mesh])', flow)
        self.assertIn('cells = np.asarray([int(r["cell"]) for r in rows], np.int64)', flow)


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_or_current(self):
        pins = {v["obj"]: v["sha256"] for v in CFG["meshes"].values()}
        for rel, want in pins.items():
            with self.subTest(rel=rel):
                path = REPO / rel
                if want:
                    self.assertEqual(_sha(path), want)

    def test_nine_merged_meshes_in_three_tiers(self):
        tiers = [v["tier"] for k, v in CFG["meshes"].items() if v["tier"] != CFG["quick_tier"]]
        self.assertEqual(len(tiers), 9)
        self.assertEqual(sorted(set(tiers)), sorted(CFG["tiers"]))

    def test_recipe(self):
        self.assertEqual((CFG["paths"], CFG["steps"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]),
                         (64, 200, 5, 20, 20261117))
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])


class TestFlowText(unittest.TestCase):
    def test_stage_list_in_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        names = ["source", "tool", "queries", "labels", "train", "timing", "score", "summary"]
        positions = [text.index(f'Stage("{n}"') for n in names]
        self.assertEqual(positions, sorted(positions))

    def test_tool_name_and_flags_match_the_source(self):
        src = TOOL_SRC.read_text(encoding="utf-8")
        for flag in ("--self-check", "--mode", "--radius-frac", "--cell-frac", "--arm", "--order-seed", "--warmup"):
            self.assertIn(flag, src)
        self.assertIn("path,step,cell,need_frac", src)
        self.assertIn("path,arm,queries,cells_scanned,objects_tested,found,oracle_found,ns_median,ns_min,reach_mean_frac,",
                      src)
        self.assertIn("reach_min_frac,reach_max_frac,oracle_empty", src)
        self.assertIn("prevLast", src)  # the order rule across rounds (idea 80)

    def test_flow_reads_the_tool_columns_it_is_given(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        for column in ("ns_median", "cells_scanned", "found", "oracle_found", "oracle_empty", "queries"):
            self.assertIn(f'"{column}"', flow)
        self.assertIn('f"reach_{c}_frac"', flow)  # the three per-view reach columns

    def test_no_dead_gate_wording_left(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("PROPOSED", flow)
        self.assertIn("BLOCKED: degenerate", flow)
        self.assertNotIn("PASS not earned", flow)  # misses are holes: reported only, never a stop
        self.assertNotIn("miss_floor", flow)
        self.assertNotIn("floor_fail", flow)


if __name__ == "__main__":
    unittest.main()
