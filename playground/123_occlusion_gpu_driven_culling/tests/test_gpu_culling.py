"""
Idea 123: the gate, the config, the flat layouts, the CPU reference of the mask pass, the ablations, the degeneracy and hole
guards, the upload and memory rules, the arguments and the tool's CLI contract. No binary is run, no onnxruntime, no onnx, no
torch is imported; the flow module and the C++ tool are read as text.
Run: python -m unittest discover playground/123_occlusion_gpu_driven_culling/tests
"""
from __future__ import annotations

import ast
import json
import re
import sys
import unittest
from collections import namedtuple
from pathlib import Path
from typing import Any, Dict, Mapping

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gpu_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_gpu_driven_culling.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "gpu_core.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x123_gpu_culling.cpp"
CFG = json.loads((IDEA / "configs" / "gpu_culling.json").read_text(encoding="utf-8"))

# A tiny tree in idea 100's layout: node 0 root; node 1 (inner) with leaves 3 (group 0) and 4 (group 1); node 2 a leaf (group 2).
Tiny = namedtuple("Tiny", ["left", "right", "group"])
TINY = Tiny(left=np.array([1, 3, -1, -1, -1]), right=np.array([2, 4, -1, -1, -1]), group=np.array([-1, -1, 2, 0, 1]))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_with_the_four_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "tier")
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_backface", "ci_upper_vs_backface", "memory_ratio_worst_vs_full",
                          "upload_bytes_worst"})

    def test_time_is_gated_against_backface_not_the_full_mesh(self):
        self.assertIn("that of exact back-face culling at the camera point", Q.GATE)
        self.assertNotIn("that of drawing the full mesh", Q.GATE)

    def test_memory_and_upload_rules(self):
        crit = {c.metric: (c.op, c.threshold) for c in Q.GATE_SPEC.criteria}
        self.assertEqual(crit["memory_ratio_worst_vs_full"], ("<=", 1.10))
        self.assertEqual(crit["upload_bytes_worst"], ("<=", 256.0))

    def test_declared_by_the_owner_and_tagged_for_revision(self):
        self.assertIn("DECLARED 2026-11-13", Q.DECLARED)
        self.assertIn("owner round 51 item 6", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_guards_and_reports_in_the_gate(self):
        self.assertIn("BLOCKED: no GL 4.3", Q.GATE)
        self.assertIn("the hole guard trips", Q.GATE)
        self.assertIn("above 10 times idea 100's hole budget", Q.GATE)
        self.assertIn("are reported only.", Q.GATE)
        self.assertEqual(Q.HOLE_GUARD_FACTOR, CFG["hole_guard_factor"])


class TestArguments(unittest.TestCase):
    def test_arm_names_in_order(self):
        self.assertEqual(Q.arm_names([1337, 2024]), [
            "full", "full_b", "full_copy",
            "gpu_net_seed1337", "cpu_mask_seed1337", "compute_seed1337", "distance_rule_seed1337",
            "gpu_net_seed2024", "cpu_mask_seed2024", "compute_seed2024", "distance_rule_seed2024",
            "constant_mask", "backface_point"])

    def test_arm_tokens_in_the_tool_syntax(self):
        got = Q.arm_tokens([7], {7: ("/x/net_seed7.bin", 0.25)}, {7: "/x/cpu.bin"}, {7: "/x/dist.bin"}, "/x/const.bin")
        self.assertEqual(got, ["--net-arm", "gpu_net_seed7=/x/net_seed7.bin:0.25",
                               "--compute-arm", "compute_seed7=/x/net_seed7.bin:0.25",
                               "--mask-arm", "cpu_mask_seed7=/x/cpu.bin",
                               "--mask-arm", "distance_rule_seed7=/x/dist.bin",
                               "--constant", "/x/const.bin", "--backface-point"])

    def test_tokens_name_every_arm_the_flow_reads(self):
        seeds = [1337, 2024]
        nets = {s: (f"C:/x/net_seed{s}.bin", 0.5) for s in seeds}
        cpu = {s: f"/x/cpu_{s}.bin" for s in seeds}
        dist = {s: f"/x/dist_{s}.bin" for s in seeds}
        tokens = Q.arm_tokens(seeds, nets, cpu, dist, "/x/const.bin")
        labels = Q.arm_names_from_tokens(tokens) + [Q.CONSTANT_ARM, Q.BACKFACE_ARM]
        # The tool orders its units net arms first, then masks; the flow reads rows by label, so the set is what must match.
        self.assertCountEqual(labels, Q.arm_names(seeds))
        self.assertEqual(len(labels), len(set(labels)))

    def test_a_tau_with_a_drive_letter_path_keeps_the_path_whole(self):
        tokens = Q.arm_tokens([7], {7: ("C:/w/net_seed7.bin", 0.25)}, {7: "C:/c.bin"}, {7: "C:/d.bin"}, "C:/k.bin")
        self.assertEqual(tokens[1], "gpu_net_seed7=C:/w/net_seed7.bin:0.25")

    def test_config_seeds_and_order_seed(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual(CFG["order_seed"], 20261323)
        self.assertEqual(CFG["draws"], 64)


class TestWeightsLayout(unittest.TestCase):
    def test_pack_layers_writes_the_layer_pairs_then_w_and_b(self):
        w1 = np.arange(10, dtype=np.float32).reshape(2, 5)  # out 2, in 5
        b1 = np.array([0.5, -0.5], np.float32)
        w2 = np.ones((3, 2), np.float32)  # out 3, in 2
        b2 = np.zeros(3, np.float32)
        blob = Q.pack_layers([(w1, b1), (w2, b2)])
        head = np.frombuffer(blob[:4 + 16], "<u4").tolist()
        self.assertEqual(head, [2, 5, 2, 2, 3])
        self.assertEqual(len(blob), 4 + 16 + 4 * (10 + 2 + 6 + 3))
        self.assertEqual(Q.weights_data_bytes(blob), 4 * (10 + 2 + 6 + 3))

    def test_pack_layers_rejects_bad_chains(self):
        with self.assertRaises(ValueError):
            Q.pack_layers([(np.ones((2, 4), np.float32), np.zeros(2, np.float32))])  # first layer not 5 wide
        with self.assertRaises(ValueError):
            Q.pack_layers([(np.ones((2, 5), np.float32), np.zeros(2, np.float32)),
                           (np.ones((3, 4), np.float32), np.zeros(3, np.float32))])  # layer 1 takes 4, layer 0 gives 2
        with self.assertRaises(ValueError):
            Q.pack_layers([])

    def test_ancestor_paths_root_first_and_leaf_last(self):
        blob = Q.ancestor_paths(TINY)
        got = np.frombuffer(blob, "<u4").tolist()
        # group 0 = node 3: [0, 1, 3]; group 1 = node 4: [0, 1, 4]; group 2 = node 2: [0, 2]
        self.assertEqual(got, [3, 0, 1, 3, 3, 0, 1, 4, 2, 0, 2])

    def test_ancestor_paths_rejects_bad_group_indices(self):
        bad = Tiny(left=np.array([1, 3, -1, -1, -1]), right=np.array([2, 4, -1, -1, -1]), group=np.array([-1, -1, 0, 0, 1]))
        with self.assertRaises(ValueError):
            Q.ancestor_paths(bad)

    def test_ancestor_paths_rejects_non_breadth_first_ids(self):
        bad = Tiny(left=np.array([0, -1, -1]), right=np.array([2, -1, -1]), group=np.array([-1, 0, 1]))
        with self.assertRaises(ValueError):
            Q.ancestor_paths(bad)

    def test_removable_bytes(self):
        self.assertEqual(Q.removable_bytes([True, False, True]), bytes([1, 0, 1]))
        with self.assertRaises(ValueError):
            Q.removable_bytes([])


class TestCellMaskReference(unittest.TestCase):
    def test_path_rule_drops_the_subtree_under_a_low_node(self):
        kp = np.array([[0.9, 0.4, 0.9, 0.9, 0.1]])
        self.assertEqual(Q.cell_mask_reference(kp, TINY, 0.5, [True, True, True]).tolist(), [[0, 0, 1]])

    def test_non_removable_cell_is_always_kept(self):
        kp = np.array([[0.9, 0.4, 0.9, 0.9, 0.1]])
        self.assertEqual(Q.cell_mask_reference(kp, TINY, 0.5, [True, False, True]).tolist(), [[0, 1, 1]])

    def test_low_leaf_alone_drops_only_its_group(self):
        kp = np.array([[0.9, 0.9, 0.9, 0.2, 0.9]])
        self.assertEqual(Q.cell_mask_reference(kp, TINY, 0.5, [True, True, True]).tolist(), [[0, 1, 1]])

    def test_shape_errors(self):
        with self.assertRaises(ValueError):
            Q.cell_mask_reference(np.zeros((1, 4)), TINY, 0.5, [True, True, True])
        with self.assertRaises(ValueError):
            Q.cell_mask_reference(np.zeros((1, 5)), TINY, 0.5, [True, True])


class TestAblations(unittest.TestCase):
    def test_constant_mask_drops_the_least_visible_up_to_the_share(self):
        vis = np.array([[1, 0, 0], [1, 0, 1], [1, 1, 0], [1, 0, 0]], bool)  # counts 4, 1, 1; total 6
        self.assertEqual(Q.constant_mask(vis, share=0.5).tolist(), [1, 0, 0])
        self.assertEqual(Q.constant_mask(vis, share=0.999).tolist(), [1, 1, 1])
        self.assertEqual(Q.constant_mask(np.zeros((2, 3), bool), share=0.5).tolist(), [1, 1, 1])

    def test_constant_mask_share_range(self):
        with self.assertRaises(ValueError):
            Q.constant_mask(np.ones((2, 2), bool), share=0.0)
        with self.assertRaises(ValueError):
            Q.constant_mask(np.ones((2, 2), bool), share=1.5)

    def test_distance_rule_keeps_the_nearest_removable_groups(self):
        cams = np.array([[0.0, 0.0, 0.0]])
        cen = np.array([[1.0, 0.0, 0.0], [5.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 0.0, 9.0]])
        got = Q.distance_rule_mask(cams, cen, [True, True, True, False], keep_count=2)
        self.assertEqual(got.tolist(), [[1, 0, 1, 1]])


class TestDegenerate(unittest.TestCase):
    def test_same_mask_on_every_view_is_degenerate(self):
        masks = np.array([[1, 0, 1], [1, 0, 1]], np.uint8)
        self.assertTrue(Q.degenerate(masks, [1, 1, 1], [True, True, True]))

    def test_keeping_or_dropping_every_removable_cell_is_degenerate(self):
        keep_all = np.array([[1, 1, 1], [1, 0, 1]], np.uint8)
        drop_all = np.array([[0, 0, 1], [0, 0, 1]], np.uint8)
        self.assertTrue(Q.degenerate(keep_all, [1, 1, 1], [True, False, True]))
        self.assertTrue(Q.degenerate(drop_all, [1, 1, 1], [True, True, False]))

    def test_nothing_beyond_the_constant_mask_is_degenerate(self):
        masks = np.array([[1, 0, 1], [1, 1, 1]], np.uint8)
        self.assertTrue(Q.degenerate(masks, [1, 0, 1], [True, True, True]))

    def test_a_deciding_network_is_not_degenerate(self):
        masks = np.array([[1, 0, 1], [0, 1, 1]], np.uint8)
        self.assertFalse(Q.degenerate(masks, [1, 1, 1], [True, True, True]))

    def test_no_removable_cell_is_degenerate(self):
        masks = np.array([[1, 0], [0, 1]], np.uint8)
        self.assertTrue(Q.degenerate(masks, [1, 1], [False, False]))


class TestHoleGuard(unittest.TestCase):
    def test_trips_above_factor_times_budget(self):
        self.assertFalse(Q.hole_guard_trips(0.009, 0.001, 10))
        self.assertTrue(Q.hole_guard_trips(0.011, 0.001, 10))

    def test_zero_budget_trips_on_any_hole(self):
        self.assertFalse(Q.hole_guard_trips(0.0, 0.0, 10))
        self.assertTrue(Q.hole_guard_trips(1e-6, 0.0, 10))

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.hole_guard_trips(0.0, -1.0, 10)
        with self.assertRaises(ValueError):
            Q.hole_guard_trips(0.0, 0.001, 0)


class TestReadbacks(unittest.TestCase):
    def test_mismatches_and_abs_diff(self):
        self.assertEqual(Q.mask_mismatches([[1, 0], [0, 1]], [[1, 1], [0, 1]]), 1)
        self.assertAlmostEqual(Q.max_abs_diff([0.1, 0.5], [0.1, 0.25]), 0.25)
        with self.assertRaises(ValueError):
            Q.mask_mismatches(np.zeros((2, 2)), np.zeros((2, 3)))

    def test_hole_shares(self):
        visible = np.array([[1, 1], [1, 0], [0, 0]], bool)
        mask = np.array([[1, 0], [1, 0], [0, 0]], np.uint8)
        pooled, worst = Q.hole_shares(visible, mask)
        self.assertAlmostEqual(pooled, 1.0 / 3.0)
        self.assertAlmostEqual(worst, 0.5)


class TestUploadAndMemory(unittest.TestCase):
    def test_upload_rule(self):
        self.assertTrue(Q.upload_ok(64))
        self.assertTrue(Q.upload_ok(256))
        self.assertFalse(Q.upload_ok(257))
        with self.assertRaises(ValueError):
            Q.upload_ok(-1)

    def test_memory_rule_counts_the_weights_on_top(self):
        self.assertAlmostEqual(Q.memory_ratio(1150, 1000, 50), 1.1)
        self.assertTrue(Q.memory_ok(1150, 1000, 50))
        self.assertFalse(Q.memory_ok(1151, 1000, 50))
        self.assertLessEqual(Q.memory_ratio(1150, 1000, 50), Q.MEMORY_FACTOR)

    def test_bad_full_bytes(self):
        with self.assertRaises(ValueError):
            Q.memory_ratio(1, 0, 0)
        with self.assertRaises(ValueError):
            Q.memory_ok(1, 0, 0)


class TestGpuTimes(unittest.TestCase):
    def test_positive_values_pass(self):
        np.testing.assert_allclose(Q.gpu_times([1.0, 2.5], "a"), [1.0, 2.5])

    def test_zero_or_nan_raises(self):
        with self.assertRaises(ValueError):
            Q.gpu_times([0.0], "a")
        with self.assertRaises(ValueError):
            Q.gpu_times([float("nan")], "a")


class TestConfig(unittest.TestCase):
    def test_pins_empty_or_sha256(self):
        pins = {**CFG["pins"], CFG["tool"]: CFG["tool_sha256"]}
        for rel, digest in pins.items():
            with self.subTest(rel=rel):
                self.assertTrue(digest == "" or len(digest) == 64)

    def test_source_runs_name_three_idea_roots(self):
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["root"].endswith(f"/{mode}"))
            self.assertIn("96_occlusion_size_tiers_all_meshes", run["root"])
            self.assertIn("95_occlusion_mesh_size_tiers", run["idea95_root"])
            self.assertIn("136_occlusion_node_pruning_cap_usable", run["idea100_root"])
            self.assertNotIn("100_occlusion_node_pruning", run["idea100_root"])
            self.assertTrue(run["idea100_state_sha256"] == "" or len(run["idea100_state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
            self.assertTrue(all(v == "" or len(v) == 64 for v in run["idea100_pins"].values()))  # empty until pinned (main session 2026-11-16)

    def test_train_seed_lookup_follows_the_recorded_train_seed(self):
        """idea 136 kept T100k_1's network of seed 1337 trained on seed 1340; every other (mesh, seed) trains on its own seed."""
        src = RUN_FLOW.read_text(encoding="utf-8")
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "train_seed_of")
        ns: Dict[str, Any] = {"Any": Any, "Mapping": Mapping}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "train_seed_of", "exec"), ns)
        seed_of = ns["train_seed_of"]
        self.assertEqual(seed_of({"onnx": "x", "tau": 1.0, "train_seed": 1340}, 1337), 1340)
        self.assertEqual(seed_of({"onnx": "x", "tau": 1.0}, 2024), 2024)
        self.assertEqual(seed_of({"onnx": "x", "tau": 1.0, "train_seed": 7}, 7), 7)
        self.assertIn("train_seed_of(rec[\"seeds\"][str(s)], s)", src)
        self.assertNotIn("TN.split_holdout(rows.size, int(s)", src)


class TestToolContract(unittest.TestCase):
    """The flow's tokens and file names against the C++ tool's source (read as text, the tool is not built here)."""

    def test_stage_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        block = text[text.index("STAGES = ["): text.index("]", text.index("STAGES = ["))]
        self.assertEqual(re.findall(r"(\w+_stage)\(\)", block),
                         ["source_stage", "tool_stage", "tree_stage", "estimate_stage", "weights_stage", "masks_stage", "draw_stage",
                          "score_stage", "summary_stage"])
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_defines_the_flags_the_flow_passes(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        for flag in ("--net-arm", "--compute-arm", "--mask-arm", "--constant", "--backface-point", "--paths", "--removable",
                     "--rig", "--unit", "--draws", "--view-rows", "--order-seed"):
            with self.subTest(flag=flag):
                self.assertIn(f'"{flag}"', tool)
        self.assertNotIn('"--ancestors"', tool)

    def test_backface_and_compute_arms_follow_the_resident_buffer_rules(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("dynBack.Upload(0, dynIdx)", tool)
        self.assertIn("if (arm.draws) pass.Draw(fullA)", tool)
        self.assertIn('"full_copy"', tool)

    def test_flow_has_the_unearned_mark_tau_check_and_source_pins(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("unearned", flow)
        self.assertIn("tau100", flow)
        self.assertIn("_source_pin_paths()", flow)

    def test_flow_reads_the_files_the_tool_writes(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"_gpu_mask_"', tool)
        self.assertIn('"_gpu_keep_"', tool)
        self.assertIn("_gpu_mask_{}.bin", flow)
        self.assertIn("_gpu_keep_{}.bin", flow)
        self.assertIn("_draw.csv", tool)
        self.assertIn("_draw.csv", flow)

    def test_header_keys_the_flow_reads_are_written(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"# bytes_"', tool)
        self.assertIn('f"bytes_{arm}"', flow)
        self.assertNotIn("upload_bytes_per_frame_", flow)  # the upload is the row column now

    def test_draw_columns_match_the_tool_header_row(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn('"view,arm,cells_drawn,median_ns,min_ns,upload_bytes\\n"', tool)
        self.assertEqual(Q.DRAW_COLUMNS, ("view", "arm", "cells_drawn", "median_ns", "min_ns", "upload_bytes"))

    def test_no_gl_exit_code_maps_to_blocked(self):
        tool = TOOL_SRC.read_text(encoding="utf-8")
        flow = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("kExitNoGl43 = 5", tool)
        self.assertIn("EXIT_NO_GL43 = 5", flow)
        self.assertIn("BLOCKED: no GL 4.3", flow)
        self.assertIn("ok_codes=(0, 3, EXIT_NO_GL43)", flow)

    def test_core_has_no_torch_or_other_idea_import(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("torch", text)
        self.assertNotIn("import node_core", text)


if __name__ == "__main__":
    unittest.main()
