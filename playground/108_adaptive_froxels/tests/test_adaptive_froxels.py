"""
Idea 108: the gate, the levels, the regions, the labels, the model, the seeded scene content, the timing sums and the
config pins. Pure tests only: no binary is run and no flow stage executes.
Run: python -m unittest discover playground/108_adaptive_froxels/tests
"""
from __future__ import annotations

import hashlib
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

import adaptive_froxels_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_adaptive_froxels.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x108_adaptive_froxels.cpp"
CFG = json.loads((IDEA / "configs" / "adaptive_froxels.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_fixed", "ci_upper_vs_fixed"})

    def test_declared_as_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("not yet confirmed", Q.DECLARED)

    def test_image_error_reported_only(self):
        self.assertIn("reported only", Q.GATE)


class TestLevels(unittest.TestCase):
    def test_froxel_dims(self):
        self.assertEqual(Q.froxel_dims(0), (80, 45, 64))
        self.assertEqual(Q.froxel_dims(1), (160, 90, 64))
        self.assertEqual(Q.froxel_dims(2), (320, 180, 64))

    def test_bad_level(self):
        with self.assertRaises(ValueError):
            Q.froxel_dims(3)

    def test_cheapest_levels(self):
        err = np.array([[[0.1, 0.001, 0.0], [0.5, 0.4, 0.3]]], np.float64)
        np.testing.assert_array_equal(Q.cheapest_levels(err, 0.002), [[1, 2]])

    def test_cost_proxy(self):
        out = Q.cost_proxy(np.array([[1, 1]]), np.array([0.5, 0.5]))
        np.testing.assert_allclose(out, [160 * 90 * 64])


class TestRegions(unittest.TestCase):
    # Seven nodes, breadth-first: root 0; 1 and 2 inner; leaves 3, 4 (groups 0, 1) under 1 and 5, 6 (groups 2, 3) under 2.
    LEFT = [1, 3, 5, -1, -1, -1, -1]
    RIGHT = [2, 4, 6, -1, -1, -1, -1]
    GROUP = [-1, -1, -1, 0, 1, 2, 3]

    def test_depth_one_regions(self):
        of_group, count = Q.region_ids(self.LEFT, self.RIGHT, self.GROUP, depth=1)
        np.testing.assert_array_equal(of_group, [0, 0, 1, 1])
        self.assertEqual(count, 2)

    def test_depth_two_regions_are_the_leaves(self):
        of_group, count = Q.region_ids(self.LEFT, self.RIGHT, self.GROUP, depth=2)
        np.testing.assert_array_equal(of_group, [0, 1, 2, 3])
        self.assertEqual(count, 4)

    def test_leaves_above_depth_are_own_regions(self):
        of_group, count = Q.region_ids(self.LEFT, self.RIGHT, self.GROUP, depth=4)
        np.testing.assert_array_equal(of_group, [0, 1, 2, 3])
        self.assertEqual(count, 4)

    def test_mismatched_arrays(self):
        with self.assertRaises(ValueError):
            Q.region_ids(self.LEFT, self.RIGHT[:-1], self.GROUP)


class TestCameraAndModel(unittest.TestCase):
    def test_camera_features_layout(self):
        f = Q.camera_features([[2.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(f.shape, (1, 5))
        np.testing.assert_allclose(f[0], [1.0, 0.0, 0.0, np.log(2.0), 1.0], rtol=1e-6)

    def test_camera_at_rig_centre_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.camera_features([[0.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 1.0)

    def test_softmax_fit_is_deterministic_and_separable(self):
        x = np.array([[-1.0, 1.0], [-0.5, 1.0], [0.5, 1.0], [1.0, 1.0]])
        y = np.array([[0], [0], [2], [2]])
        w1 = Q.fit_softmax(x, y, 1337, steps=2000)
        w2 = Q.fit_softmax(x, y, 1337, steps=2000)
        np.testing.assert_array_equal(w1, w2)
        np.testing.assert_array_equal(Q.predict_levels(w1, x), y)

    def test_label_outside_levels(self):
        with self.assertRaises(ValueError):
            Q.fit_softmax(np.ones((1, 2)), np.array([[3]]), 1, steps=1)


class TestSplits(unittest.TestCase):
    def test_lights_are_seeded(self):
        a = Q.split_lights(20261108, [0, 0, 0], 10.0)
        b = Q.split_lights(20261108, [0, 0, 0], 10.0)
        c = Q.split_lights(7, [0, 0, 0], 10.0)
        self.assertEqual(a.shape, (8, 7))
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(a, c))

    def test_fog_volumes_shape(self):
        self.assertEqual(Q.split_fog_volumes(20261108, [0, 0, 0], 10.0).shape, (3, 7))

    def test_camera_paths_on_shells(self):
        cams = Q.split_camera_paths(20261108, [0.0, 0.0, 0.0], [2.0, 4.0], 50)
        self.assertEqual(cams.shape, (50, 3))
        r = np.linalg.norm(cams, axis=1)
        self.assertTrue(np.all(np.isclose(r, 2.0) | np.isclose(r, 4.0)))

    def test_train_and_calibration_rows_split_cleanly(self):
        train, calib = Q.split_train_rows(10, [0, 1], 3, 0.5)
        self.assertEqual(set(train.tolist()) | set(calib.tolist()), set(range(2, 10)))
        self.assertFalse(set(train.tolist()) & set(calib.tolist()))
        self.assertFalse({0, 1} & (set(train.tolist()) | set(calib.tolist())))


class TestTimingSums(unittest.TestCase):
    def test_pooled_sums_per_direction(self):
        rows = [{"view": 0, "arm": "a", "gpu_ns_median": 2.0}, {"view": 1, "arm": "a", "gpu_ns_median": 3.0}]
        out = Q.pooled_sums(rows, "a", [0, 1], [5, 7], np.array([5, 7]))
        np.testing.assert_allclose(out, [2.0, 3.0])

    def test_missing_view_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.series([{"view": 0, "arm": "a", "gpu_ns_median": 1.0}], "a", [0, 1])

    def test_read_timing_csv(self):
        text = ("# renderer=NVIDIA GeForce RTX 3080 Laptop GPU\n"
                "view,arm,froxels,gpu_ns_median,gpu_ns_min,cpu_ns_median,image_error_mean\n"
                "0,fixed,921600,1000.5,990.0,12.0,0.001\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "timing.csv"
            path.write_text(text, encoding="utf-8")
            header, rows = Q.read_timing_csv(path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
        self.assertEqual(rows[0]["froxels"], 921600)
        self.assertAlmostEqual(rows[0]["gpu_ns_median"], 1000.5)


class TestConfig(unittest.TestCase):
    def test_filled_pins_match_their_files(self):
        pins = dict(CFG["pins"])
        pins[CFG["tool"]] = CFG["tool_sha256"]
        for rel, want in pins.items():
            if not want:
                continue  # empty pins end a run INCOMPLETE; they are filled after the first build
            with self.subTest(rel=rel):
                self.assertEqual(_sha(REPO / rel), want)

    def test_grid_matches_the_gate(self):
        self.assertEqual(CFG["grid"]["base"], [160, 90, 64])
        self.assertEqual(CFG["grid"]["reference_level"], 2)
        self.assertEqual(CFG["passes_per_query"], 64)

    def test_seeds(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), scene_stage(), regions_stage(), labels_stage(), "
                      "train_stage(), timing_stage(),\n          score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_has_both_modes_and_the_timing_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "timing", "_error.bin", "_timing.csv", "--self-check"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
