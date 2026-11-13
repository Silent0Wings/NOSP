"""
Idea 112: the gate, the config keys, the baseline and learned orders, the switch count, the training target, the pair
features and the stage list. Pure tests only: no binary is run, no torch is imported, no GPU is used.
Run: python -m unittest discover playground/112_state_sort_order/tests
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import state_sort_order_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_state_sort_order.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x112_state_sort_order.cpp"
ORDER_HDR = IDEA / "cpp" / "src" / "x112_order.hpp"
CFG = json.loads((IDEA / "configs" / "state_sort_order.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_marked_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("not yet confirmed by the owner", Q.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_statesort", "ci_upper_vs_statesort"})

    def test_correctness_reported_only(self):
        self.assertIn("reported only", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_are_declared_and_empty(self):
        # Empty pins end the flow INCOMPLETE until the main session fills them after the build (plan section 4).
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")
        for run in CFG["source_runs"].values():
            self.assertEqual(run["state_sha256"], "")
            for rel, want in run["input_pins"].items():
                with self.subTest(rel=rel):
                    self.assertEqual(want, "")

    def test_recipe(self):
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (512, 5, 20, 20261112))
        self.assertEqual(CFG["train_seeds"], [1337, 2024, 7])

    def test_features_match_config_widths(self):
        self.assertEqual(len(CFG["train"]["hidden"]), 3)
        self.assertEqual(Q.FEATURES, 10)


class TestMaterials(unittest.TestCase):
    def test_deterministic_and_in_range(self):
        a = Q.split_materials(50, 2, 6, 32, 20261112)
        b = Q.split_materials(50, 2, 6, 32, 20261112)
        np.testing.assert_array_equal(a[0], b[0])
        np.testing.assert_array_equal(a[1], b[1])
        self.assertTrue(((a[0] >= 0) & (a[0] < 6)).all())
        self.assertTrue(((a[1] >= 0) & (a[1] < 32)).all())

    def test_meshes_differ(self):
        a = Q.split_materials(50, 0, 6, 32, 20261112)
        b = Q.split_materials(50, 1, 6, 32, 20261112)
        self.assertFalse(np.array_equal(a[1], b[1]))

    def test_rejects_empty(self):
        with self.assertRaises(ValueError):
            Q.split_materials(0, 0, 6, 32, 1)


class TestOrders(unittest.TestCase):
    shader = np.array([1, 0, 1, 0])
    texture = np.array([0, 0, 1, 0])
    distance = np.array([0.5, 0.2, 0.1, 0.9])

    def test_state_sort_hand_case(self):
        order = Q.state_sort_order(np.arange(4), self.shader, self.texture, self.distance)
        np.testing.assert_array_equal(order, [1, 3, 0, 2])

    def test_state_sort_uses_only_the_draw_set(self):
        order = Q.state_sort_order(np.array([0, 2]), self.shader, self.texture, self.distance)
        np.testing.assert_array_equal(order, [0, 2])

    def test_learned_order_ties_by_index(self):
        keys = np.array([0.9, 0.1, 0.5, 0.1])
        np.testing.assert_array_equal(Q.learned_order(np.arange(4), keys), [1, 3, 2, 0])

    def test_learned_order_rejects_nan(self):
        with self.assertRaises(ValueError):
            Q.learned_order(np.arange(2), np.array([np.nan, 0.0]))

    def test_switches(self):
        self.assertEqual(Q.count_switches([1, 3, 0, 2], self.shader, self.texture), 2)
        self.assertEqual(Q.count_switches([0], self.shader, self.texture), 0)


class TestTarget(unittest.TestCase):
    def test_oracle_hand_case(self):
        depth = np.array([0.10, 0.12, np.inf, 0.50])
        shader = np.array([1, 0, 0, 0])
        texture = np.zeros(4, np.int64)
        rank = Q.oracle_order(depth, shader, texture, 0.05)
        # Window one: groups 0 and 1 (depths 0.10 and 0.12), sorted by shader, so 1 then 0; window two: 3; hidden: 2.
        np.testing.assert_array_equal(rank, [1, 0, 3, 2])

    def test_zero_window_is_depth_order(self):
        depth = np.array([0.3, 0.1, 0.2])
        rank = Q.oracle_order(depth, np.zeros(3, np.int64), np.zeros(3, np.int64), 0.0)
        np.testing.assert_array_equal(rank, [2, 0, 1])

    def test_rank_targets_are_normalised(self):
        depth = np.array([[0.1, 0.2, 0.3], [0.3, 0.2, 0.1]])
        y = Q.rank_targets(depth, np.zeros(3, np.int64), np.zeros(3, np.int64), 0.0)
        self.assertEqual(y.dtype, np.float32)
        self.assertEqual(y.shape, (2, 3))
        self.assertTrue(((y >= 0.0) & (y <= 1.0)).all())

    def test_bad_window(self):
        with self.assertRaises(ValueError):
            Q.oracle_order(np.array([0.1]), np.zeros(1, np.int64), np.zeros(1, np.int64), -1.0)


class TestFeatures(unittest.TestCase):
    def test_hand_case(self):
        f = Q.pair_features(camera=[0.0, 0.0, 10.0], centroids=[[0.0, 0.0, 0.0]], normals=[[0.0, 0.0, 1.0]],
                            triangles=[9], shader=[0], texture=[0], rig_centre=[0.0, 0.0, 0.0], unit_radius=1.0,
                            shaders=6, textures=32)
        self.assertEqual(f.shape, (1, Q.FEATURES))
        self.assertEqual(f.dtype, np.float32)
        want = [0.0, 0.0, 1.0, np.log(10.0), 1.0, np.log(10.0), 1.0, 0.0, 0.0, np.log1p(9.0) / 10.0]
        np.testing.assert_allclose(f[0], want, rtol=1e-6, atol=1e-6)

    def test_camera_at_rig_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.pair_features([0.0, 0.0, 0.0], [[1.0, 0.0, 0.0]], [[0.0, 0.0, 1.0]], [1], [0], [0], [0.0, 0.0, 0.0], 1.0,
                            6, 32)

    def test_camera_on_a_centroid_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.pair_features([0.0, 0.0, 5.0], [[0.0, 0.0, 5.0]], [[0.0, 0.0, 1.0]], [1], [0], [0], [0.0, 0.0, 0.0], 1.0,
                            6, 32)


class TestDiff(unittest.TestCase):
    def test_counts_pixels_not_channels(self):
        a = np.zeros((2, 2, 3), np.uint8)
        b = a.copy()
        b[0, 0, 1] = 5
        b[1, 1, :] = 9
        self.assertEqual(Q.diff_pixels(a, b), 2)

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.diff_pixels(np.zeros((2, 2)), np.zeros((2, 3)))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), orders_stage(), "
                      "timing_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_arms_and_depth_mode(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "--arm", "--draws", "--state", "_order.csv", "_depth.bin"):
            self.assertIn(needle, text)
        self.assertIn("ParseArmSpec", text)
        self.assertIn("ReadBinary", ORDER_HDR.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
