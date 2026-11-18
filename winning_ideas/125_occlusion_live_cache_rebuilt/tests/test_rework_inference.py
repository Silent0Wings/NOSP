"""
Idea 125, rework 2026-11-16 (owner request: "no optimisation, no speed-up, no fallback behaviours"): pure tests of the new pieces
(the ONNX chain reader, the native weight file, the conservative margin and the lazy walk, the fallback budget, the bench table
and the measured engine pick, the reported shares, the phase summary and the counted ratio), and text checks of the tool, its
headers, the flow and the config. No GPU, no built tool. One test reads a pinned ONNX file of idea 136 with onnx and
onnxruntime when they and the file are present (skipped otherwise).
"""
from __future__ import annotations

import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_live_cache_rebuilt.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import live_rebuilt_core as Q  # noqa: E402

SRC = IDEA / "cpp" / "src"
TOOL = (SRC / "nosp_x125_live_rebuilt.cpp").read_text(encoding="utf-8")
MLP_HPP = (SRC / "x125_native_mlp.hpp").read_text(encoding="utf-8")
NET_HPP = (SRC / "x125_camera_net.hpp").read_text(encoding="utf-8")
CACHE_HPP = (SRC / "x125_cache.hpp").read_text(encoding="utf-8")
FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
CFG = json.loads((IDEA / "configs" / "live_cache_rebuilt.json").read_text(encoding="utf-8"))
ALLOC_TOKENS = ("push_back", "emplace_back", "make_unique", "make_shared", "std::vector<", "new ", ".resize(", ".reserve(",
                "std::string(", "std::map<", "std::set<", ".assign(", ".insert(")


def tiny_net(rng: np.random.Generator, n_out: int = 7, hidden=(16, 16)):
    """A random network of idea 100's shape: 5 -> hidden (ReLU) -> n_out (sigmoid), as float32 layers."""
    layers = []
    prev = 5
    for w in hidden:
        layers.append({"w": rng.normal(0, 0.5, (w, prev)).astype(np.float32), "b": rng.normal(0, 0.1, w).astype(np.float32),
                       "act": "relu"})
        prev = w
    layers.append({"w": rng.normal(0, 0.5, (n_out, prev)).astype(np.float32), "b": rng.normal(0, 0.5, n_out).astype(np.float32),
                   "act": "sigmoid"})
    return layers


def exact_logits(layers, x):
    h = np.asarray(x, np.float64)
    for L in layers[:-1]:
        h = np.maximum(np.asarray(L["w"], np.float64) @ h + L["b"], 0.0)
    return np.asarray(layers[-1]["w"], np.float64) @ h + layers[-1]["b"]


def gemm_graph(layers):
    """The node and initializer lists of torch's export of nn.Sequential (Gemm transB 1, Relu, Sigmoid)."""
    nodes, inits, cur = [], {}, "camera"
    for i, L in enumerate(layers):
        inits[f"w{i}"], inits[f"b{i}"] = L["w"], L["b"]
        nodes.append({"op": "Gemm", "inputs": [cur, f"w{i}", f"b{i}"], "outputs": [f"g{i}"],
                      "attrs": {"alpha": 1.0, "beta": 1.0, "transB": 1}})
        out = "keep_prob" if L["act"] == "sigmoid" else f"a{i}"
        nodes.append({"op": "Sigmoid" if L["act"] == "sigmoid" else "Relu", "inputs": [f"g{i}"], "outputs": [out], "attrs": {}})
        cur = out
    return nodes, inits


# a 7-node tree: root 0 -> 1, 2; 1 -> 3, 4; 2 -> 5, 6; leaves 3..6 are groups 0..3
LEFT = [1, 3, 5, -1, -1, -1, -1]
RIGHT = [2, 4, 6, -1, -1, -1, -1]
GROUP = [-1, -1, -1, 0, 1, 2, 3]


