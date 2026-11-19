"""Idea 155: the pure rules of pooled_whole_core (gate spec, pool geometry, region choice, fixed mask, network layers,
threshold margins, frame cost, holes, percentiles, estimate, arms, binary layouts), the build-time GPU inference of
gpu_pool (against a numpy reference; against the CPU session on one pinned network when CUDA is there), the config (pins),
the flow's shape (stage list, row checks; no flow run) and, when the tool is built, its --self-check, its --gl-check and a
6-frame functional run on the canonical bunny (wiring only: nothing is timed for a result)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
for _p in (IDEA / "scripts", REPO / "playground" / "_shared"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pooled_whole_core as Q  # noqa: E402

CFG = json.loads((IDEA / "configs" / "pooled_whole.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
PLAN = REPO / ".ignore" / "implementation" / "plan_pooled_mask_vs_whole_mesh.md"
OUT = REPO / "playground" / "_output"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _toy_layers():
    """5 -> 4 -> 3 network with fixed weights (no random draw)."""
    w0 = (np.arange(20, dtype=np.float32).reshape(4, 5) - 9.5) / 7.0
    b0 = np.asarray([0.1, -0.2, 0.3, 0.0], np.float32)
    w1 = (np.arange(12, dtype=np.float32).reshape(3, 4) - 5.0) / 3.0
    b1 = np.asarray([-1.0, 0.5, 2.0], np.float32)
    return [{"w": w0, "b": b0, "act": "relu"}, {"w": w1, "b": b1, "act": "sigmoid"}]


def _toy_features(rows: int = 40) -> np.ndarray:
    t = np.arange(rows * 5, dtype=np.float32).reshape(rows, 5)
    return np.sin(t * 0.37).astype(np.float32)


def _write_toy_onnx(path: Path, layers) -> None:
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    nodes = [helper.make_node("Gemm", ["camera", "w0", "b0"], ["h0"], transB=1),
             helper.make_node("Relu", ["h0"], ["a0"]),
             helper.make_node("Gemm", ["a0", "w1", "b1"], ["h1"], transB=1),
             helper.make_node("Sigmoid", ["h1"], ["keep_prob"])]
    inits = [numpy_helper.from_array(layers[0]["w"], "w0"), numpy_helper.from_array(layers[0]["b"], "b0"),
             numpy_helper.from_array(layers[1]["w"], "w1"), numpy_helper.from_array(layers[1]["b"], "b1")]
    graph = helper.make_graph(nodes, "toy", [helper.make_tensor_value_info("camera", TensorProto.FLOAT, [None, 5])],
                              [helper.make_tensor_value_info("keep_prob", TensorProto.FLOAT, [None, 3])], inits)
    onnx.save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)]), str(path))


class GateTests(unittest.TestCase):
    def test_the_gate_is_not_model_scored_and_names_its_units(self):
        spec = Q.GATE_SPEC
        self.assertFalse(spec.model_scored)
        self.assertEqual((spec.quantifier, spec.unit, spec.min_units), ("every", "tier", 3))
        self.assertIn(spec.quantifier_phrase, Q.GATE)
        self.assertEqual([(c.metric, c.op, c.threshold) for c in spec.criteria],
                         [("median_ratio_vs_full", "<", 1.0), ("ci_upper_vs_full", "<", 1.0),
                          ("median_ratio_vs_fixed_mask", "<", 1.0), ("ci_upper_vs_fixed_mask", "<", 1.0),
                          ("median_ratio_vs_gpu_cull", "<", 1.0), ("ci_upper_vs_gpu_cull", "<", 1.0)])
        self.assertIn("hardware back-face culling", spec.baseline)
        self.assertIn("fixed mask", spec.baseline)
        self.assertIn("live GPU", spec.baseline)

    def test_the_gate_sentence_says_what_is_gated_and_what_is_only_reported(self):
        for text in ("no network at run time", "inside the timed region", "hardware back-face culling", "depth clear",
                     "holes are not a pass/fail criterion", "p50 / p95 / p99", "idea 125's fixed mask",
                     "cull done on the GPU"):
            self.assertIn(text, Q.GATE)
        self.assertTrue(Q.DECLARED.startswith(
            "DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate"))
        self.assertNotIn("PROPOSED", Q.DECLARED)

    @staticmethod
    def _row(unit, **over):
        row = {"unit": unit}
        for base in ("full", "fixed_mask", "gpu_cull"):
            row[f"median_ratio_vs_{base}"] = 0.9
            row[f"ci_upper_vs_{base}"] = 0.95
        row.update(over)
        return row

    def test_three_rows_decide_and_two_do_not(self):
        rows = [self._row(t) for t in ("T100k", "T250k", "T500k")]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "PASS")
        rows[1]["ci_upper_vs_full"] = 1.01
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")
        self.assertEqual(Q.GATE_SPEC.evaluate(rows[:2], expected=3).verdict, "FAIL")

    def test_the_whole_mesh_alone_is_not_enough(self):
        # Beating the whole mesh but not idea 125's fixed mask, or not the live GPU cull, fails the declared gate.
        rows = [self._row(t) for t in ("T100k", "T250k", "T500k")]
        rows[0]["median_ratio_vs_fixed_mask"] = 1.02
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")
        rows = [self._row(t) for t in ("T100k", "T250k", "T500k")]
        rows[2]["ci_upper_vs_gpu_cull"] = 1.0
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")
        rows = [self._row(t) for t in ("T100k", "T250k", "T500k")]
        for r in rows:
            del r["median_ratio_vs_gpu_cull"]
        self.assertEqual(Q.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_the_plan_and_the_readme_quote_the_gate(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))
        self.assertIn(Q.GATE, (IDEA / "README.md").read_text(encoding="utf-8"))


class PoolTests(unittest.TestCase):
    ARGS = dict(rig_centre=[0.5, 0.5, 0.5], distances=[8.0, 16.0, 32.0], cap_min_y=0.2, unit_radius=1.0,
                covering_radius_rad=0.1, margin=0.05, seed=20261323)

    def test_centres_are_fixed_by_the_seed_and_stay_in_the_cap_and_the_shells(self):
        a = Q.split_pool_centres(count=100, **self.ARGS)
        b = Q.split_pool_centres(count=100, **self.ARGS)
        self.assertTrue((a == b).all())
        self.assertEqual(a.shape, (100, 4))
        d = a[:, :3] - np.asarray(self.ARGS["rig_centre"])
        dist = np.linalg.norm(d, axis=1)
        self.assertTrue(((dist >= 8.0 - 1e-9) & (dist <= 32.0 + 1e-9)).all())
        self.assertTrue((d[:, 1] / dist >= 0.25 - 1e-12).all())
        np.testing.assert_allclose(a[:, 3], 0.1 * dist, rtol=1e-12)

    def test_bad_pool_arguments_are_rejected(self):
        for change in (dict(count=0), dict(count=3, margin=0.9), dict(count=3, covering_radius_rad=0.0),
                       dict(count=3, distances=[]), dict(count=3, unit_radius=-1.0)):
            with self.assertRaises(ValueError):
                Q.split_pool_centres(**{**self.ARGS, "count": 3, **change})

    def test_the_centres_are_idea_122s(self):
        """Same function, same seed: the centres equal the file idea 122's full run wrote (skipped when it is absent)."""
        mesh = "T100k_2"
        old = OUT / "122_occlusion_pooled_masks_async" / "full" / "04_pool" / mesh / "pool_centres.bin"
        st96 = OUT / "96_occlusion_size_tiers_all_meshes" / "full" / "state.json"
        st95 = OUT / "95_occlusion_mesh_size_tiers" / "full" / "state.json"
        if not (old.is_file() and st96.is_file() and st95.is_file()):
            self.skipTest("idea 122's recorded pool or the source states are not on this machine")
        e = json.loads(st96.read_text(encoding="utf-8"))["stages"]["inputs"]["outputs"]["meshes"][mesh]
        p = json.loads(st95.read_text(encoding="utf-8"))["stages"]["prepare"]["outputs"]["meshes"][mesh]
        centres = Q.split_pool_centres(e["rig_centre"], e["distances"], p["cap_min_y"], p["unit_radius"],
                                       p["topology"]["covering_radius_rad"], CFG["pool_margin"], CFG["pool_seed"],
                                       CFG["pool_count"])
        self.assertEqual(Q.centre_bytes(centres), old.read_bytes())

    def test_region_points_are_the_centre_and_a_fixed_lattice(self):
        pts = Q.region_points([1.0, 2.0, 3.0], 2.0, 7)
        self.assertEqual(pts.shape, (7, 3))
        self.assertEqual(pts[0].tolist(), [1.0, 2.0, 3.0])
        np.testing.assert_allclose(np.linalg.norm(pts[1:] - pts[0], axis=1), 0.7 * 2.0, rtol=1e-12)
        both = Q.region_points_all(np.asarray([[1.0, 2.0, 3.0, 2.0], [9.0, 9.0, 9.0, 1.0]]), 7)
        self.assertEqual(both.shape, (14, 3))
        self.assertTrue((both[:7] == pts).all())
        with self.assertRaises(ValueError):
            Q.region_points([0.0, 0.0, 0.0], 0.0)

    def test_a_region_mask_is_the_union_over_its_points(self):
        kept = np.zeros((4, 3), bool)  # 2 regions of 2 points, 3 groups
        kept[0, 0] = kept[1, 2] = kept[3, 1] = True
        self.assertEqual(Q.pool_masks(kept, 2, 2).astype(int).tolist(), [[1, 0, 1], [0, 1, 0]])
        with self.assertRaises(ValueError):
            Q.pool_masks(kept, 3, 2)

    def test_the_region_of_a_camera(self):
        centres = np.asarray([[0.0, 0.0, 0.0, 1.0], [10.0, 0.0, 0.0, 1.0], [0.0, 10.0, 0.0, 0.5], [0.2, 0.0, 0.0, 5.0]])
        self.assertEqual(Q.choose_pooled(centres, [0.05, 0.0, 0.0]), 0)   # in balls 0 and 3: the nearer centre
        self.assertEqual(Q.choose_pooled(centres, [0.5, 0.0, 0.0]), 3)    # in balls 0 and 3: centre 3 is nearer
        self.assertEqual(Q.choose_pooled(centres, [9.5, 0.0, 0.0]), 1)
        self.assertEqual(Q.choose_pooled(centres, [0.0, 9.0, 0.0]), 2)    # in no ball: the nearest centre
        region, contains = Q.choose_pooled_many(centres, [[0.05, 0.0, 0.0], [0.0, 9.0, 0.0], [9.5, 0.0, 0.0]])
        self.assertEqual(region.tolist(), [0, 2, 1])
        self.assertEqual(contains.tolist(), [True, False, True])
        tie = np.asarray([[1.0, 0.0, 0.0, 0.1], [-1.0, 0.0, 0.0, 0.1]])
        self.assertEqual(Q.choose_pooled(tie, [0.0, 0.0, 0.0]), 0)        # a tie: the lowest index

    def test_non_removable_groups_are_always_drawn_and_an_idle_pool_is_named(self):
        masks = np.asarray([[1, 0, 0], [0, 0, 1]], np.uint8)
        self.assertEqual(Q.force_non_removable(masks, [1, 0, 1]).astype(int).tolist(), [[1, 1, 0], [0, 1, 1]])
        self.assertEqual(Q.pool_removes_nothing(masks, [1, 1, 1]), "")
        self.assertIn("every group", Q.pool_removes_nothing(np.ones((2, 3), np.uint8), [1, 1, 1]))
        self.assertIn("every group", Q.pool_removes_nothing(masks, [0, 0, 0]))
        self.assertIn("same groups", Q.pool_removes_nothing(np.asarray([[1, 0, 0], [1, 0, 0]]), [1, 1, 1]))

    def test_the_fixed_mask_rule_of_idea_125(self):
        visible = np.asarray([[1, 0, 0, 1], [1, 1, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0]], bool)  # shares 0.75 0.5 0 0.25
        self.assertEqual(Q.constant_mask(visible, [1, 1, 1, 0]).tolist(), [1, 1, 0, 1])
        with self.assertRaises(ValueError):
            Q.constant_mask(visible, [1, 1, 1])
        with self.assertRaises(ValueError):
            Q.constant_mask(visible, [1, 1, 1, 1], 1.5)


