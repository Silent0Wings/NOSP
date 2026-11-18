"""
Idea 126 (free-view predictive cell masks): pure unit tests of the core (the gate, the poses and paths, the buckets and their
ranges, the nearest bucket, the motion extrapolation and tolerance, the tau rule with its floor, the guard, the unearned rule,
the frame cost, the estimate, the CSV readers and the header and frame checks), and text checks of the flow, the config, the
rule-9 lint and the C++ tool's columns (only if the C++ source exists). No built tool, no network. TestTrainOnGpu fits a tiny
network (64 poses, 12 cells): it needs torch, and its GPU tests need CUDA (skipped without); the other tests run anywhere.
Plan: .ignore/implementation/plan_free_view_predictive_masks.md.
"""
from __future__ import annotations

import ast
import csv
import json
import importlib.util
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_free_view_predictive_masks.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import free_view_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_files, decorative_check  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "free_view.json").read_text(encoding="utf-8"))
RUN_FLOW = IDEA / "scripts" / "run_flow.py"


def _frame_row(frame: int, path: int, arm: str, source: str, cpu: float = 10.0, gpu: float = 5.0, hit: int = 0) -> dict:
    return {"frame": frame, "path": path, "arm": arm, "source": source, "cells_drawn": 3, "triangles_drawn": 9, "ranges": 1,
            "pred_age": 0, "pred_hit": hit, "cpu_frame_ns": cpu, "gpu_ns_median": gpu, "gpu_ns_min": gpu * 0.9,
            "holes_cells": 0, "resident_bytes": 0}


SOURCE_OF = {"backface": "backface", "backface_b": "backface", "bucket_only": "bucket", "predictive": "exact",
             "constant": "constant", "oracle": "oracle"}


class TestGate(unittest.TestCase):
    def test_gate_is_in_the_plan_verbatim_except_the_declared_aa_limit(self):
        # owner_decisions item 40 (2026-11-15) loosened the A/A half-width limit from 0.5 % to 1 % for idea 126 only; the
        # plan keeps the original 0.5 %, so the plan's sentence is compared with that one change undone.
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        plan_gate = Q.GATE.replace("of at most 1 %", "of at most 0.5 %")
        self.assertIn(plan_gate, PLAN.read_text(encoding="utf-8"))
        self.assertEqual(Q.GATE.count("of at most 1 %"), 1)

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_shape(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "tier")
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("median_ratio_vs_backface", "<", 1.0), ("ci_upper_vs_backface", "<", 1.0)])

    def test_gate_is_declared_by_the_owner(self):
        self.assertEqual(Q.DECLARED, "declared 2026-11-15, owner_decisions item 40")
        self.assertNotIn("PROPOSED", Q.DECLARED)

    def test_gate_numbers(self):
        for text in ("10000 resamples, seed 20261109", "of at most 1 %", "0.25 %", "the network decides nothing", "unearned",
                     "RTX 3080", "bucket-only arm or the constant mask"):
            self.assertIn(text, Q.GATE)
        self.assertEqual(Q.TAU_FLOOR, 1e-4)
        self.assertEqual(Q.HOLE_BUDGET, 1e-3)
        self.assertEqual(Q.BUDGET_HOURS, 6.0)


class TestPoses(unittest.TestCase):
    RIG = [0.0, 0.0, 0.0]
    DISTS = [2.0, 4.0, 8.0]

    def test_shapes_and_determinism(self):
        a_train, a_cal = Q.split_free_poses(self.RIG, self.DISTS, -0.5, 7, 50, 10)
        b_train, b_cal = Q.split_free_poses(self.RIG, self.DISTS, -0.5, 7, 50, 10)
        self.assertEqual(a_train.shape, (50, 6))
        self.assertEqual(a_cal.shape, (10, 6))
        self.assertTrue(np.array_equal(a_train, b_train) and np.array_equal(a_cal, b_cal))

    def test_positions_on_the_shells_and_above_the_cap(self):
        train, cal = Q.split_free_poses(self.RIG, self.DISTS, -0.5, 3, 200, 50)
        for block in (train, cal):
            dist = np.linalg.norm(block[:, :3], axis=1)
            self.assertTrue((dist >= 2.0 - 1e-9).all() and (dist <= 8.0 + 1e-9).all())
            self.assertTrue((block[:, 1] / dist >= -0.5 - 1e-9).all())

    def test_view_within_45_degrees_of_the_centre_and_unit(self):
        train, _ = Q.split_free_poses(self.RIG, self.DISTS, -0.5, 11, 200, 10)
        for row in train:
            to_centre = -row[:3]
            self.assertLessEqual(Q.angle_deg(row[3:], to_centre), 45.0 + 1e-6)
            self.assertAlmostEqual(float(np.linalg.norm(row[3:])), 1.0, places=9)

    def test_bad_inputs_raise(self):
        with self.assertRaises(ValueError):
            Q.split_free_poses(self.RIG, [], -0.5, 1, 5, 5)
        with self.assertRaises(ValueError):
            Q.split_free_poses(self.RIG, self.DISTS, 1.0, 1, 5, 5)


