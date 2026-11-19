"""
Idea 121: the gate, the config, the mask, the degenerate and hole guards, the memory figure and the arguments. No binary is
run, no torch is imported; the flow module is read as text.
Run: python -m unittest discover playground/121_occlusion_cell_mask_one_mesh/tests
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

import mask_core as M  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_cell_mask_one_mesh.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "mask_core.py"
CFG = json.loads((IDEA / "configs" / "cell_mask.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(M.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(M.GATE_SPEC.to_dict(), M.GATE), [])

    def test_one_row_per_tier_with_the_two_ratio_criteria(self):
        self.assertEqual(M.GATE_SPEC.min_units, 3)
        self.assertEqual(M.GATE_SPEC.unit, "tier")
        self.assertEqual([(c.metric, c.op, c.threshold) for c in M.GATE_SPEC.criteria],
                         [("median_ratio_vs_backface", "<", 1.0), ("ci_upper_vs_backface", "<", 1.0)])

    def test_memory_and_full_mesh_are_not_criteria(self):
        metrics = {c.metric for c in M.GATE_SPEC.criteria}
        self.assertNotIn("memory_ratio_worst_vs_full", metrics)
        self.assertNotIn("median_ratio_vs_full", metrics)

    def test_baseline_is_the_backface_arm(self):
        self.assertIn("backface_point", M.GATE)
        self.assertIn("exact back-face culling at the camera point", M.GATE)
        self.assertNotIn("drawing the full mesh", M.GATE_SPEC.baseline)

    def test_ninety_percent_guard_in_the_sentence(self):
        self.assertIn("more than 90 % of the views share one mask", M.GATE)

    def test_holes_and_guards_in_the_sentence(self):
        self.assertIn("10 x idea 100's hole budget", M.GATE)
        self.assertIn("keeps or drops everything", M.GATE)
        self.assertIn("equals the complement of the removable cells", M.GATE)

    def test_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED", M.DECLARED)
        self.assertIn("[ambigious] [need revision]", M.DECLARED)
        self.assertNotIn("PROPOSED", M.DECLARED)


class TestArguments(unittest.TestCase):
    def test_arm_names_in_order(self):
        self.assertEqual(M.arm_names([1337, 2024]), ["full", "full_b", "full_copy", "mask_seed1337", "copies_seed1337",
                                                     "cells_backface_seed1337", "mask_seed2024", "copies_seed2024",
                                                     "cells_backface_seed2024", "backface_point"])

    def test_arm_tokens_have_no_full_arms(self):
        got = M.arm_tokens([7], {7: "/x/mask_seed7.bin"})
        self.assertEqual(got, ["--arm", "mask_seed7=mask:/x/mask_seed7.bin",
                               "--arm", "copies_seed7=copies:/x/mask_seed7.bin",
                               "--arm", "cells_backface_seed7=cells:/x/mask_seed7.bin",
                               "--arm", "backface_point=backface_point"])
        self.assertNotIn("full=full", got)
        self.assertNotIn("full_b=full", got)


class TestMask(unittest.TestCase):
    def test_mask_rows_is_uint8_of_the_walk(self):
        m = M.mask_rows(np.array([[True, False, True], [False, False, True]]))
        self.assertEqual(m.dtype, np.uint8)
        np.testing.assert_array_equal(m, [[1, 0, 1], [0, 0, 1]])

    def test_mask_rows_rejects_bad_shapes(self):
        with self.assertRaises(ValueError):
            M.mask_rows(np.array([True, False]))
        with self.assertRaises(ValueError):
            M.mask_rows(np.zeros((0, 3), bool))

    def test_mask_bytes_row_major_and_range(self):
        blob = M.mask_bytes(np.array([[1, 0, 1], [0, 0, 1]], np.uint8))
        self.assertEqual(blob, bytes([1, 0, 1, 0, 0, 1]))
        with self.assertRaises(ValueError):
            M.mask_bytes(np.array([[2, 0, 0]]))

    def test_hole_shares(self):
        visible = np.array([[1, 1], [1, 0], [0, 0]], bool)
        mask = np.array([[1, 0], [1, 0], [0, 0]], np.uint8)
        pooled, worst = M.hole_shares(visible, mask)
        self.assertAlmostEqual(pooled, 1.0 / 3.0)
        self.assertAlmostEqual(worst, 0.5)

    def test_hole_shares_shape_mismatch(self):
        with self.assertRaises(ValueError):
            M.hole_shares(np.ones((2, 2), bool), np.ones((2, 3), np.uint8))


class TestGuards(unittest.TestCase):
    def test_hole_guard_is_10x_the_budget(self):
        self.assertEqual(M.HOLE_FACTOR, 10.0)
        self.assertEqual(M.hole_problem(0.0099, 0.001), "")
        self.assertIn("above 10 x", M.hole_problem(0.0101, 0.001))

    def test_hole_guard_rejects_negative_budget(self):
        with self.assertRaises(ValueError):
            M.hole_problem(0.0, -0.1)

    def test_degenerate_same_on_every_view(self):
        removable = np.array([True, False, True])
        mask = np.array([[1, 1, 0], [1, 1, 0]], np.uint8)
        self.assertIn("same on every view", M.degenerate_reason(mask, removable))

    def test_degenerate_keeps_everything(self):
        removable = np.array([True, False, True])
        mask = np.array([[1, 1, 1], [1, 1, 1]], np.uint8)
        self.assertIn("keeps or drops everything", M.degenerate_reason(mask, removable))

    def test_degenerate_drops_everything(self):
        removable = np.array([True, True, False])
        mask = np.array([[0, 0, 0], [0, 0, 0]], np.uint8)
        self.assertIn("keeps or drops everything", M.degenerate_reason(mask, removable))

    def test_degenerate_equals_complement_on_every_view(self):
        removable = np.array([True, False, True, False])
        mask = np.array([[0, 1, 0, 1], [0, 1, 0, 1], [0, 1, 0, 1]], np.uint8)
        self.assertIn("complement of the removable cells", M.degenerate_reason(mask, removable))
        varied = np.array([[0, 1, 0, 1], [0, 1, 0, 1], [0, 1, 1, 1]], np.uint8)
        self.assertEqual(M.degenerate_reason(varied, removable), "")

    def test_non_degenerate_mask_passes(self):
        removable = np.array([True, False, True, True])
        mask = np.array([[1, 1, 0, 1], [0, 1, 1, 1], [1, 1, 1, 0]], np.uint8)
        self.assertEqual(M.degenerate_reason(mask, removable), "")

    def test_degenerate_more_than_90_percent_on_one_mask(self):
        removable = np.array([True, False, True, False])
        mask = np.array([[1, 1, 0, 1]] * 10 + [[0, 1, 1, 1]], np.uint8)  # 10 of 11 views share one mask
        self.assertIn("more than 90 %", M.degenerate_reason(mask, removable))
        mask = np.array([[1, 1, 0, 1]] * 9 + [[0, 1, 1, 1]] * 2, np.uint8)  # 9 of 11 is not more than 90 %
        self.assertEqual(M.degenerate_reason(mask, removable), "")

    def test_degenerate_shape_mismatch(self):
        with self.assertRaises(ValueError):
            M.degenerate_reason(np.ones((2, 3), np.uint8), np.ones(4, bool))


class TestMemory(unittest.TestCase):
    def test_ratio_and_bad_full(self):
        self.assertAlmostEqual(M.memory_ratio(150, 100), 1.5)
        with self.assertRaises(ValueError):
            M.memory_ratio(1, 0)

    def test_reported_1_10_check(self):
        self.assertTrue(M.memory_ok(110, 100))
        self.assertFalse(M.memory_ok(111, 100))
        self.assertTrue(M.memory_ok(50, 100, factor=0.5))
        with self.assertRaises(ValueError):
            M.memory_ok(1, 0)


class TestGpuTimes(unittest.TestCase):
    def test_positive_values_pass(self):
        np.testing.assert_allclose(M.gpu_times([1.0, 2.5], "a"), [1.0, 2.5])

    def test_zero_or_nan_raises(self):
        with self.assertRaises(ValueError):
            M.gpu_times([0.0], "a")
        with self.assertRaises(ValueError):
            M.gpu_times([float("nan")], "a")


class TestConfig(unittest.TestCase):
    def test_seeds_and_order_seed(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual(CFG["order_seed"], 20261321)
        self.assertEqual(CFG["draws"], 512)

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
            self.assertTrue(run["idea100_state_sha256"] == "" or len(run["idea100_state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)

    def test_every_source_file_is_pinned_by_key(self):
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            for key in ("state_sha256", "idea95_state_sha256", "idea100_state_sha256"):
                self.assertIn(key, run)
            self.assertTrue(run["group_pins"])
            self.assertTrue(run["idea100_pins"])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), mask_stage(), draw_stage(), score_stage(), "
                      "summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_takes_the_planned_flags(self):
        text = RUN_FLOW.read_text(encoding="utf-8") + CORE.read_text(encoding="utf-8")
        for needle in ('"--draws"', '"--view-rows"', '"--order-seed"', "_draw.csv", "bytes_"):
            self.assertIn(needle, text)

    def test_ranges_column_is_an_integer_count(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"ranges": int(r["ranges"])', text)
        self.assertNotIn("parse_ranges", text)
        self.assertNotIn("merged_ranges", CORE.read_text(encoding="utf-8"))

    def test_tool_arms_and_skip_rows_are_read(self):
        cpp = (IDEA / "cpp" / "src" / "nosp_x121_cell_mask.cpp").read_text(encoding="utf-8")
        for needle in ('"cells:"', '"full_copy"', "skipped_rows=", "glBufferSubData"):
            self.assertTrue(needle in cpp or needle in (IDEA / "cpp" / "src" / "x121_gl.cpp").read_text(encoding="utf-8"),
                            needle)
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('header.get("skipped_rows"', text)
        self.assertIn("keep_index", text)

    def test_empty_views_are_left_out_and_counted(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('raise Incomplete(f"BLOCKED: {m}: no view has a mask that draws anything")', text)
        self.assertIn('out[m]["views_empty"]', text)

    def test_unearned_label_for_ablation_at_least_as_fast(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("if min(dist, const) <= net:", text)
        self.assertIn('" (UNEARNED)"', text)

    def test_onnx_warm_up_before_the_timed_loop(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("TN.predict_keep(onnx, feats_cap[:1])", text)

    def test_tau_is_read_from_idea_100_and_asserted(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"tau": float(trained100[m][str(s)]["tau"])', text)
        self.assertIn('tau_recorded = float(rec["seeds"][str(s)]["tau"])', text)
        self.assertIn("tau_here - tau_recorded", text)

    def test_pins_cover_group_idea100_and_state_files(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("_source_pin_paths()", text)
        self.assertIn('f"{run[\'root\']}/state.json"', text)

    def test_guards_end_incomplete_before_the_draw(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('Incomplete(f"BLOCKED: degenerate', text)
        self.assertIn('Incomplete(f"BLOCKED: holes', text)

    def test_core_has_no_torch_or_other_idea_import(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("torch", text)
        self.assertNotIn("import node_core", text)


class TestTrainSeed(unittest.TestCase):
    """Idea 136's networks: the held-out split and tau use the recorded train_seed; the key stays the original seed S."""

    @staticmethod
    def _helper():
        import ast
        from typing import Any, Mapping
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "train_seed_of")
        ns = {"Any": Any, "Mapping": Mapping}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(RUN_FLOW), "exec"), ns)
        return ns["train_seed_of"]

    def test_t100k_1_seed_1337_trains_with_1340(self):
        self.assertEqual(self._helper()({"train_seed": 1340, "tau": 1.56462e-05}, 1337), 1340)

    def test_other_networks_use_their_own_seed(self):
        f = self._helper()
        self.assertEqual(f({"tau": 1.0}, 2024), 2024)
        self.assertEqual(f({"train_seed": 1337}, 1337), 1337)
        self.assertEqual(f({"train_seed": 7}, 7), 7)

    def test_run_flow_reads_the_recorded_train_seed_for_the_split_and_tau(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"train_seed": train_seed_of(trained100[m][str(s)], int(s))', text)
        self.assertIn('TN.split_holdout(rows.size, train_seed_of(rec["seeds"][str(s)], int(s)), val)', text)

    def test_idea_136_recorded_train_seed_for_t100k_1_seed_1337(self):
        state = REPO / "playground" / "_output" / "136_occlusion_node_pruning_cap_usable" / "full" / "state.json"
        if not state.is_file():
            self.skipTest("idea 136 full output not present")
        trained = json.loads(state.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        self.assertEqual(self._helper()(trained["T100k_1"]["1337"], 1337), 1340)
        self.assertEqual(self._helper()(trained["T100k_1"]["2024"], 2024), 2024)


if __name__ == "__main__":
    unittest.main()
