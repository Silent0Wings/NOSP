"""
Idea 205 tests: text and arithmetic only (no binary, no GPU, no run of the flow). Run with
    python -B -m unittest discover -s tests -p "test_*.py"
from the idea's folder.
"""
import json
import re
import sys
import unittest
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import growth_core as G  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "growth_rule.json").read_text(encoding="utf-8"))
WORD = "ag" + "ent"  # the banned word, built from pieces so that this file does not contain it
IDEA194_TEST_IDS = set(range(32, 64))  # the test ids idea 194 read


class TestCalibrationChoice(unittest.TestCase):
    """Median over calibration meshes of each ratio; choose the lowest median time among taus with median SAH <= cap."""

    def setUp(self):
        self.grid = [1.05, 1.1, 1.2]
        # tau 1.05: time medians 0.8, SAH median 1.02 (qualifies, slower)
        # tau 1.1:  time medians 0.7, SAH median 1.03 (qualifies, fastest that qualifies)
        # tau 1.2:  time medians 0.5, SAH median 1.05 (fastest, but above 1.04)
        self.time = [[0.9, 0.8, 0.7], [0.6, 0.7, 0.8], [0.4, 0.5, 0.6]]
        self.sah = [[1.0, 1.06, 1.02], [1.03, 1.03, 1.10], [1.05, 1.05, 1.05]]

    def test_margin_keeps_the_choice_under_the_cap(self):
        idx, rows, cap = G.choose_tau_205(self.grid, self.time, self.sah, 1.05, 0.01)
        self.assertAlmostEqual(cap, 1.04)
        self.assertEqual(idx, 1)
        self.assertEqual(len(rows), 3)

    def test_without_margin_the_edge_value_qualifies(self):
        idx, _, cap = G.choose_tau_205(self.grid, self.time, self.sah, 1.05, 0.0)
        self.assertAlmostEqual(cap, 1.05)
        self.assertEqual(idx, 2)

    def test_the_rule_uses_medians_not_means(self):
        # one mesh with a large SAH outlier: the median (1.0) is under the cap, the mean (about 3.7) would not be
        idx, rows, _ = G.choose_tau_205([1.1], [[0.7, 0.7, 0.7]], [[1.0, 1.0, 9.0]], 1.05, 0.01)
        self.assertEqual(idx, 0)
        self.assertAlmostEqual(rows[0]["median_sah_ratio"], 1.0)
        self.assertAlmostEqual(rows[0]["max_sah_ratio"], 9.0)
        self.assertAlmostEqual(rows[0]["min_sah_ratio"], 1.0)

    def test_rows_carry_the_table_fields(self):
        _, rows, _ = G.choose_tau_205(self.grid, self.time, self.sah, 1.05, 0.01)
        self.assertAlmostEqual(rows[1]["median_time_ratio"], 0.7)
        self.assertAlmostEqual(rows[1]["median_sah_ratio"], 1.03)
        self.assertAlmostEqual(rows[2]["min_sah_ratio"], 1.05)
        self.assertAlmostEqual(rows[2]["max_sah_ratio"], 1.05)

    def test_none_when_no_threshold_meets_the_cap(self):
        idx, rows, cap = G.choose_tau_205([1.05, 1.1], [[0.5, 0.5], [0.6, 0.6]], [[1.06, 1.07], [1.08, 1.09]], 1.05, 0.01)
        self.assertIsNone(idx)
        self.assertEqual(len(rows), 2)

    def test_tie_goes_to_the_smaller_tau(self):
        idx, _, _ = G.choose_tau_205([1.1, 1.05], [[0.5, 0.5], [0.5, 0.5]], [[1.0, 1.0], [1.0, 1.0]], 1.05, 0.01)
        self.assertEqual(idx, 1)

    def test_limit_is_inclusive_at_the_cap(self):
        idx, _, _ = G.choose_tau_205([1.1], [[0.7, 0.7]], [[1.04, 1.04]], 1.05, 0.01)
        self.assertEqual(idx, 0)

    def test_mismatched_inputs_raise(self):
        with self.assertRaises(ValueError):
            G.choose_tau_205([1.1, 1.2], [[0.7]], [[1.0], [1.0]])
        with self.assertRaises(ValueError):
            G.choose_tau_205([1.1], [[0.7, 0.8]], [[1.0]])

    def test_default_margin_is_the_main_session_margin(self):
        self.assertEqual(G.CALIBRATION_MARGIN, CFG["calibration_margin"])
        self.assertAlmostEqual(G.CALIBRATION_CAP, 1.04)


