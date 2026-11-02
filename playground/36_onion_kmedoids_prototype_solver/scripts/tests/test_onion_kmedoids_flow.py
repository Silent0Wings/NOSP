"""
Unit tests for playground idea 36's flow logic: the calibration-fold cluster-count choice, the
path criterion, the declared gate, and split parity with idea 32. No C++ binary, no subprocess.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True  # Importing idea 32's flow must leave its folder untouched.

SCRIPTS = Path(__file__).resolve().parents[1]
IDEA32_FLOW = SCRIPTS.parents[1] / "32_onion_knn_prototype_solver" / "scripts" / "run_flow.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


flow = _load("idea36_run_flow", SCRIPTS / "run_flow.py")
idea32 = _load("idea32_run_flow", IDEA32_FLOW)


def _row(clusters, prototypes, feasible=True, hit=0.5):
    return {"clusters": clusters, "n_prototypes": prototypes, "feasible": feasible, "calib_hit_rate": hit}


class SelectClusterCount(unittest.TestCase):
    def test_highest_feasible_hit_rate_wins(self):
        rows = [_row(8, 10, hit=0.4), _row(16, 20, hit=0.6), _row(32, 40, hit=0.5)]
        self.assertEqual(flow.select_cluster_count(rows)["clusters"], 16)

    def test_infeasible_rows_are_ignored_even_with_a_higher_hit_rate(self):
        rows = [_row(8, 10, hit=0.4), _row(16, 20, feasible=False, hit=0.9)]
        self.assertEqual(flow.select_cluster_count(rows)["clusters"], 8)

    def test_tie_takes_fewer_prototypes_then_smaller_k(self):
        self.assertEqual(flow.select_cluster_count([_row(8, 30), _row(16, 20)])["clusters"], 16)
        self.assertEqual(flow.select_cluster_count([_row(16, 20), _row(8, 20)])["clusters"], 8)

    def test_nothing_feasible_takes_the_smallest_k(self):
        rows = [_row(16, 20, feasible=False, hit=0.0), _row(8, 10, feasible=False, hit=0.0)]
        chosen = flow.select_cluster_count(rows)
        self.assertEqual(chosen["clusters"], 8)
        self.assertFalse(chosen["feasible"])

    def test_no_rows_is_an_error(self):
        with self.assertRaises(flow.fc.StepFailed):
            flow.select_cluster_count([])


def _path(path, arm, skip, pct):
    return {"path": path, "arm": arm, "skip_rate": skip, "pct_frames_pass": pct}


class PathGate(unittest.TestCase):
    def test_gain_is_the_minimum_over_paths(self):
        rows = [_path("a", "knn_proto", 0.8, 99), _path("a", "radius_map", 0.5, 98),
                _path("b", "knn_proto", 0.6, 99), _path("b", "radius_map", 0.5, 98)]
        gain, ok = flow.path_gate(rows)
        self.assertAlmostEqual(gain, 10.0)
        self.assertTrue(ok)

    def test_one_worse_path_fails_the_pass_rate(self):
        rows = [_path("a", "knn_proto", 0.8, 99), _path("a", "radius_map", 0.5, 98),
                _path("b", "knn_proto", 0.8, 90), _path("b", "radius_map", 0.5, 98)]
        self.assertFalse(flow.path_gate(rows)[1])

    def test_missing_baseline_row_is_an_error(self):
        with self.assertRaises(flow.fc.StepFailed):
            flow.path_gate([_path("a", "knn_proto", 0.8, 99)])

    def test_no_rows_measures_nothing(self):
        self.assertEqual(flow.path_gate([]), (None, False))


class Gate(unittest.TestCase):
    def test_gate_is_idea_32s_without_the_lossless_criterion(self):
        ours = {(c.metric, c.op, c.threshold) for c in flow.GATE_SPEC.criteria}
        theirs = {(c.metric, c.op, c.threshold) for c in idea32.GATE_SPEC.criteria}
        self.assertEqual(theirs - ours, {("invariant_ok", ">=", 1.0)})
        self.assertEqual(ours - theirs, set())
        self.assertEqual(flow.GATE_SPEC.min_units, idea32.GATE_SPEC.min_units)
        self.assertEqual(flow.GATE_SPEC.quantifier, idea32.GATE_SPEC.quantifier)


class SplitParity(unittest.TestCase):
    def test_interleaved_matches_idea_32(self):
        for seed in (1337, 2027, 4242):
            np.testing.assert_array_equal(flow.split_interleaved(1000, seed), idea32.split_interleaved(1000, seed))

    def test_cap_holdout_matches_idea_32(self):
        i = np.arange(1000, dtype=np.float64)
        positions = np.stack([np.sin(i), np.cos(0.7 * i), np.sin(1.3 * i)], axis=1)
        center = np.array([0.1, -0.2, 0.3])
        for seed in (1337, 2027, 4242):
            np.testing.assert_array_equal(flow.split_cap_holdout(positions, center, seed),
                                          idea32.split_cap_holdout(positions, center, seed))


if __name__ == "__main__":
    unittest.main()
