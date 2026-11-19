"""
Idea 127 (onion inference hysteresis): pure unit tests of the core (the gate and its spec, the orbit paths, the 16-bin yaw map,
the look-at quaternion, the chunked pair table, the envelope fit on training pairs, the replay, fidelity and streaks, the guard
with constant answers, the fixed-interval K, the joint path bootstrap, the pooled A/A control, the gate row and the unearned
rule, the CSV contract), the pure parts of the reference module (no host import, no ONNX), and text checks of the flow, the
config, the C++ tool and its build script, the ONNX export, the launcher and the rule-9 lint. No GPU, no built tool, no torch,
no network, no training. Run with PYTHONDONTWRITEBYTECODE=1 and -p no:cacheprovider.
Plan: .ignore/implementation/plan_onion_inference_hysteresis.md.
"""
from __future__ import annotations

import ast
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
PLAN = REPO / ".ignore" / "implementation" / "plan_onion_inference_hysteresis.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import onion_hysteresis_core as Q  # noqa: E402
import onion_reference as R  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_files  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "hysteresis.json").read_text(encoding="utf-8"))
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "onion_hysteresis_core.py"
REFERENCE = IDEA / "scripts" / "onion_reference.py"
EXPORT = IDEA / "scripts" / "onion_export_106.py"
MAIN_CPP = IDEA / "cpp" / "src" / "main.cpp"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _rows(paths: int, frames: int, *, period: int = 1, check: float = 2.0, infer: float = 10.0, mesh: str = "m0",
          seed: str = "1337", arms=("every_frame", "every_frame_b", "hysteresis", "hysteresis_iso", "fixed_interval",
                                   "drift_budget")) -> list:
    """Timing rows as the CSV holds them (strings). Each arm recomputes every `period` frames; every_* arms every frame."""
    rows = []
    for arm in arms:
        per = 1 if arm.startswith("every") else period
        for p in range(paths):
            for t in range(frames):
                rec = 1 if t % per == 0 else 0
                rows.append({"network": "node_100", "mesh": mesh, "seed": seed, "speed": "middle", "path": str(p),
                             "frame": str(t), "arm": arm, "recompute": str(rec), "anchor": str(t - t % per),
                             "check_ns": "0.0" if arm.startswith("every") else str(check), "infer_ns": str(infer),
                             "frame_ok": "1", "mismatch": "0"})
    return rows


def _quat_rotate(q, v):
    w, x, y, z = q
    u = np.array([x, y, z])
    return v + 2.0 * w * np.cross(u, v) + 2.0 * np.cross(u, np.cross(u, v))