class NetworkLayerTests(unittest.TestCase):
    def test_a_gemm_chain_and_a_matmul_chain_give_the_same_layers(self):
        layers = _toy_layers()
        gemm = [{"op": "Gemm", "inputs": ["camera", "w0", "b0"], "outputs": ["h0"], "attrs": {"transB": 1}},
                {"op": "Relu", "inputs": ["h0"], "outputs": ["a0"]},
                {"op": "Gemm", "inputs": ["a0", "w1", "b1"], "outputs": ["h1"], "attrs": {"transB": 1}},
                {"op": "Sigmoid", "inputs": ["h1"], "outputs": ["keep_prob"]}]
        inits = {"w0": layers[0]["w"], "b0": layers[0]["b"], "w1": layers[1]["w"], "b1": layers[1]["b"]}
        got = Q.mlp_layers_from_graph(gemm, inits)
        self.assertEqual([l["act"] for l in got], ["relu", "sigmoid"])
        self.assertTrue((got[0]["w"] == layers[0]["w"]).all() and (got[1]["b"] == layers[1]["b"]).all())
        matmul = [{"op": "MatMul", "inputs": ["camera", "w0t"], "outputs": ["m0"]},
                  {"op": "Add", "inputs": ["m0", "b0"], "outputs": ["h0"]},
                  {"op": "Relu", "inputs": ["h0"], "outputs": ["a0"]},
                  {"op": "MatMul", "inputs": ["a0", "w1t"], "outputs": ["m1"]},
                  {"op": "Add", "inputs": ["m1", "b1"], "outputs": ["h1"]},
                  {"op": "Sigmoid", "inputs": ["h1"], "outputs": ["keep_prob"]}]
        got2 = Q.mlp_layers_from_graph(matmul, {**inits, "w0t": layers[0]["w"].T, "w1t": layers[1]["w"].T})
        self.assertTrue((got2[0]["w"] == layers[0]["w"]).all() and (got2[1]["w"] == layers[1]["w"]).all())

    def test_another_graph_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.mlp_layers_from_graph([{"op": "Tanh", "inputs": ["camera"], "outputs": ["x"]}], {})
        with self.assertRaises(ValueError):
            Q.mlp_layers_from_graph([{"op": "Gemm", "inputs": ["camera", "w", "b"], "outputs": ["h"], "attrs": {"transB": 1}},
                                     {"op": "Relu", "inputs": ["h"], "outputs": ["a"]}],
                                    {"w": np.zeros((2, 5), np.float32), "b": np.zeros(2, np.float32)})

    def test_the_numpy_forward_pass(self):
        layers = [{"w": np.zeros((2, 5), np.float32), "b": np.asarray([1.0, -1.0], np.float32), "act": "relu"},
                  {"w": np.asarray([[2.0, 3.0], [4.0, 5.0], [6.0, 7.0]], np.float32),
                   "b": np.asarray([0.5, -0.5, 0.0], np.float32), "act": "sigmoid"}]
        logits, prob = Q.mlp_forward_numpy(layers, np.ones((1, 5), np.float32))
        np.testing.assert_allclose(logits[0], [2.5, 3.5, 6.0], rtol=1e-6)
        np.testing.assert_allclose(prob[0], 1.0 / (1.0 + np.exp(-np.asarray([2.5, 3.5, 6.0]))), rtol=1e-6)

    def test_the_threshold_in_pre_sigmoid_units_and_the_risky_rows(self):
        self.assertAlmostEqual(Q.logit_cut(0.5), 0.0)
        self.assertAlmostEqual(Q.logit_cut(0.25), np.log(1.0 / 3.0))
        self.assertEqual(Q.logit_cut(0.0), -np.inf)
        self.assertEqual(Q.logit_cut(1.0), np.inf)
        z = np.asarray([[0.0, 5.0], [0.00005, -3.0], [0.5, 0.2], [-0.00009, 9.0]])
        self.assertEqual(Q.near_cut_rows(z, 0.5, 1e-4).tolist(), [0, 1, 3])
        self.assertEqual(Q.near_cut_rows(z, 0.5, 0.0).tolist(), [0])
        self.assertEqual(Q.near_cut_rows(z, 0.0, 1.0).tolist(), [])       # tau 0 keeps everything: nothing can flip
        self.assertEqual(Q.near_cut_rows(z, 1.0, 1.0).tolist(), [])
        # A tiny tau: 1.2e-4 pre-sigmoid units from the threshold is outside the pre-sigmoid margin but inside the
        # probability margin (the session's float32 sigmoid is only good to about 1e-7).
        tau = 2e-5
        row = np.asarray([[Q.logit_cut(tau) + 1.2e-4, 4.0]])
        self.assertEqual(Q.near_cut_rows(row, tau, 1e-4).tolist(), [])
        self.assertEqual(Q.near_cut_rows(row, tau, 1e-4, 2e-6).tolist(), [0])
        with self.assertRaises(ValueError):
            Q.near_cut_rows(z, 0.5, -1.0)
        with self.assertRaises(ValueError):
            Q.near_cut_rows(z[0], 0.5, 0.1)

    def test_the_rows_checked_are_spread_and_fixed(self):
        self.assertEqual(Q.spread_rows(5, 10).tolist(), [0, 1, 2, 3, 4])
        got = Q.spread_rows(700, 128)
        self.assertTrue(got[0] == 0 and got[-1] == 699 and 100 <= got.size <= 128 and (np.diff(got) > 0).all())
        self.assertTrue((got == Q.spread_rows(700, 128)).all())


