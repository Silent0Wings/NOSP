"""
Idea 106: the gate, the config, the tile grid, the scene generators, the tile reference test, choose_tau on a hand case and
the stage list. Pure tests: no binaries are run, no training, no files are written.
Run: python -m unittest discover playground/106_tiled_light_lists/tests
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

import tiled_light_lists_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_tiled_light_lists.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x106_tiled_light_lists.cpp"
CFG = json.loads((IDEA / "configs" / "tiled_light_lists.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_gate_is_proposed(self):
        self.assertIn("PROPOSED 2026-11-13, not yet confirmed by the owner", Q.DECLARED)

    def test_holes_reported_only(self):
        self.assertIn("are reported only", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_are_declared_and_empty(self):
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")

    def test_scene_and_tiles(self):
        self.assertEqual((CFG["image"]["width"], CFG["image"]["height"], CFG["image"]["tile"]), (1024, 1024, 64))
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["budget"], 0.001)


class TestTiles(unittest.TestCase):
    def test_grid_is_16_by_16(self):
        rects = Q.tile_rects(1024, 1024, 64)
        self.assertEqual(rects.shape, (256, 4))
        np.testing.assert_array_equal(rects[0], [0, 0, 64, 64])
        np.testing.assert_array_equal(rects[17], [64, 64, 128, 128])

    def test_grid_rejects_a_partial_tile(self):
        with self.assertRaises(ValueError):
            Q.tile_rects(1000, 1024, 64)

    def test_reference_test_on_a_small_scene(self):
        cam = [0.0, 0.0, -5.0, 0.0, 0.0, 0.0, 60.0]
        lights = np.array([[0.0, 0.0, 0.0, 0.01], [100.0, 0.0, 0.0, 0.1], [0.0, 0.0, -20.0, 0.1]])
        inside = Q.reference_inside(cam, Q.tile_rects(), 1024, 1024, lights)
        self.assertEqual(inside.shape, (256, 3))
        self.assertTrue(inside[:, 0].any())
        self.assertFalse(inside[:, 1].any())
        self.assertFalse(inside[:, 2].any())


class TestScene(unittest.TestCase):
    def test_lights_are_fixed_by_the_seed(self):
        a = Q.split_lights(Q.SCENE_SEED, Q.LIGHTS, [0.0, 0.0, 0.0], 1.0)
        b = Q.split_lights(Q.SCENE_SEED, Q.LIGHTS, [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(a.shape, (Q.LIGHTS, 4))
        np.testing.assert_array_equal(a, b)
        self.assertTrue((a[:, 3] > 0.0).all())
        self.assertTrue((np.linalg.norm(a[:, :3], axis=1) <= 1.0 + 1e-6).all())

    def test_views_sit_on_the_shells(self):
        views = Q.split_views(Q.TRAIN_SEED, 50, [0.0, 0.0, 0.0], [2.0, 4.0, 8.0])
        self.assertEqual(views.shape, (50, 7))
        d = np.linalg.norm(views[:, :3], axis=1)
        self.assertTrue(np.isin(np.round(d, 6), [2.0, 4.0, 8.0]).all())

    def test_features_have_a_bias_and_unit_direction(self):
        cams = Q.split_views(Q.CALIB_SEED, 2, [0.0, 0.0, 0.0], [2.0, 4.0])
        feats = Q.tile_features(cams, Q.tile_rects(), 1024, 1024, [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(feats.shape, (2, 256, 7))
        np.testing.assert_allclose(feats[..., 6], 1.0)
        np.testing.assert_allclose(np.linalg.norm(feats[..., :3], axis=2), 1.0, atol=1e-5)

    def test_camera_at_the_centre_is_refused(self):
        with self.assertRaises(ValueError):
            Q.tile_features(np.array([[0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 45.0]]), Q.tile_rects(), 1024, 1024, [0.0, 0.0, 0.0], 1.0)


class TestThreshold(unittest.TestCase):
    def test_hand_case(self):
        probs = np.array([[[0.1, 0.2, 0.3, 0.4]]])
        visible = np.ones_like(probs, bool)
        # With budget 0.5 of 4 visible pairs, at most 2 may fall below tau: tau 0.3 drops exactly the 0.1 and 0.2 pairs.
        self.assertAlmostEqual(Q.choose_tau(probs, visible, 0.5), 0.3)
        # With budget 0 nothing may fall below tau: the largest tau is the smallest visible probability.
        self.assertAlmostEqual(Q.choose_tau(probs, visible, 0.0), 0.1)

    def test_no_visible_pair(self):
        probs = np.array([[[0.1, 0.9]]])
        self.assertAlmostEqual(Q.choose_tau(probs, np.zeros_like(probs, bool), 0.001), 0.9)

    def test_negative_budget_is_refused(self):
        probs = np.zeros((1, 1, 2))
        with self.assertRaises(ValueError):
            Q.choose_tau(probs, np.ones_like(probs, bool), -0.1)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), calibrate_stage(), "
                      "probs_stage(), time_stage(),", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_culls_and_writes_the_outputs(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("CullBaseline", "CullLearned", "--mode", "_lights.csv", "_labels.bin", "steady_clock"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
