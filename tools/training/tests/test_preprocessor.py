"""
Unit tests for the dataset preprocessor (tools/training/tests/test_preprocessor.py).

Torch-dependent sections are gated with importorskip so the suite runs
torch-free; everything else exercises the NumPy-first paths.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from dataset_preprocessor import (
    CANDIDATE_COUNT,
    NOSPDataset,
    NumpyDataLoader,
    NormalizationStats,
    axis_balance,
    build_soft_labels,
    canonicalize_quaternions,
    compute_norm_stats,
    compute_unit_directions,
    make_dataloader,
    make_splits,
    normalize_poses,
    prepare,
    read_dataset,
)
from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset

N_VIEWS = 40


# ---------------------------------------------------------------------------
# Fixtures: deterministic orbit dataset written through the schema mirror
# ---------------------------------------------------------------------------

def _orbit_positions(n: int = N_VIEWS, radius: float = 5.0) -> np.ndarray:
    """Golden-angle spiral on a sphere (y-up): points 0..5 sit in the y>0.7 cap."""
    i = np.arange(n, dtype=np.float64)
    phi = np.arccos(1.0 - 2.0 * (i + 0.5) / n)      # polar angle from +Y
    theta = math.pi * (1.0 + 5.0 ** 0.5) * i        # golden angle
    x = np.sin(phi) * np.cos(theta) * radius
    y = np.cos(phi) * radius
    z = np.sin(phi) * np.sin(theta) * radius
    return np.stack([x, y, z], axis=1)


def _make_records(tmp_path: Path, n: int = N_VIEWS) -> tuple:
    pos = _orbit_positions(n)
    records = np.zeros(n, dtype=DATASET_RECORD_DTYPE)

    records["pose"]["posX"] = pos[:, 0]
    records["pose"]["posY"] = pos[:, 1]
    records["pose"]["posZ"] = pos[:, 2]
    # Non-unit quaternions with alternating sign: canonicalization must fix both.
    base = np.array([2.0, -0.5, 0.3, 0.1])
    signs = np.where(np.arange(n) % 2 == 0, 1.0, -1.0).reshape(-1, 1)
    quats = base * signs
    records["pose"]["rotW"] = quats[:, 0]
    records["pose"]["rotX"] = quats[:, 1]
    records["pose"]["rotY"] = quats[:, 2]
    records["pose"]["rotZ"] = quats[:, 3]
    records["pose"]["fov"] = 45.0
    records["pose"]["viewpointId"] = np.arange(n)

    records["bestAxis"] = np.arange(n) % 3
    records["bestT"] = (np.arange(n) % 51) / 50.0
    records["bestCost"] = 100.0 + np.arange(n)
    records["sahCost"] = 150.0
    records["headroomPct"] = 33.0
    records["nearTie"] = 0

    # Cost vectors: unique argmin at k_i = i % 152 + 1 (never 0); candidate 0
    # always degenerate (+inf); the LAST row is all-invalid (uniform fallback).
    k = np.arange(CANDIDATE_COUNT, dtype=np.float64)
    winners = (np.arange(n) % 152) + 1
    costs = np.abs(k[None, :] - winners[:, None]) * 0.5
    costs[:, 0] = np.inf
    costs[-1, :] = np.inf
    records["costVector"] = costs

    path = tmp_path / "preproc_fixture.nospds"
    write_nosp_dataset(path, records)
    return path, records, winners, costs


@pytest.fixture()
def dataset_file(tmp_path):
    return _make_records(tmp_path)


# ---------------------------------------------------------------------------
# Parser (data-loader-parser): CRC + version verification
# ---------------------------------------------------------------------------

def test_read_dataset_roundtrip(dataset_file):
    path, records, _, _ = dataset_file
    header, loaded = read_dataset(path)
    assert header.version == 2
    assert header.record_count == N_VIEWS
    assert len(loaded) == N_VIEWS
    assert loaded.dtype == DATASET_RECORD_DTYPE


def test_read_dataset_rejects_corrupt_payload(dataset_file):
    path, _, _, _ = dataset_file
    data = bytearray(path.read_bytes())
    data[64 + 10] ^= 0xFF
    path.write_bytes(data)
    with pytest.raises(ValueError, match="CRC32"):
        read_dataset(path)


def test_read_dataset_rejects_bad_version(dataset_file):
    path, _, _, _ = dataset_file
    data = bytearray(path.read_bytes())
    data[8], data[9] = 9, 0
    path.write_bytes(data)
    with pytest.raises(ValueError, match="version"):
        read_dataset(path)


# ---------------------------------------------------------------------------
# Normalization (tensor-normalization)
# ---------------------------------------------------------------------------

def test_orbit_norms_track_distance_multiplier(dataset_file):
    _, records, _, _ = dataset_file
    for dm in (1.0, 2.0):
        stats = compute_norm_stats(records, distance_multiplier=dm)
        feats = normalize_poses(records, stats)
        norms = np.linalg.norm(feats[:, :3], axis=1)
        # Radius-normalized orbit: ||p_hat|| ~ distance_multiplier.
        assert norms.max() == pytest.approx(dm, abs=1e-4)
        assert norms.min() > dm * 0.9
        assert np.all(norms <= dm + 1e-4)


def test_quaternion_canonicalization(dataset_file):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    feats = normalize_poses(records, stats)
    q = feats[:, 3:7]

    norms = np.linalg.norm(q, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)
    assert np.all(q[:, 0] >= 0.0)

    # Sign-invariance: q and -q map to the SAME canonical quaternion.
    unit = q[0]
    flipped = canonicalize_quaternions((-unit)[None, :])[0]
    assert np.allclose(unit, flipped, atol=1e-6)

    # Alternating-sign inputs collapsed to a single canonical representative.
    assert np.allclose(q[0], q[1], atol=1e-6)


def test_unit_directions_are_unit(dataset_file):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    dirs = compute_unit_directions(records, stats)
    assert np.allclose(np.linalg.norm(dirs, axis=1), 1.0, atol=1e-6)


# ---------------------------------------------------------------------------
# Splits (split-strategies)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("strategy", ["interleaved", "cap_holdout"])
def test_splits_are_disjoint_and_complete(dataset_file, strategy):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    splits = make_splits(records, strategy=strategy, stats=stats)

    parts = [splits.train, splits.val, splits.test]
    total = sum(len(p) for p in parts)
    assert total == len(records)

    seen = np.concatenate(parts)
    assert len(np.unique(seen)) == len(records)  # no viewpoint in two splits

    # view_id level guarantee (tracker `preprocessor-tests`).
    ids = records["pose"]["viewpointId"]
    id_sets = [set(ids[p].tolist()) for p in parts]
    assert not (id_sets[0] & id_sets[1])
    assert not (id_sets[0] & id_sets[2])
    assert not (id_sets[1] & id_sets[2])


def test_interleaved_ratio_and_determinism(dataset_file):
    _, records, _, _ = dataset_file
    s1 = make_splits(records, strategy="interleaved")
    s2 = make_splits(records, strategy="interleaved")

    # Exact 80/10/10 for N=40: held-out = i % 5 == 0, alternating val/test.
    assert len(s1.val) == 4
    assert len(s1.test) == 4
    assert len(s1.train) == 32
    assert np.array_equal(s1.train, s2.train)
    assert np.array_equal(s1.val, s2.val)
    assert np.array_equal(s1.test, s2.test)
    assert np.array_equal(s1.val, np.array([0, 10, 20, 30]))
    assert np.array_equal(s1.test, np.array([5, 15, 25, 35]))


def test_cap_holdout_puts_cap_in_test_only(dataset_file):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    dirs = compute_unit_directions(records, stats)
    splits = make_splits(records, strategy="cap_holdout", stats=stats,
                         cap_threshold=0.7)

    cap_mask = dirs[:, 1] > 0.7
    assert set(np.nonzero(cap_mask)[0].tolist()) == set(splits.test.tolist())
    # Validation stays outside the cap and follows the interleaved rule.
    assert not np.any(cap_mask[splits.val])
    assert np.all(splits.val % 5 == 0)
    assert len(splits.test) >= 1  # the fixture really exercises the cap path


def test_axis_balance_report(dataset_file):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    for strategy in ("interleaved", "cap_holdout"):
        splits = make_splits(records, strategy=strategy, stats=stats)
        report = axis_balance(records, splits)
        for split_name, block in report.items():
            counts = block["counts"]
            fracs = block["fractions"]
            assert sum(counts.values()) == block["total"]
            assert sum(fracs.values()) == pytest.approx(1.0)
            assert set(counts.keys()) == {0, 1, 2}


# ---------------------------------------------------------------------------
# Soft labels (soft-label-construction)
# ---------------------------------------------------------------------------

def test_soft_labels_distribution_properties(dataset_file):
    _, _, _, costs = dataset_file
    probs = build_soft_labels(costs, tau=1.0)

    assert probs.shape == (N_VIEWS, CANDIDATE_COUNT)
    assert np.allclose(probs.sum(axis=1), 1.0, atol=1e-5)
    assert np.all(probs >= 0.0)

    # Degenerate candidate 0 (+inf cost) carries zero probability in every
    # FINITE row (the last row is all-invalid and falls back to uniform).
    assert np.all(probs[:-1, 0] == 0.0)

    # Rows 0..N-2: argmax(probability) == argmin(cost).
    finite_rows = costs[:-1]
    argmin = np.argmin(finite_rows, axis=1)
    argmax = np.argmax(probs[:-1], axis=1)
    assert np.array_equal(argmin, argmax)

    # All-invalid final row -> uniform fallback, never NaN.
    assert np.allclose(probs[-1], 1.0 / CANDIDATE_COUNT)
    assert np.all(np.isfinite(probs))


def test_soft_label_temperature():
    k = np.arange(CANDIDATE_COUNT, dtype=np.float64)
    costs = np.abs(k[None, :] - 10.0) * 0.1
    cold = build_soft_labels(costs, tau=0.01)[0]
    hot = build_soft_labels(costs, tau=100.0)[0]
    # Low temperature concentrates mass on the argmin; high flattens it.
    assert cold.max() > 0.99
    assert hot.max() < 0.1
    assert cold.max() > hot.max()


def test_soft_label_validation():
    with pytest.raises(ValueError):
        build_soft_labels(np.zeros((3, 100)))
    with pytest.raises(ValueError):
        build_soft_labels(np.zeros((3, CANDIDATE_COUNT)), tau=0.0)
    with pytest.raises(ValueError):
        build_soft_labels(np.zeros((3, CANDIDATE_COUNT)), tau=float("nan"))


# ---------------------------------------------------------------------------
# norm_stats.json round-trip
# ---------------------------------------------------------------------------

def test_norm_stats_json_roundtrip(tmp_path, dataset_file):
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records, distance_multiplier=1.5)
    out = tmp_path / "norm_stats.json"
    stats.save(out)
    loaded = NormalizationStats.load(out)

    assert np.allclose(loaded.center, stats.center)
    assert loaded.radius == pytest.approx(stats.radius)
    assert loaded.distance_multiplier == pytest.approx(1.5)
    # The file is real JSON with the fields the ONNX bake step will read.
    text = out.read_text()
    assert '"center"' in text and '"radius"' in text


# ---------------------------------------------------------------------------
# Dataset shapes + deterministic loaders (plan section 3 / done-when)
# ---------------------------------------------------------------------------

def test_dataset_item_and_batch_shapes(dataset_file):
    path, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    ds = NOSPDataset(records, stats)

    pose, axis, offset = ds[0]
    assert pose.shape == (7,)
    assert axis.shape == (3,)
    assert offset.shape == (1,)
    assert np.argmax(axis) == records["bestAxis"][0]

    loader = NumpyDataLoader(ds, batch_size=8, shuffle=False)
    poses, axes, offsets = next(iter(loader))
    assert poses.shape == (8, 7)
    assert axes.shape == (8, 3)
    assert offsets.shape == (8, 1)


def test_dataset_with_soft_labels(dataset_file):
    path, records, _, costs = dataset_file
    stats = compute_norm_stats(records)
    soft = build_soft_labels(costs)
    ds = NOSPDataset(records, stats, soft_labels=soft)
    item = ds[3]
    assert len(item) == 4
    assert item[3].shape == (CANDIDATE_COUNT,)


@pytest.mark.parametrize("strategy", ["interleaved", "cap_holdout"])
def test_deterministic_batches_from_seed(dataset_file, strategy):
    """Done-when: DataLoaders for BOTH split strategies are seed-deterministic."""
    path, records, _, _ = dataset_file
    prepared = prepare(path)   # full pipeline incl. norm_stats fields

    splits = prepared.splits[strategy]
    for split_name in ("train", "val", "test"):
        idx = splits.as_dict()[split_name]
        if len(idx) == 0:
            continue
        ds = NOSPDataset(prepared.records, prepared.stats, indices=idx)

        # Two loaders with the same seed must agree exactly (each iteration
        # recomputes the seeded permutation); a third seed must differ.
        l1 = NumpyDataLoader(ds, batch_size=5, shuffle=True, seed=1234)
        l2 = NumpyDataLoader(ds, batch_size=5, shuffle=True, seed=1234)
        l3 = NumpyDataLoader(ds, batch_size=5, shuffle=True, seed=99)
        b1 = np.concatenate([b[0] for b in l1], axis=0)
        b2 = np.concatenate([b[0] for b in l2], axis=0)
        b3 = np.concatenate([b[0] for b in l3], axis=0)

        assert np.array_equal(b1, b2)          # same seed -> identical batches
        assert b1.shape[0] == len(idx)
        if len(idx) > 1:
            assert not np.array_equal(b1, b3)  # different seed -> shuffled order
        # One iteration of the SAME loader twice also stays deterministic.
        it1 = np.concatenate([b[0] for b in l1], axis=0)
        assert np.array_equal(b1, it1)


def test_prepare_bundle(dataset_file, tmp_path):
    path, records, _, _ = dataset_file
    stats_path = tmp_path / "norm_stats.json"
    prepared = prepare(path, distance_multiplier=1.0, tau=0.5,
                       norm_stats_out=stats_path)

    assert stats_path.exists()
    assert prepared.records.shape == (N_VIEWS,)
    assert prepared.soft_labels.shape == (N_VIEWS, CANDIDATE_COUNT)
    assert set(prepared.splits.keys()) == {"interleaved", "cap_holdout"}
    assert set(prepared.balance.keys()) == {"interleaved", "cap_holdout"}
    assert prepared.stats.feature_mean.shape == (7,)
    assert prepared.stats.feature_std.shape == (7,)


# ---------------------------------------------------------------------------
# Torch-gated paths (plan stage 2) — skipped when torch is absent
# ---------------------------------------------------------------------------

def test_torch_dataloader_shapes(dataset_file):
    torch = pytest.importorskip("torch")
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)

    ds = NOSPDataset(records, stats, backend="torch")
    loader = make_dataloader(ds, batch_size=8, shuffle=True, seed=7)

    poses, axes, offsets = next(iter(loader))
    assert isinstance(poses, torch.Tensor)
    assert poses.shape == (8, 7)
    assert axes.shape == (8, 3)
    assert offsets.shape == (8, 1)

    # Seeded torch shuffling: two loaders with the same seed agree.
    loader2 = make_dataloader(ds, batch_size=8, shuffle=True, seed=7)
    poses2, _, _ = next(iter(loader2))
    assert torch.equal(poses, poses2)


def test_numpy_backend_when_torch_missing(dataset_file):
    import dataset_preprocessor as dp
    if dp.TORCH_AVAILABLE:
        pytest.skip("torch installed; auto backend is torch by design")
    _, records, _, _ = dataset_file
    stats = compute_norm_stats(records)
    ds = NOSPDataset(records, stats, backend="auto")
    assert ds.backend == "numpy"
    with pytest.raises(ImportError):
        NOSPDataset(records, stats, backend="torch")
