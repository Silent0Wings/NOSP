"""
Idea 116: the gate, the config, the regions, the scenes, the overlaps, the network, the threshold and the CSV checks. No
binaries are run; the flow module is read as text. Run: python -m unittest discover playground/116_broadphase_pair_pruning/tests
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

import broadphase_pair_pruning_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_broadphase_pair_pruning.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "broadphase_pair_pruning.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_sap", "ci_upper_vs_sap"})

    def test_declared_as_proposed(self):
        self.assertTrue(Q.DECLARED.startswith("PROPOSED 2026-11-13, not yet confirmed by the owner"))

    def test_correctness_reported_only(self):
        self.assertIn("Missed overlapping pairs (correctness) are reported only", Q.GATE)


class TestRegions(unittest.TestCase):
    def test_tree_cut_hand_tree(self):
        # 0 has children 1 and 2; 1 has children 3 and 4; 2, 3 and 4 are leaves.
        left = np.array([1, 3, -1, -1, -1])
        right = np.array([2, 4, -1, -1, -1])
        np.testing.assert_array_equal(Q.tree_cut(left, right, 1), [1, 2])
        np.testing.assert_array_equal(Q.tree_cut(left, right, 2), [2, 3, 4])
        np.testing.assert_array_equal(Q.tree_cut(left, right, 5), [2, 3, 4])

    def test_tree_cut_rejects_bad_child(self):
        with self.assertRaises(ValueError):
            Q.tree_cut(np.array([0, -1]), np.array([-1, -1]), 1)

    def test_region_ids_nearest_and_ties(self):
        lo = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
        hi = np.array([[1.0, 1.0, 1.0], [11.0, 1.0, 1.0]])
        centres = np.array([[0.5, 0.5, 0.5], [10.5, 0.5, 0.5], [5.5, 0.5, 0.5]])
        np.testing.assert_array_equal(Q.region_ids(centres, lo, hi), [0, 1, 0])

    def test_overlap_pairs_closed_boxes(self):
        boxes = np.array([[0, 0, 0, 1, 1, 1], [1, 0, 0, 2, 1, 1], [5, 5, 5, 6, 6, 6]], np.float32)
        np.testing.assert_array_equal(Q.overlap_pairs(boxes), [[0, 1]])

    def test_region_labels_hand_case(self):
        region = np.array([[0, 1], [1, 1]])
        pairs = [np.array([[0, 1]]), np.zeros((0, 2), np.int64)]
        np.testing.assert_array_equal(Q.region_labels(region, pairs, 2), [[1, 1], [0, 0]])

    def test_region_features_shape(self):
        region = np.zeros((3, 2), np.int64)
        centres = np.zeros((3, 2, 3))
        feats = Q.region_features(region, centres, np.array([1.0, 2.0]))
        self.assertEqual(feats.shape, (3, 2, len(Q.FEATURES)))
        self.assertTrue(np.isfinite(feats).all())


class TestScenes(unittest.TestCase):
    def test_split_motion_is_deterministic_and_bounded(self):
        a = Q.split_motion("test", 2, [0, 0, 0], [10, 10, 10], 7, 5, 0.2, 0.1)
        b = Q.split_motion("test", 2, [0, 0, 0], [10, 10, 10], 7, 5, 0.2, 0.1)
        self.assertEqual(a.shape, (5, 7, 6))
        self.assertEqual(a.dtype, np.float32)
        np.testing.assert_array_equal(a, b)
        centres = Q.body_centres(a)
        self.assertTrue((centres >= -1e-4).all() and (centres <= 10.0 + 1e-4).all())
        self.assertTrue((a[..., :3] <= a[..., 3:]).all())

    def test_splits_differ(self):
        a = Q.split_motion("train", 0, [0, 0, 0], [10, 10, 10], 4, 3, 0.2, 0.1)
        b = Q.split_motion("test", 0, [0, 0, 0], [10, 10, 10], 4, 3, 0.2, 0.1)
        self.assertFalse(np.array_equal(a, b))

    def test_split_motion_rejects_small_box(self):
        with self.assertRaises(ValueError):
            Q.split_motion("test", 0, [0, 0, 0], [0.1, 10, 10], 4, 3, 0.2, 0.1)


class TestNetworkAndThreshold(unittest.TestCase):
    def test_logistic_separates_a_hand_case(self):
        x = np.array([[0.0], [0.0], [1.0], [1.0]])
        y = np.array([0, 0, 1, 1])
        model = Q.fit_logistic(x, y, seed=1, epochs=300)
        p = Q.predict(model, np.array([[0.0], [1.0]]))
        self.assertLess(p[0], 0.5)
        self.assertGreater(p[1], 0.5)

    def test_choose_tau_hand_case(self):
        probs = np.array([[0.9, 0.2], [0.1, 0.8]], np.float32)
        body_region = np.array([[0, 1], [0, 0]], np.int64)
        # one overlapping pair, in frame 0, between a body in region 0 and one in region 1
        tau = Q.choose_tau(probs, body_region, np.array([0]), np.array([0]), np.array([1]), budget=0.0)
        self.assertAlmostEqual(tau, 0.2, places=6)

    def test_choose_tau_needs_a_pair(self):
        with self.assertRaises(ValueError):
            Q.choose_tau(np.ones((1, 1), np.float32), np.zeros((1, 2), np.int64), np.zeros(0, np.int64),
                         np.zeros(0, np.int64), np.zeros(0, np.int64), 0.001)


class TestFiles(unittest.TestCase):
    def test_round_trip_of_the_binary_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Q.write_regions(root / "r.bin", [[0, 0, 0]], [[1, 1, 1]])
            raw = np.fromfile(root / "r.bin", "<i4", 1)
            self.assertEqual(int(raw[0]), 1)
            Q.write_bodies(root / "b.bin", np.zeros((1, 2, 3, 6)))
            head = np.fromfile(root / "b.bin", "<i4", 3)
            self.assertEqual(head.tolist(), [1, 2, 3])
            Q.write_probs(root / "p.bin", np.zeros((1, 2, 4)))
            self.assertEqual(np.fromfile(root / "p.bin", "<i4", 3).tolist(), [1, 2, 4])

    def test_read_rows_and_checks(self):
        header = ["# tool=x", "# host_cpu=cpu", "# order_seed=1", "# warmup=0", "# repeats=1", "# scenes=1",
                  "# frames=1", "# bodies=2", "# regions=1"]
        cols = "scene,frame,arm,candidates,reported_pairs,true_pairs,kept_bodies,cpu_ns_median,cpu_ns_min"
        body = ["0,0,sap,1,1,1,2,100.0,90.0", "0,0,sap_b,1,1,1,2,101.0,91.0"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_broadphase.csv"
            path.write_text("\n".join(header + [cols] + body) + "\n", encoding="utf-8")
            head, rows = Q.read_rows(path)
        self.assertEqual(head["host_cpu"], "cpu")
        self.assertEqual(Q.header_problems(head, order_seed=1, warmup=0, repeats=1, scenes=1, frames=1, bodies=2,
                                           regions=1), [])
        self.assertEqual(Q.header_problems(head, order_seed=2, warmup=0, repeats=1, scenes=1, frames=1, bodies=2,
                                           regions=1), ["order_seed is '1', expected 2"])
        Q.check_rows(rows, 1, 1, ["sap", "sap_b"])
        with self.assertRaises(ValueError):
            Q.check_rows(rows, 1, 1, ["sap", "sap_b", "learned_seed1"])
        np.testing.assert_allclose(Q.column_sums(rows, "sap", "cpu_ns_median", 1), [100.0])


class TestConfigAndFlow(unittest.TestCase):
    def test_tool_is_not_pinned_and_policy_is_empty(self):
        self.assertEqual(CFG["tool_sha256"], "")
        self.assertEqual(CFG["cpu_required"], "")
        self.assertTrue(all(v == "" for v in CFG["pins"].values()))

    def test_recipe(self):
        self.assertEqual((CFG["bodies"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (512, 5, 20, 20261316))
        self.assertEqual(CFG["hole_budget"], 0.001)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])

    def test_stage_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        names = ["source_stage()", "tool_stage()", "tree_stage()", "motion_stage()", "train_stage()", "tau_stage()",
                 "timing_stage()", "score_stage()", "summary_stage()"]
        positions = [text.index(n) for n in names]
        self.assertEqual(positions, sorted(positions))

    def test_no_idea_python_copied(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("node_core", text)
        self.assertIn("idea96_flow", text)


if __name__ == "__main__":
    unittest.main()
