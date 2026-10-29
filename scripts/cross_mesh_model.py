#!/usr/bin/env python3
"""
Cross-Mesh Conditioning Model & Evaluator (scripts/cross_mesh_model.py)

Neural spatial partition predictor conditioned on:
  - 6D camera viewpoint tensor: [p_hat_x, p_hat_y, p_hat_z, u_x, u_y, u_z]
  - 8D geometric descriptor: [aspect_y, aspect_z, compactness, lambda_1, lambda_2, lambda_3, log_tri, density]

Predicts optimal spatial partition split parameters:
  - Split axis {X, Y, Z} (3-way classification logits)
  - Split offset t in [0.1, 0.9] (continuous parameter)

Supports Leave-One-Mesh-Out (LOMO) training and evaluation across arbitrary mesh suites.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

import numpy as np

# Ensure training modules and scripts are importable
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent if HERE.name == "scripts" else HERE.parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
if str(REPO_ROOT / "tools" / "training") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools" / "training"))

from geometry_descriptors import DESCRIPTOR_DIM, extract_mesh_descriptors
from nosp_schema import CANDIDATE_COUNT, load_nosp_dataset

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.utils.data import DataLoader, Dataset
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


VIEWPOINT_DIM = 6
INPUT_DIM = VIEWPOINT_DIM + DESCRIPTOR_DIM  # 6 + 8 = 14
AXIS_CLASSES = 3
OFFSET_MIN = 0.1
OFFSET_MAX = 0.9


def extract_viewpoint_tensor(records: np.ndarray) -> np.ndarray:
    """
    Extract normalized 6D viewpoint tensor [px_hat, py_hat, pz_hat, ux, uy, uz]
    from dataset records.
    """
    px = np.asarray(records["pose"]["posX"], dtype=np.float32)
    py = np.asarray(records["pose"]["posY"], dtype=np.float32)
    pz = np.asarray(records["pose"]["posZ"], dtype=np.float32)

    dist = np.sqrt(px * px + py * py + pz * pz)
    safe_dist = np.maximum(dist, 1e-6)

    ux = px / safe_dist
    uy = py / safe_dist
    uz = pz / safe_dist

    max_r = float(np.max(dist)) if len(dist) > 0 else 1.0
    safe_max_r = max(max_r, 1e-4)

    px_hat = px / safe_max_r
    py_hat = py / safe_max_r
    pz_hat = pz / safe_max_r

    return np.column_stack([px_hat, py_hat, pz_hat, ux, uy, uz]).astype(np.float32)


if TORCH_AVAILABLE:

    class ResBlock(nn.Module):
        def __init__(self, hidden_dim: int):
            super().__init__()
            self.fc1 = nn.Linear(hidden_dim, hidden_dim)
            self.fc2 = nn.Linear(hidden_dim, hidden_dim)
            self.norm = nn.LayerNorm(hidden_dim)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            residual = x
            h = F.relu(self.fc1(x))
            h = self.fc2(h)
            return self.norm(F.relu(residual + h))

    class CrossMeshPartitionMLP(nn.Module):
        """
        PyTorch ResMLP taking [viewpoint_tensor (6D), geometry_descriptor (8D)]
        to predict optimal partition split parameters.
        """
        def __init__(self, in_dim: int = INPUT_DIM, hidden_dim: int = 128, num_blocks: int = 3):
            super().__init__()
            self.stem = nn.Sequential(
                nn.Linear(in_dim, hidden_dim),
                nn.ReLU(),
                nn.LayerNorm(hidden_dim),
            )
            self.blocks = nn.ModuleList([ResBlock(hidden_dim) for _ in range(num_blocks)])
            self.axis_head = nn.Linear(hidden_dim, AXIS_CLASSES)
            self.offset_head = nn.Linear(hidden_dim, 1)

        def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
            """
            Returns:
                axis_logits: (B, 3) unnormalized logits for {X, Y, Z}
                offset: (B, 1) predicted split offset in [OFFSET_MIN, OFFSET_MAX]
            """
            h = self.stem(x)
            for block in self.blocks:
                h = block(h)

            axis_logits = self.axis_head(h)
            raw_offset = self.offset_head(h)
            offset = OFFSET_MIN + (OFFSET_MAX - OFFSET_MIN) * torch.sigmoid(raw_offset)
            return axis_logits, offset

    class MeshDataset(Dataset):
        def __init__(self, x: np.ndarray, best_axis: np.ndarray, best_t: np.ndarray,
                     best_cost: np.ndarray, sah_cost: np.ndarray, cost_vectors: np.ndarray,
                     viewpoint_ids: np.ndarray):
            self.x = torch.from_numpy(x).float()
            self.best_axis = torch.from_numpy(best_axis).long()
            self.best_t = torch.from_numpy(best_t).float().unsqueeze(-1)
            self.best_cost = best_cost
            self.sah_cost = sah_cost
            self.cost_vectors = cost_vectors
            self.viewpoint_ids = viewpoint_ids

        def __len__(self) -> int:
            return len(self.x)

        def __getitem__(self, idx: int):
            return {
                "x": self.x[idx],
                "axis": self.best_axis[idx],
                "t": self.best_t[idx],
                "index": idx,
            }


class MeshDataBundle(NamedTuple):
    mesh_name: str
    mesh_path: Path
    dataset_path: Path
    descriptors: np.ndarray        # (8,)
    features: np.ndarray           # (N, 14)
    best_axis: np.ndarray          # (N,)
    best_t: np.ndarray             # (N,)
    best_cost: np.ndarray          # (N,)
    sah_cost: np.ndarray           # (N,)
    cost_vectors: np.ndarray       # (N, 153)
    viewpoint_ids: np.ndarray      # (N,)


def prepare_mesh_data(mesh_name: str, mesh_path: Path, dataset_path: Path) -> MeshDataBundle:
    """Load mesh, extract 8D descriptors, read dataset records, and assemble 14D features."""
    descriptors = extract_mesh_descriptors(mesh_path)
    header, records = load_nosp_dataset(dataset_path)

    v_feats = extract_viewpoint_tensor(records)
    n_views = len(v_feats)

    # Tile 8D descriptors across all viewpoints: (N, 8)
    g_feats = np.tile(descriptors, (n_views, 1)).astype(np.float32)

    # Concatenate 6D viewpoint + 8D geometry = 14D input
    x = np.hstack([v_feats, g_feats]).astype(np.float32)

    best_axis = np.asarray(records["bestAxis"], dtype=np.int64)
    best_t = np.clip(np.asarray(records["bestT"], dtype=np.float32), OFFSET_MIN, OFFSET_MAX)
    best_cost = np.asarray(records["bestCost"], dtype=np.float32)
    sah_cost = np.asarray(records["sahCost"], dtype=np.float32)
    cost_vectors = np.asarray(records["costVector"], dtype=np.float32)
    viewpoint_ids = np.asarray(records["pose"]["viewpointId"], dtype=np.uint32)

    return MeshDataBundle(
        mesh_name=mesh_name,
        mesh_path=mesh_path,
        dataset_path=dataset_path,
        descriptors=descriptors,
        features=x,
        best_axis=best_axis,
        best_t=best_t,
        best_cost=best_cost,
        sah_cost=sah_cost,
        cost_vectors=cost_vectors,
        viewpoint_ids=viewpoint_ids,
    )


def train_model(
    train_bundles: Sequence[MeshDataBundle],
    epochs: int = 15,
    batch_size: int = 64,
    lr: float = 1e-3,
    seed: int = 1337,
) -> "CrossMeshPartitionMLP":
    """Train CrossMeshPartitionMLP on a union of mesh data bundles."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for model training.")

    torch.manual_seed(seed)
    np.random.seed(seed)
    random.seed(seed)

    x_all = np.vstack([b.features for b in train_bundles])
    axis_all = np.concatenate([b.best_axis for b in train_bundles])
    t_all = np.concatenate([b.best_t for b in train_bundles])
    best_cost_all = np.concatenate([b.best_cost for b in train_bundles])
    sah_cost_all = np.concatenate([b.sah_cost for b in train_bundles])
    cost_vecs_all = np.vstack([b.cost_vectors for b in train_bundles])
    vids_all = np.concatenate([b.viewpoint_ids for b in train_bundles])

    dataset = MeshDataset(x_all, axis_all, t_all, best_cost_all, sah_cost_all, cost_vecs_all, vids_all)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=True, drop_last=False)

    model = CrossMeshPartitionMLP(in_dim=INPUT_DIM)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)

    model.train()
    for epoch in range(epochs):
        total_loss = 0.0
        for batch in loader:
            optimizer.zero_grad()
            bx = batch["x"]
            b_axis = batch["axis"]
            b_t = batch["t"]

            pred_axis, pred_t = model(bx)
            loss_axis = F.cross_entropy(pred_axis, b_axis)
            loss_t = F.smooth_l1_loss(pred_t, b_t)
            loss = loss_axis + 2.0 * loss_t

            loss.backward()
            optimizer.step()
            total_loss += float(loss.item())

    return model


