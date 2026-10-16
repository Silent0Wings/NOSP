"""
Model 3 -- depth-and-plane predictor (backlog `depth-and-plane-predictor`,
frozen contract `.ignore/implementation/depthplane_frozen_contract.md`).

One network predicts, per camera pose, the split-depth budget D in {0..3} and the
(axis, t) of every forced node of a depth-3 tree (7 preorder slots of the
`.nospdp` labels). This module holds everything train / export / predict share:

  * `pose_features`: the 7-D [p_hat, quat] pose, normalized EXACTLY as Model 1
    (dataset_preprocessor.normalize_poses on an adapter record array), never a
    second normalizer;
  * `Model3`: MLP trunk + four heads with the contract's tensor semantics
    (depth_logits [B,4], node_axis_logits [B,7,3], node_offset [B,7] =
    0.1 + 0.8 * sigmoid(raw), node_present [B,7] = slot < 2^argmax(depth) - 1);
  * `model3_loss`: the depth head's expected relative cost
    sum_D softmax(depth_logits)_D * C(D) / C_SAH (+ lambda * planes(D)), with
    non-finite C(D) masked and the softmax renormalized over the finite budgets;
    per-node axis cross-entropy + SmoothL1 on t, on the label-present slots only;
  * `tree_rows`: decoded predictions as CSV v1 tree rows for `nosp_pred_eval
    --hier` (family 0, params {axis, t, 0, 0}). The .nospdp slot order (child
    2i+1 = LOWER side along the axis) differs from the tree-mode heap order (child
    2i+1 = the h >= 0 side, which for an axis plane is the UPPER side), so slots
    are remapped with HEAP_FROM_NOSPDP (tested end to end against the stored
    costByBudget through nosp_pred_eval).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

from dataset_preprocessor import NormalizationStats, compute_norm_stats, make_splits, normalize_poses
from nosp_depthplane_schema import BUDGET_COUNT, MAX_NODES, PLANES_BY_BUDGET
from nosp_schema import CAMERA_POSE_DTYPE

OFFSET_LO, OFFSET_HI = 0.1, 0.8  # node_offset = 0.1 + 0.8 * sigmoid(raw)  -> [0.1, 0.9]
INPUT_NAME = "camera_pose"
OUTPUT_NAMES = ("depth_logits", "node_axis_logits", "node_offset", "node_present")
# heap slot h (tree mode: child 2i+1 = h >= 0 = upper side) -> .nospdp slot (child 2i+1 = lower side).
HEAP_FROM_NOSPDP = (0, 2, 1, 6, 5, 4, 3)
CSV_VERSION = "nosp_predictions v1"


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def as_pose_records(records: np.ndarray) -> np.ndarray:
    """`.nospdp` records (flat pose fields) -> records with a `pose` field, so the
    shared splits and Model 1's normalizer read them unchanged."""
    out = np.zeros(len(records), dtype=[("pose", CAMERA_POSE_DTYPE)])
    for name in CAMERA_POSE_DTYPE.names:
        out["pose"][name] = records[name]
    return out


def pose_features(records: np.ndarray, stats: NormalizationStats) -> np.ndarray:
    return normalize_poses(as_pose_records(records), stats).astype(np.float32)


def splits_for(records: np.ndarray, strategy: str):
    pr = as_pose_records(records)
    return make_splits(pr, strategy)


def label_targets(records: np.ndarray) -> Dict[str, np.ndarray]:
    """Supervision arrays from the labels (all float32 / int64, shape-stable)."""
    nodes = records["nodes"]
    present = nodes["present"].astype(bool) & (nodes["axis"] >= 0)
    sah = records["sahCost"].astype(np.float64)
    rel = records["costByBudget"].astype(np.float64) / np.maximum(sah, 1e-12)[:, None]
    return {
        "present": present,
        "axis": np.where(present, nodes["axis"], 0).astype(np.int64),
        "t": np.clip(nodes["t"].astype(np.float32), OFFSET_LO, OFFSET_LO + OFFSET_HI),
        "rel_cost": rel.astype(np.float32),  # (N, 4), +inf where unmeasured
        "node_costs": nodes["costVector"].astype(np.float32),  # (N, 7, 153), +inf = degenerate
        "sah": sah.astype(np.float32),
    }


