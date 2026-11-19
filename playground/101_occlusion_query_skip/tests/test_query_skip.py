"""
Idea 101: the gate, the config, the thresholds, the band walk, the arguments and the binary layouts. No binary is run, no
torch is imported; the flow module is read as text.
Run: python -m unittest discover playground/101_occlusion_query_skip/tests
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import query_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_query_skip.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "query_core.py"
CFG = json.loads((IDEA / "configs" / "query_skip.json").read_text(encoding="utf-8"))


def _tree(left, right, group):
    """A stand-in for node_core.Tree: only the arrays the core reads (left, right, group, box, triangles)."""
    n = len(left)
    return SimpleNamespace(left=np.asarray(left, np.int64), right=np.asarray(right, np.int64),
                           group=np.asarray(group, np.int64), box_min=np.zeros((n, 3)), box_max=np.ones((n, 3)),
                           triangles=np.ones(n, np.int64))


# Root 0 with leaves 1 (group 0) and 2 (group 1).
TREE3 = _tree([1, -1, -1], [2, -1, -1], [-1, 0, 1])


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_with_two_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "tier")
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_allquery", "ci_upper_vs_allquery"})

    def test_holes_reported_only(self):
        self.assertIn("Holes (visible groups taken as hidden) are reported only.", Q.GATE)

    def test_declared_in_round_50(self):
        self.assertIn("round 50", Q.DECLARED)


class TestArguments(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 2024]), ["allquery", "allquery_b", "learned_seed1337", "learned_seed2024"])

    def test_arm_tokens(self):
        self.assertEqual(Q.arm_tokens([7], {7: (0.25, 0.5)}), ["--arm", "allquery=allquery", "--arm", "allquery_b=allquery",
                                                               "--arm", "learned_seed7=learned:seed7:0.25:0.5"])

    def test_probs_tokens_in_seed_order(self):
        self.assertEqual(Q.probs_tokens({2024: "b.bin", 7: "a.bin"}), ["--probs", "seed7=a.bin", "--probs", "seed2024=b.bin"])


class TestChooseBand(unittest.TestCase):
    # Two nodes, both tested in a row. Visible node probabilities .9 .2 .8 .7 .95; hidden .1 .3 .05.
    PROBS = np.array([[0.9, 0.2], [0.8, 0.1], [0.3, 0.7], [0.95, 0.05]])
    VIS = np.array([[1, 1], [1, 0], [0, 1], [1, 0]], bool)

    def test_hand_case_without_clamp(self):
        # drop budget 0: no visible node below tau_lo, so tau_lo is 0.2; rise budget 0: no hidden node above tau_hi, 0.3.
        lo, hi = Q.choose_band(self.PROBS, self.VIS, TREE2, drop_budget=0.0, rise_budget=0.0)
        self.assertAlmostEqual(lo, 0.2)
        self.assertAlmostEqual(hi, 0.3)

    def test_budgets_are_respected(self):
        lo, hi = Q.choose_band(self.PROBS, self.VIS, TREE2, drop_budget=0.2, rise_budget=0.34)
        # tau_lo would be 0.7 and tau_hi 0.1 (only the hidden 0.3 rises above it): the crossed band lowers tau_lo to 0.1,
        # so both budgets hold (audit S2)
        self.assertAlmostEqual(lo, 0.1)
        self.assertAlmostEqual(hi, 0.1)

    def test_band_is_ordered(self):
        lo, hi = Q.choose_band(self.PROBS, self.VIS, TREE2)
        self.assertLessEqual(lo, hi)

    def test_bad_inputs_raise(self):
        with self.assertRaises(ValueError):
            Q.choose_band(self.PROBS, self.VIS[:2], TREE2)
        with self.assertRaises(ValueError):
            Q.choose_band(self.PROBS * 2.0, self.VIS, TREE2)
        with self.assertRaises(ValueError):
            Q.choose_band(self.PROBS, self.VIS, TREE2, drop_budget=-0.1)


TREE2 = _tree([-1, -1], [-1, -1], [0, 1])  # two unlinked leaves: only the node count matters to choose_band


class TestReachedGroups(unittest.TestCase):
    def test_subtree_dropped_below_tau(self):
        probs = np.array([[0.9, 0.1, 0.9], [0.2, 0.9, 0.9]])
        got = Q.reached_groups(probs, 0.5, TREE3)
        np.testing.assert_array_equal(got, [[False, True], [False, False]])

    def test_tau_zero_reaches_every_group(self):
        probs = np.array([[0.0, 0.0, 0.0]])
        np.testing.assert_array_equal(Q.reached_groups(probs, 0.0, TREE3), [[True, True]])

    def test_hole_shares(self):
        visible = np.array([[1, 1], [1, 0], [0, 0]], bool)
        reached = np.array([[1, 0], [1, 0], [0, 0]], bool)
        pooled, worst = Q.hole_shares(visible, reached)
        self.assertAlmostEqual(pooled, 1.0 / 3.0)
        self.assertAlmostEqual(worst, 0.5)


class TestBinaryLayouts(unittest.TestCase):
    def test_tree_bytes_length_and_count(self):
        blob = Q.tree_bytes(TREE3)
        self.assertEqual(len(blob), 4 + 3 * 3 * 4 + 2 * 3 * 3 * 4)  # N, left/right/group, box_min/box_max
        self.assertEqual(int(np.frombuffer(blob[:4], "<i4")[0]), 3)

    def test_probs_bytes_layout_and_range(self):
        blob = Q.probs_bytes(np.array([[0.5, 0.25, 1.0], [0.0, 0.0, 0.75]]), 3)
        self.assertEqual(len(blob), 2 * 3 * 4)
        self.assertEqual(np.frombuffer(blob, "<f4").reshape(2, 3)[0, 2], np.float32(1.0))
        with self.assertRaises(ValueError):
            Q.probs_bytes(np.array([[1.5, 0.0, 0.0]]), 3)
        with self.assertRaises(ValueError):
            Q.probs_bytes(np.zeros((2, 2)), 3)


class TestPassTimes(unittest.TestCase):
    def test_adds_gpu_and_cpu(self):
        np.testing.assert_allclose(Q.pass_times(np.array([1.0, 2.0]), np.array([3.0, 4.0]), "a"), [4.0, 6.0])

    def test_shape_and_positivity(self):
        with self.assertRaises(ValueError):
            Q.pass_times(np.ones(2), np.ones(3), "a")
        with self.assertRaises(ValueError):
            Q.pass_times(np.array([0.0]), np.array([0.0]), "a")


class TestConfig(unittest.TestCase):
    def test_seeds_and_budgets(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual((CFG["drop_budget"], CFG["rise_budget"]), (0.001, 0.01))

    def test_tool_and_source_pins_recorded(self):
        import hashlib
        self.assertEqual(hashlib.sha256((REPO / CFG["tool"]).read_bytes()).hexdigest(), CFG["tool_sha256"])
        for run in CFG["source_runs"].values():
            for rel, want in {**run["group_pins"], **run["idea100_pins"]}.items():
                with self.subTest(rel=rel):
                    self.assertEqual(hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), want)

    def test_source_runs_name_three_idea_roots(self):
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["root"].endswith(f"/{mode}"))
            self.assertIn("96_occlusion_size_tiers_all_meshes", run["root"])
            self.assertIn("95_occlusion_mesh_size_tiers", run["idea95_root"])
            self.assertIn("100_occlusion_node_pruning", run["idea100_root"])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), train_stage(), probs_stage(), timing_stage(), "
                      "score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_takes_the_plan_flags(self):
        text = RUN_FLOW.read_text(encoding="utf-8") + CORE.read_text(encoding="utf-8")
        for needle in ('"--tree"', "--probs", "--arm", "_query.csv"):
            self.assertIn(needle, text)

    def test_core_has_no_torch_or_other_idea_import(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("torch", text)
        self.assertNotIn("import node_core", text)


if __name__ == "__main__":
    unittest.main()