class TestPaths(unittest.TestCase):
    def test_shape_and_ids(self):
        rows = Q.split_free_paths([0, 0, 0], [2.0, 6.0], -0.5, 5, paths=3, frames=20)
        self.assertEqual(rows.shape, (60, 8))
        self.assertTrue(np.array_equal(rows[:, 0], np.tile(np.arange(20), 3)))
        self.assertTrue(np.array_equal(rows[:, 1], np.repeat(np.arange(3), 20)))
        self.assertTrue(np.isfinite(rows).all())
        self.assertTrue(np.allclose(np.linalg.norm(rows[:, 5:8], axis=1), 1.0))

    def test_orbit_step_is_exact_when_the_cap_does_not_bind(self):
        rows = Q.split_free_paths([0, 0, 0], [3.0, 3.0], -0.999, 9, orbit_step_rad=0.03, paths=1, frames=200)
        pos = rows[:, 2:5]
        angles = [math.radians(Q.angle_deg(pos[i], pos[i + 1])) for i in range(199)]
        exact = np.mean([abs(a - 0.03) < 1e-6 for a in angles])
        self.assertGreater(exact, 0.95)

    def test_same_seed_same_paths(self):
        a = Q.split_free_paths([0, 0, 0], [2.0, 6.0], -0.5, 5, paths=2, frames=10)
        b = Q.split_free_paths([0, 0, 0], [2.0, 6.0], -0.5, 5, paths=2, frames=10)
        self.assertTrue(np.array_equal(a, b))


class TestBuckets(unittest.TestCase):
    def test_train_buckets_shapes_range_and_determinism(self):
        rng = np.random.default_rng(0)
        pos = rng.normal(size=(40, 3))
        d = rng.normal(size=(40, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        feats = np.hstack([pos, d])
        a, ca = Q.train_buckets(feats, 5, 1)
        b, cb = Q.train_buckets(feats, 5, 1)
        self.assertEqual(a.shape, (40,))
        self.assertTrue(((a >= 0) & (a < 5)).all())
        self.assertEqual(ca.shape, (5, 6))
        self.assertTrue(np.array_equal(a, b) and np.array_equal(ca, cb))

    def test_k_out_of_range_raises(self):
        feats = np.zeros((4, 6))
        feats[:, 3] = 1.0
        with self.assertRaises(ValueError):
            Q.train_buckets(feats, 5, 1)

    def test_bucket_masks_union_and_non_removable_always_drawn(self):
        vis = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 0], [0, 0, 0]], bool)
        masks = Q.bucket_masks(vis, [0, 0, 1, 1], 2, [True, True, False])
        self.assertTrue(np.array_equal(masks[0], [1, 1, 1]))
        self.assertTrue(np.array_equal(masks[1], [0, 0, 1]))

    def test_empty_bucket_keeps_only_non_removable(self):
        vis = np.array([[1, 1, 0], [0, 1, 1], [1, 0, 0], [0, 0, 1]], bool)
        masks = Q.bucket_masks(vis, [0, 0, 1, 1], 3, [True, True, False])
        self.assertTrue(np.array_equal(masks[2], [0, 0, 1]))

    def test_nearest_bucket_by_position_and_by_direction(self):
        centres = np.array([[0, 0, 0, 0, 0, 1], [5, 0, 0, 0, 0, 1]], float)
        self.assertEqual(Q.nearest_bucket(centres, [0.1, 0, 0, 0, 0, 1]), 0)
        self.assertEqual(Q.nearest_bucket(centres, [4.9, 0, 0, 0, 0, 1]), 1)
        dirs = np.array([[0, 0, 0, 1, 0, 0], [0, 0, 0, 0, 1, 0]], float)
        self.assertEqual(Q.nearest_bucket(dirs, [0, 0, 0, 0, 1, 0]), 1)


