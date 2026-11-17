"""
Idea 122: the gate, the config, the pool centres, the region masks, the pooled choice, the frame time, the degeneracy guard,
the memory rule, the arguments, the binary layouts, and the contract between the flow and the C++ tool (flags and the frame
CSV header). No binary is run, no torch is imported, no network is run; the C++ and the flow are read as text.
Run: python -m unittest discover playground/122_occlusion_pooled_masks_async/tests
"""
from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pooled_async_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_pooled_masks_async.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "pooled_async_core.py"
TOOL_CPP = IDEA / "cpp" / "src" / "nosp_x122_pooled_async.cpp"
POOL_CPP = IDEA / "cpp" / "src" / "x122_pool.cpp"
CFG = json.loads((IDEA / "configs" / "pooled_async.json").read_text(encoding="utf-8"))

RIG = (0.1, -0.2, 0.3)
DISTANCES = (1.5, 2.0, 3.0)
CAP_MIN_Y = 0.3
MARGIN = 0.05
COVERING = 0.02
UNIT = 0.5


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13, owner round 51 items 5 and 6", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_baseline_is_exact_back_face_culling(self):
        self.assertIn("exact back-face culling at the camera point, per frame", Q.GATE)
        self.assertNotIn("1.10", Q.GATE)
        self.assertNotIn("resident", Q.GATE)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier_with_three_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "tier")
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_backface", "ci_upper_vs_backface"})
        self.assertFalse(any("memory" in c.metric for c in Q.GATE_SPEC.criteria))

    def test_union_rule_is_dropped(self):
        self.assertNotIn("union", Q.GATE)
        self.assertIn("the pooled mask until its exact mask is ready, then the exact mask alone", Q.GATE)

    def test_network_guard_is_in_the_gate(self):
        self.assertIn("the network decides nothing on any mesh and seed", Q.GATE)
        self.assertIn("keep or drop every cell on every frame", Q.GATE)
        self.assertIn("equal the pooled masks on every frame", Q.GATE)

    def test_holes_are_not_computed(self):
        self.assertIn("Holes are not computed in this design.", Q.GATE)


class TestPoolCentres(unittest.TestCase):
    def centres(self, count=20, seed=20261323):
        return Q.split_pool_centres(RIG, DISTANCES, CAP_MIN_Y, UNIT, COVERING, MARGIN, seed, count=count)

    def test_shape(self):
        self.assertEqual(Q.split_pool_centres(RIG, DISTANCES, CAP_MIN_Y, UNIT, COVERING, MARGIN, 1).shape, (100, 4))
        self.assertEqual(self.centres().shape, (20, 4))

    def test_radius_is_the_covering_radius_at_the_distance(self):
        c = self.centres()
        dist = np.linalg.norm(c[:, :3] - np.asarray(RIG), axis=1)
        np.testing.assert_allclose(c[:, 3], COVERING * dist)

    def test_directions_clear_the_cap_by_the_margin(self):
        c = self.centres()
        offset = c[:, :3] - np.asarray(RIG)
        unit = offset / np.linalg.norm(offset, axis=1)[:, None]
        self.assertTrue((unit[:, 1] >= CAP_MIN_Y + MARGIN - 1e-9).all())

    def test_distances_stay_within_the_shells(self):
        c = self.centres()
        dist = np.linalg.norm(c[:, :3] - np.asarray(RIG), axis=1)
        self.assertTrue((dist >= min(DISTANCES) - 1e-9).all())
        self.assertTrue((dist <= max(DISTANCES) + 1e-9).all())

    def test_deterministic_per_seed(self):
        np.testing.assert_array_equal(self.centres(seed=5), self.centres(seed=5))
        self.assertFalse(np.array_equal(self.centres(seed=5), self.centres(seed=6)))

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            Q.split_pool_centres(RIG, [], CAP_MIN_Y, UNIT, COVERING, MARGIN, 1)
        with self.assertRaises(ValueError):
            Q.split_pool_centres(RIG, DISTANCES, 0.99, UNIT, COVERING, 0.05, 1)
        with self.assertRaises(ValueError):
            Q.split_pool_centres(RIG, DISTANCES, CAP_MIN_Y, 0.0, COVERING, MARGIN, 1)
        with self.assertRaises(ValueError):
            Q.split_pool_centres(RIG, DISTANCES, CAP_MIN_Y, UNIT, 0.0, MARGIN, 1)
        with self.assertRaises(ValueError):
            Q.split_pool_centres(RIG, DISTANCES, CAP_MIN_Y, UNIT, COVERING, MARGIN, 1, count=0)