class TestGate(unittest.TestCase):
    def test_gate_is_in_the_plan_verbatim(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        self.assertIn(Q.GATE_TEXT, PLAN.read_text(encoding="utf-8"))

    def test_gate_is_marked_proposed(self):
        self.assertTrue(Q.GATE.startswith("PROPOSED [ambigious] [need revision]"))

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_thresholds_are_the_plan_numbers(self):
        got = [(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria]
        self.assertEqual(got, [("time_ratio_median", "<", 0.5), ("time_ci_upper", "<", 0.5), ("fidelity_frac", ">=", 0.97)])
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "network")

    def test_constants_match_the_config(self):
        self.assertEqual(Q.BOOT_RESAMPLES, CFG["bootstrap"]["resamples"])
        self.assertEqual(Q.BOOT_SEED, CFG["bootstrap"]["seed"])
        self.assertAlmostEqual(Q.BOOT_CI, CFG["bootstrap"]["ci"])
        self.assertEqual(Q.BINS, CFG["envelope"]["bins"])
        self.assertAlmostEqual(Q.ENVELOPE_EPS, CFG["envelope"]["eps"])
        self.assertAlmostEqual(Q.FIDELITY_MIN, CFG["fidelity"]["min_frame_share"])
        self.assertAlmostEqual(Q.AA_HALF_WIDTH_MAX, CFG["aa"]["half_width_max"])
        self.assertAlmostEqual(Q.AA_RATIO_TOL, CFG["aa"]["ratio_tol"])
        self.assertAlmostEqual(Q.SKIP_MIN, CFG["guard"]["skip_min"])
        self.assertAlmostEqual(Q.SKIP_MAX, CFG["guard"]["skip_max"])
        self.assertEqual(tuple(Q.NETWORKS), ("classifier_56", "node_100", "tiles_106"))

    def test_gate_names_only_the_three_networks(self):
        self.assertEqual(Q.GATE_SPEC.quantifier_phrase, "for each of the three networks")


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_or_sha256(self):
        values = list(CFG["pins"].values()) + [CFG["tool_sha256"]] + [r["state_sha256"] for r in CFG["source_runs"].values()]
        for v in values:
            self.assertTrue(v == "" or HEX64.match(v), f"pin {v!r} is neither empty nor a 64-char hex digest")

    def test_seeds_and_meshes_per_network(self):
        n = CFG["networks"]
        self.assertEqual(n["classifier_56"]["meshes"], ["bunny"])
        self.assertEqual(n["classifier_56"]["seeds"], [1337, 7, 42])
        for net in ("node_100", "tiles_106"):
            self.assertEqual(n[net]["meshes"], "idea96")
            self.assertEqual(n[net]["expected_meshes"], 9)
            self.assertEqual(n[net]["seeds"], [1337, 2024, 7])

    def test_dimensions_and_decodes(self):
        n = CFG["networks"]
        self.assertEqual((n["classifier_56"]["input_dim"], n["classifier_56"]["output_dim"]), (10, 153))
        self.assertEqual(n["classifier_56"]["decode"], "argmax")
        self.assertEqual((n["node_100"]["input_dim"], n["node_100"]["decode"]), (5, "threshold"))
        self.assertEqual((n["tiles_106"]["input_dim"], n["tiles_106"]["rows"], n["tiles_106"]["lights"]), (7, 256, 128))
        self.assertEqual(n["tiles_106"]["rows"] * n["tiles_106"]["lights"], 32768)

    def test_drift_and_timing_settings(self):
        self.assertIsInstance(CFG["drift"]["k_frames"], int)
        self.assertGreaterEqual(CFG["drift"]["k_frames"], 1)
        for key in ("warmup", "repeats", "inner", "order_seed"):
            self.assertIn(key, CFG["timing"])

    def test_quick_settings(self):
        self.assertEqual(CFG["quick"]["networks"], ["node_100"])
        self.assertEqual(CFG["quick"]["seeds"]["node_100"], [1337])
        self.assertEqual(CFG["quick"]["mesh_count"], 2)

    def test_train_and_held_seeds_do_not_collide(self):
        held = set(CFG["networks"]["node_100"]["seeds"])
        train = {s + CFG["paths"]["train_seed_offset"] for s in held}
        self.assertFalse(held & train)

    def test_gate_speed_is_one_of_the_speeds(self):
        self.assertIn(CFG["paths"]["gate_speed"], CFG["paths"]["speeds"])

    def test_host_source_files_exist(self):
        for rel in ("tools/training/dataset_preprocessor.py",
                    "playground/100_occlusion_node_pruning/scripts/node_core.py",
                    "playground/106_tiled_light_lists/scripts/tiled_light_lists_core.py",
                    "playground/106_tiled_light_lists/configs/tiled_light_lists.json",
                    "playground/56_classifier_vs_sah/configs/classifier.json"):
            self.assertTrue((REPO / rel).is_file(), f"{rel} not found")


class TestGeometry(unittest.TestCase):
    def test_direction_bin_covers_sixteen_yaw_sectors(self):
        angles = np.linspace(0.0, 2.0 * np.pi, 400, endpoint=False)
        dirs = np.stack([np.cos(angles), np.zeros_like(angles), np.sin(angles)], axis=-1)
        bins = Q.direction_bin(dirs)
        self.assertEqual(set(bins.tolist()), set(range(Q.BINS)))

    def test_opposite_directions_are_in_different_bins(self):
        self.assertNotEqual(int(Q.direction_bin(np.array([1.0, 0, 0]))), int(Q.direction_bin(np.array([-1.0, 0, 0]))))

    def test_look_at_quaternion_maps_the_forward_axis_to_the_direction(self):
        for d in ([1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.3, 0.2, -0.9], [0.0, 1.0, 0.0]):
            d = np.asarray(d, float) / np.linalg.norm(d)
            q = Q.look_at_quaternion(d)
            self.assertAlmostEqual(float(np.linalg.norm(q)), 1.0, places=9)
            np.testing.assert_allclose(_quat_rotate(q, np.array([0.0, 0.0, 1.0])), d, atol=1e-9)

    def test_split_paths_shape_unit_views_and_determinism(self):
        p1 = Q.split_hysteresis_paths([0, 0, 0], 2.0, 7, 3, 40, 0.03, 0.02)
        p2 = Q.split_hysteresis_paths([0, 0, 0], 2.0, 7, 3, 40, 0.03, 0.02)
        p3 = Q.split_hysteresis_paths([0, 0, 0], 2.0, 8, 3, 40, 0.03, 0.02)
        self.assertEqual(p1.shape, (3, 40, 6))
        np.testing.assert_allclose(np.linalg.norm(p1[..., 3:], axis=-1), 1.0, atol=1e-9)
        np.testing.assert_array_equal(p1, p2)
        self.assertFalse(np.array_equal(p1, p3))

    def test_split_paths_orbit_the_rig_at_the_radius(self):
        p = Q.split_hysteresis_paths([1.0, 0.0, -1.0], 3.0, 1, 1, 30, 0.05, 0.0, height_share=0.0)
        np.testing.assert_allclose(np.linalg.norm(p[0, :, :3] - np.array([1.0, 0.0, -1.0]), axis=-1), 3.0, atol=1e-9)

    def test_split_paths_reject_empty_requests(self):
        with self.assertRaises(ValueError):
            Q.split_hysteresis_paths([0, 0, 0], 1.0, 1, 0, 10, 0.01, 0.0)

    def test_bootstrap_indices_shape_range_and_seed(self):
        idx = Q.split_bootstrap_indices(8, 100, 20261109)
        self.assertEqual(idx.shape, (100, 8))
        self.assertTrue(np.all((idx >= 0) & (idx < 8)))
        np.testing.assert_array_equal(idx, Q.split_bootstrap_indices(8, 100, 20261109))


class TestEnvelope(unittest.TestCase):
    def _paths(self, n=2, frames=60):
        return Q.split_hysteresis_paths([0.0, 0.0, 0.0], 2.0, 3, n, frames, 0.03, 0.01)

    def test_pair_table_counts_every_later_frame(self):
        pairs = Q.pair_table(self._paths(n=2, frames=10), np.zeros((2, 10, 1), np.int64), 0.0)
        self.assertEqual(pairs["dist"].size, 2 * 10 * 9 // 2)
        self.assertFalse(pairs["bad"].any())

    def test_chunked_pair_table_equals_the_unchunked_one(self):
        poses = self._paths(n=2, frames=12)
        answers = np.random.default_rng(5).integers(0, 3, size=(2, 12, 6))
        a = Q.pair_table(poses, answers, 0.2)
        b = Q.pair_table(poses, answers, 0.2, chunk=7)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])

    def test_wide_answers_do_not_build_a_pair_matrix(self):
        poses = self._paths(n=1, frames=6)
        answers = np.zeros((1, 6, 32768), np.uint8)
        answers[0, 3:, :10] = 1
        pairs = Q.pair_table(poses, answers, 0.0)
        self.assertTrue(pairs["bad"].any())
        self.assertTrue(np.all(pairs["mismatch"][pairs["bad"]] > 0.0))

    def test_pair_table_rejects_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.pair_table(self._paths(n=1, frames=5), np.zeros((1, 4, 1), np.int64), 0.0)

    def test_envelope_reuses_where_answers_are_stable(self):
        poses = self._paths(n=4, frames=80)
        answers = (poses[..., 0] > 0.5).astype(np.int64)[..., None]
        env = Q.calibrate_envelope(Q.pair_table(poses, answers, 0.0), min_pairs=20, n_r=12, n_beta=6)
        self.assertTrue(np.any(env.r > 0.0))
        self.assertTrue(np.all(env.n_pairs[env.r > 0] >= 20))

    def test_envelope_never_reuses_when_every_pair_is_bad(self):
        poses = self._paths(n=2, frames=30)
        answers = np.arange(2 * 30, dtype=np.int64).reshape(2, 30, 1)
        env = Q.calibrate_envelope(Q.pair_table(poses, answers, 0.0), min_pairs=5)
        self.assertTrue(np.all(env.r == 0.0) and np.all(env.beta == 0.0))

    def test_isotropic_fit_holds_one_value_in_every_bin(self):
        poses = self._paths(n=3, frames=50)
        answers = (poses[..., 0] > 0.0).astype(np.int64)[..., None]
        env = Q.calibrate_envelope(Q.pair_table(poses, answers, 0.0), min_pairs=20, n_r=10, n_beta=5, isotropic=True)
        self.assertTrue(env.isotropic and np.all(env.r == env.r[0]) and np.all(env.beta == env.beta[0]))

    def test_envelope_text_is_the_tool_format(self):
        env = Q.Envelope(r=np.full(Q.BINS, 0.5), beta=np.full(Q.BINS, 0.25), n_pairs=np.ones(Q.BINS, int))
        lines = env.to_text().strip().splitlines()
        self.assertEqual(lines[0], f"bins {Q.BINS}")
        self.assertEqual(len(lines), Q.BINS + 1)
        self.assertEqual([float(x) for x in lines[1].split()], [0.5, 0.25, 0.25, float(np.cos(0.25))])

    def test_reuses_is_true_for_the_anchor_itself(self):
        env = Q.Envelope(r=np.full(Q.BINS, 0.5), beta=np.full(Q.BINS, 0.3), n_pairs=np.ones(Q.BINS, int))
        pose = np.array([0.0, 0.0, 0.0, 1.0, 0.0, 0.0])
        self.assertTrue(Q.reuses(env, pose, pose))
        far = pose.copy()
        far[0] = 2.0
        self.assertFalse(Q.reuses(env, pose, far))
        self.assertFalse(Q.reuses(env, pose, np.array([0.0, 0.0, 0.0, 0.0, 0.0, 1.0])))


