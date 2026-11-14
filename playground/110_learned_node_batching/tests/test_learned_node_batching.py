"""
Idea 110: the gate, the config, the cost model (subtree draws), the cut rules, the network-must-decide guard, and the text of
the flow and the tool. Pure tests only: no binary is run, no training, no flow is run; the flow is read as text.
Run: python -m unittest discover playground/110_learned_node_batching/tests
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

import learned_node_batching_core as C  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_learned_node_batching.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x110_learned_node_batching.cpp"
CFG = json.loads((IDEA / "configs" / "learned_node_batching.json").read_text(encoding="utf-8"))
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# A hand tree: 0 root (1, 2); 1 inner (3, 4); leaves 2, 3, 4 hold groups 0, 1, 2.
LEFT = np.array([1, 3, -1, -1, -1])
RIGHT = np.array([2, 4, -1, -1, -1])
GROUP = np.array([-1, -1, 0, 1, 2])
MATERIAL = np.array([0, 0, 1])   # group 0 and 1 material 0, group 2 material 1
TRIS = np.array([1, 2, 3])


def tree():
    return C.Tree(LEFT, RIGHT, GROUP, MATERIAL, TRIS)


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(C.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(C.GATE_SPEC.to_dict(), C.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(C.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in C.GATE_SPEC.criteria}, {"median_ratio_vs_fixed", "ci_upper_vs_fixed"})

    def test_declared_as_redesigned_and_tagged(self):
        self.assertTrue(C.DECLARED.startswith("REDESIGNED 2026-11-13, owner round 51 item 5"))
        self.assertIn("[ambigious] [need revision]", C.DECLARED)

    def test_gate_names_the_model_guard_and_the_reported_ablations(self):
        for text in ("hidden groups included", "a draws + b triangles", "never PASS", "recorded as unearned",
                     "no shell where a cut beats the root", "the shells are recorded per mesh",
                     "Depth 0 and the leaf cut are reported ablations", "larger of its CPU submission time and its GPU time"):
            self.assertIn(text, C.GATE)


class TestSynthetic(unittest.TestCase):
    def test_materials_are_deterministic_and_in_range(self):
        a = C.split_materials(50, 4, 20261110)
        np.testing.assert_array_equal(a, C.split_materials(50, 4, 20261110))
        self.assertTrue(((a >= 0) & (a < 4)).all())

    def test_materials_reject_empty(self):
        with self.assertRaises(ValueError):
            C.split_materials(0, 4, 1)


class TestTree(unittest.TestCase):
    def test_depths_and_parents(self):
        np.testing.assert_array_equal(C.depths(LEFT, RIGHT), [0, 1, 1, 2, 2])
        np.testing.assert_array_equal(C.parents(LEFT, RIGHT), [-1, 0, 0, 1, 1])

    def test_child_must_follow_parent(self):
        with self.assertRaises(ValueError):
            C.parents(np.array([-1, 0]), np.array([-1, -1]))

    def test_members_and_triangles_per_node_and_material(self):
        t = tree()
        np.testing.assert_array_equal(t.members[0], [0, 1, 2])
        np.testing.assert_array_equal(t.members[1], [1, 2])
        np.testing.assert_array_equal(t.T[0], [3, 3])   # material 0: 1 + 2; material 1: 3
        np.testing.assert_array_equal(t.T[1], [2, 3])

    def test_fixed_cuts(self):
        t = tree()
        np.testing.assert_array_equal(C.fixed_cut(t, 0), [True, False, False, False, False])  # root
        np.testing.assert_array_equal(C.fixed_cut(t, 1), [False, True, True, False, False])
        np.testing.assert_array_equal(C.fixed_cut(t, 2), [False, False, True, True, True])   # leaves past depth 1
        np.testing.assert_array_equal(C.fixed_cut(t, 9), [False, False, True, True, True])   # the leaf cut


class TestSubtreeDraws(unittest.TestCase):
    def test_a_stop_draws_hidden_groups_too(self):
        t = tree()
        vis = np.array([[False, True, True]])
        root = np.array([[True, False, False, False, False]])
        node1 = np.array([[False, True, False, False, False]])
        s_root = C.cut_stats(vis, t, root, rho=0.5)
        s_node = C.cut_stats(vis, t, node1, rho=0.5)
        self.assertEqual(int(s_root["drawn_tris"][0]), 6)   # hidden group 0 is drawn under the root
        self.assertEqual(int(s_node["drawn_tris"][0]), 5)
        self.assertEqual(int(s_node["visible_tris"][0]), 5)  # no wasted triangle under node 1
        self.assertEqual(int(s_root["visible_tris"][0]), 5)
        self.assertEqual(int(s_root["draws"][0]), 2)        # one draw per material present under the root

    def test_optimal_cut_prefers_the_cheaper_subtree(self):
        t = tree()
        vis = np.array([[False, True, True]])  # group 0 hidden: node 1 holds only visible groups
        cut = C.optimal_cut(vis, t, rho=0.5)
        np.testing.assert_array_equal(cut[0], [False, True, False, False, False])

    def test_optimal_cut_keeps_the_root_when_it_is_cheapest(self):
        t = tree()
        cut = C.optimal_cut(np.array([[True, True, True]]), t, rho=1e6)
        np.testing.assert_array_equal(cut[0], [True, False, False, False, False])

    def test_cut_covers_each_visible_group_once(self):
        t = tree()
        vis = np.array([[True, False, True], [True, True, True]])
        cut = C.optimal_cut(vis, t, rho=2.0)
        for v in range(2):
            covered = np.zeros(3, int)
            for k in np.flatnonzero(cut[v]):
                covered[t.members[k]] += 1
            np.testing.assert_array_equal(covered[vis[v]], 1)


class TestWalk(unittest.TestCase):
    def test_root_stop_is_the_cut(self):
        cut = C.walk_cut(np.array([[0.9, 0.1, 0.1, 0.1, 0.1]]), 0.5, tree())
        np.testing.assert_array_equal(cut[0], [True, False, False, False, False])

    def test_inner_stop_and_leaf_below_it(self):
        cut = C.walk_cut(np.array([[0.1, 0.9, 0.1, 0.1, 0.1]]), 0.5, tree())
        np.testing.assert_array_equal(cut[0], [False, True, True, False, False])

    def test_threshold_zero_is_the_root_and_two_is_the_leaves(self):
        p = np.zeros((1, 5))
        np.testing.assert_array_equal(C.walk_cut(p, 0.0, tree())[0], [True, False, False, False, False])
        np.testing.assert_array_equal(C.walk_cut(p, 2.0, tree())[0], [False, False, True, True, True])

    def test_rejects_bad_shape_and_nan(self):
        with self.assertRaises(ValueError):
            C.walk_cut(np.zeros((1, 4)), 0.5, tree())
        with self.assertRaises(ValueError):
            C.walk_cut(np.array([[np.nan] * 5]), 0.5, tree())


class TestBestDepthAndStreams(unittest.TestCase):
    def test_best_fixed_depth_on_a_big_call_cost_is_the_root(self):
        depth, totals = C.best_fixed_depth(np.array([[True, True, True]]), tree(), 1e6, 2)
        self.assertEqual(depth, 0)
        self.assertEqual(len(totals), 3)

    def test_draw_stream_layout(self):
        vis = np.array([[False, True, True]])
        stream = C.draw_stream(vis, tree(), np.array([[False, True, False, False, False]]))
        # one view: 2 draws, [1] (material 0 under node 1) then [2] (material 1)
        np.testing.assert_array_equal(stream, [2, 1, 1, 1, 2])

    def test_draw_stream_has_no_draw_without_a_visible_group(self):
        stream = C.draw_stream(np.array([[False, False, False]]), tree(), np.array([[True, False, False, False, False]]))
        np.testing.assert_array_equal(stream, [0])


class TestGuard(unittest.TestCase):
    def _masks(self, t):
        return {d: C.fixed_cut(t, d) for d in range(t.max_depth + 1)}

    def test_a_deciding_network_passes(self):
        t = tree()
        vis = np.ones((2, 3), bool)
        prob = np.array([[0.9, 0.1, 0.1, 0.1, 0.1], [0.1, 0.9, 0.1, 0.1, 0.1]])
        learned = C.walk_cut(prob, 0.5, t)
        self.assertEqual(C.degenerate_reasons(prob, 0.5, learned, C.fixed_cut(t, 1), self._masks(t)), [])

    def test_same_output_on_every_view_is_degenerate(self):
        t = tree()
        prob = np.tile([0.9, 0.1, 0.1, 0.1, 0.1], (2, 1))
        learned = C.walk_cut(prob, 0.5, t)
        self.assertIn("the output is the same on every view",
                      C.degenerate_reasons(prob, 0.5, learned, C.fixed_cut(t, 1), self._masks(t)))

    def test_keeps_or_drops_everything_is_degenerate(self):
        t = tree()
        for p, text in ((np.full((2, 5), 0.9), "keeps every node"), (np.full((2, 5), 0.1), "drops every node")):
            learned = C.walk_cut(p, 0.5, t)
            reasons = C.degenerate_reasons(p, 0.5, learned, C.fixed_cut(t, 1), self._masks(t))
            self.assertTrue(any(text in r for r in reasons), reasons)

    def test_one_constant_depth_cut_is_degenerate_even_if_not_the_gated_one(self):
        t = tree()
        prob_leaf = np.full((2, 5), 0.1)
        learned = C.walk_cut(np.array([[0.1, 0.1, 0.1, 0.1, 0.1]] * 2), 2.0, t)  # leaves on every view
        reasons = C.degenerate_reasons(prob_leaf, 0.5, learned, C.fixed_cut(t, 1), self._masks(t))
        self.assertTrue(any("constant depth-2 cut" in r for r in reasons), reasons)
        self.assertTrue(any("drops every node" in r for r in reasons), reasons)

    def test_the_gated_fixed_cut_is_degenerate(self):
        t = tree()
        prob = np.array([[0.1, 0.9, 0.1, 0.1, 0.1], [0.1, 0.9, 0.1, 0.1, 0.1]])
        learned = C.walk_cut(prob, 0.5, t)
        reasons = C.degenerate_reasons(prob, 0.5, learned, C.fixed_cut(t, 1), self._masks(t))
        self.assertIn("its cut is the best fixed depth's cut on every view", reasons)


class TestCalibrationAndShells(unittest.TestCase):
    def test_fit_recovers_known_coefficients(self):
        rng = np.random.default_rng(3)
        draws = rng.integers(1, 500, 40)
        tris = rng.integers(10, 5000, 40)
        t = 7.5 * draws + 0.25 * tris
        a, b, r2 = C.fit_cost(draws, tris, t)
        self.assertAlmostEqual(a, 7.5, places=6)
        self.assertAlmostEqual(b, 0.25, places=6)
        self.assertAlmostEqual(r2, 1.0, places=9)

    def test_fit_rejects_too_few_rows(self):
        with self.assertRaises(ValueError):
            C.fit_cost([1, 2], [3, 4], [5, 6])

    def test_shell_is_the_nearest_distance(self):
        pos = np.array([[0.0, 0.0, 1.1], [0.0, 0.0, 3.9], [0.0, 0.0, 8.2]])
        np.testing.assert_array_equal(C.shell_index(pos, [0, 0, 0], [1.0, 4.0, 8.0]), [0, 1, 2])

    def test_a_shell_qualifies_only_where_the_optimal_cut_is_cheaper(self):
        t = tree()
        vis = np.array([[False, True, True], [False, True, True], [True, True, True]])
        shells = np.array([2, 2, 4])
        tot = C.shell_totals(vis, t, shells, [2, 4, 8], rho=0.5)
        self.assertTrue(tot[2]["qualifies"])       # hidden group 0 makes the root dearer than node 1
        self.assertFalse(tot[4]["qualifies"])      # all visible: the root is the cheapest cut here
        self.assertFalse(tot[8]["qualifies"])      # no view in shell 8
        self.assertEqual(tot[8]["views"], 0)


class TestResidentAndChecks(unittest.TestCase):
    def test_resident_gb_is_arms_times_triangles_times_bytes(self):
        self.assertAlmostEqual(C.resident_gb(1_000_000, 2, 84), 2 * 84e6 / 1024 ** 3)

    def test_rows_complete(self):
        keys = [(0, "a"), (0, "b"), (1, "a")]
        self.assertEqual(C.rows_complete(keys, [0, 1], ["a", "b"]), ["view 1 arm b: 0 rows"])

    def test_direction_sums(self):
        np.testing.assert_allclose(C.direction_sums([1.0, 2.0, 3.0], [0, 0, 5], [0, 5]), [3.0, 3.0])
        with self.assertRaises(ValueError):
            C.direction_sums([1.0], [7], [0, 5])

    def test_tool_columns_carry_cpu_and_gpu(self):
        self.assertEqual(C.DRAW_COLUMNS, ("view", "arm", "kept_triangles", "draw_calls", "median_ns", "min_ns",
                                          "cpu_ns_median"))


class TestConfig(unittest.TestCase):
    def test_every_pin_is_empty_or_a_sha256(self):
        pins = dict(CFG["pins"])
        pins[CFG["tool"]] = CFG["tool_sha256"]
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins[f"{run['idea95_root']}/state.json"] = run["idea95_state_sha256"]
            pins[f"{run['idea100_root']}/state.json"] = run["idea100_state_sha256"]
            pins.update(run["input_pins"])
            pins.update(run["group_pins"])
            pins.update(run["label_pins"])
        for rel, want in pins.items():
            with self.subTest(rel=rel):
                self.assertTrue(want == "" or HEX64.match(want), want)

    def test_label_pins_cover_idea_100_files(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["label_pins"]), 36)  # 9 meshes x (2 bins, 2 row files)
        self.assertEqual(len(CFG["source_runs"]["quick"]["label_pins"]), 4)

    def test_recipe(self):
        self.assertEqual(CFG["tau"], 0.5)
        self.assertEqual((CFG["materials"], CFG["materials_seed"]), (4, 20261110))
        self.assertEqual((CFG["calib_views"], CFG["calib_grid"]), (8, 8))
        self.assertGreaterEqual(CFG["calib_repeats"], 3)
        self.assertEqual(CFG["train_seeds"], [1337, 2024, 7])
        self.assertGreaterEqual(CFG["draws"], 64)

    def test_full_run_lists_9_meshes(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["input_pins"]), 18)  # merged mesh and poses per mesh
        self.assertEqual(len(CFG["source_runs"]["full"]["group_pins"]), 9)

    def test_retired_keys_are_gone(self):
        for key in ("train_cli", "labels_root", "groups_file", "max_batch", "fixed_depth", "call_cost_triangles"):
            self.assertNotIn(key, CFG)
            self.assertFalse(any(key in run for run in CFG["source_runs"].values()), key)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = re.sub(r"\s+", " ", RUN_FLOW.read_text(encoding="utf-8"))
        self.assertIn("ctx.decide_gate(", text)
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), calibrate_stage(), train_stage(), near_stage(), "
                      "batches_stage(), timing_stage(), score_stage(), summary_stage()]", text)

    def test_guard_and_unearned_are_wired(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('Incomplete(f"BLOCKED: degenerate network', text)
        self.assertIn("recorded as unearned", text)
        self.assertNotIn("call_cost_triangles", text)

    def test_frame_cost_is_max_not_sum(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("np.maximum(G.series(rows, arm, views, \"median_ns\")", text)

    def test_tool_draws_through_the_default_shader_and_writes_pose_rows(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("batches:", "--groups", "--views", "--draws", "_draw.csv", "rlDrawVertexArray",
                       "rlGetShaderIdDefault", "rlSetUniformMatrix", "d.view = rows[v]", "colDiffuse"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
