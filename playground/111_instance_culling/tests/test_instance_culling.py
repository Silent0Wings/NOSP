"""
Idea 111: the gate, the config, the synthetic layout, the frustum, the threshold band, the per-view rule, the statistics and
the CSV checks. Pure tests only: no binary is run, nothing is trained, no GPU is used.
Run: python -m unittest discover playground/111_instance_culling/tests
"""
from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import instance_culling_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_instance_culling.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x111_instance_culling.cpp"
CFG = json.loads((IDEA / "configs" / "instance_culling.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_declared_as_proposed(self):
        self.assertIn("PROPOSED 2026-11-13, not yet confirmed by the owner", Q.DECLARED)

    def test_reported_only_clause(self):
        self.assertIn("are reported only", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_start_empty(self):
        self.assertEqual(CFG["tool_sha256"], "")
        self.assertTrue(all(v == "" for v in CFG["pins"].values()))

    def test_run_flow_exists(self):
        self.assertTrue(RUN_FLOW.is_file())

    def test_tool_source_exists(self):
        self.assertTrue(TOOL_SRC.is_file())

    def test_aa_thresholds_match_the_plan(self):
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)


class TestSyntheticLayout(unittest.TestCase):
    def test_instances_are_deterministic(self):
        a = Q.split_instances(7, 64)
        b = Q.split_instances(7, 64)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])

    def test_instances_shapes_and_radius(self):
        inst = Q.split_instances(7, 64)
        self.assertEqual(inst["centres"].shape, (64, 3))
        self.assertTrue(np.all(inst["radius"] > 0.0))
        np.testing.assert_allclose(inst["radius"], 0.5 * inst["scale"])

    def test_views_are_deterministic(self):
        a = Q.split_views(3, 8)
        b = Q.split_views(3, 8)
        np.testing.assert_array_equal(a["eyes"], b["eyes"])
        self.assertEqual(a["eyes"].shape, (8, 3))


class TestFrustum(unittest.TestCase):
    def setUp(self):
        view = Q.look_at(np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0]))
        proj = Q.perspective(45.0, 1.0, 0.1, 100.0)
        self.planes = Q.frustum_planes(proj @ view)

    def test_point_in_front_is_inside(self):
        self.assertTrue(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, -10.0]]), np.array([0.5]))[0])

    def test_point_behind_is_outside(self):
        self.assertFalse(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, 10.0]]), np.array([0.5]))[0])

    def test_point_beyond_far_is_outside(self):
        self.assertFalse(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, -200.0]]), np.array([0.5]))[0])

    def test_planes_are_unit_normals(self):
        np.testing.assert_allclose(np.linalg.norm(self.planes[:, :3], axis=1), 1.0)

    def test_degenerate_plane_raises(self):
        with self.assertRaises(ValueError):
            Q.frustum_planes(np.zeros((4, 4)))


class TestBand(unittest.TestCase):
    def test_band_budgets(self):
        rng = np.random.default_rng(0)
        labels = (rng.uniform(size=20000) < 0.3).astype(np.uint8)
        probs = np.where(labels > 0, rng.beta(5, 2, 20000), rng.beta(2, 5, 20000))
        lo, hi = Q.choose_band(probs, labels)
        self.assertLessEqual(lo, hi)
        self.assertLessEqual(np.mean(probs[labels > 0] < lo), 0.001 + 1e-9)
        self.assertLessEqual(np.mean(probs[labels == 0] > hi), 0.01 + 1e-9)

    def test_needs_both_classes(self):
        with self.assertRaises(ValueError):
            Q.choose_band(np.zeros(4), np.ones(4))

    def test_size_mismatch(self):
        with self.assertRaises(ValueError):
            Q.choose_band(np.zeros(4), np.zeros(3))


