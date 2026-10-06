"""
Non-synthetic dataset branch smoke test for the Model 1 trainer
(tools/training/tests/test_dataset_branch.py).

Drives train(synthetic=False, dataset_path=...) over a tiny generated schema-v2
.nospds file so the real-data path cannot rot silently again (it previously
broke on a wrong-arity normalize_poses unpack before training started).

The fixture is generated inside the test (tmp_path) via nosp_schema's
write_nosp_dataset helper, and never depends on any checked-in / benchmark
dataset file (e.g. .ignore/benchmark_results/m1_dataset_5000.nospds).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset
from nosp_train.model1_architecture import Model1ResMLP
from train_model1 import train


def _write_fixture_dataset(path: Path, n: int = 40) -> Path:
    """
    Build a tiny valid schema-v2 .nospds dataset (record size 684) with a
    non-degenerate camera orbit, in-range supervision columns, and finite
    view-depth labels, then write it through nosp_schema.write_nosp_dataset
    (valid header + CRC32). `n` is chosen so every train/val batch at
    batch_size=8 has >= 2 rows (BatchNorm-safe).
    """
    rng = np.random.default_rng(1234)
    records = np.zeros(n, dtype=DATASET_RECORD_DTYPE)

    # Non-degenerate camera orbit so norm stats (center/radius) are well-defined.
    theta = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    records["pose"]["posX"] = np.cos(theta).astype(np.float32)
    records["pose"]["posY"] = np.sin(theta).astype(np.float32)
    records["pose"]["posZ"] = np.linspace(-0.5, 0.5, n).astype(np.float32)
    # Identity rotations (valid unit quaternions: qw=1, xyz=0).
    records["pose"]["rotW"] = 1.0
    records["pose"]["fov"] = 60.0
    records["pose"]["viewpointId"] = np.arange(n, dtype=np.uint32)

    # Supervision columns read straight from the schema record.
    records["bestAxis"] = (np.arange(n) % 3).astype(np.uint32)     # {0, 1, 2}
    records["bestT"] = (0.1 + 0.8 * rng.random(n)).astype(np.float32)
    records["bestCost"] = 1.0
    records["sahCost"] = 1.1
    records["headroomPct"] = 5.0
    records["nearTie"] = 0
    records["costVector"] = (10.0 + 50.0 * rng.random((n, 153))).astype(np.float32)

    # Finite view-depth labels inside the admissible slider band [0.05, 0.95].
    records["viewDepthBestT"] = (0.05 + 0.9 * rng.random(n)).astype(np.float32)
    records["viewDepthBestDistance"] = (0.5 + rng.random(n)).astype(np.float32)
    records["viewDepthHeadroomPct"] = (10.0 * rng.random(n)).astype(np.float32)

    write_nosp_dataset(str(path), records, ct=1.0, ci=1.2)
    return path


def test_train_non_synthetic_dataset_branch(tmp_path: Path):
    """train(synthetic=False, dataset_path=...) must complete on a real dataset."""
    ds_path = _write_fixture_dataset(tmp_path / "fixture.nospds", n=40)

    model = train(
        dataset_path=str(ds_path),
        synthetic=False,
        epochs=2,
        batch_size=8,
        lr=1e-3,
        warmup_epochs=1,
    )

    assert isinstance(model, Model1ResMLP)
