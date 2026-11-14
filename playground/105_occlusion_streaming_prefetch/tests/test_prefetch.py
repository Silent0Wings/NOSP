"""
Idea 105: the gate, the node bytes, the cache simulation, the targets, the features, the schedule rows, the config and the
stage list. Pure tests: no binary, no torch, no other idea's module is imported (the flow is read as text, and the pinned
files are hashed).
Run: python -m unittest discover playground/105_occlusion_streaming_prefetch/tests
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import prefetch_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_streaming_prefetch.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "prefetch_core.py"
CFG = json.loads((IDEA / "configs" / "prefetch.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})
        self.assertTrue(Q.GATE_SPEC.model_scored)

    def test_holes_reported_only(self):
        # The sentence belongs to the plan's common rules (section 3), not to the gate sentence itself.
        self.assertIn("Holes are reported only", PLAN.read_text(encoding="utf-8"))
        self.assertNotIn("Holes are reported only", Q.GATE)

    def test_declared_by_the_owner(self):
        self.assertTrue(Q.DECLARED.startswith("Gate redesigned 2026-11-13 by the owner (round 51, item 7"))


class TestNodeBytes(unittest.TestCase):
    def test_leaves_cost_triangles_inner_nodes_none(self):
        out = Q.node_bytes([-1, 0, -1, 1], [6, 2, 8, 3], 84)
        np.testing.assert_array_equal(out, [0, 168, 0, 252])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.node_bytes([0, 1], [1], 84)
        with self.assertRaises(ValueError):
            Q.node_bytes([0], [1], 0)


class TestSimulate(unittest.TestCase):
    def test_load_on_demand_thrashes_a_one_node_budget(self):
        needed = np.array([[1, 0, 0], [0, 1, 0], [1, 0, 0]], bool)
        res = Q.simulate(needed, None, [4, 4, 4], 4, 0, "lru_demand")
        self.assertEqual(res["critical"].tolist(), [4, 4, 4])
        self.assertEqual(res["prefetched"].tolist(), [0, 0, 0])

    def test_hits_cost_nothing(self):
        needed = np.array([[1, 0, 0], [1, 0, 0]], bool)
        res = Q.simulate(needed, None, [4, 4, 4], 8, 0, "lru_demand")
        self.assertEqual(res["critical"].tolist(), [4, 0])

    def test_learned_prefetch_loads_the_likely_node_ahead(self):
        needed = np.array([[1, 0, 0], [0, 0, 1]], bool)
        probs = np.array([[0.0, 0.0, 0.9], [0.0, 0.0, 0.0]])
        res = Q.simulate(needed, probs, [4, 4, 4], 8, 4, "learned_prefetch")
        self.assertEqual(res["critical"].tolist(), [4, 0])
        # Frame 0 prefetches node 2 (p 0.9). Frame 1 needs node 2 (a hit) and still fills its prefetch bytes with the next
        # candidate (node 1, p 0, lower index), evicting node 0. The plan fills the budget; the flow's guard judges the output.
        self.assertEqual(res["prefetched"].tolist(), [4, 4])

    def test_prefetch_never_exceeds_its_bytes_per_frame(self):
        needed = np.zeros((2, 4), bool)
        probs = np.ones((2, 4))
        res = Q.simulate(needed, probs, [4, 4, 4, 4], 16, 8, "learned_prefetch")
        self.assertTrue((res["prefetched"] <= 8).all())
        self.assertTrue((res["resident"] <= 16).all())

    def test_prefetch_skips_when_no_room_without_evicting_a_needed_node(self):
        needed = np.array([[1, 0]], bool)
        probs = np.array([[0.0, 1.0]])
        res = Q.simulate(needed, probs, [4, 4], 4, 4, "learned_prefetch")
        self.assertEqual(res["prefetched"].tolist(), [0])
        self.assertEqual(res["critical"].tolist(), [4])

    def test_zero_byte_nodes_are_free(self):
        needed = np.array([[1, 0]], bool)
        res = Q.simulate(needed, None, [0, 4], 4, 0, "lru_demand")
        self.assertEqual(res["critical"].tolist(), [0])
        self.assertEqual(res["events"], [])

    def test_frame_above_budget_is_an_error(self):
        needed = np.array([[1, 1, 1]], bool)
        with self.assertRaises(ValueError):
            Q.simulate(needed, None, [4, 4, 4], 8, 0, "lru_demand")

    def test_unknown_policy_and_missing_probs(self):
        needed = np.array([[1, 0]], bool)
        with self.assertRaises(ValueError):
            Q.simulate(needed, None, [4, 4], 8, 0, "fifo")
        with self.assertRaises(ValueError):
            Q.simulate(needed, None, [4, 4], 8, 4, "learned_prefetch")

    def test_deterministic(self):
        rng = np.random.default_rng(3)
        needed = rng.random((30, 12)) < 0.2
        probs = rng.random((30, 12))
        size = np.full(12, 4)
        a = Q.simulate(needed, probs, size, 48, 4, "learned_prefetch")
        b = Q.simulate(needed, probs, size, 48, 4, "learned_prefetch")
        np.testing.assert_array_equal(a["critical"], b["critical"])
        self.assertEqual(a["events"], b["events"])


class TestSelectPrefetch(unittest.TestCase):
    def test_highest_probability_first_ties_by_index(self):
        out = Q.select_prefetch([0.5, 0.9, 0.9, 0.1], [True, True, True, True], [4, 4, 4, 4], 8)
        self.assertEqual(out, [1, 2])

    def test_skips_a_node_that_does_not_fit(self):
        out = Q.select_prefetch([0.9, 0.8, 0.1], [True, True, True], [8, 4, 4], 8)
        self.assertEqual(out, [0])


class TestTargets(unittest.TestCase):
    def test_next_frames_of_the_same_path_only(self):
        needed = np.zeros((5, 2), bool)
        needed[2, 0] = True
        y = Q.prefetch_targets(needed, [0, 0, 0, 1, 1], 2)
        self.assertEqual(y[:, 0].tolist(), [True, True, False, False, False])

    def test_own_frame_does_not_count(self):
        needed = np.zeros((3, 1), bool)
        needed[1, 0] = True
        y = Q.prefetch_targets(needed, [0, 0, 0], 1)
        self.assertEqual(y[:, 0].tolist(), [True, False, False])


class TestFeatures(unittest.TestCase):
    def test_shape_and_velocity_of_a_straight_path(self):
        cam_features = np.zeros((6, 5))
        cameras = np.array([[k, 0.0, 0.0] for k in range(6)])
        out = Q.prefetch_features(cam_features, cameras, [0] * 6, 1.0, 4)
        self.assertEqual(out.shape, (6, Q.N_FEATURES))
        self.assertEqual(out.dtype, np.float32)
        np.testing.assert_allclose(out[:, 5], [0, 1, 1, 1, 1, 1])
        np.testing.assert_allclose(out[:, 6:8], 0.0)

    def test_velocity_scales_with_unit_radius(self):
        cameras = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
        out = Q.prefetch_features(np.zeros((2, 5)), cameras, [0, 0], 2.0, 4)
        self.assertAlmostEqual(float(out[1, 5]), 1.0)  # 2 units in one frame at radius 2 per unit

    def test_bad_radius(self):
        with self.assertRaises(ValueError):
            Q.prefetch_features(np.zeros((1, 5)), np.zeros((1, 3)), [0], 0.0)


class TestLeavesAndBytes(unittest.TestCase):
    def test_outputs_cover_leaves_only(self):
        cols = Q.leaf_columns([0, 4, 0, 8])
        self.assertEqual(cols.tolist(), [1, 3])
        full = Q.leaf_to_full(np.array([[0.2, 0.7]]), cols, 4, fill=0.0)
        np.testing.assert_allclose(full, [[0.0, 0.2, 0.0, 0.7]])

    def test_leaf_to_full_shape_check(self):
        with self.assertRaises(ValueError):
            Q.leaf_to_full(np.zeros((2, 3)), [0, 1], 4)

    def test_frame_need_bytes(self):
        need = np.array([[1, 1, 0], [0, 1, 1]], bool)
        np.testing.assert_array_equal(Q.frame_need_bytes(need, [4, 6, 8]), [10, 14])


class TestNetworkGuard(unittest.TestCase):
    SIZE = np.array([4.0, 4.0, 4.0, 4.0])
    PF = 8  # the top two leaves (4 bytes each) per view

    def _ok_probs(self):
        rng = np.random.default_rng(1)
        return rng.random((20, 4)) * 0.8 + 0.1

    def _call(self, p, pre=None, crit=None, lru=None):
        n = p.shape[0]
        pre = [4] * n if pre is None else pre
        crit = [4 if f % 2 else 0 for f in range(n)] if crit is None else crit
        lru = [8] * n if lru is None else lru
        return Q.network_guard(p, pre, crit, lru, self.SIZE, self.PF)

    def test_a_working_network_passes(self):
        self.assertEqual(self._call(self._ok_probs()), [])

    def test_the_same_on_every_view_is_blocked(self):
        reasons = self._call(np.tile(np.array([0.2, 0.9, 0.4, 0.6]), (20, 1)))
        self.assertTrue(any("same on every view" in r for r in reasons))

    def test_the_same_top_set_on_every_view_is_blocked(self):
        base = np.array([0.2, 0.9, 0.4, 0.6])
        p = np.stack([base * (1.0 + 0.01 * f) for f in range(20)])  # values change, the top two never do
        reasons = self._call(p)
        self.assertTrue(any("prefetches the same leaves" in r for r in reasons))
        self.assertFalse(any("same on every view" in r for r in reasons))

    def test_a_top_set_that_differs_on_under_ten_percent_of_views_is_blocked(self):
        base = np.array([0.2, 0.9, 0.4, 0.6])
        p = np.stack([base * (1.0 + 1e-3 * f) for f in range(20)])
        p[19] = np.array([0.9, 0.2, 0.4, 0.6])  # one view of twenty (5 %) takes another pair
        reasons = self._call(p)
        self.assertTrue(any("prefetches the same leaves" in r for r in reasons))

    def test_a_top_set_that_differs_on_ten_percent_of_views_passes(self):
        base = np.array([0.2, 0.9, 0.4, 0.6])
        p = np.stack([base * (1.0 + 1e-3 * f) for f in range(20)])
        p[17:] = np.array([0.9, 0.2, 0.4, 0.6])  # three views of twenty (15 %)
        reasons = self._call(p)
        self.assertFalse(any("prefetches the same leaves" in r for r in reasons))

    def test_changes_nothing_beyond_the_baseline_is_blocked(self):
        p = self._ok_probs()
        crit = [4 if f % 2 else 0 for f in range(20)]
        reasons = self._call(p, crit=crit, lru=crit)
        self.assertTrue(any("changes nothing" in r for r in reasons))

    def test_prefetching_nothing_is_blocked(self):
        reasons = self._call(self._ok_probs(), pre=[0] * 20)
        self.assertTrue(any("prefetches nothing" in r for r in reasons))


class TestHitRateAndAblations(unittest.TestCase):
    def test_hit_rate_counts_prefetches_needed_in_the_horizon(self):
        targets = np.array([[True, False], [False, False], [False, True]])
        events = [(0, "critical", 0, 4), (0, "prefetch", 0, 4), (1, "prefetch", 1, 4)]
        count, rate = Q.prefetch_hit_rate(events, targets)
        self.assertEqual(count, 2)
        self.assertAlmostEqual(rate, 0.5)

    def test_hit_rate_is_nan_without_prefetches(self):
        count, rate = Q.prefetch_hit_rate([], np.zeros((1, 1), bool))
        self.assertEqual(count, 0)
        self.assertTrue(np.isnan(rate))

    def test_distance_rule_is_one_inside_and_falls_with_distance(self):
        cams = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
        box_min = np.array([[-1.0, -1.0, -1.0], [20.0, 0.0, 0.0]])
        box_max = np.array([[1.0, 1.0, 1.0], [21.0, 1.0, 1.0]])
        out = Q.distance_probs(cams, box_min, box_max, 1.0, chunk=1)
        self.assertEqual(out.shape, (2, 2))
        self.assertAlmostEqual(float(out[0, 0]), 1.0)  # camera inside the first box
        self.assertLess(float(out[0, 1]), float(out[0, 0]))
        self.assertAlmostEqual(float(out[1, 1]), 1.0 / (1.0 + 10.0))  # the near face of the box is 10 units from the camera

    def test_constant_arm_is_the_same_on_every_view(self):
        out = Q.constant_probs([0.1, 0.5], 3)
        self.assertEqual(out.shape, (3, 2))
        self.assertTrue((out == out[0]).all())


class TestSchedule(unittest.TestCase):
    def test_rows_per_frame_with_marker_rows(self):
        events = [(0, "critical", 0, 4), (2, "prefetch", 1, 4)]
        rows = Q.schedule_rows("p", events, [0, 0, 1])
        got = [(r["frame"], r["kind"], r["bytes"]) for r in rows]
        self.assertEqual(got, [(0, "critical", 4), (1, "critical", 0), (2, "critical", 0), (2, "prefetch", 4)])
        self.assertEqual({r["policy"] for r in rows}, {"p"})
        self.assertEqual([r["path"] for r in rows], [0, 0, 1, 1])


class TestConfig(unittest.TestCase):
    def test_settings_of_the_plan(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual(CFG["budget_fraction"], 0.5)
        self.assertEqual(CFG["prefetch_fraction"], 0.05)
        self.assertEqual((CFG["paths"], CFG["frames"], CFG["path_seed"]), (8, 240, 20261299))
        self.assertEqual(CFG["train_path_seed"], 20261298)
        self.assertEqual(CFG["horizon_frames"], 60)
        self.assertEqual(CFG["velocity_frames"], 4)

    def test_pins_are_empty_or_a_sha256(self):
        pins = [CFG["tool_sha256"], CFG["label_tool_sha256"], *CFG["pins"].values()]
        for want in pins:
            with self.subTest(pin=want):
                self.assertTrue(want == "" or re.fullmatch(r"[0-9a-f]{64}", want) is not None)

    def test_timing_settings(self):
        self.assertEqual(CFG["samples_per_span"], 64)
        self.assertGreaterEqual(CFG["samples_per_span"], 64)
        self.assertEqual(CFG["threads"], 8)
        self.assertGreater(CFG["max_hours"], 0)

    def test_source_runs_list_the_nine_group_tables(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)


class TestToolFormats(unittest.TestCase):
    """The flow's tool tokens against nosp_x105_prefetch.cpp (ParseArgs, kValueFlags, x105_schedule.hpp) and
    nosp::spatial::ReadPosesCsv. Text checks only: no binary is run."""

    def test_schedule_header_is_the_tools(self):
        self.assertIn('fieldnames=["frame", "path", "policy", "kind", "bytes"]', RUN_FLOW.read_text(encoding="utf-8"))

    def test_timing_flags_are_the_tools_value_flags(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for flag in ("--schedule", "--budget-bytes", "--warmup", "--repeats", "--order-seed", "--out"):
            with self.subTest(flag=flag):
                self.assertIn(f'"{flag}"', text)
        self.assertNotIn("G.header_problems", text)
        self.assertNotIn("G.read_draw_csv", text)

    def test_frames_csv_columns_are_the_tools_columns(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"critical_ns", "prefetch_ns",', text)
        self.assertIn('"critical_uploads", "prefetch_uploads")', text)
        self.assertIn("critical_uploads,prefetch_uploads", (IDEA / "cpp" / "src" / "nosp_x105_prefetch.cpp").read_text(
            encoding="utf-8"))

    def test_frames_header_keys_are_the_tools_keys(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"repeats", "samples_per_span")', text)
        self.assertIn("samples_per_span=%zu", (IDEA / "cpp" / "src" / "nosp_x105_prefetch.cpp").read_text(encoding="utf-8"))
        self.assertNotIn("adjacent_same_mesh", text)

    def test_poses_header_is_the_readers_prefix(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('POSES_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"', text)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), paths_stage(), labels_stage(), train_stage(), "
                      "schedule_stage(),\n          timing_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_unearned_pass_is_recorded_and_marked_not_withheld(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("PASS UNEARNED", text)
        self.assertNotIn('raise Incomplete("BLOCKED: PASS unearned', text)
        self.assertIn("note=note", text)

    def test_timing_is_critical_only_and_prefetch_is_issued_untimed(self):
        cpp = (IDEA / "cpp" / "src" / "nosp_x105_prefetch.cpp").read_text(encoding="utf-8")
        self.assertIn("IssueUploads(ring, source.data(), uploads.subspan(fs.prefBegin, fs.prefCount))", cpp)
        self.assertNotIn("TimeUploads(ring, source.data(), uploads.subspan(fs.prefBegin", cpp)

    def test_the_timing_bound_is_computed_in_labels(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        labels_part = text.split("def labels_stage()")[1].split("def train_stage()")[0]
        self.assertIn("timing_hours_estimate", labels_part)
        labels_part = text.split("def labels_stage()")[1].split("def train_stage()")[0]
        self.assertIn("frame_need_max_bytes", labels_part)
        schedule_part = text.split("def schedule_stage()")[1].split("def timing_stage()")[0]
        self.assertNotIn("Q.frame_need_bytes(needed, nb)", schedule_part)

    def test_core_draws_random_numbers_only_in_split_random_scores(self):
        # Rule 9: the random control arm's seeded draw lives in one split_ function; nowhere else in the core.
        text = CORE.read_text(encoding="utf-8")
        rest = text.split("def split_random_scores(")[0]
        self.assertNotIn("np.random", rest)
        self.assertNotIn("default_rng", rest)
        self.assertEqual(text.count("default_rng"), 1)

    def test_core_imports_no_torch_at_module_level(self):
        for line in CORE.read_text(encoding="utf-8").splitlines():
            self.assertFalse(line.startswith("import torch"))
            self.assertFalse(line.startswith("from torch"))


if __name__ == "__main__":
    unittest.main()
