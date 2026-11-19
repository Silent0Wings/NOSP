"""
Model 1 Generalizer ResMLP training pipeline
(tools/training/nosp_train/train_model1.py).

The main Model 1 trainer is nosp_train/model1_cli.py; this second one is kept on purpose
(owner decision 2026-11-05, see .ignore/owner_decisions.md).

    python tools/training/nosp_train/train_model1.py --dataset <file> --epochs 40
    python -m nosp_train.train_model1 --dataset <file> --epochs 40

Trains the Model 1 ResMLP (see model1_architecture.py) with a multi-task
objective over a prepared .nospds dataset:

    L = CrossEntropy(axis_logits, bestAxis)
      + lambda_offset * SmoothL1(offset, bestT)

matching the model-architecture recommendation (cross-entropy for the
{X, Y, Z} split-axis classification, SmoothL1 for the continuous plane offset).
The offset head is a scaled sigmoid bounded to (0.1, 0.9); targets are clamped
to the same band so prediction and label live in one domain (Task 14's
t in [0.1, 0.9]).

Key requirements covered:
  * cross-entropy loss for split axis prediction (X, Y, Z)
  * smooth L1 loss for split offset t in [0.1, 0.9]
  * learning-rate scheduling (cosine / step / plateau / none)
  * validation metrics (axis accuracy, offset MAE, val loss) every epoch
  * checkpoint saving to assets/neural/checkpoints/ (best + last, each with a
    per-run versioned copy, plus a summary carrying the format version + stamp)

Uses the existing Python environment at tools/training/.venv.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
_TRAINING_DIR = _REPO_ROOT / "tools" / "training"
for _extra in (str(_TRAINING_DIR), str(_REPO_ROOT)):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import torch
from torch.utils.data import DataLoader, Dataset

from dataset_preprocessor import (
    AXIS_CLASSES,
    POSE_DIM,
    compute_norm_stats,
    make_splits,
    normalize_poses,
    read_dataset,
)
from nosp_train.model1_architecture import (
    OFFSET_MAX,
    OFFSET_MIN,
    Model1ResMLP,
    TORCH_AVAILABLE,
    build_model,
    count_parameters,
)

DEFAULT_DATASET = str(_REPO_ROOT / ".ignore" / "benchmark_results"
                      / "m1_dataset_5000.nospds")
DEFAULT_CHECKPOINT_DIR = str(_REPO_ROOT / "assets" / "neural" / "checkpoints")

LR_SCHEDULES = ("cosine", "step", "plateau", "none")
SPLIT_STRATEGIES = ("interleaved", "cap_holdout")

CHECKPOINT_FORMAT_VERSION = 1  # bump when the checkpoint payload layout changes


def make_run_stamp(t: Optional[float] = None) -> str:
    """Version tag for one run's checkpoints (second resolution, local time).

    Every training run writes its own ``model1_resmlp_{best,last}_<stamp>.pt``
    pair so consecutive runs are retained instead of silently overwriting each
    other, while the un-stamped names stay as the "latest run" accessors.
    """
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(t))


def seed_everything(seed: int) -> None:
    """Seed Python/NumPy/Torch so a run is reproducible for a fixed seed."""
    seed = int(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


# ---------------------------------------------------------------------------
# Dataset plumbing (thin tensor view over the schema-verified records)
# ---------------------------------------------------------------------------

class PoseSplitDataset(Dataset):
    """
    One split of the dataset as (pose, axis, offset) tensors.

    `pose` is the normalized (N, 7) feature vector, `axis` the integer best
    axis in {0, 1, 2}, and `offset` the continuous bestT in (1,)-shape.
    """

    def __init__(self, poses: np.ndarray, axes: np.ndarray,
                 offsets: np.ndarray, indices: Sequence[int]):
        self.poses = np.ascontiguousarray(poses, dtype=np.float32)
        self.axes = np.asarray(axes, dtype=np.int64).reshape(-1)
        self.offsets = np.ascontiguousarray(offsets, dtype=np.float32).reshape(-1, 1)
        self.indices = np.asarray(indices, dtype=np.int64)
        if self.offsets.shape[0] != self.axes.shape[0]:
            raise ValueError("axes and offsets must have the same length")

    def __len__(self) -> int:
        return len(self.indices)

    def __getitem__(self, i: int) -> Tuple["torch.Tensor", "torch.Tensor", "torch.Tensor"]:
        idx = int(self.indices[i])
        return (
            torch.from_numpy(self.poses[idx]),
            torch.tensor(int(self.axes[idx]), dtype=torch.long),
            torch.from_numpy(self.offsets[idx]),
        )


def load_splits(dataset_path: str, strategy: str, max_samples: int = 0):
    """
    Schema-verified load + pose normalization + train/val/test split.

    Returns (header, stats, poses, axes, offsets, splits).
    """
    header, records = read_dataset(dataset_path)
    if max_samples > 0 and len(records) > max_samples:
        records = records[:max_samples]

    stats = compute_norm_stats(records)
    poses = normalize_poses(records, stats)                       # (N, 7)
    axes = np.asarray(records["bestAxis"], dtype=np.int64).reshape(-1)
    offsets = np.asarray(records["bestT"], dtype=np.float32).reshape(-1, 1)
    splits = make_splits(records, strategy=strategy, stats=stats)
    return header, stats, poses, axes, offsets, splits


# ---------------------------------------------------------------------------
# Loss + evaluation
# ---------------------------------------------------------------------------

def _clamp_target(t: "torch.Tensor", lo: float = OFFSET_MIN,
                  hi: float = OFFSET_MAX) -> "torch.Tensor":
    """Clamp offset labels into the head's [0.1, 0.9] output domain."""
    return torch.clamp(t, min=lo, max=hi)


