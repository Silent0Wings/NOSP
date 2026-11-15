"""
Idea 131 (onion anchor gating): pure unit tests of the core (the gate and its GateSpec, the anchor lattice, the azimuth bins, the
lookup, the envelope from probes with its coverage margin, the serve decision, the degenerate guard, the prefetch choice, the
held-out paths, the probe poses, the bootstrap, the A/A control, the unearned rule and the gate rows), and text checks of the
flow, the config, the launcher and the rule-9 lint. No GPU, no built tool, no torch, no network, no real training: these tests
run anywhere. Plan: .ignore/implementation/plan_onion_anchor_gating.md.
"""
from __future__ import annotations

import ast
import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_onion_anchor_gating.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import onion_anchor_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_files  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "onion_anchor.json").read_text(encoding="utf-8"))
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "onion_anchor_core.py"
HEX = set("0123456789abcdef")


def _synthetic_rows(networks, meshes, seeds, paths, onion_scale, fidelity=1.0):
    """Frame rows for tests only: every arm is a constant time per frame; the onion arm is every x onion_scale."""
    rows = []
    for net in networks:
        for m in meshes:
            for s in seeds:
                for p in paths:
                    for t in range(4):
                        rows.append({"network": net, "mesh": m, "seed": s, "path": p, "arm": "every", "ns": 10.0, "match": 1})
                        rows.append({"network": net, "mesh": m, "seed": s, "path": p, "arm": "every_b", "ns": 10.0, "match": 1})
                        rows.append({"network": net, "mesh": m, "seed": s, "path": p, "arm": "onion",
                                     "ns": 10.0 * onion_scale, "match": 1 if t % 2 == 0 or fidelity >= 1.0 else 0})
    return rows


class TestGate(unittest.TestCase):
    def test_gate_is_in_the_plan_verbatim(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_config_gate_is_the_core_gate(self):
        self.assertEqual(CFG["gate"], Q.GATE)
        self.assertEqual(CFG["declared"], Q.DECLARED)

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_shape(self):
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertEqual(Q.GATE_SPEC.unit, "network")
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("median_ratio_vs_every", "<", 0.5), ("ci_upper_vs_every", "<", 0.5), ("fidelity_share", ">=", 0.97)])

    def test_gate_is_tagged_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_gate_numbers_match_the_plan(self):
        self.assertEqual(CFG["bootstrap_resamples"], 10000)
        self.assertEqual(CFG["bootstrap_seed"], 20261109)
        self.assertEqual(CFG["fidelity_min"], 0.97)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertEqual(CFG["paths"], 8)
        self.assertEqual(CFG["frames"], 240)
        self.assertEqual(Q.NETWORKS, ("classifier_56", "occlusion_100", "tiled_106"))
        self.assertEqual(sorted(CFG["networks"]), sorted(Q.NETWORKS))


class TestPins(unittest.TestCase):
    def test_pins_are_empty_or_sha256(self):
        values = list(CFG["pins"].values()) + [CFG["tool_sha256"]] + [CFG["source_runs"][k]["state_sha256"]
                                                                     for k in CFG["source_runs"]]
        for net in CFG["networks"].values():
            values += [net["state_sha256"], net["onnx_sha256"]]
        for v in values:
            self.assertTrue(v == "" or (len(v) == 64 and set(v) <= HEX), f"bad pin {v!r}")

    def test_no_empty_source_roots(self):
        for net in CFG["networks"].values():
            self.assertTrue(net["state"].startswith("playground/_output/"))
        for run in CFG["source_runs"].values():
            self.assertTrue(run["root"].startswith("playground/_output/"))


