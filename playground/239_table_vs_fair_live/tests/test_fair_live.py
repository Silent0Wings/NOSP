"""Idea 239: the rules of fair_live_core (live_prev rows, holes, mask file checks, the validity gate), the config's pins
and stage estimates, and static rules for the idea's files (no em dash, no banned word). No GPU, no tool run."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import fair_live_core as FL  # noqa: E402

BANNED_WORD = "ag" + "ent"  # written this way so this file does not contain the word itself
EM_DASH = chr(0x2014)


class PreviousViewTests(unittest.TestCase):
    def test_row_k_is_the_visible_set_of_view_k_minus_one(self):
        vis = np.asarray([[1, 0, 0], [0, 1, 0], [1, 1, 0]], np.uint8)
        prev = FL.previous_view_mask(vis)
        self.assertEqual(prev.tolist(), [[1, 0, 0], [1, 0, 0], [0, 1, 0]])
        self.assertEqual(prev.dtype, np.uint8)

    def test_first_view_uses_its_own_row(self):
        vis = np.asarray([[0, 1], [1, 0]], np.uint8)
        self.assertEqual(FL.previous_view_mask(vis)[0].tolist(), [0, 1])

    def test_single_view_is_its_own_previous(self):
        vis = np.asarray([[1, 0, 1]], np.uint8)
        self.assertEqual(FL.previous_view_mask(vis).tolist(), [[1, 0, 1]])

    def test_bad_shape_is_rejected(self):
        with self.assertRaises(ValueError):
            FL.previous_view_mask(np.zeros((0, 3), np.uint8))
        with self.assertRaises(ValueError):
            FL.previous_view_mask(np.zeros(3, np.uint8))


class HolesTests(unittest.TestCase):
    def test_holes_are_visible_now_and_not_before(self):
        vis = np.asarray([[1, 1, 0, 0], [1, 0, 1, 0], [0, 1, 1, 1]], np.uint8)
        holes = FL.holes_per_view(vis)
        # view 0: no previous view (own row) -> 0; view 1: group 2 is new -> 1; view 2: groups 1 and 3 are new -> 2
        self.assertEqual(holes.tolist(), [0, 1, 2])
        self.assertEqual(holes.dtype, np.int64)

    def test_no_holes_when_the_set_only_shrinks(self):
        vis = np.asarray([[1, 1, 1], [1, 0, 0], [0, 0, 0]], np.uint8)
        self.assertEqual(FL.holes_per_view(vis).tolist(), [0, 0, 0])


class FileCheckTests(unittest.TestCase):
    def test_groups_from_the_file_size(self):
        self.assertEqual(FL.groups_of(108 * 1464, 108), 1464)
        with self.assertRaises(ValueError):
            FL.groups_of(10, 3)

    def test_bits_must_be_zero_or_one_and_the_right_size(self):
        ok = FL.check_bits(np.asarray([0, 1, 1, 0], np.uint8), 2, 2)
        self.assertEqual(ok.tolist(), [[0, 1], [1, 0]])
        with self.assertRaises(ValueError):
            FL.check_bits(np.asarray([0, 2, 1, 0], np.uint8), 2, 2)
        with self.assertRaises(ValueError):
            FL.check_bits(np.zeros(5, np.uint8), 2, 2)


class GateTests(unittest.TestCase):
    def row(self, unit, dev, half):
        return {"unit": unit, "aa_abs_dev": dev, "aa_half_width": half}

    def test_every_mesh_must_hold_the_validity_lines(self):
        ok = [self.row("T100k_1", 1e-4, 1e-4), self.row("T250k_1", 2e-3, 4e-3), self.row("T500k_1", 0.0, 0.0)]
        self.assertEqual(FL.GATE_SPEC.evaluate(ok, expected=3).verdict, "PASS")
        bad = ok[:2] + [self.row("T500k_1", 0.01, 0.0)]
        self.assertEqual(FL.GATE_SPEC.evaluate(bad, expected=3).verdict, "FAIL")

    def test_nan_never_passes(self):
        rows = [self.row("T100k_1", float("nan"), 0.0)]
        self.assertEqual(FL.GATE_SPEC.evaluate(rows, expected=1).verdict, "FAIL")

    def test_quantifier_phrase_is_quoted_in_the_gate(self):
        self.assertIn(FL.GATE_SPEC.quantifier_phrase, FL.GATE)
        self.assertEqual(FL.GATE_SPEC.quantifier, "every")
        self.assertEqual(FL.GATE_SPEC.unit, "mesh")

    def test_arms_are_the_four_timed_arms_plus_the_pair(self):
        self.assertEqual(set(FL.ARMS), {"full", "full_b", "live", "live16", "live_prev", "table"})
        self.assertEqual([t.split("=")[0] for t in FL.LIVE_TOKENS], [FL.LIVE, FL.LIVE16])


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((IDEA / "configs" / "table_vs_live_fair.json").read_text(encoding="utf-8"))

    def test_three_meshes_and_a_deciding_seed_for_each(self):
        self.assertEqual(self.cfg["meshes"], ["T100k_1", "T250k_1", "T500k_1"])
        for m in self.cfg["meshes"]:
            self.assertIn(self.cfg["deciding_seed"][m], self.cfg["seeds"])

    def test_pins_are_filled_sha256_and_cover_each_input(self):
        pins = self.cfg["pins"]
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in pins.values()))
        self.assertIn(self.cfg["tool"], pins)
        self.assertEqual(pins[self.cfg["tool"]], self.cfg["tool_sha256"])
        for m in self.cfg["meshes"]:
            base = f"playground/_output/145_table_vs_live_occlusion/full/"
            self.assertIn(f"{base}04_timing/{m}/run_visible_live.bin", pins)
            self.assertIn(f"{base}03_masks/{m}/table_seed{self.cfg['deciding_seed'][m]}.bin", pins)

    def test_run_settings_are_idea_145s(self):
        self.assertEqual((self.cfg["warmup"], self.cfg["repeats"], self.cfg["draws"], self.cfg["live_draws"]),
                         (5, 20, 512, 16))
        self.assertEqual(self.cfg["order_seed"], 20261450)
        self.assertEqual(self.cfg["aa_ratio_max"], 0.0025)
        self.assertEqual(self.cfg["aa_half_width_max"], 0.005)

    def test_stage_estimates_and_timeouts(self):
        stages = self.cfg["stages"]
        self.assertEqual(list(stages), ["source", "masks", "holes", "timing", "summary"])
        for name, st in stages.items():
            self.assertIn(st["device"], ("cpu", "gpu"))
            self.assertGreater(st["timeout_seconds"], st["estimate_seconds"])
            if name != "timing":
                self.assertGreaterEqual(st["timeout_seconds"], 2 * st["estimate_seconds"] - 1)
        self.assertLessEqual(stages["timing"]["timeout_seconds"], 45 * 60)
        total = sum(st["estimate_seconds"] for st in stages.values())
        self.assertEqual(total, self.cfg["total_estimate_seconds"])


class StaticTests(unittest.TestCase):
    def test_no_em_dash_and_no_banned_word_in_the_idea_files(self):
        files = [p for p in IDEA.rglob("*") if p.is_file() and p.suffix in {".py", ".md", ".json", ".bat"}
                 and "__pycache__" not in p.parts]
        self.assertTrue(files)
        for p in files:
            text = p.read_text(encoding="utf-8")
            self.assertNotIn(EM_DASH, text, p.name)
            self.assertIsNone(re.search(rf"\b{BANNED_WORD}", text, re.IGNORECASE), p.name)


if __name__ == "__main__":
    unittest.main()
