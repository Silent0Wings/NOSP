"""Idea 145: the pure rules of table_live_core (mask conversion, frame cost, the faster live baseline, the gate spec) and
the flow's wiring (stages, config pins, view slicing). No GPU, no tool run."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import table_live_core as T  # noqa: E402


class MaskTests(unittest.TestCase):
    def test_keep_is_the_complement_of_remove(self):
        remove = np.asarray([1, 0, 0, 1, 1, 0], np.uint8)
        keep = T.keep_from_remove(remove, 2, 3)
        self.assertEqual(keep.tolist(), [[0, 1, 1], [0, 0, 1]])
        self.assertEqual(keep.dtype, np.uint8)

    def test_wrong_size_or_bytes_are_rejected(self):
        with self.assertRaises(ValueError):
            T.keep_from_remove(np.zeros(5, np.uint8), 2, 3)
        with self.assertRaises(ValueError):
            T.keep_from_remove(np.asarray([0, 2, 0, 0, 0, 0], np.uint8), 2, 3)


class FrameCostTests(unittest.TestCase):
    def test_max_of_gpu_and_cpu_plus_decision(self):
        cost = T.frame_cost([10.0, 50.0], [30.0, 20.0], 5.0)
        self.assertEqual(cost.tolist(), [35.0, 55.0])

    def test_bad_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            T.frame_cost([1.0], [1.0, 2.0])
        with self.assertRaises(ValueError):
            T.frame_cost([1.0], [1.0], -1.0)
        with self.assertRaises(ValueError):
            T.frame_cost([0.0], [0.0])
        with self.assertRaises(ValueError):
            T.frame_cost([float("nan")], [1.0])

    def test_faster_live_takes_the_smaller_total(self):
        self.assertEqual(T.faster_live({"live": np.asarray([5.0, 5.0]), "live16": np.asarray([3.0, 4.0])}), "live16")
        self.assertEqual(T.faster_live({"live": np.asarray([3.0]), "live16": np.asarray([3.0])}), "live")

    def test_pct_faster_words(self):
        self.assertEqual(T.pct_faster(0.8), "20.0 % faster")
        self.assertEqual(T.pct_faster(1.05), "5.0 % slower")
        self.assertEqual(T.pct_faster(float("nan")), "n/a")


class GateTests(unittest.TestCase):
    def test_every_tier_must_be_below_one(self):
        ok = {"unit": "T100k", "median_ratio_vs_live": 0.5, "ci_upper_vs_live": 0.6}
        bad = {"unit": "T250k", "median_ratio_vs_live": 0.9, "ci_upper_vs_live": 1.01}
        self.assertTrue(T.GATE_SPEC.unit_passes(ok))
        self.assertFalse(T.GATE_SPEC.unit_passes(bad))
        res = T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k"), bad], expected=3)
        self.assertEqual(res.verdict, "FAIL")
        res = T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k"), dict(ok, unit="T500k")], expected=3)
        self.assertEqual(res.verdict, "PASS")

    def test_arm_names_cover_both_live_cullers_and_every_seed(self):
        names = T.arm_names([1337, 7])
        for a in ("full", "full_b", "live", "live16", "table_seed1337", "table_seed7", "net_seed1337", "net_seed7"):
            self.assertIn(a, names)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual([t.split("=")[0] for t in T.LIVE_TOKENS], list(T.LIVE_ARMS))


class ConfigTests(unittest.TestCase):
    def test_config_pins_every_input_and_fixes_the_run(self):
        cfg = json.loads((IDEA / "configs" / "table_vs_live.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(cfg["seeds"]), [7, 1337, 2024])
        self.assertTrue(all(len(v) == 64 for v in cfg["pins"].values()), "every input pin is filled")
        for mesh in ("T100k_1", "T500k_3"):
            for s in cfg["seeds"]:
                self.assertTrue(any(f"idea100__{mesh}__seed{s}/host_tool/bucket_viewmask.bin" in k for k in cfg["pins"]))
        self.assertGreater(cfg["draws"], cfg["live_draws"])
        self.assertEqual(cfg["aa_ratio_max"], 0.0025)
        self.assertEqual(cfg["aa_half_width_max"], 0.005)


if __name__ == "__main__":
    unittest.main()
