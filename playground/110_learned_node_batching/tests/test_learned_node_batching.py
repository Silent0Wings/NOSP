"""
Idea 110: the gate, the config, the pure batching rules and the stage list. Pure tests only: no binary is run, no training,
no flow is run; the flow module is read as text and the pinned files are hashed.
Run: python -m unittest discover playground/110_learned_node_batching/tests
"""
from __future__ import annotations

import hashlib
import json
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

# A hand tree: 0 root (1, 2); 1 inner (3, 4); leaves 2, 3, 4 hold groups 0, 1, 2.
LEFT = np.array([1, 3, -1, -1, -1])
RIGHT = np.array([2, 4, -1, -1, -1])
GROUP = np.array([-1, -1, 0, 1, 2])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(C.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(C.GATE_SPEC.to_dict(), C.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(C.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in C.GATE_SPEC.criteria}, {"median_ratio_vs_fixed", "ci_upper_vs_fixed"})

    def test_declared_as_proposed(self):
        self.assertTrue(C.DECLARED.startswith("PROPOSED 2026-11-13, not yet confirmed by the owner"))

    def test_reported_only_clause(self):
        self.assertIn("Image quality and correctness are reported only", C.GATE)


class TestSynthetic(unittest.TestCase):
    def test_materials_are_deterministic_and_in_range(self):
        a = C.split_materials(50, 4, 20261110)
        b = C.split_materials(50, 4, 20261110)
        np.testing.assert_array_equal(a, b)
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
            C.parents(np.array([-1, 0]), np.array([-1, -1]))  # node 0 claims child 0 (not larger)

    def test_fixed_depth_cut(self):
        np.testing.assert_array_equal(C.ancestors_at_depth(LEFT, RIGHT, GROUP, 1), [2, 1, 1])
        np.testing.assert_array_equal(C.ancestors_at_depth(LEFT, RIGHT, GROUP, 0), [0, 0, 0])
        np.testing.assert_array_equal(C.ancestors_at_depth(LEFT, RIGHT, GROUP, 9), [2, 3, 4])

    def test_cut_labels_cover_each_visible_group_once(self):
        vis = np.array([[True, True, True]])
        cut = C.cut_labels(vis, LEFT, RIGHT, GROUP, max_batch=2)
        np.testing.assert_array_equal(cut[0], [False, True, True, False, False])
        cover = C.learned_cover(cut.astype(float), 0.5, LEFT, RIGHT, GROUP)
        np.testing.assert_array_equal(cover[0], [2, 1, 1])


class TestLearnedCover(unittest.TestCase):
    def test_threshold_zero_stops_at_root(self):
        p = np.zeros((1, 5))
        np.testing.assert_array_equal(C.learned_cover(p, 0.0, LEFT, RIGHT, GROUP)[0], [0, 0, 0])

    def test_no_stop_inside_falls_to_leaves(self):
        p = np.zeros((1, 5))
        np.testing.assert_array_equal(C.learned_cover(p, 2.0, LEFT, RIGHT, GROUP)[0], [2, 3, 4])

    def test_topmost_stop_wins(self):
        p = np.array([[0.9, 0.9, 0.0, 0.0, 0.0]])
        np.testing.assert_array_equal(C.learned_cover(p, 0.5, LEFT, RIGHT, GROUP)[0], [0, 0, 0])

    def test_rejects_bad_shape_and_nan(self):
        with self.assertRaises(ValueError):
            C.learned_cover(np.zeros((1, 4)), 0.5, LEFT, RIGHT, GROUP)
        with self.assertRaises(ValueError):
            C.learned_cover(np.array([[np.nan] * 5]), 0.5, LEFT, RIGHT, GROUP)


class TestBatchIds(unittest.TestCase):
    def test_dense_ids_per_node_and_material(self):
        vis = np.array([[True, True, False]])
        cover = np.array([[1, 1, 1]])
        material = np.array([0, 1, 0])
        ids = C.batch_ids(vis, cover, material)
        np.testing.assert_array_equal(ids[0], [0, 1, -1])

    def test_draw_calls_count_distinct_ids(self):
        ids = np.array([[0, 0, 1, -1], [-1, -1, -1, -1]], np.int32)
        np.testing.assert_array_equal(C.draw_calls(ids), [2, 0])


class TestChecks(unittest.TestCase):
    def test_rows_complete(self):
        keys = [(0, "a"), (0, "b"), (1, "a")]
        problems = C.rows_complete(keys, [0, 1], ["a", "b"])
        self.assertEqual(problems, ["view 1 arm b: 0 rows"])

    def test_direction_sums(self):
        out = C.direction_sums([1.0, 2.0, 3.0], [0, 0, 5], [0, 5])
        np.testing.assert_allclose(out, [3.0, 3.0])

    def test_direction_not_listed(self):
        with self.assertRaises(ValueError):
            C.direction_sums([1.0], [7], [0, 5])


class TestConfig(unittest.TestCase):
    def test_pins_empty_until_the_main_session_fills_them(self):
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")

    def test_recipe(self):
        self.assertEqual((CFG["fixed_depth"], CFG["max_batch"], CFG["tau"]), (6, 64, 0.5))
        self.assertEqual((CFG["materials"], CFG["materials_seed"]), (4, 20261110))
        self.assertEqual(CFG["train_seeds"], [1337, 2024, 7])

    def test_full_run_lists_9_meshes(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["input_pins"]), 18)  # merged mesh and poses per mesh


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), train_stage(), batches_stage(), timing_stage(), "
                      "score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_reads_batch_files(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("batches:", "--groups", "--views", "_draw.csv"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
