"""Idea 179: the trainers run on CUDA or not at all. The device rule is tested without a GPU; the seconds-long smoke on a
tiny synthetic field runs only where CUDA is present (never on the CPU)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import field_core as FC  # noqa: E402
import field_train_gpu as TG  # noqa: E402

CPU = {"device": "cpu", "device_name": "test", "cpu_fallback": True}


def _has_cuda() -> bool:
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.cuda.is_available())


def _toy():
    rff = FC.train_sample_rff(8, 0.15, 0.35, 0.5, 2026)
    xn = FC.fibonacci_dirs(12) * 0.5
    omega, rho = FC.view_terms(FC.fibonacci_dirs(4) * 3.0, (0, 0, 0), 1.0)
    pixels = np.ones((4, 12), np.uint32)
    return xn, rff, omega, rho, pixels, np.ones((4, 12), np.uint8)


def test_a_cpu_device_record_is_refused():
    with pytest.raises(RuntimeError, match="CUDA only"):
        TG.require_cuda(CPU)
    with pytest.raises(RuntimeError):
        TG.require_cuda({})
    TG.require_cuda({"device": "cuda"})


def test_every_trainer_refuses_the_cpu_even_when_the_environment_allows_cpu_training(monkeypatch):
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    xn, rff, omega, rho, pixels, flags = _toy()
    common = dict(reg=1e-3, kappa=1.0, steps=2, lr=0.01, device_info=CPU)
    with pytest.raises(RuntimeError, match="CUDA only"):
        TG.train_per_view(xn, rff, omega, rho, pixels, flags, **common)
    with pytest.raises(RuntimeError, match="CUDA only"):
        TG.train_one_set(xn, rff, omega, rho, pixels, flags, **common)
    with pytest.raises(RuntimeError, match="CUDA only"):
        TG.train_hyper(xn, rff, omega, rho, pixels, flags, hidden=[4, 4], seed=1, **common)
    with pytest.raises(RuntimeError, match="CUDA only"):
        TG.scores_cuda(xn, rff, np.zeros((4, 10), np.float32), omega, rho, device_info=CPU)


def test_resolve_cuda_never_returns_a_cpu_device(monkeypatch):
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    monkeypatch.setenv("NOSP_TRAIN_DEVICE", "cpu")
    if _has_cuda():
        assert TG.resolve_cuda()["device"] == "cuda"   # this idea asks for cuda whatever the environment says
    else:
        with pytest.raises(RuntimeError):
            TG.resolve_cuda()


def test_the_targets_weigh_visible_units_by_their_pixels_and_skip_units_that_are_no_sample():
    pixels = np.array([[0, 10, 30, 0], [5, 5, 5, 5], [0, 0, 0, 0]], np.uint32)
    flags = np.array([[1, 1, 1, 0], [1, 1, 1, 1], [1, 1, 0, 0]], np.uint8)
    y, c, two = TG._prepare_targets(pixels, flags, kappa=0.5)
    assert list(two) == [True, False, False]                 # view 1: nothing hidden; view 2: nothing visible
    assert np.array_equal(y[0], [-1, 1, 1, -1])
    raw = np.array([0.5, 1.0, 1.5, 0.0])                      # kappa, max(1, 10/20), max(1, 30/20), not facing
    assert np.allclose(c[0], raw / raw.sum()) and not c[1].any() and not c[2].any()


def test_the_chunk_keeps_views_times_units_within_the_limit():
    assert TG._chunk(1000, 2048, 64000) == 64 and TG._chunk(10, 5, 1 << 20) == 5 and TG._chunk(10 ** 9, 7, 1000) == 1


@pytest.mark.skipif(not _has_cuda(), reason="CUDA is not available: this idea never trains on the CPU")
def test_cuda_smoke_the_batched_per_view_fit_learns_a_tiny_synthetic_field():
    rec = TG.cuda_smoke()
    assert rec["device"] == "cuda"
    assert rec["last_loss"] < 0.5 * rec["first_loss"]
    assert rec["accuracy"] > 0.9


@pytest.mark.skipif(not _has_cuda(), reason="CUDA is not available")
def test_cuda_scores_equal_the_numpy_scores_and_the_other_trainers_return_usable_models():
    info = TG.resolve_cuda()
    rff = FC.train_sample_rff(16, 0.15, 0.35, 0.5, 2026)
    xn = FC.fibonacci_dirs(64) * 0.8
    omega, rho = FC.view_terms(FC.fibonacci_dirs(10) * 3.0, (0, 0, 0), 1.0)
    rng = np.random.default_rng(4)
    W = rng.normal(size=(10, 18)).astype(np.float32)
    cos_a, sin_a = FC.unit_table(xn, rff)
    ref = FC.scores(xn, cos_a, sin_a, W, omega, FC.phase(rff, omega, rho))
    got = TG.scores_cuda(xn, rff, W, omega, rho, device_info=info, max_elements=128)  # 2 views per chunk
    assert np.abs(got - ref).max() < 1e-3
    front = (xn @ omega.T).T > 0.1
    pixels = np.where(front, 10, 0).astype(np.uint32)
    flags = np.ones_like(pixels, dtype=np.uint8)
    W1, r1 = TG.train_one_set(xn, rff, omega, rho, pixels, flags, reg=1e-3, kappa=1.0, steps=40, lr=0.02, device_info=info)
    assert W1.shape == (1, 18) and r1["loss"][-1] < r1["loss"][0] and r1["device"] == "cuda"
    layers, r2 = TG.train_hyper(xn, rff, omega, rho, pixels, flags, hidden=[8, 8], reg=1e-3, kappa=1.0, steps=40, lr=0.01,
                                seed=7, device_info=info)
    assert [w.shape for w, _ in layers] == [(8, 4), (8, 8), (18, 8)] and r2["loss"][-1] <= r2["loss"][0]
    out = FC.hyper_forward(layers, omega, rho)
    assert out.shape == (10, 18) and np.isfinite(out).all()


@pytest.mark.skipif(not _has_cuda(), reason="CUDA is not available")
def test_the_fit_step_probe_times_one_step_of_each_trainer_and_keeps_nothing():
    """The estimate's timing aid: a positive time per optimiser step for the three trainers, on CUDA, at the asked size."""
    info = TG.resolve_cuda()
    rec = TG.fit_step_probe(info, views=24, units=96, D=16, hidden=[8, 8], steps=4)
    assert rec["device"] == "cuda" and (rec["views"], rec["units"], rec["D"]) == (24, 96, 16)
    assert set(rec["step_seconds"]) == {"atlas", "one_set", "hyper"} and all(v > 0 for v in rec["step_seconds"].values())