class GpuPoolTests(unittest.TestCase):
    """The build-time inference. The CPU device is allowed here only (NOSP_ALLOW_CPU_TRAIN=1 inside the test)."""

    def setUp(self):
        try:
            import onnx  # noqa: F401
            import torch  # noqa: F401
        except ImportError:
            self.skipTest("torch or onnx is not installed")
        import gpu_pool
        self.GP = gpu_pool

    def test_device_logits_on_the_cpu_equal_the_numpy_reference(self):
        layers, feats = _toy_layers(), _toy_features()
        ref, _ = Q.mlp_forward_numpy(layers, feats)
        got, seconds = self.GP.device_logits(layers, feats, "cpu")
        self.assertEqual(got.dtype, np.float32)
        np.testing.assert_allclose(got, ref, rtol=1e-5, atol=1e-6)
        self.assertGreaterEqual(seconds, 0.0)
        with self.assertRaises(ValueError):
            self.GP.device_logits(layers, feats[:, :4], "cpu")

    def test_device_logits_on_cuda_equal_the_numpy_reference(self):
        import torch
        if not torch.cuda.is_available():
            self.skipTest("no CUDA device")
        layers, feats = _toy_layers(), _toy_features()
        ref, _ = Q.mlp_forward_numpy(layers, feats)
        got, _ = self.GP.device_logits(layers, feats, "cuda")
        np.testing.assert_allclose(got, ref, rtol=1e-5, atol=1e-6)

    def _checked(self, tau, cpu_predict, **kw):
        layers, feats = _toy_layers(), _toy_features()
        with tempfile.TemporaryDirectory() as tmp:
            onnx_path = Path(tmp) / "toy.onnx"
            _write_toy_onnx(onnx_path, layers)
            self.assertEqual([l["act"] for l in self.GP.read_layers(onnx_path)], ["relu", "sigmoid"])
            device = {"device": "cpu", "device_name": "test cpu", "torch_build": "test", "cpu_fallback": True}
            return self.GP.keep_prob_checked(onnx_path, feats, tau, cpu_predict, device, **kw), layers, feats

    def test_risky_rows_come_from_the_cpu_session_and_the_rest_is_checked(self):
        layers, feats = _toy_layers(), _toy_features()
        logits, ref_prob = Q.mlp_forward_numpy(layers, feats)
        tau = float(ref_prob[7, 1])  # exactly on an output of row 7: that row is risky
        calls = []

        def cpu_predict(_path, x):
            calls.append(np.asarray(x).shape[0])
            return Q.mlp_forward_numpy(layers, x)[1]

        (prob, rec), _, _ = self._checked(tau, cpu_predict, check_rows=8)
        risky = Q.near_cut_rows(logits, tau, self.GP.RECHECK_MARGIN, self.GP.RECHECK_PROB_MARGIN)
        self.assertIn(7, risky.tolist())
        self.assertEqual(rec["rows_redone_on_cpu"], risky.size)
        self.assertEqual(rec["network_rows"], feats.shape[0])
        self.assertEqual(rec["outputs_per_row"], 3)
        self.assertEqual(rec["differing_decisions"], 0)
        self.assertTrue(0 < rec["rows_checked_against_cpu"] <= 8)
        self.assertEqual(calls, [risky.size, rec["rows_checked_against_cpu"]])
        # The risky rows are the CPU session's own answer for those rows, bit for bit.
        self.assertTrue((prob[risky] == Q.mlp_forward_numpy(layers, feats[risky])[1]).all())
        self.assertTrue(((prob >= np.float32(tau)) == (ref_prob >= np.float32(tau))).all())
        self.assertEqual(rec["device"], "cpu")

    def test_a_differing_decision_on_a_checked_row_stops_the_stage(self):
        layers = _toy_layers()

        def wrong(_path, x):
            return 1.0 - Q.mlp_forward_numpy(layers, x)[1]  # a CPU session that disagrees everywhere

        with self.assertRaises(ValueError):
            self._checked(0.5, wrong, check_rows=8)

    def test_a_pinned_network_gives_the_cpu_sessions_decisions_on_every_pool_row(self):
        """One real unit (T100k_1 seed 2024, tau 2e-5: the hardest threshold seen): after the recheck, every keep decision
        of the 700 pool rows equals the CPU session's. Skipped without CUDA or without idea 136's run."""
        import importlib.util

        import torch
        mesh, seed = "T100k_1", "2024"
        run = CFG["source_runs"]["full"]
        states = [REPO / run["root"] / "state.json", REPO / run["idea95_root"] / "state.json",
                  REPO / run["idea100_root"] / "state.json"]
        if not torch.cuda.is_available() or not all(p.is_file() for p in states):
            self.skipTest("no CUDA device or the source runs are not on this machine")
        e = json.loads(states[0].read_text(encoding="utf-8"))["stages"]["inputs"]["outputs"]["meshes"][mesh]
        p = json.loads(states[1].read_text(encoding="utf-8"))["stages"]["prepare"]["outputs"]["meshes"][mesh]
        rec = json.loads(states[2].read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"][mesh][seed]
        onnx_path = REPO / run["idea100_root"] / rec["onnx"]
        if not onnx_path.is_file():
            self.skipTest("idea 136's network is not on this machine")

        def load(name, rel):
            spec = importlib.util.spec_from_file_location(name, REPO / rel)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            return mod

        node = load("x155_test_node_core", CFG["idea100_node_core"])
        tn = load("x155_test_train_nodes", CFG["idea100_train_nodes"])
        import gpu_train
        centres = Q.split_pool_centres(e["rig_centre"], e["distances"], p["cap_min_y"], p["unit_radius"],
                                       p["topology"]["covering_radius_rad"], CFG["pool_margin"], CFG["pool_seed"],
                                       CFG["pool_count"])
        feats = node.camera_features(Q.region_points_all(centres, CFG["region_points"]), e["rig_centre"], p["unit_radius"])
        tau = float(rec["tau"])
        prob, record = self.GP.keep_prob_checked(onnx_path, feats, tau, tn.predict_keep, gpu_train.resolve_device(),
                                                 margin=CFG["gpu_recheck_margin"],
                                                 prob_margin=CFG["gpu_recheck_prob_margin"], check_rows=CFG["gpu_check_rows"])
        cpu = tn.predict_keep(onnx_path, feats)
        self.assertEqual(record["device"], "cuda")
        self.assertEqual(record["network_rows"], CFG["pool_count"] * CFG["region_points"])
        self.assertEqual(int(((cpu >= np.float32(tau)) != (prob >= np.float32(tau))).sum()), 0)


class CostAndHoleTests(unittest.TestCase):
    def test_the_frame_cost_is_the_slower_side(self):
        self.assertEqual(Q.frame_cost([10.0, 50.0], [30.0, 20.0]).tolist(), [30.0, 50.0])
        for bad in (([1.0], [1.0, 2.0]), ([-1.0], [1.0]), ([float("nan")], [1.0]), ([0.0], [0.0])):
            with self.assertRaises(ValueError):
                Q.frame_cost(*bad)

    def test_sums_per_path(self):
        ids = np.asarray([0, 1, 2])
        self.assertEqual(Q.frame_sums([1.0, 2.0, 3.0, 4.0], [0, 2, 0, 1], ids).tolist(), [4.0, 4.0, 2.0])
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [5], ids)          # a path that is not shared
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0, 2.0], [0, 1], ids)  # a shared path with no frame

    def test_percentiles(self):
        p = Q.percentiles(np.arange(1, 101, dtype=float))
        self.assertAlmostEqual(p["p50"], 50.5)
        self.assertAlmostEqual(p["p95"], 95.05)
        self.assertAlmostEqual(p["p99"], 99.01)
        self.assertEqual(p["max"], 100.0)
        with self.assertRaises(ValueError):
            Q.percentiles([])

    def test_holes_are_visible_groups_that_are_not_drawn(self):
        visible = np.asarray([[1, 1, 0, 0], [1, 0, 1, 0]], bool)
        drawn = np.asarray([[1, 0, 1, 0], [1, 0, 1, 1]], bool)
        tri = [10, 30, 20, 40]
        h = Q.hole_stats(drawn, visible, tri)
        self.assertEqual(h["views"], 2)
        self.assertAlmostEqual(h["hole_share_groups"], 1 / 4)             # 1 hidden of 4 visible (view, group) pairs
        self.assertAlmostEqual(h["hole_share_triangles"], 30 / 70)        # 30 of 10 + 30 + 10 + 20
        self.assertAlmostEqual(h["views_with_a_hole"], 0.5)
        self.assertAlmostEqual(h["worst_view_hole_share_groups"], 0.5)
        self.assertAlmostEqual(h["drawn_share_triangles"], ((10 + 20) + (10 + 20 + 40)) / 2 / 100)
        self.assertAlmostEqual(h["visible_share_triangles"], ((10 + 30) + (10 + 20)) / 2 / 100)
        self.assertEqual(Q.hole_stats(visible, visible, tri)["hole_share_groups"], 0.0)
        with self.assertRaises(ValueError):
            Q.hole_stats(drawn, visible[:1], tri)
        with self.assertRaises(ValueError):
            Q.hole_stats(drawn, np.zeros((2, 4), bool), tri)

    def test_the_estimate(self):
        self.assertEqual(Q.pool_network_rows(9, 3, 100, 7), 18900)
        self.assertEqual(Q.pool_network_rows(1, 1, 100, 7), 700)
        self.assertAlmostEqual(Q.scaled_seconds(2.0, 700, 18900), 54.0)
        self.assertEqual(Q.timing_iterations([100, 300], 10, 5, 7, 2), (2 * 700.0, 400 * 700.0))
        # Quick: 1 mesh of 100 triangles, 1000 iterations in 2 s. Full: 3000 iterations over 100 + 300 + 500 triangles
        # (1000 each): 6 s for the iterations, plus (900000 - 3000 x 100) extra triangles at 10 ns each = 0.006 s.
        self.assertAlmostEqual(Q.timing_seconds_estimate(2.0, 1000, 100000, 3000, 900000, 10.0), 6.006)
        self.assertAlmostEqual(Q.timing_seconds_estimate(2.0, 1000, 100000, 2000, 100000, 10.0), 4.0)  # smaller meshes: no extra
        with self.assertRaises(ValueError):
            Q.timing_seconds_estimate(1.0, 0, 1, 1, 1, 1.0)
        with self.assertRaises(ValueError):
            Q.timing_iterations([], 1, 1, 1, 1)
        with self.assertRaises(ValueError):
            Q.scaled_seconds(1.0, 0, 5)
        with self.assertRaises(ValueError):
            Q.pool_network_rows(0, 1, 1)

    def test_plain_words(self):
        self.assertEqual(Q.pct_faster(0.86), "14.0 % faster")
        self.assertEqual(Q.pct_faster(1.05), "5.0 % slower")