class TestGraphReader(unittest.TestCase):
    def test_gemm_chain(self):
        layers = tiny_net(np.random.default_rng(1))
        nodes, inits = gemm_graph(layers)
        got = Q.mlp_layers_from_graph(nodes, inits)
        self.assertEqual([L["act"] for L in got], ["relu", "relu", "sigmoid"])
        for a, b in zip(got, layers):
            np.testing.assert_array_equal(a["w"], b["w"])
            np.testing.assert_array_equal(a["b"], b["b"])

    def test_matmul_add_chain_is_transposed(self):
        layers = tiny_net(np.random.default_rng(2), hidden=(8,))
        nodes, inits, cur = [], {}, "camera"
        for i, L in enumerate(layers):
            inits[f"w{i}"], inits[f"b{i}"] = L["w"].T.copy(), L["b"]
            nodes += [{"op": "MatMul", "inputs": [cur, f"w{i}"], "outputs": [f"m{i}"]},
                      {"op": "Add", "inputs": [f"m{i}", f"b{i}"], "outputs": [f"s{i}"]}]
            out = "keep_prob" if L["act"] == "sigmoid" else f"a{i}"
            nodes.append({"op": "Sigmoid" if L["act"] == "sigmoid" else "Relu", "inputs": [f"s{i}"], "outputs": [out]})
            cur = out
        got = Q.mlp_layers_from_graph(nodes, inits)
        np.testing.assert_array_equal(got[0]["w"], layers[0]["w"])

    def test_rejects_other_graphs(self):
        layers = tiny_net(np.random.default_rng(3))
        nodes, inits = gemm_graph(layers)
        bad = [dict(n) for n in nodes]
        bad[0] = dict(bad[0], attrs={"alpha": 2.0, "beta": 1.0, "transB": 1})
        with self.assertRaises(ValueError):
            Q.mlp_layers_from_graph(bad, inits)
        with self.assertRaises(ValueError):  # no sigmoid at the end
            Q.mlp_layers_from_graph(nodes[:-1], inits)
        tanh = [dict(n) for n in nodes]
        tanh[1] = dict(tanh[1], op="Tanh")
        with self.assertRaises(ValueError):
            Q.mlp_layers_from_graph(tanh, inits)


class TestWeightFile(unittest.TestCase):
    def test_quantize_error_is_a_bound(self):
        w = np.random.default_rng(4).normal(0, 0.3, (9, 33)).astype(np.float32)
        for kind in Q.WEIGHT_KINDS:
            q = Q.quantize_rows(w, kind)
            recon = q["payload"].astype(np.float64) * (q["scale"][:, None] if kind == "i8" else 1.0)
            err = np.abs(w.astype(np.float64) - recon).max(axis=1)
            self.assertTrue((q["err"].astype(np.float64) >= err).all(), kind)
            if kind == "f32":
                self.assertTrue((q["err"] == 0).all())
        q = Q.quantize_rows(np.zeros((2, 4), np.float32), "i8")
        self.assertTrue((q["payload"] == 0).all() and (q["err"] == 0).all())
        with self.assertRaises(ValueError):
            Q.quantize_rows(np.full((1, 2), 1e6, np.float32), "f16")
        with self.assertRaises(ValueError):
            Q.quantize_rows(w, "bf16")

    def test_round_trip_and_size(self):
        layers = tiny_net(np.random.default_rng(5), n_out=11, hidden=(16,))
        for kind in Q.WEIGHT_KINDS:
            data = Q.mlp_bytes(layers, kind)
            self.assertEqual(data[:8], b"X125MLP1")
            item = {"f32": 4, "f16": 2, "i8": 1}[kind]
            want = 16 + (16 + 16 * 5 * 4 + 16 * 4 + 16 * 4) + (16 + 11 * 16 * item + 11 * 4 + (11 * 4 if kind == "i8" else 0)
                                                               + 11 * 4)
            self.assertEqual(len(data), want, kind)
            back = Q.parse_mlp_bytes(data)
            self.assertEqual([L["type"] for L in back], ["f32", kind])
            np.testing.assert_array_equal(back[0]["w"], layers[0]["w"])  # hidden layers stay float32
            if kind == "f32":
                np.testing.assert_array_equal(back[1]["w"], layers[1]["w"])
            with self.assertRaises(ValueError):
                Q.parse_mlp_bytes(data + b"\0")

    def test_format_constants_match_the_tool(self):
        self.assertIn("{ 'X', '1', '2', '5', 'M', 'L', 'P', '1' }", MLP_HPP)
        self.assertIn(f"kMlpVersion = {Q.MLP_VERSION};", MLP_HPP)
        self.assertIn("kSumOrderSlack = 1e-5f", MLP_HPP)
        self.assertEqual(Q.SUM_ORDER_SLACK, 1e-5)


