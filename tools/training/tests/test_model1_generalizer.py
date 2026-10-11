"""
Tests for the Model 1 training module (tools/training/tests/test_model1_generalizer.py).

Covers the public surface of `nosp_train.model1`: batched interpolated-cost
parity with the NumPy twin, soft offset targets, the Fourier/residual model,
every loss kind, t-grid + dataset plumbing, acceptance gates, the
TrainingSession <-> nosp_train.train runner contract, seed determinism and the
model1_generalizer CLI. Torch is required (the module imports it), so the file
skips as a whole when torch is missing.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

torch = pytest.importorskip("torch")

from dataset_preprocessor import CANDIDATE_COUNT, read_dataset
from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset
from nosp_train import losses, model1
from nosp_train.experiment import (
    MONITORS,
    ExperimentConfig,
    MetricsLogger,
    RunDirectory,
    seed_everything,
)

N_VIEWS = 40
POSE_DIM = model1.POSE_DIM
AXIS_COUNT = model1.AXIS_COUNT
STEPS_PER_AXIS = model1.STEPS_PER_AXIS


# ---------------------------------------------------------------------------
# Fixtures: deterministic .nospds files through the schema mirror
# ---------------------------------------------------------------------------

def _orbit_positions(n: int = N_VIEWS, radius: float = 5.0) -> np.ndarray:
    i = np.arange(n, dtype=np.float64)
    phi = np.arccos(1.0 - 2.0 * (i + 0.5) / n)
    theta = math.pi * (1.0 + 5.0 ** 0.5) * i
    x = np.sin(phi) * np.cos(theta) * radius
    y = np.cos(phi) * radius
    z = np.sin(phi) * np.sin(theta) * radius
    return np.stack([x, y, z], axis=1)


def _write_dataset(path: Path, n: int = N_VIEWS, separable: bool = False) -> Path:
    """Orbit fixture; `separable=True` makes bestAxis a linear read-out of the
    position (the axis whose coordinate dominates), so a tiny model can learn it."""
    if separable:
        cls = np.arange(n) % 3
        i = np.arange(n, dtype=np.float64)
        pos = np.zeros((n, 3))
        pos[np.arange(n), cls] = 5.0
        pos[np.arange(n), (cls + 1) % 3] = 0.4 * np.sin(i)
        pos[np.arange(n), (cls + 2) % 3] = 0.4 * np.cos(i)
        best_axis = cls
    else:
        pos = _orbit_positions(n)
        best_axis = np.arange(n) % 3

    records = np.zeros(n, dtype=DATASET_RECORD_DTYPE)
    records["pose"]["posX"] = pos[:, 0]
    records["pose"]["posY"] = pos[:, 1]
    records["pose"]["posZ"] = pos[:, 2]
    base = np.array([2.0, -0.5, 0.3, 0.1])
    signs = np.where(np.arange(n) % 2 == 0, 1.0, -1.0).reshape(-1, 1)
    quats = base * signs
    records["pose"]["rotW"] = quats[:, 0]
    records["pose"]["rotX"] = quats[:, 1]
    records["pose"]["rotY"] = quats[:, 2]
    records["pose"]["rotZ"] = quats[:, 3]
    records["pose"]["fov"] = 45.0
    records["pose"]["viewpointId"] = np.arange(n)

    records["bestAxis"] = best_axis
    records["bestT"] = (np.arange(n) % 51) / 50.0
    records["bestCost"] = 100.0 + np.arange(n)
    records["sahCost"] = 150.0
    records["headroomPct"] = 33.0
    records["nearTie"] = 0

    # Axis-major cost vectors: unique argmin at k = i % 152 + 1; candidate 0
    # always degenerate (+inf); the LAST row is all-invalid (uniform fallback).
    k = np.arange(CANDIDATE_COUNT, dtype=np.float64)
    winners = (np.arange(n) % 152) + 1
    costs = np.abs(k[None, :] - winners[:, None]) * 0.5
    costs[:, 0] = np.inf
    costs[-1, :] = np.inf
    records["costVector"] = costs

    write_nosp_dataset(path, records)
    return path


@pytest.fixture()
def dataset_file(tmp_path):
    return _write_dataset(tmp_path / "model1_fixture.nospds")


def _config(tmp_path: Path, dataset: Path, **overrides) -> ExperimentConfig:
    """Tiny, fast experiment config (small width/depth, everything in tmp_path)."""
    raw = {
        "name": "m1_test",
        "seed": 1234,
        "model": {"kind": "resmlp", "hidden_width": 16, "depth": 1, "fourier_L": 4},
        "loss": {"kind": "hard_ce", "tau": 0.5, "lambda_offset": 1.0},
        "encoding": {"enabled": True, "L": 4, "ablation": False},
        "split": {"strategy": "interleaved", "cap_threshold": 0.7},
        "data": {"dataset": str(dataset), "batch_size": 16,
                 "distance_multiplier": 1.0, "soft_label_tau": 0.5},
        "optim": {"lr": 3e-3, "weight_decay": 1e-4, "epochs": 3, "patience": 5,
                  "monitor": "val_loss"},
        "logging": {"out_dir": str(tmp_path), "tensorboard": False},
    }
    for key, value in overrides.items():
        if isinstance(value, dict):
            raw[key].update(value)
        else:
            raw[key] = value
    return ExperimentConfig.from_dict(raw)


@pytest.fixture()
def config(dataset_file, tmp_path):
    return _config(tmp_path, dataset_file)


# ---------------------------------------------------------------------------
# A. interpolated_offset_cost: batched (N>1) parity with the NumPy twin
#    (regression: rows[None, :] indexing only lined up for batch size 1)
# ---------------------------------------------------------------------------

def _batched_costs(n: int, seed: int = 0):
    rng = np.random.default_rng(seed)
    costs = rng.uniform(0.05, 0.5, size=(n, CANDIDATE_COUNT))
    costs[:, 0] = np.inf        # degenerate first candidate -> capped
    costs[n // 2, 5] = np.inf   # a capped candidate mid-axis as well
    t_hat = rng.uniform(0.0, 1.0, size=(n, 1))
    return costs, t_hat


@pytest.mark.parametrize("n", [4, 9])
def test_interpolated_offset_cost_batched_shape_and_numpy_parity(n):
    costs_np, t_np = _batched_costs(n)
    costs = torch.from_numpy(costs_np.astype(np.float32))
    t_hat = torch.from_numpy(t_np.astype(np.float32))

    got = losses.interpolated_offset_cost(costs, t_hat)
    assert got.shape == (n, AXIS_COUNT)

    expected = losses.interpolated_offset_cost_numpy(costs_np, t_np)
    assert np.allclose(got.numpy(), expected, atol=1e-5)


def test_interpolated_offset_cost_is_rowwise_and_reorder_invariant():
    n = 6
    costs_np, t_np = _batched_costs(n, seed=1)
    costs = torch.from_numpy(costs_np.astype(np.float32))
    t_hat = torch.from_numpy(t_np.astype(np.float32))
    batched = losses.interpolated_offset_cost(costs, t_hat)

    # Row i of the batch equals a one-sample call for row i (the old
    # rows[None, :] indexing raised/mis-broadcast for N > 1).
    for i in range(n):
        single = losses.interpolated_offset_cost(costs[i:i + 1], t_hat[i:i + 1])
        assert single.shape == (1, AXIS_COUNT)
        assert torch.equal(single, batched[i:i + 1])

    perm = torch.from_numpy(np.random.default_rng(4).permutation(n))
    shuffled = losses.interpolated_offset_cost(costs[perm], t_hat[perm])
    assert torch.allclose(shuffled, batched[perm], atol=1e-6)


def test_interpolated_offset_cost_with_axis_ids():
    n = 7
    costs_np, t_np = _batched_costs(n, seed=2)
    axis = np.random.default_rng(3).integers(0, AXIS_COUNT, size=n)

    got = losses.interpolated_offset_cost(torch.from_numpy(costs_np.astype(np.float32)),
                                          torch.from_numpy(t_np.astype(np.float32)),
                                          axis=torch.from_numpy(axis))
    assert got.shape == (n,)
    expected = losses.interpolated_offset_cost_numpy(costs_np, t_np, axis=axis)
    assert np.allclose(got.numpy(), expected, atol=1e-5)


# ---------------------------------------------------------------------------
# B. soft_offset_target
# ---------------------------------------------------------------------------

def _expected_offset(row: np.ndarray, grid: np.ndarray, tau: float) -> float:
    """Independent numpy expectation: softmax(-row/tau) . grid."""
    logits = -np.asarray(row, dtype=np.float64) / float(tau)
    logits -= logits.max()
    p = np.exp(logits)
    p /= p.sum()
    return float(p @ grid)


@pytest.fixture()
def v_costs():
    # One shared cost vector: axis 0 is a clean V at grid index 10, axis 1 a
    # clean V at index 40, axis 2 flat — so per-axis expectations differ a lot.
    grid = np.arange(STEPS_PER_AXIS + 1, dtype=np.float64) / STEPS_PER_AXIS
    row = np.concatenate([
        np.abs(grid - grid[10]),
        np.abs(grid - grid[40]),
        np.full(STEPS_PER_AXIS + 1, 3.0),
    ])
    costs = np.tile(row, (2, 1)).astype(np.float32)  # two samples, same vector
    axis = torch.tensor([0, 1], dtype=torch.long)
    return costs, axis, grid


def test_soft_offset_target_uses_only_the_target_axis(v_costs):
    costs, axis, grid = v_costs
    t_grid = torch.from_numpy(grid.astype(np.float32))
    out = model1.soft_offset_target(torch.from_numpy(costs), axis, t_grid, tau=0.1)

    assert out.shape == (2, 1)
    assert float(out[0, 0]) == pytest.approx(
        _expected_offset(costs[0, :STEPS_PER_AXIS + 1], grid, 0.1), abs=1e-5)
    assert float(out[1, 0]) == pytest.approx(
        _expected_offset(costs[0, STEPS_PER_AXIS + 1:2 * (STEPS_PER_AXIS + 1)],
                         grid, 0.1), abs=1e-5)
    # The two rows of one cost vector give the per-axis expectations, i.e. the
    # axis argument — not the vector — selects the slice.
    assert abs(float(out[0, 0]) - float(out[1, 0])) > 0.3


def test_soft_offset_target_near_argmin_and_bounded(v_costs):
    costs, axis, grid = v_costs
    t_grid = torch.from_numpy(grid.astype(np.float32))
    for tau in (1e-4, 0.02, 1.0, 100.0):
        out = model1.soft_offset_target(torch.from_numpy(costs), axis, t_grid, tau=tau)
        assert out.shape == (2, 1)
        assert float(out.min()) >= grid.min() - 1e-6
        assert float(out.max()) <= grid.max() + 1e-6
        assert torch.isfinite(out).all()
    # tau -> 0 concentrates on the argmin of the target axis.
    cold = model1.soft_offset_target(torch.from_numpy(costs), axis, t_grid, tau=1e-4)
    assert float(cold[0, 0]) == pytest.approx(grid[10], abs=1e-4)
    assert float(cold[1, 0]) == pytest.approx(grid[40], abs=1e-4)


def test_soft_offset_target_tau_moves_toward_midrange(v_costs):
    costs, axis, grid = v_costs
    t_grid = torch.from_numpy(grid.astype(np.float32))
    mid = 0.5 * (grid.min() + grid.max())

    cold = float(model1.soft_offset_target(torch.from_numpy(costs), axis, t_grid,
                                           tau=1e-4)[0, 0])
    hot = float(model1.soft_offset_target(torch.from_numpy(costs), axis, t_grid,
                                          tau=100.0)[0, 0])
    assert hot != cold
    # Axis 0's V sits at 0.2 (left of mid); raising tau flattens the weights,
    # so the expectation must move toward the mid-range, not away from it.
    assert abs(hot - mid) < abs(cold - mid)
    assert abs(cold - grid[10]) < abs(hot - grid[10])


# ---------------------------------------------------------------------------
# C. PoseFourierEncoder
# ---------------------------------------------------------------------------

def test_fourier_encoder_out_dim_and_forward_shape():
    x = torch.randn(5, POSE_DIM)

    enc_raw = model1.PoseFourierEncoder(bands=4, in_dim=POSE_DIM, include_raw=True)
    assert enc_raw.out_dim == POSE_DIM * (1 + 2 * 4)
    assert enc_raw(x).shape == (5, enc_raw.out_dim)

    enc_harm = model1.PoseFourierEncoder(bands=4, in_dim=POSE_DIM, include_raw=False)
    assert enc_harm.out_dim == POSE_DIM * 2 * 4
    assert enc_harm(x).shape == (5, enc_harm.out_dim)

    assert model1.PoseFourierEncoder(bands=0, in_dim=POSE_DIM).out_dim == POSE_DIM


def test_fourier_encoder_raw_prefix_and_zero_band_identity():
    x = torch.randn(4, POSE_DIM)
    enc = model1.PoseFourierEncoder(bands=3, in_dim=POSE_DIM, include_raw=True)
    out = enc(x)
    assert torch.equal(out[:, :POSE_DIM], x)

    ident = model1.PoseFourierEncoder(bands=0, in_dim=POSE_DIM, include_raw=True)
    assert torch.equal(ident(x), x)


def test_fourier_encoder_bounded_harmonics_and_finite_for_large_inputs():
    torch.manual_seed(0)
    enc = model1.PoseFourierEncoder(bands=6, in_dim=POSE_DIM, include_raw=True)

    out = enc(torch.randn(8, POSE_DIM))
    assert torch.isfinite(out).all()
    assert float(out[:, POSE_DIM:].abs().max()) <= 1.0 + 1e-6

    big = enc(torch.full((3, POSE_DIM), 1e4))
    assert torch.isfinite(big).all()
    assert float(big[:, POSE_DIM:].abs().max()) <= 1.0 + 1e-6

    with pytest.raises(ValueError):
        model1.PoseFourierEncoder(bands=-1)


# ---------------------------------------------------------------------------
# D. SplitResMLP / model_from_config
# ---------------------------------------------------------------------------

def test_split_resmlp_forward_shapes_and_offset_open_interval(config):
    torch.manual_seed(0)
    model = model1.model_from_config(config)
    pose = torch.randn(8, POSE_DIM)

    logits, offset, depth_t = model(pose)
    assert logits.shape == (8, AXIS_COUNT)
    assert offset.shape == (8, 1)
    assert float(offset.detach().min()) > 0.0
    assert float(offset.detach().max()) < 1.0
    # View-aligned depth head: one slider value per pose, inside its band.
    assert depth_t.shape == (8, 1)
    assert float(depth_t.detach().min()) >= model1.VIEW_DEPTH_T_MIN
    assert float(depth_t.detach().max()) <= model1.VIEW_DEPTH_T_MAX

    pred = model.predict(pose)
    assert set(pred) == {"axis_logits", "axis_probs", "axis", "offset", "depth_t"}
    assert torch.equal(pred["axis"], pred["axis_logits"].argmax(dim=1))
    assert torch.allclose(pred["axis_probs"].sum(dim=1), torch.ones(8), atol=1e-5)
    assert torch.equal(pred["offset"], offset)
    assert torch.equal(pred["depth_t"], depth_t)


def test_model_from_config_honours_encoding_ablation(tmp_path, dataset_file):
    enabled = model1.model_from_config(_config(tmp_path, dataset_file))
    disabled = model1.model_from_config(
        _config(tmp_path, dataset_file, encoding={"enabled": False}))
    ablated = model1.model_from_config(
        _config(tmp_path, dataset_file, encoding={"ablation": True}))

    # encoding.L = 4 -> stem reads the full Fourier width when enabled ...
    assert enabled.stem.in_features == POSE_DIM * (1 + 2 * 4)
    # ... and the raw pose width when switched off by either ablation switch.
    assert disabled.stem.in_features == POSE_DIM
    assert ablated.stem.in_features == POSE_DIM
    assert ablated.stem.in_features != enabled.stem.in_features

    # The ablated model still propagates and trains across all three heads.
    pose = torch.randn(4, POSE_DIM, requires_grad=True)
    logits, offset, depth_t = disabled(pose)
    assert logits.shape == (4, AXIS_COUNT)
    (logits.sum() + offset.sum() + depth_t.sum()).backward()
    assert disabled.stem.weight.grad is not None
    assert pose.grad is not None


def test_split_resmlp_rejects_depth_below_one():
    with pytest.raises(ValueError):
        model1.SplitResMLP(depth=0)


# ---------------------------------------------------------------------------
# E. compute_loss
# ---------------------------------------------------------------------------

def _loss_batch(n: int = 6, seed: int = 3):
    """Fixed batch: per-axis V costs around each sample's grid argmin, so a
    prediction away from the target is strictly worse on every term."""
    rng = np.random.default_rng(seed)
    grid = np.arange(STEPS_PER_AXIS + 1, dtype=np.float64) / STEPS_PER_AXIS
    p = rng.integers(5, 44, size=n)
    axis = rng.integers(0, AXIS_COUNT, size=n)

    costs = np.empty((n, CANDIDATE_COUNT), dtype=np.float64)
    for a in range(AXIS_COUNT):
        block = 1.0 + 10.0 * np.abs(grid[None, :] - grid[p][:, None])
        block = block + np.where(axis[:, None] == a, 0.0, 0.5)
        costs[:, a * (STEPS_PER_AXIS + 1):(a + 1) * (STEPS_PER_AXIS + 1)] = block

    batch = {
        "costs": torch.tensor(costs, dtype=torch.float32),
        "axis": torch.tensor(axis, dtype=torch.int64),
        "offset": torch.tensor(grid[p].reshape(-1, 1), dtype=torch.float32),
        "best_cost": torch.full((n, 1), 1.0, dtype=torch.float32),
    }
    t_grid = torch.tensor(grid, dtype=torch.float32)
    return batch, t_grid


@pytest.mark.parametrize("kind", model1.LOSS_KINDS)
def test_compute_loss_scalar_parts_and_gradients_on_both_heads(kind):
    batch, t_grid = _loss_batch()
    n = batch["offset"].shape[0]
    rng = np.random.default_rng(11)

    logits = torch.tensor(rng.normal(size=(n, AXIS_COUNT)), dtype=torch.float32,
                          requires_grad=True)
    offset = (batch["offset"] + 0.25).clamp(0.1, 0.75).detach().requires_grad_(True)

    total, parts = model1.compute_loss(kind, logits, offset, batch, t_grid,
                                       tau=0.5, lambda_offset=1.0)
    assert total.dim() == 0
    assert torch.isfinite(total)
    assert {"ce", "offset"} <= set(parts)
    if kind in ("expected_cost", "multi_task"):
        assert "expected_cost" in parts
    else:
        assert "expected_cost" not in parts
    assert all(isinstance(v, float) and math.isfinite(v) for v in parts.values())

    total.backward()
    for head in (logits, offset):
        assert head.grad is not None
        assert torch.isfinite(head.grad).all()
        assert float(head.grad.abs().sum()) > 0.0


def test_multi_task_loss_increases_when_offset_is_corrupted():
    batch, t_grid = _loss_batch(seed=7)
    n = batch["offset"].shape[0]
    logits = torch.nn.functional.one_hot(batch["axis"], AXIS_COUNT).float() * 4.0
    logits = logits.detach().requires_grad_(True)

    good = batch["offset"].detach().clone().requires_grad_(True)
    bad = (batch["offset"] + 0.4).clamp(max=1.0).detach().requires_grad_(True)

    loss_good, parts_good = model1.compute_loss("multi_task", logits, good, batch,
                                                t_grid, tau=0.5, lambda_offset=1.0)
    loss_bad, parts_bad = model1.compute_loss("multi_task", logits, bad, batch,
                                              t_grid, tau=0.5, lambda_offset=1.0)

    assert float(loss_bad.detach()) > float(loss_good.detach())
    assert parts_bad["offset"] > parts_good["offset"]
    assert parts_bad["expected_cost"] > parts_good["expected_cost"]


def test_compute_loss_rejects_unknown_kind():
    batch, t_grid = _loss_batch(n=3)
    logits = torch.zeros(3, AXIS_COUNT, requires_grad=True)
    offset = torch.full((3, 1), 0.5, requires_grad=True)
    with pytest.raises(ValueError):
        model1.compute_loss("not_a_kind", logits, offset, batch, t_grid)


# ---------------------------------------------------------------------------
# F. build_t_grid + dataset plumbing
# ---------------------------------------------------------------------------

def test_build_t_grid_follows_header(tmp_path):
    path = _write_dataset(tmp_path / "grid_fixture.nospds")
    header, _ = read_dataset(path)

    grid = model1.build_t_grid(header)
    per_axis = CANDIDATE_COUNT // AXIS_COUNT
    assert grid.shape == (per_axis,)
    assert grid[0] == pytest.approx(header.t_min, abs=1e-6)
    assert np.all(np.diff(grid) > 0.0)
    assert np.allclose(np.diff(grid), header.t_step, atol=1e-6)

    # Derived from the header, not hard-coded.
    fake = SimpleNamespace(t_min=0.1, t_step=0.05)
    derived = model1.build_t_grid(fake)
    assert derived.shape == (per_axis,)
    assert derived[0] == pytest.approx(0.1, abs=1e-6)
    assert derived[1] == pytest.approx(0.15, abs=1e-6)


def test_build_data_and_split_dataset_contract(config):
    bundle = model1.build_data(config)
    assert set(bundle.datasets) == {"train", "val", "test"}
    assert np.array_equal(bundle.t_grid,
                          model1.build_t_grid(bundle.prepared.header))

    train = bundle.datasets["train"]
    assert len(train) == len(bundle.splits["train"])

    item = train[0]
    # sah_cost: the C/C_SAH denominator of evaluate's cost-regret report.
    assert set(item) == {"pose", "axis", "offset", "costs", "best_cost", "soft",
                         "depth", "sah_cost"}
    assert item["pose"].shape == (POSE_DIM,)
    assert item["axis"].dim() == 0 and item["axis"].dtype == torch.int64
    assert item["offset"].shape == (1,)
    assert item["costs"].shape == (CANDIDATE_COUNT,)
    assert item["soft"].shape == (CANDIDATE_COUNT,)
    # Scalar view-aligned slider label, carried raw (masking is the loss's job).
    assert item["depth"].dim() == 0 and item["depth"].dtype == torch.float32
    assert int(item["axis"]) == int(bundle.prepared.records["bestAxis"]
                                    [bundle.splits["train"][0]])

    batch = next(iter(bundle.loader("train", 8, shuffle=False)))
    assert batch["pose"].shape == (8, POSE_DIM)
    assert batch["costs"].shape == (8, CANDIDATE_COUNT)
    assert batch["axis"].shape == (8,)


def test_nosp_split_dataset_rejects_malformed_cost_width(tmp_path):
    path = _write_dataset(tmp_path / "bad_width.nospds")
    _, records = read_dataset(path)
    n = len(records)
    poses = np.zeros((n, POSE_DIM), dtype=np.float32)
    costs = np.zeros((n, 100), dtype=np.float32)
    t_grid = np.zeros(STEPS_PER_AXIS + 1, dtype=np.float32)

    with pytest.raises(ValueError, match="cost"):
        model1.NospSplitDataset(records, poses, costs, t_grid, [0, 1])


# ---------------------------------------------------------------------------
# G. check_acceptance / GateResult
# ---------------------------------------------------------------------------

def test_check_acceptance_passing_metrics():
    result = model1.check_acceptance({"axis_accuracy": 0.95, "offset_mae": 0.04})
    assert result.passed is True
    assert result.failures == []


def test_check_acceptance_gates_are_strict():
    at_acc = model1.check_acceptance(
        {"axis_accuracy": model1.GATE_AXIS_ACCURACY, "offset_mae": 0.01})
    assert at_acc.passed is False
    assert len(at_acc.failures) == 1

    at_mae = model1.check_acceptance(
        {"axis_accuracy": 0.99, "offset_mae": model1.GATE_OFFSET_MAE})
    assert at_mae.passed is False
    assert len(at_mae.failures) == 1

    at_both = model1.check_acceptance(
        {"axis_accuracy": 0.90, "offset_mae": 0.05})
    assert at_both.passed is False
    assert len(at_both.failures) == 2


def test_gate_result_as_dict_carries_thresholds_and_is_json_safe():
    passed = model1.GateResult(axis_accuracy=0.93, offset_mae=0.02)
    d = passed.as_dict()
    assert d["axis_accuracy_gate"] == model1.GATE_AXIS_ACCURACY == 0.90
    assert d["offset_mae_gate"] == model1.GATE_OFFSET_MAE == 0.05
    assert d["passed"] is True and d["failures"] == []
    json.dumps(d)  # raises if anything non-serializable sneaks in

    failed = model1.check_acceptance({"axis_accuracy": 0.5, "offset_mae": 0.5})
    d2 = failed.as_dict()
    assert d2["axis_accuracy"] == 0.5 and d2["offset_mae"] == 0.5
    assert d2["passed"] is False and len(d2["failures"]) == 2
    json.dumps(d2)


# ---------------------------------------------------------------------------
# H. TrainingSession <-> runner contract
# ---------------------------------------------------------------------------

def test_epoch_fn_returns_logger_safe_metrics_and_writes_sidecar(config, tmp_path):
    session = model1.TrainingSession(config)
    run_dir = RunDirectory.create(str(tmp_path), "m1_contract", config,
                                  manifest={}, seed_report={"seed": config.seed},
                                  timestamp=False)

    metrics = session.epoch_fn(1, {"run_dir": run_dir})

    # MetricsLogger.log() raises on unknown keys: our keys must be a subset of
    # its fixed column set, and every early-stopping monitor must be present.
    allowed = set(MetricsLogger.DEFAULT_FIELDS) | {"epoch"}
    assert set(metrics) <= allowed
    assert set(MONITORS) <= set(metrics)
    assert config.section("optim")["monitor"] in metrics
    assert all(isinstance(v, float) for v in metrics.values())
    MetricsLogger(run_dir.metrics_path).log({"epoch": 1, **metrics})  # no raise

    # Sidecar: documented header written once, one row per epoch_fn call.
    details = run_dir.path / "model1_details.csv"
    assert details.is_file()
    with details.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == list(session.DETAIL_FIELDS)
    assert len(rows[1]) == len(session.DETAIL_FIELDS)
    assert len(rows) == 2

    session.epoch_fn(2, {"run_dir": run_dir})
    with details.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert len(rows) == 3
    assert rows[0] == list(session.DETAIL_FIELDS)


def test_payload_fn_is_checkpoint_store_compatible(config):
    session = model1.TrainingSession(config)
    payload = session.payload_fn()

    assert payload
    assert set(payload) == set(session.model.state_dict())
    for value in payload.values():
        arr = np.asarray(value)   # CheckpointStore._to_numpy does exactly this
        assert isinstance(arr, np.ndarray)
        assert arr.size > 0


# ---------------------------------------------------------------------------
# I. Determinism (reproducible run directories)
# ---------------------------------------------------------------------------

def test_session_init_ignores_prior_rng_state(config):
    """The CLI builds the session before train.run seeds (model1-first-seed-nondeterminism)."""
    torch.manual_seed(12345)
    torch.rand(17)
    s1 = model1.TrainingSession(config)
    torch.manual_seed(999)
    torch.rand(3)
    s2 = model1.TrainingSession(config)
    for key, value in s2.model.state_dict().items():
        assert torch.equal(value, s1.model.state_dict()[key]), key


def test_same_seed_gives_identical_init_and_identical_epoch(config):
    seed_everything(config.seed)
    s1 = model1.TrainingSession(config)
    before = {k: v.clone() for k, v in s1.model.state_dict().items()}

    seed_everything(config.seed)
    s2 = model1.TrainingSession(config)
    for key, value in s2.model.state_dict().items():
        assert torch.equal(value, before[key])

    s1.train_epoch()
    s2.train_epoch()
    d1, d2 = s1.model.state_dict(), s2.model.state_dict()
    for key in d1:
        assert torch.equal(d1[key], d2[key]), key
    # ... and the epoch actually moved the weights (otherwise "identical" is vacuous).
    assert not torch.equal(d1["stem.weight"], before["stem.weight"])
    assert not torch.equal(d1["axis_head.weight"], before["axis_head.weight"])


# ---------------------------------------------------------------------------
# J. CLI end to end
# ---------------------------------------------------------------------------

def _cli_args(tmp_path: Path, dataset: Path, *extra: str) -> list:
    return ["--config", str(tmp_path / "cli_config.yaml"),
            "--dataset", str(dataset), "--epochs", "1",
            "--out-dir", str(tmp_path), *extra]


def _write_cli_config(tmp_path: Path, dataset: Path) -> Path:
    path = tmp_path / "cli_config.yaml"
    _config(tmp_path, dataset, optim={"epochs": 1}).save_yaml(path)
    return path


def test_cli_runs_and_writes_acceptance_json(tmp_path, dataset_file):
    import model1_generalizer

    _write_cli_config(tmp_path, dataset_file)
    rc = model1_generalizer.main(_cli_args(tmp_path, dataset_file))
    assert rc == 0

    reports = list(tmp_path.rglob("acceptance.json"))
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert "gates" in report
    assert "passed" in report["gates"]
    assert isinstance(report["gates"]["axis_accuracy"], float)
    assert isinstance(report["gates"]["offset_mae"], float)


def test_cli_strict_exit_path_returns_1_when_gates_fail(tmp_path, dataset_file,
                                                        monkeypatch):
    """--strict must exit 1; the gate outcome is FORCED here (monkeypatched
    check_acceptance) because only the strict-exit path is under test."""
    import model1_generalizer
    from nosp_train import model1 as m1

    def forced_failure(metrics, **kwargs):
        return m1.GateResult(axis_accuracy=0.0, offset_mae=1.0,
                             failures=["forced failure (strict-exit test)"])

    monkeypatch.setattr(m1, "check_acceptance", forced_failure)
    _write_cli_config(tmp_path, dataset_file)
    rc = model1_generalizer.main(_cli_args(tmp_path, dataset_file, "--strict"))
    assert rc == 1


def test_cli_missing_dataset_returns_2(tmp_path, dataset_file):
    import model1_generalizer

    _write_cli_config(tmp_path, dataset_file)
    rc = model1_generalizer.main(
        _cli_args(tmp_path, tmp_path / "does_not_exist.nospds"))
    assert rc == 2


def test_cli_unknown_config_key_returns_2(tmp_path, dataset_file):
    import model1_generalizer

    bad = tmp_path / "bad_config.yaml"
    bad.write_text("name: x\nbogus_section:\n  a: 1\n", encoding="utf-8")
    rc = model1_generalizer.main(
        ["--config", str(bad), "--dataset", str(dataset_file),
         "--out-dir", str(tmp_path)])
    assert rc == 2


# ---------------------------------------------------------------------------
# K. Separable synthetic data learns above chance (fixed seed)
# ---------------------------------------------------------------------------

def test_separable_dataset_learns_axis_above_chance(tmp_path):
    path = _write_dataset(tmp_path / "separable.nospds", n=60, separable=True)
    cfg = _config(tmp_path, path, seed=11,
                  model={"hidden_width": 32, "depth": 2},
                  optim={"lr": 3e-3, "epochs": 30, "patience": 0,
                         "monitor": "val_loss"},
                  data={"batch_size": 32})

    seed_everything(cfg.seed)
    session = model1.TrainingSession(cfg)
    for _ in range(30):
        session.train_epoch()

    acc = session.evaluate_split("train")["axis_accuracy"]
    assert acc > 0.5
