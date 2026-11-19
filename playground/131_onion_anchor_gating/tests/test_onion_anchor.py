"""
Idea 131 (onion anchor gating): pure unit tests of the core (the gate and its GateSpec, the anchor lattice, the bins and lookup,
the probe rays and their first-failure radii, the engine's conformal bound, the envelope, the serve decision, the guard, the
answer decode and its hash, the files the tool reads, the replay, the paths, the bootstrap, the A/A control, the unearned rule),
and text checks of the flow, the host module, the config, the launcher, the C++ tool and the rule-9 lint. No network, no real
training. TestBuiltTool (2026-11-18) runs the built tool's --self-check (the GPU path against the plain C++ path) when the tool
is built, else it is skipped. TestDeviceAnswers (2026-11-18) needs torch, onnx and onnxruntime (skipped without them) and uses CUDA
when present: it checks that the build-time device answers equal the CPU session's. Plan: .ignore/implementation/plan_onion_anchor_gating.md.
"""
from __future__ import annotations

import ast
import json
import math
import struct
import subprocess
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
HOST = IDEA / "scripts" / "onion_host_answers.py"
CPP = IDEA / "cpp" / "src" / "nosp_x131_onion_anchor.cpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
TOOL = IDEA.parents[1] / CFG["tool"]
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
                        rows.append({"network": net, "mesh": m, "seed": s, "path": p, "arm": "anchors",
                                     "ns": 10.0 * onion_scale, "match": 1 if t % 2 == 0 or fidelity >= 1.0 else 0})
    return rows