def compute_loss(axis_logits: "torch.Tensor",
                 offset: "torch.Tensor",
                 axis: "torch.Tensor",
                 target_offset: "torch.Tensor",
                 lambda_offset: float = 1.0,
                 offset_min: float = OFFSET_MIN,
                 offset_max: float = OFFSET_MAX,
                 depth: "Optional[torch.Tensor]" = None,
                 target_depth: "Optional[torch.Tensor]" = None,
                 lambda_depth: float = 1.0,
                 mode_logits: "Optional[torch.Tensor]" = None,
                 target_mode: "Optional[torch.Tensor]" = None,
                 lambda_mode: float = 1.0) -> Tuple["torch.Tensor", Dict[str, float]]:
    """
    Multi-task objective: cross-entropy over the 3 split axes plus
    lambda * SmoothL1 over the (band-clamped) offset, plus the view-aligned
    depth term when the caller has labels for it, plus the 4-way split-mode
    cross-entropy (L_mode, plan stage 3, item 1, head A) when the caller
    supplies the mode head's logits and its `view_depth_mode_label` targets.

    CONSOLIDATION (backlog `consolidate-loss-and-architecture-duplication`,
    sub-task `single-composite-loss`): the terms are NOT implemented here.
    This function configures the single shared definition
    `nosp_train.losses.composite_model1_loss` — hard axis CE + band-clamped
    offset target, cost term off — and renames its terms into this trainer's
    historical metric keys. The shared term math therefore cannot drift from
    `model1.compute_loss` or `loss.HybridMultiTaskLoss`.

    Returns (total, parts) where `parts` holds the detached per-term scalars for
    the epoch log. Both depth and mode arguments are optional: this trainer's
    loaders carry no depth or mode label today, so those terms contribute
    exactly zero here and the heads stay untrained rather than being taught a
    constant.

    The depth term is MASKED, not defaulted - an unlabelled row must contribute
    no gradient at all. The mode label is always defined, so L_mode needs no
    masking, only the same opt-in convention.
    """
    from nosp_train.losses import composite_model1_loss

    total, terms = composite_model1_loss(
        axis_logits, offset,
        axis_hard_target=axis.reshape(-1).long(),
        # Targets are clamped into the head's [0.1, 0.9] output domain so
        # prediction and label always live in one domain (Task 14).
        offset_target=_clamp_target(target_offset, offset_min, offset_max),
        depth_pred=depth,
        depth_target=target_depth,
        mode_logits=mode_logits,
        mode_target=target_mode,
        lambda_offset=float(lambda_offset),
        lambda_depth=float(lambda_depth),
        lambda_mode=float(lambda_mode),
    )
    parts = {"ce": float(terms["axis_ce"].detach()),
             "offset": float(terms["offset"].detach()),
             "depth": float(terms["depth"].detach()),
             "mode": float(terms["mode"].detach())}
    return total, parts


