"""
Idea 154: the proposed gate and its GateSpec, the margin labels (a visible group is never dropped), the distance rule, the
level rule (the finer level when unsure) and its calibration, the extra training poses and their cap guard, the weight file,
the network (trained on a tiny problem; the device path against the numpy path), the best-case findings, the estimate, the
config, the stage list and the no-random rule. The tool's --self-check runs when the tool is built. No flow is run.
Training in these tests may fall back to the CPU (NOSP_ALLOW_CPU_TRAIN=1 is set here, as the brief allows for unit tests).
Run: python -m pytest -q playground/154_part_lod_margin_gpu/tests
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("NOSP_ALLOW_CPU_TRAIN", "1")

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import margin_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_part_lod_margin_gpu.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "margin_core.py"
CFG = json.loads((IDEA / "configs" / "part_lod_margin_gpu.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
SHADERS = IDEA / "cpp" / "shaders"


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_three_criteria_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertTrue(Q.GATE_SPEC.model_scored)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_distance", "ci_upper_vs_distance", "median_ratio_vs_full"})

    def test_gate_is_proposed_not_declared(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("NOT declared", Q.DECLARED)

    def test_gate_names_the_gpu_path_and_the_floor(self):
        for words in ("evaluated on the GPU by compute passes", "indirect draw", "40 dB", "best case", "p50 / p95 / p99"):
            self.assertIn(words, Q.GATE)

    def test_evaluate_needs_all_three(self):
        row = {"unit": "T", "median_ratio_vs_distance": 0.9, "ci_upper_vs_distance": 0.95, "median_ratio_vs_full": 0.8}
        self.assertTrue(Q.GATE_SPEC.unit_passes(row))
        self.assertFalse(Q.GATE_SPEC.unit_passes({**row, "median_ratio_vs_full": 1.01}))
        self.assertFalse(Q.GATE_SPEC.unit_passes({**row, "ci_upper_vs_distance": 1.0}))


class TestBudgetAndFeatures(unittest.TestCase):
    def test_budget_falls_with_the_psnr(self):
        b40, b45 = Q.image_budget(40.0, 100, 100), Q.image_budget(45.0, 100, 100)
        self.assertAlmostEqual(b40, 3 * 100 * 100 * 255.0 ** 2 / 1e4)
        self.assertAlmostEqual(b40 / b45, 10 ** 0.5, places=6)

    def test_margin_settings(self):
        self.assertEqual(Q.margin_problem(45.0, 43.5), "")
        self.assertNotEqual(Q.margin_problem(40.0, 40.0), "")
        self.assertNotEqual(Q.margin_problem(44.0, 45.0), "")
        self.assertEqual(Q.margin_problem(float(CFG["label_psnr_db"]), float(CFG["calib_psnr_db"])), "")

    def test_features(self):
        f = Q.camera_features([[3.0, 0.0, 4.0]], [0.0, 0.0, 0.0], 5.0)
        self.assertEqual(f.dtype, np.float32)
        np.testing.assert_allclose(f[0], [0.6, 0.0, 0.8, 0.0, 1.0], atol=1e-6)
        with self.assertRaises(ValueError):
            Q.camera_features([[0.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 1.0)


class TestLabels(unittest.TestCase):
    def setUp(self):
        # One view, four groups. Group 3 is hidden (cover 0). sse[v][g] = error at levels 1, 2, 3.
        self.sse = np.array([[[1.0, 4.0, 50.0], [2.0, 3.0, 60.0], [10.0, 30.0, 70.0], [5.0, 5.0, 0.0]]], np.float32)
        self.cover = np.array([[10, 10, 10, 0]], np.uint32)
        self.tri = np.array([100, 100, 100, 100])

    def test_hidden_group_is_dropped_visible_never(self):
        lab = Q.labels_margin(self.sse, self.cover, self.tri, budget=1e9)
        self.assertEqual(lab[0, 3], Q.DROPPED)
        self.assertTrue((lab[0, :3] < Q.DROPPED).all())
        # An unlimited budget: every visible group takes its best-ratio level (idea 124's greedy: the first level a
        # group takes is kept). Ratios: g0 50 / 1 at level 1; g1 80 / 3 at level 2; g2 50 / 10 at level 1.
        self.assertEqual(lab[0, :3].tolist(), [1, 2, 1])

    def test_zero_budget_keeps_visible_groups_whole(self):
        lab = Q.labels_margin(self.sse, self.cover, self.tri, budget=0.0)
        self.assertEqual(lab[0].tolist(), [0, 0, 0, 3])

    def test_budget_is_never_exceeded(self):
        for budget in (1.0, 3.0, 6.0, 8.0, 20.0, 40.0):
            lab = Q.labels_margin(self.sse, self.cover, self.tri, budget=budget)
            self.assertLessEqual(float(Q.predicted_sse(lab, self.sse)[0]), budget + 1e-9)

    def test_a_tighter_budget_is_never_coarser(self):
        loose = Q.labels_margin(self.sse, self.cover, self.tri, budget=Q.image_budget(40.0, 8, 8) / 1e3)
        tight = Q.labels_margin(self.sse, self.cover, self.tri, budget=Q.image_budget(45.0, 8, 8) / 1e3)
        self.assertLessEqual(int(tight[0, :3].sum()), int(loose[0, :3].sum()))

    def test_greedy_order(self):
        # budget 5, ranked by triangles saved per error: g0 at level 1 (50 / 1, taken, 4 left), g1 at level 2
        # (80 / 3, taken, 1 left), g1 at level 1 (decided), g0 at level 2 (decided), g2 (10 and 30: too dear).
        lab = Q.labels_margin(self.sse, self.cover, self.tri, budget=5.0)
        self.assertEqual(lab[0].tolist(), [1, 2, 0, 3])

    def test_shapes_are_checked(self):
        with self.assertRaises(ValueError):
            Q.labels_margin(self.sse, self.cover[:, :3], self.tri, 1.0)
        with self.assertRaises(ValueError):
            Q.labels_margin(self.sse, self.cover, self.tri, -1.0)


class TestDistanceRule(unittest.TestCase):
    def test_distances_and_levels(self):
        d = Q.group_distances([[0.0, 0.0, 0.0]], [[1.0, 0.0, 0.0], [0.0, 3.0, 4.0], [10.0, 0.0, 0.0]])
        self.assertEqual(d.dtype, np.float32)
        np.testing.assert_allclose(d[0], [1.0, 5.0, 10.0])
        self.assertEqual(Q.distance_levels(d, (2.0, 7.0))[0].tolist(), [0, 1, 2])
        with self.assertRaises(ValueError):
            Q.distance_levels(d, (7.0, 2.0))

    def test_rule_never_drops(self):
        d = np.linspace(0.0, 100.0, 50, dtype=np.float32).reshape(5, 10)
        self.assertLess(int(Q.distance_levels(d, (1.0, 2.0)).max()), Q.DROPPED)

    def test_fit_stays_within_the_budget_on_every_view(self):
        rng = np.random.default_rng(3)
        dist = rng.uniform(1.0, 10.0, (6, 12)).astype(np.float32)
        sse = np.stack([1.0 / dist, 3.0 / dist, 100.0 / dist], axis=2).astype(np.float32)  # near groups cost more
        tri = np.full(12, 50)
        fit = Q.fit_distance_rule(dist, sse, tri, budget=2.0, grid=16)
        lv = Q.distance_levels(dist, (fit["t1"], fit["t2"]))
        self.assertTrue((Q.predicted_sse(lv, sse) <= 2.0 + 1e-6).all())
        self.assertGreater(fit["removed_triangles"], 0.0)
        self.assertEqual(float(np.float32(fit["t1"])), fit["t1"])  # the thresholds are float32 values


class TestLevelRule(unittest.TestCase):
    def test_sure_and_unsure(self):
        lg = np.array([[[9.0, 0, 0, 0], [0, 0, 0, 9.0], [-9.0, 0.0, 0.2, -9.0], [0.0, -9.0, -9.0, 0.5]]], np.float32)
        self.assertEqual(Q.level_rule(lg, 0.5, 0.9)[0].tolist(), [0, 3, 2, 2])
        self.assertEqual(Q.level_rule(lg, 0.7, 0.9)[0].tolist(), [0, 3, 1, 0])   # unsure -> the finer level
        self.assertEqual(Q.level_rule(lg, 0.5, Q.NEVER_DROP)[0].tolist(), [0, 2, 2, 2])  # never drops

    def test_a_larger_tau_is_never_coarser(self):
        lg = np.random.default_rng(1).normal(size=(7, 40, 4)).astype(np.float32)
        previous = Q.level_rule(lg, 0.5, 0.9)
        for tau in (0.6, 0.8, 0.95, 0.99):
            now = Q.level_rule(lg, tau, 0.9)
            self.assertTrue((now <= previous).all())
            previous = now

    def test_matches_the_select_shader_text(self):
        src = (SHADERS / "select.comp").read_text(encoding="utf-8")
        for line in ("if (e3 >= tauDrop * s)", "else if (e2 + e3 >= tau * s)", "else if (e1 + e2 + e3 >= tau * s)",
                     "level = d > t2 ? 2u : (d > t1 ? 1u : 0u);"):
            self.assertIn(line, src)

    def test_bad_thresholds(self):
        with self.assertRaises(ValueError):
            Q.level_rule(np.zeros((1, 1, 4), np.float32), 0.0, 0.9)
        with self.assertRaises(ValueError):
            Q.level_rule(np.zeros((1, 1, 3), np.float32), 0.5, 0.9)


class TestCalibration(unittest.TestCase):
    def _case(self):
        rng = np.random.default_rng(5)
        v, g = 40, 30
        logits = rng.normal(size=(v, g, 4)).astype(np.float32)
        sse = np.stack([np.full((v, g), 1.0), np.full((v, g), 3.0), np.full((v, g), 500.0)], axis=2).astype(np.float32)
        cover = (rng.uniform(size=(v, g)) < 0.5).astype(np.uint32)
        sse[:, :, 2] *= cover > 0   # a hidden group costs nothing to drop
        return logits, sse, cover

    def test_targets_are_met_when_reachable(self):
        logits, sse, cover = self._case()
        fit = Q.calibrate(logits, sse, cover, budget=30.0, taus=[0.5, 0.7, 0.9, 0.99], tau_drops=[0.5, 0.9, 0.99],
                          floored_target=0.05, visible_drop_target=0.0)
        self.assertEqual(fit["visible_drop_share"], 0.0)
        lv = Q.level_rule(logits, fit["tau"], fit["tau_drop"])
        self.assertEqual(int(((lv == Q.DROPPED) & (cover > 0)).sum()), 0)
        self.assertEqual(fit["met_target"], fit["floored_share"] <= 0.05)
        self.assertEqual(len(fit["curve"]), 4)

    def test_never_drop_when_no_threshold_is_safe(self):
        logits, sse, cover = self._case()
        logits[:, :, 3] += 50.0   # the network wants to drop everything, visible or not
        fit = Q.calibrate(logits, sse, cover, budget=1e9, taus=[0.5, 0.9], tau_drops=[0.5, 0.9, 0.999],
                          floored_target=0.02, visible_drop_target=0.001)
        self.assertEqual(fit["tau_drop"], Q.NEVER_DROP)

    def test_smallest_tau_that_meets_the_target(self):
        logits, sse, cover = self._case()
        fit = Q.calibrate(logits, sse, cover, budget=1e9, taus=[0.9, 0.5, 0.7], tau_drops=[0.99],
                          floored_target=0.02, visible_drop_target=1.0)
        self.assertEqual(fit["tau"], 0.5)
        self.assertTrue(fit["met_target"])

    def test_unreachable_target_takes_the_finest_tau(self):
        logits, sse, cover = self._case()
        logits[:, :, 2] += 50.0   # every group at level 2 at any tau: 30 x 3 = 90 error per view
        fit = Q.calibrate(logits, sse, cover, budget=10.0, taus=[0.5, 0.9], tau_drops=[0.99], floored_target=0.02,
                          visible_drop_target=1.0)
        self.assertFalse(fit["met_target"])
        self.assertEqual(fit["tau"], 0.9)


class TestArmsAndReports(unittest.TestCase):
    def test_constant_rounds_to_the_finer_level(self):
        lab = np.array([[0, 2, 3], [1, 2, 3], [1, 3, 3]], np.uint8)
        self.assertEqual(Q.constant_levels(lab, 2).tolist(), [[0, 2, 3], [0, 2, 3]])

    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 7]), ["distance", "learned_seed1337", "learned_seed7", "constant"])

    def test_network_guard(self):
        dist = np.array([[0, 1, 2], [0, 1, 2]], np.uint8)
        self.assertTrue(Q.network_problems(dist, dist))                       # equal to the rule, the same on every view
        self.assertTrue(Q.network_problems(np.zeros((2, 3), np.uint8), dist))  # one level everywhere
        self.assertEqual(Q.network_problems(np.array([[0, 3, 1], [2, 0, 3]], np.uint8), dist), [])

    def test_holes_are_counted(self):
        vis = np.array([[1, 1, 0, 0], [1, 0, 0, 0]], bool)
        lv = np.array([[3, 0, 3, 3], [0, 3, 3, 3]], np.uint8)
        h = Q.hole_shares(vis, lv)
        self.assertAlmostEqual(h["pooled"], 1 / 3)
        self.assertAlmostEqual(h["worst_view"], 0.5)

    def test_floor_takes_the_full_time(self):
        rows = [{"view": 1, "arm": "full", "median_ns": 100.0, "psnr_db": 999.0},
                {"view": 1, "arm": "net", "median_ns": 40.0, "psnr_db": 39.9},
                {"view": 2, "arm": "full", "median_ns": 100.0, "psnr_db": 999.0},
                {"view": 2, "arm": "net", "median_ns": 40.0, "psnr_db": 40.0}]
        out, count = Q.psnr_floor_rows(rows, ["net"], "full")
        self.assertEqual(count, 1)
        self.assertEqual([r["median_ns"] for r in out if r["arm"] == "net"], [100.0, 40.0])

    def test_best_case_findings(self):
        self.assertEqual(Q.best_case_findings({"T": 0.7}, {"T": 0.01}, 0.1), [])
        self.assertEqual(len(Q.best_case_findings({"T": 1.02}, {"T": 0.01}, 0.1)), 1)
        self.assertEqual(len(Q.best_case_findings({"T": 0.7}, {"T": 0.3}, 0.1)), 1)
        self.assertEqual(len(Q.best_case_findings({"A": float("nan"), "B": 1.0}, {"A": 0.0, "B": 0.5}, 0.1)), 3)

    def test_unearned_percentiles_mismatch(self):
        self.assertTrue(Q.unearned(1.0))
        self.assertFalse(Q.unearned(0.99))
        p = Q.percentiles(list(range(1, 101)))
        self.assertAlmostEqual(p["p50"], 50.5)
        self.assertGreater(p["p99"], p["p95"])
        self.assertEqual(Q.percentiles([0.0, float("nan")])["count"], 0)
        self.assertAlmostEqual(Q.mismatch_share(np.array([[0, 1], [2, 3]]), np.array([[0, 1], [2, 0]])), 0.25)


class TestExtraPoses(unittest.TestCase):
    def _rig(self):
        dirs = Q.extra_directions(60)
        cap = np.flatnonzero(dirs[:, 2] > 0.6)             # the held-out cap: the directions around +z
        train = np.flatnonzero(dirs[:, 2] <= 0.6)
        pos = np.concatenate([dirs * 2.0, dirs * 5.0]) + np.array([1.0, 2.0, 3.0])
        return pos, np.concatenate([train, train + 60]), np.concatenate([cap, cap + 60]), dirs

    def test_lattice_is_unit_and_deterministic(self):
        d = Q.extra_directions(100, phase=0.3)
        np.testing.assert_allclose(np.linalg.norm(d, axis=1), 1.0, atol=1e-12)
        np.testing.assert_array_equal(d, Q.extra_directions(100, phase=0.3))

    def test_no_extra_pose_near_a_cap_direction(self):
        pos, train, cap, dirs = self._rig()
        rig = np.array([1.0, 2.0, 3.0])
        out = Q.extra_poses(pos, rig, train, cap, per_shell=400, guard_deg=10.0)
        self.assertEqual(len(out["shells"]), 2)
        self.assertGreater(out["positions"].shape[0], 100)
        unit = (out["positions"] - rig) / np.linalg.norm(out["positions"] - rig, axis=1)[:, None]
        cap_dirs = dirs[cap[:cap.size // 2]]
        angles = np.degrees(np.arccos(np.clip(unit @ cap_dirs.T, -1.0, 1.0)))
        self.assertGreaterEqual(float(angles.min()), 10.0 - 1e-6)
        self.assertGreaterEqual(out["min_cap_angle_deg"], 10.0 - 1e-6)
        np.testing.assert_allclose(np.linalg.norm(out["positions"] - rig, axis=1), out["radius"], rtol=1e-9)
        self.assertLess(out["kept_share"], 1.0)

    def test_rows_must_be_disjoint(self):
        pos, train, cap, _ = self._rig()
        with self.assertRaises(ValueError):
            Q.extra_poses(pos, [1.0, 2.0, 3.0], train, train[:3], per_shell=10, guard_deg=5.0)

    def test_poses_csv(self):
        text = Q.poses_csv_text([[1.0, 2.0, 5.0]], [1.0, 2.0, 3.0], 45.0, "test")
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("# "))
        self.assertEqual(lines[1], "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius")
        values = [float(x) for x in lines[2].split(",")]
        self.assertEqual(len(values), 14)
        self.assertEqual(values[:11], [0.0, 1.0, 2.0, 5.0, 1.0, 2.0, 3.0, 0.0, 1.0, 0.0, 45.0])
        self.assertAlmostEqual(values[13], 2.0)

    def test_split_is_disjoint_and_seeded(self):
        fit, held, cal = Q.split_poses(200, 7, 0.1, 0.15)
        self.assertEqual((held.size, cal.size, fit.size), (20, 30, 150))
        self.assertEqual(len(set(fit) | set(held) | set(cal)), 200)
        again = Q.split_poses(200, 7, 0.1, 0.15)
        np.testing.assert_array_equal(cal, again[2])
        self.assertFalse(np.array_equal(cal, Q.split_poses(200, 8, 0.1, 0.15)[2]))
        with self.assertRaises(ValueError):
            Q.split_poses(3, 1, 0.5, 0.5)


class TestWeightsAndNetwork(unittest.TestCase):
    def _layers(self):
        rng = np.random.default_rng(2)
        return [(rng.normal(size=(8, 5)).astype(np.float32), rng.normal(size=8).astype(np.float32)),
                (rng.normal(size=(12, 8)).astype(np.float32), rng.normal(size=12).astype(np.float32))]

    def test_weight_file_round_trip(self):
        layers = self._layers()
        data = Q.pack_weights(layers)
        self.assertEqual(len(data), 4 + 16 + 4 * (40 + 8 + 96 + 12))
        back = Q.unpack_weights(data)
        for (w, b), (w2, b2) in zip(layers, back):
            np.testing.assert_array_equal(w, w2)
            np.testing.assert_array_equal(b, b2)
        with self.assertRaises(ValueError):
            Q.unpack_weights(data[:-4])

    def test_weight_file_checks_the_chain(self):
        layers = self._layers()
        with self.assertRaises(ValueError):
            Q.pack_weights([layers[1], layers[0]])
        with self.assertRaises(ValueError):
            Q.pack_weights(layers[:1])
        bad = [layers[0], (np.zeros((10, 8), np.float32), np.zeros(10, np.float32))]  # 10 is not 4 x groups
        with self.assertRaises(ValueError):
            Q.pack_weights(bad)

    def test_numpy_forward(self):
        layers = self._layers()
        x = np.array([[0.6, 0.0, 0.8, 0.0, 1.0]], np.float32)
        h = np.maximum(x @ layers[0][0].T + layers[0][1], 0.0)
        want = (h @ layers[1][0].T + layers[1][1]).reshape(1, 3, 4)
        np.testing.assert_allclose(Q.predict_logits_cpu(layers, x), want, rtol=1e-6)

    def test_training_learns_and_the_device_path_matches_numpy(self):
        try:
            import torch  # noqa: F401
        except ImportError:
            self.skipTest("torch is not installed")
        rng = np.random.default_rng(11)
        cams = rng.normal(size=(120, 3)) * 3.0
        feats = Q.camera_features(cams, [0.0, 0.0, 0.0], 1.0)
        # Six groups: the level is set by the side of the camera (a learnable rule), group g looks along axis g % 3.
        levels = np.stack([np.where(feats[:, g % 3] > 0, 0, 3 if g % 2 else 2) for g in range(6)], axis=1).astype(np.uint8)
        fit, held, cal = Q.split_poses(120, 3, 0.1, 0.15)
        cfg = {"hidden": [32, 32], "learning_rate": 0.01, "max_steps": 200, "patience": 100, "eval_every": 10}
        res = Q.train_level_net(feats, levels, fit, held, seed=3, cfg=cfg)
        self.assertLess(res["val_loss"], res["first_loss"])
        self.assertIn(res["device"], ("cuda", "cpu"))
        self.assertEqual(res["network_rows"], fit.size * res["steps_run"])
        self.assertEqual([w.shape for w, _ in res["layers"]], [(32, 5), (32, 32), (24, 32)])
        pred = Q.predict_logits(res["layers"], feats[cal], batch=7)
        cpu = Q.predict_logits_cpu(res["layers"], feats[cal])
        np.testing.assert_allclose(pred["logits"], cpu, rtol=1e-3, atol=1e-3)
        got = Q.level_rule(pred["logits"], 0.5, 0.5)
        self.assertGreater(float((got == levels[cal]).mean()), 0.8)
        self.assertLessEqual(Q.mismatch_share(got, Q.level_rule(cpu, 0.5, 0.5)), 0.02)
        self.assertEqual(Q.unpack_weights(Q.pack_weights(res["layers"]))[2][0].shape, (24, 32))


class TestEstimate(unittest.TestCase):
    def test_network_rows(self):
        rows = Q.network_rows(fit_poses=100, steps=10, calib_poses=20, cap_views=5, meshes=2, seeds=3, draws=4, rounds=6)
        self.assertEqual(rows, {"train": 6000, "calibrate": 150, "draw": 5 * 4 * 6 * 2 * 6})

    def test_scale_seconds(self):
        self.assertAlmostEqual(Q.scale_seconds(10.0, 100.0, 250.0), 25.0)
        self.assertTrue(np.isnan(Q.scale_seconds(10.0, 0.0, 250.0)))

class TestConfigAndFlow(unittest.TestCase):
    def test_config(self):
        self.assertEqual(CFG["psnr_min_db"], 40.0)
        self.assertEqual(CFG["level_kept"], list(Q.LEVEL_KEPT))
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["draws"], 512)
        self.assertTrue(CFG["tool"].startswith("build-variants/x154/"))
        self.assertGreaterEqual(min(CFG["taus"]), 0.5)   # never coarser than the median level
        self.assertLessEqual(CFG["floored_share_target"], 0.05)
        self.assertEqual(CFG["renderer_required"], "RTX 3080")
        for rel in CFG["pins"]:
            self.assertTrue((REPO / rel).is_file(), rel)

    def test_stage_list(self):
        src = RUN_FLOW.read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = [n.value.args[0].value for n in ast.walk(tree)
                 if isinstance(n, ast.Return) and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", "") == "Stage"]
        want = ["source", "tool", "poses", "estimate", "labels", "best_case", "train", "calibrate", "draw", "score", "summary"]
        self.assertEqual(sorted(names), sorted(want))
        order = src[src.index("STAGES = ["):]
        positions = [order.index(f"{n}_stage()") for n in want]
        self.assertEqual(positions, sorted(positions))  # the best case is measured before anything is trained

    def test_flow_decides_through_the_gate_spec_only(self):
        src = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("ctx.decide_gate(", src)
        self.assertNotIn("ctx.decide(", src)
        self.assertIn("prediction_provenance", src)

    def test_no_onnx_and_no_cpu_inference_in_the_timed_path(self):
        for path in (RUN_FLOW, CORE):
            self.assertNotIn("onnxruntime", path.read_text(encoding="utf-8").replace("No ONNX Runtime", ""))
        tool = (IDEA / "cpp" / "src" / "nosp_x154_part_lod_gpu.cpp").read_text(encoding="utf-8")
        self.assertNotIn("Ort::", tool)
        self.assertIn("glMultiDrawArraysIndirect", tool)

    def test_random_draws_only_in_split_and_train(self):
        for path in (CORE, RUN_FLOW):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call):
                        text = ast.unparse(node.func)
                        if text.startswith(("np.random.", "numpy.random.", "random.", "torch.rand")):
                            self.assertTrue("train" in fn.name or "split" in fn.name, f"{path.name}: {fn.name}: {text}")


class TestTool(unittest.TestCase):
    def test_self_check(self):
        if not TOOL.is_file():
            self.skipTest(f"{CFG['tool']} is not built")
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("self-check ok", proc.stderr)

    def test_shaders_are_the_four_the_tool_embeds(self):
        self.assertEqual(sorted(p.name for p in SHADERS.iterdir()), ["draw.frag", "draw.vert", "hidden.comp", "select.comp"])
        cmake = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
        for name in ("hidden.comp", "select.comp", "draw.vert", "draw.frag"):
            self.assertIn(name, cmake)


class CpuNetworkRuleTest(unittest.TestCase):
    """Owner rule 2026-11-18: the flow's guard refuses CPU network work. Called directly with device records; no stage runs."""

    def test_flow_refuses_cpu_network_work(self):
        import cpu_network_rule as CR  # the flow imports the same module
        from pipeline import Incomplete  # type: ignore
        with self.assertRaisesRegex(Incomplete, "not allowed"):
            CR.cpu_network_guard({"device": "cpu", "cpu_fallback": True}, "train")
        with self.assertRaises(Incomplete):
            CR.cpu_network_guard({"device": "cuda", "cpu_fallback": True}, "train")
        self.assertEqual(CR.cpu_network_guard({"device": "cuda", "cpu_fallback": False}, "train")["device"], "cuda")

    def test_flow_start_refuses_the_cpu_switch(self):
        import cpu_network_rule as CR
        with self.assertRaises(SystemExit):
            CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": ""})
        CR.refuse_cpu_training_env({})