class TestRegionMask(unittest.TestCase):
    def test_region_points_centre_then_spread_at_the_spread_radius(self):
        pts = Q.region_points((1.0, 2.0, 3.0), 0.5, k=7)
        self.assertEqual(pts.shape, (7, 3))
        np.testing.assert_allclose(pts[0], [1.0, 2.0, 3.0])
        np.testing.assert_allclose(np.linalg.norm(pts[1:] - pts[0], axis=1), Q.REGION_SPREAD * 0.5)

    def test_region_points_are_fixed(self):
        np.testing.assert_array_equal(Q.region_points((0, 0, 0), 1.0), Q.region_points((0, 0, 0), 1.0))

    def test_region_mask_is_the_union_over_the_points(self):
        def walk(pts):
            return np.eye(3, dtype=bool)[np.arange(len(pts)) % 3]
        got = Q.region_mask(walk, (0.0, 0.0, 0.0), 1.0, k=2)
        np.testing.assert_array_equal(got, [True, True, False])

    def test_pool_masks_per_region(self):
        def walk(pts):
            return np.eye(4, dtype=bool)[np.arange(len(pts)) % 4]
        centres = np.array([[0.0, 0.0, 0.0, 1.0], [5.0, 0.0, 0.0, 1.0]])
        got = Q.pool_masks(walk, centres, k=2)
        np.testing.assert_array_equal(got, [[True, True, False, False], [False, False, True, True]])

    def test_walk_shape_is_checked(self):
        with self.assertRaises(ValueError):
            Q.region_mask(lambda pts: np.ones((1, 3), bool), (0.0, 0.0, 0.0), 1.0, k=2)
        with self.assertRaises(ValueError):
            Q.pool_masks(lambda pts: np.ones((1, 3), bool), np.array([[0.0, 0.0, 0.0, 1.0]]), k=2)


class TestChoosePooled(unittest.TestCase):
    CENTRES = np.array([[0.0, 0.0, 0.0, 1.0], [5.0, 0.0, 0.0, 1.0], [0.4, 0.0, 0.0, 0.5]])

    def test_nearest_ball_that_holds_the_camera(self):
        self.assertEqual(Q.choose_pooled(self.CENTRES, (0.3, 0.0, 0.0)), 2)

    def test_single_nearest_centre_when_no_ball_holds_it(self):
        # (2, 0, 0) is inside no ball; the nearest centre is index 2 (distance 1.6), not a union of two.
        self.assertEqual(Q.choose_pooled(self.CENTRES, (2.0, 0.0, 0.0)), 2)
        self.assertEqual(Q.choose_pooled(self.CENTRES, (10.0, 0.0, 0.0)), 1)

    def test_bad_centres(self):
        with self.assertRaises(ValueError):
            Q.choose_pooled(np.zeros((0, 4)), (0.0, 0.0, 0.0))


class TestFrameTime(unittest.TestCase):
    def test_larger_of_cpu_and_gpu(self):
        np.testing.assert_allclose(Q.frame_time([1.0, 5.0], [2.0, 3.0], "a"), [2.0, 5.0])

    def test_shape_and_positivity(self):
        with self.assertRaises(ValueError):
            Q.frame_time(np.ones(2), np.ones(3), "a")
        with self.assertRaises(ValueError):
            Q.frame_time([1.0], [-1.0], "a")
        # A frame with no draw has GPU time 0: a valid input (counted by the flow, never divided by).
        np.testing.assert_allclose(Q.frame_time([1.0], [0.0], "a"), [1.0])

    def test_frame_sums_per_path(self):
        out = Q.frame_sums([1.0, 2.0, 3.0, 4.0], [0, 1, 0, 2], np.array([0, 1, 2]))
        np.testing.assert_allclose(out, [4.0, 2.0, 4.0])

    def test_frame_sums_checks_the_ids(self):
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [5], np.array([0, 1]))
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0, 2.0], [0, 0], np.array([0, 1]))


class TestDegenerate(unittest.TestCase):
    # Rows are frames: mask id (-1 = pooled only), differing cells from the pool, cells the exact mask keeps; 4 groups.
    def test_same_exact_mask_on_every_frame(self):
        self.assertEqual(Q.degenerate([7, 7, 7], [1, 1, 1], [2, 2, 2], 4),
                         "the exact mask is the same on every frame of the mesh")

    def test_equal_to_the_pool_on_every_frame(self):
        self.assertEqual(Q.degenerate([1, 2, 3], [0, 0, 0], [2, 1, 3], 4),
                         "the exact mask equals the pooled mask on every frame of the mesh")

    def test_keeps_or_drops_every_cell_on_every_frame(self):
        self.assertIn("keeps or drops every cell", Q.degenerate([1, 2, 3], [1, 1, 2], [0, 4, 0], 4))

    def test_no_exact_mask_ever_ready(self):
        self.assertIn("no exact mask", Q.degenerate([-1, -1], [0, 0], [4, 4], 4))

    def test_a_deciding_network_passes(self):
        self.assertEqual(Q.degenerate([1, 2, 3], [0, 1, 2], [3, 2, 1], 4), "")

    def test_pooled_only_frames_are_not_judged(self):
        self.assertEqual(Q.degenerate([-1, -1, 1, 2], [0, 0, 1, 1], [2, 2, 1, 2], 4), "")

    def test_shape_is_checked(self):
        with self.assertRaises(ValueError):
            Q.degenerate([1, 2], [0], [1, 2], 4)
        with self.assertRaises(ValueError):
            Q.degenerate([1], [0], [1], 0)


