"""
Idea 106: the gate, the config, the tile grid, the per-mesh scene generators, the tile reference test, choose_tau on a hand
case, the ablation tables, the tool's CSV reader and checks, the network-must-decide guard, and the stage list. Pure tests:
no binaries are run and no training happens; the only files written are small temporary CSVs (tempfile, removed after use).
Run: python -m unittest discover playground/106_tiled_light_lists/tests
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import tiled_light_lists_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_tiled_light_lists.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x106_tiled_light_lists.cpp"
CFG = json.loads((IDEA / "configs" / "tiled_light_lists.json").read_text(encoding="utf-8"))
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_gate_is_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_holes_and_ablations_reported_only(self):
        self.assertIn("are reported only, never gated", Q.GATE)
        self.assertIn("constant", Q.GATE)
        self.assertIn("distance-rule", Q.GATE)

    def test_guard_is_in_the_gate(self):
        self.assertIn("BLOCKED, never a verdict", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_or_a_sha256(self):
        values = [CFG["tool_sha256"], *CFG["pins"].values(), *CFG["mesh_pins"].values()]
        for value in values:
            with self.subTest(value=value):
                self.assertTrue(value == "" or HEX64.match(value), value)

    def test_every_mesh_of_the_full_run_has_its_inputs_pinned(self):
        state = json.loads((REPO / CFG["source_runs"]["full"]["root"] / "state.json").read_text(encoding="utf-8")) \
            if (REPO / CFG["source_runs"]["full"]["root"] / "state.json").is_file() else None
        if state is None:
            self.skipTest("idea 96's full state.json is not on disk")
        for info in state["stages"]["inputs"]["outputs"]["meshes"].values():
            poses = Path(info["poses"]).relative_to(REPO).as_posix()
            self.assertIn(poses, CFG["mesh_pins"])

    def test_scene_and_tiles(self):
        self.assertEqual((CFG["image"]["width"], CFG["image"]["height"], CFG["image"]["tile"]), (1024, 1024, 64))
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["budget"], 0.001)
        self.assertEqual(CFG["ablations"], ["const", "dist"])
        self.assertEqual(CFG["kept_share_min"], 0.001)
        self.assertEqual(CFG["kept_share_max"], 0.5)

    def test_the_gate_names_the_reported_arms(self):
        self.assertEqual(CFG["ablations"], ["const", "dist"])


class TestTiles(unittest.TestCase):
    def test_grid_is_16_by_16(self):
        rects = Q.tile_rects(1024, 1024, 64)
        self.assertEqual(rects.shape, (256, 4))
        np.testing.assert_array_equal(rects[0], [0, 0, 64, 64])
        np.testing.assert_array_equal(rects[17], [64, 64, 128, 128])

    def test_grid_rejects_a_partial_tile(self):
        with self.assertRaises(ValueError):
            Q.tile_rects(1000, 1024, 64)

    def test_reference_test_on_a_small_scene(self):
        cam = [0.0, 0.0, -5.0, 0.0, 0.0, 0.0, 60.0]
        lights = np.array([[0.0, 0.0, 0.0, 0.01], [100.0, 0.0, 0.0, 0.1], [0.0, 0.0, -20.0, 0.1]])
        inside = Q.reference_inside(cam, Q.tile_rects(), 1024, 1024, lights)
        self.assertEqual(inside.shape, (256, 3))
        self.assertTrue(inside[:, 0].any())
        self.assertFalse(inside[:, 1].any())
        self.assertFalse(inside[:, 2].any())


class TestScene(unittest.TestCase):
    def test_lights_are_fixed_by_the_seed_and_sit_in_the_region(self):
        a = Q.split_lights(Q.SCENE_SEED, Q.LIGHTS, [2.0, 0.5, 1.0], 1.2)
        b = Q.split_lights(Q.SCENE_SEED, Q.LIGHTS, [2.0, 0.5, 1.0], 1.2)
        self.assertEqual(a.shape, (Q.LIGHTS, 4))
        np.testing.assert_array_equal(a, b)
        self.assertTrue((np.linalg.norm(a[:, :3] - [2.0, 0.5, 1.0], axis=1) <= 1.2 + 1e-5).all())
        share = a[:, 3] / 1.2
        self.assertTrue(((share >= 0.05 - 1e-6) & (share <= 0.15 + 1e-6)).all())

    def test_mesh_seed_is_deterministic_and_differs_by_mesh(self):
        self.assertEqual(Q.mesh_seed(Q.SCENE_SEED, "T100k_3"), Q.mesh_seed(Q.SCENE_SEED, "T100k_3"))
        self.assertNotEqual(Q.mesh_seed(Q.SCENE_SEED, "T100k_3"), Q.mesh_seed(Q.SCENE_SEED, "T100k_1"))
        self.assertLess(Q.mesh_seed(Q.SCENE_SEED, "T500k_2"), 2 ** 31)

    def test_mesh_extent_is_the_largest_vertex_distance(self):
        verts = np.array([[1.0, 0.0, 0.0], [0.0, 3.0, 4.0], [0.5, 0.5, 0.5]])
        self.assertAlmostEqual(Q.mesh_extent(verts, [0.0, 0.0, 0.0]), 5.0)
        with self.assertRaises(ValueError):
            Q.mesh_extent(np.zeros((2, 3)), [0.0, 0.0, 0.0])

    def test_obj_vertices_reads_v_lines_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.obj"
            path.write_text("# c\nv 1 2 3\nvn 0 0 1\nf 1 1 1\nv -1 0.5 2 1.0\n", encoding="utf-8")
            np.testing.assert_allclose(Q.obj_vertices(path), [[1, 2, 3], [-1, 0.5, 2]])

    def test_views_sit_on_the_shells(self):
        views = Q.split_views(Q.TRAIN_SEED, 50, [0.0, 0.0, 0.0], [2.0, 4.0, 8.0])
        self.assertEqual(views.shape, (50, 7))
        d = np.linalg.norm(views[:, :3], axis=1)
        self.assertTrue(np.isin(np.round(d, 6), [2.0, 4.0, 8.0]).all())

    def test_poses_cameras_follow_the_index_column(self):
        text = ("# poses=3 mesh_sha256=abc\nindex,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg\n"
                "0,1,2,3,0,0,0,0,1,0,45,10\n1,4,5,6,0,0,0,0,1,0,45,11\n2,7,8,9,0,0,0,0,1,0,45,12\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "poses.csv"
            path.write_text(text, encoding="utf-8")
            cams = Q.read_poses_cameras(path, [2, 0])
        np.testing.assert_allclose(cams, [[7, 8, 9, 0, 0, 0, 45], [1, 2, 3, 0, 0, 0, 45]])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "poses.csv"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_poses_cameras(path, [5])

    def test_cap_excludes_directions_above_y_0_7(self):
        views = Q.split_views(Q.TRAIN_SEED, 400, [0.0, 0.0, 0.0], [2.0, 4.0, 8.0])
        self.assertEqual(views.shape, (400, 7))
        unit_y = views[:, 1] / np.linalg.norm(views[:, :3], axis=1)
        self.assertTrue((unit_y <= Q.CAP_Y_MAX + 1e-9).all())
        self.assertGreater(unit_y.max(), 0.0)
        np.testing.assert_array_equal(views, Q.split_views(Q.TRAIN_SEED, 400, [0.0, 0.0, 0.0], [2.0, 4.0, 8.0]))

    def test_view_offsets_stay_in_the_share_of_the_extent(self):
        offs = Q.view_offsets(Q.CALIB_SEED, 300, 2.0, 0.5)
        self.assertEqual(offs.shape, (300, 3))
        self.assertTrue((np.linalg.norm(offs, axis=1) <= 1.0 + 1e-9).all())
        self.assertGreater(float(np.linalg.norm(offs, axis=1).max()), 0.5)
        np.testing.assert_array_equal(offs, Q.view_offsets(Q.CALIB_SEED, 300, 2.0, 0.5))
        with self.assertRaises(ValueError):
            Q.view_offsets(Q.CALIB_SEED, 3, 0.0, 0.5)

    def test_features_take_one_centre_per_view(self):
        cams = Q.split_views(Q.CALIB_SEED, 3, [0.0, 0.0, 0.0], [2.0, 4.0])
        centres = np.array([[0.1, 0.0, 0.0], [0.0, 0.2, 0.0], [0.0, 0.0, 0.3]])
        feats = Q.tile_features(cams, Q.tile_rects(), 1024, 1024, centres, 1.0)
        self.assertEqual(feats.shape, (3, 256, 7))
        single = Q.tile_features(cams[1:2], Q.tile_rects(), 1024, 1024, centres[1], 1.0)
        np.testing.assert_allclose(feats[1], single[0])
        with self.assertRaises(ValueError):
            Q.tile_features(cams, Q.tile_rects(), 1024, 1024, np.zeros((2, 3)), 1.0)

    def test_features_have_a_bias_and_unit_direction(self):
        cams = Q.split_views(Q.CALIB_SEED, 2, [0.0, 0.0, 0.0], [2.0, 4.0])
        feats = Q.tile_features(cams, Q.tile_rects(), 1024, 1024, [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(feats.shape, (2, 256, 7))
        np.testing.assert_allclose(feats[..., 6], 1.0)
        np.testing.assert_allclose(np.linalg.norm(feats[..., :3], axis=2), 1.0, atol=1e-5)

    def test_camera_at_the_centre_is_refused(self):
        with self.assertRaises(ValueError):
            Q.tile_features(np.array([[0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 45.0]]), Q.tile_rects(), 1024, 1024, [0.0, 0.0, 0.0], 1.0)


class TestThreshold(unittest.TestCase):
    def test_hand_case(self):
        probs = np.array([[[0.1, 0.2, 0.3, 0.4]]])
        visible = np.ones_like(probs, bool)
        # With budget 0.5 of 4 visible pairs, at most 2 may fall below tau: tau 0.3 drops exactly the 0.1 and 0.2 pairs.
        self.assertAlmostEqual(Q.choose_tau(probs, visible, 0.5), 0.3)
        # With budget 0 nothing may fall below tau: the largest tau is the smallest visible probability.
        self.assertAlmostEqual(Q.choose_tau(probs, visible, 0.0), 0.1)

    def test_no_visible_pair(self):
        probs = np.array([[[0.1, 0.9]]])
        self.assertAlmostEqual(Q.choose_tau(probs, np.zeros_like(probs, bool), 0.001), 0.9)

    def test_negative_budget_is_refused(self):
        probs = np.zeros((1, 1, 2))
        with self.assertRaises(ValueError):
            Q.choose_tau(probs, np.ones_like(probs, bool), -0.1)


class TestAblations(unittest.TestCase):
    def test_const_is_the_share_of_views_each_pair_is_visible(self):
        visible = np.zeros((4, 2, 3), bool)
        visible[:2, 0, 0] = True
        table = Q.const_probs(visible)
        self.assertEqual(table.shape, (2, 3))
        self.assertAlmostEqual(float(table[0, 0]), 0.5)
        self.assertEqual(float(table[1, 2]), 0.0)

    def test_distance_rule_is_in_range_and_shaped_per_tile(self):
        cams = Q.split_views(Q.CALIB_SEED, 3, [0.0, 0.0, 0.0], [2.0, 8.0])
        lights = Q.split_lights(Q.SCENE_SEED, 5, [0.0, 0.0, 0.0], 1.0)
        dmax = float(Q.eye_light_distances(cams, lights).max()) * 1.000001
        probs = Q.distance_probs(cams, lights, 4, dmax)
        self.assertEqual(probs.shape, (3, 4, 5))
        self.assertTrue(((probs >= 0.0) & (probs <= 1.0)).all())
        np.testing.assert_array_equal(probs[:, 0, :], probs[:, 3, :])
        with self.assertRaises(ValueError):
            Q.distance_probs(cams, lights, 4, 0.0)


class TestToolFile(unittest.TestCase):
    def _write(self, text: str) -> Path:
        self._tmp = tempfile.TemporaryDirectory()
        path = Path(self._tmp.name) / "lights.csv"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(self._tmp.cleanup)
        return path

    def test_offsets_csv_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_offsets(Path(tmp) / "o.csv", np.array([[0.5, -0.25, 0.0]]))
            self.assertEqual(path.read_text(encoding="utf-8").splitlines()[0], "dx,dy,dz")

    def test_reader_keeps_the_renderer_with_spaces(self):
        path = self._write("# nosp_x106_tiled_light_lists v1\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2\n"
                           "# power_start=1 power_end=1 allow_battery=0\n# order_seed=20261113\n# adjacent_same_unit=0\n"
                           "# warmup=5 repeats=20 picks=64\n# width=1024 height=1024 tile=64 lights=128 tiles=256\n"
                           "# views=1 arms=1 seconds=1.0\n"
                           "view,arm,tests,kept_pairs,lit_tiles,holes,list_hash,median_ns,min_ns\n"
                           "0,full,32768,100,7,0,00000000000000ff,12.5,11.0\n")
        header, rows = Q.read_arm_csv(path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2")
        self.assertEqual(header["picks"], "64")
        self.assertEqual(rows[0]["tests"], 32768)
        self.assertEqual(rows[0]["list_hash"], 255)
        self.assertEqual(rows[0]["lit_tiles"], 7)
        self.assertEqual(Q.header_problems(header, order_seed=20261113, warmup=5, repeats=20, inner=64), [])
        self.assertEqual(Q.rows_problems(rows, 1, ["full"]), [])

    def test_reader_refuses_the_old_columns(self):
        path = self._write("view,arm,tests,kept_pairs,holes,list_hash,median_ns,min_ns\n0,full,1,1,0,1,1.0,1.0\n")
        with self.assertRaises(ValueError):
            Q.read_arm_csv(path)

    def test_header_and_coverage_problems(self):
        header = {"adjacent_same_unit": "1", "order_seed": "5", "warmup": "5", "repeats": "20", "picks": "32",
                  "power_start": "0", "power_end": "1"}
        problems = Q.header_problems(header, order_seed=5, warmup=5, repeats=20, inner=64)
        self.assertEqual(len(problems), 3)
        rows = [{"view": 0, "arm": "full"}, {"view": 0, "arm": "full"}, {"view": 2, "arm": "full"}]
        text = " ".join(Q.rows_problems(rows, 2, ["full"]))
        self.assertIn("repeated", text)
        self.assertIn("unasked", text)
        self.assertIn("missing", text)


class TestGuard(unittest.TestCase):
    @staticmethod
    def _arm(tests, kept, hashes, holes=None):
        n = len(tests)
        return {"tests": np.asarray(tests, np.int64), "kept": np.asarray(kept, np.int64),
                "holes": np.asarray(holes if holes is not None else [0] * n, np.int64),
                "hash": np.asarray(hashes, np.uint64), "median": np.ones(n)}

    def setUp(self):
        self.pairs = 1000
        self.full = self._arm([1000, 1000, 1000], [100, 120, 90], [1, 2, 3])

    def test_a_deciding_network_passes(self):
        net = self._arm([300, 250, 400], [60, 50, 80], [4, 5, 6], holes=[1, 0, 2])
        self.assertEqual(Q.degenerate_problems({"net_seed1": net}, self.full, self.pairs), [])

    def test_the_same_list_on_every_view_is_blocked(self):
        net = self._arm([300, 300, 300], [60, 60, 60], [7, 7, 7])
        self.assertTrue(any("same list" in p for p in Q.degenerate_problems({"net_seed1": net}, self.full, self.pairs)))

    def test_keeping_or_dropping_everything_on_every_view_is_blocked(self):
        drop = self._arm([0, 0, 0], [0, 0, 0], [1, 2, 3])
        keep = self._arm([1000, 1000, 1000], [1000, 1000, 1000], [1, 2, 3])
        self.assertTrue(any("keeps or drops" in p for p in Q.degenerate_problems({"d": drop}, self.full, self.pairs)))
        self.assertTrue(any("keeps or drops" in p for p in Q.degenerate_problems({"k": keep}, self.full, self.pairs)))

    def test_skipping_no_pair_is_blocked(self):
        same = self._arm([1000, 1000, 1000], [100, 120, 90], [4, 5, 6])
        self.assertTrue(any("skips no pair" in p for p in Q.degenerate_problems({"s": same}, self.full, self.pairs)))

    def test_one_bad_view_does_not_block_a_deciding_network(self):
        net = self._arm([300, 1000, 400], [60, 50, 80], [4, 5, 6])
        self.assertEqual(Q.degenerate_problems({"net_seed1": net}, self.full, self.pairs), [])

    def test_baseline_share_bounds(self):
        self.assertEqual(Q.kept_share_problems([100, 120], 1000, 0.001, 0.5), [])
        self.assertTrue(Q.kept_share_problems([0.5, 0.5], 1000, 0.001, 0.5))
        self.assertTrue(Q.kept_share_problems([900], 1000, 0.001, 0.5))


class TestText(unittest.TestCase):
    def test_empty_pins_end_incomplete_and_unearned_pass_is_recorded(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("raise Incomplete(\"pins are empty", text)
        self.assertIn("raise fc.StepFailed(\"pinned files changed", text)
        self.assertIn("PASS UNEARNED", text)

    def test_gate_names_the_offsets_and_the_unearned_rule(self):
        self.assertIn("moves the light ball by a", Q.GATE)
        self.assertIn("recorded unearned", Q.GATE)

    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), scene_stage(), tool_stage(), labels_stage(), train_stage(), "
                      "calibrate_stage(), probs_stage(),", text)
        self.assertIn("time_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_culls_and_writes_the_outputs(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("CullBaseline", "CullLearned", "--mode", "_lights.csv", "_labels.bin", "steady_clock", "list_hash",
                       "kept_pairs"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