if __name__ == "__main__":
    unittest.main()


class TestQuickMode(unittest.TestCase):
    """Quick mode times ONE real tier mesh (quick_mesh) with the full run's draws per timed query; the full estimate is
    scaled from a completed quick run only, and the best-case and decision-time headlines are printed."""

    @classmethod
    def setUpClass(cls):
        cls.text = RUN_FLOW.read_text(encoding="utf-8")

    def test_quick_mesh_and_one_source_run(self):
        self.assertEqual(CFG["quick_mesh"], "T100k_1")
        self.assertIn('quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1', self.text)
        self.assertEqual(list(CFG["source_runs"]), ["full"])
        self.assertIn('run = CFG["source_runs"]["full"]', self.text)
        self.assertEqual(sum(1 for rel in CFG["source_runs"]["full"]["group_pins"] if "/T100k_1/" in rel), 1)

    def test_quick_mesh_inputs_exist(self):
        for rel in CFG["source_runs"]["full"]["group_pins"]:
            if "/T100k_1/" in rel:
                self.assertTrue((REPO / rel).is_file(), rel)

    def test_draws_are_the_full_runs(self):
        self.assertNotIn("quick_draws", CFG)
        self.assertIn('str(int(CFG["draws"]))', self.text)

    def test_quick_steps_and_minimum(self):
        self.assertGreaterEqual(CFG["quick_max_steps"], 1000)
        self.assertLessEqual(CFG["min_steps"], CFG["quick_max_steps"])
        self.assertIn("training_problems", self.text)

    def test_quick_basis_and_refusal(self):
        names = ["labels", "best_case", "train", "calibrate", "draw"]
        stages = {n: {"seconds": 2.0} for n in names}
        stages["estimate"] = {"outputs": {"estimate_work": {n: {"work": 10.0, "network_rows": 1.0} for n in names}}}
        stages["train"]["outputs"] = {"train_network_rows": 77}
        work, seconds = Q.quick_basis(stages, names)
        self.assertEqual(work["train"]["work"], 77.0)
        self.assertEqual(seconds["draw"], 2.0)
        del stages["draw"]
        with self.assertRaises(ValueError):
            Q.quick_basis(stages, names)
        with self.assertRaises(ValueError):
            Q.quick_basis({}, names)

    def test_no_quick_run_means_no_number(self):
        self.assertIn("NO COMPLETED QUICK RUN", Q.NO_QUICK_RUN)
        self.assertIn("raise Incomplete(Q.NO_QUICK_RUN)", self.text)
        self.assertNotIn("reference_124", self.text)

    def test_training_refuses_a_network_at_its_initial_weights(self):
        self.assertEqual(len(Q.training_problems([{"seed": 1, "best_step": 0, "steps_run": 500}], 300)), 1)
        self.assertEqual(len(Q.training_problems([{"seed": 1, "best_step": 5, "steps_run": 120}], 300)), 1)
        self.assertEqual(Q.training_problems([{"seed": 1, "best_step": 40, "steps_run": 400}], 300), [])

    def test_planning_rows_say_they_are_planned(self):
        names = ["labels", "best_case", "train", "calibrate", "draw"]
        work = {n: {"work": 1.0, "network_rows": 2.0} for n in names}
        rows = Q.planning_rows(work, {n: 3.0 for n in names}, {"train": "GPU"})
        self.assertEqual([r["seconds"] for r in rows], [3.0] * 5)
        self.assertIn("planned", rows[0]["basis"])

    def test_headlines_are_printed_for_the_quick_run(self):
        self.assertIn('print(f"  HEADLINE {tier}: best-case views under the 40 dB floor', self.text)
        self.assertIn('print(f"  HEADLINE {unit}: decision p50 network', self.text)
