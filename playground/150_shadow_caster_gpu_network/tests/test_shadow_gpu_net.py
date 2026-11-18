"""
Idea 150: the proposed gate and its spec, the config and its pins, the network's features, weight file and CPU reference
(against the values the tool's self-check asserts), the threshold, the keep rule (network AND frustum), the checks of the
GPU's answers, the frame cost, the room pre-check, the decision percentiles, the run estimate, the CSV readers, the flow's
stage list, a tiny training run (CPU allowed by NOSP_ALLOW_CPU_TRAIN=1, unit test only) and the tool's two self-checks.
No flow is run, nothing is timed, no label is collected: the only binary calls are --self-check and --gpu-self-check.
Run: python -m pytest playground/150_shadow_caster_gpu_network/tests
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gpu_net_core as N  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_shadow_caster_gpu_network.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x150_shadow_gpu_net.cpp"
CFG = json.loads((IDEA / "configs" / "shadow_gpu_net.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]

# The 5 -> 2 -> 3 network of the tool's self-check (section 4 of SelfCheck), layer by layer.
HAND_NET = [(np.asarray([[1, 0, 0, 0, 2], [0, -1, 0, 1, -5]], np.float32), np.asarray([0, 0], np.float32)),
            (np.asarray([[1, 0], [-1, 0], [0, 1]], np.float32), np.asarray([0, 2, 0.5], np.float32))]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_109_core():
    spec = importlib.util.spec_from_file_location("idea109_core_for150_tests", REPO / CFG["idea109_core"])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


Q109 = _load_109_core()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan_and_the_readme(self):
        self.assertIn(N.GATE, PLAN.read_text(encoding="utf-8"))
        self.assertIn(N.GATE, (IDEA / "README.md").read_text(encoding="utf-8"))

    def test_gate_is_proposed_not_declared(self):
        self.assertIn("PROPOSED", N.DECLARED)
        self.assertIn("NOT declared", N.DECLARED)

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(N.GATE_SPEC.to_dict(), N.GATE), [])

    def test_one_row_per_tier_and_both_baselines(self):
        self.assertEqual(N.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in N.GATE_SPEC.criteria},
                         {"median_ratio_vs_frustum", "ci_upper_vs_frustum", "median_ratio_vs_frustum_gpu",
                          "ci_upper_vs_frustum_gpu"})
        ok = {"unit": "T100k", "median_ratio_vs_frustum": 0.9, "ci_upper_vs_frustum": 0.95,
              "median_ratio_vs_frustum_gpu": 0.92, "ci_upper_vs_frustum_gpu": 0.97}
        rows = [ok, dict(ok, unit="T250k"), dict(ok, unit="T500k")]
        self.assertEqual(N.GATE_SPEC.evaluate(rows, expected=3).verdict, "PASS")
        # Beating the CPU frustum alone is not enough: the GPU frustum must be beaten too.
        lost = dict(ok, unit="T250k", median_ratio_vs_frustum_gpu=1.01, ci_upper_vs_frustum_gpu=1.03)
        self.assertEqual(N.GATE_SPEC.evaluate([ok, lost, dict(ok, unit="T500k")], expected=3).verdict, "FAIL")
        self.assertEqual(N.GATE_SPEC.evaluate(rows[:2], expected=3).verdict, "FAIL")

    def test_the_gate_scores_a_trained_model(self):
        self.assertTrue(N.GATE_SPEC.model_scored)
        self.assertTrue(N.GATE_SPEC.baseline)

    def test_the_gate_counts_the_inference_and_reports_holes_only(self):
        for phrase in ("the inference is inside the frame cost", "no ONNX Runtime and no Python runs in it",
                       "nothing is read back to the CPU", "AND its box meets the light frustum",
                       "light-frustum culling on the GPU", "under 2 % of room", "(holes)", "time per decision (p50, p95, p99)",
                       "reported only, never a reason to stop the run", "A/A control"):
            self.assertIn(phrase, N.GATE)


class TestConfig(unittest.TestCase):
    def test_light_poses_are_idea_109s(self):
        lp109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        for key in ("shells", "directions_heldout", "heldout_seed", "fovy", "map_size", "near_factor", "far_factor"):
            self.assertEqual(CFG["light_poses"][key], lp109[key], key)

    def test_far_more_training_poses_than_idea_109(self):
        lp109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        self.assertGreaterEqual(CFG["light_poses"]["directions_train"], 8 * lp109["directions_train"])

    def test_seeds_are_idea_109s_and_never_the_heldout_seed(self):
        c109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))
        self.assertEqual(CFG["seeds"], c109["seeds"])
        self.assertEqual(CFG["quick_seeds"], c109["quick_seeds"])
        self.assertNotIn(CFG["light_poses"]["heldout_seed"],
                         CFG["seeds"] + CFG["quick_seeds"] + [CFG["light_poses"]["train_seed"]])

    def test_every_pin_is_set_and_matches_the_file(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins.update(run["file_pins"])
        self.assertEqual(len(CFG["source_runs"]["full"]["file_pins"]), 9 * 4)
        for rel, want in pins.items():
            self.assertRegex(want, r"^[0-9a-f]{64}$", rel)
            self.assertEqual(_sha(REPO / rel), want, rel)

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_tool_pin_matches_the_built_tool(self):
        self.assertEqual(CFG["tool_sha256"], _sha(TOOL))

    def test_limits(self):
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["room_min"], N.ROOM_MIN)
        self.assertEqual(CFG["prob_tolerance"], N.PROB_TOLERANCE)
        self.assertEqual(CFG["stage_seconds_max"], N.STAGE_SECONDS_MAX)

    def test_the_network_is_smaller_than_idea_109s(self):
        net109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["network"]
        self.assertEqual(net109["hidden"], [256, 256, 256])
        hidden = CFG["network"]["hidden"]
        self.assertLess(len(hidden), len(net109["hidden"]))   # fewer layers = fewer compute dispatches per frame
        self.assertLess(max(hidden), max(net109["hidden"]))
        self.assertEqual(CFG["network"]["hole_budget"], net109["hole_budget"])
        self.assertIn(net109["hidden"], CFG["network"]["ladder"])   # idea 109's size is on the reported ladder
        self.assertNotIn(hidden, CFG["network"]["ladder"])


class TestNetwork(unittest.TestCase):
    def test_features_match_the_tools_self_check_and_idea_109(self):
        f = N.light_features([[2.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(f.dtype, np.float32)
        np.testing.assert_allclose(f[0], [1.0, 0.0, 0.0, 0.6931472, 1.0], atol=1e-6)
        rng_points = np.asarray([[1.5, -2.0, 0.7], [0.1, 0.2, 3.0], [-4.0, 0.5, 0.5]])
        mine = N.light_features(rng_points, [0.3, 0.1, -0.2], 1.7)
        np.testing.assert_allclose(mine, Q109.light_features(rng_points, [0.3, 0.1, -0.2], 1.7), atol=2e-6)
        with self.assertRaises(ValueError):
            N.light_features([[1.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 0.0)

    def test_forward_matches_the_tools_self_check_values(self):
        prob = N.forward_numpy(HAND_NET, N.light_features([[2.0, 0.0, 0.0]], [0.0, 0.0, 0.0], 1.0))
        np.testing.assert_allclose(prob[0], [0.9525741, 0.2689414, 0.6224593], atol=1e-6)
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("0.9525741f", "0.2689414f", "0.6224593f"):
            self.assertIn(needle, text)

    def test_weight_file_layout_and_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "net.bin"
            N.write_weights(path, HAND_NET)
            raw = path.read_bytes()
            self.assertEqual(struct.unpack_from("<5I", raw, 0), (2, 5, 2, 2, 3))
            self.assertEqual(len(raw), 4 + 16 + 4 * (10 + 2 + 6 + 3))
            # The float block is the tool's flat list: W then b per layer (the values of its self-check).
            flat = np.frombuffer(raw, "<f4", 21, 20)
            np.testing.assert_array_equal(flat, [1, 0, 0, 0, 2, 0, -1, 0, 1, -5, 0, 0, 1, 0, -1, 0, 0, 1, 0, 2, 0.5])
            back = N.read_weights(path)
            for (w, b), (w2, b2) in zip(HAND_NET, back):
                np.testing.assert_array_equal(w, w2)
                np.testing.assert_array_equal(b, b2)
            path.write_bytes(raw[:-1])
            with self.assertRaises(ValueError):
                N.read_weights(path)
        self.assertEqual(N.parameter_count(HAND_NET), 21)

    def test_layers_that_do_not_chain_are_rejected(self):
        bad_first = [(np.zeros((2, 4), np.float32), np.zeros(2, np.float32)), HAND_NET[1]]
        one_layer = [(np.zeros((3, 5), np.float32), np.zeros(3, np.float32))]
        for layers in (bad_first, one_layer, [HAND_NET[0], (np.zeros((3, 4), np.float32), np.zeros(3, np.float32))]):
            with self.assertRaises(ValueError):
                N.forward_numpy(layers, np.zeros((1, 5), np.float32))


class TestThreshold(unittest.TestCase):
    def _case(self):
        rng = np.random.default_rng(5)
        prob = rng.random((40, 30)).astype(np.float32)
        visible = prob + 0.3 * rng.standard_normal((40, 30)) > 0.6
        frustum = np.ones((40, 30), bool)
        return prob, visible, frustum

    def test_tau_respects_the_budget_and_is_the_largest(self):
        prob, visible, frustum = self._case()
        for budget in (0.0, 0.01, 0.05, 0.2):
            tau = N.choose_tau(prob, visible, frustum, budget)
            self.assertLessEqual(N.hidden_share(N.net_keep(prob, tau, frustum), visible), budget + 1e-12)
            higher = np.unique(prob[visible])
            higher = higher[higher > np.float32(tau)]
            if higher.size:   # the next threshold above tau drops too much
                nxt = float(np.nextafter(higher[0], np.float32(2.0)))
                self.assertGreater(N.hidden_share(N.net_keep(prob, nxt, frustum), visible), budget)

    def test_tau_round_trips_through_the_tools_text(self):
        prob, visible, frustum = self._case()
        tau = N.choose_tau(prob, visible, frustum, 0.05)
        self.assertEqual(float(N.f32_of_text(tau)), tau)

    def test_visible_groups_outside_the_frustum_use_the_budget_first(self):
        prob = np.asarray([[0.9, 0.8, 0.2, 0.1]], np.float32)
        visible = np.asarray([[1, 1, 1, 1]], bool)
        frustum = np.asarray([[1, 1, 1, 0]], bool)
        self.assertEqual(N.choose_tau(prob, visible, frustum, 0.25), float(N.f32_of_text(0.2)))   # the one hole is the frustum's
        self.assertEqual(N.choose_tau(prob, visible, frustum, 0.1), 0.0)
        self.assertAlmostEqual(N.choose_tau(prob, visible, frustum, 0.5), float(np.float32(0.8)), places=6)

    def test_degenerate_inputs(self):
        prob = np.asarray([[0.5, np.nan]], np.float32)
        self.assertEqual(N.choose_tau(prob, np.zeros((1, 2), bool), np.ones((1, 2), bool), 0.1), 0.0)
        self.assertEqual(N.choose_tau(prob, np.ones((1, 2), bool), np.ones((1, 2), bool), 0.1), 0.0)   # a NaN: drop nothing
        with self.assertRaises(ValueError):
            N.choose_tau(prob, np.ones((1, 2), bool), np.ones((1, 2), bool), -0.1)


class TestKeepRule(unittest.TestCase):
    def test_keep_is_the_network_and_the_frustum(self):
        prob = np.asarray([[0.9, 0.9, 0.1, np.nan], [0.5, 0.49, 0.9, 0.9]], np.float32)
        frustum = np.asarray([[1, 0, 1, 1], [1, 1, 0, 1]], bool)
        keep = N.net_keep(prob, 0.5, frustum)
        self.assertEqual(keep.tolist(), [[True, False, False, False], [True, False, False, True]])
        self.assertFalse((keep & ~frustum).any())
        with self.assertRaises(ValueError):
            N.net_keep(prob, 0.5, frustum[:1])

    def test_constant_list_and_holes(self):
        visible = np.asarray([[1, 0, 0], [0, 1, 0]], bool)
        self.assertEqual(N.constant_probs(visible).tolist(), [1.0, 1.0, 0.0])
        self.assertEqual(N.hidden_share(np.asarray([[1, 0, 0], [0, 0, 0]], bool), visible), 0.5)
        self.assertEqual(N.hidden_share(np.zeros((2, 3), bool), np.zeros((2, 3), bool)), 0.0)

    def test_a_network_that_decides_nothing_is_named(self):
        frustum = np.asarray([[1, 1, 0], [0, 1, 1]], bool)
        self.assertTrue(N.net_reasons(frustum.copy(), frustum))
        self.assertTrue(N.net_reasons(np.zeros((2, 3), bool), frustum))
        self.assertEqual(N.net_reasons(np.asarray([[1, 0, 0], [0, 1, 1]], bool), frustum), [])

    def test_gpu_answers_against_the_reference(self):
        ref = np.asarray([[0.2, 0.5, 0.9]], np.float32)
        self.assertLess(N.prob_difference(ref + np.float32(1e-6), ref), 1e-5)
        self.assertEqual(N.prob_difference(np.asarray([[np.nan, 0.5, 0.9]], np.float32), ref), float("inf"))
        expected = np.asarray([[0, 1, 1]], bool)
        self.assertEqual(N.keep_mismatch(np.asarray([[0, 0, 1]], bool), expected, ref, 0.5), (0, 1))   # a tie at tau
        self.assertEqual(N.keep_mismatch(np.asarray([[1, 1, 1]], bool), expected, ref, 0.5), (1, 0))   # a real difference


class TestCost(unittest.TestCase):
    def test_frame_cost_sums_every_part(self):
        np.testing.assert_array_equal(N.frame_cost([10.0, 20.0], [1.0, 0.0], [2.0, 3.0]), [13.0, 23.0])
        for bad in (([1.0], [-1.0], [0.0]), ([np.nan], [0.0], [0.0]), ([0.0], [0.0], [0.0]), ([1.0, 2.0], [0.0], [0.0])):
            with self.assertRaises(ValueError):
                N.frame_cost(*bad)

    def test_room(self):
        self.assertAlmostEqual(N.room_share(0.7), 0.3)
        self.assertEqual(N.room_problems({"T100k": 0.3, "T250k": 0.05}), [])
        self.assertEqual(len(N.room_problems({"T100k": 0.01, "T250k": float("nan")})), 2)
        self.assertEqual(N.pct_faster(0.8), "20.0 % faster")
        self.assertEqual(N.pct_faster(1.05), "5.0 % slower")

    def test_decision_percentiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_decisions.csv"
            lines = ["pose,arm,round,decide_cpu_ns,decide_gpu_ns"]
            lines += [f"0,frustum,{i},{i + 1},0" for i in range(100)]
            lines += [f"0,net_seed1,{i},10,{i + 1}" for i in range(100)]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            by = N.read_decisions(path)
            self.assertEqual(sorted(by), ["frustum", "net_seed1"])
            p = N.percentiles(by["frustum"])
            self.assertEqual((p["n"], p["p50"]), (100, 50.5))
            self.assertAlmostEqual(p["p95"], 95.05)
            self.assertAlmostEqual(p["p99"], 99.01)
            self.assertEqual(N.percentiles(by["net_seed1"])["p50"], 60.5)   # CPU part + GPU part
            path.write_text("pose,arm,decide\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                N.read_decisions(path)
        with self.assertRaises(ValueError):
            N.percentiles([])


class TestEstimate(unittest.TestCase):
    KW = dict(train_poses=4096, heldout_poses=128, seeds=3, ladder=3, max_steps=4000, held_fraction=0.1, arms_room=5,
              arms_draw=9, rounds_room=7, rounds_draw=25, draws=64)

    def test_network_rows(self):
        work = N.stage_work([1000, 2000], [60000, 120000], **self.KW)
        fit, held = 4096 - 410, 410
        self.assertEqual(work["train"]["network_rows"], fit * 6 * 3000 * 4000)
        self.assertEqual(work["masks"]["network_rows"], (held + 128) * 6 * 3000)
        self.assertEqual(work["labels"]["network_rows"], 0.0)
        self.assertEqual(work["labels"]["work"], (4096 + 128) * 3000)
        self.assertEqual(work["draw"]["network_rows"], 128 * 25 * 64 * 2 * 3 * 3000)
        with self.assertRaises(ValueError):
            N.stage_work([], [], **self.KW)

    def test_seconds_scale_from_the_quick_run(self):
        full = N.stage_work([1000, 2000], [60000, 120000], **self.KW)
        quick = N.stage_work([29], [2000], **dict(self.KW, train_poses=512, seeds=1, ladder=1, max_steps=400, rounds_draw=8,
                                                   arms_draw=7))
        seconds = {s: 2.0 for s in N.ESTIMATED_STAGES}
        rows = N.estimate_rows(full, quick, seconds, {"train": "GPU"})
        by = {r["stage"]: r for r in rows}
        self.assertEqual([r["stage"] for r in rows], list(N.ESTIMATED_STAGES))
        self.assertAlmostEqual(by["labels"]["seconds"], 2.0 * full["labels"]["work"] / quick["labels"]["work"])
        self.assertEqual(by["train"]["device"], "GPU")
        self.assertIsNone(N.estimate_rows(full, None, None, {})[0]["seconds"])

    def test_a_long_or_unknown_network_stage_blocks_the_queue(self):
        rows = [{"stage": "labels", "seconds": 5000.0}, {"stage": "train", "seconds": 100.0},
                {"stage": "masks", "seconds": None}, {"stage": "draw", "seconds": 2000.0}]
        problems = N.estimate_problems(rows)
        self.assertEqual(len(problems), 2)   # masks (no estimate) and draw (over 30 min); labels runs no network
        self.assertEqual(N.estimate_problems([{"stage": "train", "seconds": 1799.0}]), [])


class TestCsv(unittest.TestCase):
    HEADER = {"tool": "t", "renderer": "RTX 3080", "vendor": "NVIDIA", "gl": "4.3", "indirect_count": "1",
              "power_start": "1", "power_end": "1", "allow_battery": "0", "adjacent_same_mesh": "0", "order_seed": "7",
              "warmup": "5", "repeats": "20", "draws": "64", "ns_per": "frame", "map": "1024", "fovy": "30", "near": "0.1",
              "far": "30", "radius": "1.5", "poses": "2", "groups": "3", "triangles": "9", "discrete_exports": "1"}

    def _write(self, tmp: str) -> Path:
        path = Path(tmp) / "run_shadow.csv"
        lines = [f"# {k}={v}" for k, v in self.HEADER.items()] + [",".join(N.SHADOW_COLUMNS)]
        for pose in range(2):
            for arm in ("frustum", "net_seed1"):
                lines.append(f"{pose},{arm},2,6,2,{1000.0 + pose},900,{0 if arm != 'frustum' else 50},30,40")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_csv_and_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            header, rows = N.read_shadow_csv(self._write(tmp))
        self.assertEqual(header["gl"], "4.3")
        self.assertEqual(len(rows), 4)
        self.assertEqual(N.arm_series(rows, "frustum", 2, "gpu_ns_median").tolist(), [1000.0, 1001.0])
        with self.assertRaises(ValueError):
            N.arm_series(rows, "frustum", 3, "gpu_ns_median")
        kw = dict(order_seed=7, warmup=5, repeats=20, draws=64, allow_battery=False)
        self.assertEqual(N.header_problems(header, **kw), [])
        self.assertTrue(N.header_problems(dict(header, gl="3.3"), **kw))
        self.assertTrue(N.header_problems(dict(header, power_end="0"), **kw))
        self.assertTrue(N.header_problems(dict(header, adjacent_same_mesh="2"), **kw))
        self.assertTrue(N.header_problems({k: v for k, v in header.items() if k != "indirect_count"}, **kw))

    def test_arm_names(self):
        self.assertEqual(N.arm_names([4242, 9001]),
                         ["full", "full_b", "frustum", "frustum_gpu", "oracle", "net_seed4242", "net_seed9001", "const_gpu"])


class TestTraining(unittest.TestCase):
    """A tiny fit on the CPU (allowed here only: NOSP_ALLOW_CPU_TRAIN=1 in a unit test). The data is a small geometric
    rule made for the test; no flow reads it."""

    @classmethod
    def setUpClass(cls):
        cls._saved = os.environ.get("NOSP_ALLOW_CPU_TRAIN")
        os.environ["NOSP_ALLOW_CPU_TRAIN"] = "1"
        import train_net as TR
        cls.TR = TR
        cls.device = TR.GT.resolve_device("cpu")

    @classmethod
    def tearDownClass(cls):
        if cls._saved is None:
            os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
        else:
            os.environ["NOSP_ALLOW_CPU_TRAIN"] = cls._saved

    def test_split_rows(self):
        fit, held = self.TR.train_split_rows(100, [1, 2], 0.1)
        self.assertEqual((fit.shape, held.shape), ((2, 90), (2, 10)))
        for i in range(2):
            self.assertEqual(sorted(np.concatenate([fit[i], held[i]]).tolist()), list(range(100)))
        self.assertFalse(np.array_equal(held[0], held[1]))
        again, _ = self.TR.train_split_rows(100, [1, 2], 0.1)
        np.testing.assert_array_equal(fit, again)
        with self.assertRaises(ValueError):
            self.TR.train_split_rows(1, [1], 0.5)

    def test_a_network_learns_a_light_dependent_keep_list_and_inference_matches_the_cpu_path(self):
        rows = Q109.split_light_poses([0.0, 0.0, 0.0], 1.0, [1.25, 1.75], 150, 3, "train")
        xyz = np.asarray([[r["x"], r["y"], r["z"]] for r in rows])
        feats = N.light_features(xyz, [0.0, 0.0, 0.0], 1.0)
        normals = np.asarray([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float32)
        visible = (feats[:, :3] @ normals.T) > 0.0   # a group is lit when it faces the light
        result = self.TR.train_keep_nets(feats, visible, [11, 12], [16, 16], learning_rate=0.01, max_steps=300,
                                         patience=300, held_fraction=0.1, device=self.device)
        self.assertEqual(result["device"], "cpu")
        self.assertTrue(result["cpu_fallback"])
        self.assertEqual(len(result["models"]), 2)
        self.assertGreater(result["network_rows"], 0)
        frustum = np.ones(visible.shape, bool)
        for model in result["models"]:
            self.assertEqual([w.shape for w, _ in model["layers"]], [(16, 5), (16, 16), (6, 16)])
            out = self.TR.infer_keep_prob(model["layers"], feats, self.device, batch=64)
            self.assertLess(N.prob_difference(out["prob"], N.forward_numpy(model["layers"], feats)), 1e-5)
            self.assertEqual(out["network_rows"], visible.size)
            held = model["held_rows"]
            tau = N.choose_tau(out["prob"][held], visible[held], frustum[held], 0.05)
            keep = N.net_keep(out["prob"], tau, frustum)
            self.assertLess(N.hidden_share(keep, visible), 0.15)
            self.assertLess(float(keep.mean()), 0.8)   # it drops groups: a keep list that depends on the light
            self.assertEqual(N.net_reasons(keep, frustum), [])


class TestFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        cls.text = RUN_FLOW.read_text(encoding="utf-8")

    def test_stage_list(self):
        self.assertIn("STAGES = [source_stage(), tool_stage(), estimate_stage(), room_stage(), poses_stage(), "
                      "labels_stage(), train_stage(),\n          masks_stage(), draw_stage(), score_stage(), "
                      "summary_stage()]", self.text)

    def test_the_gate_is_decided_through_the_spec_only(self):
        calls = [n for n in ast.walk(self.tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
        self.assertEqual([c for c in calls if c.func.attr == "decide"], [])
        self.assertEqual(len([c for c in calls if c.func.attr == "decide_gate"]), 1)

    def test_no_cpu_inference_runtime_in_the_idea(self):
        for path in list((IDEA / "scripts").glob("*.py")) + list((IDEA / "cpp" / "src").glob("*")):
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("import onnxruntime", text, path.name)
            self.assertNotIn("inferencesession", text, path.name)
            self.assertNotIn("ort::", text, path.name)

    def test_training_goes_through_the_shared_gpu_trainer(self):
        text = (IDEA / "scripts" / "train_net.py").read_text(encoding="utf-8")
        self.assertIn("GT.train_stacked_mlps", text)
        self.assertIn("GT.resolve_device()", text)
        self.assertIn('network_device("train")', self.text)  # the flow's stages: CUDA only (owner rule 2026-11-18)
        self.assertIn('network_device("masks")', self.text)

    def test_the_readme_says_where_a_network_runs(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        for phrase in ("Where and when a network runs", "compute shader", "No ONNX Runtime", "estimate"):
            self.assertIn(phrase, readme)


class TestTool(unittest.TestCase):
    def test_the_timed_phases_read_nothing_back(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        start = text.index("volatile float eyeFeed[3]")
        end = text.index("GlFinish();", start)
        timed = text[start:end]
        for call in ("ReadFlags", "ReadProbs", "ReadCounter", ".Read(", "ForwardReference", "GlFinish"):
            self.assertNotIn(call, timed, call)
        self.assertIn("gpu.Decide(arm, scene, eye);\n                                gpu.Draw();", timed)

    def test_the_draw_reads_its_list_and_count_from_gpu_buffers(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("multiDrawArraysIndirectCount(kGlTriangles, nullptr, 0", text)
        self.assertIn("counter.BindTo(kGlParameterBuffer)", text)
        cull = (IDEA / "cpp" / "shaders" / "cull.comp").read_text(encoding="utf-8")
        self.assertIn("a[keepOff + g] >= tau", cull)
        self.assertIn("planes[k]", cull)
        mlp = (IDEA / "cpp" / "shaders" / "mlp.comp").read_text(encoding="utf-8")
        self.assertIn("log(dist / unitRadius)", mlp)

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_self_check(self):
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("self-check ok", proc.stdout)

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_gpu_self_check(self):
        proc = subprocess.run([str(TOOL), "--gpu-self-check"], capture_output=True, text=True, timeout=120)
        if proc.returncode == 5:
            self.skipTest("no OpenGL 4.3 context on this machine")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("gpu-self-check ok", proc.stdout)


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
    """Quick mode times ONE real tier mesh (quick_mesh), with the same draws per timed query as the full run, and the
    full estimate is scaled from a completed quick run only (no number otherwise)."""
    KW = dict(train_poses=512, heldout_poses=128, seeds=1, ladder=1, max_steps=1000, held_fraction=0.1, arms_room=5,
              arms_draw=7, rounds_room=4, rounds_draw=8, draws=64)

    @classmethod
    def setUpClass(cls):
        cls.text = RUN_FLOW.read_text(encoding="utf-8")

    def test_quick_mode_uses_one_real_tier_mesh(self):
        self.assertEqual(CFG["quick_mesh"], "T100k_1")
        self.assertIn('quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1', self.text)
        self.assertNotIn("Z.group_names(quick=True)", self.text)
        meshes = [rel for rel in CFG["source_runs"]["full"]["file_pins"] if "/T100k_1/" in rel]
        self.assertEqual(len(meshes), 4)
        for rel in meshes:
            self.assertTrue((REPO / rel).is_file(), rel)
        state = REPO / CFG["source_runs"]["full"]["root"] / "state.json"
        if state.is_file():
            src = json.loads(state.read_text(encoding="utf-8"))["stages"]["source"]["outputs"]["meshes"]["T100k_1"]
            self.assertEqual(src["triangles"], 92507)
            self.assertTrue(Path(str(src["mesh_args"][-1])).is_file() or Path(str(src["mesh_args"][1])).is_file())

    def test_quick_mode_has_no_second_source_run(self):
        self.assertEqual(list(CFG["source_runs"]), ["full"])
        self.assertIn('run = CFG["source_runs"]["full"]', self.text)

    def test_quick_steps_are_enough_to_leave_the_initial_weights(self):
        self.assertGreaterEqual(CFG["network"]["quick_max_steps"], 1000)
        self.assertLessEqual(CFG["min_steps"], CFG["network"]["quick_max_steps"])

    def test_draws_per_timed_query_are_the_full_runs(self):
        self.assertNotIn("quick_draws", CFG["draw"])
        self.assertIn('"--draws", str(int(DRAW["draws"]))', self.text)

    def test_quick_basis_reads_recorded_seconds_and_real_training_rows(self):
        work = N.stage_work([29], [2000], **self.KW)
        stages = {s: {"seconds": 2.0} for s in N.ESTIMATED_STAGES}
        stages["estimate"] = {"outputs": {"estimate_work": work}}
        stages["train"]["outputs"] = {"train_network_rows": 123.0}
        got_work, got_seconds = N.quick_basis(stages)
        self.assertEqual(got_work["train"]["work"], 123.0)
        self.assertEqual(got_seconds["draw"], 2.0)
        self.assertEqual(got_work["draw"], work["draw"])

    def test_quick_basis_refuses_an_unfinished_quick_run(self):
        with self.assertRaises(ValueError):
            N.quick_basis({})
        work = N.stage_work([29], [2000], **self.KW)
        stages = {s: {"seconds": 2.0} for s in N.ESTIMATED_STAGES if s != "draw"}
        stages["estimate"] = {"outputs": {"estimate_work": work}}
        with self.assertRaises(ValueError):
            N.quick_basis(stages)

    def test_full_run_without_a_quick_run_prints_no_number(self):
        self.assertIn("NO COMPLETED QUICK RUN", N.NO_QUICK_RUN)
        self.assertIn("raise Incomplete(N.NO_QUICK_RUN)", self.text)

    def test_planning_rows_carry_the_planned_seconds(self):
        work = N.stage_work([29], [2000], **self.KW)
        planned = {s: 3.0 for s in N.ESTIMATED_STAGES}
        rows = N.planning_rows(work, planned, {"train": "GPU"})
        self.assertEqual([r["seconds"] for r in rows], [3.0] * len(N.ESTIMATED_STAGES))
        self.assertIn("planned", rows[0]["basis"])

    def test_a_network_still_at_its_initial_weights_is_refused(self):
        self.assertTrue(N.training_problems([{"seed": 1, "best_step": 0, "steps_run": 500}], 300)[0].startswith("seed 1:"))
        self.assertEqual(len(N.training_problems([{"seed": 1, "best_step": 0, "steps_run": 500}], 300)), 1)
        self.assertEqual(len(N.training_problems([{"seed": 1, "best_step": 10, "steps_run": 100}], 300)), 1)
        self.assertEqual(N.training_problems([{"seed": 1, "best_step": 40, "steps_run": 400}], 300), [])