class TestPerViewRule(unittest.TestCase):
    def test_split_is_disjoint_and_covers(self):
        p = np.linspace(0.0, 1.0, 101)
        draw, drop, test = Q.keep_split(p, 0.2, 0.8)
        self.assertFalse(np.any(draw & drop))
        self.assertFalse(np.any(draw & test))
        self.assertFalse(np.any(drop & test))
        self.assertTrue(np.all(draw | drop | test))

    def test_draw_now_at_tau_hi_and_drop_below_tau_lo(self):
        draw, drop, _ = Q.keep_split(np.array([0.8, 0.2, 0.5]), 0.2, 0.8)
        self.assertEqual(draw.tolist(), [True, False, False])
        self.assertEqual(drop.tolist(), [False, False, False])

    def test_learned_draw_counts_tests(self):
        view = Q.look_at(np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0]))
        planes = Q.frustum_planes(Q.perspective(45.0, 1.0, 0.1, 100.0) @ view)
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, 10.0], [0.0, 0.0, -10.0]])
        radii = np.array([0.5, 0.5, 0.5])
        keep = np.array([0.9, 0.5, 0.05])  # draw without a test, test, drop without a test
        drawn, tests = Q.learned_draw(keep, planes, centres, radii, 0.2, 0.8)
        self.assertEqual(drawn.tolist(), [True, False, False])
        self.assertEqual(tests, 1)

    def test_baseline_matches_sphere_test_on_all(self):
        view = Q.look_at(np.array([0.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0]))
        planes = Q.frustum_planes(Q.perspective(45.0, 1.0, 0.1, 100.0) @ view)
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, 10.0]])
        self.assertEqual(Q.sphere_visible(planes, centres, np.array([0.5, 0.5])).tolist(), [True, False])


class TestStatistics(unittest.TestCase):
    def test_pooled_ratio(self):
        self.assertAlmostEqual(Q.pooled_ratio(3.0, 4.0), 0.75)

    def test_pooled_ratio_rejects_zero_baseline(self):
        with self.assertRaises(ValueError):
            Q.pooled_ratio(1.0, 0.0)

    def test_joint_ci_is_ordered_and_deterministic(self):
        rng = np.random.default_rng(1)
        base = {f"T100k_{i}": rng.uniform(1.0, 2.0, 30) for i in range(3)}
        learned = {k: 0.5 * v for k, v in base.items()}
        a = Q.joint_ci(learned, base, resamples=200)
        b = Q.joint_ci(learned, base, resamples=200)
        self.assertEqual(a, b)
        point, lo, hi = a
        self.assertLessEqual(lo, point + 1e-9)
        self.assertLessEqual(point, hi + 1e-9)
        self.assertAlmostEqual(point, 0.5)

    def test_joint_ci_rejects_mismatched_meshes(self):
        with self.assertRaises(ValueError):
            Q.joint_ci({"a": np.ones(3)}, {"b": np.ones(3)}, resamples=10)

    def test_aa_control(self):
        self.assertTrue(Q.aa_ok(0.004, 1.002))
        self.assertFalse(Q.aa_ok(0.006, 1.0))
        self.assertFalse(Q.aa_ok(0.001, 1.003))


class TestCsvChecks(unittest.TestCase):
    row = {"view": "0", "arm": "baseline", "instances_drawn": "10", "draw_calls": "1", "gpu_ns_median": "5.0",
           "gpu_ns_min": "4.0", "cpu_ns_median": "3.0"}

    def test_good_row_passes(self):
        Q.check_csv(Q.CSV_COLUMNS, [self.row])

    def test_wrong_header(self):
        with self.assertRaises(ValueError):
            Q.check_csv(("view", "arm"), [self.row])

    def test_gpu_unwired_minus_one_is_rejected(self):
        bad = dict(self.row, gpu_ns_median="-1", gpu_ns_min="-1")
        with self.assertRaises(ValueError):
            Q.check_csv(Q.CSV_COLUMNS, [bad])


class TestSourceTextIsConsistent(unittest.TestCase):
    def test_tool_source_names_the_csv_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for col in Q.CSV_COLUMNS:
            self.assertIn(col, text)

    def test_csv_sample_round_trips(self):
        import io
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(Q.CSV_COLUMNS)
        w.writerow(["0", "baseline", "10", "1", "5.0", "4.0", "3.0"])
        buf.seek(0)
        rows = list(csv.DictReader(buf))
        Q.check_csv(Q.CSV_COLUMNS, rows)


if __name__ == "__main__":
    unittest.main()