class TestReplay(unittest.TestCase):
    def test_fixed_interval_recomputes_every_k(self):
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 13, 0.02, 0.0)[0]
        rec, anchor = Q.replay(poses, fixed_k=4)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0, 4, 8, 12])
        self.assertEqual(anchor.tolist(), [0, 0, 0, 0, 4, 4, 4, 4, 8, 8, 8, 8, 12])

    def test_no_reuse_envelope_recomputes_every_frame(self):
        env = Q.Envelope(r=np.zeros(Q.BINS), beta=np.zeros(Q.BINS), n_pairs=np.zeros(Q.BINS, int))
        rec, _ = Q.replay(Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 20, 0.02, 0.0)[0], env)
        self.assertTrue(rec.all())

    def test_wide_envelope_recomputes_only_the_first_frame(self):
        env = Q.Envelope(r=np.full(Q.BINS, 1e9), beta=np.full(Q.BINS, np.pi), n_pairs=np.ones(Q.BINS, int))
        rec, anchor = Q.replay(Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 20, 0.02, 0.0)[0], env)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0])
        self.assertAlmostEqual(Q.skip_rate(rec), 19 / 20)

    def test_drift_budget_forces_a_recompute(self):
        env = Q.Envelope(r=np.full(Q.BINS, 1e9), beta=np.full(Q.BINS, np.pi), n_pairs=np.ones(Q.BINS, int))
        rec, _ = Q.replay(Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 10, 0.02, 0.0)[0], env, drift_k=4)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0, 4, 8])

    def test_replay_needs_an_envelope_or_an_interval(self):
        with self.assertRaises(ValueError):
            Q.replay(np.zeros((3, 6)) + np.array([0, 0, 0, 1, 0, 0]))

    def test_fixed_k_matches_the_skip_rate_and_handles_full_reuse(self):
        self.assertEqual(Q.fixed_k_for(0.75), 4)
        self.assertEqual(Q.fixed_k_from_skip(1.0, 240), 240)
        with self.assertRaises(ValueError):
            Q.fixed_k_for(1.0)

    def test_fidelity_is_against_the_anchor_answer(self):
        answers = np.array([[0], [0], [1], [1]], dtype=np.uint8)
        ok, mism = Q.frame_fidelity(answers, np.array([0, 0, 0, 3]), 0.0)
        self.assertEqual(ok.tolist(), [True, True, False, True])
        np.testing.assert_allclose(mism, [0, 0, 1, 0])

    def test_longest_run_and_skip_rate(self):
        self.assertEqual(Q.longest_run(np.array([1, 1, 0, 1, 1, 1, 0], bool)), 3)
        self.assertAlmostEqual(Q.skip_rate(np.array([1, 0, 0, 0], bool)), 0.75)

    def test_guard_decision_cases(self):
        self.assertEqual(Q.guard_decision([0.5, 0.6], False), "OK")
        self.assertEqual(Q.guard_decision([0.0, 0.01], False), "DEGENERATE_NEVER_REUSES")
        self.assertEqual(Q.guard_decision([1.0, 1.0], False), "DEGENERATE_ALWAYS_REUSES")
        self.assertEqual(Q.guard_decision([1.0, 1.0], True), Q.GUARD_CONSTANT)
        self.assertEqual(Q.guard_decision([0.0, 0.0], True), Q.GUARD_CONSTANT)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class TestFastCheck(unittest.TestCase):
    """2026-11-16 (owner request): the O(1) per-frame check on the anchor's cached constants equals the original rule."""

    def _env(self, seed):
        rng = np.random.default_rng(seed)
        return Q.Envelope(r=rng.uniform(0.0, 1.0, Q.BINS), beta=rng.uniform(0.0, 0.6, Q.BINS),
                          n_pairs=np.ones(Q.BINS, int))

    def test_fast_test_equals_the_reference_on_random_pairs(self):
        env = self._env(1)
        rng = np.random.default_rng(2)
        r2, cosb = env.constants()
        agree, reused = 0, 0
        n = 5000
        for _ in range(n):
            a = np.concatenate([rng.uniform(-3, 3, 3), _unit(rng.normal(size=3))])
            pose = np.concatenate([a[:3] + rng.uniform(-0.6, 0.6, 3), _unit(a[3:] + rng.uniform(-0.4, 0.4, 3))])
            fast = Q.reuses_fast(Q.anchor_constants(env, a, r2, cosb), pose)
            agree += int(fast == Q.reuses(env, a, pose))
            reused += int(fast)
        self.assertEqual(agree, n)
        self.assertGreater(reused, n // 100)
        self.assertLess(reused, n - n // 100)

    def test_fast_replay_equals_the_reference_replay_on_paths(self):
        env = self._env(3)
        paths = Q.split_hysteresis_paths([0, 0, 0], 2.0, 5, 4, 120, 0.03, 0.02)
        for drift in (None, 7):
            for p in paths:
                rec, anc = Q.replay(p, env, drift_k=drift)
                rec_ref, anc_ref = Q.replay_reference(p, env, drift_k=drift)
                np.testing.assert_array_equal(rec, rec_ref)
                np.testing.assert_array_equal(anc, anc_ref)

    def test_reasons_name_every_recompute(self):
        env = Q.Envelope(r=np.full(Q.BINS, 1e9), beta=np.full(Q.BINS, np.pi), n_pairs=np.ones(Q.BINS, int))
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 10, 0.02, 0.0)[0]
        rec, _, why = Q.replay_reasons(poses, env, drift_k=4)
        self.assertEqual(why.tolist(), [Q.REASON_FIRST, 0, 0, 0, Q.REASON_DRIFT, 0, 0, 0, Q.REASON_DRIFT, 0])
        self.assertTrue(np.array_equal(rec, why != Q.REASON_REUSE))
        _, _, why_f = Q.replay_reasons(poses, fixed_k=3)
        self.assertEqual(np.flatnonzero(why_f == Q.REASON_FIXED).tolist(), [3, 6, 9])
        never = Q.Envelope(r=np.zeros(Q.BINS), beta=np.zeros(Q.BINS), n_pairs=np.zeros(Q.BINS, int))
        _, _, why_n = Q.replay_reasons(poses, never)
        self.assertTrue(np.all(why_n[1:] == Q.REASON_MISS))
        shares = Q.reason_shares(why)
        self.assertAlmostEqual(shares["reuse"], 0.7)
        self.assertAlmostEqual(shares["drift_budget"], 0.2)
        self.assertAlmostEqual(shares["first_frame"], 0.1)

    def test_cost_breakdown_counts_lookup_miss_inference_and_walk(self):
        rows = []
        for f in range(10):
            rows.append({"arm": "every_frame", "check_ns": "0", "infer_ns": "1000", "walk_ns": "100", "feat_ns": "10",
                         "recompute": "1"})
            miss = f < 2
            rows.append({"arm": "hysteresis", "check_ns": "5", "infer_ns": "1000" if miss else "0",
                         "walk_ns": "100" if miss else "0", "feat_ns": "10" if miss else "0", "recompute": str(int(miss))})
        c = Q.cost_breakdown(rows, "hysteresis")
        self.assertAlmostEqual(c["lookup_ns_per_frame"], 5.0)
        self.assertAlmostEqual(c["miss_inference_ns_per_frame"], 200.0)
        self.assertAlmostEqual(c["miss_walk_ns_per_frame"], 20.0)
        self.assertAlmostEqual(c["gated_ns_per_frame"], 205.0)
        self.assertAlmostEqual(c["gated_ratio"], 0.205)
        self.assertAlmostEqual(c["with_walk_ratio"], (205.0 + 20.0 + 2.0) / 1110.0)
        self.assertAlmostEqual(c["reuse_share"], 0.8)

    def test_pick_threads(self):
        self.assertEqual(Q.pick_threads({1: 900.0, 4: 400.0, 8: 410.0}), 4)
        self.assertEqual(Q.pick_threads({1: 5.0, 8: 5.0}), 1)
        with self.assertRaises(ValueError):
            Q.pick_threads({})

    def test_fnv_rows_equals_the_scalar_hash(self):
        rows = np.random.default_rng(4).integers(0, 2, size=(7, 300)).astype(np.uint8)
        self.assertEqual(Q.fnv1a64_rows(rows).tolist(), [Q.fnv1a64(r) for r in rows])
        self.assertEqual(Q.fnv1a64(np.frombuffer(b"a", np.uint8)), 0xAF63DC4C8601EC8C)

    def test_tree_file_layout(self):
        import struct
        blob = Q.pack_tree([1, -1, -1], [2, -1, -1], [-1, 0, 1], [True, False])
        self.assertEqual(blob[:8], b"X127TRE1")
        self.assertEqual(struct.unpack_from("<2I", blob, 8), (3, 2))
        self.assertEqual(len(blob), 16 + 3 * 4 * 3 + 2)

    def test_tool_check_is_o1_and_times_phases(self):
        cpp = MAIN_CPP.read_text(encoding="utf-8")
        start = cpp.index("inline bool reuses_fast(")
        body = cpp[start:cpp.index("\n}\n", start)]
        for banned in ("std::sqrt", "std::acos", "std::atan2", "yaw_bin"):
            self.assertNotIn(banned, body)
        self.assertIn("feat_ns,run_ns,decode_ns,walk_ns,reason", cpp)
        self.assertIn("const double* volatile pv", cpp)
        self.assertIn('"X127TRE1"', cpp)

    def test_node_network_is_idea_136s(self):
        c = CFG["networks"]["node_100"]
        self.assertEqual(c["idea"], "136_occlusion_node_pruning_cap_usable")
        for key in ("state", "state_quick", "tree", "tree_quick", "run_root", "run_root_quick", "model"):
            self.assertIn("136_occlusion_node_pruning_cap_usable", c[key])
        self.assertTrue(c["onnx_key"].endswith(".onnx"))
        self.assertNotIn("playground/_output/100_occlusion_node_pruning/full/state.json", CFG["pins"])
        self.assertEqual(CFG["timing"]["build_threads"], 8)
        self.assertEqual(CFG["timing"]["thread_candidates"], [1, 4, 8])

    def test_reference_is_batched_with_recorded_threads(self):
        text = REFERENCE.read_text(encoding="utf-8")
        self.assertIn("def run_rows(", text)
        self.assertNotIn("for v in range(tile.shape[0])", text)
        self.assertIn("intra_op_num_threads = int(threads)", text)
        self.assertIn("dynamic_rows", EXPORT.read_text(encoding="utf-8"))

    def test_rework_is_logged(self):
        self.assertIn("2026-11-16", (IDEA / "README.md").read_text(encoding="utf-8"))
        self.assertIn("2026-11-16", PLAN.read_text(encoding="utf-8"))


class TestTimingAndGate(unittest.TestCase):
    def _tensor_rows(self, arms_time):
        rows = []
        for arm, val in arms_time.items():
            for m in ("a", "b"):
                for s in ("1", "2"):
                    for p in range(4):
                        rows.append({"arm": arm, "mesh": m, "seed": s, "path": str(p), "check_ns": "0",
                                     "infer_ns": str(val), "recompute": "1"})
        return rows

    def test_arm_tensor_and_missing_combination(self):
        rows = self._tensor_rows({"every_frame": 10.0})
        t = Q.arm_tensor(rows, "every_frame", ["a", "b"], ["1", "2"], [0, 1, 2, 3])
        self.assertEqual(t.shape, (2, 2, 4))
        self.assertTrue(np.all(t == 10.0))
        with self.assertRaises(Q.MissingCombination):
            Q.arm_tensor(rows[:-1], "every_frame", ["a", "b"], ["1", "2"], [0, 1, 2, 3])

    def test_joint_ratio_is_one_for_equal_arms_with_zero_width(self):
        x = np.arange(1.0, 25.0).reshape(2, 2, 6)
        idx = Q.split_bootstrap_indices(6, 200, 20261109)
        point, lo, hi = Q.joint_ratio_ci(x, x, idx)
        self.assertAlmostEqual(point, 1.0)
        self.assertAlmostEqual(lo, 1.0)
        self.assertAlmostEqual(hi, 1.0)

    def test_pooled_ratio_takes_the_worst_seed_then_the_median_over_meshes(self):
        den = np.ones((3, 2, 1))
        num = np.zeros((3, 2, 1))
        num[0, :, 0] = [0.2, 0.6]   # mesh 0: worst seed 0.6
        num[1, :, 0] = [0.1, 0.1]   # mesh 1: 0.1
        num[2, :, 0] = [0.9, 0.5]   # mesh 2: worst seed 0.9
        out = Q.pooled_ratio(num, den, np.array([[0]]))
        self.assertAlmostEqual(float(out[0]), 0.6)  # median of (0.6, 0.1, 0.9)

    def test_aa_control_pooled(self):
        den = np.ones((2, 2, 5))
        idx = Q.split_bootstrap_indices(5, 300, 20261109)
        self.assertTrue(Q.aa_control(den.copy(), den, idx)["ok"])
        self.assertFalse(Q.aa_control(den * 1.05, den, idx)["ok"])

    def test_decision_time_counts_check_always_and_infer_on_recompute(self):
        d = Q.decision_ns(np.array([2.0, 2.0]), np.array([10.0, 10.0]), np.array([True, False]))
        np.testing.assert_allclose(d, [12.0, 2.0])

    def _mesh_arms(self):
        return None

    def test_gate_passes_a_network_that_meets_every_criterion(self):
        rows = [Q.network_row(n, time_ratio=0.3, time_ci_upper=0.4, fidelity_frac=0.98, fixed_time_ratio=0.6,
                              fixed_fidelity_frac=0.98, aa_ok=True, guard_status={f"{n}|m|1": "OK"},
                              skip_rate_mean=0.8, stale_streak_max=9, meshes=3, seeds=3) for n in ("a", "b", "c")]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "PASS")
        self.assertFalse(rows[0]["unearned"])

    def test_gate_fails_when_one_network_is_slow_or_unfaithful(self):
        good = dict(time_ci_upper=0.4, fidelity_frac=0.98, fixed_time_ratio=0.6, fixed_fidelity_frac=0.98, aa_ok=True,
                    guard_status={"x|m|1": "OK"}, skip_rate_mean=0.8, stale_streak_max=9, meshes=3, seeds=3)
        slow = Q.network_row("c", time_ratio=0.7, **{**good, "time_ci_upper": 0.8})
        rows = [Q.network_row("a", time_ratio=0.3, **good), Q.network_row("b", time_ratio=0.3, **good), slow]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")
        unfaithful = Q.network_row("c", time_ratio=0.3, **{**good, "fidelity_frac": 0.9})
        rows[2] = unfaithful
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_constant_answers_are_unearned_not_incomplete(self):
        row = Q.network_row("a", time_ratio=0.1, time_ci_upper=0.1, fidelity_frac=1.0, fixed_time_ratio=0.9,
                            fixed_fidelity_frac=1.0, aa_ok=True, guard_status={"a|m|1": Q.GUARD_CONSTANT},
                            skip_rate_mean=1.0, stale_streak_max=239, meshes=1, seeds=1)
        self.assertTrue(row["constant_answers"])
        self.assertTrue(row["unearned"])
        self.assertTrue(row["guard_ok"])

    def test_unearned_when_fixed_interval_is_as_fast_at_equal_fidelity(self):
        base = dict(time_ci_upper=0.4, fidelity_frac=0.98, fixed_fidelity_frac=0.98, aa_ok=True, guard_status={"a|m|1": "OK"},
                    skip_rate_mean=0.8, stale_streak_max=9, meshes=1, seeds=1)
        self.assertTrue(Q.network_row("a", time_ratio=0.3, fixed_time_ratio=0.3, **base)["unearned"])
        self.assertFalse(Q.network_row("a", time_ratio=0.3, fixed_time_ratio=0.6, **base)["unearned"])

    def test_guard_bad_status_is_recorded_on_the_row(self):
        row = Q.network_row("a", time_ratio=0.3, time_ci_upper=0.4, fidelity_frac=0.98, fixed_time_ratio=0.6,
                            fixed_fidelity_frac=0.98, aa_ok=True, guard_status={"a|m|1": "DEGENERATE_NEVER_REUSES"},
                            skip_rate_mean=0.0, stale_streak_max=0, meshes=1, seeds=1)
        self.assertFalse(row["guard_ok"])
        self.assertIn("a|m|1", row["guard_bad"])

    def test_frames_csv_round_trip(self):
        rows = [{"network": "n", "mesh": "m", "seed": "1", "speed": "middle", "path": "0", "frame": "0", "arm": "every_frame",
                 "recompute": "1", "anchor": "0", "check_ns": "0.0", "infer_ns": "10.0", "frame_ok": "1", "mismatch": "0.0",
                 "feat_ns": "1.0", "walk_ns": "2.0", "reason": "5", "hash_ok": "1"}]
        with tempfile.TemporaryDirectory() as tmp:
            back = Q.read_frames(Q.write_frames(Path(tmp) / "frames.csv", rows))
        self.assertEqual(back[0]["arm"], "every_frame")