class TestRanges(unittest.TestCase):
    LEFT = [1, 3, -1, -1, -1]
    RIGHT = [2, 4, -1, -1, -1]
    GROUP = [-1, -1, 2, 0, 1]

    def test_leaf_order_is_depth_first(self):
        self.assertEqual(Q.leaf_order(self.LEFT, self.RIGHT, self.GROUP).tolist(), [0, 1, 2])

    def test_ranges_in_tree_order(self):
        order = Q.leaf_order(self.LEFT, self.RIGHT, self.GROUP)
        self.assertEqual(Q.ranges_in_order([1, 0, 1], order), [(0, 1), (2, 1)])
        self.assertEqual(Q.ranges_in_order([1, 1, 0], order), [(0, 2)])
        self.assertEqual(Q.ranges_in_order([0, 0, 0], order), [])

    def test_bucket_range_bytes_round_trip(self):
        order = Q.leaf_order(self.LEFT, self.RIGHT, self.GROUP)
        masks = np.array([[1, 1, 0], [0, 0, 0], [0, 1, 1]], np.uint8)
        data = Q.bucket_range_bytes(masks, order)
        self.assertEqual(Q.read_bucket_ranges(data, 3), [[(0, 2)], [], [(1, 3)]])
        self.assertEqual(int(np.frombuffer(data[:4], "<u4")[0]), 3)
        with self.assertRaises(ValueError):
            Q.read_bucket_ranges(data[4:], 3)

    def test_leaf_order_rejects_a_bad_tree(self):
        with self.assertRaises(ValueError):                 # two leaves both claim group 0
            Q.leaf_order([1, -1, -1], [2, -1, -1], [-1, 0, 0])


class TestMotion(unittest.TestCase):
    def test_linear_motion_is_extrapolated_exactly(self):
        pos = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], float)
        dirs = np.array([[0, 0, 1]] * 3, float)
        p, d = Q.extrapolate_pose(pos, dirs, 4)
        self.assertTrue(np.allclose(p, [6, 0, 0]))
        self.assertTrue(np.allclose(d, [0, 0, 1]))

    def test_turning_view_moves_forward_and_stays_unit(self):
        a = 0.01
        dirs = np.array([[1.0, 0.0, 0.0], [math.cos(a), math.sin(a), 0.0], [math.cos(2 * a), math.sin(2 * a), 0.0]])
        _, d = Q.extrapolate_pose(np.zeros((3, 3)), dirs, 4)
        self.assertAlmostEqual(float(np.linalg.norm(d)), 1.0, places=9)
        turn = Q.angle_deg(d, dirs[2])          # degrees: the view keeps turning, by a few degrees at most
        self.assertGreater(turn, 0.0)
        self.assertLess(turn, 10.0)

    def test_tolerance_rule_boundaries(self):
        self.assertTrue(Q.within_tolerance([0.09, 0, 0], [0, 0, 1], [0, 0, 0], [0, 0, 1], 2.0, 0.05, 3.0))
        self.assertFalse(Q.within_tolerance([0.11, 0, 0], [0, 0, 1], [0, 0, 0], [0, 0, 1], 2.0, 0.05, 3.0))
        self.assertTrue(Q.within_tolerance([0, 0, 0], [0, math.sin(math.radians(2.0)), math.cos(math.radians(2.0))],
                                           [0, 0, 0], [0, 0, 1], 2.0, 0.05, 3.0))
        self.assertFalse(Q.within_tolerance([0, 0, 0], [0, math.sin(math.radians(4.0)), math.cos(math.radians(4.0))],
                                            [0, 0, 0], [0, 0, 1], 2.0, 0.05, 3.0))


