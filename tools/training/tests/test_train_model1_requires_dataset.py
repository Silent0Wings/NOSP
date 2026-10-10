"""
Model 1 trainer refuses to train without an explicit data source.

Backlog `train-model1-silent-synthetic-default`
(plan_train_model1_silent_synthetic_default.md, Stage 3 T1-T5): a missing
`--dataset` used to fall back silently to `generate_synthetic_dataset(600)`, in
both the CLI and `train()`. Synthetic training is now an explicit smoke mode
that can never write into the deployed model directory. T6 is the unchanged
`test_model1_trainer.py::test_end_to_end_training_smoke`.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from train_model1 import DEPLOYED_MODEL_DIR, train  # noqa: E402

CLI = TRAINING_DIR / "train_model1.py"


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True,
                          cwd=str(TRAINING_DIR), timeout=120)


def test_train_without_source_raises(tmp_path: Path):
    """T1: no dataset and no synthetic flag -> ValueError, nothing written."""
    out_onnx = tmp_path / "m.onnx"
    with pytest.raises(ValueError, match="no dataset"):
        train(dataset_path=None, synthetic=False, epochs=1, out_onnx=str(out_onnx))
    assert not any(tmp_path.iterdir())


def test_train_with_both_sources_raises(tmp_path: Path):
    """T2: a dataset path and synthetic=True together -> ValueError."""
    with pytest.raises(ValueError, match="exclusive"):
        train(dataset_path=str(tmp_path / "x.nospds"), synthetic=True, epochs=1)


def test_cli_without_source_exits_2():
    """T3: the CLI with neither flag is a usage error naming --dataset."""
    proc = _run_cli("--epochs", "1")
    assert proc.returncode == 2
    assert "--dataset" in proc.stderr


def test_cli_with_both_sources_exits_2(tmp_path: Path):
    """T4: --dataset and --synthetic together is a usage error."""
    proc = _run_cli("--dataset", str(tmp_path / "x.nospds"), "--synthetic", "--epochs", "1")
    assert proc.returncode == 2
    assert "not allowed with" in proc.stderr


@pytest.mark.parametrize("kind", ["out_onnx", "out_pt"])
def test_synthetic_refuses_deployed_model_dir(kind: str):
    """T5: a synthetic run may not target assets/neural/; refused before any epoch."""
    target = DEPLOYED_MODEL_DIR / f"__never_written_{kind}.bin"
    with pytest.raises(ValueError, match="deployed model directory"):
        train(synthetic=True, epochs=1, **{kind: str(target)})
    assert not target.exists()