class TestNativeRule(unittest.TestCase):
    def test_logit_threshold(self):
        self.assertEqual(Q.logit_threshold(0.5), 0.0)
        self.assertAlmostEqual(Q.logit_threshold(0.25), math.log(1 / 3))
        self.assertEqual(Q.logit_threshold(0.0), -math.inf)
        self.assertEqual(Q.logit_threshold(1.0), math.inf)
        # sigmoid(z) >= tau <=> z >= logit(tau), at idea 136's very low taus too
        for tau in (0.0022661983966827393, 0.3, 0.9):
            t = Q.logit_threshold(tau)
            self.assertGreaterEqual(1 / (1 + math.exp(-(t + 1e-9))), tau)
            self.assertLess(1 / (1 + math.exp(-(t - 1e-6))), tau)

    def test_margin_bounds_the_logit_error(self):
        rng = np.random.default_rng(6)
        layers = tiny_net(rng, n_out=40, hidden=(32, 32))
        for kind in Q.WEIGHT_KINDS:
            stored = Q.parse_mlp_bytes(Q.mlp_bytes(layers, kind))
            for _ in range(50):
                x = np.append(rng.normal(size=4), 1.0).astype(np.float32)
                z, m = Q.native_logits(stored, x)
                self.assertTrue((np.abs(z - exact_logits(layers, x)) <= m).all(), kind)

    def test_lazy_walk_never_drops_what_float32_keeps(self):
        rng = np.random.default_rng(7)
        layers = tiny_net(rng, n_out=7, hidden=(16,))
        for kind in Q.WEIGHT_KINDS:
            stored = Q.parse_mlp_bytes(Q.mlp_bytes(layers, kind))
            for _ in range(200):
                x = np.append(rng.normal(size=4), 1.0).astype(np.float32)
                tau = float(rng.uniform(0.05, 0.95))
                prob = 1.0 / (1.0 + np.exp(-exact_logits(layers, x)))
                want, tested = Q.walk_one(prob, tau, LEFT, RIGHT, GROUP, 4)
                z, m = Q.native_logits(stored, x)
                kept, visited, unsure = Q.lazy_walk(z, m, Q.logit_threshold(tau), LEFT, RIGHT, GROUP, 4)
                self.assertTrue((kept | ~want).all(), f"{kind}: a group the float32 network keeps was dropped")
                self.assertLessEqual(unsure, visited)
                if kind == "f32" and not (np.abs(exact_logits(layers, x) - Q.logit_threshold(tau)) < 1e-4).any():
                    self.assertEqual(list(kept), list(want))
                    self.assertEqual(visited, tested)

    def test_lazy_walk_evaluates_only_tested_nodes(self):
        z = np.array([5.0, -5.0, 5.0, 9.0, 9.0, 9.0, -9.0])  # node 1 dropped: its leaves 3, 4 are never evaluated
        kept, visited, unsure = Q.lazy_walk(z, np.zeros(7), 0.0, LEFT, RIGHT, GROUP, 4)
        self.assertEqual(list(kept), [False, False, True, False])
        self.assertEqual(visited, 5)
        self.assertEqual(unsure, 0)
        kept, visited, unsure = Q.lazy_walk(z, np.full(7, 6.0), 0.0, LEFT, RIGHT, GROUP, 4)  # wide margins: unsure -> keep
        self.assertEqual(list(kept), [True, True, True, False])
        self.assertEqual(visited, 7)