class TestGate(unittest.TestCase):
    def test_plan_gate_is_verbatim_and_owner_rewording_applies(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        self.assertIn(Q.GATE_PLAN, PLAN.read_text(encoding="utf-8"))
        self.assertNotIn("three speeds", Q.GATE)
        self.assertNotIn("retention rho", Q.GATE)
        self.assertIn("the same split picked on >= 97 % of frames", Q.GATE)
        self.assertIn("one camera speed", Q.GATE)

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


class TestConfigAndPins(unittest.TestCase):
    HEX_OK = ("", None)

    def _is_pin(self, v):
        return v == "" or (len(v) == 64 and set(v) <= HEX)

    def test_pins_are_empty_or_sha256(self):
        values = [CFG["tool_sha256"]]
        for net in CFG["networks"].values():
            values += [net["state_sha256"]]
            if "norm_stats_sha256" in net:
                values += [net["norm_stats_sha256"]]
            for mode in ("quick",):
                if mode in net:
                    values += [net[mode]["state_sha256"]] + [net[mode].get("norm_stats_sha256", "")]
        for v in values:
            self.assertTrue(self._is_pin(v), f"bad pin {v!r}")

    def test_idea_scripts_are_not_pinned(self):
        self.assertEqual(CFG["pins"], {})

    def test_no_empty_source_roots(self):
        for net in CFG["networks"].values():
            self.assertTrue(net["state"].startswith("playground/_output/"))
            self.assertTrue(net["quick"]["state"].startswith("playground/_output/"))

    def test_shell_and_engine_rule_parameters(self):
        self.assertLessEqual(CFG["alpha"], 0.03)
        self.assertGreaterEqual(CFG["rays_per_bin"], 33)
        self.assertEqual(CFG["directions"], 32)
        self.assertEqual(CFG["bins"], 16)
        self.assertEqual(CFG["shell_factors"], [0.4, 0.6, 1.0, 2.0, 4.0, 8.0])

    def test_occlusion_network_is_idea_136s(self):
        nc = CFG["networks"]["occlusion_100"]
        self.assertEqual(nc["idea"], "136_occlusion_node_pruning_cap_usable")
        for block in (nc, nc["quick"]):
            self.assertIn("136_occlusion_node_pruning_cap_usable", block["state"])
            self.assertIn("136_occlusion_node_pruning_cap_usable", block["tree_pattern"])
            self.assertTrue(block["state"].startswith(block["run_root"]))
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('trained.get("onnx")', text)
        self.assertIn('job["train_seed"]', text)

    def test_build_threads_and_gpu_run_time_settings(self):
        self.assertEqual(CFG["build_threads"], 8)
        self.assertNotIn("thread_candidates", CFG)          # no CPU session in the timed tool
        self.assertIn("RTX", CFG["gpu_required"])
        self.assertGreater(CFG["tool_vs_build_differ_max"], 0.0)
        self.assertLessEqual(CFG["tool_vs_build_differ_max"], 0.01)
        self.assertNotIn("gpu_cpu_differ_max", CFG)
        self.assertEqual(CFG["cpu_sample_poses"], 64)
        self.assertEqual(CFG["empty_windows"], 200)
        self.assertGreaterEqual(CFG["inner"], 1)
        self.assertGreaterEqual(CFG["quick_inner"], 1)
        self.assertIn("2026-11-18", (IDEA / "README.md").read_text(encoding="utf-8"))
        self.assertGreaterEqual(CFG["probe_batch_poses"], 10240)

    def test_rework_is_logged(self):
        self.assertIn("2026-11-16", (IDEA / "README.md").read_text(encoding="utf-8"))
        self.assertIn("2026-11-16", PLAN.read_text(encoding="utf-8"))

    def test_seeds_are_per_network(self):
        self.assertEqual(CFG["networks"]["classifier_56"]["seeds"], [1337, 7, 42])
        self.assertEqual(CFG["networks"]["classifier_56"]["meshes"], ["bunny"])
        self.assertEqual(CFG["networks"]["occlusion_100"]["seeds"], [1337, 2024, 7])
        self.assertEqual(len(CFG["networks"]["occlusion_100"]["meshes"]), 9)

    def test_106_uses_only_its_trained_shells(self):
        self.assertEqual(CFG["networks"]["tiled_106"]["shells"], [2.0, 4.0, 8.0])


class TestLattice(unittest.TestCase):
    def setUp(self):
        self.centre = np.array([0.3, -1.0, 2.0])
        self.r0 = 1.7
        self.lat = Q.anchor_lattice(self.centre, self.r0)

    def test_192_anchors_on_six_shells(self):
        self.assertEqual(self.lat["pos"].shape, (192, 3))
        self.assertEqual(np.bincount(self.lat["shell"]).tolist(), [32] * 6)

    def test_three_shell_lattice_for_106(self):
        lat = Q.anchor_lattice(self.centre, self.r0, shells=(2.0, 4.0, 8.0))
        self.assertEqual(lat["pos"].shape, (96, 3))

    def test_shell_radii_are_the_factors(self):
        d = np.linalg.norm(self.lat["pos"] - self.centre, axis=1) / self.r0
        np.testing.assert_allclose(d, np.asarray(Q.SHELL_FACTORS)[self.lat["shell"]], rtol=1e-12)

    def test_views_point_at_the_centre(self):
        to_centre = self.centre - self.lat["pos"]
        to_centre /= np.linalg.norm(to_centre, axis=1, keepdims=True)
        np.testing.assert_allclose(self.lat["view"], to_centre, atol=1e-12)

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


class TestConformalAndRays(unittest.TestCase):
    def test_bound_matches_the_engine_rule(self):
        # engine: k = ceil((n+1)(1-alpha)); bound = sorted[n-k] (the (n-k+1)-th smallest)
        radii = np.arange(1.0, 41.0)
        bound, ok, n, k = Q.conformal_lower_bound(radii, 0.03)
        self.assertTrue(ok)
        self.assertEqual((n, k), (40, 40))
        self.assertEqual(bound, 1.0)

    def test_too_few_samples_is_not_ok(self):
        bound, ok, n, k = Q.conformal_lower_bound(np.arange(1.0, 21.0), 0.03)
        self.assertFalse(ok)
        self.assertEqual(bound, 0.0)
        self.assertEqual(k, 21)

    def test_rays_need_at_least_33_per_bin(self):
        self.assertEqual(Q.conformal_rank(33), 33)  # ceil(34 * 0.97) = 33 <= 33
        self.assertGreater(Q.conformal_rank(32), 32)

    def test_ray_first_fail(self):
        steps = np.array([0.1, 0.2, 0.3, 0.4])
        ok = np.array([[True, True, True, True],     # all good: largest step
                       [True, True, False, True],    # first bad at step 3: radius 0.2
                       [False, True, True, True]])   # first bad at step 1: radius 0
        np.testing.assert_allclose(Q.ray_first_fail(ok, steps), [0.4, 0.2, 0.0])

    def test_probe_rays_sit_in_their_bins(self):
        rays = Q.split_probe_rays(40, 5)
        self.assertEqual(rays["dirs"].shape, (16 * 40, 3))
        np.testing.assert_array_equal(Q.azimuth_bin(rays["dirs"]), rays["bins"])
        np.testing.assert_allclose(np.linalg.norm(rays["dirs"], axis=1), 1.0, atol=1e-9)

    def test_probe_rays_are_deterministic(self):
        a, b = Q.split_probe_rays(8, 9), Q.split_probe_rays(8, 9)
        np.testing.assert_array_equal(a["dirs"], b["dirs"])


class TestEnvelope(unittest.TestCase):
    def _samples(self, n=40, bad_from=None):
        """Radii: 1..n per bin; angles: 1..n per bin; bins all 0 (one bin) for the basic checks."""
        radii = np.arange(1.0, n + 1.0)
        angles = np.arange(1.0, n + 1.0) * 0.5
        bins = np.zeros(n, np.int64)
        return radii, angles, bins

    def test_calibrated_bin_takes_the_conformal_bound(self):
        radii, angles, bins = self._samples()
        env = Q.envelope_from_ray_samples(bins, radii, angles, 0.03)
        self.assertTrue(env["calibrated"][0])
        self.assertEqual(env["r"][0], 1.0)            # the (n-k+1)-th smallest with n = 40, k = 40
        self.assertEqual(env["beta"][0], 0.5)
        self.assertFalse(env["calibrated"][1])        # an empty bin is uncalibrated

    def test_too_few_rays_leaves_the_bin_uncalibrated(self):
        radii, angles, bins = self._samples(n=20)
        env = Q.envelope_from_ray_samples(bins, radii, angles, 0.03)
        self.assertFalse(env["calibrated"].any())
        self.assertTrue(np.all(env["r"] == 0.0))

    def test_serve_is_inclusive_and_bin_local(self):
        env = {"r": np.full(Q.BINS, 0.5), "beta": np.full(Q.BINS, 10.0), "calibrated": np.ones(Q.BINS, bool)}
        self.assertTrue(Q.serves(env, 0.5, 10.0, 3))
        self.assertFalse(Q.serves(env, 0.5 + 1e-6, 0.0, 3))
        self.assertFalse(Q.serves(env, 0.0, 10.0 + 1e-6, 3))
        dead = {"r": np.zeros(Q.BINS), "beta": np.zeros(Q.BINS), "calibrated": np.zeros(Q.BINS, bool)}
        self.assertFalse(Q.serves(dead, 0.0, 0.0, 5))

    def test_anchor_itself_is_a_hit_when_calibrated(self):
        lat = Q.anchor_lattice([0.0, 0.0, 0.0], 1.0)
        env = {"r": np.full(Q.BINS, 0.1), "beta": np.full(Q.BINS, 1.0), "calibrated": np.ones(Q.BINS, bool)}
        hit, dist, angle = Q.reuse_decision(env, lat["pos"][0], lat["view"][0], lat["pos"][0], lat["view"][0], 1.0)
        self.assertEqual((dist, angle), (0.0, 0.0))
        self.assertTrue(hit)

    def test_isotropic_variant_uses_the_smallest_calibrated_bounds(self):
        cal = np.zeros((1, Q.BINS), bool)
        cal[0, [2, 5]] = True
        r = np.zeros((1, Q.BINS))
        r[0, 2], r[0, 5] = 0.7, 0.3
        b = np.zeros((1, Q.BINS))
        b[0, 2], b[0, 5] = 9.0, 4.0
        iso = Q.isotropic_envelope({"r": r, "beta": b, "calibrated": cal})
        self.assertTrue(iso["calibrated"].all())
        self.assertTrue(np.all(iso["r"] == 0.3))
        self.assertTrue(np.all(iso["beta"] == 4.0))


class TestGuard(unittest.TestCase):
    def test_inclusive_range_is_ok(self):
        self.assertEqual(Q.guard_verdict(0.05, False)[0], "ok")
        self.assertEqual(Q.guard_verdict(0.995, False)[0], "ok")

    def test_never_or_always_serving_with_varying_answers_is_incomplete(self):
        self.assertEqual(Q.guard_verdict(0.049, False)[0], "incomplete")
        self.assertEqual(Q.guard_verdict(0.9951, False)[0], "incomplete")
        self.assertEqual(Q.guard_verdict(0.0, False)[0], "incomplete")

    def test_constant_host_answer_is_unearned_not_incomplete(self):
        status, text = Q.guard_verdict(1.0, True)
        self.assertEqual(status, "unearned")
        self.assertIn("constant", text)

    def test_nan_is_incomplete(self):
        self.assertEqual(Q.guard_verdict(float("nan"), False)[0], "incomplete")


class TestAnswers(unittest.TestCase):
    def test_argmax_is_one_byte(self):
        out = np.array([[0.1, 0.7, 0.2], [0.9, 0.0, 0.1]], np.float32)
        np.testing.assert_array_equal(Q.decode_answers("argmax", out).reshape(-1), [1, 0])

    def test_threshold_is_elementwise_and_inclusive(self):
        out = np.array([[0.5, 0.49, 0.9]], np.float32)
        np.testing.assert_array_equal(Q.decode_answers("threshold", out, tau=0.5), [[1, 0, 1]])

    def test_tree_walk_gives_the_drawn_mask(self):
        # node 0 root -> left 1 (leaf, group 0, removable), right 2 (leaf, group 1, not removable). The answer is the drawn
        # mask of idea 100's draw: a group is drawn when the walk keeps it or it is not removable (fixed 2026-11-16).
        tree = {"left": np.array([1, -1, -1]), "right": np.array([2, -1, -1]), "group": np.array([-1, 0, 1]),
                "removable": np.array([True, False])}
        out = np.array([[0.9, 0.9, 0.1]], np.float32)
        np.testing.assert_array_equal(Q.decode_answers("tree", out, tau=0.5, tree=tree), [[1, 1]])
        out_low = np.array([[0.9, 0.1, 0.1]], np.float32)            # the removable leaf is dropped
        np.testing.assert_array_equal(Q.decode_answers("tree", out_low, tau=0.5, tree=tree), [[0, 1]])
        out_root = np.array([[0.1, 0.9, 0.9]], np.float32)           # the root drops everything removable
        np.testing.assert_array_equal(Q.decode_answers("tree", out_root, tau=0.5, tree=tree), [[0, 1]])

    def test_batched_tree_decode_equals_the_stack_walk(self):
        rng = np.random.default_rng(5)
        for trial in range(5):
            # a random breadth-first binary tree: each inner node gets two children with larger ids
            left, right, group = [-1], [-1], [-1]
            frontier, g = [0], 0
            while frontier and len(left) < 61:
                node = frontier.pop(0)
                if rng.uniform() < 0.8 or node == 0:
                    a, b = len(left), len(left) + 1
                    left[node], right[node] = a, b
                    left += [-1, -1]
                    right += [-1, -1]
                    group += [-1, -1]
                    frontier += [a, b]
            for n in range(len(left)):
                if left[n] < 0:
                    group[n] = g
                    g += 1
            tree = {"left": np.array(left), "right": np.array(right), "group": np.array(group),
                    "removable": rng.uniform(size=g) < 0.7}
            out = rng.uniform(size=(200, len(left))).astype(np.float32)
            tau = float(np.float32(0.3 + 0.1 * trial))
            np.testing.assert_array_equal(Q.decode_answers("tree", out, tau=tau, tree=tree),
                                          Q.decode_tree_walk_reference(out, tau, tree))

    def test_fnv1a_matches_the_known_value(self):
        self.assertEqual(Q.fnv1a64(np.frombuffer(b"a", np.uint8)), 0xAF63DC4C8601EC8C)
        self.assertEqual(Q.fnv1a64(np.zeros(0, np.uint8)), 0xCBF29CE484222325)

    def test_mismatch_share(self):
        a = np.array([[1, 2, 3, 4]], np.uint8)
        b = np.array([[1, 2, 3, 5]], np.uint8)
        np.testing.assert_allclose(Q.mismatch_share(a, b), [0.25])


class TestFilesForTheTool(unittest.TestCase):
    def test_envelope_file_layout_matches_the_reader(self):
        a, s = 2 * 32, 2
        shells = np.array([1.0, 2.0])
        dirs = Q.fibonacci_directions()
        apos = np.zeros((a, 3))
        aview = np.tile([0.0, 0.0, 1.0], (a, 1))
        env = {"r": np.ones((a, 16)), "beta": np.ones((a, 16)), "calibrated": np.ones((a, 16), bool)}
        blob = Q.pack_envelope([0, 0, 0], 2.0, shells, dirs, apos, aview, env, list(range(a)))
        self.assertEqual(blob[:8], Q.ENVELOPE_MAGIC)
        self.assertEqual(Q.ENVELOPE_MAGIC, b"X131ENV2")
        self.assertEqual(struct.unpack_from("<4I", blob, 8), (a, s, 32, 16))
        centre_r0 = struct.unpack_from("<4d", blob, 24)
        self.assertEqual(centre_r0, (0.0, 0.0, 0.0, 2.0))
        v1 = 8 + 16 + 32 + 8 * s + 8 * 32 * 3 + 8 * a * 3 * 2 + 8 * a * 16 * 2 + a * 16 + 8 * a
        lookup = 8 * (s - 1) + 8 * a * 3 + 8 * a * 16 * 2 + 8 * 8 * 2
        self.assertEqual(len(blob), v1 + lookup)
        # the first lookup constant is the squared shell cut: (1 x 2) x 2 x 2 = 8
        self.assertEqual(struct.unpack_from("<d", blob, v1)[0], 8.0)

    def test_tree_file_layout(self):
        blob = Q.pack_tree([1, -1, -1], [2, -1, -1], [-1, 0, 1], [False, True])
        self.assertEqual(blob[:8], Q.TREE_MAGIC)
        self.assertEqual(struct.unpack_from("<2I", blob, 8), (3, 2))
        self.assertEqual(len(blob), 8 + 8 + 3 * 4 * 3 + 2)

    def test_network_file_layout(self):
        w0 = np.arange(6, dtype=np.float32).reshape(2, 3)          # 3 -> 2
        w1 = np.arange(8, dtype=np.float32).reshape(4, 2)          # 2 -> 4
        blob = Q.pack_network([(w0, np.array([1, 2], np.float32)), (w1, np.zeros(4, np.float32))], sigmoid=True)
        self.assertEqual(blob[:8], b"X131NET1")
        self.assertEqual(struct.unpack_from("<6I", blob, 8), (2, 1, 3, 2, 2, 4))
        self.assertEqual(len(blob), 8 + 24 + 4 * (6 + 2 + 8 + 4))
        self.assertEqual(struct.unpack_from("<6f", blob, 32), (0.0, 1.0, 2.0, 3.0, 4.0, 5.0))   # W row-major
        self.assertEqual(struct.unpack_from("<2f", blob, 56), (1.0, 2.0))                       # then b
        with self.assertRaises(ValueError):
            Q.pack_network([(w0, np.zeros(2, np.float32)), (w0, np.zeros(2, np.float32))], sigmoid=False)
        with self.assertRaises(ValueError):
            Q.pack_network([], sigmoid=False)

    def test_byte_table_layout(self):
        table = np.array([[1, 0, 1], [0, 0, 1]], np.uint8)
        blob = Q.pack_byte_table(Q.ANSWERS_MAGIC, table)
        self.assertEqual(blob[:8], b"X131ANS1")
        self.assertEqual(struct.unpack_from("<2I", blob, 8), (2, 3))
        self.assertEqual(blob[16:], bytes([1, 0, 1, 0, 0, 1]))
        self.assertEqual(Q.REFERENCE_MAGIC, b"X131REF1")
        with self.assertRaises(ValueError):
            Q.pack_byte_table(Q.ANSWERS_MAGIC, np.zeros(3, np.uint8))

    def test_replay_matches_the_decision(self):
        lat = Q.anchor_lattice([0.0, 0.0, 0.0], 1.0, shells=(1.0,))
        env = {"centre": np.zeros(3), "r0": 1.0, "shells": np.array([1.0]), "dirs": lat["dirs"], "apos": lat["pos"],
               "aview": lat["view"], "r": np.full((32, 16), 0.2), "beta": np.full((32, 16), 5.0),
               "calibrated": np.ones((32, 16), bool)}
        poses = np.concatenate([lat["pos"][:3], lat["view"][:3]], axis=1)
        anchor, hit = Q.replay_decisions(env, poses)
        np.testing.assert_array_equal(anchor, [0, 1, 2])
        self.assertTrue(hit.all())


def _random_env(seed, shells=(0.4, 0.6, 1.0, 2.0, 4.0, 8.0), centre=(0.3, -1.0, 2.0), r0=1.7):
    rng = np.random.default_rng(seed)
    lat = Q.anchor_lattice(centre, r0, shells=shells)
    a = lat["pos"].shape[0]
    return {"centre": np.asarray(centre, float), "r0": r0, "shells": np.asarray(shells, float), "dirs": lat["dirs"],
            "apos": lat["pos"], "aview": lat["view"], "r": rng.uniform(0.0, 0.6, (a, 16)),
            "beta": rng.uniform(0.0, 25.0, (a, 16)), "calibrated": rng.uniform(size=(a, 16)) < 0.8}


def _random_poses(env, n, seed):
    """Half near an anchor (offset up to 0.4 R0 per axis, view jittered), half anywhere between 0.2 and 12 R0."""
    rng = np.random.default_rng(seed)
    out = np.zeros((n, 6))
    for i in range(n):
        if i % 2 == 0:
            a = int(rng.integers(0, env["apos"].shape[0]))
            out[i, :3] = env["apos"][a] + 0.4 * env["r0"] * rng.uniform(-1, 1, 3)
            out[i, 3:] = env["aview"][a] + 0.2 * rng.uniform(-1, 1, 3)
        else:
            d = rng.normal(size=3)
            d /= np.linalg.norm(d)
            out[i, :3] = env["centre"] + math.exp(rng.uniform(math.log(0.2), math.log(12.0))) * env["r0"] * d
            out[i, 3:] = rng.uniform(-1, 1, 3)
    return out


class TestFastLookup(unittest.TestCase):
    """2026-11-16 (owner request): the per-frame lookup with build-time constants equals the original rule."""

    def test_fast_lookup_equals_the_reference_rule(self):
        env = _random_env(3)
        poses = _random_poses(env, 4000, 4)
        a_fast, h_fast = Q.replay_decisions(env, poses)
        a_ref, h_ref = Q.replay_decisions_reference(env, poses)
        np.testing.assert_array_equal(a_fast, a_ref)
        np.testing.assert_array_equal(h_fast, h_ref)
        self.assertGreater(h_fast.mean(), 0.02)          # the envelope test is exercised, not trivially false
        self.assertLess(h_fast.mean(), 0.98)

    def test_fast_lookup_on_the_three_shell_lattice(self):
        env = _random_env(8, shells=(2.0, 4.0, 8.0))
        poses = _random_poses(env, 1000, 9)
        np.testing.assert_array_equal(Q.replay_decisions(env, poses)[0], Q.replay_decisions_reference(env, poses)[0])

    def test_fast_azimuth_bin_equals_atan2(self):
        edges = Q.lookup_tables([0, 0, 0], 1.0, [1.0], np.array([[0.0, 0.0, 1.0]] * 32),
                                {"r": np.ones((32, 16)), "beta": np.ones((32, 16))})["edges"]
        rng = np.random.default_rng(11)
        for x, z in rng.normal(size=(5000, 2)):
            self.assertEqual(Q.azimuth_bin_fast(float(x), float(z), edges), int(Q.azimuth_bin(np.array([x, 0.0, z]))))
        for x, z in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0), (0.0, 0.0), (-1.0, -0.0)):
            self.assertEqual(Q.azimuth_bin_fast(x, z, edges), int(Q.azimuth_bin(np.array([x, 0.0, z]))), (x, z))

    def test_anchor_itself_is_located_and_the_centre_is_not(self):
        env = _random_env(1)
        t = Q.lookup_tables(env["centre"], env["r0"], env["shells"], env["aview"], env)
        for i in range(env["apos"].shape[0]):
            self.assertEqual(Q.locate_fast(env["apos"][i], env["centre"], env["dirs"], t["cut2"]), i)
        self.assertEqual(Q.locate_fast(env["centre"], env["centre"], env["dirs"], t["cut2"]), -1)

    def test_shell_cut_is_the_log_midpoint(self):
        t = Q.lookup_tables([0, 0, 0], 2.0, [1.0, 4.0], np.array([[0.0, 0.0, 1.0]] * 64),
                            {"r": np.ones((64, 16)), "beta": np.ones((64, 16))})
        self.assertEqual(t["cut2"].tolist(), [16.0])      # sqrt(1 x 4) x 2 = 4, squared
        np.testing.assert_allclose(t["cosb"], math.cos(math.radians(1.0)))
        np.testing.assert_allclose(t["r2"], 4.0)

    def test_shells_must_increase(self):
        with self.assertRaises(ValueError):
            Q.lookup_tables([0, 0, 0], 1.0, [2.0, 1.0], np.ones((64, 3)), {"r": np.ones((64, 16)), "beta": np.ones((64, 16))})


