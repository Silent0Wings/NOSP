"""
Idea 115: the gate, the config, the pure helpers, the header and trace contract with the tool, and the stage list. No
binaries are run; the tool and the flow are read as text.
Run: python -m unittest discover playground/115_gameplay_ray_skip/tests
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gameplay_ray_skip_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_gameplay_ray_skip.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "gameplay_ray_skip_core.py"
CPP = IDEA / "cpp" / "src"
TOOL_SRC = CPP / "nosp_x115_gameplay_ray_skip.cpp"
TINYBVH_CPP = CPP / "x115_tinybvh.cpp"
TINYBVH_HPP = CPP / "x115_tinybvh.hpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
CFG = json.loads((IDEA / "configs" / "gameplay_ray_skip.json").read_text(encoding="utf-8"))


def _squash(text: str) -> str:
    return " ".join(text.split())


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(_squash(Q.GATE), _squash(PLAN.read_text(encoding="utf-8")))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_declared_by_the_owner(self):
        self.assertIn("declared 2026-11-13 by the owner", Q.DECLARED)

    def test_holes_reported_only(self):
        self.assertIn("are reported only", Q.GATE)

    def test_ablations_are_named_and_reported_only(self):
        self.assertEqual(Q.ABLATIONS, ("distance", "constant"))
        self.assertNotIn("ablation", Q.GATE)
        self.assertIn("ablations", Q.GATE_SPEC.notes)


class TestArms(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 7]), ["full", "full_b", "gameplay_seed1337", "gameplay_seed7"])

    def test_all_arm_names_adds_the_ablations(self):
        self.assertEqual(Q.all_arm_names([7]), ["full", "full_b", "gameplay_seed7", "distance_seed7", "constant_seed7"])

    def test_gameplay_arm(self):
        self.assertEqual(Q.gameplay_arm(2024), "gameplay_seed2024")

    def test_unknown_ablation_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.ablation_arm("random", 1)


class TestTargets(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.centroids = rng.uniform(-1.0, 1.0, size=(40, 3))

    def test_count_and_dtype(self):
        pts = Q.split_targets(self.centroids, 12, 20261115)
        self.assertEqual(pts.shape, (12, 3))
        self.assertEqual(pts.dtype, np.float32)

    def test_deterministic_for_a_seed(self):
        a = Q.split_targets(self.centroids, 12, 20261115)
        b = Q.split_targets(self.centroids, 12, 20261115)
        np.testing.assert_array_equal(a, b)

    def test_without_replacement(self):
        pts = Q.split_targets(self.centroids, 40, 5)
        self.assertEqual(len({tuple(p) for p in pts.tolist()}), 40)

    def test_points_are_centroids(self):
        pts = Q.split_targets(self.centroids, 10, 9)
        for p in pts.astype(np.float64):
            self.assertTrue(np.any(np.all(np.isclose(self.centroids, p, atol=1e-6), axis=1)))

    def test_count_out_of_range(self):
        with self.assertRaises(ValueError):
            Q.split_targets(self.centroids, 41, 1)
        with self.assertRaises(ValueError):
            Q.split_targets(self.centroids, 0, 1)

    def test_bad_centroids(self):
        with self.assertRaises(ValueError):
            Q.split_targets(np.zeros((4, 2)), 2, 1)
        with self.assertRaises(ValueError):
            Q.split_targets(np.array([[np.nan, 0.0, 0.0]]), 1, 1)


class TestRemoval(unittest.TestCase):
    def test_below_tau_is_removed(self):
        out = Q.removed_groups(np.array([0.1, 0.5, 0.9]), 0.5)
        np.testing.assert_array_equal(out, [1, 0, 0])
        self.assertEqual(out.dtype, np.uint8)

    def test_tau_zero_removes_nothing(self):
        np.testing.assert_array_equal(Q.removed_groups(np.array([0.0, 0.3]), 0.0), [0, 0])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.removed_groups(np.array([0.5]), float("nan"))
        with self.assertRaises(ValueError):
            Q.removed_groups(np.array([1.5]), 0.5)


class TestAblations(unittest.TestCase):
    def setUp(self):
        self.centroids = np.array([[0.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0], [3.0, 0, 0]])
        self.cams = np.array([[0.0, 0, 0], [3.0, 0, 0]])

    def test_distance_removes_the_farthest_as_many_as_the_network(self):
        removed = np.array([[1, 1, 0, 0], [0, 0, 1, 0]])
        out = Q.distance_probs(self.centroids, self.cams, removed)
        self.assertEqual(out.dtype, np.float32)
        # View 0 (camera at group 0): the two farthest, groups 3 and 2, are removed (prob 0); groups 0 and 1 kept.
        np.testing.assert_array_equal(out[0], [1, 1, 0, 0])
        # View 1 (camera at group 3): one removed, the farthest, group 0.
        np.testing.assert_array_equal(out[1], [0, 1, 1, 1])
        # The same count per view as the network: removed groups = sum of the input row.
        np.testing.assert_array_equal((out < 0.5).sum(axis=1), removed.sum(axis=1))

    def test_distance_respects_the_removable_groups(self):
        removed = np.array([[1, 0, 0, 0]])
        out = Q.distance_probs(self.centroids, self.cams[:1], removed, removable=[True, True, False, True])
        # The farthest group (3) is removable, so it is removed; a count above the removable groups raises.
        np.testing.assert_array_equal(out[0], [1, 1, 1, 0])
        with self.assertRaises(ValueError):
            Q.distance_probs(self.centroids, self.cams[:1], [[1, 1, 1, 1]], removable=[True, False, False, False])

    def test_distance_shape_errors(self):
        with self.assertRaises(ValueError):
            Q.distance_probs(self.centroids, self.cams, np.zeros((1, 4)))

    def test_constant_is_the_mean_on_every_view(self):
        probs = np.array([[0.2, 0.8], [0.4, 0.6]], np.float32)
        out = Q.constant_probs(probs)
        self.assertEqual(out.shape, (2, 2))
        np.testing.assert_allclose(out, [[0.3, 0.7], [0.3, 0.7]], rtol=1e-6)

    def test_constant_rejects_bad_probabilities(self):
        with self.assertRaises(ValueError):
            Q.constant_probs(np.array([[1.5]]))


class TestBlocked(unittest.TestCase):
    def test_hit_before_the_end_blocks(self):
        out = Q.blocked(np.array([0.5, 1.5, 0.2]), np.array([3, 3, 4294967295]), 4294967295)
        np.testing.assert_array_equal(out, [True, False, False])

    def test_segment_end_is_below_one(self):
        self.assertLess(Q.SEGMENT_END, 1.0)
        self.assertGreater(Q.SEGMENT_END, 0.9)

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.blocked(np.zeros(2), np.zeros(3), 0)


class TestHeaderAndGuard(unittest.TestCase):
    GOOD = {"power_start": "1", "power_end": "1", "allow_battery": "0", "order_seed": "20261315", "warmup": "5",
            "repeats": "20", "queries": "512", "passes_per_sample": "8", "adjacent_same_arm": "0",
            "walk_mismatches": "0"}

    def _header(self, **changes):
        h = dict(self.GOOD)
        h.update(changes)
        return h

    def _ok(self, header, **kw):
        args = dict(order_seed=20261315, warmup=5, repeats=20, queries=512, passes=8, allow_battery=False)
        args.update(kw)
        return Q.tool_header_problems(header, **args)

    def test_good_header_has_no_problem(self):
        self.assertEqual(self._ok(self._header()), [])

    def test_missing_key_is_a_problem(self):
        h = self._header()
        del h["passes_per_sample"]
        self.assertTrue(self._ok(h))

    def test_wrong_values_are_problems(self):
        self.assertTrue(self._ok(self._header(repeats="19")))
        self.assertTrue(self._ok(self._header(adjacent_same_arm="3")))
        self.assertTrue(self._ok(self._header(power_end="0")))

    def test_battery_allowed_skips_the_power_check(self):
        self.assertEqual(self._ok(self._header(power_end="0", allow_battery="1"), allow_battery=True), [])

    def test_guard_passes_a_real_choice(self):
        removed = np.array([[1, 0, 0, 0], [0, 1, 0, 0]])
        out = Q.learned_arm_problems(removed, [3, 2], [48, 35], [50, 36])  # 83 of 86 blocked answers kept
        self.assertEqual(out, [])

    def test_guard_same_on_every_view(self):
        removed = np.array([[1, 0, 0, 0], [1, 0, 0, 0]])
        self.assertTrue(any("same removal" in p for p in Q.learned_arm_problems(removed, [3, 2], [40, 35], [50, 36])))

    def test_guard_keeps_or_drops_everything(self):
        keep_all = np.zeros((2, 4), np.int64)
        drop_all = np.ones((2, 4), np.int64)
        self.assertTrue(any("keeps every group" in p for p in Q.learned_arm_problems(keep_all, [3, 2], [50, 50], [50, 50])))
        self.assertTrue(any("drops every group" in p for p in Q.learned_arm_problems(drop_all, [3, 2], [0, 0], [50, 36])))

    def test_guard_nothing_skipped(self):
        removed = np.array([[1, 0], [0, 1]])
        self.assertTrue(any("skips no subtree" in p for p in Q.learned_arm_problems(removed, [0, 0], [40, 35], [50, 36])))

    def test_guard_keeps_under_ninety_percent(self):
        removed = np.array([[1, 0], [0, 1]])
        out = Q.learned_arm_problems(removed, [3, 2], [40, 35], [50, 60])
        self.assertTrue(any("< 0.9" in p for p in out))

    def test_guard_full_arm_blocks_nothing(self):
        removed = np.array([[1, 0], [0, 1]])
        self.assertTrue(any("blocks no query" in p for p in Q.learned_arm_problems(removed, [3, 2], [0, 0], [0, 0])))


class TestConfig(unittest.TestCase):
    def test_pins_and_digest_are_strings(self):
        # Empty pins end the run INCOMPLETE; this file never invents a digest.
        self.assertIsInstance(CFG["tool_sha256"], str)
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertIsInstance(want, str)
                self.assertTrue((REPO / rel).is_file(), rel)

    def test_queries_and_recipe(self):
        self.assertEqual(CFG["queries"], Q.RAYS)
        self.assertEqual((CFG["warmup"], CFG["repeats"]), (5, 20))
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)

    def test_seeds_are_the_reference_three(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])

    def test_no_unused_idea_96_key(self):
        self.assertNotIn("idea96_flow", CFG)

    def test_quick_queries_fit_the_quick_groups(self):
        # The quick pair has 29 groups; 512 targets cannot be drawn from them (audit re-check S1-1).
        self.assertEqual(CFG["quick_queries"], 16)
        self.assertLess(CFG["quick_queries"], 29)


class TestContractWithTool(unittest.TestCase):
    def test_segment_end_matches_the_tool(self):
        m = re.search(r"constexpr float kSegmentEnd = ([0-9.]+)f;", TOOL_SRC.read_text(encoding="utf-8"))
        self.assertIsNotNone(m)
        self.assertEqual(float(m.group(1)), Q.SEGMENT_END)

    def test_passes_per_sample_matches_the_tool(self):
        m = re.search(r"constexpr std::uint32_t kPassesPerSample = (\d+);", TOOL_SRC.read_text(encoding="utf-8"))
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), CFG["passes_per_sample"])

    def test_trace_columns_match_the_tool(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn('"view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits\\n"', text)
        self.assertEqual(Q.TRACE_COLUMNS, ("view", "arm", "rays", "nodes_visited", "ns_median", "ns_min", "changed_hits",
                                           "removed_tris", "blocks_off", "hits"))

    def test_header_keys_match_the_tool(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for key in ("power_start", "power_end", "allow_battery", "order_seed", "warmup", "repeats", "queries",
                    "passes_per_sample", "adjacent_same_arm", "walk_mismatches", "groups"):
            with self.subTest(key=key):
                self.assertIn(f"{key}=", text)

    def test_tool_walks_a_copy_with_tmax(self):
        hpp = TINYBVH_HPP.read_text(encoding="utf-8")
        cpp = TINYBVH_CPP.read_text(encoding="utf-8")
        self.assertIn("float tMax", hpp)
        self.assertIn("float tBest = tMax;", cpp)
        self.assertNotIn("x103", cpp + hpp)  # the copy names no idea 103 symbol

    def test_cmake_builds_the_copy_not_idea_103(self):
        text = CMAKE.read_text(encoding="utf-8")
        self.assertIn("src/x115_tinybvh.cpp", text)
        self.assertNotIn("playground/103_occlusion_ray_subtree_skip", text)

    def test_tool_includes_the_provenance_header(self):
        self.assertIn('#include "nosp/spatial/DatasetProvenance.hpp"', TOOL_SRC.read_text(encoding="utf-8"))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [F103.source_stage(), run103_stage(), tool_stage(), targets_stage(), timing_stage(), "
                      "score_stage(),\n          summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_loads_idea_103_by_path(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_load("idea103_flow", CFG["idea103_flow"])', text)

    def test_no_header_checker_from_another_idea(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("G.header_problems", text)
        self.assertNotIn("F103._pin_check", text)  # its message names idea 103's config (re-audit S2-2)
        self.assertIn('ctx.p["queries"]', text)
        self.assertNotIn("CFG[\"pins\"], state_rel", text)

    def test_degenerate_guard_is_in_the_score_stage(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("Q.learned_arm_problems(", text)
        self.assertIn("BLOCKED: degenerate learned arm", text)

    def test_tool_times_the_walk(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("trees[u].Pass(", "MarkDisabled", "MarkGroupRemoval", "--targets", "_trace.csv", "kSegmentEnd"):
            self.assertIn(needle, text)
        self.assertNotIn("GpuDrawTimer", text)


if __name__ == "__main__":
    unittest.main()


class TestRemovalProblemsBeforeTiming(unittest.TestCase):
    """Pre-build checklist item 7: the output-only guard, run before any timing."""

    def test_flags_constant_all_and_none(self):
        self.assertTrue(Q.removal_problems(np.ones((3, 4))))
        self.assertTrue(Q.removal_problems(np.zeros((3, 4))))
        self.assertTrue(Q.removal_problems(np.array([[1, 0], [1, 0]])))

    def test_accepts_a_view_dependent_removal(self):
        self.assertEqual(Q.removal_problems(np.array([[1, 0], [0, 1]])), [])

    def test_runs_in_the_timing_stage_before_the_tool(self):
        text = (Path(__file__).resolve().parents[1] / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        start = text.index("def timing_stage")
        self.assertLess(text.index("Q.removal_problems", start), text.index("args: List[Any] = [TOOL", start))