class TestLattice(unittest.TestCase):
    def setUp(self):
        self.centre = np.array([0.3, -1.0, 2.0])
        self.r0 = 1.7
        self.lat = Q.anchor_lattice(self.centre, self.r0)

    def test_192_anchors_on_six_shells(self):
        self.assertEqual(self.lat["pos"].shape, (192, 3))
        self.assertEqual(sorted(set(self.lat["shell"].tolist())), list(range(6)))
        self.assertEqual(np.bincount(self.lat["shell"]).tolist(), [32] * 6)

    def test_shell_radii_are_the_report_factors(self):
        d = np.linalg.norm(self.lat["pos"] - self.centre, axis=1) / self.r0
        expect = np.asarray(Q.SHELL_FACTORS)[self.lat["shell"]]
        np.testing.assert_allclose(d, expect, rtol=1e-12)

    def test_views_point_at_the_centre(self):
        to_centre = self.centre - self.lat["pos"]
        to_centre /= np.linalg.norm(to_centre, axis=1, keepdims=True)
        np.testing.assert_allclose(self.lat["view"], to_centre, atol=1e-12)

    def test_directions_are_unit_and_distinct(self):
        dirs = Q.fibonacci_directions()
        np.testing.assert_allclose(np.linalg.norm(dirs, axis=1), 1.0, atol=1e-12)
        self.assertEqual(len({tuple(np.round(v, 9)) for v in dirs}), Q.DIRECTIONS)

    def test_locate_returns_the_anchor_itself(self):
        for i in range(192):
            self.assertEqual(Q.locate_anchor(self.lat["pos"][i], self.centre, self.r0), i)

    def test_locate_rejects_the_centre(self):
        with self.assertRaises(ValueError):
            Q.locate_anchor(self.centre, self.centre, self.r0)

    def test_azimuth_bins_cover_sixteen_sectors(self):
        angles = np.linspace(-math.pi + 1e-6, math.pi - 1e-6, 1000)
        vec = np.stack([np.cos(angles), np.zeros_like(angles), np.sin(angles)], axis=1)
        bins = Q.azimuth_bin(vec)
        self.assertEqual(sorted(set(bins.tolist())), list(range(Q.BINS)))
        self.assertTrue(np.all(np.diff(bins) >= 0))


class TestEnvelope(unittest.TestCase):
    def _probes(self, n_per_bin, fail_dist=None, fail_bin=None):
        dist, angle, ok, bins = [], [], [], []
        for b in range(Q.BINS):
            for k in range(n_per_bin):
                d = 0.1 + 0.05 * k
                dist.append(d)
                angle.append(1.0 + 0.5 * k)
                bad = fail_bin == b and fail_dist is not None and d >= fail_dist
                ok.append(not bad)
                bins.append(b)
        return dist, angle, ok, bins

    def test_all_served_gives_the_largest_probed_distance(self):
        env = Q.envelope_from_probes(*self._probes(16))
        self.assertTrue(env["calibrated"].all())
        np.testing.assert_allclose(env["r"], 0.1 + 0.05 * 15)
        np.testing.assert_allclose(env["beta"], 1.0 + 0.5 * 15)

    def test_one_failure_in_the_far_tail_is_inside_the_coverage_margin(self):
        # 15 of 16 served: 15 >= (1 - 0.1) * 16, so the bin keeps its full radius
        env = Q.envelope_from_probes(*self._probes(16, fail_dist=0.84, fail_bin=3))
        self.assertTrue(env["calibrated"][3])
        self.assertAlmostEqual(env["r"][3], 0.85)
        self.assertAlmostEqual(env["r"][4], 0.85)

    def test_many_failures_leave_the_bin_uncalibrated(self):
        env = Q.envelope_from_probes(*self._probes(16, fail_dist=0.4, fail_bin=3))
        self.assertFalse(env["calibrated"][3])
        self.assertEqual(env["r"][3], 0.0)
        self.assertTrue(env["calibrated"][4])

    def test_too_few_probes_is_uncalibrated(self):
        env = Q.envelope_from_probes(*self._probes(4))
        self.assertFalse(env["calibrated"].any())
        self.assertTrue(np.all(env["r"] == 0.0))

    def test_conformal_rank(self):
        self.assertEqual(Q.conformal_rank(16, 0.1), 16)
        self.assertEqual(Q.conformal_rank(4, 0.1), 5)

    def test_serve_boundary_is_inclusive_and_bin_local(self):
        env = Q.envelope_from_probes(*self._probes(16))
        self.assertTrue(Q.serves(env, env["r"][2], env["beta"][2], 2))
        self.assertFalse(Q.serves(env, env["r"][2] + 1e-6, 0.0, 2))
        self.assertFalse(Q.serves(env, 0.0, env["beta"][2] + 1e-6, 2))
        dead = {"r": np.zeros(Q.BINS), "beta": np.zeros(Q.BINS), "calibrated": np.zeros(Q.BINS, bool)}
        self.assertFalse(Q.serves(dead, 0.0, 0.0, 5))

    def test_probe_shape_mismatch_is_an_error(self):
        with self.assertRaises(ValueError):
            Q.envelope_from_probes([0.1, 0.2], [1.0], [True, True], [0, 0])

    def test_anchor_itself_is_a_hit(self):
        lat = Q.anchor_lattice([0.0, 0.0, 0.0], 1.0)
        env = Q.envelope_from_probes(*self._probes(16))
        hit, dist, angle = Q.decide(env, lat["pos"][0], lat["view"][0], lat["pos"][0], lat["view"][0], 1.0)
        self.assertEqual((dist, angle), (0.0, 0.0))
        self.assertTrue(hit)