def evaluate(model: "Model1ResMLP",
             loader: "DataLoader",
             device: "torch.device",
             lambda_offset: float = 1.0,
             offset_min: float = OFFSET_MIN,
             offset_max: float = OFFSET_MAX) -> Dict[str, float]:
    """Validation split metrics: loss, axis accuracy and offset MAE."""
    model.eval()
    n = 0
    correct = 0
    abs_err = 0.0
    loss_sum = 0.0
    ce_sum = 0.0
    with torch.no_grad():
        for pose, axis, target in loader:
            pose = pose.to(device)
            axis = axis.to(device)
            target = target.to(device)
            # depth_t and mode_logits are unused here: this loader carries no
            # depth or mode label, so those heads are simply not trained by
            # this path.
            logits, offset, _depth_t, _mode_logits = model(pose)
            total, parts = compute_loss(logits, offset, axis, target,
                                        lambda_offset=lambda_offset,
                                        offset_min=offset_min, offset_max=offset_max)
            b = pose.shape[0]
            n += b
            loss_sum += float(total) * b
            ce_sum += parts["ce"] * b
            correct += int((logits.argmax(dim=1) == axis.reshape(-1)).sum())
            abs_err += float((offset - _clamp_target(target, offset_min, offset_max)).abs().sum())

    if n == 0:
        raise ValueError("evaluation loader is empty")
    return {"loss": loss_sum / n,
            "axis_accuracy": correct / n,
            "offset_mae": abs_err / n}


# ---------------------------------------------------------------------------
# Checkpointing (assets/neural/checkpoints/)
# ---------------------------------------------------------------------------

def save_checkpoint(path: Path,
                    model: "Model1ResMLP",
                    optimizer: "torch.optim.Optimizer",
                    scheduler: Optional[Any],
                    epoch: int,
                    metrics: Mapping[str, float],
                    hyperparams: Mapping[str, Any],
                    run_stamp: Optional[str] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format_version": CHECKPOINT_FORMAT_VERSION,
        "model_class": "Model1ResMLP",
        "run_stamp": run_stamp,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model_state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "scheduler_state_dict": scheduler.state_dict() if scheduler is not None else None,
        "epoch": int(epoch),
        "metrics": dict(metrics),
        "hyperparams": dict(hyperparams),
    }
    torch.save(payload, path)


# ---------------------------------------------------------------------------
# Training configuration + loop
# ---------------------------------------------------------------------------

@dataclass
class TrainArgs:
    dataset: str = DEFAULT_DATASET
    epochs: int = 40
    batch_size: int = 64
    lr: float = 1e-3
    weight_decay: float = 1e-4
    hidden_width: int = 128
    depth: int = 4
    fourier_bands: int = 4
    offset_min: float = OFFSET_MIN
    offset_max: float = OFFSET_MAX
    lambda_offset: float = 1.0
    strategy: str = "interleaved"
    lr_schedule: str = "cosine"
    lr_step_size: int = 20
    lr_gamma: float = 0.1
    seed: int = 1337
    checkpoint_dir: str = DEFAULT_CHECKPOINT_DIR
    device: str = "auto"
    max_samples: int = 0


def resolve_device(request: str) -> "torch.device":
    if request == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(request)


def build_scheduler(name: str, optimizer: "torch.optim.Optimizer", args: TrainArgs):
    if name == "cosine":
        return torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=max(1, args.epochs))
    if name == "step":
        return torch.optim.lr_scheduler.StepLR(
            optimizer, step_size=max(1, args.lr_step_size), gamma=args.lr_gamma)
    if name == "plateau":
        return torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="min", factor=args.lr_gamma, patience=10)
    if name == "none":
        return None
    raise ValueError(f"unknown lr_schedule {name!r}; expected one of {LR_SCHEDULES}")


