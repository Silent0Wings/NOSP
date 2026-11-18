"""
Idea 126 (free-view predictive cell masks): pure unit tests of the core (the gate, the poses and paths, the buckets and their
ranges, the nearest bucket, the motion extrapolation and tolerance, the tau rule with its floor, the guard, the unearned rule,
the frame cost, the estimate, the CSV readers and the header and frame checks), and text checks of the flow, the config, the
rule-9 lint and the C++ tool's columns (only if the C++ source exists). TestTrainOnGpu fits a tiny network (64 poses, 12
cells): it needs torch, and its GPU tests need CUDA (skipped without). TestGpuShaderEqualsTorch runs the BUILT tool's netcheck
(the compute-shader network on the GPU against torch, ONNX Runtime and a numpy pass); it is skipped when the tool is not
built. The other tests run anywhere.
Plan: .ignore/implementation/plan_free_view_predictive_masks.md.
"""
from __future__ import annotations

import ast
import csv
import json
import importlib.util
import math
import os
import subprocess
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
TOOL = IDEA.parents[1] / CFG["tool"]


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

    def test_rounds_count_the_warmup_and_the_profile_pass(self):
        self.assertEqual(Q.timing_rounds(5, 20), 26)
        self.assertEqual(Q.timing_rounds(0, 1), 2)
        with self.assertRaises(ValueError):
            Q.timing_rounds(0, 0)

    def test_the_stopped_run_would_not_have_read_as_42_minutes(self):
        # 2026-11-17: the estimate said 0.71 h; the first mesh alone took 847.6 s. A probe with the same seconds per unit
        # as that mesh (847.6 s over 8 arms x 26 rounds x 1920 frames) must give that mesh about 14 minutes.
        frames, rounds = 8 * 240, Q.timing_rounds(5, 20)
        probe_frames, probe_rounds = 8 * 12, 2
        per_frame_round = 840.0 / (frames * rounds)
        header = {"load_seconds": "2.0", "label_seconds": str(5.6 * probe_frames / frames),
                  "loop_seconds": str(per_frame_round * probe_frames * probe_rounds), "rounds_run": str(probe_rounds)}
        est = Q.estimate_mesh_seconds(header, probe_frames, frames, rounds)
        self.assertAlmostEqual(est["seconds"], 847.6, places=6)
        self.assertAlmostEqual(est["loop_seconds"], 840.0, places=6)
        self.assertGreater(9 * est["seconds"] / 3600.0, 2.0)

    def test_estimate_scales_each_part_by_its_own_count(self):
        header = {"load_seconds": "3", "label_seconds": "1", "loop_seconds": "4", "rounds_run": "2"}
        est = Q.estimate_mesh_seconds(header, 10, 100, 26)
        self.assertAlmostEqual(est["load_seconds"], 3.0)
        self.assertAlmostEqual(est["label_seconds"], 10.0)
        self.assertAlmostEqual(est["loop_seconds"], 4.0 * 10 * 13)
        with self.assertRaises(ValueError):
            Q.estimate_mesh_seconds({"load_seconds": "3"}, 10, 100, 26)

    def test_probe_paths_keep_the_first_frames_of_every_path(self):
        rows = np.array([[f, p, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0] for p in range(3) for f in range(5)])
        with tempfile.TemporaryDirectory() as tmp:
            src = Q.write_paths(Path(tmp) / "paths.csv", rows)
            dst = Path(tmp) / "probe.csv"
            self.assertEqual(Q.write_probe_paths(src, dst, 2), 6)
            with open(dst, newline="", encoding="utf-8") as f:
                got = list(csv.DictReader(f))
            self.assertEqual([(int(r["frame"]), int(r["path"])) for r in got], [(0, 0), (1, 0), (0, 1), (1, 1), (0, 2), (1, 2)])
            with self.assertRaises(ValueError):
                Q.write_probe_paths(src, dst, 0)

    def test_flow_estimate_probes_every_mesh_and_prints_per_mesh(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        body = text.split("def estimate_stage()", 1)[1].split("def _time_args(", 1)[0]
        self.assertIn("for m in ctx.out[\"order\"]", body)
        self.assertIn("Q.estimate_mesh_seconds(", body)
        self.assertIn("Q.timing_rounds(", body)
        self.assertIn(":.1f} min \"", body)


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
            vals = "m1,1337,predictive_seed1337,all,10,40,0,30,0,0,20,5,5,100,0,110,100,10,10,0,0"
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

    def test_phase_check_is_per_frame_on_both_sides(self):
        # The stopped run read "valid for 0/8 arms": the tool's phase columns are means per frame, and the flow compared
        # them with the SUM of the gated CPU times over the frames. The back-face row of that run, per frame, is consistent.
        self.assertIn("submit_ns", Q.PHASE_SUM_COLUMNS)
        row = {c: 0.0 for c in Q.PHASE_SUM_COLUMNS}
        row.update({"traverse_ns": 300581.6, "upload_ns": 41285.5, "sync_ns": 3221.5, "submit_ns": 1100.0})
        gated_per_frame = 346967.3
        self.assertTrue(Q.phase_consistent(row, gated_per_frame))
        self.assertFalse(Q.phase_consistent(row, gated_per_frame * 1920))
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('gated = {arm: float(np.mean([r["cpu_frame_ns"] for r in rows if r["arm"] == arm])) for arm in arms}', text)


class TestHeaders(unittest.TestCase):
    GOOD = {"tool": "nosp_x126_free_view", "mode": "time", "renderer": "NVIDIA GeForce RTX 3080 Laptop GPU",
            "power_start": "1", "power_end": "1", "order_seed": "20261126", "warmup": "5", "repeats": "20", "draws": "512",
            "horizon": "4", "tol_pos": "0.05", "tol_deg": "3", "triangles": "1000", "cells": "64", "seconds": "12.5",
            "compute_reps": "16", "inference": "gpu_compute", "rounds_run": "26", "load_seconds": "1.0",
            "label_seconds": "2.0", "loop_seconds": "9.0"}

    def _problems(self, **changes):
        h = {**self.GOOD, **changes}
        return Q.header_problems(h, order_seed=20261126, warmup=5, repeats=20, draws=512, horizon=4, tol_pos=0.05,
                                 tol_deg=3.0, compute_reps=16)

    def test_the_network_must_have_run_on_the_gpu(self):
        self.assertTrue(any("inference" in p for p in self._problems(inference="onnx_cpu")))
        self.assertTrue(any("compute_reps" in p for p in self._problems(compute_reps="8")))
        self.assertTrue(any("rounds_run" in p for p in self._problems(rounds_run="20")))

    def test_good_header(self):
        self.assertEqual(self._problems(), [])

    def test_draws_and_battery_are_checked(self):
        self.assertTrue(any("draws" in p for p in self._problems(draws="256")))
        self.assertTrue(any("AC power" in p for p in self._problems(power_start="0")))

    def test_missing_keys_stop_the_check(self):
        out = Q.header_problems({"tool": "x"}, order_seed=1, warmup=1, repeats=1, draws=1, horizon=1, tol_pos=1, tol_deg=1,
                                compute_reps=1)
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
        # the weights file of the GPU network: the same numbers as the trained model (its numpy pass gives keep_cal back)
        self.assertEqual(Path(rec["weights"]), Path(folder) / "mask_net_seed1337.bin")
        layers = Q.read_net_weights(rec["weights"])
        self.assertEqual([w.shape for w, _ in layers], [(16, 9), (16, 16), (12, 16)])
        self.assertLessEqual(float(np.abs(Q.net_forward(layers, _tiny_data()[2]) - keep).max()), 1e-5)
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


class TestNetWeightsFile(unittest.TestCase):
    def _layers(self, cells=7, hidden=5, seed=3):
        rng = np.random.default_rng(seed)  # test data only
        return [(rng.normal(size=(hidden, 9)).astype(np.float32), rng.normal(size=hidden).astype(np.float32)),
                (rng.normal(size=(hidden, hidden)).astype(np.float32), rng.normal(size=hidden).astype(np.float32)),
                (rng.normal(size=(cells, hidden)).astype(np.float32), rng.normal(size=cells).astype(np.float32))]

    def test_round_trip_and_layout(self):
        layers = self._layers()
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_net_weights(Path(tmp) / "net.bin", layers)
            data = path.read_bytes()
            self.assertEqual(data[:8], b"X126NET1")
            self.assertEqual(np.frombuffer(data, "<u4", 4, 8).tolist(), [9, 5, 5, 7])
            self.assertEqual(len(data), 24 + 4 * (5 * 9 + 5 + 5 * 5 + 5 + 7 * 5 + 7))
            back = Q.read_net_weights(path)
            for (w, b), (w2, b2) in zip(layers, back):
                self.assertTrue(np.array_equal(w, w2) and np.array_equal(b, b2))
            path.write_bytes(data[:-4])
            with self.assertRaises(ValueError):
                Q.read_net_weights(path)
            path.write_bytes(b"NOTANET1" + data[8:])
            with self.assertRaises(ValueError):
                Q.read_net_weights(path)

    def test_wrong_shapes_are_refused(self):
        layers = self._layers()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                Q.write_net_weights(Path(tmp) / "a.bin", layers[:2])
            bad = [layers[0], (layers[1][0][:, :4], layers[1][1]), layers[2]]
            with self.assertRaises(ValueError):
                Q.write_net_weights(Path(tmp) / "b.bin", bad)

    def test_forward_is_relu_relu_sigmoid(self):
        w1 = np.zeros((2, 9), np.float32)
        w1[0, 0], w1[1, 0] = 1.0, -1.0
        layers = [(w1, np.zeros(2, np.float32)), (np.eye(2, dtype=np.float32), np.zeros(2, np.float32)),
                  (np.array([[1.0, 0.0], [0.0, 1.0], [0.0, 0.0]], np.float32), np.array([0.0, 0.0, -2.0], np.float32))]
        x = np.zeros((1, 9), np.float32)
        x[0, 0] = 3.0
        out = Q.net_forward(layers, x)[0]
        self.assertAlmostEqual(float(out[0]), 1.0 / (1.0 + math.exp(-3.0)), places=6)
        self.assertAlmostEqual(float(out[1]), 0.5, places=6)
        self.assertAlmostEqual(float(out[2]), 1.0 / (1.0 + math.exp(2.0)), places=6)

    def test_netcheck_report_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x_netcheck.txt"
            path.write_text("tool=t\nposes=2\ncells=3\ntau=0.5\ntolerance=0.0001\nmax_abs_diff_cpu_ref=1e-07\n"
                            "mask_cells_differ_cpu_ref=0\nonnx=1\nmax_abs_diff_onnx=2e-07\nmask_cells_differ_onnx=1\n"
                            "mask_cells_total=6\ngpu_infer_ns=9000\ncpu_submit_ns=30\n", encoding="utf-8")
            rep_ = Q.read_netcheck(path)
            self.assertEqual((rep_["poses"], rep_["cells"], rep_["mask_cells_differ_onnx"], rep_["gpu_infer_ns"]), (2, 3, 1, 9000))
            self.assertAlmostEqual(rep_["max_abs_diff_onnx"], 2e-07)
            path.write_text("poses=2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_netcheck(path)


GPU_TOLERANCE = Q.NETCHECK_TOLERANCE  # 1e-4: the largest probability difference allowed, GPU shader against torch / ONNX


@unittest.skipIf(importlib.util.find_spec("torch") is None, "torch is not installed")
@unittest.skipUnless(TOOL.is_file(), "the tool is not built (cpp/build_tool.bat)")
class TestGpuShaderEqualsTorch(unittest.TestCase):
    """The run-time path: the tool's compute-shader network, on the GPU, against the trained torch model, its ONNX file
    (ONNX Runtime inside the tool) and the numpy pass over the weights file, on sample poses."""
    CELLS = 700     # more than one work group of the shader
    POSES = 24
    RIG = (0.5, 0.25, -0.5)
    UNIT = 2.0

    def test_gpu_outputs_and_masks_equal_torch_and_onnx(self):
        rng = np.random.default_rng(11)  # test data only
        pos = rng.normal(size=(self.POSES, 3)) * 3.0
        d = rng.normal(size=(self.POSES, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        poses = np.concatenate([pos, d], axis=1)
        feats = Q.pose_features(poses, self.RIG, self.UNIT)
        x = rng.normal(size=(64, 9)).astype(np.float32)
        planes = rng.normal(size=(9, self.CELLS)).astype(np.float32)
        y = (x @ planes > 0.3).astype(np.uint8)
        env = {k: v for k, v in os.environ.items() if k not in ("NOSP_ALLOW_CPU_TRAIN", "NOSP_TRAIN_DEVICE")}
        env["NOSP_ALLOW_CPU_TRAIN"] = "1"
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, env, clear=True):
                rec = Q.train_mask_net(x, y, feats, seed=7, cfg=dict(TINY_TRAIN, device="cpu", epochs=8), out_dir=tmp)
            torch_keep = Q.read_f32_matrix(rec["keep_cal"], self.POSES, self.CELLS)
            tau = float(np.median(torch_keep))  # half the cells on each side: many probabilities sit near the threshold
            poses_csv = Q.write_poses(Path(tmp) / "poses.csv", poses)
            prefix = Path(tmp) / "check"
            proc = subprocess.run([str(TOOL), "--mode", "netcheck", "--weights", rec["weights"], "--onnx", rec["onnx"],
                                   "--poses", str(poses_csv), "--tau", repr(tau),
                                   "--target", ",".join(f"{v:.17g}" for v in self.RIG), "--unit-radius", f"{self.UNIT:.17g}",
                                   "--max-diff", repr(GPU_TOLERANCE), "--out", str(prefix)],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            report = Q.read_netcheck(f"{prefix}_netcheck.txt")
            gpu = Q.read_f32_matrix(f"{prefix}_gpu_probs.bin", self.POSES, self.CELLS)
            numpy_keep = Q.net_forward(Q.read_net_weights(rec["weights"]), feats)
        self.assertEqual((report["poses"], report["cells"], report["onnx"]), (self.POSES, self.CELLS, 1))
        # probabilities: GPU shader against torch, against ONNX Runtime, against the numpy pass
        self.assertLessEqual(float(np.abs(gpu - torch_keep).max()), GPU_TOLERANCE)
        self.assertLessEqual(report["max_abs_diff_onnx"], GPU_TOLERANCE)
        self.assertLessEqual(float(np.abs(gpu - numpy_keep).max()), GPU_TOLERANCE)
        # the network decides something here (else equal masks would prove nothing)
        gpu_mask = gpu >= np.float32(tau)
        self.assertTrue(0.02 < float(gpu_mask.mean()) < 0.98)
        # thresholded masks: identical, except a cell whose probability is within the tolerance of tau
        differ = gpu_mask != (torch_keep >= np.float32(tau))
        self.assertTrue((np.abs(torch_keep[differ] - tau) <= GPU_TOLERANCE).all())
        self.assertLessEqual(int(differ.sum()), max(1, self.POSES * self.CELLS // 1000))
        self.assertLessEqual(report["mask_cells_differ_onnx"], max(1, self.POSES * self.CELLS // 1000))
        self.assertEqual(report["mask_cells_total"], self.POSES * self.CELLS)
        self.assertGreater(report["gpu_infer_ns"], 0)
        print(f"\n  GPU shader against torch: largest difference {float(np.abs(gpu - torch_keep).max()):.3g}, against ONNX "
              f"{report['max_abs_diff_onnx']:.3g}; mask cells that differ: {int(differ.sum())} (torch), "
              f"{report['mask_cells_differ_onnx']} (ONNX) of {self.POSES * self.CELLS}; GPU inference "
              f"{report['gpu_infer_ns']} ns per frame")

    def test_tool_self_check_passes(self):
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("gpu: ", proc.stderr.replace("self-check gpu:", "gpu: "))


QUICK = IDEA.parent / "_output" / IDEA.name / "quick"


def _quick_inputs():
    """The finished quick run's inputs of the tool's time mode (read only), or None when there is no such run."""
    state = QUICK / "state.json"
    if not state.is_file():
        return None
    try:
        out = {k: v.get("outputs", {}) for k, v in json.loads(state.read_text(encoding="utf-8"))["stages"].items()}
        m = out["source"]["order"][0]
        rec = {"m": m, "info": out["source"]["meshes"][m], "prep": out["source"]["prep"][m], "tree": out["tree"]["trees"][m],
               "poses": out["poses"]["poses"][m], "labels": out["labels"]["labels"][m], "buckets": out["buckets"]["buckets"][m]}
        files = [QUICK / rec["tree"]["tree"], QUICK / rec["tree"]["tri_order"], QUICK / rec["poses"]["paths"],
                 QUICK / rec["poses"]["train"], QUICK / rec["labels"]["train"], QUICK / rec["buckets"]["bucket_ranges"],
                 IDEA.parents[1] / rec["prep"]["groups"], Path(rec["info"]["mesh_args"][1])]
        return rec if all(f.is_file() for f in files) else None
    except (KeyError, IndexError, ValueError, OSError):
        return None


@unittest.skipIf(importlib.util.find_spec("torch") is None, "torch is not installed")
@unittest.skipUnless(TOOL.is_file(), "the tool is not built (cpp/build_tool.bat)")
@unittest.skipUnless(_quick_inputs() is not None, "no finished quick run to take the tool's inputs from")
class TestTimeModeWiring(unittest.TestCase):
    """The tool's time mode on the quick run's tiny mesh (read only), with a network fitted here: 256 draws per query, one kept
    round. A wiring check of the GPU path in the real frame loop, never a measurement."""

    def _run(self, tmp, tau, tol_pos, tol_deg):
        q = _quick_inputs()
        cells = int(q["tree"]["groups"])
        train = Q.read_poses(QUICK / q["poses"]["train"])
        feats = Q.pose_features(train, q["info"]["rig_centre"], q["prep"]["unit_radius"])
        labels = Q.read_bits(QUICK / q["labels"]["train"], train.shape[0], cells).astype(np.uint8)
        env = {k: v for k, v in os.environ.items() if k not in ("NOSP_ALLOW_CPU_TRAIN", "NOSP_TRAIN_DEVICE")}
        env["NOSP_ALLOW_CPU_TRAIN"] = "1"
        with mock.patch.dict(os.environ, env, clear=True):
            rec = Q.train_mask_net(feats, labels, feats[:8], seed=1337, cfg=dict(TINY_TRAIN, device="cpu", epochs=5),
                                   out_dir=tmp)
        arms = Q.arm_names([1337])
        prefix = Path(tmp) / "run"
        cmd = [str(TOOL), *q["info"]["mesh_args"], "--mode", "time", "--groups", str(IDEA.parents[1] / q["prep"]["groups"]),
               "--tree", str(QUICK / q["tree"]["tree"]), "--tri-order", str(QUICK / q["tree"]["tri_order"]),
               "--buckets", str(QUICK / q["buckets"]["buckets"]), "--bucket-ranges", str(QUICK / q["buckets"]["bucket_ranges"]),
               "--bucket-centres", str(QUICK / q["buckets"]["bucket_centres"]), "--constant", str(QUICK / q["buckets"]["constant"]),
               "--paths", str(QUICK / q["poses"]["paths"]), "--net", f"seed1337={rec['weights']}:{tau!r}",
               "--arms", ",".join(arms), "--draws", "256", "--compute-reps", "2", "--warmup", "0", "--repeats", "1",
               "--order-seed", "20261126", "--horizon", "4", "--tol-pos", repr(tol_pos), "--tol-deg", repr(tol_deg),
               "--target", ",".join(f"{v:.17g}" for v in q["info"]["rig_centre"]),
               "--unit-radius", f"{q['prep']['unit_radius']:.17g}", "--width", "256", "--height", "256",
               "--fovy", f"{q['info']['fovy']:.17g}", "--allow-battery", "--out", str(prefix)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=150)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        header, rows = Q.read_frames(f"{prefix}_frames.csv")
        _, phases = Q.read_phases(f"{prefix}_phases.csv")
        return header, rows, phases, arms, cells

    def test_every_frame_past_the_horizon_draws_the_gpu_mask_when_the_tolerance_is_wide(self):
        # tau 0 keeps every cell in the mask, so a hit frame draws all cells but the cone-culled ones: no visible cell may
        # be missing (a hole would mean a wrong mask slot, a wrong cell order or a wrong draw list).
        with tempfile.TemporaryDirectory() as tmp:
            header, rows, phases, arms, cells = self._run(tmp, 0.0, 1000.0, 180.0)
        self.assertEqual(Q.header_problems(header, order_seed=20261126, warmup=0, repeats=1, draws=256, horizon=4,
                                           tol_pos=1000.0, tol_deg=180.0, compute_reps=2, allow_battery=True), [])
        self.assertEqual(header["inference"], "gpu_compute")
        paths = len({r["path"] for r in rows})
        frames = max(r["frame"] for r in rows) + 1
        self.assertEqual(Q.frame_problems(rows, paths, frames, arms), [])
        pred = [r for r in rows if r["arm"] == Q.pred_arm(1337)]
        bucket = {(r["path"], r["frame"]): r for r in rows if r["arm"] == Q.BUCKET_ARM}
        for r in pred:
            if r["frame"] < 4:  # nothing was predicted for the first `horizon` frames of a path
                self.assertEqual((r["pred_hit"], r["source"]), (0, "bucket"))
                self.assertEqual(r["cells_drawn"], bucket[(r["path"], r["frame"])]["cells_drawn"])
            else:
                self.assertEqual((r["pred_hit"], r["source"], r["pred_age"]), (1, "exact", 4))
                self.assertEqual(r["holes_cells"], 0)
                self.assertLessEqual(r["cells_drawn"], cells)
                self.assertGreaterEqual(r["ranges"], 1 if r["cells_drawn"] else 0)
                self.assertLessEqual(r["ranges"], r["cells_drawn"])
                self.assertEqual(r["triangles_drawn"] > 0, r["cells_drawn"] > 0)
        self.assertTrue(any(r["cells_drawn"] > 0 for r in pred if r["frame"] >= 4))
        # the phase profile: per-frame means, the compute time only on the predictive arm, the hit rows present
        by = {(r["arm"], r["event"]): r for r in phases}
        self.assertGreater(by[(Q.pred_arm(1337), "all")]["gpu_compute_ns"], 0.0)
        self.assertEqual(by[(Q.BUCKET_ARM, "all")]["gpu_compute_ns"], 0.0)
        self.assertEqual(by[(Q.pred_arm(1337), "all")]["n_infer_calls"], 1.0)
        self.assertEqual(by[(Q.pred_arm(1337), "hit")]["n_events"] + by[(Q.pred_arm(1337), "fallback")]["n_events"],
                         by[(Q.pred_arm(1337), "all")]["n_events"])
        for arm in arms:
            row = by[(arm, "all")]
            phase_sum = sum(row[c] for c in Q.PHASE_SUM_COLUMNS)
            # the clock ticks in 100 ns steps, so a mean of a few tens of ns carries that much slack
            self.assertLessEqual(phase_sum, row["cpu_total_ns"] * 1.001 + 200.0)
            self.assertGreaterEqual(phase_sum, 0.5 * row["cpu_total_ns"] - 200.0)

    def test_a_zero_tolerance_falls_back_to_the_bucket_every_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            header, rows, phases, arms, cells = self._run(tmp, 0.5, 0.0, 0.0)
        pred = [r for r in rows if r["arm"] == Q.pred_arm(1337)]
        bucket = {(r["path"], r["frame"]): r for r in rows if r["arm"] == Q.BUCKET_ARM}
        self.assertTrue(pred)
        for r in pred:
            self.assertEqual((r["pred_hit"], r["source"]), (0, "bucket"))
            b = bucket[(r["path"], r["frame"])]
            self.assertEqual((r["cells_drawn"], r["triangles_drawn"], r["ranges"], r["holes_cells"]),
                             (b["cells_drawn"], b["triangles_drawn"], b["ranges"], b["holes_cells"]))
        # the inference still runs every frame, so its GPU time is in the fallback frames too
        by = {(r["arm"], r["event"]): r for r in phases}
        self.assertGreater(by[(Q.pred_arm(1337), "fallback")]["gpu_compute_ns"], 0.0)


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
        self.assertEqual(CFG["compute_reps"], 16)
        self.assertEqual(CFG["netcheck_tolerance"], Q.NETCHECK_TOLERANCE)
        self.assertGreater(CFG["estimate_probe_frames"], CFG["horizon"])  # the probe must reach frames that can hit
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
        for flag in ("--mode", "--net", "--arms", "--tri-order", "--bucket-ranges", "--bucket-centres", "--constant", "--paths",
                     "--compute-reps", "--weights", "--onnx", "--max-diff"):
            self.assertIn(flag, text, f"the tool's source does not read {flag}")

    def test_the_timed_path_has_no_onnx_runtime_and_no_read_back(self):
        # The network of the predictive arm runs on the GPU: the frame step and the GPU block of the tool call the compute
        # network only; ONNX Runtime and the buffer read-backs appear in the netcheck, the self-check and the untimed row.
        text = (IDEA / "cpp" / "src" / "nosp_x126_free_view.cpp").read_text(encoding="utf-8")
        step = text.split("void StepFrame(", 1)[1].split("/// The draw used by the GPU block", 1)[0]
        block = text.split("void RunArm(", 1)[1].split("PostFrame(c, arm, flat, o);", 1)[0]
        for part in (step, block):
            for banned in ("NetRunner", "Ort::", "ReadProbs", "ReadMask", "ReadFlags", "ReadRunCount", "glGetBufferSubData",
                           "ReadColor"):
                self.assertNotIn(banned, part)
        self.assertIn("arm.net->Infer(", step)
        self.assertIn("arm.net->Draw()", step)
        gpu = (IDEA / "cpp" / "src" / "x126_gpu.cpp").read_text(encoding="utf-8")
        for name in ("Infer", "BuildDrawList", "Draw"):
            body = gpu.split(f"void GpuMaskNet::{name}(", 1)[1].split("\n}\n", 1)[0]
            self.assertNotIn("glGetBufferSubData", body)
        self.assertIn("glDispatchCompute", gpu)
        self.assertIn("glMultiDrawElementsIndirect", gpu)


class CpuNetworkRuleTest(unittest.TestCase):
    """Owner rule 2026-11-18: the flow's guard refuses CPU network work. Called directly with device records; no stage runs."""

    def test_flow_refuses_cpu_network_work(self):
        import cpu_network_rule as CR  # the flow imports the same module
        from pipeline import Incomplete  # type: ignore
        with self.assertRaisesRegex(Incomplete, "not allowed"):
            CR.cpu_network_guard({"device": "cpu", "cpu_fallback": True}, "train")
        with self.assertRaises(Incomplete):
            CR.cpu_network_guard({"device": "cuda", "cpu_fallback": True}, "train")
        self.assertEqual(CR.cpu_network_guard({"device": "cuda", "cpu_fallback": False}, "train")["device"], "cuda")

    def test_flow_start_refuses_the_cpu_switch(self):
        import cpu_network_rule as CR
        with self.assertRaises(SystemExit):
            CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": ""})
        CR.refuse_cpu_training_env({})



if __name__ == "__main__":
    unittest.main()
