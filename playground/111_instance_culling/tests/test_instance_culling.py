"""
Idea 111: the gate, the config, the synthetic layout, the frustum, the frustum labels, the threshold band, the per-view rule,
the ablations, the network-must-decide guards, the statistics and the CSV checks. Pure tests only: no binary is run, nothing
is trained, no GPU is used.
Run: python -m unittest discover playground/111_instance_culling/tests
"""
from __future__ import annotations

import csv
import io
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


def _camera_planes():
    return Q.pose_planes([0.0, 0.0, 0.0], [0.0, 0.0, -1.0], 45.0, 1.0, 0.1, 100.0)


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_gate_names_the_per_mesh_scene(self):
        self.assertIn("3 different measurements", Q.GATE)

    def test_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_gate_times_only_the_cull_pass(self):
        self.assertIn("CPU time of the cull pass", Q.GATE)
        self.assertIn("instanced draw lies outside the timed region", Q.GATE)

    def test_reported_only_clause(self):
        self.assertIn("are reported only", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_run_flow_and_tool_source_exist(self):
        self.assertTrue(RUN_FLOW.is_file())
        self.assertTrue(TOOL_SRC.is_file())

    def test_aa_thresholds_match_the_plan(self):
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)

    def test_timing_batch_is_at_least_64(self):
        self.assertGreaterEqual(CFG["batch"], 64)

    def test_constants_match_the_core(self):
        self.assertEqual(CFG["near"], Q.NEAR)
        self.assertEqual(CFG["far"], Q.FAR)
        self.assertEqual(CFG["aspect"], Q.ASPECT)


class TestSyntheticLayout(unittest.TestCase):
    RIG = [10.0, 2.0, -5.0]

    def test_scene_is_deterministic(self):
        a = Q.split_scene(self.RIG, 3.0, 7, 64)
        b = Q.split_scene(self.RIG, 3.0, 7, 64)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])

    def test_scene_shapes_and_radius_from_the_mesh_bounds(self):
        sc = Q.split_scene(self.RIG, 3.0, 7, 64)
        self.assertEqual(sc["centres"].shape, (64, 3))
        self.assertTrue(np.all(sc["radius"] > 0.0))
        np.testing.assert_allclose(sc["radius"], Q.UNIT_RADIUS * sc["scale"] * 3.0)

    def test_scene_is_placed_within_the_mesh_bounds(self):
        sc = Q.split_scene(self.RIG, 3.0, 7, 500, extent_units=4.0)
        off = (sc["centres"] - np.asarray(self.RIG)) / 3.0
        self.assertTrue(np.all(np.abs(off[:, [0, 2]]) <= 4.0))
        self.assertTrue(np.all(np.abs(off[:, 1]) <= 2.0))

    def test_rejects_non_positive_unit_radius(self):
        with self.assertRaises(ValueError):
            Q.split_scene(self.RIG, 0.0, 7, 4)

    def test_mesh_seed_is_stable_and_separates_meshes(self):
        a = Q.mesh_seed(20261113, "T100k_1")
        self.assertEqual(a, Q.mesh_seed(20261113, "T100k_1"))
        seeds = {Q.mesh_seed(20261113, m) for m in ("T100k_1", "T100k_2", "T250k_1", "T500k_3")}
        self.assertEqual(len(seeds), 4)

    def test_meshes_get_different_scenes(self):
        a = Q.split_scene(self.RIG, 3.0, Q.mesh_seed(20261113, "T100k_1"), 256)
        b = Q.split_scene(self.RIG, 3.0, Q.mesh_seed(20261113, "T100k_2"), 256)
        self.assertFalse(np.allclose(a["centres"], b["centres"]))


class TestSharedDirections(unittest.TestCase):
    def test_order_follows_the_shared_directions(self):
        mesh = [5, 9, 2, 7]
        self.assertEqual(Q.shared_view_order(mesh, [2, 5, 7]), [2, 0, 3])

    def test_missing_direction_raises(self):
        with self.assertRaises(ValueError):
            Q.shared_view_order([1, 2], [1, 3])