def train(args: TrainArgs) -> Dict[str, Any]:
    """Run the full training pipeline and return a summary dict."""
    if not TORCH_AVAILABLE:
        raise ImportError("torch is required; install it into tools/training/.venv")

    seed_everything(args.seed)
    device = resolve_device(args.device)

    # -- data -----------------------------------------------------------------
    header, stats, poses, axes, offsets, splits = load_splits(
        args.dataset, args.strategy, args.max_samples)
    datasets = {name: PoseSplitDataset(poses, axes, offsets, idx)
                for name, idx in splits.as_dict().items()}
    if len(datasets["train"]) == 0:
        raise ValueError("the training split is empty; check the split strategy")
    if len(datasets["val"]) == 0:
        raise ValueError("the validation split is empty; use the 'interleaved' "
                         "strategy or a larger dataset")

    gen = torch.Generator().manual_seed(args.seed)
    loaders = {
        "train": DataLoader(datasets["train"], batch_size=args.batch_size,
                            shuffle=True, generator=gen, drop_last=False),
        "val": DataLoader(datasets["val"], batch_size=args.batch_size,
                          shuffle=False, drop_last=False),
        "test": DataLoader(datasets["test"], batch_size=args.batch_size,
                           shuffle=False, drop_last=False),
    }

    # -- model + optimizer + scheduler -----------------------------------------
    model = build_model(input_dim=POSE_DIM, hidden_width=args.hidden_width,
                        depth=args.depth, fourier_bands=args.fourier_bands,
                        num_axes=AXIS_CLASSES,
                        offset_min=args.offset_min, offset_max=args.offset_max).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr,
                                  weight_decay=args.weight_decay)
    scheduler = build_scheduler(args.lr_schedule, optimizer, args)

    hyperparams = {
        "dataset": args.dataset,
        "record_count": int(header.record_count),
        "strategy": args.strategy,
        "seed": args.seed,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "lr": args.lr,
        "weight_decay": args.weight_decay,
        "hidden_width": args.hidden_width,
        "depth": args.depth,
        "fourier_bands": args.fourier_bands,
        "offset_min": args.offset_min,
        "offset_max": args.offset_max,
        "lambda_offset": args.lambda_offset,
        "lr_schedule": args.lr_schedule,
        "device": str(device),
    }

    ckpt_dir = Path(args.checkpoint_dir)
    run_stamp = make_run_stamp()
    best_path = ckpt_dir / "model1_resmlp_best.pt"
    last_path = ckpt_dir / "model1_resmlp_last.pt"
    best_versioned_path = ckpt_dir / f"model1_resmlp_best_{run_stamp}.pt"
    last_versioned_path = ckpt_dir / f"model1_resmlp_last_{run_stamp}.pt"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    n_train = len(datasets["train"])
    n_val = len(datasets["val"])
    n_test = len(datasets["test"])
    print(f"[train_model1] dataset={args.dataset} records={header.record_count} "
          f"split train/val/test={n_train}/{n_val}/{n_test} "
          f"strategy={args.strategy}")
    print(f"[train_model1] model: hidden={args.hidden_width} depth={args.depth} "
          f"fourier_bands={args.fourier_bands} params={count_parameters(model)} "
          f"device={device}")

    best_val_loss: Optional[float] = None
    best_epoch = 0
    history: List[Dict[str, Any]] = []

    for epoch in range(1, args.epochs + 1):
        t0 = time.time()

        # -- train -------------------------------------------------------------
        model.train()
        n = 0
        train_loss = 0.0
        train_ce = 0.0
        train_off = 0.0
        for pose, axis, target in loaders["train"]:
            pose = pose.to(device)
            axis = axis.to(device)
            target = target.to(device)
            optimizer.zero_grad(set_to_none=True)
            # depth_t and mode_logits are unused here: this loader carries no
            # depth or mode label, so those heads are simply not trained by
            # this path.
            logits, offset, _depth_t, _mode_logits = model(pose)
            total, parts = compute_loss(logits, offset, axis, target,
                                        lambda_offset=args.lambda_offset,
                                        offset_min=args.offset_min,
                                        offset_max=args.offset_max)
            total.backward()
            optimizer.step()
            b = pose.shape[0]
            n += b
            train_loss += float(total.detach()) * b
            train_ce += parts["ce"] * b
            train_off += parts["offset"] * b

        train_loss /= max(1, n)
        train_ce /= max(1, n)
        train_off /= max(1, n)

        # -- validate -----------------------------------------------------------
        val = evaluate(model, loaders["val"], device,
                       lambda_offset=args.lambda_offset,
                       offset_min=args.offset_min, offset_max=args.offset_max)

        # -- scheduler step ------------------------------------------------------
        lr_before = float(optimizer.param_groups[0]["lr"])
        if scheduler is not None:
            if args.lr_schedule == "plateau":
                scheduler.step(val["loss"])
            else:
                scheduler.step()
        lr_after = float(optimizer.param_groups[0]["lr"])

        # -- checkpoint ----------------------------------------------------------
        metrics = {"train_loss": train_loss, "train_ce": train_ce,
                   "train_offset": train_off, "val_loss": val["loss"],
                   "val_axis_accuracy": val["axis_accuracy"],
                   "val_offset_mae": val["offset_mae"], "lr": lr_after}
        if best_val_loss is None or val["loss"] < best_val_loss:
            best_val_loss = val["loss"]
            best_epoch = epoch
            save_checkpoint(best_path, model, optimizer, scheduler, epoch,
                            metrics, hyperparams, run_stamp=run_stamp)
            save_checkpoint(best_versioned_path, model, optimizer, scheduler,
                            epoch, metrics, hyperparams, run_stamp=run_stamp)
        save_checkpoint(last_path, model, optimizer, scheduler, epoch,
                        metrics, hyperparams, run_stamp=run_stamp)
        save_checkpoint(last_versioned_path, model, optimizer, scheduler,
                        epoch, metrics, hyperparams, run_stamp=run_stamp)

        row = {"epoch": epoch, **metrics, "lr_before": lr_before,
               "seconds": round(time.time() - t0, 3)}
        history.append(row)
        print(f"[train_model1] epoch {epoch:3d}/{args.epochs} "
              f"train_loss={train_loss:.5f} (ce={train_ce:.5f} "
              f"offset={train_off:.5f}) "
              f"val_loss={val['loss']:.5f} "
              f"val_acc={val['axis_accuracy']:.4f} "
              f"val_mae={val['offset_mae']:.4f} "
              f"lr={lr_after:.6g} ({row['seconds']:.1f}s)")

    # -- final test split --------------------------------------------------------
    # cap_holdout holds out the top-down cap; a truncated or camera-limited
    # dataset can yield zero such views, so an empty test split is reported,
    # not fatal.
    if len(datasets["test"]) == 0:
        print("[train_model1] test split is empty (no held-out views); "
              "skipping test evaluation")
        test = None
    else:
        test = evaluate(model, loaders["test"], device,
                        lambda_offset=args.lambda_offset,
                        offset_min=args.offset_min, offset_max=args.offset_max)

    summary = {
        "format_version": CHECKPOINT_FORMAT_VERSION,
        "run_stamp": run_stamp,
        "hyperparams": hyperparams,
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "test_metrics": test,
        "best_checkpoint": str(best_path),
        "last_checkpoint": str(last_path),
        "best_versioned_checkpoint": str(best_versioned_path),
        "last_versioned_checkpoint": str(last_versioned_path),
        "history": history,
    }
    (ckpt_dir / "model1_resmlp_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")

    print(f"[train_model1] best val_loss={best_val_loss:.5f} at epoch {best_epoch}")
    if test is not None:
        print(f"[train_model1] test: loss={test['loss']:.5f} "
              f"axis_accuracy={test['axis_accuracy']:.4f} "
              f"offset_mae={test['offset_mae']:.4f}")
    print(f"[train_model1] checkpoints -> {ckpt_dir}")
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="train_model1",
        description="Train Model 1 Generalizer ResMLP (CE axis + SmoothL1 offset).")
    p.add_argument("--dataset", default=DEFAULT_DATASET,
                   help=f"input .nospds file (default: {DEFAULT_DATASET})")
    p.add_argument("--epochs", type=int, default=40)
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--weight-decay", type=float, default=1e-4)
    p.add_argument("--hidden-width", type=int, default=128)
    p.add_argument("--depth", type=int, default=4)
    p.add_argument("--fourier-bands", type=int, default=4)
    p.add_argument("--offset-min", type=float, default=OFFSET_MIN)
    p.add_argument("--offset-max", type=float, default=OFFSET_MAX)
    p.add_argument("--lambda-offset", type=float, default=1.0,
                   help="weight of the SmoothL1 offset term relative to CE")
    p.add_argument("--strategy", choices=SPLIT_STRATEGIES, default="interleaved")
    p.add_argument("--lr-schedule", choices=LR_SCHEDULES, default="cosine")
    p.add_argument("--lr-step-size", type=int, default=20)
    p.add_argument("--lr-gamma", type=float, default=0.1)
    p.add_argument("--seed", type=int, default=1337)
    p.add_argument("--checkpoint-dir", default=DEFAULT_CHECKPOINT_DIR,
                   help="directory for best/last checkpoints "
                        "(default: assets/neural/checkpoints/)")
    p.add_argument("--device", default="auto", help="auto | cpu | cuda")
    p.add_argument("--max-samples", type=int, default=0,
                   help="cap the dataset to N records (0 = all; useful for smoke tests)")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    targs = TrainArgs(
        dataset=args.dataset, epochs=args.epochs, batch_size=args.batch_size,
        lr=args.lr, weight_decay=args.weight_decay,
        hidden_width=args.hidden_width, depth=args.depth,
        fourier_bands=args.fourier_bands,
        offset_min=args.offset_min, offset_max=args.offset_max,
        lambda_offset=args.lambda_offset, strategy=args.strategy,
        lr_schedule=args.lr_schedule, lr_step_size=args.lr_step_size,
        lr_gamma=args.lr_gamma, seed=args.seed,
        checkpoint_dir=args.checkpoint_dir, device=args.device,
        max_samples=args.max_samples)

    if not TORCH_AVAILABLE:
        print("[train_model1] torch is not installed; install it into "
              "tools/training/.venv (pip install torch --index-url "
              "https://download.pytorch.org/whl/cpu)", file=sys.stderr)
        return 3

    try:
        train(targs)
    except (ValueError, FileNotFoundError, OSError, RuntimeError) as exc:
        print(f"[train_model1] error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