class TestBudget(unittest.TestCase):
    def test_no_budget_runs_every_miss(self):
        self.assertEqual(Q.budget_decisions([True, False, True], [1e9, 0, 1e9], 0.0, 0.0), ["run", "hit", "run"])

    def test_debt_makes_fallbacks_until_paid(self):
        # 10 ns per frame, cap 30: the first miss runs (credit 10 -> -40), the next 4 frames' misses fall back, then it runs.
        d = Q.budget_decisions([True] * 7, [50.0] * 7, 10.0, 30.0)
        self.assertEqual(d, ["run", "fallback", "fallback", "fallback", "run", "fallback", "fallback"])

    def test_hits_accrue_credit_up_to_the_cap(self):
        # ten hits fill the credit to the cap (30, not 100); a 50 ns miss runs (-> -20), the next one falls back (-20 + 10 < 0)
        d = Q.budget_decisions([False] * 10 + [True, True], [0.0] * 10 + [50.0, 50.0], 10.0, 30.0)
        self.assertEqual(d, ["hit"] * 10 + ["run", "fallback"])
        # a 40 ns miss leaves -10; the next frame's 10 ns bring it to 0, which may run
        self.assertEqual(Q.budget_decisions([False] * 10 + [True, True], [0.0] * 10 + [40.0, 40.0], 10.0, 30.0)[-2:],
                         ["run", "run"])

    def test_tool_rule_text(self):
        self.assertIn("return std::min(cap, credit + perFrame);", TOOL)
        self.assertIn("return credit >= 0.0;", TOOL)
        self.assertIn("arm.credit -= static_cast<double>(ph.features + ph.infer + ph.walk + ph.ranges + ph.upload);", TOOL)


def bench_rows():
    def row(net, engine, threads, median, drop=0, keep=0, kept_total=1000):
        return {"net": net, "engine": engine, "threads": threads, "frames": 240, "median_ns": median, "p90_ns": median * 1.2,
                "mean_ns": median, "units_mean": 90.0, "unsure_mean": 0.0, "nodes": 100, "ref_kept_total": kept_total,
                "frames_mask_differs": 0, "extra_drop": drop, "extra_keep": keep, "output_bytes": 1}
    rows = []
    for net in ("net_seed1", "net_seed2"):
        rows += [row(net, "ort_t1", 1, 300e3), row(net, "ort_t4", 4, 150e3), row(net, "ort_t8", 8, 160e3),
                 row(net, "native_f32", 1, 120e3), row(net, "native_f16", 1, 70e3, keep=5),
                 row(net, "native_i8", 1, 50e3, keep=500)]
    return rows


class TestEnginePick(unittest.TestCase):
    def test_fastest_within_the_limits(self):
        pick = Q.pick_engine(bench_rows(), 0.0005, 0.02)
        self.assertEqual(pick["engine"], "native_f16")  # i8 keeps 50 % extra cells: out
        out = {t["engine"]: t for t in pick["table"]}
        self.assertFalse(out["native_i8"]["eligible"])
        self.assertIn("extra keep share", out["native_i8"]["why"])
        self.assertEqual(out["ort_t4"]["score_ns"], 300e3)

    def test_extra_drops_exclude_an_engine(self):
        rows = [dict(r, extra_drop=10) if r["engine"].startswith("native") else r for r in bench_rows()]
        self.assertEqual(Q.pick_engine(rows, 0.0005, 0.02)["engine"], "ort_t4")

    def test_reference_wins_a_tie_and_must_exist(self):
        rows = [dict(r, median_ns=100.0) for r in bench_rows()]
        self.assertEqual(Q.pick_engine(rows, 0.0005, 0.02)["engine"], "ort_t1")
        with self.assertRaises(ValueError):
            Q.pick_engine([r for r in bench_rows() if r["engine"] != "ort_t1"], 0.0005, 0.02)

    def test_engine_benched_on_one_arm_only_is_out(self):
        rows = [r for r in bench_rows() if not (r["engine"] == "native_f16" and r["net"] == "net_seed2")]
        self.assertEqual(Q.pick_engine(rows, 0.0005, 0.02)["engine"], "native_f32")

    def test_engine_flags(self):
        self.assertEqual(Q.engine_flags("ort_t8", {}), ["--engine", "ort", "--ort-threads", "8"])
        w = {"net_seed2": {"f16": "B2"}, "net_seed1": {"f16": "B1"}}
        self.assertEqual(Q.engine_flags("native_f16", w),
                         ["--engine", "native", "--net-weights", "net_seed1=B1", "--net-weights", "net_seed2=B2"])
        for bad in ("ort_t0", "native_bf16", "gpu"):
            with self.assertRaises(ValueError):
                Q.engine_flags(bad, w)

    def test_read_bench(self):
        lines = ["# nosp_x125_live_rebuilt infer bench v1", "# frames=2 flush_mb=64 threads=1,4,8 avx2_cpu=1",
                 ",".join(Q.BENCH_COLUMNS), "net_seed1,ort_t1,1,2,10.0,12.0,11.0,5.000,0.000,7,9,0,0,0,7168", "# flush_sink=3"]
        header, rows = Q.read_bench(lines)
        self.assertEqual(header["threads"], "1,4,8")
        self.assertEqual(rows[0]["engine"], "ort_t1")
        self.assertEqual(rows[0]["median_ns"], 10.0)
        with self.assertRaises(ValueError):
            Q.read_bench(["net,engine", "a,b"])

    def test_bench_columns_match_the_tool(self):
        self.assertIn('"' + ",".join(Q.BENCH_COLUMNS[:12]) + ',"', TOOL)


