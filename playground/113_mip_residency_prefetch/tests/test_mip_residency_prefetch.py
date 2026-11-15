"""
Idea 113: the gate, the GateSpec, the synthetic content, the ordered path, the arms' plans, the degeneracy guard, the model and
the stage list. No binaries are run and no flow is run; the core is pure numpy and the pinned files are only hashed.
Run: python -m unittest discover playground/113_mip_residency_prefetch/tests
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

import mip_residency_prefetch_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_mip_residency_prefetch.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x113_mip_residency_prefetch.cpp"
CFG = json.loads((IDEA / "configs" / "mip_residency_prefetch.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_plan_heading_is_the_redesigned_one(self):
        self.assertIn("## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])",
                      PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_quality_and_ablations_reported_only(self):
        self.assertIn("image quality and missed texels are reported only.", Q.GATE)
        self.assertNotIn("non-empty baseline upload list", Q.GATE)
        self.assertIn("constant (keep the coarse mips) and distance-rule ablations", Q.GATE)

    def test_degenerate_arm_is_blocked_by_the_gate(self):
        self.assertIn("ends the run BLOCKED (degenerate)", Q.GATE)

    def test_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)


class TestSyntheticContent(unittest.TestCase):
    def test_split_textures_is_deterministic_and_inside_the_box(self):
        a = Q.split_textures(7, 16, [-1, -1, -1], [1, 1, 1], [0.1, 0.2])
        b = Q.split_textures(7, 16, [-1, -1, -1], [1, 1, 1], [0.1, 0.2])
        np.testing.assert_array_equal(a["centres"], b["centres"])
        self.assertTrue(np.all(a["centres"] >= -1) and np.all(a["centres"] <= 1))
        self.assertTrue(np.all(a["sizes"] >= 0.1) and np.all(a["sizes"] <= 0.2))

    def test_texture_count_follows_the_triangles(self):
        self.assertEqual(Q.textures_for(100000, 0.001), 100)
        self.assertEqual(Q.textures_for(500000, 0.001), 500)
        self.assertEqual(Q.textures_for(10, 0.001), 16)  # floored for the quick pair

    def test_split_camera_path_has_unit_forwards_at_the_rig_and_both_hemispheres(self):
        pos, fwd = Q.split_camera_path(3, 400, [0, 0, 0], 2.0)
        self.assertEqual(pos.shape, (400, 3))
        np.testing.assert_allclose(np.linalg.norm(fwd, axis=1), 1.0)
        self.assertTrue(np.any(pos[:, 1] > 0) and np.any(pos[:, 1] < 0))
        dist = np.linalg.norm(pos, axis=1)
        self.assertTrue(np.all(dist >= 0.5 - 1e-9) and np.all(dist <= 2.0 + 1e-9))

    def test_mip_bytes_halve_per_level_by_four(self):
        b = Q.mip_bytes(512, 8)
        np.testing.assert_allclose(b[1:] / b[:-1], 0.25)
        self.assertEqual(b[0], 512 * 512 * 4)

    def test_path_order_is_a_nearest_neighbour_walk(self):
        pos = np.array([[0.0, 0, 0], [10.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0]])
        self.assertEqual(Q.path_order(pos), [0, 2, 3, 1])
        self.assertEqual(sorted(Q.path_order(np.random.default_rng(1).random((30, 3)))), list(range(30)))


class TestNeeds(unittest.TestCase):
    def test_nearer_texture_needs_a_finer_mip(self):
        pos = np.array([[0.0, 0.0, -10.0]])
        fwd = np.array([[0.0, 0.0, 1.0]])
        centres = np.array([[0.0, 0.0, -9.0], [0.0, 0.0, 9.0]])  # near and far, both in front
        sizes = np.array([0.5, 0.5])
        wanted = Q.wanted_mips(pos, fwd, centres, sizes, 60.0, 1024, 512, 8)
        self.assertGreaterEqual(wanted[0, 1], wanted[0, 0])
        self.assertGreaterEqual(wanted[0, 0], 0)

    def test_behind_the_camera_is_not_visible(self):
        pos = np.array([[0.0, 0.0, 0.0]])
        fwd = np.array([[0.0, 0.0, 1.0]])
        centres = np.array([[0.0, 0.0, -5.0]])
        wanted = Q.wanted_mips(pos, fwd, centres, np.array([0.5]), 60.0, 1024, 512, 8)
        self.assertEqual(int(wanted[0, 0]), -1)

    def test_need_masks_hold_one_mip_per_visible_texture(self):
        wanted = np.array([[2, -1, 0]])
        need = Q.need_masks(wanted, 4)
        self.assertEqual(need.shape, (1, 3, 4))
        self.assertEqual(int(need.sum()), 2)
        self.assertTrue(need[0, 0, 2] and need[0, 2, 0])


class TestResidency(unittest.TestCase):
    def test_keeps_the_top_scores_within_budget(self):
        score = np.array([[0.9, 0.1], [0.5, 0.0]])
        bytes_mip = np.array([4.0, 1.0])
        resident = Q.plan_residency(score, bytes_mip, 5.0)
        # 0.9 costs 4 (kept), 0.5 costs 4 (4 + 4 > 5, skipped), 0.1 costs 1 (kept), 0.0 is never kept
        self.assertTrue(resident[0, 0])
        self.assertFalse(resident[1, 0])
        self.assertTrue(resident[0, 1])
        self.assertFalse(resident[1, 1])

    def test_ties_go_to_the_coarser_mip_first(self):
        score = np.array([[1.0, 1.0]])
        bytes_mip = np.array([4.0, 1.0])
        resident = Q.plan_residency(score, bytes_mip, 1.0)
        self.assertFalse(resident[0, 0])
        self.assertTrue(resident[0, 1])

    def test_missing_uploads_are_needs_not_resident(self):
        need = np.array([[True, True], [False, True]])
        resident = np.array([[True, False], [False, False]])
        np.testing.assert_array_equal(Q.missing_uploads(need, resident), [[False, True], [False, True]])

    def test_baseline_fills_the_budget_with_the_need_first(self):
        bytes_mip = Q.mip_bytes(512, 8)
        need_prev = np.zeros((4, 8), bool)
        need_prev[1, 2] = True
        resident_prev = np.zeros((4, 8), bool)
        budget = 2 * bytes_mip[2]  # room for the needed mip (128 side) and the coarse rest
        resident = Q.plan_residency(Q.baseline_score(need_prev, resident_prev, 8), bytes_mip, budget)
        self.assertTrue(resident[1, 2])
        used = float((resident * bytes_mip[None, :]).sum())
        self.assertLessEqual(used, budget)
        free = budget - used
        left_out = np.broadcast_to(bytes_mip[None, :], (4, 8))[~resident]
        self.assertTrue(np.all(left_out > free))  # nothing left out would still fit: the budget is full, not empty

    def test_static_plan_is_the_same_on_every_call(self):
        a = Q.plan_residency(Q.static_score(5, 8), Q.mip_bytes(512, 8), 1e6)
        b = Q.plan_residency(Q.static_score(5, 8), Q.mip_bytes(512, 8), 1e6)
        np.testing.assert_array_equal(a, b)
        self.assertTrue(a[:, 7].all())  # the coarsest mips come first

    def test_distance_score_puts_the_predicted_mip_first(self):
        score = Q.distance_score(np.array([3, -1]), 8)
        self.assertGreater(score[0, 3], score[0, 0])
        self.assertTrue(np.all(score > 0))

    def test_budget_binding_only_when_the_needs_do_not_fit(self):
        bytes_mip = Q.mip_bytes(512, 8)
        need = np.zeros((2, 3, 8), bool)
        need[0, 0, 7] = True
        self.assertFalse(Q.budget_binding(need, bytes_mip, 1e9))
        self.assertTrue(Q.budget_binding(need, bytes_mip, 10.0))


class TestGuard(unittest.TestCase):
    def test_a_constant_output_is_degenerate(self):
        scores = np.full((3, 2, 2), 0.5)
        resident = np.zeros((3, 2, 2), bool)
        resident[:, 0, 0] = True
        need = np.ones((3, 2, 2), bool)
        reasons = Q.degenerate_reasons(scores, resident, np.zeros_like(resident), need)
        self.assertIn("the learned output is the same on every view", reasons)

    def test_keeping_everything_is_degenerate(self):
        scores = np.random.default_rng(0).random((3, 2, 2))
        resident = np.ones((3, 2, 2), bool)
        reasons = Q.degenerate_reasons(scores, resident, np.zeros_like(resident), np.ones((3, 2, 2), bool))
        self.assertIn("the learned plan keeps every entry on every view", reasons)

    def test_the_same_plan_as_the_baseline_is_degenerate(self):
        scores = np.random.default_rng(1).random((3, 2, 2))
        resident = np.random.default_rng(2).random((3, 2, 2)) > 0.5
        need = np.ones((3, 2, 2), bool)
        reasons = Q.degenerate_reasons(scores, resident, resident.copy(), need)
        self.assertIn("the learned plan changes nothing beyond the baseline's plan", reasons)

    def test_a_real_choice_passes_the_guard(self):
        need = np.array([[[True, False]], [[False, True]]])
        scores = np.array([[[0.9, 0.1]], [[0.1, 0.9]]])
        learned = np.array([[[True, False]], [[False, False]]])
        baseline = np.zeros((2, 1, 2), bool)
        self.assertEqual(Q.degenerate_reasons(scores, learned, baseline, need), [])


class TestModel(unittest.TestCase):
    def test_path_features_use_only_the_two_previous_poses(self):
        rng = np.random.default_rng(4)
        pos = rng.normal(size=(6, 3)) + np.array([0.0, 0.0, 5.0])
        fwd = rng.normal(size=(6, 3))
        fwd /= np.linalg.norm(fwd, axis=1, keepdims=True)
        x = Q.path_features(pos, fwd, [0, 0, 0], 2.0)
        self.assertEqual(x.shape, (6, Q.MODEL_INPUTS))
        self.assertTrue(np.all(x[:2] == 0.0))
        feats = Q.pose_features(pos, fwd, [0, 0, 0], 2.0)
        np.testing.assert_allclose(x[3, :8], feats[2])
        np.testing.assert_allclose(x[3, 8:], feats[2] - feats[1])

    def test_training_pairs_start_at_view_two(self):
        pos, fwd = Q.split_camera_path(9, 20, [0, 0, 0], 2.0)
        need = np.zeros((20, 3, 4), bool)
        x, y = Q.training_pairs(pos, fwd, need, [0, 0, 0], 2.0)
        self.assertEqual(x.shape, (18, Q.MODEL_INPUTS))
        self.assertEqual(y.shape, (18, 12))

    def test_extrapolated_pose_continues_the_motion(self):
        pos = np.array([[0.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0]])
        fwd = np.tile([1.0, 0.0, 0.0], (3, 1))
        p_hat, f_hat = Q.extrapolated_poses(pos, fwd)
        np.testing.assert_allclose(p_hat[2], [2.0, 0.0, 0.0])  # view 2 from views 1 and 0
        np.testing.assert_allclose(np.linalg.norm(f_hat, axis=1), 1.0)

    def test_training_lowers_the_loss_on_a_tiny_set(self):
        rng = np.random.default_rng(0)
        x = np.hstack([rng.normal(size=(40, 7)), np.ones((40, 1))])
        y = (x[:, :1] > 0).astype(np.float64) * np.ones((1, 6))
        _, losses = Q.train_model(x, y, 1, 8, 60, 0.5)
        self.assertLess(losses[-1], losses[0])
        self.assertTrue(all(np.isfinite(losses)))

    def test_predict_is_a_probability(self):
        model = Q.init_model(5, 8, 4, 6)
        p = Q.predict(model, np.ones((3, 8)))
        self.assertEqual(p.shape, (3, 6))
        self.assertTrue(np.all((p > 0) & (p < 1)))

    def test_direction_sums_add_per_direction(self):
        out = Q.direction_sums(np.array([1.0, 2.0, 4.0]), np.array([0, 1, 0]), 2)
        np.testing.assert_allclose(out, [5.0, 2.0])


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_or_hex_digests(self):
        # Empty before the run is set up; filled with sha256 digests after the build (the flow checks them).
        digests = [CFG["tool_sha256"], *CFG["pins"].values(), *(r["state_sha256"] for r in CFG["source_runs"].values())]
        for d in digests:
            self.assertTrue(d == "" or (len(d) == 64 and all(c in "0123456789abcdef" for c in d)), d)

    def test_declared_recipe(self):
        self.assertEqual((CFG["mips"], CFG["base_side"]), (8, 512))
        self.assertEqual(CFG["textures_per_triangle"], 0.001)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (5, 20, 20261313))

    def test_timed_samples_replay_at_least_64_times(self):
        self.assertGreaterEqual(CFG["inner"], 64)

    def test_budget_is_a_binding_share(self):
        self.assertTrue(0.0 < CFG["budget_share"] < 0.1)

    def test_recorded_hashes_match_when_pinned(self):
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(_sha(REPO / rel), want)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), schedule_stage(), "
                      "stall_stage(), score_stage(),", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_arms_are_the_declared_ones(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('STATIC, DISTANCE = "static_coarse", "distance_rule"', text)

    def test_tool_writes_the_stall_csv_and_times_the_uploads(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("glTexSubImage2D", "glFinish", "_stall.csv", "view,tex,mip,side", "RoundOrder", "--inner",
                       "# inner=", "kMinInner"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
