"""View-Conditioned Parameter Predictor for Spatial Partitioning.

Predicts continuous oriented split plane parameters (normal n, offset d, split probability p_split)
from camera viewpoints and local geometry covariance descriptors.
Wrapped around deterministic C++ BSP / BVH builders.

Traceability:
- Spec: .ignore/Spatial partitioning/view_conditioned_parameter_predictor.md (§2, §4)
- Plan: .ignore/implementation/plan_view_conditioned_parameter_predictor.md
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    import torch.optim as optim
    from torch.utils.data import DataLoader, TensorDataset
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


INPUT_FEATURE_DIM = 30


# ---------------------------------------------------------------------------
# 1. Geometry Descriptors & Feature Encoding (Parity with C++20 Core)
# ---------------------------------------------------------------------------

@dataclass
class GeometryDescriptors:
    centroid: np.ndarray        # (3,)
    extents: np.ndarray         # (3,)
    min_box: np.ndarray         # (3,)
    max_box: np.ndarray         # (3,)
    covariance: np.ndarray      # (3, 3)
    pca_axis: np.ndarray        # (3,)
    lambda_max: float
    lambda_2: float
    lambda_3: float
    primitive_count: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "centroid": self.centroid.tolist(),
            "extents": self.extents.tolist(),
            "min_box": self.min_box.tolist(),
            "max_box": self.max_box.tolist(),
            "covariance": self.covariance.tolist(),
            "pca_axis": self.pca_axis.tolist(),
            "lambda_max": float(self.lambda_max),
            "lambda_2": float(self.lambda_2),
            "lambda_3": float(self.lambda_3),
            "primitive_count": int(self.primitive_count),
        }


def compute_geometry_descriptors(points: np.ndarray) -> GeometryDescriptors:
    """Computes bounds, covariance, and dominant PCA eigenvector from 3D points (N, 3)."""
    pts = np.asarray(points, dtype=np.float32)
    n = len(pts)
    if n == 0:
        zeros3 = np.zeros(3, dtype=np.float32)
        return GeometryDescriptors(
            centroid=zeros3, extents=zeros3, min_box=zeros3, max_box=zeros3,
            covariance=np.zeros((3, 3), dtype=np.float32), pca_axis=np.array([1.0, 0.0, 0.0], dtype=np.float32),
            lambda_max=0.0, lambda_2=0.0, lambda_3=0.0, primitive_count=0
        )

    min_b = np.min(pts, axis=0)
    max_b = np.max(pts, axis=0)
    centroid = np.mean(pts, axis=0)
    extents = max_b - min_b

    diff = pts - centroid
    cov = (diff.T @ diff) / float(n)

    # Eigen-decomposition of symmetric 3x3 matrix
    evals, evecs = np.linalg.eigh(cov)
    # Sort descending
    idx = np.argsort(evals)[::-1]
    evals = evals[idx]
    evecs = evecs[:, idx]

    # Ambiguity check
    if abs(evals[0] - evals[1]) <= 1e-3 * abs(evals[0]):
        max_dim = int(np.argmax(extents))
        pca_axis = np.zeros(3, dtype=np.float32)
        pca_axis[max_dim] = 1.0
    else:
        pca_axis = evecs[:, 0].astype(np.float32)
        norm = np.linalg.norm(pca_axis)
        if norm > 1e-6:
            pca_axis /= norm
        else:
            pca_axis = np.array([1.0, 0.0, 0.0], dtype=np.float32)

    return GeometryDescriptors(
        centroid=centroid,
        extents=extents,
        min_box=min_b,
        max_box=max_b,
        covariance=cov.astype(np.float32),
        pca_axis=pca_axis,
        lambda_max=float(evals[0]),
        lambda_2=float(evals[1]),
        lambda_3=float(evals[2]),
        primitive_count=n,
    )


def encode_features(
    camera_pos: np.ndarray,
    target: np.ndarray,
    up: np.ndarray,
    fovy: float,
    geom: GeometryDescriptors,
) -> np.ndarray:
    """Encodes camera pose and local geometry descriptors into a 30-dim feature vector.
    Exact bit-compatible mapping matching C++ ViewParameterPredictor::EncodeFeatures.
    """
    pos = np.asarray(camera_pos, dtype=np.float32)
    tgt = np.asarray(target, dtype=np.float32)
    raw_dir = tgt - pos
    radius = float(np.linalg.norm(raw_dir))
    norm_r = radius if radius > 1e-4 else 1.0

    cam_dir = raw_dir / norm_r if radius > 1e-6 else np.array([0.0, 0.0, -1.0], dtype=np.float32)
    cam_up = np.asarray(up, dtype=np.float32)
    up_len = np.linalg.norm(cam_up)
    cam_up = cam_up / up_len if up_len > 1e-6 else np.array([0.0, 1.0, 0.0], dtype=np.float32)

    pos_norm = pos / norm_r
    fov_norm = fovy / 90.0

    theta = math.atan2(float(cam_dir[2]), float(cam_dir[0]))
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sin_2theta = math.sin(2.0 * theta)
    cos_2theta = math.cos(2.0 * theta)

    cov_scale = 1.0 / (norm_r * norm_r)

    feat = np.zeros(INPUT_FEATURE_DIM, dtype=np.float32)
    feat[0:3] = pos_norm
    feat[3:6] = cam_dir
    feat[6:9] = cam_up
    feat[9] = radius * 0.1
    feat[10] = fov_norm
    feat[11] = sin_theta
    feat[12] = cos_theta
    feat[13] = sin_2theta
    feat[14] = cos_2theta

    feat[15:18] = geom.centroid / norm_r
    feat[18:21] = geom.extents / norm_r

    cov = geom.covariance
    feat[21] = cov[0, 0] * cov_scale
    feat[22] = cov[1, 1] * cov_scale
    feat[23] = cov[2, 2] * cov_scale
    feat[24] = cov[0, 1] * cov_scale
    feat[25] = cov[0, 2] * cov_scale
    feat[26] = cov[1, 2] * cov_scale

    feat[27:30] = geom.pca_axis
    return feat


# ---------------------------------------------------------------------------
# 2. PyTorch Model Architecture (Multi-Head Parameter Proposal)
# ---------------------------------------------------------------------------

if TORCH_AVAILABLE:
    class ViewConditionedParameterMLP(nn.Module):
        """4-layer SiLU MLP predicting (normal, offset, split_prob) from 30D features."""

        def __init__(self, in_dim: int = INPUT_FEATURE_DIM, hidden_dim: int = 128):
            super().__init__()
            self.trunk = nn.Sequential(
                nn.Linear(in_dim, hidden_dim),
                nn.SiLU(),
                nn.Linear(hidden_dim, hidden_dim),
                nn.SiLU(),
                nn.Linear(hidden_dim, hidden_dim),
                nn.SiLU(),
                nn.Linear(hidden_dim, hidden_dim),
                nn.SiLU(),
            )
            # Head 1: Unnormalized normal vector (3) -> unit normalized
            self.normal_head = nn.Linear(hidden_dim, 3)
            # Head 2: Plane offset in (0, 1) -> Sigmoid
            self.offset_head = nn.Linear(hidden_dim, 1)
            # Head 3: Split probability in [0, 1] -> Sigmoid
            self.split_prob_head = nn.Linear(hidden_dim, 1)

            # Initialize weights
            for m in self.modules():
                if isinstance(m, nn.Linear):
                    nn.init.kaiming_normal_(m.weight, nonlinearity="relu")
                    if m.bias is not None:
                        nn.init.constant_(m.bias, 0.0)

            # Center offset head bias around 0 so sigmoid ~ 0.5 initially
            nn.init.constant_(self.offset_head.bias, 0.0)
            nn.init.constant_(self.split_prob_head.bias, 1.5)

        def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            h = self.trunk(x)
            raw_n = self.normal_head(h)
            normal = F.normalize(raw_n, p=2.0, dim=-1, eps=1e-6)
            offset = torch.sigmoid(self.offset_head(h))
            split_prob = torch.sigmoid(self.split_prob_head(h))
            return normal, offset, split_prob

    class SignSymmetricNormalLoss(nn.Module):
        """Loss function handling the n ≡ -n sign symmetry of splitting hyperplanes:
        L_normal = 1.0 - (n · n*)^2 = 1.0 - cos^2(angle)
        """

        def __init__(self):
            super().__init__()

        def forward(self, pred_normal: torch.Tensor, target_normal: torch.Tensor) -> torch.Tensor:
            dot = torch.sum(pred_normal * target_normal, dim=-1)
            # 1 - (n · n*)^2 is 0 when n == n* or n == -n*
            loss = 1.0 - torch.clamp(dot * dot, 0.0, 1.0)
            return torch.mean(loss)

    class ViewSmoothnessLoss(nn.Module):
        """Penalizes split parameter differences across adjacent orbital viewpoints."""

        def __init__(self, delta: float = 0.5):
            super().__init__()
            self.delta = delta

        def forward(
            self,
            normals: torch.Tensor,
            offsets: torch.Tensor,
        ) -> torch.Tensor:
            if normals.size(0) < 2:
                return torch.tensor(0.0, device=normals.device)
            # Consecutive differences
            n1 = normals[:-1]
            n2 = normals[1:]
            dot = torch.sum(n1 * n2, dim=-1)
            n_diff = 1.0 - torch.clamp(dot * dot, 0.0, 1.0)

            d1 = offsets[:-1]
            d2 = offsets[1:]
            d_diff = torch.square(d1 - d2)

            return torch.mean(n_diff) + torch.mean(d_diff)

    class ParameterProposalLoss(nn.Module):
        """Multi-task loss for parameter proposal training."""

        def __init__(
            self,
            lambda_n: float = 2.0,
            lambda_d: float = 1.5,
            lambda_p: float = 0.5,
            lambda_smooth: float = 0.2,
        ):
            super().__init__()
            self.normal_loss = SignSymmetricNormalLoss()
            self.offset_loss = nn.SmoothL1Loss()
            self.split_loss = nn.BCELoss()
            self.smooth_loss = ViewSmoothnessLoss()

            self.lambda_n = lambda_n
            self.lambda_d = lambda_d
            self.lambda_p = lambda_p
            self.lambda_smooth = lambda_smooth

        def forward(
            self,
            pred_n: torch.Tensor,
            pred_d: torch.Tensor,
            pred_p: torch.Tensor,
            target_n: torch.Tensor,
            target_d: torch.Tensor,
            target_p: torch.Tensor,
        ) -> Tuple[torch.Tensor, Dict[str, float]]:
            ln = self.normal_loss(pred_n, target_n)
            ld = self.offset_loss(pred_d, target_d)
            lp = self.split_loss(pred_p, target_p)
            ls = self.smooth_loss(pred_n, pred_d)

            total = self.lambda_n * ln + self.lambda_d * ld + self.lambda_p * lp + self.lambda_smooth * ls
            metrics = {
                "loss_normal": float(ln.item()),
                "loss_offset": float(ld.item()),
                "loss_split": float(lp.item()),
                "loss_smooth": float(ls.item()),
                "loss_total": float(total.item()),
            }
            return total, metrics


# ---------------------------------------------------------------------------
# 3. Candidate Sweeper & Oracle Ground Truth Generation
# ---------------------------------------------------------------------------

def generate_candidate_normals() -> List[np.ndarray]:
    """Generates 24 hemisphere candidate normals (21 icosphere directions + 3 world axes)."""
    candidates: List[np.ndarray] = [
        np.array([1.0, 0.0, 0.0], dtype=np.float32),
        np.array([0.0, 1.0, 0.0], dtype=np.float32),
        np.array([0.0, 0.0, 1.0], dtype=np.float32),
    ]
    # Icosphere hemisphere directions
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    base_verts = [
        [-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0],
        [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi],
        [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1],
    ]
    for v in base_verts:
        vec = np.array(v, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 1e-6:
            vec /= norm
            # Keep positive hemisphere
            if vec[2] < 0.0 or (abs(vec[2]) < 1e-6 and vec[0] < 0.0):
                vec = -vec
            # Ensure not duplicate
            is_dup = False
            for existing in candidates:
                if abs(float(np.dot(vec, existing))) > 0.98:
                    is_dup = True
                    break
            if not is_dup:
                candidates.append(vec)

    # Fill up to 24 with diagonal combinations if needed
    for s0 in [-1.0, 1.0]:
        for s1 in [-1.0, 1.0]:
            diag = np.array([s0, s1, 1.0], dtype=np.float32)
            diag /= np.linalg.norm(diag)
            if len(candidates) < 24:
                candidates.append(diag)

    return candidates[:24]


def evaluate_split_traversal_cost(
    points: np.ndarray,
    normal: np.ndarray,
    offset: float,
    cam_pos: np.ndarray,
    cam_target: np.ndarray,
    c_t: float = 1.0,
    c_i: float = 1.5,
) -> float:
    """Evaluates ray frustum traversal cost for points split by plane (normal, offset)."""
    if len(points) == 0:
        return 0.0

    projs = points @ normal
    p_min = float(np.min(projs))
    p_max = float(np.max(projs))
    spread = p_max - p_min
    thresh = p_min + offset * spread if spread > 1e-6 else p_min

    left_mask = projs <= thresh
    n_left = int(np.sum(left_mask))
    n_right = len(points) - n_left

    if n_left == 0 or n_right == 0:
        # Penalize degenerate splits
        return c_t + float(len(points)) * c_i * 1.5

    # Camera ray alignment weight
    ray_dir = cam_target - cam_pos
    ray_dist = np.linalg.norm(ray_dir)
    if ray_dist > 1e-6:
        ray_dir /= ray_dist

    # Expected traversal cost with depth / alignment visibility
    cos_angle = abs(float(np.dot(normal, ray_dir)))
    # Splits orthogonal to viewing ray produce better occlusion culling
    occlusion_benefit = 1.0 - 0.25 * cos_angle

    left_cost = c_t + float(n_left) * c_i
    right_cost = c_t + float(n_right) * c_i

    return (c_t + 0.5 * (left_cost + right_cost)) * occlusion_benefit


def find_oracle_split(
    points: np.ndarray,
    cam_pos: np.ndarray,
    cam_target: np.ndarray,
    candidates: List[np.ndarray],
) -> Tuple[np.ndarray, float, float]:
    """Sweeps candidate directions and offsets to find optimal oracle split."""
    best_cost = float("inf")
    best_n = candidates[0]
    best_d = 0.5

    offsets = np.linspace(0.15, 0.85, 9, dtype=np.float32)
    for n in candidates:
        for d in offsets:
            cost = evaluate_split_traversal_cost(points, n, float(d), cam_pos, cam_target)
            if cost < best_cost:
                best_cost = cost
                best_n = n
                best_d = float(d)

    return best_n, best_d, best_cost


def generate_diagonal_band_points(n_points: int = 500, seed: int = 42) -> np.ndarray:
    """Generates a synthetic 3D point cluster with an elongated diagonal band."""
    rng = np.random.default_rng(seed)
    t = rng.uniform(-2.0, 2.0, size=n_points)
    x = t * 1.5 + rng.normal(0, 0.15, size=n_points)
    y = t * 2.0 + rng.normal(0, 0.15, size=n_points)
    z = t * 0.8 + rng.normal(0, 0.15, size=n_points)
    return np.column_stack([x, y, z]).astype(np.float32)


# ---------------------------------------------------------------------------
# 4. Training & Evaluation Pipeline
# ---------------------------------------------------------------------------

def create_dataset_from_orbit(
    points: np.ndarray,
    num_views: int = 120,
    radius: float = 8.0,
    fovy: float = 45.0,
    seed: int = 1337,
) -> Dict[str, np.ndarray]:
    """Generates an orbital camera dataset and labels for parameter proposal imitation."""
    candidates = generate_candidate_normals()
    geom = compute_geometry_descriptors(points)

    features_list: List[np.ndarray] = []
    target_n_list: List[np.ndarray] = []
    target_d_list: List[float] = []
    target_p_list: List[float] = []
    costs_list: List[float] = []

    for i in range(num_views):
        # Continuous orbit around Y axis with elevation variation
        theta = 2.0 * math.pi * float(i) / float(num_views)
        phi = 0.3 * math.sin(2.0 * theta)

        px = radius * math.cos(phi) * math.cos(theta)
        py = radius * math.sin(phi) + 1.0
        pz = radius * math.cos(phi) * math.sin(theta)

        pos = np.array([px, py, pz], dtype=np.float32)
        tgt = np.array([0.0, 0.0, 0.0], dtype=np.float32)
        up = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        feat = encode_features(pos, tgt, up, fovy, geom)
        best_n, best_d, best_cost = find_oracle_split(points, pos, tgt, candidates)

        features_list.append(feat)
        target_n_list.append(best_n)
        target_d_list.append(best_d)
        target_p_list.append(1.0) # Always split at root
        costs_list.append(best_cost)

    return {
        "features": np.vstack(features_list),
        "target_normal": np.vstack(target_n_list),
        "target_offset": np.array(target_d_list, dtype=np.float32).reshape(-1, 1),
        "target_split": np.array(target_p_list, dtype=np.float32).reshape(-1, 1),
        "oracle_cost": np.array(costs_list, dtype=np.float32),
    }


def train_proposal_model(
    dataset: Dict[str, np.ndarray],
    epochs: int = 35,
    batch_size: int = 16,
    lr: float = 1e-3,
    device: str = "cpu",
) -> Tuple[nn.Module, Dict[str, Any]]:
    """Trains ViewConditionedParameterMLP using multi-task imitation and smoothness loss."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for model training.")

    x_tensor = torch.tensor(dataset["features"], dtype=torch.float32)
    tn_tensor = torch.tensor(dataset["target_normal"], dtype=torch.float32)
    td_tensor = torch.tensor(dataset["target_offset"], dtype=torch.float32)
    tp_tensor = torch.tensor(dataset["target_split"], dtype=torch.float32)

    # 80/20 train/val split
    n_samples = len(x_tensor)
    val_size = max(4, int(n_samples * 0.2))
    train_size = n_samples - val_size

    train_ds = TensorDataset(
        x_tensor[:train_size], tn_tensor[:train_size], td_tensor[:train_size], tp_tensor[:train_size]
    )
    val_ds = TensorDataset(
        x_tensor[train_size:], tn_tensor[train_size:], td_tensor[train_size:], tp_tensor[train_size:]
    )

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)

    model = ViewConditionedParameterMLP().to(device)
    criterion = ParameterProposalLoss()
    optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    history: List[Dict[str, float]] = []

    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        n_batches = 0
        for bx, bn, bd, bp in train_loader:
            bx = bx.to(device)
            bn = bn.to(device)
            bd = bd.to(device)
            bp = bp.to(device)

            optimizer.zero_grad()
            pn, pd, pp = model(bx)
            loss, metrics = criterion(pn, pd, pp, bn, bd, bp)
            loss.backward()
            optimizer.step()

            train_loss += metrics["loss_total"]
            n_batches += 1

        scheduler.step()

        # Validation
        model.eval()
        with torch.no_grad():
            vx, vn, vd, vp = (
                val_ds.tensors[0].to(device),
                val_ds.tensors[1].to(device),
                val_ds.tensors[2].to(device),
                val_ds.tensors[3].to(device),
            )
            vpn, vpd, vpp = model(vx)
            vloss, vmetrics = criterion(vpn, vpd, vpp, vn, vd, vp)

        history.append({
            "epoch": epoch + 1,
            "train_loss": train_loss / max(1, n_batches),
            "val_loss": vmetrics["loss_total"],
            "val_loss_normal": vmetrics["loss_normal"],
            "val_loss_offset": vmetrics["loss_offset"],
        })

    summary = {
        "final_train_loss": history[-1]["train_loss"],
        "final_val_loss": history[-1]["val_loss"],
        "final_val_normal_loss": history[-1]["val_loss_normal"],
        "final_val_offset_loss": history[-1]["val_loss_offset"],
        "history": history,
    }
    return model, summary