def frame(hit=0, fallback=0, **phases):
    r = {k: 0.0 for k in Q.FRAME_COLUMNS if k.endswith("_ns")}
    r.update(hit=hit, fallback=fallback, units_evaluated=0, unsure_units=0)
    r.update(phases)
    r["cpu_ns"] = sum(r[k] for k in Q.CPU_PHASES)
    return r


class TestReportedShares(unittest.TestCase):
    def test_path_shares(self):
        rows = [frame(hit=1)] * 6 + [frame()] * 3 + [frame(fallback=1)]
        sh = Q.path_shares(rows)
        self.assertAlmostEqual(sh["hit"], 0.6)
        self.assertAlmostEqual(sh["run"], 0.3)
        self.assertAlmostEqual(sh["fallback"], 0.1)
        self.assertAlmostEqual(sh["fallback_of_misses"], 0.25)
        self.assertTrue(math.isnan(Q.path_shares([])["hit"]))

    def test_phase_summary(self):
        rows = [frame(hit=1, lookup_ns=10.0, draw_submit_ns=4.0),
                frame(lookup_ns=30.0, features_ns=10.0, infer_ns=60.0, walk_mask_ns=20.0, ranges_ns=8.0, upload_ns=2.0,
                      units_evaluated=90),
                frame(fallback=1, lookup_ns=20.0)]
        ph = Q.phase_summary(rows)
        self.assertEqual(ph["misses_ran"], 1)
        self.assertEqual(ph["miss_mean_infer_ns"], 60.0)
        self.assertEqual(ph["miss_mean_total_ns"], 100.0)
        self.assertAlmostEqual(ph["miss_share_infer_ns"], 0.6)
        self.assertEqual(ph["units_evaluated_mean"], 90.0)
        self.assertAlmostEqual(ph["lookup_mean_ns"], 20.0)
        self.assertAlmostEqual(ph["network_per_frame_ns"], 80.0 / 3)
        self.assertAlmostEqual(ph["cpu_per_frame_ns"], (10.0 + 130.0 + 20.0) / 3)

    def test_counted_ratio(self):
        cr = Q.counted_ratio([0.0, 30.0], [50.0, 50.0], [100.0, 100.0])
        self.assertAlmostEqual(cr["counted_ratio"], 130.0 / 200.0)
        self.assertAlmostEqual(cr["cpu_over_full"], 0.15)
        self.assertAlmostEqual(cr["live_gpu_over_full"], 0.5)
        with self.assertRaises(ValueError):
            Q.counted_ratio([1.0], [1.0], [0.0])
        with self.assertRaises(ValueError):
            Q.counted_ratio([1.0], [1.0, 2.0], [1.0])

    def test_cpu_is_the_sum_of_the_phases_in_the_tool(self):
        self.assertIn("cpuNs[u] = p.lookup + p.features + p.infer + p.walk + p.ranges + p.upload;", TOOL)
        self.assertEqual(Q.CPU_PHASES, ("lookup_ns", "features_ns", "infer_ns", "walk_mask_ns", "ranges_ns", "upload_ns"))


def body_of(src: str, signature: str) -> str:
    """The text of a C++ function body starting at `signature` (balanced braces)."""
    at = src.index(signature)
    open_at = src.index("{", at)
    depth = 0
    for i in range(open_at, len(src)):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        if depth == 0:
            return src[open_at:i + 1]
    raise AssertionError(f"unbalanced body of {signature}")