class TestFrustum(unittest.TestCase):
    def setUp(self):
        self.planes = _camera_planes()

    def test_point_in_front_is_inside(self):
        self.assertTrue(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, -10.0]]), np.array([0.5]))[0])

    def test_point_behind_is_outside(self):
        self.assertFalse(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, 10.0]]), np.array([0.5]))[0])

    def test_point_beyond_far_is_outside(self):
        self.assertFalse(Q.sphere_visible(self.planes, np.array([[0.0, 0.0, -200.0]]), np.array([0.5]))[0])

    def test_point_aside_is_outside(self):
        self.assertFalse(Q.sphere_visible(self.planes, np.array([[50.0, 0.0, -10.0]]), np.array([0.5]))[0])

    def test_planes_are_unit_normals(self):
        np.testing.assert_allclose(np.linalg.norm(self.planes[:, :3], axis=1), 1.0)

    def test_degenerate_plane_raises(self):
        with self.assertRaises(ValueError):
            Q.frustum_planes(np.zeros((4, 4)))

    def test_frustum_labels_match_the_sphere_test(self):
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, 10.0]])
        radii = np.array([0.5, 0.5])
        labels = Q.frustum_labels(np.array([[0.0, 0.0, 0.0]]), np.array([[0.0, 0.0, -1.0]]), np.array([45.0]),
                                  centres, radii)
        self.assertEqual(labels.tolist(), [[1, 0]])


class TestBand(unittest.TestCase):
    def test_band_budgets(self):
        rng = np.random.default_rng(0)
        labels = (rng.uniform(size=20000) < 0.3).astype(np.uint8)
        probs = np.where(labels > 0, rng.beta(5, 2, 20000), rng.beta(2, 5, 20000))
        lo, hi = Q.choose_band(probs, labels)
        self.assertLessEqual(lo, hi)
        self.assertLessEqual(np.mean(probs[labels > 0] < lo), 0.001 + 1e-9)
        self.assertLessEqual(np.mean(probs[labels == 0] > hi), 0.01 + 1e-9)

    def test_band_values_are_float32_exact(self):
        # the tool reads tau with strtof: the band must survive the float32 round trip unchanged
        rng = np.random.default_rng(5)
        labels = (rng.uniform(size=4000) < 0.4).astype(np.uint8)
        probs = rng.uniform(size=4000).astype(np.float32)
        lo, hi = Q.choose_band(probs, labels)
        self.assertEqual(float(np.float32(lo)), lo)
        self.assertEqual(float(np.float32(hi)), hi)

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
        planes = _camera_planes()
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, 10.0], [0.0, 0.0, -10.0]])
        radii = np.array([0.5, 0.5, 0.5])
        keep = np.array([0.9, 0.5, 0.05])  # draw without a test, test, drop without a test
        drawn, tests = Q.learned_draw(keep, planes, centres, radii, 0.2, 0.8)
        self.assertEqual(drawn.tolist(), [True, False, False])
        self.assertEqual(tests, 1)

    def test_baseline_matches_sphere_test_on_all(self):
        planes = _camera_planes()
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, 10.0]])
        self.assertEqual(Q.sphere_visible(planes, centres, np.array([0.5, 0.5])).tolist(), [True, False])


class TestAblations(unittest.TestCase):
    def test_constant_keep_shape_and_value(self):
        c = Q.constant_keep(3, 5)
        self.assertEqual(c.shape, (3, 5))
        self.assertTrue(np.all(c == Q.CONSTANT_KEEP))

    def test_constant_band_tests_everything(self):
        # the constant arm's band is (0, 1): every instance is tested, so the arm decides nothing
        draw, drop, test = Q.keep_split(np.full(10, Q.CONSTANT_KEEP), 0.0, 1.0)
        self.assertFalse(np.any(draw) or np.any(drop))
        self.assertTrue(np.all(test))

    def test_distance_keep_prefers_near_instances(self):
        eyes = np.array([[0.0, 0.0, 0.0]])
        centres = np.array([[1.0, 0.0, 0.0], [10.0, 0.0, 0.0]])
        k = Q.distance_keep(eyes, centres)
        self.assertGreater(k[0, 0], k[0, 1])
        self.assertAlmostEqual(float(k[0, 1]), 0.0, places=6)