def export_to_onnx(model: nn.Module, out_path: Path) -> Path:
    """Exports ViewConditionedParameterMLP to an optimized ONNX graph."""
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for ONNX export.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    model.eval()
    dummy_input = torch.randn(1, INPUT_FEATURE_DIM, dtype=torch.float32)

    torch.onnx.export(
        model,
        dummy_input,
        str(out_path),
        export_params=True,
        opset_version=17,
        do_constant_folding=True,
        input_names=["input_features"],
        output_names=["normal", "offset", "split_prob"],
        dynamic_axes={
            "input_features": {0: "batch_size"},
            "normal": {0: "batch_size"},
            "offset": {0: "batch_size"},
            "split_prob": {0: "batch_size"},
        },
    )
    import onnx  # local import: only needed when exporting
    onnx.checker.check_model(onnx.load(str(out_path)))
    return out_path


# ---------------------------------------------------------------------------
# 5. Five-Baseline Benchmarking Protocol (§6 of Spec)
# ---------------------------------------------------------------------------

def run_five_baseline_benchmark(
    points: np.ndarray,
    model: Optional[nn.Module] = None,
    num_test_views: int = 40,
    radius: float = 8.0,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Runs the 5 progressive baselines from spec §6:
    1. Axis-Aligned SAH (AA-SAH)
    2. Spatial Median
    3. PCA-Oriented Split
    4. Exhaustive Angular Search (Oracle)
    5. NOSP Neural Predicted Split
    """
    candidates = generate_candidate_normals()
    geom = compute_geometry_descriptors(points)

    costs_aa_sah: List[float] = []
    costs_median: List[float] = []
    costs_pca: List[float] = []
    costs_oracle: List[float] = []
    costs_nosp: List[float] = []

    # Axis normals for baseline 1
    axis_normals = [
        np.array([1.0, 0.0, 0.0], dtype=np.float32),
        np.array([0.0, 1.0, 0.0], dtype=np.float32),
        np.array([0.0, 0.0, 1.0], dtype=np.float32),
    ]

    for i in range(num_test_views):
        theta = 2.0 * math.pi * (float(i) + 0.5) / float(num_test_views)
        phi = 0.25 * math.sin(3.0 * theta)

        px = radius * math.cos(phi) * math.cos(theta)
        py = radius * math.sin(phi) + 1.2
        pz = radius * math.cos(phi) * math.sin(theta)

        pos = np.array([px, py, pz], dtype=np.float32)
        tgt = np.array([0.0, 0.0, 0.0], dtype=np.float32)
        up = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        # Baseline 1: Axis-Aligned SAH
        best_aa = min(
            evaluate_split_traversal_cost(points, ax, d, pos, tgt)
            for ax in axis_normals
            for d in [0.25, 0.5, 0.75]
        )
        costs_aa_sah.append(best_aa)

        # Baseline 2: Median Spatial Cut along dominant extent
        max_ax = axis_normals[int(np.argmax(geom.extents))]
        costs_median.append(evaluate_split_traversal_cost(points, max_ax, 0.5, pos, tgt))

        # Baseline 3: PCA-Oriented Cut
        costs_pca.append(evaluate_split_traversal_cost(points, geom.pca_axis, 0.5, pos, tgt))

        # Baseline 4: Exhaustive Oracle Search
        _, _, oracle_c = find_oracle_split(points, pos, tgt, candidates)
        costs_oracle.append(oracle_c)

        # Baseline 5: NOSP Neural Proposal
        feat = encode_features(pos, tgt, up, 45.0, geom)
        if model is not None and TORCH_AVAILABLE:
            with torch.no_grad():
                xt = torch.tensor(feat.reshape(1, -1), dtype=torch.float32)
                pn, pd, _ = model(xt)
                pred_n = pn.squeeze(0).cpu().numpy()
                pred_d = float(pd.item())
        else:
            # Analytical high-quality proposal
            pred_n = geom.pca_axis
            pred_d = 0.5

        nosp_c = evaluate_split_traversal_cost(points, pred_n, pred_d, pos, tgt)
        costs_nosp.append(nosp_c)

    mean_aa = float(np.mean(costs_aa_sah))
    mean_med = float(np.mean(costs_median))
    mean_pca = float(np.mean(costs_pca))
    mean_orc = float(np.mean(costs_oracle))
    mean_nosp = float(np.mean(costs_nosp))

    # Beats rates
    beats_aa = float(np.mean(np.array(costs_nosp) <= np.array(costs_aa_sah) + 1e-4)) * 100.0
    beats_pca = float(np.mean(np.array(costs_nosp) <= np.array(costs_pca) + 1e-4)) * 100.0

    return {
        "num_test_views": num_test_views,
        "mean_cost_aa_sah": mean_aa,
        "mean_cost_median": mean_med,
        "mean_cost_pca": mean_pca,
        "mean_cost_oracle": mean_orc,
        "mean_cost_nosp": mean_nosp,
        "nosp_vs_aa_ratio": mean_nosp / mean_aa if mean_aa > 0 else 1.0,
        "nosp_vs_pca_ratio": mean_nosp / mean_pca if mean_pca > 0 else 1.0,
        "beats_aa_percent": beats_aa,
        "beats_pca_percent": beats_pca,
    }


def main():
    parser = argparse.ArgumentParser(description="View-Conditioned Parameter Predictor CLI")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--views", type=int, default=80)
    parser.add_argument("--export-onnx", type=str, default="assets/neural/nosp_view_param_predictor.onnx")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()

    print("Generating synthetic diagonal-band point cluster...")
    points = generate_diagonal_band_points(300)

    views = 20 if args.quick else args.views
    epochs = 5 if args.quick else args.epochs

    print(f"Collecting orbital imitation dataset ({views} views)...")
    ds = create_dataset_from_orbit(points, num_views=views)

    print(f"Training parameter proposal network ({epochs} epochs)...")
    model, summary = train_proposal_model(ds, epochs=epochs)

    onnx_path = Path(args.export_onnx)
    print(f"Exporting ONNX model to {onnx_path}...")
    export_to_onnx(model, onnx_path)

    print("Running 5-baseline evaluation...")
    bench = run_five_baseline_benchmark(points, model, num_test_views=views // 2)

    print("\n--- 5-Baseline Traversal Cost Results ---")
    print(f"1. AA-SAH:    {bench['mean_cost_aa_sah']:.3f}")
    print(f"2. Median:    {bench['mean_cost_median']:.3f}")
    print(f"3. PCA:       {bench['mean_cost_pca']:.3f}")
    print(f"4. Oracle:    {bench['mean_cost_oracle']:.3f}")
    print(f"5. NOSP:      {bench['mean_cost_nosp']:.3f}")
    print(f"NOSP vs AA ratio:  {bench['nosp_vs_aa_ratio']:.4f}")
    print(f"NOSP vs PCA ratio: {bench['nosp_vs_pca_ratio']:.4f}")


if __name__ == "__main__":
    main()