class TestMemory(unittest.TestCase):
    def test_memory_ratio_is_reported_only(self):
        self.assertAlmostEqual(Q.memory_ratio(110, 100), 1.1)
        with self.assertRaises(ValueError):
            Q.memory_ratio(0, 1)

    def test_unearned_mark(self):
        self.assertTrue(Q.unearned(0.9, 1.0))
        self.assertTrue(Q.unearned(1.0, 1.0))
        self.assertFalse(Q.unearned(1.1, 1.0))


class TestArgumentsAndBytes(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 2024]), [
            "full", "backface", "backface_b",
            "pooled_async_seed1337", "pooled_only_seed1337", "exact_now_seed1337", "distance_rule_seed1337",
            "pooled_async_seed2024", "pooled_only_seed2024", "exact_now_seed2024", "distance_rule_seed2024"])

    def test_net_tokens_are_onnx_arms(self):
        self.assertEqual(Q.net_tokens({7: ("a.onnx", 0.25)}), ["--onnx-arm", "seed7=a.onnx:0.25"])

    def test_pool_tokens_in_seed_order(self):
        self.assertEqual(Q.pool_tokens({2024: "b.bin", 7: "a.bin"}), ["--pool", "seed7=a.bin", "--pool", "seed2024=b.bin"])

    def test_pool_bytes_layout_and_range(self):
        blob = Q.pool_bytes(np.array([[1, 0, 1], [0, 0, 1]], bool))
        self.assertEqual(blob, bytes([1, 0, 1, 0, 0, 1]))
        with self.assertRaises(ValueError):
            Q.pool_bytes(np.array([[2, 0]]))

    def test_centre_bytes_layout(self):
        blob = Q.centre_bytes(np.array([[1.0, 2.0, 3.0, 0.5], [4.0, 5.0, 6.0, 0.25]]))
        self.assertEqual(len(blob), 2 * 4 * 4)
        np.testing.assert_allclose(np.frombuffer(blob, "<f4").reshape(2, 4)[1], [4.0, 5.0, 6.0, 0.25])
        with self.assertRaises(ValueError):
            Q.centre_bytes(np.array([[0.0, 0.0, 0.0, 0.0]]))


