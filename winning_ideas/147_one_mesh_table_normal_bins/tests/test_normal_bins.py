"""Idea 147: the pure rules of normal_bins_core (mask conversion, frame cost, arm names and tokens, the gate spec), the
config (pins, bin settings), the flow's shape (stage list, no run) and, when the tool is built, its --self-check (bin
assignment, cone test, range merge, conservative-ness on a built-in mesh). No GPU, no window, no timing, no flow run."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import normal_bins_core as T  # noqa: E402

CFG = json.loads((IDEA / "configs" / "table_normal_bins.json").read_text(encoding="utf-8"))


class MaskTests(unittest.TestCase):
    def test_keep_is_the_complement_of_remove(self):
        keep = T.keep_from_remove(np.asarray([1, 0, 0, 1, 1, 0], np.uint8), 2, 3)
        self.assertEqual(keep.tolist(), [[0, 1, 1], [0, 0, 1]])
        self.assertEqual(keep.dtype, np.uint8)

    def test_wrong_size_or_bytes_are_rejected(self):
        with self.assertRaises(ValueError):
            T.keep_from_remove(np.zeros(5, np.uint8), 2, 3)
        with self.assertRaises(ValueError):
            T.keep_from_remove(np.asarray([0, 2, 0, 0, 0, 0], np.uint8), 2, 3)


class FrameCostTests(unittest.TestCase):
    def test_max_of_gpu_and_cpu_plus_decision(self):
        self.assertEqual(T.frame_cost([10.0, 50.0], [30.0, 20.0], 5.0).tolist(), [35.0, 55.0])

    def test_the_cpu_side_counts_when_it_is_the_slower_one(self):
        # The bin tests run on the render thread: when they take longer than the GPU draw, they are the frame.
        self.assertEqual(T.frame_cost([10.0], [40.0], 55.0).tolist(), [95.0])

    def test_preparation_time_is_added_per_view(self):
        cost = T.frame_cost([10.0, 50.0], [30.0, 20.0], 0.0, [1000.0, 2000.0])
        self.assertEqual(cost.tolist(), [1030.0, 2050.0])
        self.assertEqual(T.frame_cost([10.0], [5.0], 0.0, 7.0).tolist(), [17.0])

    def test_bad_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            T.frame_cost([1.0], [1.0, 2.0])
        with self.assertRaises(ValueError):
            T.frame_cost([1.0], [1.0], -1.0)
        with self.assertRaises(ValueError):
            T.frame_cost([0.0], [0.0])
        with self.assertRaises(ValueError):
            T.frame_cost([float("nan")], [1.0])
        with self.assertRaises(ValueError):
            T.frame_cost([1.0], [1.0], 0.0, [-1.0])
        with self.assertRaises(ValueError):
            T.frame_cost([1.0, 2.0], [1.0, 2.0], 0.0, [1.0])

    def test_pct_faster_words(self):
        self.assertEqual(T.pct_faster(0.8), "20.0 % faster")
        self.assertEqual(T.pct_faster(1.05), "5.0 % slower")
        self.assertEqual(T.pct_faster(float("nan")), "n/a")


class ArmTests(unittest.TestCase):
    def test_arm_names_cover_every_seed_once(self):
        names = T.arm_names([1337, 7])
        for a in ("full", "full_b", "table_seed1337", "table_seed7", "table_bins_seed1337", "table_bins_seed7",
                  "cpu_backface"):
            self.assertIn(a, names)
        self.assertEqual(len(names), len(set(names)))

    def test_tokens_put_the_table_and_the_bins_arm_on_the_same_mask(self):
        tokens = T.arm_tokens([1337, 7], {"1337": "C:/m/a.bin", "7": "C:/m/b.bin"})
        self.assertEqual(tokens, ["table_seed1337=mask:C:/m/a.bin", "table_seed7=mask:C:/m/b.bin",
                                  "table_bins_seed1337=bins:C:/m/a.bin", "table_bins_seed7=bins:C:/m/b.bin",
                                  "cpu_backface=backface_point"])
        # The tool's arm names are exactly the flow's (the tool adds full and full_b itself).
        self.assertEqual(["full", "full_b", *[t.split("=")[0] for t in tokens]], T.arm_names([1337, 7]))
        with self.assertRaises(KeyError):
            T.arm_tokens([1], {})

    def test_a_table_arm_name_is_never_read_as_a_bins_arm(self):
        self.assertFalse(T.table_arm(7).startswith("table_bins_seed"))
        self.assertTrue(T.bins_arm(7).startswith("table_bins_seed"))


class GateTests(unittest.TestCase):
    def test_every_tier_must_be_below_one(self):
        ok = {"unit": "T100k", "median_ratio_vs_full": 0.7, "ci_upper_vs_full": 0.8}
        bad = {"unit": "T250k", "median_ratio_vs_full": 0.95, "ci_upper_vs_full": 1.01}
        self.assertTrue(T.GATE_SPEC.unit_passes(ok))
        self.assertFalse(T.GATE_SPEC.unit_passes(bad))
        res = T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k"), bad], expected=3)
        self.assertEqual(res.verdict, "FAIL")
        res = T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k"), dict(ok, unit="T500k")], expected=3)
        self.assertEqual(res.verdict, "PASS")

    def test_the_gate_is_a_table_not_a_model_and_names_its_baseline(self):
        self.assertFalse(T.GATE_SPEC.model_scored)
        self.assertIn("hardware back-face culling", T.GATE_SPEC.baseline)
        self.assertIn(T.GATE_SPEC.quantifier_phrase, T.GATE)
        self.assertIn("never gated", T.GATE)  # holes and the other figures are reported only
        self.assertEqual(T.DRAW_COLUMNS[-1], "prep_ns")


class ConfigTests(unittest.TestCase):
    def test_config_pins_every_input_and_fixes_the_run(self):
        self.assertEqual(sorted(CFG["seeds"]), [7, 1337, 2024])
        self.assertTrue(all(len(v) == 64 for v in CFG["pins"].values()), "every input pin is filled")
        for mesh in ("T100k_1", "T250k_2", "T500k_3"):
            for s in CFG["seeds"]:
                self.assertTrue(any(f"idea100__{mesh}__seed{s}/host_tool/bucket_viewmask.bin" in k for k in CFG["pins"]))
        self.assertIn(CFG["bins"], T.BINS_ALLOWED)
        self.assertIn(CFG["bins_open_always"], (0, 1))
        self.assertGreaterEqual(CFG["prep_repeats"], 1)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(len(CFG["tool_sha256"]), 64)
        self.assertIn("x147", CFG["tool"])

    def test_no_network_is_on_the_per_frame_path(self):
        # The decision is idea 132's table; idea 100's network masks are not an input of this idea.
        self.assertFalse(any("100_occlusion_node_pruning" in k for k in CFG["pins"]))
        self.assertNotIn("idea100_root", CFG["source"])

    def test_the_pins_are_idea_145s_own_values_for_the_same_files(self):
        # Idea 145 is read here, never written: the same recorded files must be pinned to the same sha256.
        path = REPO / "playground" / "145_table_vs_live_occlusion" / "configs" / "table_vs_live.json"
        if not path.is_file():
            self.skipTest("idea 145's config is not present")
        pins145 = json.loads(path.read_text(encoding="utf-8"))["pins"]
        for rel, sha in CFG["pins"].items():
            self.assertEqual(pins145.get(rel), sha, rel)

    def test_the_winning_ideas_build_folder_is_not_this_ideas(self):
        for name in ("build_tool.bat", "CMakeLists.txt"):
            text = (IDEA / "cpp" / name).read_text(encoding="utf-8")
            self.assertNotIn("x145", text)
            self.assertNotIn("X145", text)


class ToolTests(unittest.TestCase):
    TOOL = REPO / CFG["tool"]

    def test_the_built_tool_is_the_pinned_one_and_passes_its_self_check(self):
        if not self.TOOL.is_file():
            self.skipTest("the tool is not built (cpp/build_tool.bat)")
        self.assertEqual(hashlib.sha256(self.TOOL.read_bytes()).hexdigest(), CFG["tool_sha256"],
                         "configs/table_normal_bins.json tool_sha256 is not the built tool: re-pin after a rebuild")
        proc = subprocess.run([str(self.TOOL), "--self-check"], capture_output=True, text=True, timeout=110)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("self-check ok", proc.stderr)
        self.assertNotIn("FAILED", proc.stderr)
        # The conservative-ness check ran for every bin count and both tail rules.
        for k in T.BINS_ALLOWED:
            for tail in (0, 1):
                self.assertIn(f"bins {k} open_always {tail}", proc.stderr)

    def test_the_tool_source_states_the_csv_columns_the_flow_reads(self):
        src = (IDEA / "cpp" / "src" / "nosp_x147_table_normal_bins.cpp").read_text(encoding="utf-8")
        self.assertIn('"' + ",".join(T.DRAW_COLUMNS) + '\\n"', src)


class FlowShapeTests(unittest.TestCase):
    def test_the_flow_lists_its_stages_without_running(self):
        proc = subprocess.run([sys.executable, str(IDEA / "scripts" / "run_flow.py"), "--describe-gate"],
                              capture_output=True, text=True, timeout=110)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        info = json.loads(proc.stdout)
        self.assertEqual(info["stages"], ["source", "tool", "masks", "timing", "score", "summary"])
        self.assertEqual(info["gate_spec"]["model_scored"], False)
        self.assertEqual(info["gate_spec"]["min_units"], 3)
        self.assertEqual([c["metric"] for c in info["gate_spec"]["criteria"]], ["median_ratio_vs_full", "ci_upper_vs_full"])

    def test_no_function_is_named_decide(self):
        # The integrity check flags any function named `decide`.
        for path in (IDEA / "scripts").glob("*.py"):
            self.assertNotIn("def decide(", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
