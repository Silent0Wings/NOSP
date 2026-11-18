"""Idea 157: unit tests of native_infer.py (numpy), and tests of the built tool nosp_x157_infer when it exists
(skipped otherwise): native features against idea 16's Python encoder, the network against the numpy forward, the
weights sha256 check at load, and the FORCED scalar fallback. The tool runs take well under a second and assert
nothing about time.

    tools/training/.venv/Scripts/python.exe -m pytest playground/157_grid_classifier_offset_bins/tests -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
for _p in (IDEA.parent / "_shared", IDEA / "scripts", REPO / "tools" / "training"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import native_infer as NI  # noqa: E402

CFG = json.loads((IDEA / "configs" / "offset_bins.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["latency"]["tool"]
CLASSES, K, HIDDEN, DIM = 21, 25, 128, 30
needs_tool = pytest.mark.skipif(not TOOL.is_file(), reason=f"{CFG['latency']['tool']} is not built (cpp/build_tool.bat)")


def _state(seed=0, hidden=HIDDEN):
    rng = np.random.default_rng(seed)
    shapes = [(hidden, DIM), (hidden,), (hidden, hidden), (hidden,), (CLASSES, hidden), (CLASSES,),
              (CLASSES * K, hidden), (CLASSES * K,)]
    return {k: (rng.random(s) * 0.5 - 0.25).astype(np.float32) for k, s in zip(NI.STATE_KEYS, shapes)}


# -- weights file ------------------------------------------------------------------------------------------------------

def test_weights_round_trip_and_sha(tmp_path):
    state = _state()
    path = tmp_path / "w.x157w"
    dims = NI.write_weights(state, path, bins=K, t_lo=0.02, t_hi=0.98)
    assert dims["in_dim"] == DIM and dims["hidden"] == HIDDEN and dims["classes"] == CLASSES and dims["bins"] == K
    assert dims["sha256"] == NI.sha256_file(path)
    back = NI.read_weights(path, dims["sha256"])
    assert all(np.array_equal(back[k], state[k]) for k in NI.STATE_KEYS)
    assert back["t_lo"] == pytest.approx(0.02) and back["sha256"] == dims["sha256"]
    assert path.stat().st_size == 32 + 4 * sum(v.size for v in state.values())


def test_a_changed_weights_file_is_refused_by_its_sha(tmp_path):
    path = tmp_path / "w.x157w"
    dims = NI.write_weights(_state(), path, bins=K, t_lo=0.02, t_hi=0.98)
    data = bytearray(path.read_bytes())
    data[200] ^= 1
    path.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="sha256"):
        NI.read_weights(path, dims["sha256"])


def test_weights_file_refuses_bad_content(tmp_path):
    state = _state()
    path = tmp_path / "w.x157w"
    NI.write_weights(state, path, bins=K, t_lo=0.02, t_hi=0.98)
    data = path.read_bytes()
    (tmp_path / "short").write_bytes(data[:-4])
    (tmp_path / "long").write_bytes(data + b"\0\0\0\0")
    (tmp_path / "magic").write_bytes(b"X130MLP1" + data[8:])
    for name in ("short", "long", "magic"):
        with pytest.raises(ValueError):
            NI.read_weights(tmp_path / name)
    bad = dict(state)
    bad["bins.bias"] = np.zeros(7, dtype=np.float32)
    with pytest.raises(ValueError):
        NI.write_weights(bad, tmp_path / "x", bins=K, t_lo=0.02, t_hi=0.98)
    bad = dict(state)
    bad["logits.bias"] = np.full(CLASSES, np.nan, dtype=np.float32)
    with pytest.raises(ValueError):
        NI.write_weights(bad, tmp_path / "x", bins=K, t_lo=0.02, t_hi=0.98)
    with pytest.raises(ValueError):
        NI.write_weights(state, tmp_path / "x", bins=K, t_lo=0.9, t_hi=0.1)


def test_mlp_forward_shapes_and_a_hand_case():
    state = {k: np.zeros_like(v) for k, v in _state().items()}
    state["logits.bias"][4] = 1.0
    state["bins.bias"][4 * K + 6] = 2.0
    logits, bins = NI.mlp_forward(state, np.ones((3, DIM)))
    assert logits.shape == (3, CLASSES) and bins.shape == (3, CLASSES * K)
    assert np.all(np.argmax(logits, axis=1) == 4) and np.all(np.argmax(bins, axis=1) == 4 * K + 6)
    with pytest.raises(ValueError):
        NI.mlp_forward(state, np.ones((3, DIM + 1)))


# -- tool inputs and outputs --------------------------------------------------------------------------------------------

def test_scene_and_views_files(tmp_path):
    cov = np.array([[1.0, 4.0, 5.0], [4.0, 2.0, 6.0], [5.0, 6.0, 3.0]])
    NI.write_scene_f64(tmp_path / "s", target=[0, 0, 0], up=[0, 1, 0], centroid=[1, 2, 3], extents=[4, 5, 6],
                       covariance=cov, pca_axis=[0, 0, 1])
    v = np.fromfile(tmp_path / "s", dtype="<f8")
    assert v.size == NI.SCENE_DOUBLES and v[12:18].tolist() == [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    with pytest.raises(ValueError):
        NI.write_scene_f64(tmp_path / "s", target=[0, 0, 0], up=[0, 1, 0], centroid=[1, 2, 3], extents=[4, 5, 6],
                           covariance=np.eye(2), pca_axis=[0, 0, 1])
    rows = NI.write_views_f32(tmp_path / "v", np.ones((5, 3)), np.full(5, 45.0))
    assert rows == 5 and np.fromfile(tmp_path / "v", dtype="<f4").reshape(5, 4)[2].tolist() == [1.0, 1.0, 1.0, 45.0]
    with pytest.raises(ValueError):
        NI.write_views_f32(tmp_path / "v", np.ones((5, 2)), np.full(5, 45.0))
    with pytest.raises(ValueError):
        NI.write_views_f32(tmp_path / "v", np.full((1, 3), np.inf), np.full(1, 45.0))


def test_calls_csv_and_statistics(tmp_path):
    path = tmp_path / "c.csv"
    lines = ["variant,backend,round,call,row,feature_ns,network_ns"]
    lines += [f"avx2#0,avx2,0,{i},{i},100.0,{1000.0 + i}" for i in range(100)]
    lines += [f"scalar#1,scalar,0,{i},{i},100.0,9000.0" for i in range(10)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    calls = NI.read_calls_csv(path)
    assert set(calls) == {"avx2#0", "scalar#1"} and calls["avx2#0"]["backend"] == "avx2"
    st = NI.decision_stats(calls["avx2#0"])
    assert st["feature"]["p50_us"] == pytest.approx(0.1)
    assert st["total"]["mean_us"] == pytest.approx(st["feature"]["mean_us"] + st["network"]["mean_us"])
    assert st["total"]["p50_us"] <= st["total"]["p95_us"] <= st["total"]["p99_us"] <= st["total"]["max_us"]
    assert 0.0 < st["feature_share_of_mean"] < 0.2 and st["total"]["calls"] == 100
    assert NI.aa_ratio(st["total"], st["total"]) == 1.0
    path.write_text(lines[0] + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        NI.read_calls_csv(path)
    path.write_text("variant,backend\n", encoding="utf-8")
    with pytest.raises(ValueError):
        NI.read_calls_csv(path)


def test_latency_stats_refuses_no_calls():
    with pytest.raises(ValueError):
        NI.latency_stats(np.array([]))
    with pytest.raises(ValueError):
        NI.aa_ratio({"p50_us": 0.0}, {"p50_us": 1.0})


# -- checks ----------------------------------------------------------------------------------------------------------------

def _reference(rows=40, seed=1):
    rng = np.random.default_rng(seed)
    logits = rng.normal(size=(rows, CLASSES))
    bins = rng.normal(size=(rows, CLASSES * K))
    cls = np.argmax(logits, axis=1)
    row = bins.reshape(rows, CLASSES, K)[np.arange(rows), cls]
    return logits, bins, cls, row, np.argmax(row, axis=1)


def test_check_outputs_accepts_equal_outputs():
    logits, bins, cls, row, k = _reference()
    c = NI.check_outputs(logits + 1e-6, row - 1e-6, cls, k, logits, bins, 1e-4)
    assert c["rows"] == 40 and c["class_disagree"] == 0 and c["bin_disagree"] == 0
    assert NI.variant_eligible(c, 40, 1e-4) == (True, "ok")


def test_check_outputs_flags_a_clear_wrong_decision_and_a_drift():
    logits, bins, cls, row, k = _reference()
    wrong_k = k.copy()
    wrong_k[0] = (k[0] + 1) % K
    c = NI.check_outputs(logits, row, cls, wrong_k, logits, bins, 1e-9)
    assert c["bin_disagree"] == 1 and c["bin_disagree_clear"] == 1
    assert NI.variant_eligible(c, 40, 1e-9)[0] is False
    wrong_c = cls.copy()
    wrong_c[3] = (cls[3] + 1) % CLASSES
    c = NI.check_outputs(logits, row, wrong_c, k, logits, bins, 1e-9)
    assert c["class_disagree"] == 1 and c["class_disagree_clear"] == 1
    c = NI.check_outputs(logits + 0.01, row, cls, k, logits, bins, 1e-4)
    assert NI.variant_eligible(c, 40, 1e-4)[0] is False
    assert NI.variant_eligible(None, 40, 1e-4)[0] is False
    assert NI.variant_eligible(NI.check_outputs(logits, row, cls, k, logits, bins, 1e-4), 41, 1e-4)[0] is False


def test_a_near_tie_is_not_a_clear_disagreement():
    logits = np.zeros((1, CLASSES))
    logits[0, 0], logits[0, 1] = 1.0, 1.0 - 1e-7
    bins = np.zeros((1, CLASSES * K))
    c = NI.check_outputs(logits, np.zeros((1, K)), np.array([1]), np.array([0]), logits, bins, 1e-4)
    assert c["class_disagree"] == 1 and c["class_disagree_clear"] == 0


def test_backends_and_the_gated_variant():
    assert NI.parse_backends(["avx2", "scalar"]) == ["avx2", "scalar"]
    for bad in ([], ["ort"], ["avx2", "gpu"]):
        with pytest.raises(ValueError):
            NI.parse_backends(bad)
    meta = {"variants": [{"label": "avx2#0", "requested": "avx2", "used": "scalar", "reason": "fallback forced"},
                         {"label": "avx2#1", "requested": "avx2", "used": "scalar"}]}
    g = NI.gated_variant(meta)
    assert g["label"] == "avx2#0" and g["fallback"] is True
    meta["variants"][0]["used"] = "avx2"
    assert NI.gated_variant(meta)["fallback"] is False
    with pytest.raises(ValueError):
        NI.gated_variant({"variants": []})


# -- the built tool ----------------------------------------------------------------------------------------------------------

def _tool_inputs(tmp_path, rows=64):
    """Synthetic weights, a scene and camera poses on a sphere. Returns (paths dict, python features, state)."""
    import view_parameter_predictor as vpp
    rng = np.random.default_rng(5)
    state = _state(seed=9)
    wpath = tmp_path / "w.x157w"
    dims = NI.write_weights(state, wpath, bins=K, t_lo=0.02, t_hi=0.98)
    pts = rng.normal(size=(500, 3)).astype(np.float32) * np.array([1.0, 0.5, 0.3], dtype=np.float32)
    geom = vpp.compute_geometry_descriptors(pts)
    target = np.array([0.05, -0.02, 0.01])
    up = (0.0, 1.0, 0.0)
    d = rng.normal(size=(rows, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    pos = (target + d * rng.uniform(0.4, 8.0, size=(rows, 1))).astype(np.float32)
    fov = rng.uniform(30.0, 90.0, size=rows).astype(np.float32)
    NI.write_scene_f64(tmp_path / "scene.f64", target=target, up=up, centroid=geom.centroid, extents=geom.extents,
                       covariance=geom.covariance, pca_axis=geom.pca_axis)
    NI.write_views_f32(tmp_path / "views.f32", pos, fov)
    feats = np.stack([vpp.encode_features(pos[i], target.astype(np.float32), np.asarray(up, dtype=np.float32),
                                          float(fov[i]), geom) for i in range(rows)]).astype(np.float32)
    return {"weights": wpath, "sha": dims["sha256"], "scene": tmp_path / "scene.f64",
            "views": tmp_path / "views.f32", "rows": rows}, feats, state


def _run_tool(tmp_path, inp, name, backends, *extra, sha=None):
    prefix = tmp_path / name
    cmd = [str(TOOL), "--weights", str(inp["weights"]), "--weights-sha256", sha or inp["sha"], "--scene",
           str(inp["scene"]), "--views", str(inp["views"]), "--rows", str(inp["rows"]), "--backends", backends,
           "--iters", "200", "--warmup", "20", "--rounds", "4", "--seed", "3", "--out", str(prefix), *extra]
    return subprocess.run(cmd, capture_output=True, text=True), prefix


@needs_tool
def test_tool_self_check_passes():
    proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@needs_tool
def test_tool_features_and_network_match_python(tmp_path):
    inp, feats, state = _tool_inputs(tmp_path)
    proc, prefix = _run_tool(tmp_path, inp, "run", "avx2,scalar")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rows = inp["rows"]
    native = NI.read_features_f32(Path(f"{prefix}_features.f32"), rows, DIM)
    assert NI.max_abs_diff(native, feats) <= float(CFG["latency"]["feature_tol"])
    ref_logits, ref_bins = NI.mlp_forward(state, native)
    meta = json.loads(Path(f"{prefix}_meta.json").read_text(encoding="utf-8"))
    assert meta["weights_sha256"] == inp["sha"] and len(meta["variants"]) == 2
    decisions = NI.read_decisions_csv(Path(f"{prefix}_decisions.csv"))
    grid = np.float32(0.02) + (np.float32(0.98) - np.float32(0.02)) * np.arange(K, dtype=np.float32) / np.float32(K - 1)
    for i, v in enumerate(meta["variants"]):
        logits, row = NI.read_outputs_f32(Path(f"{prefix}_outputs_{i}.f32"), rows, CLASSES, K)
        d = decisions[v["label"]]
        check = NI.check_outputs(logits, row, d["class"], d["bin"], ref_logits, ref_bins, 1e-4)
        assert NI.variant_eligible(check, rows, 1e-4) == (True, "ok"), (v, check)
        assert np.allclose(d["t"], grid[d["bin"]], atol=1e-7)          # t is the bin's grid offset
    calls = NI.read_calls_csv(Path(f"{prefix}_calls.csv"))
    assert set(calls) == {v["label"] for v in meta["variants"]}
    for rec in calls.values():
        st = NI.decision_stats(rec)
        assert st["total"]["calls"] == 200 and st["network"]["p50_us"] > 0.0


@needs_tool
def test_forced_fallback_runs_the_scalar_path_and_decides_the_same(tmp_path):
    inp, _, _ = _tool_inputs(tmp_path)
    normal, p0 = _run_tool(tmp_path, inp, "normal", "avx2")
    forced, p1 = _run_tool(tmp_path, inp, "forced", "avx2", "--force-fallback")
    assert normal.returncode == 0 and forced.returncode == 0, forced.stdout + forced.stderr
    meta = json.loads(Path(f"{p1}_meta.json").read_text(encoding="utf-8"))
    g = NI.gated_variant(meta)
    assert meta["force_fallback"] is True and g["requested"] == "avx2" and g["used"] == "scalar" and g["fallback"]
    a = NI.read_decisions_csv(Path(f"{p0}_decisions.csv"))["avx2#0"]
    b = NI.read_decisions_csv(Path(f"{p1}_decisions.csv"))["avx2#0"]
    la, _ = NI.read_outputs_f32(Path(f"{p0}_outputs_0.f32"), inp["rows"], CLASSES, K)
    lb, _ = NI.read_outputs_f32(Path(f"{p1}_outputs_0.f32"), inp["rows"], CLASSES, K)
    assert NI.max_abs_diff(la, lb) < 1e-4
    assert np.array_equal(a["class"], b["class"]) and np.array_equal(a["bin"], b["bin"])


@needs_tool
def test_tool_refuses_weights_with_another_sha(tmp_path):
    inp, _, _ = _tool_inputs(tmp_path)
    proc, _ = _run_tool(tmp_path, inp, "bad", "avx2", sha="0" * 64)
    assert proc.returncode == 1 and "sha256" in proc.stderr


def test_tool_sources_keep_the_fallback_free_of_avx2():
    cmake = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    main = (IDEA / "cpp" / "src" / "nosp_x157_infer.cpp").read_text(encoding="utf-8")
    assert 'set_source_files_properties(src/x157_avx2.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")' in cmake
    options = next(ln for ln in cmake.splitlines() if ln.startswith("target_compile_options("))
    assert "/arch:" not in options                      # the tool-wide options stay on the default instruction set
    assert "immintrin.h" not in main and "_mm256" not in main
    assert "onnxruntime" not in cmake.lower().replace("no onnx runtime", "")
    assert "feature_ns" in main and "network_ns" in main and "--weights-sha256" in main
