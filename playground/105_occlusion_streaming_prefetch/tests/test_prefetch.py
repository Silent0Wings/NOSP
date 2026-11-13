"""
Idea 105: the gate, the node bytes, the cache simulation, the targets, the features, the schedule rows, the config and the
stage list. Pure tests: no binary, no torch, no other idea's module is imported (the flow is read as text, and the pinned
files are hashed).
Run: python -m unittest discover playground/105_occlusion_streaming_prefetch/tests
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
        self.assertIn("Holes are reported only", Q.GATE)

    def test_declared_by_the_owner(self):
        self.assertTrue(Q.DECLARED.startswith("Gate declared 2026-11-13 by the owner in the goal (round 50)"))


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
        self.assertEqual(res["prefetched"].tolist(), [4, 0])

    def test_prefetch_never_exceeds_its_bytes_per_frame(self):
        needed = np.zeros((2, 4), bool)
        probs = np.ones((2, 4))
        res = Q.simulate(needed, probs, [4, 4, 4, 4], 16, 8, "learned_prefetch")
        self.assertTrue((res["prefetched"] <= 8).all())
        self.assertTrue((res["resident"] <= 16).all())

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
        self.assertEqual(CFG["budget_fraction"], 0.25)
        self.assertEqual(CFG["prefetch_fraction"], 0.05)
        self.assertEqual((CFG["paths"], CFG["frames"], CFG["path_seed"]), (8, 240, 20261299))
        self.assertEqual(CFG["train_path_seed"], 20261298)
        self.assertEqual(CFG["horizon_frames"], 60)
        self.assertEqual(CFG["velocity_frames"], 4)

    def test_pins_empty_until_the_main_session_fills_them(self):
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")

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
        self.assertIn('FRAMES_COLUMNS = ("frame", "path", "policy", "critical_bytes", "prefetch_bytes", "critical_ns", '
                      '"prefetch_ns")', text)

    def test_frames_header_keys_are_the_tools_keys(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('FRAMES_HEADER_KEYS = ("renderer", "vendor", "power_start", "power_end", "order_seed", "warmup", '
                      '"repeats")', text)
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

    def test_core_draws_no_random_numbers(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("np.random", text)
        self.assertNotIn("default_rng", text)

    def test_core_imports_no_torch_at_module_level(self):
        for line in CORE.read_text(encoding="utf-8").splitlines():
            self.assertFalse(line.startswith("import torch"))
            self.assertFalse(line.startswith("from torch"))


if __name__ == "__main__":
    unittest.main()