class TestGateRowAndSpec(unittest.TestCase):
    def test_gate_row_medians(self):
        row = G.gate_row(0.9, 0.95, [1.0, 1.01, 1.02])
        self.assertEqual(row["unit"], "test set")
        self.assertAlmostEqual(row["median_sah_ratio"], 1.01)
        self.assertAlmostEqual(row["median_time_ratio"], 0.9)

    def test_gate_row_needs_meshes(self):
        with self.assertRaises(ValueError):
            G.gate_row(0.9, 0.95, [])

    def test_passing_row(self):
        row = G.gate_row(0.9, 0.95, [1.0, 1.01])
        self.assertEqual(G.GATE_SPEC.evaluate([row], expected=1).verdict, "PASS")

    def test_quality_at_4_9_percent_passes_and_over_5_percent_fails(self):
        self.assertEqual(G.GATE_SPEC.evaluate([G.gate_row(0.9, 0.95, [1.049])], expected=1).verdict, "PASS")
        self.assertEqual(G.GATE_SPEC.evaluate([G.gate_row(0.9, 0.95, [1.051])], expected=1).verdict, "FAIL")

    def test_upper_ci_at_one_fails(self):
        row = G.gate_row(0.9, 1.0, [1.0])
        self.assertEqual(G.GATE_SPEC.evaluate([row], expected=1).verdict, "FAIL")

    def test_no_row_is_incomplete_fail(self):
        self.assertEqual(G.GATE_SPEC.evaluate([], expected=1).verdict, "FAIL")

    def test_spec_matches_sentence(self):
        self.assertEqual(spec_consistency_errors(G.GATE_SPEC.to_dict(), G.GATE), [])

    def test_gate_text_carries_the_5_percent_limit_and_not_the_old_one(self):
        self.assertIn("1.05", G.GATE)
        self.assertNotIn("1.02", G.GATE)
        self.assertNotIn("1.02", G.SCOPE)
        self.assertIn("at most 5 %", G.GATE)
        self.assertIn("5 % worse", G.SCOPE)

    def test_gate_text_carries_the_calibration_margin_named_as_an_addition(self):
        self.assertIn(G.CALIBRATION_SENTENCE, G.GATE)
        self.assertIn("main session", G.CALIBRATION_SENTENCE)
        self.assertIn("1.04", G.CALIBRATION_SENTENCE)
        self.assertIn("margin of 0.01", G.CALIBRATION_SENTENCE)
        self.assertIn("median", G.CALIBRATION_SENTENCE)
        self.assertIn("20261921", G.CALIBRATION_SENTENCE)

    def test_gate_text_carries_the_scope_and_read_sentences(self):
        self.assertIn(G.PHRASE, G.GATE)
        self.assertIn(G.FRESH_SENTENCE, G.GATE)
        self.assertIn(G.MEMBER_SENTENCE, G.GATE)
        self.assertIn(G.READ_SENTENCE, G.GATE)
        self.assertIn(G.READ_SENTENCE, G.SCOPE)
        self.assertIn(G.MEMBER_SENTENCE, G.SCOPE)
        self.assertIn("small meshes only", G.SCOPE)