class TestTau(unittest.TestCase):
    def test_largest_tau_within_budget(self):
        keep = np.array([[0.9, 0.5, 0.1]])
        vis = np.array([[True, True, True]])
        rem = np.array([True, True, True])
        out = Q.choose_tau(keep, vis, rem, budget=0.0, floor=1e-4)
        self.assertAlmostEqual(out["tau"], 0.1)
        self.assertEqual(out["hole_share"], 0.0)
        self.assertTrue(out["budget_met"])

    def test_floor_when_the_budget_cannot_be_met(self):
        keep = np.zeros((2, 3))
        vis = np.ones((2, 3), bool)
        rem = np.array([True, True, True])
        out = Q.choose_tau(keep, vis, rem, budget=0.1, floor=1e-4)
        self.assertEqual(out["tau"], 1e-4)
        self.assertFalse(out["budget_met"])
        self.assertAlmostEqual(out["hole_share"], 1.0)

    def test_tau_never_below_the_floor(self):
        keep = np.array([[0.00001, 0.00002]])
        vis = np.array([[True, True]])
        out = Q.choose_tau(keep, vis, np.array([True, True]), budget=0.0, floor=1e-4)
        self.assertGreaterEqual(out["tau"], 1e-4)

    def test_non_removable_cells_are_always_drawn(self):
        out = Q.choose_tau(np.array([[0.2]]), np.array([[True]]), np.array([False]), budget=0.0)
        self.assertAlmostEqual(out["tau"], 0.2)
        self.assertEqual(out["hole_share"], 0.0)


class TestGuard(unittest.TestCase):
    def test_collects_every_reason(self):
        masks = np.ones((3, 4), bool)
        reasons = Q.network_problems(masks, [True, True, False, False])
        self.assertEqual(len(reasons), 2)
        self.assertTrue(any("same mask" in r for r in reasons))
        self.assertTrue(any("every removable cell kept" in r for r in reasons))

    def test_a_deciding_network_passes(self):
        masks = np.array([[1, 0, 1, 0], [0, 1, 1, 0]], bool)
        self.assertEqual(Q.network_problems(masks, [True, True, False, False]), [])

    def test_all_removable_dropped(self):
        masks = np.array([[0, 0, 1, 1], [0, 0, 0, 1]], bool)
        reasons = Q.network_problems(masks, [True, True, False, False])
        self.assertEqual(len(reasons), 1)
        self.assertIn("dropped", reasons[0])

    def test_no_removable_cell(self):
        masks = np.array([[1, 0], [0, 1]], bool)
        self.assertTrue(any("no removable" in r for r in Q.network_problems(masks, [False, False])))


class TestCostsAndUnearned(unittest.TestCase):
    def test_frame_cost_is_the_max(self):
        self.assertTrue(np.allclose(Q.frame_cost([1.0, 5.0], [3.0, 2.0]), [3.0, 5.0]))
        with self.assertRaises(ValueError):
            Q.frame_cost([-1.0], [1.0])

    def test_frame_sums_order_and_shared_ids(self):
        out = Q.frame_sums([1.0, 2.0, 3.0, 4.0], [1, 0, 1, 0], [0, 1])
        self.assertTrue(np.allclose(out, [6.0, 4.0]))
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [0], [0, 1])

    def test_unearned_rule(self):
        self.assertEqual(Q.unearned_reason(0.8, 0.9, 0.95), "")
        self.assertNotEqual(Q.unearned_reason(0.8, 0.79, 0.95), "")
        self.assertNotEqual(Q.unearned_reason(0.8, 0.9, 0.8), "")


class TestEstimate(unittest.TestCase):
    def test_estimate_is_linear_in_units(self):
        self.assertAlmostEqual(Q.estimate_hours(3600.0, 100, 200), 2.0)

    def test_budget_problem_names_the_estimate(self):
        self.assertTrue(Q.budget_problem(7.0).startswith("BLOCKED"))
        self.assertIn("7.0 h", Q.budget_problem(7.0))
        self.assertEqual(Q.budget_problem(5.0), "")

    def test_timing_units(self):
        self.assertEqual(Q.timing_units(9, 9, 20, 8, 240), 9 * 9 * 20 * 8 * 240)


