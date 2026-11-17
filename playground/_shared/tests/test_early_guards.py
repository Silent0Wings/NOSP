"""
playground/_shared/early_guards.py: the cheap guards run before a timed draw, and the batched-inference helpers. Pure: numpy
only; ideas 121's and 114's guard modules are loaded by path (read, never edited) to check that the shared copies decide the
same way. Run: python -m pytest -q playground/_shared/tests/test_early_guards.py
"""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

import numpy as np

SHARED = Path(__file__).resolve().parents[1]
PLAYGROUND = SHARED.parent
sys.path.insert(0, str(SHARED))

import early_guards as EG  # noqa: E402


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _masks():
    """Deterministic (views, G) drawn masks covering each degenerate branch and a healthy one, with their removable flags."""
    rem = np.array([True, True, False, True])
    varied = np.array([[1, 0, 1, 1], [0, 1, 1, 0], [1, 1, 1, 0], [0, 0, 1, 1]], bool)
    top_heavy = np.array([[1, 0, 1, 0]] * 19 + [[0, 1, 1, 0]], bool)  # 95 % on one mask
    ninety = np.array([[1, 0, 1, 0]] * 9 + [[0, 1, 1, 0]], bool)  # exactly 90 %: not "more than"
    return rem, {
        "complement": np.tile(~rem, (3, 1)),
        "all": np.ones((3, 4), bool),
        "none": np.zeros((3, 4), bool),
        "same": np.tile(np.array([1, 0, 1, 1], bool), (5, 1)),
        "top_heavy": top_heavy,
        "ninety": ninety,
        "varied": varied,
    }


class TestDegenerate(unittest.TestCase):
    def test_each_branch(self):
        rem, masks = _masks()
        self.assertIn("complement", EG.degenerate_reason(masks["complement"], rem))
        self.assertIn("keeps or drops everything (share drawn 1)", EG.degenerate_reason(masks["all"], rem))
        self.assertIn("share drawn 0", EG.degenerate_reason(masks["none"], rem))
        self.assertIn("same on every view", EG.degenerate_reason(masks["same"], rem))
        self.assertIn("more than 90 %", EG.degenerate_reason(masks["top_heavy"], rem))
        self.assertEqual(EG.degenerate_reason(masks["ninety"], rem), "")
        self.assertEqual(EG.degenerate_reason(masks["varied"], rem), "")

    def test_top_mask_share(self):
        rem, masks = _masks()
        self.assertAlmostEqual(EG.top_mask_share(masks["top_heavy"]), 0.95)
        self.assertAlmostEqual(EG.top_mask_share(masks["varied"]), 0.25)
        self.assertEqual(EG.top_mask_share(masks["same"]), 1.0)

    def test_shape_errors(self):
        with self.assertRaises(ValueError):
            EG.degenerate_reason(np.zeros((0, 4), bool), np.ones(4, bool))
        with self.assertRaises(ValueError):
            EG.degenerate_reason(np.zeros((2, 3), bool), np.ones(4, bool))

    def test_same_decision_as_idea_121(self):
        mc = PLAYGROUND / "121_occlusion_cell_mask_one_mesh" / "scripts" / "mask_core.py"
        if not mc.is_file():
            self.skipTest("idea 121 is not in this checkout")
        M = _load("idea121_mask_core_for_early_guards", mc)
        rem, masks = _masks()
        for name, m in masks.items():
            with self.subTest(mask=name):
                self.assertEqual(bool(EG.degenerate_reason(m, rem)), bool(M.degenerate_reason(m, rem)))


class TestHoles(unittest.TestCase):
    def test_hole_shares(self):
        vis = np.array([[1, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0]], bool)
        drawn = np.array([[1, 0, 1, 1], [1, 1, 1, 1], [0, 0, 0, 0]], bool)
        pooled, worst = EG.hole_shares(vis, drawn)
        self.assertAlmostEqual(pooled, 1.0 / 3.0)
        self.assertAlmostEqual(worst, 0.5)
        self.assertEqual(EG.hole_shares(np.zeros((2, 3), bool), np.zeros((2, 3), bool)), (0.0, 0.0))
        with self.assertRaises(ValueError):
            EG.hole_shares(vis, drawn[:, :3])

    def test_same_hole_shares_as_idea_121(self):
        mc = PLAYGROUND / "121_occlusion_cell_mask_one_mesh" / "scripts" / "mask_core.py"
        if not mc.is_file():
            self.skipTest("idea 121 is not in this checkout")
        M = _load("idea121_mask_core_for_early_guards_holes", mc)
        vis = np.array([[1, 1, 0, 1], [1, 0, 1, 0], [0, 1, 1, 1]], bool)
        drawn = np.array([[1, 0, 1, 1], [0, 1, 1, 1], [1, 1, 0, 0]], bool)
        self.assertEqual(EG.hole_shares(vis, drawn), M.hole_shares(vis, drawn))

    def test_budget(self):
        self.assertEqual(EG.hole_budget_problem(0.001, 0.001), "")
        self.assertIn("above", EG.hole_budget_problem(0.0011, 0.001))
        self.assertEqual(EG.hole_budget_problem(0.0011, 0.001, slack=0.0002), "")
        self.assertIn("above 2 x", EG.hole_budget_problem(0.0021, 0.001, factor=2.0))
        with self.assertRaises(ValueError):
            EG.hole_budget_problem(0.0, -1.0)