class TestFreshMeshes(unittest.TestCase):
    def test_kept_when_in_range_and_new(self):
        self.assertEqual(G.fresh_mesh_problems(100000, ["a", "b"], [["c", "d"]]), [])

    def test_range_is_inclusive_and_enforced(self):
        self.assertEqual(G.fresh_mesh_problems(80000, ["a"], []), [])
        self.assertEqual(G.fresh_mesh_problems(130000, ["a"], []), [])
        self.assertTrue(G.fresh_mesh_problems(79999, ["a"], []))
        self.assertTrue(G.fresh_mesh_problems(130001, ["a"], []))

    def test_identical_member_list_is_dropped_in_any_order(self):
        self.assertTrue(G.fresh_mesh_problems(100000, ["b", "a", "a"], [["a", "a", "b"]]))

    def test_identical_to_an_idea_194_list_is_dropped(self):
        self.assertTrue(G.fresh_mesh_problems(100000, ["b", "a"], [["c"], ["a", "b"]]))

    def test_test_mesh_identical_to_a_calibration_mesh_is_dropped(self):
        calibration_lists = [["x", "y", "z"], ["p", "q"]]
        self.assertTrue(G.fresh_mesh_problems(100000, ["q", "p"], calibration_lists))
        self.assertEqual(G.fresh_mesh_problems(100000, ["p", "r"], calibration_lists), [])

    def test_partly_equal_list_is_kept(self):
        self.assertEqual(G.fresh_mesh_problems(100000, ["a", "b"], [["a", "c"]]), [])


class TestControls(unittest.TestCase):
    def test_inside_limits(self):
        self.assertEqual(G.control_problems("m", {"median": 1.01, "half_width": 0.01}, 0.015, 0.015), [])

    def test_ratio_outside(self):
        self.assertTrue(G.control_problems("m", {"median": 1.02, "half_width": 0.001}, 0.015, 0.015))

    def test_half_width_outside(self):
        self.assertTrue(G.control_problems("m", {"median": 1.0, "half_width": 0.02}, 0.015, 0.015))

    def test_config_limits(self):
        self.assertEqual(CFG["aa_ratio_max"], 0.015)
        self.assertEqual(CFG["aa_half_width_max"], 0.015)
        self.assertEqual(CFG["quality_limit"], 1.05)