class TestToolRework(unittest.TestCase):
    def test_frame_columns_in_order(self):
        self.assertIn('"' + ",".join(Q.FRAME_COLUMNS[:12]) + ',"', TOOL)
        self.assertIn('"' + ",".join(Q.FRAME_COLUMNS[12:]) + '\\n"', TOOL)

    def test_miss_path_allocates_nothing_and_waits_for_nothing(self):
        for sig in ("void LookupOrMiss(", "inline LazyCounts LazyWalk(", "void Hidden() noexcept", "float Logit(std::size_t k)"):
            src = TOOL if sig.startswith("void LookupOrMiss") else MLP_HPP
            body = body_of(src, sig)
            for token in ALLOC_TOKENS:
                self.assertNotIn(token, body, f"{sig} allocates: {token}")
        miss = body_of(TOOL, "void LookupOrMiss(")
        self.assertNotIn("GlFinish", miss)
        self.assertNotIn("Upload(", miss)

    def test_no_index_rebuild_in_the_timed_loop(self):
        body = re.search(r"\[timed-loop begin\](.*?)\[timed-loop end\]", TOOL, re.S).group(1)
        for token in ("Upload(", "BufferSubData", "WeldTriangles", "BuildLayout", ".Create("):
            self.assertNotIn(token, body)
        self.assertIn("MultiDraw(bound.counts, bound.offsets, bound.ranges)", TOOL)

    def test_failed_load_does_not_touch_the_network(self):
        # fix 2026-11-16: a rejected file used to leave its hidden layers in layers_, so Logit() read a hidden layer as the
        # output layer (the self-check's "LazyWalk with a float32 output layer is idea 100's walk" failed after the negative
        # loads). The load now parses into a local list and commits only on success; the self-check uses its own object.
        load = body_of(MLP_HPP, "bool LoadFromBytes(")
        self.assertNotIn("layers_.clear()", load)
        self.assertNotIn("layers_.push_back", load)
        self.assertEqual(load.count("layers_ = std::move(layers);"), 1)
        self.assertLess(load.index("trailing bytes"), load.index("layers_ = std::move(layers);"))
        sc = body_of(TOOL, "int RunToolSelfCheck()")
        self.assertIn("rejected.LoadFromBytes(bytes.data(), bytes.size() - 1, 5, 3, mlpErr)", sc)
        self.assertIn("a rejected load leaves a loaded network unchanged (transactional)", sc)

    def test_lookup_tests_the_last_slot_first(self):
        self.assertIn("arm.cache.Find(eye.x, eye.y, eye.z, arm.lastSlot)", TOOL)
        self.assertIn("int Find(double x, double y, double z, int hint = -1)", CACHE_HPP)

    def test_ort_session_options_are_explicit(self):
        for text in ("options.SetIntraOpNumThreads(intraThreads);", "options.SetInterOpNumThreads(1);",
                     "GraphOptimizationLevel::ORT_ENABLE_ALL", "ExecutionMode::ORT_SEQUENTIAL"):
            self.assertIn(text, NET_HPP)
        self.assertNotIn("SetIntraOpNumThreads(1)", NET_HPP)
        self.assertIn("ort_threads=%u", TOOL)

    def test_bench_mode_and_flags(self):
        for flag in ("--bench-infer", "--bench-threads", "--bench-frames", "--bench-flush-mb", "--engine", "--ort-threads",
                     "--net-weights", "--miss-budget-share", "--miss-budget-cap-frames"):
            self.assertIn(f'"{flag}"', TOOL)
        self.assertIn("flushCaches();", TOOL)
        self.assertIn('"_infer_bench.csv"', TOOL)

    def test_self_check_covers_the_new_paths(self):
        sc = body_of(TOOL, "int RunToolSelfCheck()")
        for text in ("HalfToFloat", "LogitThreshold", "LoadFromBytes", "LazyWalk never drops", "AccrueCredit", "MissMayRun",
                     "Find tests the hinted slot first", "ParseThreadList", "ParseWeightSpec"):
            self.assertIn(text, sc)

    def test_avx2_only_on_this_ideas_source(self):
        cml = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn('set_source_files_properties(src/nosp_x125_live_rebuilt.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")', cml)
        self.assertNotIn("target_compile_options(nosp_x125_live_rebuilt PRIVATE /arch:AVX2", cml)
        self.assertIn("CpuHasAvx2FmaF16c", TOOL)


