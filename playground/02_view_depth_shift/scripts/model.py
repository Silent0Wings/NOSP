"""
Idea 02 model: camera pose -> view-depth split distance (family 1, dense
CameraToFar mode; view-depth-camera-to-object-slide).

Labels are the MEASURED family-1 oracle from PATH.nospfam: the best station's
camera distance per view. The regression target is the scale-free ratio
r = bestDistance / |camera - AABB centre| (the centre's depth when the camera
looks at it), so one head serves every orbit radius; the decoder turns r back
into a distance with each view's own |camera - centre| (from the pose and the
provenance AABB, both inputs the deployed runtime has). Loss: smooth-L1.

The deployed artifact is the ONNX export (input `pose`, output `depth_ratio`),
stamped with the dataset fingerprint. Nothing here computes a cost.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import family_root as F  # type: ignore # noqa: E402
from dataset_preprocessor import NormalizationStats, compute_norm_stats  # type: ignore # noqa: E402

VIEW_DEPTH = F.Family(1, "view_depth", "wide-band view-depth", 1)
INPUT_NAME = "pose"
OUTPUT_NAME = "depth_ratio"
LOSS = "smooth_l1(r = bestDistance / |camera - AABB centre|)"


def centre_distances(labels: "F.Labels", prov: dict) -> np.ndarray:
    """(N,) |camera - AABB centre| per view, from the poses and the provenance AABB."""
    c = np.array([(prov[f"aabb_min_{a}"] + prov[f"aabb_max_{a}"]) * 0.5 for a in "xyz"])
    pos = np.stack([labels.records["pose"][k] for k in ("posX", "posY", "posZ")], 1).astype(np.float64)
    return np.linalg.norm(pos - c, axis=1)


def best_distance(labels: "F.Labels") -> np.ndarray:
    """The sidecar's best station distance (params[0] of the dense family)."""
    return labels.p0


def train_one(labels: "F.Labels", ratio: np.ndarray, split: Dict[str, List[int]], *, seed: int, epochs: int,
              out_dir: Path, dataset: Path, hidden: int = 128, lr: float = 1e-3,
              batch: int = 64) -> Dict[str, object]:
    """Train one seed on split["train"]; export ONNX + stats into out_dir."""
    import torch
    from torch import nn

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    tr = np.asarray(split["train"], np.int64)
    va = np.asarray(split["val"], np.int64)
    stats = compute_norm_stats(labels.records[tr])
    x_all = torch.from_numpy(F.features(labels.records, stats))
    y = torch.from_numpy(ratio.astype(np.float32))

    model = nn.Sequential(nn.Linear(x_all.shape[1], hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                          nn.Linear(hidden, 1))
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.SmoothL1Loss(beta=0.05)
    history = []
    for _ in range(epochs):
        model.train()
        order = tr[gen.permutation(len(tr))]
        total = 0.0
        for b in range(0, len(order), batch):
            idx = torch.from_numpy(order[b:b + batch])
            loss = loss_fn(model(x_all[idx]).squeeze(1), y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        history.append(total / max(1, len(tr)))

    model.eval()
    val = {}
    if len(va):
        with torch.no_grad():
            pr = model(x_all[torch.from_numpy(va)]).squeeze(1)
        val = {"val_ratio_mae": float((pr - y[va]).abs().mean())}

    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "view_depth_root.onnx"
    torch.onnx.export(model, torch.zeros(1, x_all.shape[1]), str(onnx_path),
                      input_names=[INPUT_NAME], output_names=[OUTPUT_NAME],
                      dynamic_axes={INPUT_NAME: {0: "batch"}, OUTPUT_NAME: {0: "batch"}},
                      opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    stats.save(out_dir / "norm_stats.json")
    info = {"seed": seed, "onnx": str(onnx_path), "stats": str(out_dir / "norm_stats.json"),
            "train_views": len(tr), "val_views": len(va), "epochs": epochs,
            "final_train_loss": history[-1] if history else None, "features": F.FEATURES,
            "loss": LOSS, "hidden": hidden, "lr": lr, "batch": batch, **val}
    (out_dir / "train_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def encode(labels: "F.Labels", view_ids: Sequence[int], stats_path: Path) -> Dict[str, np.ndarray]:
    stats = NormalizationStats.load(stats_path)
    return {INPUT_NAME: F.features(labels.records[np.asarray(view_ids, np.int64)], stats)}


def decoder(centre_dist: np.ndarray):
    """Rows `viewId,1,distance,0,0,0`: distance = r * |camera - centre| of that view."""
    def decode(outputs: Dict[str, np.ndarray], view_ids: Sequence[int]) -> List[List[float]]:
        r = outputs[OUTPUT_NAME].reshape(-1)
        return [[int(v), VIEW_DEPTH.id, float(r[i] * centre_dist[v]), 0.0, 0.0, 0.0]
                for i, v in enumerate(view_ids)]
    return decode