class TestFramesAndPhases(unittest.TestCase):
    ARMS = ["backface", "backface_b", "bucket_only", "predictive_seed1337", "constant", "oracle"]

    def _clean_rows(self):
        rows = []
        for f in range(2):
            for a in self.ARMS:
                fam = Q.arm_family(a)
                rows.append(_frame_row(f, 0, a, SOURCE_OF[fam], hit=1 if fam == "predictive" else 0))
        return rows

    def test_clean_rows_have_no_problem(self):
        self.assertEqual(Q.frame_problems(self._clean_rows(), 1, 2, self.ARMS), [])

    def test_all_problems_are_collected(self):
        rows = self._clean_rows()
        rows = rows[1:]                                    # one missing row
        rows[0] = dict(rows[0], source="oracle")           # a source the arm may not report
        problems = Q.frame_problems(rows, 1, 2, self.ARMS)
        self.assertGreaterEqual(len(problems), 2)
        self.assertTrue(any("missing" in p for p in problems))
        self.assertTrue(any("not allowed" in p for p in problems))

    def test_non_predictive_arm_with_a_prediction_is_a_problem(self):
        rows = self._clean_rows()
        rows[0] = dict(rows[0], pred_hit=1)
        self.assertTrue(any("prediction" in p for p in Q.frame_problems(rows, 1, 2, self.ARMS)))

    def test_read_frames_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_frames.csv"
            cols = ",".join(Q.FRAME_COLUMNS)
            path.write_text("# tool=x\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU\n" + cols + "\n"
                            "0,1,backface,backface,3,9,1,0,0,12.5,5.0,4.5,0,1024\n", encoding="utf-8")
            header, rows = Q.read_frames(path)
            self.assertEqual(header["tool"], "x")
            self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
            self.assertEqual(rows[0]["path"], 1)
            self.assertAlmostEqual(rows[0]["cpu_frame_ns"], 12.5)
            self.assertEqual(rows[0]["resident_bytes"], 1024)

    def test_read_frames_rejects_wrong_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("frame,path\n0,1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_frames(path)

    def test_read_phases_fixture_and_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_phases.csv"
            cols = ",".join(Q.PHASE_COLUMNS)
            vals = "m1,1337,predictive_seed1337,all,10,40,0,30,0,0,20,10,100,0,110,100,10,10,0,0"
            path.write_text("# tool=x\n" + cols + "\n" + vals + "\n", encoding="utf-8")
            _, rows = Q.read_phases(path)
            self.assertEqual(rows[0]["arm"], "predictive_seed1337")
            self.assertEqual(rows[0]["n_events"], 10)
            self.assertTrue(Q.phase_consistent(rows[0], 100.0))
            self.assertFalse(Q.phase_consistent(rows[0], 120.0))

    def test_phase_check_tolerance(self):
        row = {c: 0.0 for c in Q.PHASE_SUM_COLUMNS}
        row["lookup_ns"] = 100.0
        self.assertTrue(Q.phase_consistent(row, 104.0))
        self.assertFalse(Q.phase_consistent(row, 110.0))


class TestHeaders(unittest.TestCase):
    GOOD = {"tool": "nosp_x126_free_view", "mode": "time", "renderer": "NVIDIA GeForce RTX 3080 Laptop GPU",
            "power_start": "1", "power_end": "1", "order_seed": "20261126", "warmup": "5", "repeats": "20", "draws": "512",
            "horizon": "4", "tol_pos": "0.05", "tol_deg": "3", "triangles": "1000", "cells": "64", "seconds": "12.5"}

    def _problems(self, **changes):
        h = {**self.GOOD, **changes}
        return Q.header_problems(h, order_seed=20261126, warmup=5, repeats=20, draws=512, horizon=4, tol_pos=0.05,
                                 tol_deg=3.0)

    def test_good_header(self):
        self.assertEqual(self._problems(), [])

    def test_draws_and_battery_are_checked(self):
        self.assertTrue(any("draws" in p for p in self._problems(draws="256")))
        self.assertTrue(any("AC power" in p for p in self._problems(power_start="0")))

    def test_missing_keys_stop_the_check(self):
        out = Q.header_problems({"tool": "x"}, order_seed=1, warmup=1, repeats=1, draws=1, horizon=1, tol_pos=1, tol_deg=1)
        self.assertEqual(len(out), 1)
        self.assertIn("lacks", out[0])

    def test_renderer_and_cpu_checks(self):
        self.assertIsNone(Q.renderer_problem(self.GOOD, "RTX 3080"))
        self.assertIsNotNone(Q.renderer_problem({"renderer": "Intel UHD"}, "RTX 3080"))
        self.assertIsNotNone(Q.cpu_problem({}, "AMD Ryzen 9 5900HS"))
        self.assertIsNone(Q.cpu_problem({"cpu": "AMD Ryzen 9 5900HS 8-Core"}, "AMD Ryzen 9 5900HS"))

    def test_split_header_takes_renderer_whole(self):
        header, body = Q.split_header(["# renderer=NVIDIA GeForce RTX 3080 Laptop GPU", "# power_start=1 power_end=0", "a,b"])
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
        self.assertEqual(header["power_end"], "0")
        self.assertEqual(body, ["a,b"])


class TestCsvRoundTrips(unittest.TestCase):
    def test_poses_round_trip(self):
        poses = np.array([[0.0, 1.0, 2.0, 0.0, 1.0, 0.0], [3.0, 4.0, 5.0, 1.0, 0.0, 0.0]])
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_poses(Path(tmp) / "poses.csv", poses)
            self.assertTrue(np.allclose(Q.read_poses(path), poses))

    def test_paths_and_tree_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Q.write_paths(Path(tmp) / "paths.csv", np.zeros((2, 8)))
            with open(p, newline="", encoding="utf-8") as f:
                self.assertEqual(next(csv.reader(f)), ["frame", "path", "x", "y", "z", "dx", "dy", "dz"])
            t = Q.write_tree_csv(Path(tmp) / "tree.csv", [1, -1, -1], [2, -1, -1], [-1, 0, 1])
            with open(t, newline="", encoding="utf-8") as f:
                self.assertEqual(next(csv.reader(f)), ["left", "right", "group"])

    def test_labels_header_and_bits(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = Path(tmp) / "x_labels_header.txt"
            h.write_text("poses=2\ncells=3\nwidth=1024\nheight=1024\nrenderer=RTX\n", encoding="utf-8")
            hdr = Q.read_labels_header(h)
            self.assertEqual(hdr["poses"], "2")
            self.assertEqual(hdr["cells"], "3")
            bits = Path(tmp) / "x_labels.bin"
            bits.write_bytes(bytes([1, 0, 1, 0, 0, 1]))
            self.assertEqual(Q.read_bits(bits, 2, 3).tolist(), [[True, False, True], [False, False, True]])
            with self.assertRaises(ValueError):
                Q.read_bits(bits, 2, 4)

    def test_u32_and_float_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "order.bin"
            p.write_bytes(np.asarray([2, 0, 1], "<u4").tobytes())
            self.assertEqual(Q.read_u32(p, 3).tolist(), [2, 0, 1])
            with self.assertRaises(ValueError):
                Q.read_u32(p, 4)
            f = Path(tmp) / "keep.bin"
            f.write_bytes(np.asarray([0.5, 0.25], "<f4").tobytes())
            self.assertTrue(np.allclose(Q.read_f32_matrix(f, 1, 2), [[0.5, 0.25]]))

    def test_groups_csv_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "groups.csv"
            cols = "group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles"
            p.write_text(cols + "\n0,1,0,0,0,0,0,1,0,1,10\n1,0,1,0,0,0,0,1,0,1,20\n", encoding="utf-8")
            removable, centre, tris = Q.read_groups(p)
            self.assertEqual(removable.tolist(), [True, False])
            self.assertEqual(tris.tolist(), [10, 20])
            self.assertEqual(centre.shape, (2, 3))


def _has_cuda() -> bool:
    if importlib.util.find_spec("torch") is None:
        return False
    import torch
    return bool(torch.cuda.is_available())


TINY_TRAIN = {"hidden": 16, "learning_rate": 0.001, "batch": 16, "epochs": 30, "patience": 5, "held_fraction": 0.1,
              "pos_weight_max": 20.0, "threads": 1}
LOSS_TOLERANCE = 1e-3   # CPU fit against GPU fit: held-out loss, absolute
KEEP_TOLERANCE = 1e-2   # CPU fit against GPU fit: largest keep-probability difference


def _tiny_data():
    """64 training poses, 16 calibration poses, 12 cells; a cell is visible on one side of a fixed plane."""
    rng = np.random.default_rng(5)
    x = rng.normal(size=(64, 9)).astype(np.float32)
    xc = rng.normal(size=(16, 9)).astype(np.float32)
    planes = rng.normal(size=(9, 12)).astype(np.float32)
    return x, (x @ planes > 0.3).astype(np.uint8), xc


@unittest.skipIf(importlib.util.find_spec("torch") is None, "torch is not installed")
class TestTrainOnGpu(unittest.TestCase):
    def _fit(self, folder, device=None, allow_cpu=False):
        x, y, xc = _tiny_data()
        cfg = dict(TINY_TRAIN, **({"device": device} if device else {}))
        env = {k: v for k, v in os.environ.items() if k not in ("NOSP_ALLOW_CPU_TRAIN", "NOSP_TRAIN_DEVICE")}
        if allow_cpu:
            env["NOSP_ALLOW_CPU_TRAIN"] = "1"
        with mock.patch.dict(os.environ, env, clear=True):
            rec = Q.train_mask_net(x, y, xc, seed=1337, cfg=cfg, out_dir=folder)
        return rec, Q.read_f32_matrix(rec["keep_cal"], 16, 12)

    def _check_files(self, rec, keep, folder):
        self.assertEqual(Path(rec["onnx"]), Path(folder) / "mask_net_seed1337.onnx")
        self.assertGreater(Path(rec["onnx"]).stat().st_size, 0)
        self.assertEqual(Path(rec["keep_cal"]).stat().st_size, 16 * 12 * 4)
        self.assertEqual(keep.shape, (16, 12))
        self.assertTrue(np.isfinite(keep).all() and (keep >= 0.0).all() and (keep <= 1.0).all())
        self.assertEqual((rec["fit_rows"], rec["held_rows"]), (58, 6))
        self.assertTrue(1 <= rec["best_step"] <= rec["epochs_run"] <= 30)
        self.assertEqual(rec["precision"], "fp32")
        self.assertGreater(rec["train_seconds"], 0.0)
        for key in ("device", "device_name", "torch_build", "torch_version"):
            self.assertTrue(rec[key])

    @unittest.skipUnless(_has_cuda(), "CUDA is not available")
    def test_gpu_fit_writes_the_same_files_and_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            rec, keep = self._fit(tmp)
            self._check_files(rec, keep, tmp)
            self.assertEqual(rec["device"], "cuda")
            self.assertFalse(rec["cpu_fallback"])
            if importlib.util.find_spec("onnx") is not None:
                import onnx
                graph = onnx.load(rec["onnx"]).graph
                self.assertEqual([i.name for i in graph.input], ["features"])
                self.assertEqual([o.name for o in graph.output], ["keep_prob"])
                self.assertEqual(graph.input[0].type.tensor_type.shape.dim[0].dim_param, "n")
                self.assertEqual(graph.input[0].type.tensor_type.shape.dim[1].dim_value, 9)
                self.assertEqual(graph.output[0].type.tensor_type.shape.dim[1].dim_value, 12)

    @unittest.skipUnless(_has_cuda(), "CUDA is not available")
    def test_cpu_fit_and_gpu_fit_are_close(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            gpu, keep_gpu = self._fit(a)
            cpu, keep_cpu = self._fit(b, device="cpu", allow_cpu=True)
            self._check_files(cpu, keep_cpu, b)
            self.assertEqual(cpu["device"], "cpu")
            self.assertTrue(cpu["cpu_fallback"])
            self.assertEqual((cpu["fit_rows"], cpu["held_rows"]), (gpu["fit_rows"], gpu["held_rows"]))
            self.assertLessEqual(abs(cpu["val_loss"] - gpu["val_loss"]), LOSS_TOLERANCE)
            self.assertLessEqual(float(np.abs(keep_cpu - keep_gpu).max()), KEEP_TOLERANCE)

    def test_no_cuda_is_an_error_unless_the_cpu_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("torch.cuda.is_available", return_value=False):
            with self.assertRaises(RuntimeError):
                self._fit(tmp)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), [])
            rec, keep = self._fit(tmp, allow_cpu=True)
            self._check_files(rec, keep, tmp)
            self.assertEqual(rec["device"], "cpu")
            self.assertTrue(rec["cpu_fallback"])

    def test_cpu_asked_without_the_env_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                self._fit(tmp, device="cpu")


class TestRule9AndText(unittest.TestCase):
    def test_flow_scripts_pass_the_rule9_lint(self):
        paths = [IDEA / "scripts" / "free_view_core.py", RUN_FLOW]
        self.assertEqual(check_files(paths), [])
        self.assertEqual(decorative_check(paths), [])

    def test_random_draws_are_only_in_split_and_train_functions(self):
        for path in (IDEA / "scripts" / "free_view_core.py", RUN_FLOW):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for fn in ast.walk(tree):
                if not isinstance(fn, ast.FunctionDef):
                    continue
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call):
                        name = ast.unparse(node.func)
                        if name.startswith(("np.random", "numpy.random", "torch.rand")) and \
                                not fn.name.startswith(("split_", "train_")):
                            self.fail(f"{path.name}: {name} in {fn.name}")

    def test_run_flow_declares_the_twelve_stages(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for name in ("source", "tool", "tree", "poses", "labels", "buckets", "train", "guard", "estimate", "timing", "score",
                     "summary"):
            self.assertIn(f'Stage("{name}"', text)
        self.assertIn("PIPE = Pipeline(IDEA, gate=GATE", text)

    def test_config_pins_and_numbers(self):
        self.assertEqual(CFG["renderer_required"], "RTX 3080")
        self.assertEqual(CFG["cpu_required"], "AMD Ryzen 9 5900HS")
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["k_buckets"], 64)
        self.assertEqual(CFG["horizon"], 4)
        self.assertEqual(CFG["tol_pos"], 0.05)
        self.assertEqual(CFG["tol_deg"], 3.0)
        self.assertEqual(CFG["orbit_step_rad"], 0.03)
        self.assertEqual(CFG["rotation_step_rad"], 0.02)
        self.assertEqual(CFG["paths"], 8)
        self.assertEqual(CFG["frames"], 240)
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)
        self.assertEqual(len(CFG["source_runs"]["quick"]["group_pins"]), 1)
        self.assertIn("playground/126_free_view_predictive_masks/scripts/free_view_core.py", CFG["pins"])
        self.assertEqual(CFG["aa_half_width_max"], 0.01)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertIn("owner_decisions item 40", CFG["_comment"])
        self.assertIn("A/A half-width 1 %", CFG["_comment"])

    def test_run_all_bat_runs_the_integrity_check_and_the_flow(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("check_integrity.bat", text)
        self.assertIn("scripts\\run_flow.py", text)
        self.assertIn("--quick", text)

    def test_readme_card_is_generated_and_text_follows(self):
        # The card between the markers is written by tools/docs/build_ideas_docs.py (main session 2026-11-15); the
        # hand-written text stays outside it.
        text = (IDEA / "README.md").read_text(encoding="utf-8")
        if "idea-card:start" in text:
            self.assertIn("idea-card:end", text)
            self.assertTrue(text.split("idea-card:end", 1)[1].strip(), "hand-written README text after the card")

    def test_tool_columns_match_the_flow_when_the_cpp_exists(self):
        sources = sorted((IDEA / "cpp").glob("**/*.cpp")) + sorted((IDEA / "cpp").glob("**/*.hpp")) if (IDEA / "cpp").is_dir() else []
        if not sources:
            self.skipTest("no C++ source under cpp/ yet; the column check runs once the tool is written")
        text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sources)
        for name in (*Q.FRAME_COLUMNS, *Q.PHASE_COLUMNS, *Q.HEADER_KEYS):
            self.assertIn(name, text, f"the tool's source does not write {name!r}")
        for flag in ("--mode", "--net", "--arms", "--tri-order", "--bucket-ranges", "--bucket-centres", "--constant", "--paths"):
            self.assertIn(flag, text, f"the tool's source does not read {flag}")


if __name__ == "__main__":
    unittest.main()