class ArmAndLayoutTests(unittest.TestCase):
    def test_arms_in_the_tools_order(self):
        self.assertEqual(Q.arm_names([1337, 7]), ["full", "full_b", "pooled_seed1337", "pooled_seed7", "fixed_mask", "gpu_cull"])
        self.assertEqual(Q.arm_names([7], fixed=False, gpu_cull=False), ["full", "full_b", "pooled_seed7"])
        self.assertEqual(Q.pool_tokens({2024: "b.bin", 7: "a.bin"}), ["--pool", "seed7=a.bin", "--pool", "seed2024=b.bin"])

    def test_binary_layouts(self):
        self.assertEqual(Q.pool_bytes(np.asarray([[1, 0], [0, 1], [1, 1]])), bytes([1, 0, 0, 1, 1, 1]))
        self.assertEqual(len(Q.centre_bytes(np.asarray([[0.0, 1.0, 2.0, 3.0]]))), 16)
        self.assertEqual(np.frombuffer(Q.centre_bytes(np.asarray([[0.0, 1.0, 2.0, 3.0]])), "<f4").tolist(), [0.0, 1.0, 2.0, 3.0])
        self.assertEqual(Q.mask_bytes(np.asarray([1, 0, 1]), 3), bytes([1, 0, 1]))
        for bad in (lambda: Q.pool_bytes(np.asarray([[2, 0]])), lambda: Q.centre_bytes(np.asarray([[0.0, 0.0, 0.0, 0.0]])),
                    lambda: Q.mask_bytes(np.asarray([1, 0]), 3), lambda: Q.mask_bytes(np.asarray([1, 3, 0]), 3)):
            with self.assertRaises(ValueError):
                bad()

    def test_the_tool_writes_the_flows_columns_and_states_no_network(self):
        src = (IDEA / "cpp" / "src" / "nosp_x155_pooled_whole.cpp").read_text(encoding="utf-8")
        joined = src.replace('"\n           "', "")
        self.assertIn(",".join(Q.FRAME_COLUMNS) + "\\n", joined)
        self.assertIn("network_at_run_time=0", src)
        self.assertNotIn("onnxruntime", src.lower())
        self.assertNotIn("Ort::", src)
        for unit in ('"full"', '"full_b"', '"pooled_"', '"fixed_mask"', '"gpu_cull"'):
            self.assertIn(unit, src)


