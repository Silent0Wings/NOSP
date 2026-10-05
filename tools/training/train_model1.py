#!/usr/bin/env python3
"""
Model 1 Generalizer Standalone Training CLI (tools/training/train_model1.py).

Trains the continuous split generalizer ResMLP using the two-stage curriculum:
  Stage 1: Warmup supervised loss (Axis CE + Offset SmoothL1)
  Stage 2: Cost-aware expected cost optimization over the continuous partition candidate grid.

Usage:
    python tools/training/train_model1.py --dataset path/to/dataset.nospds --epochs 25
    python tools/training/train_model1.py --synthetic --epochs 5 --out-onnx assets/neural/nosp_model1_general.onnx
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.loss import HybridMultiTaskLoss
from nosp_train.model1_architecture import Model1ResMLP


def generate_synthetic_dataset(count: int = 500) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """
    Generate synthetic dataset for smoke tests and headless verification.
    """
    torch.manual_seed(42)
    # Pose: 3 position + 4 quaternion rot = 7 features
    poses = torch.randn(count, 7)
    axes = torch.randint(0, 3, (count,))
    offsets = torch.clamp(torch.rand(count) * 0.8 + 0.1, 0.1, 0.9)
    # 153 candidate costs
    costs = torch.rand(count, 153) * 50.0 + 10.0
    return poses, axes, offsets, costs


def train(
    dataset_path: Optional[str] = None,
    synthetic: bool = False,
    epochs: int = 15,
    batch_size: int = 32,
    lr: float = 1e-3,
    warmup_epochs: int = 3,
    out_pt: Optional[str] = None,
    out_onnx: Optional[str] = None,
) -> Model1ResMLP:
    """
    Execute full training loop with HybridMultiTaskLoss.
    """
    if synthetic or not dataset_path:
        poses, axes, offsets, costs = generate_synthetic_dataset(600)
    else:
        # Load dataset if provided
        from dataset_preprocessor import read_dataset, compute_norm_stats, normalize_poses
        records = read_dataset(dataset_path)
        stats = compute_norm_stats(records)
        norm_poses, norm_axes, norm_offsets, norm_costs = normalize_poses(records, stats)
        poses = torch.from_numpy(norm_poses).float()
        axes = torch.from_numpy(norm_axes).long()
        offsets = torch.from_numpy(norm_offsets).float()
        costs = torch.from_numpy(norm_costs).float() if norm_costs is not None else torch.zeros(len(poses), 153)

    train_size = int(0.8 * len(poses))
    train_ds = TensorDataset(poses[:train_size], axes[:train_size], offsets[:train_size], costs[:train_size])
    val_ds = TensorDataset(poses[train_size:], axes[train_size:], offsets[train_size:], costs[train_size:])

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = Model1ResMLP(input_dim=7, hidden_width=64, depth=2)
    criterion = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=warmup_epochs, total_epochs=epochs)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_val_loss = float("inf")

    for epoch in range(1, epochs + 1):
        model.train()
        total_train_loss = 0.0

        for b_poses, b_axes, b_offsets, b_costs in train_loader:
            optimizer.zero_grad()
            axis_logits, offset_pred = model(b_poses)
            loss, _ = criterion(
                axis_logits, offset_pred, b_axes, b_offsets, b_costs, current_epoch=epoch
            )
            loss.backward()
            optimizer.step()
            total_train_loss += loss.item() * len(b_poses)

        scheduler.step()

        # Validation pass
        model.eval()
        total_val_loss = 0.0
        correct_axes = 0
        total_samples = 0
        total_offset_mae = 0.0

        with torch.no_grad():
            for b_poses, b_axes, b_offsets, b_costs in val_loader:
                axis_logits, offset_pred = model(b_poses)
                loss, _ = criterion(
                    axis_logits, offset_pred, b_axes, b_offsets, b_costs, current_epoch=epoch
                )
                total_val_loss += loss.item() * len(b_poses)

                preds = torch.argmax(axis_logits, dim=-1)
                correct_axes += (preds == b_axes).sum().item()
                total_offset_mae += torch.abs(offset_pred.squeeze(-1) - b_offsets).sum().item()
                total_samples += len(b_poses)

        avg_val_loss = total_val_loss / max(1, total_samples)
        acc = correct_axes / max(1, total_samples)
        mae = total_offset_mae / max(1, total_samples)

        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss

        print(f"Epoch {epoch:02d}/{epochs:02d} | Val Loss: {avg_val_loss:.4f} | Axis Acc: {acc*100:.1f}% | Offset MAE: {mae:.4f}")

    # Export checkpoints if requested
    if out_pt:
        pt_path = Path(out_pt)
        pt_path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), pt_path)
        print(f"Saved PyTorch weights to: {pt_path}")

    if out_onnx:
        onnx_path = Path(out_onnx)
        onnx_path.parent.mkdir(parents=True, exist_ok=True)
        dummy_input = torch.randn(1, 7)
        torch.onnx.export(
            model,
            dummy_input,
            onnx_path,
            input_names=["pose_features"],
            output_names=["axis_logits", "split_offset"],
            dynamic_axes={"pose_features": {0: "batch_size"}, "axis_logits": {0: "batch_size"}, "split_offset": {0: "batch_size"}},
            opset_version=14,
        )
        print(f"Exported ONNX model to: {onnx_path}")

    return model


def main() -> None:
    parser = argparse.ArgumentParser(description="Model 1 Generalizer ResMLP Trainer")
    parser.add_argument("--dataset", type=str, default=None, help="Path to input .nospds dataset")
    parser.add_argument("--synthetic", action="store_true", help="Train on synthetic dataset")
    parser.add_argument("--epochs", type=int, default=10, help="Number of training epochs")
    parser.add_argument("--batch-size", type=int, default=32, help="Mini-batch size")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate")
    parser.add_argument("--warmup-epochs", type=int, default=3, help="Curriculum warmup epochs")
    parser.add_argument("--out-pt", type=str, default=None, help="Output .pt checkpoint path")
    parser.add_argument("--out-onnx", type=str, default=None, help="Output .onnx artifact path")

    args = parser.parse_args()
    train(
        dataset_path=args.dataset,
        synthetic=args.synthetic or (args.dataset is None),
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        warmup_epochs=args.warmup_epochs,
        out_pt=args.out_pt,
        out_onnx=args.out_onnx,
    )


if __name__ == "__main__":
    main()