class TestReferenceHelpers(unittest.TestCase):
    def test_answers_56_is_the_argmax_byte(self):
        logits = np.zeros((2, 153), np.float32)
        logits[0, 152] = 1.0
        logits[1, 3] = 2.0
        self.assertEqual(R.answers_56(logits).ravel().tolist(), [152, 3])

    def test_answers_106_thresholds_flattened_per_view(self):
        kp = np.zeros((2, 256, 128), np.float32)
        kp[1, 5, 7] = 0.9
        out = R.answers_106(kp, 0.5)
        self.assertEqual(out.shape, (2, 32768))
        self.assertEqual(int(out[1].sum()), 1)
        self.assertEqual(int(out[1, 5 * 128 + 7]), 1)

    def test_flatten_cameras(self):
        poses = np.arange(2 * 3 * 6, dtype=float).reshape(2, 3, 6)
        pos, dirs = R.flatten_cameras(poses)
        self.assertEqual(pos.shape, (6, 3))
        self.assertEqual(dirs.shape, (6, 3))

    def test_write_binaries_writes_little_endian_raw_arrays(self):
        poses = np.zeros((2, 3, 6))
        feats = np.ones((2, 3, 1, 5), np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            paths = R.write_binaries(Path(tmp) / "tool_1", poses, feats)
            self.assertEqual(Path(paths["poses"]).stat().st_size, 2 * 3 * 6 * 8)
            self.assertEqual(Path(paths["features"]).stat().st_size, 2 * 3 * 1 * 5 * 4)

    def test_reference_loads_host_modules_only_by_path(self):
        text = REFERENCE.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"^(from|import) (node_core|dataset_preprocessor|tiled_light_lists_core)", re.M)
        self.assertIn("spec_from_file_location", text)