class TestConfig(unittest.TestCase):
    def test_seeds_orders_and_pool(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual(CFG["order_seed"], 20261322)
        self.assertEqual((CFG["pool_count"], CFG["pool_seed"]), (100, 20261323))
        self.assertEqual((CFG["paths"], CFG["frames"], CFG["path_seed"]), (8, 240, 20261299))
        self.assertEqual(CFG["draws"], 64)

    def test_source_runs_name_three_idea_roots(self):
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["root"].endswith(f"/{mode}"))
            self.assertIn("96_occlusion_size_tiers_all_meshes", run["root"])
            self.assertIn("95_occlusion_mesh_size_tiers", run["idea95_root"])
            self.assertIn("136_occlusion_node_pruning_cap_usable", run["idea100_root"])
            self.assertTrue(run["idea100_root"].endswith(f"/{mode}"))
            self.assertTrue(run["idea100_state_sha256"] == "" or len(run["idea100_state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
            for rel, sha in run["idea100_pins"].items():
                self.assertIn("136_occlusion_node_pruning_cap_usable", rel)
                self.assertTrue(sha == "" or len(sha) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)

    def test_train_seed_is_read_from_idea136_record(self):
        # The flow never recomputes idea 100's split or tau from the seed: it takes each (mesh, S) network and its recorded tau
        # from idea 136's state.json (read-only). T100k_1 seed 1337 was re-trained as train seed 1340; the key stays 1337.
        state = REPO / CFG["source_runs"]["full"]["idea100_root"] / "state.json"
        if not state.is_file():
            self.skipTest("idea 136's full state.json is not there")
        trained = json.loads(state.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        rec = trained["T100k_1"]["1337"]
        self.assertEqual(rec.get("train_seed"), 1340)
        self.assertAlmostEqual(rec["tau"], 1.5646219e-05, places=12)
        for mesh, per_seed in trained.items():
            for s, r in per_seed.items():
                if (mesh, s) != ("T100k_1", "1337"):
                    self.assertEqual(r.get("train_seed", int(s)), int(s), (mesh, s))
                self.assertTrue((state.parent / r["onnx"]).is_file(), (mesh, s))


class TestContract(unittest.TestCase):
    """The flow and the C++ tool must agree: the flags the flow passes, and the frame CSV header the tool writes."""

    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), pool_stage(), paths_stage(), timing_stage(), "
                      "score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_flow_flags_exist_in_the_tool(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        # The pool and network tokens are built in pooled_async_core.py, the rest in run_flow.py.
        flow = RUN_FLOW.read_text(encoding="utf-8") + CORE.read_text(encoding="utf-8")
        for flag in ("--tree", "--removable", "--centroids", "--pool-centres", "--pool", "--onnx-arm", "--rig", "--target", "--unit-radius",
                     "--max-group", "--path", "--out", "--width", "--height", "--fovy", "--warmup", "--repeats", "--draws",
                     "--order-seed"):
            self.assertIn(f'"{flag}"', cpp, flag)
            self.assertIn(f'"{flag}"', flow, flag)
        for gone in ("--net", "--arm"):
            self.assertNotIn(f'"{gone}"', flow)
            self.assertNotIn(f'"{gone}"', cpp)

    def test_tool_writes_exactly_the_flow_columns(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        self.assertIn('"' + ",".join(Q.FRAME_COLUMNS) + '\\n"', cpp.replace('"\n           "', ""))

    def test_tool_names_its_arms_as_the_core_does(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        for prefix in ("pooled_async_", "pooled_only_", "exact_now_", "distance_rule_"):
            self.assertIn(prefix, cpp)
        self.assertEqual(Q.async_arm(7), "pooled_async_seed7")
        self.assertEqual(Q.distance_arm(7), "distance_rule_seed7")

    def test_tool_has_one_pool_per_network(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        self.assertIn("each network needs exactly one pool of its name", cpp)

    def test_tool_uses_the_single_nearest_lookup_and_no_union(self):
        pool = POOL_CPP.read_text(encoding="utf-8")
        self.assertNotIn("UnionMasks", pool + TOOL_CPP.read_text(encoding="utf-8"))
        self.assertNotIn("TODO(main session)", pool)

    def test_tool_compiles_the_window_and_target_unqualified(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        self.assertNotIn("nosp::x122::RaylibWindow", cpp)
        self.assertNotIn("nosp::x122::OffscreenTarget", cpp)

    def test_path_change_resets_the_held_mask(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        self.assertIn("s.framePath[un.exactFrame] != s.framePath[frame]", cpp)

    def test_back_face_upload_is_outside_the_timer(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        gl = (IDEA / "cpp" / "src" / "x122_gl.cpp").read_text(encoding="utf-8")
        self.assertIn("void GpuIndexBuffer::Upload(", gl)
        self.assertLess(cpp.index("dynA.Upload(0, backIdx)"), cpp.index("DrawUnit(target.Get(), camera"))

    def test_pool_functions_are_defined(self):
        import re
        pool = POOL_CPP.read_text(encoding="utf-8")
        for name in ("ParseTreeBytes", "TreeBytes", "WalkKeep", "ForceNonRemovable", "MaskId", "CountKept", "CountDiffering",
                     "DistanceBudgetKeep", "ParsePool", "PoolBytes", "PoolLookup", "PoolSelfCheck"):
            self.assertIsNotNone(re.search(r"^[^\n/]*\b" + name + r"\(", pool, re.M), f"{name} has no definition")

    def test_triangles_column_is_in_the_contract(self):
        self.assertIn("triangles_drawn", Q.FRAME_COLUMNS)
        self.assertLess(Q.FRAME_COLUMNS.index("cells_drawn"), Q.FRAME_COLUMNS.index("triangles_drawn"))

    def test_cpu_and_gpu_are_both_per_draw(self):
        cpp = TOOL_CPP.read_text(encoding="utf-8")
        self.assertIn("subMedian / static_cast<double>(a.draws)", cpp)
        self.assertIn("timer.Elapsed(u) / a.draws", cpp)

    def test_core_has_no_torch_or_other_idea_import(self):
        text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("torch", text)
        for needle in ("import node_core", "import live_core", "import query_core"):
            self.assertNotIn(needle, text)

    def test_random_draws_only_in_split_functions(self):
        tree = ast.parse(CORE.read_text(encoding="utf-8"))
        draws = {"default_rng", "normal", "uniform", "random", "integers"}
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            calls = {sub.attr for sub in ast.walk(node) if isinstance(sub, ast.Attribute)}
            if node.name.startswith("split"):
                self.assertIn("default_rng", calls)
            else:
                self.assertFalse(calls & draws, f"{node.name} draws random numbers")

    def test_flow_summary_has_no_two_nearest_rule(self):
        self.assertNotIn("two nearest", RUN_FLOW.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
