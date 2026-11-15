"""
Idea 127 (onion inference hysteresis): pure unit tests of the core (the gate and its spec, the orbit paths, the 16-bin
direction map, the pair table, the envelope fit on training pairs, the replay of the decision, fidelity and stale streaks,
the guard, the fixed-interval K, the bootstrap ratio, the A/A control, the gate row and the unearned rule, the score of one
seed, the CSV contract), and text checks of the flow, the config, the launcher and the rule-9 lint. No GPU, no built tool, no
torch, no network, no real training: these tests run anywhere. Plan: .ignore/implementation/plan_onion_inference_hysteresis.md.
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
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_onion_inference_hysteresis.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import onion_hysteresis_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_files  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "hysteresis.json").read_text(encoding="utf-8"))
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "onion_hysteresis_core.py"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _rows_for_arms(paths: int, frames: int, *, skip_every: int = 0, check: float = 2.0, infer: float = 10.0,
                   ok: bool = True) -> list:
    """Frame rows (as the CSV holds them: strings) for the arms of one seed. Arms with a `skip_every` period recompute
    every K frames; the every-frame arms recompute on every frame."""
    rows = []
    arms = {"every_frame": 1, "every_frame_b": 1, "hysteresis": skip_every or 1, "hysteresis_iso": skip_every or 1,
            "fixed_interval": skip_every or 1, "drift_budget": skip_every or 1}
    for arm, period in arms.items():
        for p in range(paths):
            for t in range(frames):
                rec = 1 if (t % period == 0) else 0
                ch = 0.0 if arm.startswith("every") else check
                rows.append({"network": "node_100", "mesh": "m0", "seed": "1337", "speed": "middle", "path": str(p),
                             "frame": str(t), "arm": arm, "recompute": str(rec), "anchor": str(t - t % period),
                             "check_ns": str(ch), "infer_ns": str(infer), "frame_ok": "1" if ok else "0",
                             "mismatch": "0"})
    return rows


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


class TestConfigAndPins(unittest.TestCase):
    def test_pins_are_empty_or_sha256(self):
        values = list(CFG["pins"].values()) + [CFG["tool_sha256"]] + [r["state_sha256"] for r in CFG["source_runs"].values()]
        for v in values:
            self.assertTrue(v == "" or HEX64.match(v), f"pin {v!r} is neither empty nor a 64-char hex digest")

    def test_host_paths_exist_by_name(self):
        for net in CFG["networks"].values():
            self.assertTrue(net["host"].startswith("playground/"))
            self.assertIn(net["host"].split("/")[1], ("56_classifier_vs_sah", "100_occlusion_node_pruning",
                                                     "106_tiled_light_lists"))

    def test_tolerances(self):
        self.assertEqual(CFG["networks"]["classifier_56"]["tolerance"], 0.0)
        self.assertEqual(CFG["networks"]["node_100"]["tolerance"], 0.001)
        self.assertEqual(CFG["networks"]["tiles_106"]["tolerance"], 0.001)

    def test_gate_speed_is_one_of_the_speeds(self):
        self.assertIn(CFG["paths"]["gate_speed"], CFG["paths"]["speeds"])

    def test_train_and_held_seeds_are_disjoint(self):
        self.assertFalse(set(CFG["paths"]["seeds"]) & set(CFG["paths"]["train_seeds"]))


class TestGeometry(unittest.TestCase):
    def test_direction_bin_covers_sixteen_bins(self):
        angles = np.linspace(0.0, 2.0 * np.pi, 400, endpoint=False)
        dirs = np.stack([np.cos(angles), np.zeros_like(angles), np.sin(angles)], axis=-1)
        bins = Q.direction_bin(dirs)
        self.assertEqual(set(bins.tolist()), set(range(Q.BINS)))
        self.assertTrue(np.all((bins >= 0) & (bins < Q.BINS)))

    def test_opposite_directions_are_in_different_bins(self):
        a = Q.direction_bin(np.array([1.0, 0.0, 0.0]))
        b = Q.direction_bin(np.array([-1.0, 0.0, 0.0]))
        self.assertNotEqual(int(a), int(b))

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
        dist = np.linalg.norm(p[0, :, :3] - np.array([1.0, 0.0, -1.0]), axis=-1)
        np.testing.assert_allclose(dist, 3.0, atol=1e-9)

    def test_split_paths_reject_empty_requests(self):
        with self.assertRaises(ValueError):
            Q.split_hysteresis_paths([0, 0, 0], 1.0, 1, 0, 10, 0.01, 0.0)
        with self.assertRaises(ValueError):
            Q.split_hysteresis_paths([0, 0, 0], 1.0, 1, 1, 1, 0.01, 0.0)

    def test_bootstrap_indices_shape_and_range(self):
        idx = Q.split_bootstrap_indices(8, 100, 20261109)
        self.assertEqual(idx.shape, (100, 8))
        self.assertTrue(np.all((idx >= 0) & (idx < 8)))
        np.testing.assert_array_equal(idx, Q.split_bootstrap_indices(8, 100, 20261109))


class TestEnvelope(unittest.TestCase):
    def _paths(self, n=2, frames=60):
        return Q.split_hysteresis_paths([0.0, 0.0, 0.0], 2.0, 3, n, frames, 0.03, 0.01)

    def test_pair_table_counts_every_later_frame(self):
        poses = self._paths(n=2, frames=10)
        answers = np.zeros((2, 10, 1), dtype=np.int64)
        pairs = Q.pair_table(poses, answers, 0.0)
        self.assertEqual(pairs["dist"].size, 2 * 10 * 9 // 2)
        self.assertFalse(pairs["bad"].any())

    def test_pair_table_flags_bad_pairs_over_tolerance(self):
        poses = self._paths(n=1, frames=6)
        answers = np.zeros((1, 6, 4), dtype=np.int64)
        answers[0, 3:, :2] = 1  # half the cells change after frame 3: mismatch 0.5 across the cut
        pairs = Q.pair_table(poses, answers, 0.001)
        self.assertTrue(pairs["bad"].any())
        self.assertTrue(np.all(pairs["mismatch"][pairs["bad"]] > 0.001))

    def test_pair_table_rejects_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.pair_table(self._paths(n=1, frames=5), np.zeros((1, 4, 1), dtype=np.int64), 0.0)

    def test_envelope_reuses_where_answers_are_stable(self):
        poses = self._paths(n=4, frames=80)
        # the answer is a function of the position only, with one change near x = 0.5: stable regions reuse
        answers = (poses[..., 0] > 0.5).astype(np.int64)[..., None]
        pairs = Q.pair_table(poses, answers, 0.0)
        env = Q.calibrate_envelope(pairs, min_pairs=20, n_r=12, n_beta=6)
        self.assertTrue(np.any(env.r > 0.0))
        self.assertEqual(env.r.shape, (Q.BINS,))
        self.assertTrue(np.all(env.n_pairs[env.r > 0] >= 20))

    def test_envelope_never_reuses_when_every_pair_is_bad(self):
        poses = self._paths(n=2, frames=30)
        answers = np.arange(2 * 30, dtype=np.int64).reshape(2, 30, 1)  # every frame a new answer
        env = Q.calibrate_envelope(Q.pair_table(poses, answers, 0.0), min_pairs=5)
        self.assertTrue(np.all(env.r == 0.0))
        self.assertTrue(np.all(env.beta == 0.0))

    def test_isotropic_fit_holds_one_value_in_every_bin(self):
        poses = self._paths(n=3, frames=50)
        answers = (poses[..., 0] > 0.0).astype(np.int64)[..., None]
        env = Q.calibrate_envelope(Q.pair_table(poses, answers, 0.0), min_pairs=20, n_r=10, n_beta=5, isotropic=True)
        self.assertTrue(env.isotropic)
        self.assertTrue(np.all(env.r == env.r[0]))
        self.assertTrue(np.all(env.beta == env.beta[0]))

    def test_reuses_is_true_for_the_anchor_itself(self):
        env = Q.Envelope(r=np.full(Q.BINS, 0.5), beta=np.full(Q.BINS, 0.3), n_pairs=np.ones(Q.BINS, int))
        pose = np.array([0.0, 0.0, 0.0, 1.0, 0.0, 0.0])
        self.assertTrue(Q.reuses(env, pose, pose))
        far = pose.copy()
        far[0] = 2.0
        self.assertFalse(Q.reuses(env, pose, far))
        turned = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        self.assertFalse(Q.reuses(env, pose, turned))


class TestReplay(unittest.TestCase):
    def test_fixed_interval_recomputes_every_k(self):
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 13, 0.02, 0.0)[0]
        rec, anchor = Q.replay(poses, fixed_k=4)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0, 4, 8, 12])
        self.assertEqual(anchor.tolist(), [0, 0, 0, 0, 4, 4, 4, 4, 8, 8, 8, 8, 12])

    def test_no_reuse_envelope_recomputes_every_frame(self):
        env = Q.Envelope(r=np.zeros(Q.BINS), beta=np.zeros(Q.BINS), n_pairs=np.zeros(Q.BINS, int))
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 20, 0.02, 0.0)[0]
        rec, _ = Q.replay(poses, env)
        self.assertTrue(rec.all())

    def test_wide_envelope_recomputes_only_the_first_frame(self):
        env = Q.Envelope(r=np.full(Q.BINS, 1e9), beta=np.full(Q.BINS, np.pi), n_pairs=np.ones(Q.BINS, int))
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 20, 0.02, 0.0)[0]
        rec, anchor = Q.replay(poses, env)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0])
        self.assertTrue(np.all(anchor == 0))
        self.assertAlmostEqual(Q.skip_rate(rec), 19 / 20)

    def test_drift_budget_forces_a_recompute(self):
        env = Q.Envelope(r=np.full(Q.BINS, 1e9), beta=np.full(Q.BINS, np.pi), n_pairs=np.ones(Q.BINS, int))
        poses = Q.split_hysteresis_paths([0, 0, 0], 2.0, 1, 1, 10, 0.02, 0.0)[0]
        rec, _ = Q.replay(poses, env, drift_k=4)
        self.assertEqual(np.flatnonzero(rec).tolist(), [0, 4, 8])

    def test_replay_needs_an_envelope_or_an_interval(self):
        with self.assertRaises(ValueError):
            Q.replay(np.zeros((3, 6)) + np.array([0, 0, 0, 1, 0, 0]))

    def test_fixed_k_matches_the_skip_rate(self):
        self.assertEqual(Q.fixed_k_for(0.75), 4)
        self.assertEqual(Q.fixed_k_for(0.0), 1)
        with self.assertRaises(ValueError):
            Q.fixed_k_for(1.0)

    def test_fidelity_is_against_the_anchor_answer(self):
        answers = np.array([[0], [0], [1], [1]], dtype=np.int64)
        anchor = np.array([0, 0, 0, 3])
        ok, mism = Q.frame_fidelity(answers, anchor, 0.0)
        self.assertEqual(ok.tolist(), [True, True, False, True])
        np.testing.assert_allclose(mism, [0, 0, 1, 0])

    def test_longest_run_and_skip_rate(self):
        self.assertEqual(Q.longest_run(np.array([1, 1, 0, 1, 1, 1, 0], bool)), 3)
        self.assertEqual(Q.longest_run(np.zeros(0, bool)), 0)
        self.assertAlmostEqual(Q.skip_rate(np.array([1, 0, 0, 0], bool)), 0.75)

    def test_guard_status(self):
        self.assertEqual(Q.guard_status([0.5, 0.6]), "OK")
        self.assertEqual(Q.guard_status([0.0, 0.01]), "DEGENERATE_NEVER_REUSES")
        self.assertEqual(Q.guard_status([1.0, 1.0]), "DEGENERATE_ALWAYS_REUSES")


class TestTimingAndGate(unittest.TestCase):
    def test_decision_time_counts_check_always_and_infer_on_recompute(self):
        d = Q.decision_ns(np.array([2.0, 2.0]), np.array([10.0, 10.0]), np.array([True, False]))
        np.testing.assert_allclose(d, [12.0, 2.0])

    def test_ratio_of_equal_arms_is_one_with_zero_width(self):
        idx = Q.split_bootstrap_indices(6, 200, 20261109)
        x = np.array([5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
        point, lo, hi = Q.ratio_ci(x, x, idx)
        self.assertAlmostEqual(point, 1.0)
        self.assertAlmostEqual(lo, 1.0)
        self.assertAlmostEqual(hi, 1.0)
        self.assertTrue(Q.aa_ok(point, lo, hi))

    def test_aa_control_rejects_a_wide_or_biased_ci(self):
        self.assertFalse(Q.aa_ok(1.0, 0.98, 1.02))
        self.assertFalse(Q.aa_ok(1.01, 1.0, 1.0))
        self.assertTrue(Q.aa_ok(1.001, 0.998, 1.003))

    def test_ratio_needs_positive_denominator(self):
        with self.assertRaises(ValueError):
            Q.ratio_ci(np.ones(3), np.zeros(3), Q.split_bootstrap_indices(3, 10, 1))

    def _mesh(self, time, fixed, fid=0.98, ci=0.4):
        return {"time_ratio": time, "time_ci_upper": ci, "fidelity_frac": fid, "skip_rate": 0.8, "stale_streak": 9,
                "fixed_time_ratio": fixed, "fixed_fidelity_frac": fid, "aa_ok": True}

    def test_gate_passes_a_network_that_meets_every_criterion(self):
        meshes = {f"m{i}": self._mesh(0.3, 0.6) for i in range(3)}
        rows = [Q.network_row(n, meshes, {f"{n}|m0": "OK"}) for n in ("a", "b", "c")]
        res = Q.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(res.verdict, "PASS")
        self.assertFalse(rows[0]["unearned"])

    def test_gate_fails_when_one_network_is_slow(self):
        good = {f"m{i}": self._mesh(0.3, 0.6) for i in range(3)}
        slow = {f"m{i}": self._mesh(0.7, 0.9) for i in range(3)}
        rows = [Q.network_row("a", good, {}), Q.network_row("b", good, {}), Q.network_row("c", slow, {})]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_gate_fails_on_low_fidelity(self):
        rows = [Q.network_row(n, {"m0": self._mesh(0.2, 0.5, fid=0.9)}, {}) for n in ("a", "b", "c")]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_incomplete_gate_cannot_pass(self):
        rows = [Q.network_row("a", {"m0": self._mesh(0.2, 0.5)}, {})]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_unearned_when_fixed_interval_is_as_fast_at_equal_fidelity(self):
        row = Q.network_row("a", {"m0": self._mesh(0.3, 0.3)}, {})
        self.assertTrue(row["unearned"])
        row2 = Q.network_row("a", {"m0": self._mesh(0.3, 0.6)}, {})
        self.assertFalse(row2["unearned"])

    def test_worst_seed_takes_the_highest_ratio_and_lowest_fidelity(self):
        seeds = [{"time_ratio": 0.2, "time_ci_upper": 0.3, "fidelity_frac": 0.99, "skip_rate": 0.5, "stale_streak": 3,
                  "fixed_time_ratio": 0.3, "fixed_fidelity_frac": 0.99, "aa_ok": True},
                 {"time_ratio": 0.4, "time_ci_upper": 0.45, "fidelity_frac": 0.97, "skip_rate": 0.4, "stale_streak": 7,
                  "fixed_time_ratio": 0.5, "fixed_fidelity_frac": 0.96, "aa_ok": False}]
        w = Q.worst_seed(seeds)
        self.assertEqual(w["time_ratio"], 0.4)
        self.assertEqual(w["fidelity_frac"], 0.97)
        self.assertEqual(w["stale_streak"], 7)
        self.assertFalse(w["aa_ok"])


class TestFrameContract(unittest.TestCase):
    def test_score_seed_reads_the_arms(self):
        rows = _rows_for_arms(paths=2, frames=12, skip_every=4)
        idx = Q.split_bootstrap_indices(2, 50, 20261109)
        res = Q.score_seed(rows, idx)
        self.assertAlmostEqual(res["aa_ratio"], 1.0)
        self.assertTrue(res["aa_ok"])
        hyst = res[Q.ARM_HYST]
        # every 4th frame recomputes: the decision time is check 2 per frame plus infer 10 on 3 of 12 frames
        self.assertAlmostEqual(hyst["time_ratio"], (12 * 2 + 3 * 10) / (12 * 10), places=9)
        self.assertAlmostEqual(hyst["skip_rate"], 0.75)
        self.assertEqual(hyst["stale_streak"], 3)

    def test_mesh_result_and_network_row_round_trip(self):
        rows = _rows_for_arms(paths=2, frames=12, skip_every=4)
        res = Q.score_seed(rows, Q.split_bootstrap_indices(2, 50, 20261109))
        mesh = Q.mesh_result([res])
        self.assertEqual(set(mesh), {"time_ratio", "time_ci_upper", "fidelity_frac", "skip_rate", "stale_streak",
                                     "fixed_time_ratio", "fixed_fidelity_frac", "aa_ok"})
        row = Q.network_row("node_100", {"m0": mesh}, {"node_100|m0": "OK"})
        self.assertTrue(row["guard_ok"])
        self.assertEqual(row["unit"], "node_100")

    def test_frames_csv_round_trip(self):
        rows = _rows_for_arms(paths=1, frames=3, skip_every=2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_frames(Path(tmp) / "frames.csv", rows)
            back = Q.read_frames(path)
        self.assertEqual(len(back), len(rows))
        self.assertEqual(back[0]["arm"], rows[0]["arm"])

    def test_arm_arrays_reject_a_missing_arm(self):
        rows = _rows_for_arms(paths=1, frames=3)
        with self.assertRaises(ValueError):
            Q.arm_arrays(rows, "not_an_arm")


class TestRule9AndFlow(unittest.TestCase):
    def test_no_fake_data_patterns(self):
        self.assertEqual(check_files([CORE, RUN_FLOW]), [])

    def test_random_draws_only_in_split_or_train_functions(self):
        for path in (CORE, RUN_FLOW):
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

    def test_run_flow_declares_the_stages_in_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for stage in ("source", "tool", "paths", "reference", "calibrate", "guard", "timing", "score", "summary"):
            self.assertIn(f'"{stage}"', text)
        order = ["source_stage()", "tool_stage()", "paths_stage()", "reference_stage()", "calibrate_stage()",
                 "guard_stage()", "timing_stage()", "score_stage()", "summary_stage()"]
        positions = [text.index(s) for s in order]
        self.assertEqual(positions, sorted(positions))

    def test_run_flow_ends_with_the_pipeline_main(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        last = tree.body[-1]
        self.assertIsInstance(last, ast.If)
        self.assertIn("PIPE.main()", ast.unparse(last))

    def test_run_flow_has_no_module_end_aliases(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        for node in tree.body[-4:]:
            if isinstance(node, ast.Assign):
                self.assertNotIsInstance(node.value, ast.Name, "module-end alias in run_flow.py")

    def test_stages_are_wired_to_the_pipeline_engine(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("gate_spec=GATE_SPEC", text)
        self.assertIn("ctx.decide_gate(", text)
        self.assertNotIn("ctx.decide(", text)

    def test_reference_and_timing_are_declared_not_implemented(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_not_implemented("reference"', text)
        self.assertIn('_not_implemented("timing"', text)

    def test_core_has_no_tool_or_network_imports(self):
        text = CORE.read_text(encoding="utf-8")
        for bad in ("import torch", "import onnx", "subprocess", "urllib", "requests"):
            self.assertNotIn(bad, text)

    def test_timed_flow_is_the_only_decider(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"decide_gate\(", text)), 1)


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
