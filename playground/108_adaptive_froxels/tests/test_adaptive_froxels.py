"""
Idea 108 (REDESIGNED 2026-11-13): the gate, the tiles and levels, the regions and their spheres, the projection onto the tiles,
the labels, the tile maps, the degenerate-map guard, the model, the seeded scene content, the timing rows and the pins. Pure
tests only: no binary is run and no flow stage executes.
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
CORE = IDEA / "scripts" / "adaptive_froxels_core.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x108_adaptive_froxels.cpp"
LEVELS_HPP = IDEA / "cpp" / "src" / "x108_levels.hpp"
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

    def test_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_degenerate_guard_and_reported_only_arms_are_in_the_gate(self):
        self.assertIn("degenerate", Q.GATE)
        self.assertIn("INCOMPLETE", Q.GATE)
        self.assertIn("reported only", Q.GATE)
        self.assertIn("constant-level", Q.GATE)

    def test_no_stale_gate_clause(self):
        self.assertNotIn("split_camera_paths", Q.GATE)
        self.assertNotIn("camera paths of seed", Q.GATE)
        self.assertFalse(hasattr(Q, "split_camera_paths"))


class TestTilesAndLevels(unittest.TestCase):
    def test_froxel_dims(self):
        self.assertEqual(Q.froxel_dims(0), (80, 45, 64))
        self.assertEqual(Q.froxel_dims(1), (160, 90, 64))
        self.assertEqual(Q.froxel_dims(2), (320, 180, 64))

    def test_bad_level(self):
        with self.assertRaises(ValueError):
            Q.froxel_dims(3)

    def test_tile_froxels_add_up_to_the_fixed_grid(self):
        self.assertEqual(Q.TILE_COUNT, 50)
        self.assertEqual(Q.tile_froxels(0), 8 * 9 * 64)
        self.assertEqual(Q.tile_froxels(1), 16 * 18 * 64)
        self.assertEqual(Q.tile_froxels(2), 32 * 36 * 64)
        self.assertEqual(Q.tile_froxels(1) * Q.TILE_COUNT, 160 * 90 * 64)

    def test_froxels_per_view(self):
        full_fixed = np.full((1, Q.TILE_COUNT), Q.FIXED_LEVEL, np.uint8)
        np.testing.assert_array_equal(Q.froxels_per_view(full_fixed), [160 * 90 * 64])
        coarse = np.zeros((1, Q.TILE_COUNT), np.uint8)
        np.testing.assert_array_equal(Q.froxels_per_view(coarse), [80 * 45 * 64])


class TestRegions(unittest.TestCase):
    # Seven nodes, breadth-first: root 0; 1 and 2 inner; leaves 3, 4 (groups 0, 1) under 1 and 5, 6 (groups 2, 3) under 2.
    LEFT = [1, 3, 5, -1, -1, -1, -1]
    RIGHT = [2, 4, 6, -1, -1, -1, -1]
    GROUP = [-1, -1, -1, 0, 1, 2, 3]
    BOX_MIN = [[0, 0, 0], [0, 0, 0], [2, 0, 0], [0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]
    BOX_MAX = [[3, 1, 0], [1, 1, 0], [3, 1, 0], [0, 0, 0], [1, 1, 0], [2, 0, 0], [3, 1, 0]]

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

    def test_region_spheres_bound_the_root_boxes(self):
        centres, radii = Q.region_spheres(self.LEFT, self.RIGHT, self.GROUP, self.BOX_MIN, self.BOX_MAX, depth=1)
        self.assertEqual(centres.shape, (2, 3))
        # Region 0 is node 1: its groups' boxes span (0, 0, 0) to (1, 1, 0); region 1 is node 2: (2, 0, 0) to (3, 1, 0).
        np.testing.assert_allclose(centres[0], [0.5, 0.5, 0.0])
        np.testing.assert_allclose(radii[0], np.linalg.norm([1, 1, 0]) / 2)
        np.testing.assert_allclose(centres[1], [2.5, 0.5, 0.0])

    def test_mismatched_arrays(self):
        with self.assertRaises(ValueError):
            Q.region_ids(self.LEFT, self.RIGHT[:-1], self.GROUP)


class TestCoverage(unittest.TestCase):
    EYE = [[0.0, 0.0, -10.0]]
    TARGET = [[0.0, 0.0, 0.0]]
    UP = [[0.0, 1.0, 0.0]]

    def test_centred_region_covers_the_middle_tiles(self):
        cov = Q.tile_coverage(self.EYE, self.TARGET, self.UP, [60.0], [[0.0, 0.0, 0.0]], [0.5])
        self.assertEqual(cov.shape, (1, 1, Q.TILE_COUNT))
        covered = np.flatnonzero(cov[0, 0])
        self.assertTrue(covered.size >= 1)
        self.assertTrue(all(0 <= t < Q.TILE_COUNT for t in covered))
        # The screen centre is column 5, row 2 (rows count from the top): tile 25 must be covered.
        self.assertIn(2 * Q.TILES_X + 5, covered.tolist())

    def test_region_off_screen_covers_nothing(self):
        cov = Q.tile_coverage(self.EYE, self.TARGET, self.UP, [60.0], [[500.0, 0.0, 0.0]], [0.5])
        self.assertFalse(cov.any())

    def test_region_behind_or_on_the_near_plane_covers_everything(self):
        cov = Q.tile_coverage(self.EYE, self.TARGET, self.UP, [60.0], [[0.0, 0.0, -30.0]], [1.0])
        self.assertTrue(cov.all())

    def test_degenerate_camera_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.tile_coverage([[0.0, 0.0, 0.0]], [[0.0, 0.0, 0.0]], self.UP, [60.0], [[0.0, 0.0, 1.0]], [0.5])


class TestLabelsAndMaps(unittest.TestCase):
    def test_region_labels_cheapest_within_eps(self):
        cov = np.zeros((1, 2, Q.TILE_COUNT), bool)
        cov[0, 0, 0] = True
        cov[0, 1, 1] = True
        err = np.zeros((1, Q.TILE_COUNT, 3))
        err[0, 0] = [0.1, 0.001, 0.0]   # region 0 covers tile 0: level 1 is the cheapest within eps
        err[0, 1] = [0.5, 0.4, 0.3]     # region 1 covers tile 1: nothing qualifies, the finest
        np.testing.assert_array_equal(Q.region_labels(err, cov, 0.002), [[1, 2]])

    def test_uncovered_region_gets_the_fixed_level(self):
        cov = np.zeros((1, 2, Q.TILE_COUNT), bool)
        cov[0, 0, 0] = True
        err = np.zeros((1, Q.TILE_COUNT, 3))
        self.assertEqual(Q.region_labels(err, cov, 0.002)[0, 1], Q.UNCOVERED_LEVEL)

    def test_tile_levels_take_the_finest_covering_region(self):
        cov = np.zeros((1, 2, Q.TILE_COUNT), bool)
        cov[0, 0, [0, 1]] = True
        cov[0, 1, [1, 2]] = True
        tiles = Q.tile_levels(np.array([[0, 2]]), cov)
        self.assertEqual(tiles[0, 0], 0)
        self.assertEqual(tiles[0, 1], 2)   # covered by both: the finest
        self.assertEqual(tiles[0, 2], 2)
        self.assertEqual(tiles[0, 3], Q.UNCOVERED_LEVEL)   # covered by none: level 0 for every learned-type arm

    def test_tile_levels_range(self):
        with self.assertRaises(ValueError):
            Q.tile_levels(np.array([[3]]), np.ones((1, 1, Q.TILE_COUNT), bool))

    def test_mode_level_and_constant_map(self):
        cov = np.ones((3, 1, Q.TILE_COUNT), bool)
        self.assertEqual(Q.mode_level(np.array([[0], [2], [2]]), cov), 2)
        self.assertEqual(Q.mode_level(np.array([[0], [0], [2]]), cov), 0)
        # The constant arm goes through the same mapping as the learned arm (like for like).
        const = Q.tile_levels(np.full((1, 1), 2), np.array([[[True] * 25 + [False] * 25]]))
        self.assertTrue((const[0, :25] == 2).all() and (const[0, 25:] == Q.UNCOVERED_LEVEL).all())

    def test_masked_accuracy_counts_covered_pairs_only(self):
        pred = np.array([[0, 1], [2, 2]])
        lab = np.array([[0, 0], [2, 1]])
        mask = np.array([[True, False], [True, True]])
        self.assertAlmostEqual(Q.masked_accuracy(pred, lab, mask), 2 / 3)
        self.assertTrue(np.isnan(Q.masked_accuracy(pred, lab, np.zeros((2, 2), bool))))

    def test_label_counts_by_shell(self):
        lab = np.array([[0, 2], [1, 1]])
        cov = np.ones((2, 2, Q.TILE_COUNT), bool)
        counts = Q.label_counts_by_shell(lab, cov, [0, 1], 2)
        self.assertEqual(counts[0], [1, 0, 1])
        self.assertEqual(counts[1], [0, 2, 0])

    def test_shell_of_nearest_shell(self):
        np.testing.assert_array_equal(Q.shell_of([1.0, 9.0], [2.0, 10.0]), [0, 1])

    def test_unearned_when_an_ablation_is_as_fast(self):
        gate = {'T100k': 0.8, 'T250k': 0.7}
        abl = {'constant': {'T100k': 0.9, 'T250k': 0.6}, 'distance': {'T100k': 1.0, 'T250k': 0.9}}
        self.assertEqual(Q.unearned_tiers(gate, abl), ['T250k:constant'])

    def test_distance_rule(self):
        cov = np.ones((1, 1, Q.TILE_COUNT), bool)
        near = Q.distance_tiles([[0.0, 0.0, 0.0]], [[1.0, 0.0, 0.0]], cov, threshold=2.0)
        far = Q.distance_tiles([[0.0, 0.0, 0.0]], [[9.0, 0.0, 0.0]], cov, threshold=2.0)
        self.assertTrue((near == Q.REFERENCE_LEVEL).all())
        self.assertTrue((far == 0).all())


class TestDegenerateGuard(unittest.TestCase):
    T = Q.TILE_COUNT

    @staticmethod
    def _row(view, arm, h, l0, l1, l2, differ):
        return {"view": view, "arm": arm, "map_hash": h, "tiles_level0": l0, "tiles_level1": l1, "tiles_level2": l2,
                "tiles_differ_from_fixed": differ}

    def test_a_map_that_decides_is_not_degenerate(self):
        rows = [self._row(0, "learned_seed1337", "a", 30, 15, 5, 25),
                self._row(1, "learned_seed1337", "b", 10, 20, 20, 40)]
        self.assertEqual(Q.map_problems(rows, "learned_seed1337"), [])

    def test_the_same_map_on_every_view(self):
        rows = [self._row(0, "a", "h", 30, 15, 5, 25), self._row(1, "a", "h", 30, 15, 5, 25)]
        self.assertTrue(any("same map" in r for r in Q.map_problems(rows, "a")))

    def test_one_level_everywhere_is_degenerate(self):
        rows = [self._row(0, "a", "x", self.T, 0, 0, self.T), self._row(1, "a", "y", 0, 0, self.T, self.T)]
        self.assertTrue(any("one level" in r for r in Q.map_problems(rows, "a")))

    def test_no_change_from_the_fixed_grid_is_degenerate(self):
        rows = [self._row(0, "a", "x", 0, self.T, 0, 0), self._row(1, "a", "y", 0, self.T, 0, 0)]
        self.assertTrue(any("changes nothing" in r for r in Q.map_problems(rows, "a")))

    def test_missing_arm_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.map_problems([], "a")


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

    def test_fog_volumes_shape_and_density_range(self):
        fog = Q.split_fog_volumes(20261108, [0, 0, 0], 10.0)
        self.assertEqual(fog.shape, (3, 7))
        self.assertTrue(((fog[:, 6] >= 0.3) & (fog[:, 6] <= 1.5)).all())

    def test_train_and_calibration_rows_split_cleanly(self):
        train, calib = Q.split_train_rows(10, [0, 1], 3, 0.5)
        self.assertEqual(set(train.tolist()) | set(calib.tolist()), set(range(2, 10)))
        self.assertFalse(set(train.tolist()) & set(calib.tolist()))
        self.assertFalse({0, 1} & (set(train.tolist()) | set(calib.tolist())))


class TestTimingRows(unittest.TestCase):
    HEADER = ("# renderer=NVIDIA GeForce RTX 3080 Laptop GPU\n# order_seed=20261308\n# warmup=5\n# repeats=20\n"
              "# passes_per_query=64\n# power_start=1\n# power_end=1\n# allow_battery=0\n# no_discrete=0\n"
              "# adjacent_same_arm=0\n")
    COLUMNS = "view,arm,froxels,tiles_level0,tiles_level1,tiles_level2,tiles_differ_from_fixed,map_hash,gpu_ns_median,gpu_ns_min,cpu_ns_median,image_error_mean\n"
    ROW = "0,fixed,921600,0,50,0,0,4a2b1c3d4e5f6071,1000.5,990.0,12.0,0.001\n"

    def _write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "timing.csv"
        path.write_text(text, encoding="utf-8")
        return path

    def test_read_timing_csv(self):
        header, rows = Q.read_timing_csv(self._write(self.HEADER + self.COLUMNS + self.ROW))
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
        self.assertEqual(rows[0]["froxels"], 921600)
        self.assertEqual(rows[0]["tiles_level1"], 50)
        self.assertAlmostEqual(rows[0]["gpu_ns_median"], 1000.5)

    def test_wrong_columns_are_an_error(self):
        with self.assertRaises(ValueError):
            Q.read_timing_csv(self._write(self.HEADER + "view,arm\n0,fixed\n"))

    def test_header_problems(self):
        header, _ = Q.read_timing_csv(self._write(self.HEADER + self.COLUMNS + self.ROW))
        ok = Q.timing_header_problems(header, order_seed=20261308, warmup=5, repeats=20, passes=64, allow_battery=False,
                                      renderer_required="RTX 3080")
        self.assertEqual(ok, [])
        bad = dict(header, renderer="Intel UHD", power_start="0", adjacent_same_arm="2")
        problems = Q.timing_header_problems(bad, order_seed=20261308, warmup=5, repeats=20, passes=64, allow_battery=False,
                                            renderer_required="RTX 3080")
        self.assertTrue(any("RTX 3080" in p for p in problems))
        self.assertTrue(any("AC power" in p for p in problems))
        self.assertTrue(any("twice in a row" in p for p in problems))

    def test_pooled_sums_per_direction(self):
        rows = [{"view": 0, "arm": "a", "gpu_ns_median": 2.0}, {"view": 1, "arm": "a", "gpu_ns_median": 3.0}]
        out = Q.pooled_sums(rows, "a", [0, 1], [5, 7], np.array([5, 7]))
        np.testing.assert_allclose(out, [2.0, 3.0])

    def test_missing_view_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.series([{"view": 0, "arm": "a", "gpu_ns_median": 1.0}], "a", [0, 1])


class TestSidesAgree(unittest.TestCase):
    def test_tool_writes_the_python_timing_columns(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for column in Q.TIMING_COLUMNS:
            self.assertIn(column, text, column)
        self.assertIn("%d,%s,%lld,%lld,%lld,%lld,%lld,%s,%.3f,%.3f,%.3f,%.9f", text)

    def test_tool_header_keys_are_the_python_keys(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for key in ("renderer", "order_seed", "warmup", "repeats", "passes_per_query", "power_start", "power_end",
                    "allow_battery", "adjacent_same_arm"):
            self.assertIn(f"# {key}=", text, key)

    def test_tool_level_layout_matches_the_python_core(self):
        text = LEVELS_HPP.read_text(encoding="utf-8")
        self.assertIn("kTilesX = 10", text)
        self.assertIn("kTilesY = 5", text)
        self.assertIn("kAtlasWidth = 560", text)
        self.assertEqual(Q.TILES_X, 10)
        self.assertEqual(Q.TILES_Y, 5)

    def test_tool_arms_and_flow_arms_agree(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        flow = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ('"fixed"', '"reference"', '"map:"'):
            self.assertIn(needle, text)
        self.assertIn("=fixed", flow)
        self.assertIn("=reference", flow)
        self.assertIn("map:", flow)

    def test_flow_passes_only_flags_the_tool_takes(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        text = TOOL_SRC.read_text(encoding="utf-8")
        for flag in ("--mode", "--scene", "--poses", "--view-rows", "--out", "--warmup", "--repeats", "--order-seed",
                     "--allow-battery", "--no-discrete", "--arm"):
            self.assertIn(f'"{flag}"', text, flag)
            self.assertIn(flag, flow, flag)
        self.assertNotIn("--eps", flow)

    def test_tool_binds_its_shader_and_blending_is_off(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("rlSetShader(program_, locs_)", text)
        self.assertIn("rlDisableColorBlend()", text)
        self.assertIn("rlGetLocationAttrib(program_, \"vertexPosition\")", text)
        self.assertGreaterEqual(text.count("rlEnableShader(program_)"), 2)

    def test_tool_culling_rows_and_sampler(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("rlDisableBackfaceCulling()", text)
        self.assertIn("rlDrawVertexArray(0, s.count)", text)
        self.assertIn("rlSetVertexAttribute(pos", text)
        self.assertIn("rlSetUniform(loc_.prevTex, &unit0", text)
        self.assertIn("kAtlasHeight - 1 - yl", text)
        self.assertIn("kAtlasHeight - 1 - y", text)
        self.assertNotIn("Reset()", text)

    def test_no_todo_markers_are_left(self):
        for path in (CORE, RUN_FLOW, TOOL_SRC, LEVELS_HPP, IDEA / "cpp" / "CMakeLists.txt"):
            self.assertNotIn("TODO(main session)", path.read_text(encoding="utf-8"), str(path))

    def test_no_stale_status_text(self):
        for path in (CORE, RUN_FLOW, IDEA / "run_all.bat", IDEA / "cpp" / "src" / "nosp_x108_adaptive_froxels.cpp"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("PROPOSED", text, str(path))
            self.assertNotIn("PLANNED", text, str(path))


class TestGuards(unittest.TestCase):
    def test_network_guard_reasons(self):
        mask = np.ones((3, 2), bool)
        self.assertEqual(Q.network_problems(np.array([[0, 1], [2, 0], [1, 2]]), mask), [])
        self.assertTrue(any("one level" in r for r in Q.network_problems(np.ones((3, 2), int), mask)))
        same = np.array([[0, 2], [0, 2], [0, 2]])
        self.assertTrue(any("same output" in r for r in Q.network_problems(same, mask)))
        self.assertTrue(Q.network_problems(same, np.zeros((3, 2), bool)))

    def test_covered_froxel_ratio(self):
        tiles = np.zeros((1, Q.TILE_COUNT), np.uint8)   # all level 0
        cov = np.zeros((1, Q.TILE_COUNT), bool)
        cov[0, :10] = True
        self.assertAlmostEqual(Q.covered_froxel_ratio(tiles, cov), 0.25)
        self.assertTrue(np.isnan(Q.covered_froxel_ratio(tiles, np.zeros((1, Q.TILE_COUNT), bool))))

    def test_flow_applies_the_unit_radius_to_fog_and_the_cpu_pacing_guard(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("fog[:, 6] = fog[:, 6] / unit", text)
        self.assertIn("CPU-paced timing", text)
        self.assertIn("degenerate network", text)
        self.assertIn("constant comparison", text)


class TestConfig(unittest.TestCase):
    def test_filled_pins_match_their_files(self):
        pins = dict(CFG["pins"])
        if CFG["tool_sha256"]:
            pins[CFG["tool"]] = CFG["tool_sha256"]
        for rel, want in pins.items():
            if not want:
                continue  # empty pins end a run INCOMPLETE; the main session fills them after the build
            with self.subTest(rel=rel):
                self.assertEqual(_sha(REPO / rel), want)

    def test_recipe_matches_the_gate(self):
        self.assertEqual(CFG["passes_per_query"], 64)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["renderer_required"], "RTX 3080")
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)

    def test_scene_and_tree_settings(self):
        self.assertEqual(CFG["tree_depth"], Q.TREE_DEPTH)
        self.assertEqual(CFG["lights"], 8)
        self.assertEqual(CFG["fog_volumes"], 3)
        self.assertEqual(CFG["order_seed"], 20261308)


class TestStages(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), scene_stage(), regions_stage(), coverage_stage(), "
                      "labels_stage(), train_stage(),\n          timing_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_degenerate_maps_end_the_run_as_blocked(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"BLOCKED: degenerate learned map', text)


if __name__ == "__main__":
    unittest.main()