class TestGuardAndPrefetch(unittest.TestCase):
    def test_guard_thresholds(self):
        self.assertIn("never", Q.guard_verdict(0.0))
        self.assertIn("never", Q.guard_verdict(0.05))
        self.assertEqual(Q.guard_verdict(0.5), "")
        self.assertIn("always", Q.guard_verdict(0.996))
        self.assertIn("not finite", Q.guard_verdict(float("nan")))

    def test_prefetch_stays_in_the_shell_and_follows_the_motion(self):
        dirs = Q.fibonacci_directions()
        anchor = 3 * Q.DIRECTIONS + 5
        nxt = Q.prefetch_anchor(anchor, dirs[7])
        self.assertEqual(nxt // Q.DIRECTIONS, 3)
        self.assertEqual(nxt % Q.DIRECTIONS, 7)
        self.assertEqual(Q.prefetch_anchor(anchor, [0.0, 0.0, 0.0]), anchor)


class TestSplitDraws(unittest.TestCase):
    def test_camera_paths_shape_pitch_and_determinism(self):
        a = Q.split_camera_paths([0, 0, 0], 2.0, 11, 3, 20, 0.03, 0.02, 60.0)
        b = Q.split_camera_paths([0, 0, 0], 2.0, 11, 3, 20, 0.03, 0.02, 60.0)
        self.assertEqual(a["pos"].shape, (3, 20, 3))
        np.testing.assert_array_equal(a["pos"], b["pos"])
        np.testing.assert_array_equal(a["view"], b["view"])
        r = np.linalg.norm(a["pos"], axis=2)
        np.testing.assert_allclose(r, 2.0, rtol=1e-9)
        self.assertLessEqual(np.max(np.abs(a["pos"][..., 1]) / r), math.sin(math.radians(60.0)) + 1e-9)
        np.testing.assert_allclose(np.linalg.norm(a["view"], axis=2), 1.0, atol=1e-9)

    def test_probe_poses_stay_in_the_ball_and_the_cone(self):
        anchor = np.array([1.0, 2.0, 3.0])
        view = np.array([0.0, 0.0, 1.0])
        out = Q.split_probe_poses(anchor, view, 0.5, 5, 400, 0.5, 20.0)
        dist = np.linalg.norm(out["pos"] - anchor, axis=1) / 0.5
        self.assertLessEqual(dist.max(), 0.5 + 1e-9)
        ang = Q.view_angle_deg(out["view"], np.broadcast_to(view, out["view"].shape))
        self.assertLessEqual(ang.max(), 20.0 + 1e-6)

    def test_bootstrap_indices_are_path_ids_and_deterministic(self):
        a = Q.split_bootstrap_indices(8, 50, 20261109)
        self.assertEqual(a.shape, (50, 8))
        self.assertTrue(a.min() >= 0 and a.max() < 8)
        np.testing.assert_array_equal(a, Q.split_bootstrap_indices(8, 50, 20261109))


class TestScoring(unittest.TestCase):
    NETS = ("n1",)
    MESHES = ["m1", "m2", "m3"]
    SEEDS = [1, 2, 3]
    PATHS = list(range(4))

    def test_ratio_half_gives_a_pass_row(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 200, 20261109)
        self.assertAlmostEqual(row["median_ratio_vs_every"], 0.5)
        self.assertEqual(row["ci_lower_vs_every"], row["ci_upper_vs_every"])
        verdict = Q.GATE_SPEC.evaluate(Q.gate_rows_to_decision_input([row]), expected=1)
        self.assertEqual(verdict.verdict, "FAIL")          # 0.5 is not < 0.5
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.4)
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 200, 20261109)
        self.assertEqual(Q.GATE_SPEC.evaluate(Q.gate_rows_to_decision_input([row]), expected=1).verdict, "PASS")

    def test_worst_seed_is_the_one_counted(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.2)
        for r in rows:
            if r["arm"] == "onion" and r["seed"] == 3 and r["mesh"] == "m1":
                r["ns"] = 10.0 * 0.9
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 100, 20261109)
        self.assertAlmostEqual(row["median_ratio_vs_every"], 0.2)   # m1 counts 0.9 (worst seed), m2 and m3 0.2
        self.assertLess(row["median_ratio_vs_every"], 0.5)

    def test_fidelity_share_is_the_lowest_combination(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5, fidelity=0.5)
        share = Q.fidelity_share(rows, "onion", self.MESHES, self.SEEDS)
        self.assertLess(share, 0.97)

    def test_aa_control_passes_on_identical_arms(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
        aa = Q.aa_control(rows, self.MESHES, self.SEEDS, self.PATHS, 100, 20261109)
        self.assertTrue(aa["ok"])
        self.assertAlmostEqual(aa["ratio"], 1.0)

    def test_missing_combination_is_refused(self):
        rows = [r for r in _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
                if not (r["arm"] == "onion" and r["mesh"] == "m3" and r["seed"] == 3)]
        with self.assertRaises(ValueError):
            Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 50, 20261109)

    def test_unearned_when_cheaper_arm_matches_fidelity(self):
        self.assertIn("at least as fast", Q.unearned_reason(0.4, 0.3, 0.99, "bucket"))
        self.assertEqual(Q.unearned_reason(0.4, 0.3, 0.5, "bucket"), "")
        self.assertEqual(Q.unearned_reason(0.4, 0.5, 0.99, "bucket"), "")


