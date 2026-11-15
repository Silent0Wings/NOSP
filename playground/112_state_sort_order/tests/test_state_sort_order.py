"""
Idea 112: the redesigned gate, the config keys, the baseline and learned orders, the switch count, the training target, the
pair features, the ablation keys, the network-must-decide guard, the held-out subsets, the tool's CSV reader and the stage
list. Pure tests only: no binary is run, no torch is imported, no GPU is used.
Run: python -m unittest discover playground/112_state_sort_order/tests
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

import state_sort_order_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_state_sort_order.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x112_state_sort_order.cpp"
ORDER_HDR = IDEA / "cpp" / "src" / "x112_order.hpp"
CFG = json.loads((IDEA / "configs" / "state_sort_order.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)
        self.assertNotIn("PROPOSED", Q.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_statesort", "ci_upper_vs_statesort"})

    def test_correctness_and_ablations_reported_only(self):
        self.assertIn("reported only", Q.GATE)
        self.assertIn("constant-key and distance-order ablations", Q.GATE)

    def test_unearned_pass_is_in_the_gate(self):
        self.assertIn("recorded as UNEARNED", Q.GATE)

    def test_guard_is_in_the_gate(self):
        self.assertIn("network-must-decide guard", Q.GATE)
        self.assertIn("BLOCKED (degenerate)", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_are_declared_and_empty(self):
        # Empty pins end the flow INCOMPLETE until the main session fills them after the build (plan section 4); once filled,
        # every pin is a 64-hex sha256 (main session 2026-11-15: the tool pin is filled after the build).
        def pinned_ok(want):
            return want == "" or re.fullmatch(r"[0-9a-f]{64}", want) is not None

        self.assertTrue(pinned_ok(CFG["tool_sha256"]))

        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertTrue(pinned_ok(want))
        for run in CFG["source_runs"].values():
            self.assertTrue(pinned_ok(run["state_sha256"]))
            self.assertTrue(pinned_ok(run["idea95_state_sha256"]))
            for rel, want in run["group_pins"].items():
                with self.subTest(rel=rel):
                    self.assertTrue(pinned_ok(want))

    def test_reduced_design(self):
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (64, 2, 10, 20261112))
        self.assertEqual(CFG["directions"], 12)
        self.assertEqual(CFG["train_seeds"], [1337, 2024, 7])
        self.assertGreaterEqual(CFG["draws"], 64)
        self.assertEqual((CFG["shaders"], CFG["textures"], CFG["buckets"], CFG["taps"]), (6, 4, 3, 256))
        self.assertNotIn("window", CFG)  # plan 3.5: at least 64 units of work per timed sample

    def test_nine_meshes_three_per_tier(self):
        full = CFG["source_runs"]["full"]["group_pins"]
        self.assertEqual(len(full), 9)

    def test_features_match_config_widths(self):
        self.assertEqual(len(CFG["train"]["hidden"]), 3)
        self.assertEqual(Q.FEATURES, 10)


class TestMaterials(unittest.TestCase):
    def test_deterministic_and_in_range(self):
        a = Q.split_materials(50, 2, 6, 32, 20261112)
        b = Q.split_materials(50, 2, 6, 32, 20261112)
        np.testing.assert_array_equal(a[0], b[0])
        np.testing.assert_array_equal(a[1], b[1])
        self.assertTrue(((a[0] >= 0) & (a[0] < 6)).all())
        self.assertTrue(((a[1] >= 0) & (a[1] < 32)).all())

    def test_meshes_differ(self):
        a = Q.split_materials(50, 0, 6, 32, 20261112)
        b = Q.split_materials(50, 1, 6, 32, 20261112)
        self.assertFalse(np.array_equal(a[1], b[1]))

    def test_rejects_empty(self):
        with self.assertRaises(ValueError):
            Q.split_materials(0, 0, 6, 32, 1)


class TestOrders(unittest.TestCase):
    shader = np.array([1, 0, 1, 0])
    texture = np.array([0, 0, 1, 0])
    distance = np.array([0.5, 0.2, 0.1, 0.9])

    def test_state_sort_hand_case(self):
        order = Q.state_sort_order(np.arange(4), self.shader, self.texture, self.distance)
        np.testing.assert_array_equal(order, [1, 3, 0, 2])

    def test_state_sort_uses_only_the_draw_set(self):
        order = Q.state_sort_order(np.array([0, 2]), self.shader, self.texture, self.distance)
        np.testing.assert_array_equal(order, [0, 2])

    def test_learned_order_ties_by_index(self):
        keys = np.array([0.9, 0.1, 0.5, 0.1])
        np.testing.assert_array_equal(Q.learned_order(np.arange(4), keys), [1, 3, 2, 0])

    def test_learned_order_rejects_nan(self):
        with self.assertRaises(ValueError):
            Q.learned_order(np.arange(2), np.array([np.nan, 0.0]))

    def test_switches(self):
        self.assertEqual(Q.count_switches([1, 3, 0, 2], self.shader, self.texture), 2)
        self.assertEqual(Q.count_switches([0], self.shader, self.texture), 0)


class TestTarget(unittest.TestCase):
    def test_oracle_hand_case(self):
        depth = np.array([0.10, 0.12, np.inf, 0.50])
        shader = np.array([1, 0, 0, 0])
        texture = np.zeros(4, np.int64)
        rank = Q.oracle_order(depth, shader, texture, 2)
        # Bucket one: groups 0 and 1 (depths 0.10 and 0.12), sorted by shader, so 1 then 0; bucket two: 3; hidden: 2.
        np.testing.assert_array_equal(rank, [1, 0, 3, 2])

    def test_one_bucket_is_the_state_sort(self):
        # One bucket: no depth order inside it, only the state sort (index order when every state matches).
        depth = np.array([0.3, 0.1, 0.2])
        rank = Q.oracle_order(depth, np.zeros(3, np.int64), np.zeros(3, np.int64), 1)
        np.testing.assert_array_equal(rank, [0, 1, 2])

    def test_one_bucket_per_group_is_depth_order(self):
        depth = np.array([0.3, 0.1, 0.2])
        rank = Q.oracle_order(depth, np.zeros(3, np.int64), np.zeros(3, np.int64), 3)
        np.testing.assert_array_equal(rank, [2, 0, 1])

    def test_bucketed_order_hand_case(self):
        # Ranked by key 1, 3 (0.1, ties by index), 2, 0; two buckets of two, each state-sorted: {1, 3} then {0, 2}.
        keys = np.array([0.9, 0.1, 0.5, 0.1])
        shader = np.array([1, 0, 1, 0])
        texture = np.array([0, 0, 1, 0])
        order = Q.bucketed_order(np.arange(4), keys, shader, texture, 2)
        np.testing.assert_array_equal(order, [1, 3, 0, 2])

    def test_bucketed_runs_are_bounded_by_buckets_times_states(self):
        rng = np.random.default_rng(3)
        n = 300
        shader = rng.integers(0, 6, n)
        texture = rng.integers(0, 4, n)
        keys = rng.random(n)
        order = Q.bucketed_order(np.arange(n), keys, shader, texture, 3)
        self.assertLessEqual(Q.count_switches(order, shader, texture) + 1, 3 * 24)

    def test_bucketed_order_rejects_zero_buckets(self):
        with self.assertRaises(ValueError):
            Q.bucketed_order(np.arange(2), np.zeros(2), np.zeros(2, np.int64), np.zeros(2, np.int64), 0)

    def test_rank_targets_are_normalised(self):
        depth = np.array([[0.1, 0.2, 0.3], [0.3, 0.2, 0.1]])
        y = Q.rank_targets(depth, np.zeros(3, np.int64), np.zeros(3, np.int64), 2)
        self.assertEqual(y.dtype, np.float32)
        self.assertEqual(y.shape, (2, 3))
        self.assertTrue(((y >= 0.0) & (y <= 1.0)).all())

    def test_bad_buckets(self):
        with self.assertRaises(ValueError):
            Q.oracle_order(np.array([0.1]), np.zeros(1, np.int64), np.zeros(1, np.int64), 0)


class TestFeatures(unittest.TestCase):
    def test_hand_case(self):
        f = Q.pair_features(camera=[0.0, 0.0, 10.0], centroids=[[0.0, 0.0, 0.0]], normals=[[0.0, 0.0, 1.0]],
                            triangles=[9], shader=[0], texture=[0], rig_centre=[0.0, 0.0, 0.0], unit_radius=1.0,
                            shaders=6, textures=32)
        self.assertEqual(f.shape, (1, Q.FEATURES))
        self.assertEqual(f.dtype, np.float32)
        want = [0.0, 0.0, 1.0, np.log(10.0), 1.0, np.log(10.0), 1.0, 0.0, 0.0, np.log1p(9.0) / 10.0]
        np.testing.assert_allclose(f[0], want, rtol=1e-6, atol=1e-6)

    def test_camera_at_rig_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.pair_features([0.0, 0.0, 0.0], [[1.0, 0.0, 0.0]], [[0.0, 0.0, 1.0]], [1], [0], [0], [0.0, 0.0, 0.0], 1.0,
                            6, 32)

    def test_camera_on_a_centroid_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.pair_features([0.0, 0.0, 5.0], [[0.0, 0.0, 5.0]], [[0.0, 0.0, 1.0]], [1], [0], [0], [0.0, 0.0, 0.0], 1.0,
                            6, 32)


class TestAblations(unittest.TestCase):
    def test_distance_keys(self):
        k = Q.distance_keys([[0.0, 0.0, 0.0], [0.0, 0.0, 2.0]], [[0.0, 0.0, 1.0], [3.0, 4.0, 2.0]])
        self.assertEqual(k.dtype, np.float32)
        np.testing.assert_allclose(k, [[1.0, np.sqrt(29.0)], [1.0, 5.0]], rtol=1e-6)

    def test_constant_keys_tie_every_group(self):
        k = Q.constant_keys(2, 5)
        self.assertEqual(k.shape, (2, 5))
        self.assertTrue((k == 0).all())
        np.testing.assert_array_equal(Q.learned_order(np.arange(5), k[0]), np.arange(5))


class TestSubsets(unittest.TestCase):
    def test_pick_directions_is_even_and_bounded(self):
        ids = np.arange(100, 140)
        picked = Q.pick_directions(ids, 12)
        self.assertEqual(picked.size, 12)
        self.assertTrue(np.isin(picked, ids).all())
        np.testing.assert_array_equal(Q.pick_directions([3, 1, 2], 12), [1, 2, 3])

    def test_pick_rows_by_direction(self):
        rows = np.array([10, 11, 12, 13])
        dirs = np.array([5, 6, 5, 7])
        np.testing.assert_array_equal(Q.pick_rows(rows, dirs, [5, 7]), [10, 12, 13])

    def test_subsample_rows(self):
        rows = np.arange(50)
        sub = Q.subsample_rows(rows, 10)
        self.assertLessEqual(sub.size, 10)
        self.assertTrue(np.isin(sub, rows).all())
        np.testing.assert_array_equal(Q.subsample_rows([4, 2], 10), [2, 4])


class TestGuard(unittest.TestCase):
    shader = np.array([1, 0, 1, 0, 2, 2])
    texture = np.array([0, 0, 1, 0, 3, 1])

    def _distance(self, views=3):
        return np.tile(np.array([0.5, 0.2, 0.1, 0.9, 0.4, 0.3]), (views, 1))

    def test_a_network_that_decides_passes(self):
        rng = np.random.default_rng(0)
        keys = rng.random((3, 6))
        self.assertEqual(Q.key_guard(keys, self.shader, self.texture, self._distance()), [])

    def test_the_same_output_on_every_view_is_blocked(self):
        keys = np.tile(np.array([0.1, 0.5, 0.2, 0.9, 0.3, 0.7]), (3, 1))
        problems = Q.key_guard(keys, self.shader, self.texture, self._distance())
        self.assertTrue(any("same on every view" in p for p in problems))

    def test_tied_keys_are_blocked(self):
        keys = np.tile(np.array([0.1, 0.1, 0.1, 0.1, 0.2, 0.3]), (3, 1)) + np.arange(3)[:, None] * 0.01
        problems = Q.key_guard(keys, self.shader, self.texture, self._distance())
        self.assertTrue(any("share a key" in p for p in problems))

    def test_the_state_sort_on_every_view_is_blocked(self):
        ids = np.arange(6)
        keys = np.zeros((3, 6))
        for v in range(3):
            order = Q.state_sort_order(ids, self.shader, self.texture, self._distance()[v])
            keys[v, order] = np.arange(6)
        problems = Q.key_guard(keys, self.shader, self.texture, self._distance(), buckets=1)
        self.assertTrue(any("state sort on every view" in p for p in problems))

    def test_the_front_to_back_order_on_every_view_is_blocked(self):
        keys = np.tile(self._distance()[0], (3, 1)) + np.arange(3)[:, None] * 0.0
        problems = Q.key_guard(keys, self.shader, self.texture, self._distance())
        self.assertTrue(any("front-to-back" in p for p in problems))

    def test_a_weak_correlation_with_the_oracle_is_reported_not_blocked(self):
        # The held-out rank correlation is report-only (owner re-audit S2-4): a weak network still passes the guard.
        rng = np.random.default_rng(1)
        self.assertEqual(Q.key_guard(rng.random((3, 6)), self.shader, self.texture, self._distance()), [])

    def test_a_non_finite_key_is_blocked(self):
        keys = np.full((3, 6), 0.5)
        keys[0, 0] = np.nan
        self.assertEqual(Q.key_guard(keys, self.shader, self.texture, self._distance()), ["a learned key is not finite"])

    def test_shape_mismatch_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.key_guard(np.zeros((3, 6)), self.shader, self.texture, np.zeros((2, 6)), 0.9)


class TestOrderCsv(unittest.TestCase):
    HEADER = ("# nosp_x112_state_sort_order v1\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2\n# vendor=NVIDIA\n"
              "# power_start=1\n# power_end=1\n# allow_battery=0\n# order_seed=20261112\n# adjacent_same_arm=0\n"
              "# warmup=2\n# repeats=10\n# draws=64\n")
    COLUMNS = ("view,arm,draws,state_switches,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median,"
               "diff_pixels_vs_statesort,draw_calls\n")

    def _write(self, text):
        folder = Path(tempfile.mkdtemp())
        path = folder / "run_order.csv"
        path.write_text(text, encoding="utf-8")
        return path

    def test_reads_header_and_typed_rows(self):
        path = self._write(self.HEADER + self.COLUMNS + "3,statesort,64,12,400,1500.5,1400.0,90.0,0,2\n")
        header, rows = Q.read_order_csv(path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2")
        self.assertEqual(rows[0]["view"], 3)
        self.assertEqual(rows[0]["state_switches"], 12)
        self.assertEqual(rows[0]["gpu_ns_median"], 1500.5)
        self.assertEqual(Q.header_problems(header, order_seed=20261112, warmup=2, repeats=10, draws=64), [])

    def test_wrong_columns_are_refused(self):
        path = self._write(self.HEADER + "view,arm,median_ns\n3,statesort,1.0\n")
        with self.assertRaises(ValueError):
            Q.read_order_csv(path)

    def test_header_checks(self):
        header = {"renderer": "x", "vendor": "y", "power_start": "0", "power_end": "1", "order_seed": "1",
                  "adjacent_same_arm": "1", "warmup": "2", "repeats": "10", "draws": "32"}
        problems = Q.header_problems(header, order_seed=20261112, warmup=2, repeats=10, draws=64)
        self.assertTrue(any("adjacent_same_arm" in p for p in problems))
        self.assertTrue(any("draws" in p for p in problems))
        self.assertTrue(any("power_start" in p for p in problems))
        self.assertTrue(any("order_seed" in p for p in problems))

    def test_missing_header_keys(self):
        self.assertEqual(Q.header_problems({}, order_seed=1, warmup=1, repeats=1, draws=1)[0][:13], "header lacks ")


class TestDiff(unittest.TestCase):
    def test_counts_pixels_not_channels(self):
        a = np.zeros((2, 2, 3), np.uint8)
        b = a.copy()
        b[0, 0, 1] = 5
        b[1, 1, :] = 9
        self.assertEqual(Q.diff_pixels(a, b), 2)

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.diff_pixels(np.zeros((2, 2)), np.zeros((2, 3)))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = " ".join(RUN_FLOW.read_text(encoding="utf-8").split())  # the list is wrapped across lines
        self.assertIn("STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), orders_stage(), "
                      "timing_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)
        self.assertIn('Incomplete("BLOCKED: degenerate', text)

    def test_tool_arms_modes_and_outputs(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "--arm", "--draws", "--state", "_order.csv", "_depth.bin", "_groups.bin", "--view-rows",
                       "statesort2", "ParseArmSpec", "AllFinite", "glDrawElements", "rlLoadShaderProgram", "rlGetShaderIdDefault",
                       "rlClearScreenBuffers"):
            self.assertIn(needle, text)

    def test_order_header_reads_binary(self):
        self.assertIn("ReadBinary", ORDER_HDR.read_text(encoding="utf-8"))
        self.assertNotIn("rlLoadShaderCode", TOOL_SRC.read_text(encoding="utf-8"))  # not exported by this raylib (audit S1-1)
        self.assertIn("AllFinite", ORDER_HDR.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
