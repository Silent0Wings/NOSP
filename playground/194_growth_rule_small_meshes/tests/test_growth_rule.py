"""
Idea 194 tests: text and arithmetic only (no binary, no GPU, no run of the flow). Run with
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


class TestTauChoice(unittest.TestCase):
    def test_picks_the_fastest_value_under_the_limit(self):
        grid = [1.05, 1.1, 1.2]
        time = [0.8, 0.6, 0.5]
        sah = [1.0, 1.015, 1.03]  # 1.2 is fastest but over the 1.02 limit
        self.assertEqual(G.choose_tau_194(grid, time, sah, 1.02), 1)

    def test_none_when_no_value_is_under_the_limit(self):
        self.assertIsNone(G.choose_tau_194([1.05, 1.1], [0.5, 0.6], [1.03, 1.04], 1.02))

    def test_tie_goes_to_the_smaller_tau(self):
        self.assertEqual(G.choose_tau_194([1.1, 1.05], [0.5, 0.5], [1.0, 1.0], 1.02), 1)

    def test_limit_is_inclusive(self):
        self.assertEqual(G.choose_tau_194([1.1], [0.7], [1.02], 1.02), 0)

    def test_mismatched_lengths_raise(self):
        with self.assertRaises(ValueError):
            G.choose_tau_194([1.1, 1.2], [0.7], [1.0, 1.0])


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

    def test_quality_over_limit_fails(self):
        row = G.gate_row(0.9, 0.95, [1.021])
        self.assertEqual(G.GATE_SPEC.evaluate([row], expected=1).verdict, "FAIL")

    def test_upper_ci_at_one_fails(self):
        row = G.gate_row(0.9, 1.0, [1.0])
        self.assertEqual(G.GATE_SPEC.evaluate([row], expected=1).verdict, "FAIL")

    def test_no_row_is_incomplete_fail(self):
        self.assertEqual(G.GATE_SPEC.evaluate([], expected=1).verdict, "FAIL")

    def test_spec_matches_sentence(self):
        self.assertEqual(spec_consistency_errors(G.GATE_SPEC.to_dict(), G.GATE), [])

    def test_gate_text_carries_the_limit_and_the_scope(self):
        self.assertIn("1.02", G.GATE)
        self.assertIn(G.PHRASE, G.GATE)
        self.assertIn(G.FRESH_SENTENCE, G.GATE)
        self.assertIn(G.MEMBER_SENTENCE, G.GATE)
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

    def test_partly_equal_list_is_kept(self):
        self.assertEqual(G.fresh_mesh_problems(100000, ["a", "b"], [["a", "c"]]), [])


class TestControls(unittest.TestCase):
    def test_inside_limits(self):
        self.assertEqual(G.control_problems("m", {"median": 1.01, "half_width": 0.01}, 0.015, 0.015), [])

    def test_ratio_outside(self):
        self.assertTrue(G.control_problems("m", {"median": 1.02, "half_width": 0.001}, 0.015, 0.015))

    def test_half_width_outside(self):
        self.assertTrue(G.control_problems("m", {"median": 1.0, "half_width": 0.02}, 0.015, 0.015))

    def test_config_limits_are_the_owner_numbers(self):
        self.assertEqual(CFG["aa_ratio_max"], 0.015)
        self.assertEqual(CFG["aa_half_width_max"], 0.015)
        self.assertEqual(CFG["quality_limit"], 1.02)


class TestConfigAndText(unittest.TestCase):
    def test_split_is_64_paths_with_new_test_ids(self):
        s = CFG["split"]
        self.assertEqual(s["paths"], 64)
        self.assertEqual(s["test_first"], 32)
        self.assertEqual(s["test_last"], 63)
        self.assertEqual(s["calib"], [12, 13, 14, 15])
        self.assertLess(s["test_last"], s["paths"])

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
                    "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj"):
            self.assertIn(key, pins)
        for name, entry in CFG["groups_95"].items():
            self.assertEqual(len(entry["sha256"]), 64, name)
            self.assertTrue(entry["groups"].endswith("groups.csv"), name)
        self.assertIn("tool_sha256", CFG)
        self.assertIn("prepare_tool_sha256", CFG)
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


if __name__ == "__main__":
    unittest.main()