class TestFlowAndConfig(unittest.TestCase):
    def test_config_blocks(self):
        ep, mb = CFG["engine_pick"], CFG["miss_budget"]
        self.assertEqual(ep["bench_threads"], [1, 4, 8])
        self.assertEqual(ep["weight_kinds"], list(Q.WEIGHT_KINDS))
        self.assertNotEqual(ep["bench_path_seed"], CFG["path_seed"])  # bench paths are held out from the timed ones
        self.assertGreater(mb["share_of_full_draw"], 0.0)
        self.assertGreaterEqual(mb["cap_frames"], 1)

    def test_gate_is_unchanged(self):
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("median_ratio_vs_full", "<", 1.0), ("ci_upper_vs_full", "<", 1.0)])
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertEqual(CFG["bootstrap_seed"], 20261109)
        self.assertEqual(CFG["path_seed"], 20261299)

    def test_changed_pins_are_empty_or_sha256(self):
        # empty until the main session pins them, then a sha256 (main session 2026-11-16)
        ok = lambda v: v == "" or (len(v) == 64 and set(v) <= set("0123456789abcdef"))
        self.assertTrue(ok(CFG["tool_sha256"]))
        for rel, pin in CFG["pins"].items():
            if rel.startswith("playground/125_occlusion_live_cache_rebuilt/"):
                self.assertTrue(ok(pin), rel)

    def test_flow_passes_the_pick_and_the_budget(self):
        self.assertIn("Q.pick_engine(bench", FLOW)
        self.assertIn("Q.engine_flags(engine, weight_paths)", FLOW)
        self.assertIn('"--miss-budget-share"', FLOW)
        self.assertIn('pick["engine"], ctx.out["weights"][mesh]', FLOW)

    def test_rework_is_logged(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertIn("2026-11-16 (owner request", readme)
        self.assertIn("2026-11-16 (owner request", PLAN.read_text(encoding="utf-8"))


class TestPinnedOnnx(unittest.TestCase):
    """The chain reader on a real export of idea 136, checked against onnxruntime (skipped without the file or the packages)."""
    QUICK = REPO / "playground/_output/136_occlusion_node_pruning_cap_usable/quick/05_train/quick_pair/seed1337/node_net_seed1337.onnx"

    def test_reader_matches_onnxruntime(self):
        try:
            import onnx  # type: ignore
            from onnx import numpy_helper  # type: ignore
            import onnxruntime as ort  # type: ignore
        except ImportError:
            self.skipTest("onnx / onnxruntime are not installed")
        if not self.QUICK.is_file():
            self.skipTest("idea 136's quick network is not present")
        model = onnx.load(str(self.QUICK))
        inits = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
        nodes = [{"op": n.op_type, "inputs": list(n.input), "outputs": list(n.output),
                  "attrs": {a.name: onnx.helper.get_attribute_value(a) for a in n.attribute}} for n in model.graph.node]
        layers = Q.mlp_layers_from_graph(nodes, inits)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        sess = ort.InferenceSession(str(self.QUICK), opts, providers=["CPUExecutionProvider"])
        rng = np.random.default_rng(8)
        x = np.concatenate([rng.normal(size=(16, 3)), rng.uniform(0, 2, (16, 1)), np.ones((16, 1))], axis=1).astype(np.float32)
        x[:, :3] /= np.linalg.norm(x[:, :3], axis=1, keepdims=True)
        want = sess.run(["keep_prob"], {"camera": x})[0]
        for kind in Q.WEIGHT_KINDS:
            stored = Q.parse_mlp_bytes(Q.mlp_bytes(layers, kind))
            for row, p in zip(x, want):
                z, m = Q.native_logits(stored, row)
                lo = 1.0 / (1.0 + np.exp(-(z - m))) - 1e-6  # ort's float32 sigmoid: compared in probability space
                hi = 1.0 / (1.0 + np.exp(-(z + m))) + 1e-6
                self.assertTrue(((p >= lo) & (p <= hi)).all(), kind)


if __name__ == "__main__":
    unittest.main()
