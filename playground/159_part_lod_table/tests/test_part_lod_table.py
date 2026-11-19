"""
Idea 159: the table's rules (the row lookup, the bands, the never-drop rule, the empty rows, the index file), the label
poses over the whole sphere and their cap guard, the frame cost (winner 145's rule and the sum), the estimate of a full run
from a quick run only, the declared gate and its GateSpec, the config (no network, gate declared) and the flow's file.
The tool's --self-check and --gpu-check run when the tool is built (cpp/build_tool.bat). No flow is run.
Run: python -m pytest -q playground/159_part_lod_table/tests
"""
from __future__ import annotations

import ast
import json
import sys
import unittest
from dataclasses import asdict
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import table_core as T  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402


def _rig_dirs():
    return T.fibonacci_directions()


class LookupAndBands(unittest.TestCase):
    def test_camera_on_direction_i_takes_row_of_its_band(self):
        dirs = _rig_dirs()
        rig = np.array([0.5, -0.25, 0.0])
        e1, e2 = 1.0, 2.0
        for i in range(T.TABLE_DIRECTIONS):
            near = rig + dirs[i] * 0.5
            mid = rig + dirs[i] * 1.5
            far = rig + dirs[i] * 3.0
            rows = T.row_of_poses(np.stack([near, mid, far]), rig, dirs, e1, e2)
            self.assertEqual(rows.tolist(), [3 * i, 3 * i + 1, 3 * i + 2])

    def test_camera_at_rig_centre_takes_row_zero(self):
        rig = np.array([1.0, 2.0, 3.0])
        self.assertEqual(int(T.row_of_poses(rig, rig, _rig_dirs(), 1.0, 2.0)[0]), 0)

    def test_nearest_direction_matches_brute_force(self):
        rng = np.random.default_rng(159)
        dirs = _rig_dirs()
        v = rng.normal(size=(300, 3))
        v /= np.linalg.norm(v, axis=1)[:, None]
        rows = T.row_of_poses(v * 1.5, np.zeros(3), dirs, 1.0, 2.0)
        brute = np.argmax(v @ dirs.T, axis=1)
        np.testing.assert_array_equal(rows // T.TABLE_BANDS, brute)

    def test_band_edges_are_the_thirds_and_must_be_positive(self):
        d = np.linspace(1.0, 4.0, 300)
        e1, e2 = T.band_edges(d)
        self.assertTrue(1.0 < e1 < e2 < 4.0)
        self.assertAlmostEqual(e1, np.quantile(d, 1 / 3))
        with self.assertRaises(ValueError):
            T.band_edges(np.zeros(5))
        with self.assertRaises(ValueError):
            T.band_edges(np.array([]))

    def test_index_text_has_the_layout_the_tool_reads(self):
        text = T.index_text(_rig_dirs(), 1.25, 2.5, T.TABLE_ROWS, 7)
        lines = text.strip().split("\n")
        self.assertEqual(lines[0], "table_index v1")
        self.assertEqual(lines[1], f"rows {T.TABLE_ROWS}")
        self.assertEqual(lines[2], "groups 7")
        self.assertEqual(lines[3], f"dirs {T.TABLE_DIRECTIONS}")
        self.assertEqual(len(lines), 4 + T.TABLE_DIRECTIONS + 1)
        self.assertEqual(lines[-1], "edges 1.25 2.5")
        for row in lines[4:-1]:
            self.assertAlmostEqual(np.linalg.norm([float(x) for x in row.split()]), 1.0, places=9)
        with self.assertRaises(ValueError):
            T.index_text(_rig_dirs(), 1.0, 2.0, 107, 7)


class LabelPoses(unittest.TestCase):
    def test_seed_is_a_phase_and_deterministic(self):
        self.assertEqual(T.seed_phase(1337), T.seed_phase(1337))
        self.assertNotEqual(T.seed_phase(1337), T.seed_phase(2024))
        self.assertTrue(0.0 <= T.seed_phase(7) < 2 * np.pi)

    def test_sphere_label_poses_keep_the_guard_and_reach_the_top_cap(self):
        rig = np.zeros(3)
        rng = np.random.default_rng(1)
        cap_dirs = rng.normal(size=(20, 3))
        cap_dirs[:, 1] = np.abs(cap_dirs[:, 1]) + 2.0  # held-out views in the top cap
        cap_dirs /= np.linalg.norm(cap_dirs, axis=1)[:, None]
        cap = cap_dirs * 4.0
        train = rng.normal(size=(40, 3))
        train /= np.linalg.norm(train, axis=1)[:, None]
        train *= 3.0
        allp = np.concatenate([train, cap])
        out = T.sphere_label_poses(rig, cap, allp, per_shell=400, guard_deg=6.0, phase=0.3)
        pos = out["positions"]
        self.assertGreater(pos.shape[0], 0)
        unit_pos = pos / np.linalg.norm(pos, axis=1)[:, None]
        unit_cap = cap / np.linalg.norm(cap, axis=1)[:, None]
        min_angle = np.degrees(np.arccos(np.clip((unit_pos @ unit_cap.T).max(axis=1), -1, 1)))
        self.assertTrue((min_angle > 6.0 - 1e-6).all())
        self.assertGreater(out["top_cap_share"], 0.0)  # label poses are not left out of the top cap
        again = T.sphere_label_poses(rig, cap, allp, per_shell=400, guard_deg=6.0, phase=0.3)
        np.testing.assert_array_equal(pos, again["positions"])

    def test_sphere_label_poses_reject_bad_inputs(self):
        with self.assertRaises(ValueError):
            T.sphere_label_poses(np.zeros(3), np.zeros((0, 3)), np.ones((2, 3)), per_shell=4, guard_deg=6.0, phase=0.0)
        with self.assertRaises(ValueError):
            T.sphere_label_poses(np.zeros(3), np.ones((1, 3)), np.ones((2, 3)), per_shell=4, guard_deg=95.0, phase=0.0)


class TableMerge(unittest.TestCase):
    def setUp(self):
        self.dirs = _rig_dirs()
        self.rig = np.zeros(3)
        self.e1, self.e2 = 1.0, 2.0
        # Six label poses in three rows, four groups.
        self.cams = np.stack([self.dirs[0] * 1.5, self.dirs[0] * 1.5, self.dirs[0] * 0.5, self.dirs[5] * 3.0,
                              self.dirs[5] * 3.0, self.dirs[9] * 1.5])
        self.levels = np.array([[0, 2, 3, 3],
                                [1, 3, 3, 3],
                                [3, 1, 3, 3],
                                [2, 3, 3, 0],
                                [2, 3, 3, 3],
                                [0, 2, 1, 3]], np.uint8)
        self.visible = np.array([True, True, False, True])

    def test_each_row_takes_the_finest_level_of_its_poses(self):
        out = T.merge_table(self.levels, self.cams, self.rig, self.dirs, self.e1, self.e2, self.visible)
        t = out["table"]
        self.assertEqual(t.shape, (T.TABLE_ROWS, 4))
        row_a = 0 * 3 + 1
        np.testing.assert_array_equal(t[row_a][[0, 1]], [0, 2])  # min of rows 0 and 1 of the poses
        self.assertEqual(out["poses_per_row"][row_a], 2)
        self.assertEqual(int(out["poses_per_row"].sum()), 6)

    def test_never_drop_caps_visible_groups_at_level_two(self):
        out = T.merge_table(self.levels, self.cams, self.rig, self.dirs, self.e1, self.e2, self.visible)
        t = out["table"]
        self.assertFalse(((t == T.DROPPED) & self.visible[None, :]).any())
        # changed cells before the cap: row 0 (groups 0 and 3), row 1 (group 3), row 17 (group 1), row 28 (group 3)
        self.assertEqual(out["never_drop_changed"], 5)
        # row 17 (poses 3 and 4): group 1 is visible and dropped in both poses, so it is capped at 2 there
        self.assertEqual(int(t[5 * 3 + 2, 1]), 2)

    def test_an_invisible_dropped_group_stays_dropped(self):
        out = T.merge_table(self.levels, self.cams, self.rig, self.dirs, self.e1, self.e2, self.visible)
        self.assertEqual(int(out["table"][0 * 3 + 1, 2]), T.DROPPED)

    def test_empty_rows_take_the_nearest_filled_row(self):
        out = T.merge_table(self.levels, self.cams, self.rig, self.dirs, self.e1, self.e2, self.visible)
        self.assertEqual(out["filled"], 4)
        self.assertEqual(out["empty_rows"], T.TABLE_ROWS - 4)
        for r, s in out["fallback_from"].items():
            np.testing.assert_array_equal(out["table"][r], out["table"][s])
            self.assertEqual(out["poses_per_row"][s] > 0, True)
        self.assertEqual(len(out["fallback_from"]), T.TABLE_ROWS - 4)

    def test_bad_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            T.merge_table(np.full((2, 4), 4, np.uint8), self.cams[:2], self.rig, self.dirs, self.e1, self.e2, self.visible)
        with self.assertRaises(ValueError):
            T.merge_table(self.levels, self.cams, self.rig, self.dirs, self.e1, self.e2, np.ones(3, bool))


class FrameCost(unittest.TestCase):
    def test_frame_is_the_longer_side_plus_the_lookup(self):
        med = np.array([100.0, 40.0])
        cpu = np.array([80.0, 60.0])
        raw = np.array([10.0, 5.0])
        corr = np.array([8.0, 3.0])
        frame = T.frame_ns(med, cpu, raw, corr)
        np.testing.assert_allclose(frame, [max(100.0, 80.0 - 10.0) + 8.0, max(40.0, 60.0 - 5.0) + 3.0])

    def test_sum_is_the_parts(self):
        s = T.sum_ns(np.array([100.0]), np.array([80.0]), np.array([10.0]), np.array([8.0]))
        np.testing.assert_allclose(s, [100.0 + 70.0 + 8.0])

    def test_negative_times_are_refused(self):
        with self.assertRaises(ValueError):
            T.frame_ns(np.array([-1.0]), np.array([1.0]), np.array([0.0]), np.array([0.0]))
        with self.assertRaises(ValueError):
            T.frame_ns(np.array([1.0, 2.0]), np.array([1.0]), np.array([0.0]), np.array([0.0]))


def _tier(unit, ratio=0.8, ci=0.9, floor=0.02, db=41.0, full=0.6):
    return T.tier_row(unit, ratio, ci, floor, db, full)


class GateDecision(unittest.TestCase):
    """The declared gate (owner, item 138) on rows shaped as the summary stage builds them."""

    def decide(self, rows):
        return T.GATE_SPEC.evaluate(rows, expected=T.UNITS_EXPECTED)

    def test_pass_when_every_tier_is_faster_than_the_distance_rule_and_holds_the_floor(self):
        res = self.decide([_tier("T100k"), _tier("T250k"), _tier("T500k")])
        self.assertEqual((res.verdict, res.passed, res.total), ("PASS", 3, 3))

    def test_fail_when_one_tier_is_not_faster_than_the_distance_rule(self):
        res = self.decide([_tier("T100k"), _tier("T250k", ratio=1.01), _tier("T500k")])
        self.assertEqual(res.verdict, "FAIL")
        self.assertEqual(res.failing_units, ("T250k",))

    def test_fail_when_the_median_is_exactly_one(self):
        self.assertEqual(self.decide([_tier("T100k"), _tier("T250k", ratio=1.0), _tier("T500k")]).verdict, "FAIL")

    def test_fail_when_the_floor_is_broken_on_more_than_ten_percent_of_views(self):
        res = self.decide([_tier("T100k"), _tier("T250k", floor=0.2), _tier("T500k")])
        self.assertEqual(res.verdict, "FAIL")
        self.assertEqual(res.failing_units, ("T250k",))

    def test_floor_limit_is_inclusive_at_ten_percent(self):
        self.assertEqual(self.decide([_tier("T100k", floor=T.FLOOR_SHARE_MAX), _tier("T250k"), _tier("T500k")]).verdict,
                         "PASS")
        self.assertEqual(self.decide([_tier("T100k", floor=0.1001), _tier("T250k"), _tier("T500k")]).verdict, "FAIL")

    def test_fail_when_the_confidence_range_spans_one(self):
        res = self.decide([_tier("T100k", ci=1.02), _tier("T250k"), _tier("T500k")])
        self.assertEqual(res.verdict, "FAIL")
        self.assertEqual(res.failing_units, ("T100k",))

    def test_whole_mesh_slower_still_passes_because_it_is_reported_only(self):
        res = self.decide([_tier("T100k", full=1.3), _tier("T250k", full=1.2), _tier("T500k", full=1.1)])
        self.assertEqual((res.verdict, res.passed), ("PASS", 3))

    def test_a_missing_or_nan_value_never_passes(self):
        nan_tier = _tier("T250k", ratio=float("nan"))
        self.assertEqual(self.decide([_tier("T100k"), nan_tier, _tier("T500k")]).verdict, "FAIL")

    def test_fewer_than_three_tiers_never_pass(self):
        self.assertEqual(self.decide([_tier("T100k"), _tier("T250k")]).verdict, "FAIL")

    def test_the_low_psnr_is_reported_not_gated(self):
        res = self.decide([_tier("T100k", db=12.0), _tier("T250k"), _tier("T500k")])
        self.assertEqual(res.verdict, "PASS")


class EstimateAndGate(unittest.TestCase):
    def test_quick_basis_needs_the_recorded_stages(self):
        with self.assertRaises(ValueError):
            T.quick_basis({}, ["labels"])
        stages = {"labels": {"seconds": 10.0}, "estimate": {"outputs": {"estimate_work": {"labels": {"work": 100.0}}}}}
        work, seconds = T.quick_basis(stages, ["labels"])
        self.assertEqual(seconds["labels"], 10.0)
        self.assertEqual(work["labels"]["work"], 100.0)

    def test_scale_seconds_is_linear_in_work(self):
        self.assertAlmostEqual(T.scale_seconds(10.0, 100.0, 1000.0), 100.0)
        self.assertTrue(np.isnan(T.scale_seconds(10.0, 0.0, 1000.0)))

    def test_gate_spec_is_consistent_and_not_model_scored(self):
        self.assertEqual(spec_consistency_errors(asdict(T.GATE_SPEC), T.GATE), [])
        self.assertFalse(T.GATE_SPEC.model_scored)
        self.assertEqual(len(T.GATE_SPEC.criteria), 3)
        self.assertEqual({c.metric for c in T.GATE_SPEC.criteria},
                         {"median_ratio_vs_distance", "ci_upper_vs_distance", "floor_share"})
        self.assertNotIn("median_ratio_vs_full", {c.metric for c in T.GATE_SPEC.criteria})
        self.assertIn("for every size tier", T.GATE)
        self.assertIn(T.NOTE, T.GATE)
        self.assertTrue(T.DECLARED.startswith("DECLARED by the owner 2026-11-18"))

    def test_gate_is_declared_in_the_config_with_the_owner_note(self):
        cfg = json.loads((IDEA / "configs" / "part_lod_table.json").read_text(encoding="utf-8"))
        self.assertTrue(cfg["gate"]["declared"])
        self.assertEqual(cfg["gate"]["note"], T.NOTE)
        self.assertEqual(cfg["network_at_run_time"], "none")
        self.assertEqual(cfg["cpu_network_work"], [])
        self.assertEqual(cfg["hours_limit"], 3.0)
        self.assertEqual(cfg["quick_mesh"], "T100k_1")
        self.assertEqual(cfg["draws"], 512)
        self.assertEqual(cfg["warmup"], 5)
        self.assertEqual(cfg["repeats"], 12)  # owner, multiple choice, 2026-11-19: 12 rounds (about 2.9 h)
        self.assertEqual(cfg["seeds"], [1337, 2024, 7])

    def test_the_flow_file_parses_and_names_no_network_library(self):
        src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        ast.parse(src)
        for word in ("InferenceSession", "CPUExecutionProvider", "torch", "onnx", "gpu_train", "predict_logits"):
            self.assertNotIn(word, src)
        table_src = (IDEA / "scripts" / "table_core.py").read_text(encoding="utf-8")
        for word in ("torch", "onnx", "InferenceSession", "predict_logits", "train_level_net"):
            self.assertNotIn(word, table_src)


if __name__ == "__main__":
    unittest.main()