class TestNetworkGuard(unittest.TestCase):
    I = 4

    def _probs(self, values):
        return np.asarray(values, np.float32)

    def test_healthy_network_passes(self):
        probs = self._probs([[0.9, 0.5, 0.1, 0.4], [0.2, 0.7, 0.6, 0.05]])
        reasons = Q.network_guard(probs, 0.2, 0.8, np.array([1, 2]), np.array([2, 1]), self.I)
        self.assertEqual(reasons, [])

    def test_same_on_every_view_is_blocked(self):
        probs = self._probs([[0.9, 0.5, 0.1, 0.4], [0.9, 0.5, 0.1, 0.4]])
        reasons = Q.network_guard(probs, 0.2, 0.8, np.array([1, 1]), np.array([2, 2]), self.I)
        self.assertTrue(any("same on every view" in r for r in reasons))

    def test_keeps_or_drops_everything_is_blocked(self):
        probs = self._probs([[0.9, 0.9, 0.9, 0.9], [0.1, 0.1, 0.1, 0.1]])
        reasons = Q.network_guard(probs, 0.2, 0.8, np.array([4, 0]), np.array([0, 0]), self.I)
        self.assertTrue(any("keeps or drops everything" in r for r in reasons))

    def test_no_choice_is_blocked(self):
        probs = self._probs([[0.5, 0.5, 0.5, 0.5], [0.4, 0.6, 0.5, 0.3]])
        reasons = Q.network_guard(probs, 0.2, 0.8, np.array([4, 4]), np.array([4, 4]), self.I)
        self.assertTrue(any("every instance is tested" in r for r in reasons))

    def test_same_counts_as_baseline_is_not_blocked(self):
        # a correct network may draw the same set as the baseline: equal counts alone are not a fault
        probs = self._probs([[0.9, 0.5, 0.1, 0.4], [0.2, 0.7, 0.6, 0.05]])
        reasons = Q.network_guard(probs, 0.2, 0.8, np.array([2, 2]), np.array([1, 1]), self.I)
        self.assertEqual(reasons, [])

    def test_collapsed_band_is_blocked(self):
        probs = self._probs([[0.9, 0.5, 0.1, 0.4], [0.2, 0.7, 0.6, 0.05]])
        reasons = Q.network_guard(probs, 0.5, 0.5, np.array([2, 1]), np.array([0, 0]), self.I)
        self.assertTrue(any("band collapsed" in r for r in reasons))

    def test_baseline_guard(self):
        self.assertEqual(Q.baseline_guard(np.array([3, 2]), 3), [])
        self.assertEqual(len(Q.baseline_guard(np.array([3, 3]), 3)), 1)


class TestStatistics(unittest.TestCase):
    def test_pooled_ratio(self):
        self.assertAlmostEqual(Q.pooled_ratio(3.0, 4.0), 0.75)

    def test_pooled_ratio_rejects_zero_baseline(self):
        with self.assertRaises(ValueError):
            Q.pooled_ratio(1.0, 0.0)

    def test_bootstrap_draws_shape_and_determinism(self):
        a = Q.bootstrap_draws(12, 50, 3)
        self.assertEqual(a.shape, (50, 12))
        np.testing.assert_array_equal(a, Q.bootstrap_draws(12, 50, 3))
        self.assertTrue(np.all((a >= 0) & (a < 12)))

    def test_bootstrap_rejects_empty(self):
        with self.assertRaises(ValueError):
            Q.bootstrap_draws(0, 10)

    def test_aa_control(self):
        self.assertTrue(Q.aa_ok(0.004, 1.002))
        self.assertFalse(Q.aa_ok(0.006, 1.0))
        self.assertFalse(Q.aa_ok(0.001, 1.003))