class TestCostCheckAndEstimate(unittest.TestCase):
    def test_cost_breakdown_counts_lookup_and_network_passes(self):
        rows = []
        for f in range(10):
            rows.append({"arm": "every", "ns": 1000.0, "check_ns": 0.0, "recompute": 1})
            miss = f < 2
            rows.append({"arm": "anchors", "ns": 1020.0 if miss else 20.0, "check_ns": 20.0, "recompute": int(miss)})
        c = Q.cost_breakdown(rows, "anchors")
        self.assertAlmostEqual(c["lookup_ns_per_frame"], 20.0)
        self.assertAlmostEqual(c["miss_inference_ns_per_frame"], 200.0)
        self.assertAlmostEqual(c["total_ns_per_frame"], 220.0)
        self.assertAlmostEqual(c["ratio_vs_every"], 0.22)
        self.assertAlmostEqual(c["hit_share"], 0.8)
        self.assertAlmostEqual(c["miss_share"], 0.2)
        self.assertAlmostEqual(c["lookup_share_of_every"], 0.02)
        self.assertEqual((c["p50"], c["p95"], c["p99"]), (20.0, 1020.0, 1020.0))

    def test_quantiles_are_nearest_rank(self):
        q = Q.quantiles_ns(range(1, 101))
        self.assertEqual((q["p50"], q["p95"], q["p99"]), (50.0, 95.0, 99.0))
        self.assertEqual(Q.quantiles_ns([7.0])["p99"], 7.0)
        with self.assertRaises(ValueError):
            Q.quantiles_ns([])

    def test_build_check_counts_frames_and_cells(self):
        rows = [{"arm": "every", "diff_vs_build": "0", "cells": "100"}, {"arm": "every", "diff_vs_build": "3", "cells": "100"},
                {"arm": "anchors", "diff_vs_build": "50", "cells": "100"}]
        c = Q.build_check(rows, "every")
        self.assertEqual((c["frames"], c["frames_differ"], c["cells"], c["cells_differ"]), (2, 1, 200, 3))
        self.assertAlmostEqual(c["frames_differ_share"], 0.5)
        self.assertAlmostEqual(c["cells_differ_share"], 0.015)
        with self.assertRaises(ValueError):
            Q.build_check([{"arm": "every", "diff_vs_build": "-1", "cells": "100"}], "every")     # no --ref
        with self.assertRaises(ValueError):
            Q.build_check(rows, "nearest")

    def test_stage_rows_count_poses_and_feature_rows(self):
        jobs = [{"net": "a", "rows": 1, "shells": [1.0] * 6}, {"net": "b", "rows": 256, "shells": [1.0] * 3},
                {"net": "b", "rows": 256, "shells": [1.0] * 3}]
        cfg = {"rays_per_bin": 40, "probe_steps": 8}
        r = Q.stage_rows(jobs, cfg, frames=240, paths=8, cal_paths=4, repeats=20, warmup=5, inner=4, arms=6)
        self.assertEqual(r["anchors"]["a"], {"jobs": 1, "poses": 192, "feature_rows": 192})
        self.assertEqual(r["envelopes"]["a"]["poses"], 192 * 2 * 40 * 16 * 8)
        self.assertEqual(r["envelopes"]["b"], {"jobs": 2, "poses": 2 * 96 * 10240, "feature_rows": 2 * 96 * 10240 * 256})
        self.assertEqual(r["reference"]["b"]["poses"], 2 * 1920)
        self.assertEqual(r["guard"]["a"]["poses"], 960)
        self.assertEqual(r["timing"]["a"]["poses"], 1920 * 6 * (25 * 4 + 1))

    def test_estimate_scales_the_quick_rate_and_never_guesses(self):
        rows = {"envelopes": {"a": {"jobs": 3, "poses": 10, "feature_rows": 1000}, "b": {"jobs": 1, "poses": 1, "feature_rows": 5}}}
        rate = Q.job_rate(seconds=12.0, feature_rows=100, work_seconds=10.0)
        self.assertAlmostEqual(rate["per_row_s"], 0.1)
        self.assertAlmostEqual(rate["per_job_s"], 2.0)
        est = Q.estimate_seconds(rows, {"envelopes": {"a": rate}})
        self.assertAlmostEqual(est["stages"]["envelopes"]["a"]["seconds"], 3 * 2.0 + 1000 * 0.1)
        self.assertIsNone(est["stages"]["envelopes"]["b"]["seconds"])
        self.assertEqual(est["unknown"], ["envelopes/b"])
        self.assertAlmostEqual(est["total_s"], 106.0)
        with self.assertRaises(ValueError):
            Q.job_rate(1.0, 0, 1.0)

    def test_build_blocks_bound_the_outputs(self):
        import onion_host_answers as OH
        self.assertEqual(OH.block_poses(1, 153), 65536)
        self.assertEqual(OH.block_poses(1, 2927), (16 * 1024 * 1024) // 2927)
        self.assertEqual(OH.block_poses(256, 128), 256)
        self.assertEqual(OH.block_poses(1, 10 ** 9), 1)


def _have(*names):
    import importlib.util
    return all(importlib.util.find_spec(n) is not None for n in names)


def _write_mlp(path, widths, seed, sigmoid, scale=1.0):
    """A small random Gemm/Relu MLP as an ONNX file (tests only). widths = [in, hidden..., out]."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    rng = np.random.default_rng(seed)
    nodes, inits, cur = [], [], "x"
    for i in range(len(widths) - 1):
        w = (rng.standard_normal((widths[i + 1], widths[i])) * scale).astype(np.float32)
        b = rng.standard_normal(widths[i + 1]).astype(np.float32)
        inits += [numpy_helper.from_array(w, f"w{i}"), numpy_helper.from_array(b, f"b{i}")]
        nodes.append(helper.make_node("Gemm", [cur, f"w{i}", f"b{i}"], [f"g{i}"], alpha=1.0, beta=1.0, transB=1))
        cur = f"g{i}"
        if i < len(widths) - 2:
            nodes.append(helper.make_node("Relu", [cur], [f"r{i}"]))
            cur = f"r{i}"
    if sigmoid:
        nodes.append(helper.make_node("Sigmoid", [cur], ["s"]))
        cur = "s"
    graph = helper.make_graph(nodes, "mlp", [helper.make_tensor_value_info("x", TensorProto.FLOAT, ["n", widths[0]])],
                              [helper.make_tensor_value_info(cur, TensorProto.FLOAT, ["n", widths[-1]])], inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.save(model, str(path))


@unittest.skipUnless(_have("torch", "onnx", "onnxruntime"), "needs torch, onnx and onnxruntime")
class TestDeviceAnswers(unittest.TestCase):
    """The build-time device path (CUDA when present) gives the CPU session's answers, byte for byte."""

    def setUp(self):
        import os
        import tempfile
        import torch
        import onion_host_answers as OH
        self.OH = OH
        self._env = os.environ.get("NOSP_ALLOW_CPU_TRAIN")
        if not torch.cuda.is_available():
            os.environ["NOSP_ALLOW_CPU_TRAIN"] = "1"       # tests may run without a GPU
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        rng = np.random.default_rng(5)
        self.pos = rng.standard_normal((3000, 3)) * 2.0
        self.view = rng.standard_normal((3000, 3))

    def tearDown(self):
        import os
        if self._env is None:
            os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
        else:
            os.environ["NOSP_ALLOW_CPU_TRAIN"] = self._env
        self._tmp.cleanup()

    def _host(self, decode, widths, sigmoid, rows=1, tau=None, tree=None, scale=1.0, **extra):
        OH = self.OH
        path = self.tmp / f"{decode}.onnx"
        _write_mlp(path, widths, 11, sigmoid, scale)
        session = OH._session(path, 2)
        in_dim = widths[0]

        def featurise(pos, view):
            base = np.concatenate([pos, view, np.ones((pos.shape[0], 1))], axis=1)[:, :in_dim].astype(np.float32)
            feats = np.repeat(base[:, None, :], rows, axis=1)
            if rows > 1:
                feats[:, :, 4] = np.linspace(0.0, 1.0, rows, dtype=np.float32)[None, :]
            return feats
        return OH.Host("t", "m", 1, session, "x", session.get_outputs()[0].name, in_dim=in_dim, rows=rows, decode=decode,
                       featurise=featurise, tau=tau, tree=tree, out_dim=widths[-1], onnx_path=path, **extra)

    def _check(self, host):
        cpu = host.answers_cpu(self.pos, self.view)
        dev = host.answers(self.pos, self.view)
        self.assertEqual(dev.dtype, np.uint8)
        self.assertEqual(dev.shape, cpu.shape)
        # The device answers follow the tool's rule (no CPU recheck): they agree with ONNX Runtime except at a few cells
        # that sit on a threshold (the sampled report of the flow counts them).
        self.assertLessEqual(float((dev != cpu).mean()), 1e-3)
        report = host.cpu_sample_check(self.pos[:200], self.view[:200], dev[:200])
        self.assertEqual(report["cells"], dev[:200].size)
        ref = dev[:7]                                   # the probes are compared with the device's own stored answers
        idx = np.arange(self.pos.shape[0]) % 7
        share = host.mismatch_vs(self.pos, self.view, ref, idx)
        self.assertTrue(np.array_equal(share, Q.mismatch_share(dev, ref[idx])))
        self.assertIn(host.stats["device"], ("cuda", "cpu"))
        self.assertEqual(host.stats["poses"], 2 * self.pos.shape[0])
        return host

    def test_argmax_equals_cpu(self):
        self._check(self._host("argmax", [7, 24, 24, 9], sigmoid=False))

    def test_threshold_follows_the_tools_rule_at_a_small_tau(self):
        # 1.5e-5: the zone where ONNX Runtime's Sigmoid is not monotone. The device decides on the value before the Sigmoid
        # against logit(tau), as the tool does, so no row goes to the CPU (no recheck).
        for tau, scale in ((0.3, 0.3), (1.5e-5, 1.5)):
            host = self._check(self._host("threshold", [7, 32, 32, 16], sigmoid=True, tau=tau, scale=scale))
            self.assertNotIn("recheck_rows", host.stats)
            self.assertAlmostEqual(host.stats["cut"], math.log(float(np.float32(tau)) / (1 - float(np.float32(tau)))), places=4)

    def test_tiled_threshold_expands_features_on_the_device(self):
        rows = 6
        tile = np.zeros((rows, 7), np.float32)
        tile[:, 4] = np.linspace(0.0, 1.0, rows, dtype=np.float32)

        def pose_feats(pos, view):
            return np.concatenate([pos, view, np.ones((pos.shape[0], 1))], axis=1).astype(np.float32)
        host = self._host("threshold", [7, 32, 16], sigmoid=True, rows=rows, tau=0.4, pose_feats=pose_feats,
                          tile_feats=tile, tile_cols=(4,))
        self._check(host)
        self.assertEqual(host.answers(self.pos[:5], self.view[:5]).shape, (5, rows * 16))

    def test_tree_equals_cpu(self):
        inner, leaves, groups = 63, 64, 40
        left = np.array([2 * i + 1 if i < inner else -1 for i in range(inner + leaves)], np.int64)
        right = np.array([2 * i + 2 if i < inner else -1 for i in range(inner + leaves)], np.int64)
        group = np.array([-1] * inner + [i % groups for i in range(leaves)], np.int64)
        removable = np.random.default_rng(3).random(groups) < 0.7
        tree = {"left": left, "right": right, "group": group, "removable": removable}
        for tau in (0.2, 1.5e-5):
            host = self._check(self._host("tree", [7, 32, inner + leaves], sigmoid=True, tau=tau, tree=tree, scale=1.5))
            self.assertNotIn("recheck_rows", host.stats)

    def test_graph_that_is_not_a_plain_mlp_fails_loudly(self):
        import onnx
        from onnx import TensorProto, helper
        graph = helper.make_graph([helper.make_node("Tanh", ["x"], ["y"])], "g",
                                  [helper.make_tensor_value_info("x", TensorProto.FLOAT, ["n", 3])],
                                  [helper.make_tensor_value_info("y", TensorProto.FLOAT, ["n", 3])])
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
        onnx.save(model, str(self.tmp / "bad.onnx"))
        with self.assertRaises(ValueError):
            self.OH.read_mlp(self.tmp / "bad.onnx")

    def test_no_cuda_fails_loudly_unless_allowed(self):
        import os
        from unittest import mock
        import torch
        with mock.patch.object(torch.cuda, "is_available", return_value=False):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
                with self.assertRaises(self.OH.GpuRequired):
                    self.OH.pick_device()
                os.environ["NOSP_ALLOW_CPU_TRAIN"] = "1"
                self.assertEqual(self.OH.pick_device()["device"], "cpu")

    def test_tool_cut_is_logit_of_tau_with_the_edges(self):
        self.assertAlmostEqual(self.OH.tool_cut(0.25, True), math.log(0.25 / 0.75), places=6)
        self.assertEqual(self.OH.tool_cut(0.0, True), -math.inf)
        self.assertEqual(self.OH.tool_cut(1.5, True), math.inf)
        self.assertEqual(self.OH.tool_cut(0.25, False), float(np.float32(0.25)))

    def test_read_mlp_accepts_transb_zero_and_refuses_a_middle_sigmoid(self):
        import onnx
        from onnx import TensorProto, helper, numpy_helper
        rng = np.random.default_rng(4)
        w0 = rng.standard_normal((5, 6)).astype(np.float32)            # (in, out): transB 0
        b0 = rng.standard_normal(6).astype(np.float32)
        w1 = rng.standard_normal((3, 6)).astype(np.float32)            # (out, in): transB 1
        b1 = rng.standard_normal(3).astype(np.float32)
        inits = [numpy_helper.from_array(w0, "w0"), numpy_helper.from_array(b0, "b0"),
                 numpy_helper.from_array(w1, "w1"), numpy_helper.from_array(b1, "b1")]
        nodes = [helper.make_node("Gemm", ["x", "w0", "b0"], ["g0"], transB=0), helper.make_node("Relu", ["g0"], ["r0"]),
                 helper.make_node("Gemm", ["r0", "w1", "b1"], ["g1"], transB=1), helper.make_node("Sigmoid", ["g1"], ["y"])]
        graph = helper.make_graph(nodes, "g", [helper.make_tensor_value_info("x", TensorProto.FLOAT, ["n", 5])],
                                  [helper.make_tensor_value_info("y", TensorProto.FLOAT, ["n", 3])], inits)
        path = self.tmp / "mixed.onnx"
        onnx.save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)]), str(path))
        layers, sigmoid = self.OH.read_mlp(path)
        self.assertTrue(sigmoid)
        self.assertEqual([w.shape for w, _ in layers], [(6, 5), (3, 6)])
        x = rng.standard_normal((4, 5)).astype(np.float32)
        h = np.maximum(x @ w0 + b0, 0.0)
        want = 1.0 / (1.0 + np.exp(-(h @ w1.T + b1)))
        got = x
        for i, (w, b) in enumerate(layers):
            got = got @ w.T + b
            if i < len(layers) - 1:
                got = np.maximum(got, 0.0)
        np.testing.assert_allclose(1.0 / (1.0 + np.exp(-got)), want, rtol=1e-5, atol=1e-6)
        # a Sigmoid in the middle of the chain is refused, not skipped
        nodes_bad = [helper.make_node("Gemm", ["x", "w0", "b0"], ["g0"], transB=0),
                     helper.make_node("Sigmoid", ["g0"], ["s0"]),
                     helper.make_node("Relu", ["s0"], ["r0"]),
                     helper.make_node("Gemm", ["r0", "w1", "b1"], ["y"], transB=1)]
        bad = helper.make_graph(nodes_bad, "b", [helper.make_tensor_value_info("x", TensorProto.FLOAT, ["n", 5])],
                                [helper.make_tensor_value_info("y", TensorProto.FLOAT, ["n", 3])], inits)
        path_bad = self.tmp / "middle_sigmoid.onnx"
        onnx.save(helper.make_model(bad, opset_imports=[helper.make_opsetid("", 13)]), str(path_bad))
        with self.assertRaises(ValueError):
            self.OH.read_mlp(path_bad)

    def test_flow_uses_the_device_path_and_records_it(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("host.mismatch_vs(", text)
        self.assertEqual(text.count("OH.pick_device()"), 4)          # anchors, envelopes, reference, guard
        self.assertNotIn("recheck", HOST.read_text(encoding="utf-8").replace("no CPU recheck", ""))
        self.assertIn('"build_device": device', text)


class TestPathsAndBootstrap(unittest.TestCase):
    def test_camera_paths_shape_radius_and_clamp(self):
        out = Q.split_camera_paths([0, 0, 0], 2.0, 11, 3, 20, 0.03, 0.02, 60.0)
        self.assertEqual(out["pos"].shape, (3, 20, 3))
        r = np.linalg.norm(out["pos"], axis=2)
        np.testing.assert_allclose(r, 2.0, rtol=1e-9)
        self.assertLessEqual(np.max(np.abs(out["pos"][..., 1]) / r), math.sin(math.radians(60.0)) + 1e-9)
        np.testing.assert_allclose(np.linalg.norm(out["view"], axis=2), 1.0, atol=1e-9)

    def test_pitch_varies_along_a_path(self):
        out = Q.split_camera_paths([0, 0, 0], 2.0, 4, 2, 240, 0.03, 0.02, 60.0)
        pitch = np.degrees(np.arcsin(out["pos"][..., 1] / 2.0))
        self.assertTrue(np.all(pitch.std(axis=1) > 1.0))

    def test_camera_paths_are_deterministic_and_seeded(self):
        a = Q.split_camera_paths([0, 0, 0], 1.0, 7, 2, 30, 0.03, 0.02, 60.0)
        b = Q.split_camera_paths([0, 0, 0], 1.0, 7, 2, 30, 0.03, 0.02, 60.0)
        c = Q.split_camera_paths([0, 0, 0], 1.0, 8, 2, 30, 0.03, 0.02, 60.0)
        np.testing.assert_array_equal(a["pos"], b["pos"])
        self.assertFalse(np.array_equal(a["pos"], c["pos"]))

    def test_bootstrap_indices_are_path_ids_and_deterministic(self):
        a = Q.split_bootstrap_indices(8, 50, 20261109)
        self.assertEqual(a.shape, (50, 8))
        self.assertTrue(a.min() >= 0 and a.max() < 8)
        np.testing.assert_array_equal(a, Q.split_bootstrap_indices(8, 50, 20261109))

    def test_probe_poses_stay_in_their_march(self):
        rays = Q.split_probe_rays(4, 3)
        pp = Q.probe_poses([1.0, 2.0, 3.0], [0.0, 0.0, 1.0], 0.5, rays, 4, 0.5, 20.0)
        dist = np.linalg.norm(pp["radius_pos"] - np.array([1.0, 2.0, 3.0]), axis=2) / 0.5
        self.assertLessEqual(dist.max(), 0.5 + 1e-9)
        ang = Q.view_angle_deg(pp["angle_view"], np.broadcast_to([0.0, 0.0, 1.0], pp["angle_view"].shape))
        self.assertLessEqual(ang.max(), 20.0 + 1e-6)


class TestScoring(unittest.TestCase):
    NETS = ("n1",)
    MESHES = ["m1", "m2", "m3"]
    SEEDS = [1, 2, 3]
    PATHS = list(range(4))

    def test_ratio_half_is_a_fail_and_below_passes(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 200, 20261109)
        self.assertAlmostEqual(row["median_ratio_vs_every"], 0.5)
        self.assertEqual(Q.GATE_SPEC.evaluate(Q.gate_rows_to_decision_input([row]), expected=1).verdict, "FAIL")
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.4)
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 200, 20261109)
        self.assertEqual(Q.GATE_SPEC.evaluate(Q.gate_rows_to_decision_input([row]), expected=1).verdict, "PASS")

    def test_worst_seed_is_the_one_counted(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.2)
        for r in rows:
            if r["arm"] == "anchors" and r["seed"] == 3 and r["mesh"] == "m1":
                r["ns"] = 9.0
        row = Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 100, 20261109)
        self.assertAlmostEqual(row["median_ratio_vs_every"], 0.2)

    def test_fidelity_share_is_the_lowest_combination(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5, fidelity=0.5)
        self.assertLess(Q.fidelity_share(rows, "anchors", self.MESHES, self.SEEDS), 0.97)

    def test_aa_control_passes_on_identical_arms(self):
        rows = _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
        aa = Q.aa_control(rows, self.MESHES, self.SEEDS, self.PATHS, 100, 20261109)
        self.assertTrue(aa["ok"])
        self.assertAlmostEqual(aa["ratio"], 1.0)

    def test_missing_combination_is_refused(self):
        rows = [r for r in _synthetic_rows(self.NETS, self.MESHES, self.SEEDS, self.PATHS, onion_scale=0.5)
                if not (r["arm"] == "anchors" and r["mesh"] == "m3" and r["seed"] == 3)]
        with self.assertRaises(ValueError):
            Q.network_gate(rows, "n1", self.MESHES, self.SEEDS, self.PATHS, 50, 20261109)

    def test_unearned_when_cheaper_arm_matches_fidelity(self):
        self.assertIn("at least as fast", Q.unearned_reason(0.4, 0.3, 0.99, "bucket"))
        self.assertEqual(Q.unearned_reason(0.4, 0.3, 0.5, "bucket"), "")
        self.assertEqual(Q.unearned_reason(0.4, 0.5, 0.99, "bucket"), "")