class TestConfigAndText(unittest.TestCase):
    def test_split_is_96_paths_with_test_ids_64_to_95_and_calibration_0_to_31(self):
        s = CFG["split"]
        self.assertEqual(s["paths"], 96)
        self.assertEqual(s["test_first"], 64)
        self.assertEqual(s["test_last"], 95)
        self.assertEqual(s["calib_first"], 0)
        self.assertEqual(s["calib_last"], 31)
        self.assertLess(s["test_last"], s["paths"])

    def test_test_ids_do_not_overlap_idea_194_or_the_calibration(self):
        ids = set(range(CFG["split"]["test_first"], CFG["split"]["test_last"] + 1))
        calib = set(range(CFG["split"]["calib_first"], CFG["split"]["calib_last"] + 1))
        self.assertEqual(len(ids), 32)
        self.assertEqual(ids & IDEA194_TEST_IDS, set())
        self.assertEqual(ids & calib, set())
        self.assertEqual(calib, set(range(0, 32)))

    def test_calibration_and_test_seeds_are_disjoint(self):
        self.assertEqual(set(CFG["calibration_merge_seeds"]) & set(CFG["fresh_merge_seeds"]), set())
        self.assertEqual(CFG["calibration_merge_seeds"], [20261921, 20261922, 20261923])
        self.assertEqual(CFG["fresh_merge_seeds"], [20261911, 20261912, 20261913, 20261914])

    def test_calibration_margin_and_minimum(self):
        self.assertEqual(CFG["calibration_margin"], 0.01)
        self.assertEqual(CFG["min_calibration_meshes"], 4)
        self.assertNotIn("calibration_meshes", CFG)

    def test_grid_is_194_plus_4_and_6(self):
        self.assertEqual(CFG["growth_grid"], [1.05, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 6.0])

    def test_no_threshold_case_is_an_incomplete_stop_in_the_flow(self):
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertIn("no threshold meets the quality limit on the calibration meshes", text)
        self.assertIn("Incomplete(", text)

    def test_timing_and_stage_limits(self):
        self.assertEqual(CFG["stage_limits"]["timing"]["estimate_min"], 70)
        self.assertEqual(CFG["stage_limits"]["timing"]["timeout_s"], 9000)
        self.assertEqual(CFG["stage_limits"]["calibrate"]["estimate_min"], 20)
        self.assertEqual(CFG["stage_limits"]["calibrate"]["timeout_s"], 2400)
        self.assertEqual(CFG["stage_limits"]["prepare"]["estimate_min"], 38)
        self.assertEqual(CFG["stage_limits"]["prepare"]["timeout_s"], 4600)

    def test_timeouts_are_at_least_twice_the_estimate(self):
        for name, lim in CFG["stage_limits"].items():
            self.assertGreaterEqual(lim["timeout_s"], 2 * lim["estimate_min"] * 60, name)

    def test_flow_has_no_direct_decide_and_quick_ends_incomplete(self):
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        direct = "ctx." + "decide" + "("
        definition = "def " + "decide" + "("
        self.assertNotIn(direct, text)
        self.assertNotIn(definition, text)
        self.assertIn("quick run: wiring only", text)
        self.assertIn("raise Incomplete", text)

    def test_banned_word_absent_from_idea_files(self):
        pattern = re.compile(r"\b" + WORD, re.IGNORECASE)
        for path in IDEA.rglob("*"):
            if path.is_file() and path.suffix in (".py", ".json", ".md", ".bat"):
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8", errors="replace")), str(path))

    def test_every_config_key_used_by_the_flow_exists(self):
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        used = set(re.findall(r'CFG\["(\w+)"\]', text))
        self.assertTrue(used)
        self.assertEqual(sorted(used - set(CFG)), [])

    def test_pins_cover_the_inputs(self):
        pins = CFG["pins"]
        for key in ("playground/95_occlusion_mesh_size_tiers/scripts/run_flow.py",
                    "playground/79_view_culled_imposter_buckets/scripts/run_flow.py",
                    "build-variants/x79/bin/nosp_x79_buckets.exe",
                    "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/manifest.json",
                    "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj",
                    "playground/_output/194_growth_rule_small_meshes/full/state.json"):
            self.assertIn(key, pins)
        for name, entry in CFG["groups_95"].items():
            self.assertEqual(len(entry["sha256"]), 64, name)
            self.assertTrue(entry["groups"].endswith("groups.csv"), name)
        self.assertIn("tool_sha256", CFG)
        self.assertIn("prepare_tool_sha256", CFG)
        self.assertIn("prior_194_state", CFG)
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertIn("pinned_sha256=", text)

    def test_random_calls_only_in_split_or_train_functions(self):
        import ast

        def dotted(node):
            if isinstance(node, ast.Name):
                return node.id
            if isinstance(node, ast.Attribute):
                return dotted(node.value) + "." + node.attr
            return ""

        class Walk(ast.NodeVisitor):
            def __init__(self):
                self.stack = []
                self.bad = []

            def visit_FunctionDef(self, node):
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            def visit_Call(self, node):
                name = dotted(node.func)
                if any(tok in name for tok in ("random", "default_rng", "permutation", "shuffle")):
                    where = self.stack[-1] if self.stack else "<module>"
                    if not (where.startswith("split") or where.startswith("train")):
                        self.bad.append(f"{name} in {where}")
                self.generic_visit(node)

        for name in ("scripts/run_flow.py", "scripts/growth_core.py"):
            walk = Walk()
            walk.visit(ast.parse((IDEA / name).read_text(encoding="utf-8")))
            self.assertEqual(walk.bad, [], name)

    def test_no_network_in_the_flow(self):
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertNotIn("import torch", text)
        self.assertNotIn("gpu_train", text)
        self.assertNotIn("urllib", text)
        self.assertNotIn("requests", text)


if __name__ == "__main__":
    unittest.main()