class LomoFoldMetrics(NamedTuple):
    held_out_mesh: str
    num_views: int
    eta_pooled: float
    mean_eta: float
    median_eta: float
    cost_ratio: float
    sah_ratio: float
    regression_pct: float
    mean_cost_reduction_pct: float
    # Views dropped because the looked-up candidate cost (or sah/opt cost) was not
    # finite. They are in none of the sums above; num_views counts SCORED views only.
    skipped_nonfinite: int = 0


def evaluate_lomo_fold(
    model: "CrossMeshPartitionMLP",
    held_out_bundle: MeshDataBundle,
) -> Tuple[LomoFoldMetrics, List[Dict[str, Union[int, float]]]]:
    """
    Evaluate trained model on the unseen held-out mesh bundle.
    Looks up exact candidate costs in costVector matching C++ HeadroomEvaluator.
    A view whose looked-up candidate cost, sahCost or bestCost is NaN/inf is skipped
    (not scored as 0, not clamped) and counted in ``skipped_nonfinite``.
    """
    model.eval()
    x_tensor = torch.from_numpy(held_out_bundle.features).float()
    with torch.no_grad():
        axis_logits, offsets = model(x_tensor)
        pred_axes = torch.argmax(axis_logits, dim=-1).cpu().numpy()
        pred_offsets = offsets.squeeze(-1).cpu().numpy()

    num_views = len(pred_axes)
    d_pred = 0.0
    d_opt = 0.0
    sum_sah = 0.0
    sum_opt = 0.0
    sum_pred = 0.0
    regression_count = 0
    etas: List[float] = []
    view_details = []
    skipped_nonfinite = 0

    for i in range(num_views):
        ax = int(np.clip(pred_axes[i], 0, 2))
        off = float(np.clip(pred_offsets[i], 0.0, 1.0))
        step = int(np.clip(round(off * 50.0), 0, 50))
        cand_idx = ax * 51 + step

        pred_cost = float(held_out_bundle.cost_vectors[i, cand_idx])
        sah = float(held_out_bundle.sah_cost[i])
        opt = float(held_out_bundle.best_cost[i])

        if not (math.isfinite(pred_cost) and math.isfinite(sah) and math.isfinite(opt)):
            skipped_nonfinite += 1
            view_details.append({
                "viewId": int(held_out_bundle.viewpoint_ids[i]),
                "pred_axis": ax, "pred_offset": off, "pred_cost": pred_cost,
                "opt_cost": opt, "sah_cost": sah, "eta": float("nan"), "skipped_nonfinite": 1,
            })
            continue

        headroom = sah - opt
        if headroom > 1e-6:
            eta = (sah - pred_cost) / headroom
        else:
            eta = 1.0 if (pred_cost <= sah + 1e-5) else 0.0

        if math.isfinite(eta):
            etas.append(eta)

        d_pred += (sah - pred_cost)
        d_opt += headroom
        sum_sah += sah
        sum_opt += opt
        sum_pred += pred_cost

        if pred_cost > sah * 1.001:
            regression_count += 1

        view_details.append({
            "viewId": int(held_out_bundle.viewpoint_ids[i]),
            "pred_axis": ax,
            "pred_offset": off,
            "pred_cost": pred_cost,
            "opt_cost": opt,
            "sah_cost": sah,
            "eta": eta,
            "skipped_nonfinite": 0,
        })

    scored_views = num_views - skipped_nonfinite
    if skipped_nonfinite:
        print(f"    WARNING: {skipped_nonfinite}/{num_views} views skipped: non-finite candidate/SAH/opt cost")
    eta_pooled = (d_pred / d_opt) if d_opt > 1e-9 else 0.0
    cost_ratio = (sum_pred / sum_opt) if sum_opt > 1e-9 else 1.0
    sah_ratio = (sum_pred / sum_sah) if sum_sah > 1e-9 else 1.0
    mean_eta = float(np.mean(etas)) if etas else 0.0
    median_eta = float(np.median(etas)) if etas else 0.0
    regression_pct = (regression_count / float(max(scored_views, 1))) * 100.0
    mean_cost_reduction_pct = ((sum_sah - sum_pred) / max(sum_sah, 1e-6)) * 100.0

    metrics = LomoFoldMetrics(
        held_out_mesh=held_out_bundle.mesh_name,
        num_views=scored_views,
        eta_pooled=eta_pooled,
        mean_eta=mean_eta,
        median_eta=median_eta,
        cost_ratio=cost_ratio,
        sah_ratio=sah_ratio,
        regression_pct=regression_pct,
        mean_cost_reduction_pct=mean_cost_reduction_pct,
        skipped_nonfinite=skipped_nonfinite,
    )

    return metrics, view_details


