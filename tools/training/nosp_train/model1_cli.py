#!/usr/bin/env python3
"""
Model 1 Generalizer Standalone Training CLI (tools/training/train_model1.py).

This is the main Model 1 trainer. nosp_train/train_model1.py is a second one, kept on purpose
(owner decision 2026-11-05, see .ignore/owner_decisions.md).

Trains the continuous split generalizer ResMLP using the two-stage curriculum:
  Stage 1: Warmup supervised loss (Axis CE + Offset SmoothL1)
  Stage 2: Cost-aware expected cost optimization over the continuous partition candidate grid.

All four heads train: `axis_logits` (3-wide, frozen contract), `split_offset`,
`view_depth_distance` and the 4-way split-mode head `mode_logits`
(plan stage 3, item 1, head A; target = `view_depth_mode_label`). The held-out
split-mode accuracy and 4x4 confusion matrix print at the end of the run, and
the ONNX export carries exactly EXPORT_OUTPUT_NAMES.

Usage:
    python tools/training/train_model1.py --dataset path/to/dataset.nospds --epochs 25
    python tools/training/train_model1.py --synthetic --epochs 5 --out-onnx <tmp>/model1_smoke.onnx

Exactly one data source is required: `--dataset` or `--synthetic`. Synthetic
training is a smoke mode only; it never runs by default and can never write
into `assets/neural/`, where the runtime loads its models from.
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

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.loss import HybridMultiTaskLoss
from nosp_train.model1 import view_depth_mode_label
from nosp_train.model1_architecture import MODE_CLASSES, Model1ResMLP

# Model 1 ONNX export contract. `axis_logits` stays 3 wide and the first three
# outputs keep their names, semantics and positions (read positionally in
# SESSION ORDER by src/neural/DynamicPartitionController.cpp); `mode_logits` is
# appended in the last slot by `view-depth-mode-classification-head`:
# 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE (the `view_depth_mode_label` domain).
EXPORT_OUTPUT_NAMES = ("axis_logits", "split_offset", "view_depth_distance",
                       "mode_logits")
# Exported input name. Reconciled by `export-input-name-reconciliation` (backlog
# `consolidate-loss-and-architecture-duplication`): the C++ bridge binds
# "camera_pose" for BOTH models (RunModel1Inference / CreateModel1Bridge in
# src/neural/OnnxRuntimeBridge.cpp, and DynamicPartitionController.cpp feeds
# "camera_pose"), and Model 2's graph has always used it — so the Model 1
# export was realigned here from the old `pose_features` name to the canonical
# `camera_pose`. No C++ change is involved; test_onnx_contract.py pins it.
EXPORT_INPUT_NAME = "camera_pose"
# Model 1 ONNX opset (backlog `onnx-exporter-validator` `torch-onnx-export`): the
# same opset 17 as Model 2 (export_model2_onnx.OPSET_VERSION) and Model 3/5.
ONNX_OPSET_VERSION = 17

# Names of the 4 split-mode classes, for human-readable reports.
MODE_CLASS_NAMES = ("X", "Y", "Z", "VIEW_DEPTH")


def generate_synthetic_dataset(count: int = 500):
    """
    Generate synthetic dataset for smoke tests and headless verification.

    Returns (poses, axes, offsets, costs, depth_t) where `depth_t` are the
    view-aligned split-distance labels, drawn inside the admissible slider band
    [0.05, 0.95] (see Model1ResMLP.VIEW_DEPTH_T_MIN / VIEW_DEPTH_T_MAX).
    """
    torch.manual_seed(42)
    # Pose: 3 position + 4 quaternion rot = 7 features
    poses = torch.randn(count, 7)
    axes = torch.randint(0, 3, (count,))
    offsets = torch.clamp(torch.rand(count) * 0.8 + 0.1, 0.1, 0.9)
    # 153 candidate costs
    costs = torch.rand(count, 153) * 50.0 + 10.0
    depth_t = torch.rand(count) * 0.9 + 0.05
    return poses, axes, offsets, costs, depth_t


# ---------------------------------------------------------------------------
# Split-mode reporting (plan stage 3, item 1, head A)
# ---------------------------------------------------------------------------

def mode_confusion_matrix(pred_mode, target_mode,
                          num_classes: int = MODE_CLASSES) -> np.ndarray:
    """
    4x4 confusion matrix of the learned split-mode head.

    Rows are the ground-truth class (the `view_depth_mode_label` target), the
    column is the prediction (argmax over `mode_logits`), so the diagonal is
    correct and reading down a column shows where a predicted mode came from.
    """
    pred = np.asarray(pred_mode, dtype=np.int64).reshape(-1)
    target = np.asarray(target_mode, dtype=np.int64).reshape(-1)
    if pred.shape != target.shape:
        raise ValueError(
            f"pred_mode and target_mode must align, got {pred.shape} vs {target.shape}")
    for name, arr in (("pred_mode", pred), ("target_mode", target)):
        if arr.size and (int(arr.min()) < 0 or int(arr.max()) >= num_classes):
            raise ValueError(
                f"{name} must live in [0, {num_classes}), got [{arr.min()}, {arr.max()}]")
    matrix = np.zeros((num_classes, num_classes), dtype=np.int64)
    np.add.at(matrix, (target, pred), 1)
    return matrix


# Classes with fewer held-out rows than this are reported as n/a, never as a
# 0 or 1 that a reader could mistake for evidence (mode-head-eval-split-unbalanced).
MIN_CLASS_SUPPORT = 10


def stratified_split(labels, val_fraction: float = 0.2, seed: int = 42):
    """
    Seeded stratified (train_idx, val_idx): each class contributes
    round(n_c * val_fraction) held-out rows, so a minority class is never
    left out of the held-out tail by record order. Both index arrays are sorted.
    """
    labels = np.asarray(labels).reshape(-1)
    rng = np.random.default_rng(seed)
    val = []
    for c in np.unique(labels):
        idx = np.flatnonzero(labels == c)
        rng.shuffle(idx)
        val.append(idx[:int(round(len(idx) * val_fraction))])
    val_idx = np.sort(np.concatenate(val)) if val else np.zeros(0, dtype=np.int64)
    mask = np.ones(len(labels), dtype=bool)
    mask[val_idx] = False
    return np.flatnonzero(mask), val_idx


def mode_class_metrics(confusion: np.ndarray, min_support: int = MIN_CLASS_SUPPORT):
    """Per-class (precision, recall, f1, support), None where support < min_support,
    and macro-F1 over the classes that are scored (None when none are)."""
    confusion = np.asarray(confusion, dtype=np.int64)
    per_class = []
    f1s = []
    for i in range(confusion.shape[0]):
        support = int(confusion[i].sum())
        if support < min_support:
            per_class.append((None, None, None, support))
            continue
        tp = int(confusion[i, i])
        predicted = int(confusion[:, i].sum())
        precision = tp / predicted if predicted else 0.0
        recall = tp / support
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        per_class.append((precision, recall, f1, support))
        f1s.append(f1)
    return per_class, (float(np.mean(f1s)) if f1s else None)


def format_mode_report(accuracy: float, confusion: np.ndarray) -> str:
    """Mode report: accuracy beside the majority-class baseline, per-class
    precision / recall / support (n/a below MIN_CLASS_SUPPORT), macro-F1 over
    the scored classes, and the 4x4 confusion matrix."""
    confusion = np.asarray(confusion, dtype=np.int64)
    total = int(confusion.sum())
    baseline = (int(confusion.sum(axis=1).max()) / total) if total else 0.0
    per_class, macro_f1 = mode_class_metrics(confusion)
    lines = [f"Mode accuracy (argmax mode_logits vs view_depth_mode_label): "
             f"{accuracy:.4f}  |  majority-class baseline: {baseline:.4f}  |  "
             f"macro-F1 (classes with support >= {MIN_CLASS_SUPPORT}): "
             f"{'n/a' if macro_f1 is None else f'{macro_f1:.4f}'}",
             "Per class (precision / recall / support):"]
    for name, (p, r, _f, n) in zip(MODE_CLASS_NAMES, per_class):
        if p is None:
            lines.append(f"{name:>8}  n/a (support {n} < {MIN_CLASS_SUPPORT})")
        else:
            lines.append(f"{name:>8}  {p:.4f} / {r:.4f} / {n}")
    lines.append("Confusion matrix (rows = ground truth, cols = prediction):")
    # Column width from the longest class name ("VIEW_DEPTH" is 10 chars) + 2,
    # so adjacent headers never run together.
    w = max(len(n) for n in MODE_CLASS_NAMES) + 2
    header = " " * w + "".join(f"{name:>{w}}" for name in MODE_CLASS_NAMES)
    lines.append(header)
    for i, name in enumerate(MODE_CLASS_NAMES):
        row = "".join(f"{int(v):>{w}d}" for v in confusion[i])
        lines.append(f"{name:>{w}}{row}")
    return "\n".join(lines)


def evaluate_mode(model: "Model1ResMLP", poses, mode_targets,
                  batch_size: int = 256, device: Optional["torch.device"] = None
                  ) -> Tuple[float, np.ndarray]:
    """
    (accuracy, 4x4 confusion) of argmax(mode_logits) against the mode labels.

    Pure evaluation: no loss, no targets fed to the model — the mode head is
    read out and scored against `view_depth_mode_label` only.
    """
    device = device or torch.device("cpu")
    model.eval()
    preds = []
    with torch.no_grad():
        for start in range(0, len(poses), batch_size):
            chunk = torch.as_tensor(poses[start:start + batch_size],
                                    dtype=torch.float32, device=device)
            mode_logits = model(chunk)[3]
            preds.append(mode_logits.argmax(dim=1).cpu().numpy())
    pred = np.concatenate(preds) if preds else np.zeros(0, dtype=np.int64)
    target = np.asarray(mode_targets, dtype=np.int64).reshape(-1)
    confusion = mode_confusion_matrix(pred, target)
    accuracy = float(np.trace(confusion)) / max(1, int(confusion.sum()))
    return accuracy, confusion


def _load_dataset_tensors(dataset_path: str):
    """
    Schema-verified dataset load as training tensors.

    Returns (poses, axes, offsets, costs, depth_t, mode_t) with `mode_t` from
    `view_depth_mode_label` — the exact targets the mode head is trained and
    scored against.
    """
    from dataset_preprocessor import read_dataset, compute_norm_stats, normalize_poses
    _, records = read_dataset(dataset_path)  # (header, records) contract
    stats = compute_norm_stats(records)
    # normalize_poses returns a SINGLE (N, 7) pose feature array
    # [p_hat, canonical quaternion]; it does NOT emit axis/offset/cost
    # supervision (see dataset_preprocessor.normalize_poses). Those
    # columns are read straight from the schema record array here.
    norm_poses = normalize_poses(records, stats)
    norm_axes = np.array(records["bestAxis"], dtype=np.int64)
    norm_offsets = np.array(records["bestT"], dtype=np.float32)
    norm_costs = np.array(records["costVector"], dtype=np.float32)
    poses = torch.from_numpy(norm_poses).float()
    axes = torch.from_numpy(norm_axes).long()
    offsets = torch.from_numpy(norm_offsets).float()
    costs = torch.from_numpy(norm_costs).float() if norm_costs is not None else torch.zeros(len(poses), 153)
    # View-aligned split-distance label, straight from the schema column.
    # Carried raw: rows the labeler could not score arrive as non-finite and
    # are masked out by the loss, never regressed against a default.
    depth_t = torch.tensor(records["viewDepthBestT"].tolist(),
                           dtype=torch.float32)
    # Split-mode target: 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE.
    mode_t = torch.from_numpy(view_depth_mode_label(records)).long()
    return poses, axes, offsets, costs, depth_t, mode_t


def evaluate_mode_on_dataset(model: "Model1ResMLP", dataset_path: str,
                             split_path: Optional[str] = None,
                             batch_size: int = 256) -> Tuple[float, np.ndarray, int]:
    """
    Held-out split-mode evaluation against `view_depth_mode_label`.

    Uses EXACTLY the validation rows `train()` held out: from `split_path`
    (the `split_indices.npz` saved beside the checkpoint) or, in-process, from
    `model.split_indices`. Without either it refuses, so it can never score
    training rows (mode-head-eval-split-unbalanced: the old "last 20 %"
    convention silently diverged from a stratified split). Returns (accuracy,
    4x4 confusion, held-out sample count).
    """
    if split_path is not None:
        with np.load(split_path) as z:
            val_idx = np.asarray(z["val"], dtype=np.int64)
    elif getattr(model, "split_indices", None) is not None:
        val_idx = np.asarray(model.split_indices[1], dtype=np.int64)
    else:
        raise ValueError("evaluate_mode_on_dataset needs the training split "
                         "(split_path=... or a model returned by train())")
    poses, _axes, _offsets, _costs, _depth_t, mode_t = _load_dataset_tensors(
        dataset_path)
    if val_idx.size and int(val_idx.max()) >= len(poses):
        raise ValueError("split indices do not match this dataset (index out of range)")
    heldout_poses = poses[val_idx].numpy()
    heldout_modes = mode_t[val_idx].numpy()
    if len(heldout_poses) == 0:
        raise ValueError("held-out split is empty; lower val_fraction")
    accuracy, confusion = evaluate_mode(model, heldout_poses, heldout_modes,
                                        batch_size=batch_size)
    return accuracy, confusion, len(heldout_poses)


# ---------------------------------------------------------------------------
# ONNX export contract
# ---------------------------------------------------------------------------

class _ExportWrapper(nn.Module):
    """
    ONNX-facing view of Model1ResMLP that pins the export output contract.

    `forward` returns the four contract outputs IN ORDER — (axis_logits,
    split_offset, view_depth_distance, mode_logits) — so `EXPORT_OUTPUT_NAMES`
    map positionally and the three historical outputs can never be renamed or
    reordered by a change to the model's own forward tuple. `axis_logits` stays
    3 wide; `mode_logits` is 4 wide (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE).
    """

    def __init__(self, model: Model1ResMLP):
        super().__init__()
        self.model = model

    def forward(self, pose: "torch.Tensor"):
        axis_logits, split_offset, view_depth_distance, mode_logits = \
            self.model(pose)
        return axis_logits, split_offset, view_depth_distance, mode_logits


POSE_FEATURES_7 = "p_hat_quat7"


def pose_norm_metadata(stats) -> dict:
    """ONNX metadata the runtime's Pose7 encoder reads (runtime-encoder-parity):
    the feature layout and the normalization center / radius, written with
    repr() so the C++ side parses back the exact doubles."""
    return {"nosp.pose_features": POSE_FEATURES_7,
            "nosp.pose_norm_center": ",".join(repr(float(c)) for c in stats.center),
            "nosp.pose_norm_radius": repr(float(stats.radius))}


#: Node-level metadata written by torch.onnx.export whose value is the Python
#: module path of the exporting process (``python train_model1.py`` vs
#: ``import train_model1`` give different values). Left in place they make
#: identical weights export to different bytes / SHA-256 values.
INVOCATION_NODE_METADATA_KEYS = ("namespace",)
INVOCATION_NODE_METADATA_PREFIXES = ("pkg.torch.",)


def _is_invocation_node_metadata(key: str) -> bool:
    return key in INVOCATION_NODE_METADATA_KEYS or key.startswith(INVOCATION_NODE_METADATA_PREFIXES)


def strip_invocation_node_metadata(onnx_path) -> int:
    """Remove invocation-dependent node metadata from an exported ONNX file.

    Only ``node.metadata_props`` entries matching INVOCATION_NODE_METADATA_KEYS
    or INVOCATION_NODE_METADATA_PREFIXES are dropped; graph, initializers,
    opset and model-level metadata_props (the runtime-read ``nosp.*`` keys) are
    untouched. The file is re-saved. Returns the number of entries removed.
    """
    import onnx

    path = Path(onnx_path)
    model = onnx.load(str(path))
    removed = 0
    for node in model.graph.node:
        kept = [entry for entry in node.metadata_props
                if not _is_invocation_node_metadata(entry.key)]
        removed += len(node.metadata_props) - len(kept)
        if len(kept) != len(node.metadata_props):
            del node.metadata_props[:]
            node.metadata_props.extend(kept)
    onnx.save(model, str(path))
    return removed


def export_model1_onnx(model: Model1ResMLP, onnx_path, provenance=None,
                       dynamic_batch: bool = True,
                       opset_version: int = ONNX_OPSET_VERSION) -> Path:
    """
    Export `model` under the 4-output contract `EXPORT_OUTPUT_NAMES`.

    Returns the written path. The graph's output-name set is exactly
    {axis_logits, split_offset, view_depth_distance, mode_logits}.

    `dynamic_batch` (default True, the historical behaviour): a dynamic batch
    axis. False exports a static batch of 1 (the shape the runtime feeds per
    split query).

    `provenance` (dataset-fingerprint-chain): mapping written into the ONNX
    metadata_props (see onnx_provenance.py); None leaves the dataset binding
    absent, i.e. UNBOUND -- runtimes and evaluators refuse unbound models. The
    build identity keys (feature contract version, build git commit) are always
    stamped.

    After export the graph must pass onnx.checker and the op whitelist
    (onnx_validation.ALLOWED_OPS); either failure raises.
    """
    import onnx
    from onnx_provenance import identity_props, stamp_onnx
    from onnx_validation import check_ops_supported

    path = Path(onnx_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wrapper = _ExportWrapper(model)
    wrapper.eval()
    dummy_input = torch.randn(1, 7)
    dynamic_axes = None
    if dynamic_batch:
        dynamic_axes = {EXPORT_INPUT_NAME: {0: "batch_size"}}
        dynamic_axes.update({name: {0: "batch_size"} for name in EXPORT_OUTPUT_NAMES})
    torch.onnx.export(
        wrapper,
        dummy_input,
        path,
        input_names=[EXPORT_INPUT_NAME],
        output_names=list(EXPORT_OUTPUT_NAMES),
        dynamic_axes=dynamic_axes,
        opset_version=opset_version,
    )
    strip_invocation_node_metadata(path)
    stamp_onnx(path, {**identity_props(), **(provenance or {})})

    onnx.checker.check_model(onnx.load(str(path)))
    check_ops_supported(path)
    return path


DEPLOYED_MODEL_DIR = Path(__file__).resolve().parents[3] / "assets" / "neural"


def _check_data_source(dataset_path: Optional[str], synthetic: bool,
                       out_pt: Optional[str], out_onnx: Optional[str]) -> None:
    """Refuse a missing or ambiguous data source before any training starts.

    There is no default dataset: a missing input is an error, never a
    synthetic stand-in (backlog `train-model1-silent-synthetic-default`).
    """
    if synthetic and dataset_path:
        raise ValueError("dataset_path and synthetic=True are exclusive: pick one data source")
    if not synthetic and not dataset_path:
        raise ValueError("no dataset: pass dataset_path (--dataset) or synthetic=True "
                         "(--synthetic) explicitly")
    if synthetic:
        for out in (out_pt, out_onnx):
            if out and Path(out).resolve().is_relative_to(DEPLOYED_MODEL_DIR):
                raise ValueError(f"a synthetic smoke model may not be written to the deployed "
                                 f"model directory {DEPLOYED_MODEL_DIR}: {out}")


def train(
    dataset_path: Optional[str] = None,
    synthetic: bool = False,
    epochs: int = 15,
    batch_size: int = 32,
    lr: float = 1e-3,
    warmup_epochs: int = 3,
    out_pt: Optional[str] = None,
    out_onnx: Optional[str] = None,
    seed: int = 42,
    cost_scale: str = "c_best",
    onnx_dynamic_batch: bool = True,
) -> Model1ResMLP:
    """
    Execute full training loop with HybridMultiTaskLoss.

    Trains all four heads, including the split-mode head against the
    `view_depth_mode_label` target (`mode_t`); after training the held-out
    (last 20%) split-mode accuracy and 4x4 confusion matrix are printed as the
    mode report. `seed` makes the whole run deterministic.

    `cost_scale` selects the stage-2 expected-cost scale (HybridMultiTaskLoss):
    "c_best" (default) trains on E[C]/C_best; "raw" reproduces the pre-2026-10
    raw-E[C] objective. Every validation epoch with alpha > 0 prints both the raw
    and the normalized cost, plus the share of predictions on a degenerate span.

    Raises ValueError unless exactly one of `dataset_path` / `synthetic` is
    given, and when a synthetic run targets `assets/neural/`.
    """
    _check_data_source(dataset_path, synthetic, out_pt, out_onnx)
    torch.manual_seed(int(seed))
    np.random.seed(int(seed) % (1 << 32))
    if synthetic:
        poses, axes, offsets, costs, depth_t = generate_synthetic_dataset(600)
        # Synthetic smoke data carries no records to derive a mode label from,
        # so a deterministic synthetic class draw stands in (0..3).
        mode_t = torch.randint(0, MODE_CLASSES, (len(poses),))
    else:
        poses, axes, offsets, costs, depth_t, mode_t = _load_dataset_tensors(
            dataset_path)

    # Seeded split stratified by the mode label (mode-head-eval-split-unbalanced):
    # the old "last 20 %" tail held zero class-Y rows. The same indices are
    # persisted beside the checkpoint and attached to the model, and the mode
    # evaluation refuses to run without them.
    train_np, val_np = stratified_split(mode_t.numpy(), 0.2, seed)
    tr = torch.from_numpy(train_np)
    va = torch.from_numpy(val_np)
    train_ds = TensorDataset(poses[tr], axes[tr], offsets[tr], costs[tr], depth_t[tr], mode_t[tr])
    val_ds = TensorDataset(poses[va], axes[va], offsets[va], costs[va], depth_t[va], mode_t[va])

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)

    model = Model1ResMLP(input_dim=7, hidden_width=64, depth=2)
    criterion = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=warmup_epochs,
                                    total_epochs=epochs, cost_scale=cost_scale)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_val_loss = float("inf")

    for epoch in range(1, epochs + 1):
        model.train()
        total_train_loss = 0.0

        for b_poses, b_axes, b_offsets, b_costs, b_depths, b_modes in train_loader:
            optimizer.zero_grad()
            axis_logits, offset_pred, depth_pred, mode_logits = model(b_poses)
            loss, _ = criterion(
                axis_logits, offset_pred, b_axes, b_offsets, b_costs,
                current_epoch=epoch, depth_pred=depth_pred, target_depth=b_depths,
                mode_logits=mode_logits, target_mode=b_modes,
            )
            loss.backward()
            optimizer.step()
            total_train_loss += loss.item() * len(b_poses)

        scheduler.step()

        # Validation pass
        model.eval()
        total_val_loss = 0.0
        correct_axes = 0
        correct_modes = 0
        total_samples = 0
        total_offset_mae = 0.0
        total_depth_mae = 0.0
        total_depth_n = 0
        total_cost_raw = 0.0
        total_cost_norm = 0.0
        degenerate_preds = 0

        with torch.no_grad():
            for b_poses, b_axes, b_offsets, b_costs, b_depths, b_modes in val_loader:
                axis_logits, offset_pred, depth_pred, mode_logits = model(b_poses)
                loss, val_metrics = criterion(
                    axis_logits, offset_pred, b_axes, b_offsets, b_costs,
                    current_epoch=epoch, depth_pred=depth_pred, target_depth=b_depths,
                    mode_logits=mode_logits, target_mode=b_modes,
                )
                total_val_loss += loss.item() * len(b_poses)
                total_cost_raw += val_metrics.get("loss_cost", 0.0) * len(b_poses)
                total_cost_norm += val_metrics.get("loss_cost_norm", 0.0) * len(b_poses)

                preds = torch.argmax(axis_logits, dim=-1)
                correct_axes += (preds == b_axes).sum().item()
                # Degenerate spans on the bunny grid (cost_vector_degeneracy_bunny.md):
                # Z with t < 0.22 and Y with t > 0.88 have no scoreable candidate.
                t_hat = offset_pred.reshape(-1)
                degenerate_preds += int((((preds == 2) & (t_hat < 0.22))
                                         | ((preds == 1) & (t_hat > 0.88))).sum().item())
                correct_modes += (torch.argmax(mode_logits, dim=-1) == b_modes).sum().item()
                total_offset_mae += torch.abs(offset_pred.squeeze(-1) - b_offsets).sum().item()
                # Depth MAE over labelled rows only: an unlabelled row must not
                # count towards either side of the average.
                labelled = torch.isfinite(b_depths)
                if bool(labelled.any()):
                    total_depth_mae += torch.abs(
                        depth_pred.squeeze(-1)[labelled] - b_depths[labelled]).sum().item()
                    total_depth_n += int(labelled.sum().item())
                total_samples += len(b_poses)

        avg_val_loss = total_val_loss / max(1, total_samples)
        acc = correct_axes / max(1, total_samples)
        mode_acc = correct_modes / max(1, total_samples)
        mae = total_offset_mae / max(1, total_samples)
        depth_mae = total_depth_mae / max(1, total_depth_n)

        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss

        line = (f"Epoch {epoch:02d}/{epochs:02d} | Val Loss: {avg_val_loss:.4f} | Axis Acc: {acc*100:.1f}% "
                f"| Mode Acc: {mode_acc*100:.1f}% | Offset MAE: {mae:.4f} | Depth MAE: {depth_mae:.4f}")
        alpha = criterion.get_alpha(epoch)
        if alpha > 0.0:
            n = max(1, total_samples)
            line += (f" | alpha {alpha:.3f} | E[C] raw {total_cost_raw / n:.1f} "
                     f"| E[C]/C_best {total_cost_norm / n:.5f} "
                     f"| degenerate-span preds {degenerate_preds / n * 100:.2f}%")
        print(line)

    # Held-out split-mode report (plan stage 3, item 1, head A): argmax over
    # mode_logits scored against the view_depth_mode_label targets on the val
    # split. On a --synthetic run the targets are the synthetic class draw.
    model.split_indices = (train_np, val_np)
    if len(val_ds) > 0:
        heldout_acc, heldout_conf = evaluate_mode(
            model, poses[va].numpy(), mode_t[va].numpy())
        print(format_mode_report(heldout_acc, heldout_conf))

    # Export checkpoints if requested
    if out_pt:
        pt_path = Path(out_pt)
        pt_path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), pt_path)
        print(f"Saved PyTorch weights to: {pt_path}")
        split_file = pt_path.with_name("split_indices.npz")
        np.savez(split_file, train=train_np, val=val_np, seed=np.int64(seed))
        print(f"Saved train/val split indices to: {split_file}")

    if out_onnx:
        # Contract export: exactly EXPORT_OUTPUT_NAMES, `axis_logits` 3 wide.
        from onnx_provenance import (KEY_CHECKPOINT, KEY_DATASET, KEY_MESH,
                                     KEY_SCENE_SOURCE, provenance_for_dataset)
        if synthetic:
            # Synthetic smoke training: stamped as such, never bound to data.
            provenance = {KEY_DATASET: "", KEY_MESH: "", KEY_CHECKPOINT: "",
                          KEY_SCENE_SOURCE: "synthetic"}
        else:
            provenance = provenance_for_dataset(dataset_path, out_pt if out_pt else None)
            # runtime-encoder-parity: the runtime's Pose7 encoder needs the exact
            # normalization the 7D [p_hat, quat] features were fitted with.
            from dataset_preprocessor import compute_norm_stats, read_dataset
            stats = compute_norm_stats(read_dataset(dataset_path)[1])
            provenance.update(pose_norm_metadata(stats))
        onnx_path = export_model1_onnx(model, out_onnx, provenance=provenance,
                                       dynamic_batch=onnx_dynamic_batch)
        print(f"Exported ONNX model to: {onnx_path}")

    return model


def _harden_console() -> None:
    """Harden sys.stdout and sys.stderr against cp1252 UnicodeEncodeError
    when PyTorch ONNX exporter prints non-encodable glyphs/emojis."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def main() -> None:
    _harden_console()
    parser = argparse.ArgumentParser(description="Model 1 Generalizer ResMLP Trainer")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset", type=str, default=None, help="Path to input .nospds dataset")
    source.add_argument("--synthetic", action="store_true",
                        help="Smoke mode: train on a generated synthetic dataset (never deployable)")
    parser.add_argument("--epochs", type=int, default=10, help="Number of training epochs")
    parser.add_argument("--batch-size", type=int, default=32, help="Mini-batch size")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate")
    parser.add_argument("--warmup-epochs", type=int, default=3, help="Curriculum warmup epochs")
    parser.add_argument("--out-pt", type=str, default=None, help="Output .pt checkpoint path")
    parser.add_argument("--out-onnx", type=str, default=None, help="Output .onnx artifact path")
    parser.add_argument("--seed", type=int, default=42, help="Seed for the whole run")
    parser.add_argument("--cost-scale", choices=("c_best", "raw"), default="c_best",
                        help="Stage-2 expected-cost scale (default c_best = E[C]/C_best)")
    parser.add_argument("--onnx-static-batch", action="store_true",
                        help="export the --out-onnx graph with a static batch of 1 "
                             "(default: dynamic batch axis)")

    args = parser.parse_args()
    train(
        dataset_path=args.dataset,
        synthetic=args.synthetic,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        warmup_epochs=args.warmup_epochs,
        out_pt=args.out_pt,
        out_onnx=args.out_onnx,
        seed=args.seed,
        cost_scale=args.cost_scale,
        onnx_dynamic_batch=not args.onnx_static_batch,
    )


if __name__ == "__main__":
    main()