class TestWrongDrops(unittest.TestCase):
    def test_visible_instance_below_tau_lo_is_a_wrong_drop(self):
        planes = _camera_planes()
        centres = np.array([[0.0, 0.0, -10.0], [0.0, 0.0, -10.0], [0.0, 0.0, 10.0]])
        radii = np.array([0.5, 0.5, 0.5])
        keep = np.array([0.05, 0.9, 0.9])  # visible but dropped; visible and drawn; hidden and drawn without a test
        visible, wrong = Q.wrong_drops(keep, planes, centres, radii, 0.2, 0.8)
        self.assertEqual((visible, wrong), (2, 1))

    def test_no_drops_when_everything_is_drawn(self):
        planes = _camera_planes()
        centres = np.array([[0.0, 0.0, -10.0]])
        self.assertEqual(Q.wrong_drops(np.array([0.9]), planes, centres, np.array([0.5]), 0.2, 0.8), (1, 0))


class TestAblationsAndScene(unittest.TestCase):
    def test_distance_keep_per_view_normalised(self):
        k = Q.distance_keep(np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]), np.array([[1.0, 0, 0], [3.0, 0, 0]]))
        self.assertEqual(k.shape, (2, 2))
        self.assertAlmostEqual(float(k[0, 1]), 0.0, places=6)


class TestCsvChecks(unittest.TestCase):
    row = {"view": "0", "arm": "baseline", "instances_drawn": "10", "tests_run": "10", "cull_ns_median": "500.0",
           "cull_ns_min": "400.0"}

    def test_good_row_passes(self):
        Q.check_csv(Q.CSV_COLUMNS, [self.row], instances=10)

    def test_wrong_header(self):
        with self.assertRaises(ValueError):
            Q.check_csv(("view", "arm"), [self.row])

    def test_min_above_median_is_rejected(self):
        bad = dict(self.row, cull_ns_min="600.0")
        with self.assertRaises(ValueError):
            Q.check_csv(Q.CSV_COLUMNS, [bad], instances=10)

    def test_zero_time_is_rejected(self):
        bad = dict(self.row, cull_ns_median="0", cull_ns_min="0")
        with self.assertRaises(ValueError):
            Q.check_csv(Q.CSV_COLUMNS, [bad], instances=10)

    def test_baseline_must_test_every_instance(self):
        bad = dict(self.row, tests_run="4")
        with self.assertRaises(ValueError):
            Q.check_csv(Q.CSV_COLUMNS, [bad], instances=10)

    def test_count_above_instances_is_rejected(self):
        bad = dict(self.row, instances_drawn="11")
        with self.assertRaises(ValueError):
            Q.check_csv(Q.CSV_COLUMNS, [bad], instances=10)

    def test_header_line_parses(self):
        line = ("# ac_power=1 cpu=Intel_Core order_seed=20261113 warmup=5 repeats=20 batch=64 near=0.1 far=500 aspect=1 "
                "instances=1024 views=64")
        self.assertEqual(Q.parse_header(line)["batch"], "64")

    def test_header_line_missing_key_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.parse_header("# ac_power=1 cpu=x")

    def test_csv_sample_round_trips(self):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(Q.CSV_COLUMNS)
        w.writerow(["0", "baseline", "10", "10", "500.0", "400.0"])
        buf.seek(0)
        Q.check_csv(Q.CSV_COLUMNS, list(csv.DictReader(buf)), instances=10)


class TestToolSourceMatchesContract(unittest.TestCase):
    def test_tool_source_names_the_csv_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for col in Q.CSV_COLUMNS:
            self.assertIn(col, text)

    def test_no_identifier_named_near_or_far(self):
        # windows.h defines near and far as empty macros: any identifier named so does not compile
        import re
        text = TOOL_SRC.read_text(encoding="utf-8")
        code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', text)  # string literals removed
        code = re.sub(r"//[^\n]*", "", code)              # line comments removed
        self.assertIsNone(re.search(r"\b(near|far)\b", code))

    def test_no_raylib_dependency(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertNotIn("raylib", text)


if __name__ == "__main__":
    unittest.main()