def run_leave_one_mesh_out(
    bundles: Sequence[MeshDataBundle],
    epochs: int = 15,
    seed: int = 1337,
    out_dir: "Path | None" = None,
    provenance: "List[Dict[str, object]] | None" = None,
) -> Tuple[List[LomoFoldMetrics], Dict[str, float]]:
    """
    Run full Leave-One-Mesh-Out (LOMO) cross validation across all mesh bundles.
    For each fold m: train on remaining meshes, evaluate on held-out mesh m.

    With ``out_dir``, each fold's trained model (state_dict, ``fold<k>_<mesh>.pt``)
    and its per-view predictions (``fold<k>_<mesh>_predictions.csv``: the predicted
    axis / offset, the grid candidate looked up in costVector, and the costs) are
    written there, and one entry per fold -- including the model's sha256 -- is
    appended to ``provenance`` (playground integrity: model-scored gates must be
    traceable to the model that was scored). Saving happens after training and
    does not change any number.
    """
    fold_metrics: List[LomoFoldMetrics] = []

    for idx, held_out in enumerate(bundles):
        train_set = [b for j, b in enumerate(bundles) if j != idx]
        print(f"  [LOMO Fold {idx+1}/{len(bundles)}] Held-out: {held_out.mesh_name} "
              f"(training on {len(train_set)} meshes, {sum(len(b.features) for b in train_set)} views)...")

        model = train_model(train_set, epochs=epochs, seed=seed + idx)
        metrics, details = evaluate_lomo_fold(model, held_out)
        fold_metrics.append(metrics)
        if out_dir is not None:
            import csv
            import hashlib
            out = Path(out_dir)
            out.mkdir(parents=True, exist_ok=True)
            stem = f"fold{idx}_{held_out.mesh_name}"
            model_path = out / f"{stem}.pt"
            torch.save(model.state_dict(), model_path)
            csv_path = out / f"{stem}_predictions.csv"
            with open(csv_path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(details[0].keys()) if details else ["viewId"])
                writer.writeheader()
                writer.writerows(details)

            def _sha(p: Path) -> str:
                return hashlib.sha256(p.read_bytes()).hexdigest()

            if provenance is not None:
                provenance.append({
                    "csv": str(csv_path), "onnx": "", "checkpoint": str(model_path), "mode": "root-grid-lookup",
                    "rows": len(details), "model_sha256": _sha(model_path),
                    "train_dataset_sha256": ",".join(sorted(b.mesh_name for b in train_set)),
                    "eval_dataset_sha256": held_out.mesh_name,
                    "note": "predicted (axis, t) snapped to the 51-step grid; cost looked up in the held-out "
                            "dataset's measured costVector (not a C++ rebuild of the exact plane)",
                })
        print(f"    -> etaPooled={metrics.eta_pooled:.4f}, meanEta={metrics.mean_eta:.4f}, "
              f"costRatio={metrics.cost_ratio:.4f}, regr={metrics.regression_pct:.1f}%")

    # Aggregate cross-mesh generalization metrics
    summary = {
        "mean_lomo_eta_pooled": float(np.mean([m.eta_pooled for m in fold_metrics])),
        "mean_lomo_mean_eta": float(np.mean([m.mean_eta for m in fold_metrics])),
        "mean_lomo_cost_ratio": float(np.mean([m.cost_ratio for m in fold_metrics])),
        "mean_lomo_sah_ratio": float(np.mean([m.sah_ratio for m in fold_metrics])),
        "mean_lomo_regression_pct": float(np.mean([m.regression_pct for m in fold_metrics])),
        "total_skipped_nonfinite": int(sum(m.skipped_nonfinite for m in fold_metrics)),
    }

    return fold_metrics, summary