class TestFlipFloor(unittest.TestCase):
    def test_floor(self):
        self.assertEqual(EG.flip_floor_problem([1, 1, 1], [10, 10, 10], 0.01, 0.9), "")
        self.assertIn("pooled share", EG.flip_floor_problem([0, 0, 1], [10, 10, 10], 0.01, 0.9))  # 33 % of views non-zero
        self.assertIn("no opportunity", EG.flip_floor_problem([0, 0], [0, 0], 0.01, 0.9))
        with self.assertRaises(ValueError):
            EG.flip_floor_problem([], [], 0.01, 0.9)

    def test_same_decision_as_idea_114(self):
        core = PLAYGROUND / "114_pick_ray_first_node" / "scripts" / "pick_ray_first_node_core.py"
        if not core.is_file():
            self.skipTest("idea 114 is not in this checkout")
        C = _load("idea114_core_for_early_guards", core)
        cases = [([1, 1, 1], [10, 10, 10]), ([0, 0, 1], [10, 10, 10]), ([0, 0, 0], [0, 0, 0]),
                 ([5, 0, 3, 2, 1, 1, 1, 1, 1, 1], [9, 9, 9, 9, 9, 9, 9, 9, 9, 9]), ([1] * 10, [200] * 10)]
        for flips, both in cases:
            rows = [{"arm": "net", "view": str(v), "order_flips": str(f), "both_hit": str(b)}
                    for v, (f, b) in enumerate(zip(flips, both))]
            with self.subTest(flips=flips):
                ours = EG.flip_floor_problem(flips, both, C.FLIP_SHARE_FLOOR, C.FLIP_VIEW_SHARE_MIN)
                theirs = C.flip_share_problem(rows, "net", list(range(len(flips))))
                self.assertEqual(bool(ours), theirs is not None)


class TestTiers(unittest.TestCase):
    def test_shortfall(self):
        tiers = {"a1": "T100k", "a2": "T100k", "b1": "T250k"}
        self.assertEqual(EG.tier_shortfall_problem(tiers, ["T100k"], 2), "")
        self.assertIn("T250k: 1 of 2", EG.tier_shortfall_problem(tiers, ["T100k", "T250k"], 2))
        self.assertIn("T500k: 0 of 1 merged meshes kept (none)", EG.tier_shortfall_problem(tiers, ["T500k"], 1))


class TestBatching(unittest.TestCase):
    def test_sample_rows(self):
        self.assertEqual(EG.sample_rows(5, 32).tolist(), [0, 1, 2, 3, 4])
        s = EG.sample_rows(108, 32)
        self.assertEqual(s.size, 32)
        self.assertEqual((int(s[0]), int(s[-1])), (0, 107))
        self.assertTrue((np.diff(s) > 0).all())
        self.assertEqual(EG.sample_rows(108, 32).tolist(), s.tolist())  # deterministic
        with self.assertRaises(ValueError):
            EG.sample_rows(0, 3)

    def test_near_threshold(self):
        p = np.array([[0.1, 0.5], [0.3, 0.50001], [0.9, 0.2]])
        self.assertEqual(EG.near_threshold_views(p, 0.5, 1e-4).tolist(), [True, True, False])
        self.assertEqual(EG.near_threshold_views(p, 0.5, 0.0).tolist(), [True, False, False])

    def test_batch_mismatch(self):
        b = np.arange(12, dtype=np.float32).reshape(4, 3)
        pos = np.array([0, 3])
        self.assertEqual(EG.batch_mismatch(b, b[pos], pos), "")
        off = b[pos].copy()
        off[1, 2] += 1e-3
        self.assertIn("view position 3", EG.batch_mismatch(b, off, pos))
        self.assertEqual(EG.batch_mismatch(b, off, pos, atol=1e-2), "")
        with self.assertRaises(ValueError):
            EG.batch_mismatch(b, b[:1], pos)

    def test_latency_summary(self):
        s = EG.latency_summary([1e-6, 2e-6, 3e-6, 4e-6, 100e-6])
        self.assertAlmostEqual(s["p50_us"], 3.0)
        self.assertGreater(s["p95_us"], s["p50_us"])
        self.assertEqual(s["calls"], 5)
        with self.assertRaises(ValueError):
            EG.latency_summary([])

    def test_threads_from_env(self):
        old = os.environ.pop("NOSP_ORT_THREADS", None)
        try:
            self.assertEqual(EG.ort_threads_from_env(), 1)
            os.environ["NOSP_ORT_THREADS"] = "6"
            self.assertEqual(EG.ort_threads_from_env(), 6)
            os.environ["NOSP_ORT_THREADS"] = "0"
            self.assertEqual(EG.ort_threads_from_env(), 1)
            os.environ["NOSP_ORT_THREADS"] = "x"
            with self.assertRaises(ValueError):
                EG.ort_threads_from_env()
        finally:
            os.environ.pop("NOSP_ORT_THREADS", None)
            if old is not None:
                os.environ["NOSP_ORT_THREADS"] = old

    def test_module_is_pure(self):
        text = (SHARED / "early_guards.py").read_text(encoding="utf-8")
        for banned in ("np.random", "import random", "subprocess", "onnxruntime", "torch"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()