class TestFlowAndLint(unittest.TestCase):
    def test_stage_names_follow_the_plan(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        tree = ast.parse(text)
        names = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
        self.assertIn("PIPE", names)
        for stage in ("source", "tool", "anchors", "envelopes", "paths", "reference", "guard", "timing", "score", "summary"):
            self.assertIn(f'"{stage}"', text, f"stage {stage} missing")

    def test_no_module_end_alias_in_run_flow(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
                self.fail(f"module-level alias at line {node.lineno}")

    def test_only_one_stage_decides(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertEqual(text.count("ctx.decide_gate("), 1)
        self.assertNotIn("ctx.decide(", text)

    def test_random_draws_only_in_split_or_train_functions(self):
        violations = check_files([CORE, RUN_FLOW])
        self.assertEqual([(str(v.path.name), v.line, v.rule) for v in violations], [])

    def test_random_calls_sit_in_split_functions(self):
        tree = ast.parse(CORE.read_text(encoding="utf-8"))
        for fn in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
            calls = [n for n in ast.walk(fn) if isinstance(n, ast.Attribute) and ast.unparse(n).startswith("np.random")]
            if calls:
                self.assertTrue(fn.name.startswith(("split_", "train_")), f"{fn.name} draws random numbers")

    def test_launcher_checks_integrity_and_returns_the_exit_code(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("check_integrity.bat", text)
        self.assertIn('"%NOSP_PY%" "%~dp0scripts\\run_flow.py" %*', text)
        self.assertIn("exit /b %errorlevel%", text)

    def test_readme_states_the_proposed_gate(self):
        text = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertIn("PROPOSED", text)
        self.assertIn(Q.GATE, text)


if __name__ == "__main__":
    unittest.main()