class TestRule9AndFlow(unittest.TestCase):
    FILES = (CORE, RUN_FLOW, REFERENCE, EXPORT)

    def test_no_fake_data_patterns(self):
        self.assertEqual(check_files(list(self.FILES)), [])

    def test_random_draws_only_in_split_or_train_functions(self):
        for path in self.FILES:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            bad = []

            class V(ast.NodeVisitor):
                def __init__(self):
                    self.stack = []

                def visit_FunctionDef(self, node):
                    self.stack.append(node.name)
                    self.generic_visit(node)
                    self.stack.pop()

                def visit_Call(self, node):
                    name = ast.unparse(node.func)
                    if "random" in name:
                        owner = self.stack[-1] if self.stack else "<module>"
                        if not (owner.startswith("split_") or owner.startswith("train_")):
                            bad.append((node.lineno, owner, name))
                    self.generic_visit(node)

            V().visit(tree)
            self.assertEqual(bad, [], f"{path.name}: random draws outside split_/train_: {bad}")

    def test_core_has_no_tool_network_or_host_imports(self):
        text = CORE.read_text(encoding="utf-8")
        for bad in ("import torch", "import onnx", "subprocess", "urllib", "requests", "onion_anchor_core"):
            self.assertNotIn(bad, text)

    def test_run_flow_stages_are_implemented_in_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        order = ["source_stage()", "tool_stage()", "paths_stage()", "reference_stage()", "calibrate_stage()",
                 "guard_stage()", "timing_stage()", "score_stage()", "summary_stage()"]
        positions = [text.index(s) for s in order]
        self.assertEqual(positions, sorted(positions))
        for stage in ("source", "tool", "paths", "reference", "calibrate", "guard", "timing", "score", "summary"):
            self.assertIn(f'Stage("{stage}"', text)

    def test_no_stage_is_declared_not_implemented(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("_not_implemented(", text)

    def test_run_flow_raises_no_bare_value_errors(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"raise ValueError")

    def test_run_flow_ends_with_the_pipeline_main(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        last = tree.body[-1]
        self.assertIsInstance(last, ast.If)
        self.assertIn("PIPE.main()", ast.unparse(last))

    def test_no_module_end_aliases(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        for node in tree.body[-4:]:
            if isinstance(node, ast.Assign):
                self.assertNotIsInstance(node.value, ast.Name)

    def test_only_one_decider_and_it_is_the_gate(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"decide_gate\(", text)), 1)
        self.assertNotIn("ctx.decide(", text)
        self.assertIn("gate_spec=GATE_SPEC", text)

    def test_seed_and_mesh_counts_are_required_not_skipped(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("expected_meshes", text)
        self.assertIn("MissingCombination", text)


class TestCppToolAndExport(unittest.TestCase):
    def test_every_flag_the_flow_passes_is_parsed_by_the_tool(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        cpp = MAIN_CPP.read_text(encoding="utf-8")
        flags = set(re.findall(r'"(--[a-z0-9-]+)"', flow))
        self.assertTrue({"--onnx", "--poses", "--features", "--arm", "--decode", "--out"} <= flags)
        for flag in flags:
            self.assertIn(f'"{flag}"', cpp, f"{flag} passed by run_flow.py but not parsed by main.cpp")
        self.assertIn('"--self-check"', cpp)

    def test_tool_arm_specs_match_the_flow(self):
        flow = RUN_FLOW.read_text(encoding="utf-8")
        cpp = MAIN_CPP.read_text(encoding="utf-8")
        for spec in ("every", "every_b", "envelope:", "fixed:", "drift:"):
            self.assertIn(spec, flow)
            self.assertIn(spec.rstrip(":"), cpp)

    def test_tool_times_inside_one_session_without_threads_or_gpu(self):
        cpp = MAIN_CPP.read_text(encoding="utf-8")
        self.assertIn("SetIntraOpNumThreads(o.threads)", cpp)
        self.assertIn("SetInterOpNumThreads(1)", cpp)
        self.assertIn("ORT_ENABLE_ALL", cpp)
        self.assertNotIn("raylib", cpp)
        self.assertNotIn("CUDA", cpp)
        self.assertIn("mt19937", cpp)

    def test_cmake_links_onnxruntime_only(self):
        text = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("add_executable(nosp_x127_onion_hysteresis", text)
        self.assertIn("onnxruntime.lib", text)
        self.assertIn("onnxruntime.dll", text)
        links = [ln for ln in text.splitlines() if ln.strip().startswith("target_link_libraries")]
        self.assertEqual(len(links), 1)
        self.assertIn("NOSP_ORT_LIB", links[0])
        self.assertNotIn("RAYLIB", text.upper().replace("NO RAYLIB", ""))

    def test_build_script_targets_the_x127_variant(self):
        text = (IDEA / "cpp" / "build_tool.bat").read_text(encoding="utf-8")
        self.assertIn("build-variants\\x127", text)
        self.assertIn("--target nosp_x127_onion_hysteresis", text)

    def test_export_checks_against_torch_and_keeps_the_sigmoid(self):
        text = EXPORT.read_text(encoding="utf-8")
        self.assertIn("dynamo=False", text)
        self.assertIn("opset_version=17", text)
        self.assertIn("Sigmoid", text)
        self.assertIn("DIFF_MAX = 1e-5", text)
        self.assertIn('input_names=["tile"]', text)
        self.assertIn('output_names=["keep_prob"]', text)


class TestLauncherAndReadme(unittest.TestCase):
    def test_launcher_returns_the_flow_exit_code_and_calls_the_checker(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("check_integrity.bat", text)
        self.assertIn("run_flow.py", text)
        self.assertIn("--quick", text)
        self.assertIn("exit /b %errorlevel%", text)
        self.assertNotRegex(text, r"\(\s*\n[^)]*%errorlevel%")

    def test_launcher_documents_the_exit_codes(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        for code in ("0 PASS", "4 FAIL", "3 INCOMPLETE", "1 ERROR", "2 "):
            self.assertIn(code, text)

    def test_readme_carries_the_gate_verbatim_and_the_proposed_marker(self):
        text = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertIn(Q.GATE_TEXT, text)
        self.assertIn("PROPOSED [ambigious] [need revision]", text)

    def test_config_gate_status_is_proposed(self):
        self.assertEqual(CFG["gate_status"], "PROPOSED [ambigious] [need revision]")


if __name__ == "__main__":
    unittest.main()