def _torch():
    import torch  # lazy: importing this module must stay cheap
    return torch


def build_model(hidden: int = 128, depth: int = 3):
    torch = _torch()
    nn = torch.nn

    class Model3(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            layers: List[nn.Module] = []
            width = 7
            for _ in range(depth):
                layers += [nn.Linear(width, hidden), nn.ReLU()]
                width = hidden
            self.trunk = nn.Sequential(*layers)
            self.depth_head = nn.Linear(hidden, BUDGET_COUNT)
            self.axis_head = nn.Linear(hidden, MAX_NODES * 3)
            self.offset_head = nn.Linear(hidden, MAX_NODES)
            self.register_buffer("planes", torch.tensor(PLANES_BY_BUDGET, dtype=torch.float32))
            self.register_buffer("slots", torch.arange(MAX_NODES, dtype=torch.float32))

        def forward(self, pose):
            h = self.trunk(pose)
            depth_logits = self.depth_head(h)
            axis_logits = self.axis_head(h).view(-1, MAX_NODES, 3)
            offset = OFFSET_LO + OFFSET_HI * torch.sigmoid(self.offset_head(h))
            d = torch.argmax(depth_logits, dim=1)
            planes = self.planes[d].unsqueeze(1)  # (B, 1): 2^D - 1
            present = (self.slots.unsqueeze(0) < planes).to(torch.float32)
            return depth_logits, axis_logits, offset, present

    return Model3()


def node_expected_cost(axis_logits, offset, node_costs, sah):
    """Per-node cost-aware term (`model3-losses`): for each node, the expected
    cost sum_a p_a * C_a(t) / C_SAH, where p = softmax(axis logits), C_a(t) is the
    node's stored cost vector for axis a (51 offsets t_j = j / 50 over the node's
    own AABB, the labeler's grid) linearly interpolated at the predicted offset t.
    Non-finite rule (`cost-vector-degenerate-candidates-policy` -> renormalize-masked):
    an axis whose two interpolation neighbours are not both finite is masked and p
    is renormalized over the remaining axes; a node with no usable axis contributes
    0 and is excluded from the mean. Returns (mean over usable nodes, usable count).

    axis_logits (B,7,3), offset (B,7), node_costs (B,7,153) with +inf, sah (B,)."""
    torch = _torch()
    per = node_costs.shape[-1] // 3
    costs = node_costs.view(node_costs.shape[0], node_costs.shape[1], 3, per)
    pos = offset * (per - 1)
    lo = torch.clamp(torch.floor(pos), 0, per - 2).long()
    frac = (pos - lo.to(pos.dtype)).unsqueeze(-1)  # (B,7,1)
    idx = lo.unsqueeze(-1).unsqueeze(-1).expand(-1, -1, 3, 1)
    c0 = torch.gather(costs, 3, idx).squeeze(-1)       # (B,7,3)
    c1 = torch.gather(costs, 3, idx + 1).squeeze(-1)
    usable = torch.isfinite(c0) & torch.isfinite(c1)
    c = torch.where(usable, c0 * (1 - frac) + c1 * frac, torch.zeros_like(c0))
    logits = axis_logits.masked_fill(~usable, float("-inf"))
    any_usable = usable.any(dim=-1)                    # (B,7)
    p = torch.softmax(torch.where(any_usable.unsqueeze(-1), logits, torch.zeros_like(logits)), dim=-1)
    rel = (p * c).sum(dim=-1) / torch.clamp(sah, min=1e-12).unsqueeze(-1)
    n = int(any_usable.sum())
    if n == 0:
        return axis_logits.sum() * 0.0, 0
    return rel[any_usable].mean(), n


def model3_loss(outputs, targets: Dict, lam: float = 0.0, offset_weight: float = 10.0,
                node_cost_weight: float = 1.0):
    """Depth expected relative cost (masked, renormalized) + per-node axis CE + SmoothL1(t)
    + node_cost_weight * the per-node expected relative cost (node_expected_cost) on the
    label-present nodes."""
    torch = _torch()
    depth_logits, axis_logits, offset, _ = outputs
    rel = targets["rel_cost"] + lam * torch.tensor(PLANES_BY_BUDGET, dtype=torch.float32)
    finite = torch.isfinite(rel)
    logits = depth_logits.masked_fill(~finite, float("-inf"))
    p = torch.softmax(logits, dim=1)
    depth_term = (p * torch.where(finite, rel, torch.zeros_like(rel))).sum(dim=1).mean()
    present = targets["present"]
    if present.any():
        ce = torch.nn.functional.cross_entropy(axis_logits[present], targets["axis"][present])
        l1 = torch.nn.functional.smooth_l1_loss(offset[present], targets["t"][present])
    else:
        ce = depth_logits.sum() * 0.0
        l1 = depth_logits.sum() * 0.0
    node_term = depth_logits.sum() * 0.0
    if node_cost_weight > 0.0 and "node_costs" in targets:
        masked = targets["node_costs"].masked_fill(~present.unsqueeze(-1), float("inf"))
        node_term, _ = node_expected_cost(axis_logits, offset, masked, targets["sah"])
    total = depth_term + ce + offset_weight * l1 + node_cost_weight * node_term
    return total, {"depth": float(depth_term), "axis_ce": float(ce), "offset_l1": float(l1),
                   "node_cost": float(node_term)}


def decode(depth_logits: np.ndarray, axis_logits: np.ndarray, offset: np.ndarray
           ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(depth (B,), axis (B,7) with -1 beyond the budget, t (B,7)) in .nospdp slot order."""
    depth = np.argmax(depth_logits, axis=1)
    planes = np.asarray(PLANES_BY_BUDGET)[depth]
    axis = np.argmax(axis_logits, axis=2)
    axis = np.where(np.arange(MAX_NODES)[None, :] < planes[:, None], axis, -1)
    return depth, axis, offset.astype(np.float32)


def tree_rows(view_ids: Sequence[int], axis: np.ndarray, t: np.ndarray) -> List[List[float]]:
    """CSV v1 tree rows `viewId,node,familyId,p0..p3` (heap order) from .nospdp-slot
    (axis, t). A view without a root split gets the 'no split' row (node 0, axis -1),
    which nosp_pred_eval scores as the plain SAH tree."""
    rows: List[List[float]] = []
    for i, v in enumerate(view_ids):
        if axis[i, 0] < 0:
            rows.append([int(v), 0, 0, -1.0, 0.0, 0.0, 0.0])
            continue
        for h in range(MAX_NODES):
            s = HEAP_FROM_NOSPDP[h]
            if axis[i, s] >= 0:
                rows.append([int(v), h, 0, float(axis[i, s]), float(t[i, s]), 0.0, 0.0])
    return rows


def write_tree_csv(out: Path, rows: Sequence[Sequence[float]], *, model_sha256: str, train_sha256: str,
                   eval_sha256: str) -> None:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {CSV_VERSION}", "# mode=tree", f"# train_dataset_sha256={train_sha256}",
             f"# eval_dataset_sha256={eval_sha256}", f"# model_sha256={model_sha256}"]
    for r in rows:
        lines.append(",".join(str(int(x)) if k < 3 else f"{float(x):.9g}" for k, x in enumerate(r)))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def save_stats(stats: NormalizationStats, path: Path) -> None:
    Path(path).write_text(json.dumps(stats.to_dict(), indent=2), encoding="utf-8")


def load_stats(path: Path) -> NormalizationStats:
    return NormalizationStats.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def norm_stats(records: np.ndarray) -> NormalizationStats:
    pr = as_pose_records(records)
    pos = np.stack([pr["pose"]["posX"], pr["pose"]["posY"], pr["pose"]["posZ"]], axis=1).astype(np.float64)
    return compute_norm_stats(pos)


def write_json(path: Path, data: Dict) -> None:
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