class TestFlowAndLint(unittest.TestCase):
    def test_stage_names_follow_the_plan(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for stage in ("source", "estimate", "tool", "export", "anchors", "envelopes", "paths", "reference", "guard", "timing",
                      "score", "summary"):
            self.assertIn(f'Stage("{stage}"', text, f"stage {stage} missing")

    def test_no_stage_is_left_not_implemented(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("not_implemented", text)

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
        violations = check_files([CORE, HOST, RUN_FLOW])
        self.assertEqual([(str(v.path.name), v.line, v.rule) for v in violations], [])

    def test_random_calls_sit_in_split_functions(self):
        for path in (CORE, HOST):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for fn in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
                calls = [n for n in ast.walk(fn) if isinstance(n, ast.Attribute) and ast.unparse(n).startswith("np.random")]
                if calls:
                    self.assertTrue(fn.name.startswith(("split_", "train_")), f"{fn.name} draws random numbers")

    def test_host_modules_are_loaded_by_path_not_edited(self):
        text = HOST.read_text(encoding="utf-8")
        self.assertIn("spec_from_file_location", text)
        self.assertIn("tools/training/dataset_preprocessor.py", text)
        self.assertIn("node_core.py", text)
        self.assertIn("tiled_light_lists_core.py", text)

    def test_106_export_checks_against_torch(self):
        text = HOST.read_text(encoding="utf-8")
        self.assertIn("dynamo=False", text)
        self.assertIn("1e-5", text)
        self.assertIn("sigmoid", text)

    def test_launcher_checks_integrity_and_returns_the_exit_code(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("check_integrity.bat", text)
        self.assertIn('"%NOSP_PY%" "%~dp0scripts\\run_flow.py" %*', text)
        self.assertIn("exit /b %errorlevel%", text)

    def test_readme_states_the_proposed_gate(self):
        text = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertIn("PROPOSED", text)
        self.assertIn(Q.GATE, text)


class TestRunTimeOnTheGpu(unittest.TestCase):
    """Text checks of the 2026-11-18 change: the run-time path of the tool and of the flow's timing stage."""

    def test_flow_hands_the_network_and_the_cpu_reference_to_the_tool(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for token in ('"--net"', '"--answers"', '"--ref"', "Q.pack_network(", "Q.ANSWERS_MAGIC", "Q.REFERENCE_MAGIC",
                      "Q.build_check(", "tool_build_check.json", 'CFG["tool_vs_build_differ_max"]', 'CFG["gpu_required"]',
                      'header.get("inference") != "gpu_compute"'):
            self.assertIn(token, text, f"{token} missing")
        for gone in ('"--onnx"', '"--threads"', "pick_threads", "thread_candidates", "_phase_infer_sum"):
            self.assertNotIn(gone, text, f"{gone} still there")

    def test_flow_time_is_the_tools_decision_time_and_match_is_against_the_every_arm(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"ns": float(r["ns"])', text)
        self.assertIn('int(r["diff_vs_every"]) <= tol * int(r["cells"])', text)
        self.assertIn("p50", text)

    def test_estimate_reads_the_quick_run_and_marks_unknown(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('ctx.root.parent / "quick" / "state.json"', text)
        self.assertIn('"unknown"', text)
        self.assertIn("Q.stage_rows(", text)
        self.assertLess(text.index("estimate_stage()", text.index("STAGES = [")), text.index("anchors_stage()", text.index("STAGES = [")))


class TestWindowOverheadReport(unittest.TestCase):
    """The summary's window-overhead line: the arithmetic of the uncorrected share (2026-11-18 part 2)."""

    def test_overhead_line_states_the_uncorrected_share(self):
        import importlib.util
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location("run_flow_under_test", IDEA / "scripts" / "run_flow.py")
        flow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(flow)
        ctx = SimpleNamespace(out={"window_overhead_ns": {"a": 20000.0, "b": 10000.0}, "timing_inner": 8,
                                   "breakdown": {"n": {"cost": {"anchors": {"total_ns_per_frame": 50000.0},
                                                               "every": {"total_ns_per_frame": 100000.0}}}}})
        costs = flow.breakdown_costs(ctx)
        self.assertEqual(sorted(costs), [50000.0, 100000.0])
        text = " ".join(flow.window_overhead_lines(ctx, costs))
        # 20000 / 8 = 2500 ns per decision, against the cheapest mean of 50000 ns: 5.0 %
        self.assertIn("2500 ns to each decision, 5.0 %", text)
        self.assertIn("20000 ns per window", text)
        self.assertEqual(flow.window_overhead_lines(SimpleNamespace(out={}), []), ["Window overhead: not recorded (no timing)."])


class TestCppTool(unittest.TestCase):
    def test_tool_reads_the_same_magics_and_rules(self):
        text = CPP.read_text(encoding="utf-8")
        for magic in ('"X131ENV2"', '"X131TRE1"', '"X131NET1"', '"X131ANS1"', '"X131REF1"'):
            self.assertIn(magic, text)
        self.assertIn("ConformalLowerBound", text)

    def test_tool_cpu_lookup_has_no_log_acos_atan2(self):
        text = CPP.read_text(encoding="utf-8")
        for fn in ("LocateFast", "ServesFast", "AzimuthBinFast"):
            start = text.index(f"inline {'int' if fn != 'ServesFast' else 'bool'} {fn}(")
            body = text[start:text.index("\n}\n", start)]
            for banned in ("std::log", "std::acos", "std::atan2", " / "):
                self.assertNotIn(banned, body, f"{fn} uses {banned}")
        self.assertIn("std::shuffle", text)
        self.assertIn("--self-check", text)

    def test_tool_runs_the_network_and_the_lookup_on_the_gpu(self):
        text = CPP.read_text(encoding="utf-8")
        self.assertNotIn("onnxruntime", text)
        self.assertNotIn("Ort::", text)
        for token in ("glDispatchComputeIndirect", "glDispatchCompute", "layout(local_size_x", "precise double",
                      "NvOptimusEnablement", "inference=gpu_compute", "p50_ns,p95_ns,p99_ns",
                      "diff_vs_every,diff_vs_build", "decisions_differ_vs_replay", "kEmptyWindows", "window_overhead_ns"):
            self.assertIn(token, text, f"{token} missing")
        self.assertNotIn("SpeculativeInferenceQueue", text)

    def test_timed_path_reads_nothing_back(self):
        text = CPP.read_text(encoding="utf-8")
        for fn in ("    void IssueLookup(", "    void Issue("):
            start = text.index(fn)
            body = text[start:text.index("\n    }\n", start)]
            for banned in ("GetBufferSubData", "ReadServed", "glFinish", "GetQueryObject"):
                self.assertNotIn(banned, body, f"{fn.strip()} uses {banned}")
        rounds = text[text.index("// The timed rounds."):text.index("// The UNTIMED verification pass")]
        self.assertNotIn("ReadServed", rounds)
        self.assertNotIn("GetBufferSubData", rounds)
        self.assertIn("ReadServed", text[text.index("// The UNTIMED verification pass"):])

    def test_tool_times_the_gpu_timer_outside_the_wall_window(self):
        text = CPP.read_text(encoding="utf-8")
        rounds = text[text.index("// The timed rounds."):text.index("// The UNTIMED verification pass")]
        gated = rounds[rounds.index("const auto t0 = Clock::now();"):rounds.index("const auto t1 = Clock::now();")]
        self.assertNotIn("BeginGpuTimer", gated)
        self.assertNotIn("EndGpuTimer", gated)
        after_t1 = rounds[rounds.index("const auto t1 = Clock::now();"):]
        self.assertIn("BeginGpuTimer", after_t1)
        self.assertIn("perDecision(t0, t1)", rounds)

    def test_tool_subtracts_the_empty_window_overhead(self):
        text = CPP.read_text(encoding="utf-8")
        start = text.index("double overheadNs = 0.0;")
        block = text[start:text.index("// The timed rounds.")]
        self.assertGreaterEqual(block.count("glFinish();"), 2)
        self.assertIn("Median(empty)", block)
        self.assertIn("std::max(ns(a, b) - overheadNs, 0.0) / inner", block)
        self.assertIn("kEmptyWindows = 200", text)

    def test_cmake_compiles_the_engine_conformal_source_by_path(self):
        text = CMAKE.read_text(encoding="utf-8")
        self.assertIn("src/neural/AnisotropicRadiusMap.cpp", text)
        self.assertIn("nosp_x131_onion_anchor", text)
        self.assertIn("opengl32.lib", text)
        self.assertNotIn("onnxruntime.lib", text)
        self.assertIn("build-variants", (IDEA / "cpp" / "build_tool.bat").read_text(encoding="utf-8"))


@unittest.skipUnless(TOOL.is_file(), "the tool is not built (cpp/build_tool.bat)")
class TestBuiltTool(unittest.TestCase):
    def test_self_check_passes_with_the_gpu_path(self):
        res = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("self-check -> OK", res.stdout)
        for case in ("threshold", "argmax", "tree"):
            self.assertIn(f"self-check gpu {case}", res.stdout)
        self.assertNotIn("FAILED", res.stdout)


if __name__ == "__main__":
    unittest.main()
