"""Unit tests for the SVM curved occlusion split trainer (plan_svm_curved_occlusion_split.md
Stage 3 Items 2 and 6). Synthetic data here is for unit tests only and is never a
gate input (playground rule 9).

  - .nospvis Python round trip (byte-identical rewrite) and, when the C++ tool is
    built, C++ write -> Python read -> Python write byte identity
  - .nospfield round trip and CRC
  - RFF kernel approximation error falls as D grows
  - weighted squared-hinge gradient matches finite differences
  - the global-tau selector respects the validation caps and is maximal
  - per-view fit separates a separable toy view (AUC 1)
  - ONNX export parity
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import svm_surface_dataset as ds  # noqa: E402
import train_svm_surface as tr  # noqa: E402


def _toy_labels(views=6, units=40, seed=0) -> ds.VisLabels:
    rng = np.random.default_rng(seed)
    pts = rng.normal(size=(units, 3)).astype(np.float32) * 0.1
    pose = np.zeros((views, 7), np.float32)
    dirs = rng.normal(size=(views, 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    pose[:, :3] = dirs * 0.5
    pose[:, 3] = 1.0
    pixels = rng.integers(0, 20, size=(views, units)).astype(np.uint32)
    flags = rng.integers(0, 4, size=(views, units)).astype(np.uint8)
    return ds.VisLabels(unit_kind=1, resolution=128, triangles_per_cluster=64, mesh_triangle_count=units * 64,
                        frame_center=np.zeros(3), frame_radius=0.2, fovy_deg=45.0, near=0.1, far=2.0, seed=7,
                        mesh_sha256="ab" * 32, points=pts, areas=np.abs(rng.normal(size=units)).astype(np.float32),
                        pose=pose, forward=(-dirs).astype(np.float32), view_index=np.arange(views, dtype=np.uint32),
                        covered=pixels.sum(1).astype(np.uint64), pixels=pixels, flags=flags)


def test_labels_round_trip(tmp_path):
    d = _toy_labels()
    crc = ds.write_labels(tmp_path / "a.nospvis", d)
    back = ds.read_labels(tmp_path / "a.nospvis")
    assert back.payload_crc32 == crc
    assert np.array_equal(back.pixels, d.pixels) and np.array_equal(back.flags, d.flags)
    assert back.mesh_sha256 == d.mesh_sha256 and back.units == 40 and back.views == 6
    ds.write_labels(tmp_path / "b.nospvis", back)
    assert (tmp_path / "a.nospvis").read_bytes() == (tmp_path / "b.nospvis").read_bytes()
    raw = bytearray((tmp_path / "a.nospvis").read_bytes())
    raw[ds.HEADER_BYTES + 5] ^= 0xFF
    (tmp_path / "c.nospvis").write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="CRC"):
        ds.read_labels(tmp_path / "c.nospvis")


def _find_tool():
    env = os.environ.get("NOSP_SVM_SURFACE_EXE")
    cands = [Path(env)] if env else []
    cands += [REPO / "build" / "bin" / "nosp_svm_surface.exe",
              REPO / "build-variants" / "svm-u1" / "bin" / "nosp_svm_surface.exe"]
    return next((c for c in cands if c.is_file()), None)


def test_cpp_written_labels_read_byte_identical(tmp_path):
    exe = _find_tool()
    if exe is None:
        pytest.skip("nosp_svm_surface is not built")
    subprocess.run([str(exe), "labels", "--out-dir", str(tmp_path), "--views", "4", "--resolution", "64"],
                   check=True, capture_output=True)
    for name in ("labels_tri.nospvis", "labels_cluster.nospvis"):
        d = ds.read_labels(tmp_path / name)
        assert d.views == 4 and d.resolution == 64
        assert np.array_equal(d.covered, d.pixels.sum(1))
        ds.write_labels(tmp_path / ("py_" + name), d)
        assert (tmp_path / name).read_bytes() == (tmp_path / ("py_" + name)).read_bytes()


def test_field_round_trip(tmp_path):
    G, H, S, P = tr.sample_rff(8, 0.15, 0.35, 0.5, 1)
    W = np.arange(3 * 10, dtype=np.float32).reshape(3, 10)
    ff = tr.FieldFile(8, 0.15, 0.35, 0.5, 1, 0.25, np.array([1.0, 2.0, 3.0]), 0.5, G, H, S, P, W)
    tr.write_field(tmp_path / "f.nospfield", ff)
    back = tr.read_field(tmp_path / "f.nospfield")
    assert back.D == 8 and back.tau == pytest.approx(0.25) and back.rff_seed == 1
    assert np.array_equal(back.weights, W) and np.array_equal(back.G, G)
    assert back.radius == pytest.approx(0.5) and np.allclose(back.center, [1, 2, 3])
    raw = bytearray((tmp_path / "f.nospfield").read_bytes())
    raw[70] ^= 1
    (tmp_path / "g.nospfield").write_bytes(bytes(raw))
    with pytest.raises(ValueError):
        tr.read_field(tmp_path / "g.nospfield")


def test_rff_kernel_error_falls_with_D():
    rng = np.random.default_rng(0)
    x, y = rng.normal(size=(200, 3)) * 0.1, rng.normal(size=(200, 3)) * 0.1
    sigma = 0.15
    exact = np.exp(-np.sum((x - y) ** 2, axis=1) / (2 * sigma ** 2))
    errs = []
    for D in (32, 512, 8192):
        G, _, _, Phi = tr.sample_rff(D, sigma, 1.0, 1.0, 3)
        G, Phi = G.astype(np.float64), Phi.astype(np.float64)
        approx = (2.0 / D) * np.sum(np.cos(x @ G.T + Phi) * np.cos(y @ G.T + Phi), axis=1)
        errs.append(float(np.mean(np.abs(approx - exact))))
    assert errs[0] > errs[1] > errs[2]
    assert errs[2] < 0.03


def test_squared_hinge_gradient_matches_finite_differences():
    torch = pytest.importorskip("torch")
    rng = np.random.default_rng(1)
    X = torch.tensor(rng.normal(size=(30, 5)))
    y = torch.tensor(np.where(rng.random(30) > 0.5, 1.0, -1.0))
    c = torch.tensor(rng.random(30) + 0.5)
    w = torch.tensor(rng.normal(size=5) * 0.3, requires_grad=True)

    def loss(wv):
        return (c * torch.relu(1.0 - y * (X @ wv)) ** 2).sum() + 0.5 * 1e-2 * wv.dot(wv)

    loss(w).backward()
    eps = 1e-6
    for k in range(5):
        e = torch.zeros(5, dtype=torch.float64)
        e[k] = eps
        fd = (loss(w.detach() + e) - loss(w.detach() - e)) / (2 * eps)
        assert float(fd) == pytest.approx(float(w.grad[k]), rel=1e-5, abs=1e-7)


def test_select_tau_respects_caps_and_is_maximal():
    rng = np.random.default_rng(2)
    fs = [rng.normal(size=200) for _ in range(20)]
    pxs = [rng.integers(0, 10, size=200).astype(np.float64) for _ in range(20)]
    tau, st = tr.select_tau(fs, pxs, budget=0.02, p95_cap=0.05, p99_cap=0.08, candidates=256)
    p = np.array([px[f < tau].sum() / px.sum() for f, px in zip(fs, pxs)])
    assert np.median(p) <= 0.02 and np.quantile(p, 0.95) <= 0.05 and np.quantile(p, 0.99) <= 0.08
    assert st["val_median_P"] == pytest.approx(float(np.median(p)))
    # the next candidate above tau must violate a cap
    allf = np.concatenate(fs)
    higher = np.unique(np.quantile(allf, np.linspace(0, 1, 256)))
    nxt = higher[higher > tau]
    if nxt.size:
        p2 = np.array([px[f < nxt[0]].sum() / px.sum() for f, px in zip(fs, pxs)])
        assert np.median(p2) > 0.02 or np.quantile(p2, 0.95) > 0.05 or np.quantile(p2, 0.99) > 0.08


def test_per_view_fit_separates_a_separable_view():
    pytest.importorskip("torch")
    d = _toy_labels(views=1, units=200, seed=4)
    d.flags[:] = ds.FLAG_FRONT_FACING | ds.FLAG_FRUSTUM
    visible = d.points[:, 0] > 0.0
    d.pixels[0] = np.where(visible, 5, 0).astype(np.uint32)
    G, H, S, P = tr.sample_rff(128, 0.15, 0.35, 0.5, 9)
    ff = tr.FieldFile(128, 0.15, 0.35, 0.5, 9, 0.0, d.frame_center, d.frame_radius, G, H, S, P,
                      np.zeros((1, 130), np.float32))
    W, info = tr.fit_per_view(d, ff, np.array([0]), reg=1e-4, kappa=1.0)
    omega, rho = d.view_terms()
    f = tr.eval_field(ff, W[0].astype(np.float64), d.normalized_points(), omega[0], rho[0])
    assert tr.view_auc(f, visible) > 0.99
    assert info["single_class_views"] == 0


def test_onnx_export_parity(tmp_path):
    pytest.importorskip("onnxruntime")
    pytest.importorskip("onnx")
    import export_svm_surface_onnx as ex
    G, H, S, P = tr.sample_rff(16, 0.15, 0.35, 0.5, 2)
    W = np.concatenate([[1.2, 0.1], np.random.default_rng(0).normal(0, 0.3, 16)]).astype(np.float32)[None, :]
    tr.write_field(tmp_path / "f.nospfield",
                   tr.FieldFile(16, 0.15, 0.35, 0.5, 2, 0.0, np.zeros(3), 0.2, G, H, S, P, W))
    assert ex.main(["--field", str(tmp_path / "f.nospfield"), "--out", str(tmp_path / "m.onnx"),
                    "--parity", "200"]) == 0
    import onnxruntime as ort
    sess = ort.InferenceSession(str(tmp_path / "m.onnx"), providers=["CPUExecutionProvider"])
    pose = np.array([[0.5, 0.1, -0.3, 1, 0, 0, 0], [0.5, 0.1, -0.3, 0, 1, 0, 0]], np.float32)
    out = sess.run(None, {"pose": pose})[0]
    assert out.shape == (2, 34)
    assert np.array_equal(out[0], out[1])  # quaternion ignored
