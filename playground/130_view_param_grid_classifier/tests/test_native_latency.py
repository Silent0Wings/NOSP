"""
Idea 130, rework 2026-11-16 (owner request): pure tests of scripts/native_latency.py (the X130MLP1 weights file, the
numpy forward, the tool's CSV files, latency statistics, the variant choice, the CUDA check and the BF16 rule), and text
checks of the native tool (cpp/), its build script, the config's train / latency blocks and the flow's new stage.
No GPU, no built tool, no training. One test runs the network's CPU forward through torch when torch is installed
(skipped otherwise), to check that the weights file maps torch's state dict the way build_grid_net uses it.

    python -m pytest -q playground/130_view_param_grid_classifier/tests
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
ROOT = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(ROOT / "playground" / "_shared"))

import grid_classifier_core as G  # noqa: E402
import native_latency as NL  # noqa: E402
from rule9_patterns import check_file  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "grid_classifier.json").read_text(encoding="utf-8"))
CPP = IDEA / "cpp" / "src" / "nosp_x130_infer.cpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
BUILD = IDEA / "cpp" / "build_tool.bat"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "grid_classifier_core.py"
NATIVE = IDEA / "scripts" / "native_latency.py"


def _state(rng, in_dim=30, hidden=16, classes=21):
    def r(*shape):
        return rng.normal(0.0, 0.3, size=shape).astype(np.float32)
    return {"body.0.weight": r(hidden, in_dim), "body.0.bias": r(hidden), "body.2.weight": r(hidden, hidden),
            "body.2.bias": r(hidden), "logits.weight": r(classes, hidden), "logits.bias": r(classes),
            "offset.weight": r(classes, hidden), "offset.bias": r(classes)}


# -- weights file ------------------------------------------------------------------------------------------------------

def test_weights_file_round_trip_and_layout(tmp_path):
    state = _state(np.random.default_rng(1))
    path = tmp_path / "m.x130w"
    dims = NL.write_weights(state, path, t_lo=G.T_LO, t_hi=G.T_HI)
    assert dims == {"in_dim": 30, "hidden": 16, "classes": 21, "offsets": 21}
    raw = path.read_bytes()
    assert raw[:8] == b"X130MLP1" and NL.HEADER.size == 32
    assert len(raw) == 32 + 4 * sum(np.asarray(v).size for v in state.values())
    assert struct.unpack_from("<IIII", raw, 8) == (30, 16, 21, 21)
    back = NL.read_weights(path)
    for k in NL.STATE_KEYS:
        np.testing.assert_array_equal(back[k], state[k])
    assert back["t_lo"] == pytest.approx(G.T_LO) and back["t_hi"] == pytest.approx(G.T_HI)
    # The first float after the header is W1[0][0] (row-major [out][in], torch's Linear layout).
    assert struct.unpack_from("<f", raw, 32)[0] == pytest.approx(float(state["body.0.weight"][0, 0]))
    assert struct.unpack_from("<f", raw, 36)[0] == pytest.approx(float(state["body.0.weight"][0, 1]))


def test_weights_file_rejects_bad_files(tmp_path):
    state = _state(np.random.default_rng(2))
    path = tmp_path / "m.x130w"
    NL.write_weights(state, path, t_lo=0.02, t_hi=0.98)
    raw = path.read_bytes()
    for name, data in (("magic", b"Y" + raw[1:]), ("short", raw[:-4]), ("trailing", raw + b"\0\0\0\0"),
                       ("header", raw[:10])):
        bad = tmp_path / f"{name}.x130w"
        bad.write_bytes(data)
        with pytest.raises(ValueError):
            NL.read_weights(bad)


def test_write_weights_rejects_wrong_shapes_nonfinite_and_bad_range(tmp_path):
    state = _state(np.random.default_rng(3))
    wrong = dict(state, **{"body.2.bias": np.zeros(5, dtype=np.float32)})
    with pytest.raises(ValueError):
        NL.write_weights(wrong, tmp_path / "a", t_lo=0.02, t_hi=0.98)
    nan = dict(state)
    nan["logits.bias"] = state["logits.bias"].copy()
    nan["logits.bias"][0] = np.nan
    with pytest.raises(ValueError):
        NL.write_weights(nan, tmp_path / "b", t_lo=0.02, t_hi=0.98)
    with pytest.raises(ValueError):
        NL.write_weights(state, tmp_path / "c", t_lo=0.9, t_hi=0.1)


def test_mlp_forward_with_zero_weights_is_the_biases():
    state = {k: np.zeros_like(v) for k, v in _state(np.random.default_rng(4)).items()}
    state["logits.bias"] = np.arange(21, dtype=np.float32)
    state["offset.bias"] = np.zeros(21, dtype=np.float32)
    w = dict(state, t_lo=0.02, t_hi=0.98)
    logits, offset = NL.mlp_forward(w, np.ones((3, 30)))
    np.testing.assert_allclose(logits, np.tile(np.arange(21.0), (3, 1)))
    np.testing.assert_allclose(offset, 0.5)        # t_lo + span * sigmoid(0)


def test_mlp_forward_matches_a_hand_computation():
    rng = np.random.default_rng(5)
    state = _state(rng, in_dim=4, hidden=3)
    x = rng.normal(size=(2, 4))
    silu = lambda z: z / (1 + np.exp(-z))  # noqa: E731
    h = silu(x @ state["body.0.weight"].T.astype(float) + state["body.0.bias"])
    h = silu(h @ state["body.2.weight"].T.astype(float) + state["body.2.bias"])
    want_l = h @ state["logits.weight"].T.astype(float) + state["logits.bias"]
    want_o = 0.1 + 0.8 / (1 + np.exp(-(h @ state["offset.weight"].T.astype(float) + state["offset.bias"])))
    logits, offset = NL.mlp_forward(dict(state, t_lo=0.1, t_hi=0.9), x)
    np.testing.assert_allclose(logits, want_l, rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(offset, want_o, rtol=1e-6, atol=1e-6)
    with pytest.raises(ValueError):
        NL.mlp_forward(dict(state, t_lo=0.1, t_hi=0.9), np.ones((2, 5)))


def test_mlp_forward_equals_build_grid_net_through_the_weights_file(tmp_path):
    torch = pytest.importorskip("torch")
    torch.manual_seed(0)
    model = G.build_grid_net(G.ARM_GRID, in_dim=30, hidden=128, offset_count=25).eval()
    path = tmp_path / "net.x130w"
    NL.write_weights({k: v.numpy() for k, v in model.state_dict().items()}, path, t_lo=G.T_LO, t_hi=G.T_HI)
    x = np.random.default_rng(6).normal(size=(8, 30)).astype(np.float32)
    with torch.no_grad():
        want_l, want_o = (t.numpy() for t in model(torch.from_numpy(x)))
    logits, offset = NL.mlp_forward(NL.read_weights(path), x)
    assert NL.max_abs_diff(logits, want_l) < 1e-5
    assert NL.max_abs_diff(offset, want_o) < 1e-6


def test_max_abs_diff():
    assert NL.max_abs_diff(np.array([1.0, 2.0]), np.array([1.5, 1.0])) == 1.0
    with pytest.raises(ValueError):
        NL.max_abs_diff(np.zeros(2), np.zeros(3))


# -- tool I/O ----------------------------------------------------------------------------------------------------------

def test_write_features_f32(tmp_path):
    f = np.arange(6, dtype=np.float64).reshape(2, 3)
    path = tmp_path / "f.f32"
    assert NL.write_features_f32(f, path) == (2, 3)
    np.testing.assert_array_equal(np.frombuffer(path.read_bytes(), dtype="<f4"), np.arange(6, dtype=np.float32))
    for bad in (np.zeros((0, 3)), np.zeros(3), np.array([[np.inf, 0.0]])):
        with pytest.raises(ValueError):
            NL.write_features_f32(bad, path)


def test_parse_variants():
    assert NL.parse_variants(["ort:1", "ort:4", "avx2:1"]) == [("ort", 1), ("ort", 4), ("avx2", 1)]
    for bad in (["avx2:2"], ["gpu:1"], ["ort:0"], ["ort"], ["ort:x"], []):
        with pytest.raises(ValueError):
            NL.parse_variants(bad)


def test_read_calls_and_check_csv(tmp_path):
    calls = tmp_path / "p_calls.csv"
    calls.write_text("variant,backend,threads,round,call,row,ns\n"
                     "ort:1#0,ort,1,0,0,0,5000\nort:1#0,ort,1,0,1,1,7000\navx2:1#1,avx2,1,0,0,0,900\n", encoding="utf-8")
    got = NL.read_calls_csv(calls)
    assert set(got) == {"ort:1#0", "avx2:1#1"}
    np.testing.assert_array_equal(got["ort:1#0"]["ns"], [5000.0, 7000.0])
    assert got["avx2:1#1"]["backend"] == "avx2" and got["avx2:1#1"]["threads"] == 1
    check = tmp_path / "p_check.csv"
    check.write_text("variant,backend,threads,rows,max_abs_logit,max_abs_offset,argmax_disagree,argmax_disagree_clear\n"
                     "avx2:1#1,avx2,1,40,2.5e-06,1e-07,1,0\n", encoding="utf-8")
    c = NL.read_check_csv(check)["avx2:1#1"]
    assert c["rows"] == 40 and c["max_abs_logit"] == 2.5e-6 and c["argmax_disagree"] == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("variant,ns\nx,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        NL.read_calls_csv(bad)
    neg = tmp_path / "neg_calls.csv"
    neg.write_text("variant,backend,threads,round,call,row,ns\nort:1#0,ort,1,0,0,0,-1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        NL.read_calls_csv(neg)


def test_latency_stats_and_aa_ratio():
    st = NL.latency_stats(np.arange(1, 101) * 1000.0)        # 1 .. 100 us
    assert st["calls"] == 100 and st["mean_us"] == pytest.approx(50.5)
    assert st["p50_us"] == pytest.approx(50.5) and st["p95_us"] == pytest.approx(95.05)
    assert st["p99_us"] == pytest.approx(99.01) and st["max_us"] == 100.0
    assert NL.aa_ratio({"p50_us": 2.0}, {"p50_us": 2.2}) == pytest.approx(1.1)
    with pytest.raises(ValueError):
        NL.latency_stats(np.array([]))
    with pytest.raises(ValueError):
        NL.aa_ratio({"p50_us": 0.0}, {"p50_us": 1.0})


# -- the choice ----------------------------------------------------------------------------------------------------------

def _check(rows=40, logit=1e-6, offset=1e-7, clear=0):
    return {"rows": rows, "max_abs_logit": logit, "max_abs_offset": offset, "argmax_disagree": clear,
            "argmax_disagree_clear": clear}


def test_variant_eligible():
    assert NL.variant_eligible(_check(), 40, 1e-4) == (True, "ok")
    assert not NL.variant_eligible(None, 40, 1e-4)[0]
    assert not NL.variant_eligible(_check(rows=39), 40, 1e-4)[0]
    assert not NL.variant_eligible(_check(logit=1e-3), 40, 1e-4)[0]
    assert not NL.variant_eligible(_check(offset=1e-3), 40, 1e-4)[0]
    assert not NL.variant_eligible(_check(clear=1), 40, 1e-4)[0]


def _pool(**p50):
    stats, meta, checks = {}, {}, {}
    for i, (name, (v, p99)) in enumerate(p50.items()):
        backend, threads = name.split("_")
        label = f"{backend}:{threads}#{i}"
        stats[label] = {"p50_us": v, "p99_us": p99}
        meta[label] = {"backend": backend, "threads": int(threads)}
        checks[label] = _check()
    return stats, meta, checks


def test_pick_variant_takes_the_fastest_eligible_p50():
    stats, meta, checks = _pool(ort_1=(6.0, 9.0), ort_2=(8.0, 12.0), ort_4=(11.0, 30.0), avx2_1=(1.5, 2.0))
    got = NL.pick_variant(stats, meta, checks, 40, 1e-4)
    assert got["variant"] == "avx2:1" and got["label"] == "avx2:1#3" and got["threads"] == 1
    # The AVX2 MLP disagrees with ORT: it is never picked, however fast.
    checks["avx2:1#3"] = _check(logit=1e-2)
    got = NL.pick_variant(stats, meta, checks, 40, 1e-4)
    assert got["variant"] == "ort:1" and "differ" in got["reasons"]["avx2:1#3"]


def test_pick_variant_ties_go_to_lower_p99_then_fewer_threads_then_ort():
    stats, meta, checks = _pool(ort_1=(5.0, 9.0), ort_2=(5.0, 8.0))
    assert NL.pick_variant(stats, meta, checks, 40, 1e-4)["variant"] == "ort:2"
    stats, meta, checks = _pool(ort_4=(5.0, 8.0), ort_1=(5.0, 8.0))
    assert NL.pick_variant(stats, meta, checks, 40, 1e-4)["variant"] == "ort:1"
    stats, meta, checks = _pool(avx2_1=(5.0, 8.0), ort_1=(5.0, 8.0))
    assert NL.pick_variant(stats, meta, checks, 40, 1e-4)["variant"] == "ort:1"


def test_pick_variant_without_an_eligible_variant_raises():
    stats, meta, checks = _pool(ort_1=(5.0, 9.0))
    checks["ort:1#0"] = _check(rows=3)
    with pytest.raises(ValueError, match="no variant is eligible"):
        NL.pick_variant(stats, meta, checks, 40, 1e-4)


# -- training record -------------------------------------------------------------------------------------------------

def test_check_cuda_fails_loudly_without_a_gpu():
    NL.check_cuda(True, "2.8.0+cu126")
    with pytest.raises(RuntimeError, match="No CPU fallback"):
        NL.check_cuda(False, "2.8.0+cpu")
    with pytest.raises(RuntimeError, match="not CUDA"):
        NL.check_cuda(True, "2.8.0+cu126", device="cpu")


def test_torch_build_label():
    assert NL.torch_build_label("2.8.0+cu126", "12.6") == "2.8.0+cu126 (CUDA 12.6)"
    assert NL.torch_build_label("2.8.0+cpu", None) == "2.8.0+cpu (no CUDA)"


def test_keep_bf16_only_when_quality_is_kept():
    fp32 = {"val_top1": 0.70, "best_val_loss": 1.00}
    assert NL.keep_bf16(fp32, {"val_top1": 0.70, "best_val_loss": 1.00}, max_top1_drop=0.0, max_val_loss_rise=0.0)[0]
    assert NL.keep_bf16(fp32, {"val_top1": 0.72, "best_val_loss": 0.99}, max_top1_drop=0.0, max_val_loss_rise=0.0)[0]
    assert not NL.keep_bf16(fp32, {"val_top1": 0.69, "best_val_loss": 0.9}, max_top1_drop=0.0,
                            max_val_loss_rise=0.0)[0]
    assert not NL.keep_bf16(fp32, {"val_top1": 0.71, "best_val_loss": 1.01}, max_top1_drop=0.0,
                            max_val_loss_rise=0.0)[0]
    assert not NL.keep_bf16(fp32, {"val_top1": None, "best_val_loss": 1.0}, max_top1_drop=0.1,
                            max_val_loss_rise=0.1)[0]


# -- config, tool, build script, flow -------------------------------------------------------------------------------------

def test_config_train_block_is_cuda_fp32_and_bf16_off_by_default():
    t = CFG["train"]
    assert t["device"] == "cuda" and t["precision"] == "fp32"
    assert t["bf16_trial"] is False and t["bf16_max_top1_drop"] >= 0.0 and t["bf16_max_val_loss_rise"] >= 0.0


def test_config_latency_block():
    lat = CFG["latency"]
    assert lat["tool"] == "build-variants/x130/bin/nosp_x130_infer.exe"
    assert lat["tool_sha256"] == "" or re.fullmatch(r"[0-9a-f]{64}", lat["tool_sha256"])
    assert NL.parse_variants(lat["variants"]) == [("ort", 1), ("ort", 2), ("ort", 4), ("avx2", 1)]
    assert lat["iters"] % lat["rounds"] == 0 and lat["warmup"] > 0
    assert lat["seed"] != lat["confirm_seed"]
    assert 0.0 < float(lat["check_tol"]) <= 1e-3


def test_gate_latency_criterion_is_unchanged():
    crit = {c.metric: (c.op, c.threshold) for c in G.GATE_SPEC.criteria}
    assert crit["inference_latency_us"] == ("<", 100.0)


def test_native_tool_matches_the_python_side():
    src = CPP.read_text(encoding="utf-8")
    assert "{'X', '1', '3', '0', 'M', 'L', 'P', '1'}" in src          # NL.WEIGHTS_MAGIC
    assert "kClasses = 21" in src and "kTLo = 0.02f, kTHi = 0.98f" in src
    for needle in ("SetIntraOpNumThreads(threads)", "SetInterOpNumThreads(1)", "ORT_ENABLE_ALL", "ORT_SEQUENTIAL",
                   'AddFreeDimensionOverrideByName("batch_size", 1)', '"session.intra_op.allow_spinning", "0"',
                   "Ort::IoBinding", "BindOutput", "_MM_SET_FLUSH_ZERO_MODE", "steady_clock", "--self-check",
                   '"class_logits"', '"offset"', "CpuHasAvx2Fma"):
        assert needle in src, needle
    # The CSV columns the flow reads.
    assert "variant,backend,threads,round,call,row,ns" in src
    assert ",".join(NL.CALLS_COLUMNS) in src and ",".join(NL.CHECK_COLUMNS) in src
    # The ONNX batch axis the tool fixes is the one the export declares.
    assert '{0: "batch_size"}' in CORE.read_text(encoding="utf-8")
    assert G.GRID_OUTPUTS == ("class_logits", "offset")


def test_cmake_and_build_script():
    cm = CMAKE.read_text(encoding="utf-8")
    assert "add_executable(nosp_x130_infer src/nosp_x130_infer.cpp)" in cm and "/arch:AVX2" in cm
    assert "onnxruntime.lib" in cm and "add_subdirectory" not in cm.replace("never add_subdirectory'd", "")
    bat = BUILD.read_text(encoding="utf-8")
    assert r"build-variants\x130" in bat and "--target nosp_x130_infer" in bat and "--self-check" in bat
    assert CFG["latency"]["tool"].startswith("build-variants/x130/bin/")


def test_flow_has_the_latency_stage_between_guard_and_predict():
    src = RUN_FLOW.read_text(encoding="utf-8")
    names = re.findall(r'Stage\("([a-z_]+)"', src)
    assert names.index("guard") < names.index("latency") < names.index("predict")
    assert "NL.pick_variant(" in src and "NL.aa_ratio(" in src and "inference_latency_us=round(a[\"mean_us\"]" in src
    assert "latency.tool_sha256 is empty" in src            # the run is INCOMPLETE until the tool is pinned
    # The Python figure is reported only; the gated value comes from the native confirmation run.
    assert src.count("inference_latency_us=") == 1


def test_training_is_on_cuda_with_no_cpu_fallback():
    flow = RUN_FLOW.read_text(encoding="utf-8")
    seg = flow[flow.index("def stage_train_grid"):flow.index("def stage_export_onnx")]
    assert "NL.check_cuda(" in seg and "fc.StepFailed" in seg
    assert seg.index("NL.check_cuda(") < seg.index("G.train_grid_net(")
    core = CORE.read_text(encoding="utf-8")
    seg = core[core.index("def train_grid_net"):]
    assert "check_cuda(torch.cuda.is_available()" in seg and ".to(dev)" in seg
    assert "use_deterministic_algorithms(True" in seg and "CUBLAS_WORKSPACE_CONFIG" in seg
    assert "allow_tf32 = False" in seg and "manual_seed_all(seed)" in seg
    assert ".item()" not in seg                           # no host sync per minibatch
    assert ".gather(" not in seg                          # gather's CUDA backward is not deterministic
    for key in ("device", "torch_build", "precision"):
        assert f'"{key}"' in seg


def test_rule9_lint_is_clean_for_the_native_module():
    assert check_file(NATIVE) == []