class ConfigTests(unittest.TestCase):
    def test_every_pin_is_filled_and_matches_its_file(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            for sect in ("group_pins", "idea100_pins", "label_pins", "pose_pins", "idea125_fixed_pins"):
                pins.update(run[sect])
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins[f"{run['idea95_root']}/state.json"] = run["idea95_state_sha256"]
            pins[f"{run['idea100_root']}/state.json"] = run["idea100_state_sha256"]
        self.assertGreater(len(pins), 90)  # the full run's pins (quick reads the same files)
        for rel, want in pins.items():
            self.assertRegex(want, r"^[0-9a-f]{64}$", rel)
        present = [rel for rel in pins if (REPO / rel).is_file()]
        if not present:
            self.skipTest("the pinned source runs are not on this machine")
        for rel in present:
            self.assertEqual(_sha(REPO / rel), pins[rel], rel)

    def test_the_pool_and_the_paths_are_idea_122s(self):
        old = json.loads((REPO / "playground/122_occlusion_pooled_masks_async/configs/pooled_async.json").read_text(encoding="utf-8"))
        for key in ("pool_count", "pool_seed", "pool_margin", "region_points", "paths", "frames", "path_seed", "seeds",
                    "warmup", "repeats", "draws", "aa_half_width_max", "aa_ratio_max", "renderer_required"):
            self.assertEqual(CFG[key], old[key], key)
        self.assertNotEqual(CFG["order_seed"], old["order_seed"])
        self.assertEqual(CFG["region_points"], Q.REGION_POINTS)
        self.assertEqual(CFG["constant_keep_share"], Q.CONSTANT_KEEP_SHARE)
        self.assertFalse(CFG["allow_battery"])
        self.assertTrue(0.0 < CFG["estimate_ns_per_triangle"] < 1.0)
        self.assertEqual(CFG["estimate_full_max_h"], 3)  # a full run estimated over 3 hours waits for the owner

    def test_the_gate_is_declared_in_the_config(self):
        gate = CFG["gate"]
        self.assertIs(gate["declared"], True)
        self.assertIn("item 138", gate["declared_by"])
        self.assertIn("DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate",
                      gate["status"])

    def test_the_full_run_checks_the_fixed_mask_against_idea_125_on_every_mesh(self):
        full = CFG["source_runs"]["full"]
        self.assertEqual(len(full["idea125_fixed_pins"]), 9)
        self.assertEqual(len(full["idea100_pins"]), 27)
        self.assertEqual(len(full["label_pins"]), 36)
        self.assertTrue(all("125_occlusion_live_cache_rebuilt" in k for k in full["idea125_fixed_pins"]))

    def test_the_tool_pin_matches_the_built_tool(self):
        if not TOOL.is_file():
            self.skipTest("the tool is not built")
        self.assertEqual(_sha(TOOL), CFG["tool_sha256"])


class FullRunEstimateTests(unittest.TestCase):
    """The full run's minutes are printed in both modes; over 3 hours a loud banner says it waits for the owner."""

    @classmethod
    def setUpClass(cls):
        try:
            import run_flow
        except Exception as exc:
            raise unittest.SkipTest(f"the flow cannot be imported here: {exc}")
        cls.F = run_flow

    def test_under_three_hours_no_banner(self):
        lines = self.F._full_lines(600.0, 3600.0, "FULL RUN test")
        self.assertEqual(len(lines), 1)
        self.assertIn("total about 70 min (1.17 h)", lines[0])

    def test_over_three_hours_is_loud(self):
        lines = self.F._full_lines(60.0, 3 * 3600.0, "FULL RUN test")
        self.assertTrue(any("FULL RUN OVER 3 HOURS" in x for x in lines))
        self.assertTrue(any(x.startswith("!!!!") for x in lines))

    def test_the_full_triangles_cover_the_nine_meshes(self):
        state = REPO / CFG["source_runs"]["full"]["root"] / "state.json"
        if not state.is_file():
            self.skipTest("idea 96's full run is not on this machine")
        tri = self.F._full_triangles()
        self.assertEqual(len(tri), 9)
        self.assertEqual(tri["T100k_3"], 86431)


class FlowShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import run_flow  # loads ideas 96, 95, 100 and 99 by path; runs nothing
        except Exception as exc:  # a missing source idea is a skip, not a failure of this idea's rules
            raise unittest.SkipTest(f"the flow cannot be imported here: {exc}")
        cls.F = run_flow

    def test_the_stage_list(self):
        names = [s.name for s in self.F.STAGES]
        self.assertEqual(names, ["source", "tool", "estimate", "tree", "pool", "fixed", "holes", "paths", "timing", "score",
                                 "summary"])
        self.assertIs(self.F.GATE_SPEC, Q.GATE_SPEC)
        self.assertEqual(len(self.F.PARAMS.full["mesh_names"]), 9)
        self.assertEqual(self.F.PARAMS.full["seeds"], [1337, 2024, 7])
        self.assertEqual(self.F.PARAMS.quick["mesh_names"], ["T100k_3"])
        self.assertEqual(self.F.PARAMS.quick["seeds"], [1337])
        self.assertEqual(self.F.GATE, Q.GATE)
        self.assertLess(names.index("estimate"), names.index("pool"))
        self.assertLess(names.index("holes"), names.index("timing"))  # the cheap answers come before the long stage

    def test_only_the_pool_stage_touches_a_network(self):
        src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("keep_prob_checked("), 1)
        self.assertEqual(src.count("TN.predict_keep"), 1)          # passed to the GPU stage as its CPU reference only
        self.assertIn("gpu_train.resolve_device()", src)
        self.assertNotIn("--onnx-arm", src)

    def _row(self, **kw):
        row = {"frame": 0, "path": 0, "arm": "full", "source": "full", "region": -1, "contains": 0, "cells_drawn": 5,
               "triangles_drawn": 50, "ranges": 1, "decision_ns": 0.0, "cpu_ns": 100.0, "cpu_ns_max": 150.0,
               "gpu_ns_median": 900.0, "gpu_ns_min": 800.0, "resident_bytes": 1000}
        row.update(kw)
        return row

    def test_frame_rows_are_checked(self):
        F = self.F
        good = [self._row(), self._row(arm="pooled_seed7", source="pooled", region=3, contains=1, decision_ns=120.0)]
        F.check_frames(good, 1, 1, ["full", "pooled_seed7"], 100)
        for bad in ([good[0]],                                                       # a missing row
                    [good[0], good[0], good[1]],                                     # a repeated row
                    [good[0], self._row(arm="pooled_seed7", source="pooled", region=-1)],   # a pooled row without a region
                    [good[0], self._row(arm="pooled_seed7", source="pooled", region=100)],  # a region outside the pool
                    [self._row(region=2), good[1]],                                  # a region on the whole mesh
                    [self._row(gpu_ns_median=0.0), good[1]],                         # a turn with no GPU time
                    [self._row(cells_drawn=0), good[1]],                             # cells and triangles disagree
                    [self._row(source="exact"), good[1]]):                           # an unknown source
            with self.assertRaises(self.F.fc.StepFailed):
                F.check_frames(bad, 1, 1, ["full", "pooled_seed7"], 100)

    def test_frames_csv_round_trip_and_the_arm_report(self):
        F = self.F
        lines = ["# nosp_x155_pooled_whole v1", "# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2",
                 "# power_start=1 power_end=1 allow_battery=0", ",".join(Q.FRAME_COLUMNS),
                 "0,0,pooled_seed7,pooled,4,1,6,60,3,110.5,2000.000,2600.000,9000.000,8800.000,4096",
                 "1,0,pooled_seed7,pooled,5,0,8,80,2,130.5,3000.000,3100.000,2500.000,2400.000,4096"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_frames.csv"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            header, rows = F.read_frames(path)
            self.assertEqual(header["power_start"], "1")
            self.assertIn("RTX 3080", header["renderer"])
            self.assertEqual((rows[0]["region"], rows[0]["contains"], rows[1]["triangles_drawn"]), (4, 1, 80))
            rep = F.arm_report(rows, "pooled_seed7", 100)
            self.assertAlmostEqual(rep["triangles_share_mean"], 0.7)
            self.assertAlmostEqual(rep["cpu_bound_share"], 0.5)   # the second frame's CPU side is the slower one
            self.assertAlmostEqual(rep["inside_a_ball_share"], 0.5)
            self.assertEqual(rep["regions_used"], 2)
            self.assertAlmostEqual(rep["decision_ns"]["p50"], 120.5)
            self.assertAlmostEqual(rep["frame_cost_ns"]["max"], 9000.0)
            path.write_text("a,b\n1,2\n", encoding="utf-8")
            with self.assertRaises(F.fc.StepFailed):
                F.read_frames(path)


@unittest.skipUnless(TOOL.is_file(), "the tool is not built (cpp/build_tool.bat)")
class ToolTests(unittest.TestCase):
    def test_self_check(self):
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("self-check ok", proc.stderr)

    def test_gl_check(self):
        """Hidden window, untimed: the GL 4.3 context, the compute cull against its CPU reference, every draw path's picture."""
        proc = subprocess.run([str(TOOL), "--gl-check"], capture_output=True, text=True, timeout=120)
        if proc.returncode == 5:
            self.skipTest("no OpenGL 4.3 context on this machine")
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("gl-check ok", proc.stderr)

    def test_a_six_frame_run_on_the_canonical_bunny(self):
        """Wiring only (2 paths of 3 frames, 2 timed rounds, 2 iterations): the frame file has the flow's columns, one row
        per frame and arm, the pooled arm draws the region and the cells the Python rules give, and no network is named."""
        try:
            import run_flow as F
        except Exception as exc:
            self.skipTest(f"the flow cannot be imported here: {exc}")
        probe = subprocess.run([str(TOOL), "--print-groups", "--max-group", "64"], capture_output=True, text=True, timeout=120)
        if probe.returncode != 0:
            self.skipTest("the canonical bunny is not available: " + probe.stderr[-300:])
        fields = dict(word.split("=") for word in probe.stdout.split())
        groups, triangles = int(fields["groups"]), int(fields["triangles"])
        removable = np.ones(groups, np.uint8)
        removable[0] = 0                                           # group 0 may not be removed
        pool = np.zeros((3, groups), np.uint8)
        pool[0, ::2] = 1                                           # region 0: even groups
        pool[1, : groups // 3] = 1                                 # region 1: the first third
        pool[2, :] = 1                                             # region 2: everything
        centres = np.asarray([[0.0, 0.2, 3.0, 0.5], [3.0, 0.2, 0.0, 0.5], [0.0, 3.0, 0.0, 0.5]])
        fixed = np.zeros(groups, np.uint8)
        fixed[1::2] = 1
        cams = [(0, 0, 0.1, 0.2, 3.1), (1, 0, 2.9, 0.3, 0.1), (2, 0, 0.0, 2.8, 0.2),      # inside balls 0, 1, 2
                (0, 1, 0.0, 0.2, 6.0), (1, 1, 6.0, 0.2, 0.0), (2, 1, 1.5, 0.2, 1.5)]      # outside every ball
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "removable.bin").write_bytes(Q.mask_bytes(removable, groups))
            (t / "centres.bin").write_bytes(Q.centre_bytes(centres))
            (t / "pool.bin").write_bytes(Q.pool_bytes(pool))
            (t / "fixed.bin").write_bytes(Q.mask_bytes(fixed, groups))
            F.write_paths(t / "paths.csv", np.asarray(cams, np.float64))
            args = [str(TOOL), "--max-group", "64", "--target", "0,0.1,0", "--fovy", "45", "--removable", str(t / "removable.bin"),
                    "--pool-centres", str(t / "centres.bin"), "--pool", f"seed7={t / 'pool.bin'}", "--fixed-mask",
                    str(t / "fixed.bin"), "--path", str(t / "paths.csv"), "--out", str(t / "run"), "--width", "256",
                    "--height", "256", "--warmup", "1", "--repeats", "2", "--draws", "2", "--order-seed", "5",
                    "--allow-battery"]
            proc = subprocess.run(args, capture_output=True, text=True, timeout=150)
            if proc.returncode == 5:
                self.skipTest("no OpenGL 4.3 context on this machine")
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            header, rows = F.read_frames(t / "run_frames.csv")
        arms = Q.arm_names([7])
        F.check_frames(rows, 2, 3, arms, 3)
        self.assertEqual(len(rows), 6 * len(arms))
        self.assertEqual(header["network_at_run_time"], "0")
        self.assertEqual((header["triangles"], header["groups"], header["draws"]), (str(triangles), str(groups), "2"))
        self.assertEqual(header["adjacent_same_mesh"], "0")
        self.assertEqual(F.G.header_problems(header, order_seed=5, warmup=1, repeats=2, allow_battery=True), [])
        centres32 = np.frombuffer(Q.centre_bytes(centres), "<f4").reshape(-1, 4).astype(np.float64)
        drawn = Q.force_non_removable(pool, removable)
        by = {(r["frame"], r["path"], r["arm"]): r for r in rows}
        for frame, path, x, y, z in cams:
            cam = np.asarray([x, y, z], np.float32).astype(np.float64)
            region, contains = Q.choose_pooled_many(centres32, cam[None, :])
            r = by[(frame, path, "pooled_seed7")]
            self.assertEqual((r["region"], r["contains"]), (int(region[0]), int(contains[0])))
            self.assertEqual(r["cells_drawn"], int(drawn[region[0]].sum()))
            self.assertGreater(r["decision_ns"], 0.0)
            full = by[(frame, path, "full")]
            self.assertEqual((full["cells_drawn"], full["triangles_drawn"], full["ranges"]), (groups, triangles, 1))
            self.assertEqual(by[(frame, path, "fixed_mask")]["cells_drawn"], int(Q.force_non_removable(fixed, removable).sum()))
            cull = by[(frame, path, "gpu_cull")]
            self.assertTrue(0 < cull["cells_drawn"] < groups and 0 < cull["triangles_drawn"] < triangles)
        self.assertEqual([by[(f, p, "pooled_seed7")]["contains"] for f, p, *_ in cams], [1, 1, 1, 0, 0, 0])
        self.assertEqual(by[(2, 0, "pooled_seed7")]["triangles_drawn"], triangles)  # region 2 draws every group
        self.assertLessEqual(int(header["gpu_cull_cell_diff_max"]), 1)              # GPU and CPU agree (rounding: 1 group)
        self.assertEqual(os.path.basename(CFG["tool"]), "nosp_x155_pooled_whole.exe")


if __name__ == "__main__":
    unittest.main()


class TestQuickMode(unittest.TestCase):
    """Quick mode times ONE real tier mesh (quick_mesh) from the full run's files; its estimate is planned before the run,
    and a full estimate needs a completed quick run (no number otherwise)."""

    @classmethod
    def setUpClass(cls):
        cls.text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")

    def test_quick_mesh_and_one_source_run(self):
        self.assertEqual(CFG["quick_mesh"], "T100k_3")
        self.assertEqual(list(CFG["source_runs"]), ["full"])
        self.assertIn('quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1', self.text)
        self.assertIn('return CFG["source_runs"]["full"]', self.text)
        for rel in CFG["source_runs"]["full"]["group_pins"]:
            if "/T100k_3/" in rel:
                self.assertTrue((REPO / rel).is_file(), rel)

    def test_quick_frames_are_fewer_and_the_draws_are_the_full_runs(self):
        self.assertLess(CFG["quick_frames"], CFG["frames"])
        self.assertEqual(CFG["draws"], 64)
        self.assertEqual(self.text.count('int(CFG["frames"])'), 1)   # only the full mode's PARAMS entry

    def test_the_full_run_minutes_are_printed_and_loud_over_three_hours(self):
        self.assertIn("FULL RUN, planned from the planning rates", self.text)
        self.assertIn("FULL RUN estimate (scaled from the completed quick run)", self.text)
        self.assertIn("FULL RUN OVER {CFG['estimate_full_max_h']} HOURS", self.text)
        self.assertIn('pool_s + timing_s > 3600.0 * float(CFG["estimate_full_max_h"])', self.text)

    def test_planned_seconds_are_printed_and_the_full_run_needs_a_quick_run(self):
        self.assertIn('PLANNED before the run', self.text)
        self.assertIn("NO COMPLETED QUICK RUN", self.text)
        self.assertIn("raise Incomplete(\"no finished quick run", self.text)
        rates = CFG["quick_planning"]
        for key in ("iteration_fixed_s", "frame_triangle_s", "pool_fixed_s", "row_s"):
            self.assertGreater(float(rates[key]), 0.0, key)

    def test_the_readme_has_the_corrected_draw_range_count(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("60-495 draw ranges per frame", readme)
        self.assertIn("about 2 draw ranges (max 4)", readme)
