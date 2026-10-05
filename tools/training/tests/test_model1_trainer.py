"""
Unit tests for Model 1 Generalizer trainer and hybrid loss module
(tools/training/tests/test_model1_trainer.py).
"""

from __future__ import annotations

import sys
from pathlib import Path
import pytest
import torch

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.loss import HybridMultiTaskLoss
from nosp_train.model1_architecture import Model1ResMLP
from train_model1 import train, generate_synthetic_dataset


def test_hybrid_loss_warmup():
    loss_fn = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=5, total_epochs=20)
    assert loss_fn.get_alpha(1) == 0.0
    assert loss_fn.get_alpha(5) == 0.0

    axis_logits = torch.randn(4, 3, requires_grad=True)
    offset_pred = torch.tensor([[0.3], [0.4], [0.5], [0.6]], requires_grad=True)
    target_axis = torch.tensor([0, 1, 2, 0])
    target_offset = torch.tensor([0.35, 0.42, 0.48, 0.61])

    loss, metrics = loss_fn(axis_logits, offset_pred, target_axis, target_offset, current_epoch=2)
    assert loss.item() > 0.0
    assert metrics["alpha"] == 0.0
    assert metrics["loss_cost"] == 0.0

    loss.backward()
    assert axis_logits.grad is not None
    assert offset_pred.grad is not None


def test_hybrid_loss_cost_aware():
    loss_fn = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=2, total_epochs=10)
    alpha = loss_fn.get_alpha(6)
    assert 0.0 < alpha < 1.0

    axis_logits = torch.randn(4, 3, requires_grad=True)
    offset_pred = torch.tensor([[0.2], [0.5], [0.8], [0.5]], requires_grad=True)
    target_axis = torch.tensor([0, 1, 2, 0])
    target_offset = torch.tensor([0.2, 0.5, 0.8, 0.5])
    candidate_costs = torch.rand(4, 153) * 10.0

    loss, metrics = loss_fn(
        axis_logits, offset_pred, target_axis, target_offset, candidate_costs, current_epoch=6
    )
    assert loss.item() > 0.0
    assert metrics["loss_cost"] > 0.0
    assert metrics["alpha"] == alpha

    loss.backward()
    assert axis_logits.grad is not None
    assert offset_pred.grad is not None


def test_curriculum_alpha_schedule():
    loss_fn = HybridMultiTaskLoss(warmup_epochs=5, total_epochs=25)
    assert loss_fn.get_alpha(0) == 0.0
    assert loss_fn.get_alpha(5) == 0.0
    assert abs(loss_fn.get_alpha(15) - 0.5) < 1e-5
    assert loss_fn.get_alpha(25) == 1.0
    assert loss_fn.get_alpha(30) == 1.0


def test_end_to_end_training_smoke(tmp_path: Path):
    out_pt = tmp_path / "model1_test.pt"
    out_onnx = tmp_path / "model1_test.onnx"

    model = train(
        dataset_path=None,
        synthetic=True,
        epochs=3,
        batch_size=16,
        lr=2e-3,
        warmup_epochs=1,
        out_pt=str(out_pt),
        out_onnx=str(out_onnx),
    )

    assert isinstance(model, Model1ResMLP)
    assert out_pt.exists()
    assert out_onnx.exists()
    assert out_onnx.stat().st_size > 1000
