"""
Idea 114: the gate, the config shape, the hint rows, the pixels, the file layouts, the gate sums and the stage list. No binary
is run and no network is trained; the flow module is read as text.
Run: python -m unittest discover playground/114_pick_ray_first_node/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pick_ray_first_node_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_pick_ray_first_node.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x114_pick_ray_first_node.cpp"
CFG = json.loads((IDEA / "configs" / "pick_ray_first_node.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_declared_as_proposed(self):
        self.assertIn("PROPOSED 2026-11-13, not yet confirmed by the owner", Q.DECLARED)

    def test_correctness_reported_only(self):
        self.assertIn("are reported only", Q.GATE)


class TestHints(unittest.TestCase):
    def test_top_k_leaves_best_first(self):
        group_of_node = np.array([-1, -1, 0, 1, 2])  # nodes 2, 3, 4 are leaves
        keep = np.array([[0.9, 0.1, 0.2, 0.8, 0.5],
                         [0.0, 0.0, 0.3, 0.3, 0.1]])
        out = Q.hint_rows(keep, group_of_node, 2)
        np.testing.assert_array_equal(out, [[1, 2], [0, 1]])  # ties by node id: node 2 before node 3

    def test_pads_with_minus_one(self):
        out = Q.hint_rows(np.array([[0.5, 0.6]]), np.array([0, 1]), 4)
        np.testing.assert_array_equal(out, [[1, 0, -1, -1]])

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            Q.hint_rows(np.ones((1, 3)), np.array([0, 1]), 1)
        with self.assertRaises(ValueError):
            Q.hint_rows(np.array([[np.nan, 0.1]]), np.array([0, 1]), 1)
        with self.assertRaises(ValueError):
            Q.hint_rows(np.ones((1, 2)), np.array([-1, -1]), 1)


class TestPixels(unittest.TestCase):
    def test_deterministic_and_in_bounds(self):
        a = Q.split_pick_pixels(20261114, 64, 1024, 768)
        b = Q.split_pick_pixels(20261114, 64, 1024, 768)
        np.testing.assert_array_equal(a, b)
        self.assertEqual(a.shape, (64, 2))
        self.assertTrue((a[:, 0] >= 0).all() and (a[:, 0] < 1024).all())
        self.assertTrue((a[:, 1] >= 0).all() and (a[:, 1] < 768).all())

    def test_other_seed_differs(self):
        self.assertFalse(np.array_equal(Q.split_pick_pixels(1, 32, 64, 64), Q.split_pick_pixels(2, 32, 64, 64)))


class TestFiles(unittest.TestCase):
    def test_tree_file_round_trip(self):
        left = np.array([1, 3, -1, -1, -1])
        right = np.array([2, 4, -1, -1, -1])
        group = np.array([-1, -1, 0, 1, 2])  # three leaves; node 1 is an inner node
        tris = [np.array([0, 1]), np.array([2]), np.array([3, 4, 5])]
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_tree_file(Path(d) / "tree.bin", left, right, group, tris)
            back = Q.read_tree_file(path)
        np.testing.assert_array_equal(back["left"], left)
        np.testing.assert_array_equal(back["right"], right)
        np.testing.assert_array_equal(back["group"], group)
        np.testing.assert_array_equal(back["offsets"], [0, 2, 3, 6])
        np.testing.assert_array_equal(back["tris"], [0, 1, 2, 3, 4, 5])

    def test_tree_file_rejects_bad_leaf_ids(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                Q.write_tree_file(Path(d) / "t.bin", [-1], [-1], [5], [np.array([0])])

    def test_hint_file_layout(self):
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_hint_file(Path(d) / "h.bin", np.array([[3, -1], [0, 2]]))
            raw = np.fromfile(path, dtype="<i4")
        np.testing.assert_array_equal(raw, [3, -1, 0, 2])

    def test_pixel_file_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_pixels(Path(d) / "p.csv", np.array([[1, 2], [3, 4]]))
            self.assertEqual(path.read_text(encoding="utf-8"), "1,2\n3,4\n")


class TestGateSums(unittest.TestCase):
    def test_view_values_in_view_order(self):
        rows = [{"view": "5", "arm": "baseline", "median_ns": "2.0"},
                {"view": "3", "arm": "baseline", "median_ns": "1.0"},
                {"view": "5", "arm": "hint_seed1", "median_ns": "9.0"}]
        np.testing.assert_array_equal(Q.view_values(rows, "baseline", [3, 5]), [1.0, 2.0])

    def test_view_values_missing_or_duplicate(self):
        rows = [{"view": "3", "arm": "baseline", "median_ns": "1.0"}]
        with self.assertRaises(ValueError):
            Q.view_values(rows, "baseline", [3, 5])
        with self.assertRaises(ValueError):
            Q.view_values(rows + rows, "baseline", [3])

    def test_direction_sums(self):
        out = Q.direction_sums(np.array([1.0, 2.0, 4.0]), np.array([10, 20, 10]), [10, 20, 30])
        np.testing.assert_array_equal(out, [5.0, 2.0, 0.0])


class TestToolArguments(unittest.TestCase):
    def test_argv_shape(self):
        args = Q.tool_arguments(mesh_args=["--mesh", "m.obj"], tree="t.bin", poses="p.csv", view_rows="r.txt",
                                pixels="px.csv", out="o", width=1024, height=768, fovy=45.0, warmup=5, repeats=20,
                                order_seed=7, arms=["baseline=bvh", "hint_seed1=hint:h.bin"])
        self.assertEqual(args[:2], ["--mesh", "m.obj"])
        self.assertIn("--pixels", args)
        self.assertEqual(args.count("--arm"), 2)
        self.assertEqual(args[args.index("--fovy") + 1], "45")

    def test_arm_needs_equals(self):
        with self.assertRaises(ValueError):
            Q.tool_arguments(mesh_args=[], tree="t", poses="p", view_rows="r", pixels="x", out="o", width=1, height=1,
                             fovy=1.0, warmup=0, repeats=1, order_seed=0, arms=["nokind"])


class TestConfig(unittest.TestCase):
    def test_pins_and_hashes_are_empty(self):
        self.assertEqual(CFG["tool_sha256"], "")
        self.assertTrue(all(not v for v in CFG["pins"].values()))
        self.assertTrue(all(not m["sha256"] for m in CFG["models"].values()))

    def test_recipe(self):
        self.assertEqual((CFG["rays"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (512, 5, 20, 20261314))
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), hints_stage(), pick_stage(), score_stage(), "
                      "summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_has_both_arm_kinds_and_exact_walk(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("\"bvh\"", "\"hint:\"", "ClosestHit", "--pixels", "_pick.csv", "hit_checksum"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
