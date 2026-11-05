"""
Idea 38: the view classifier. Camera pose -> the split family to use for this view.

Labels are measured: the family whose label tree is cheapest on the view
(nosp_pred_eval on each family's tree; family_arms.best_family_per_view). Inputs are the
10D pose encoding the family-root ideas use (direction, log-distance, rot-6D), normalized
with statistics of the training views only.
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

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
from dataset_preprocessor import (NormalizationStats, compute_norm_stats,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d)

INPUT_NAME = "pose"
OUTPUT_NAME = "family_logits"
HIDDEN = 64
LEARNING_RATE = 1e-3
BATCH = 32


def encode_poses(records: np.ndarray, stats_path: Path) -> np.ndarray:
    return encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(Path(stats_path)))


def train_selector(records: np.ndarray, labels: Dict[int, str], families: Sequence[str], *, seed: int,
                   epochs: int, out_dir: Path, dataset: Path) -> Dict[str, object]:
    """Fit on the views in `labels` (the training views) and export the ONNX the flow runs."""
    import torch
    from torch import nn

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    train_ids = np.asarray(sorted(labels), np.int64)
    stats = compute_norm_stats(records[train_ids])
    x = torch.from_numpy(encode_pose_direction_logdist_rot6d(records[train_ids], stats))
    y = torch.tensor([list(families).index(labels[int(v)]) for v in train_ids], dtype=torch.long)

    model = nn.Sequential(nn.Linear(x.shape[1], HIDDEN), nn.ReLU(), nn.Linear(HIDDEN, HIDDEN), nn.ReLU(),
                          nn.Linear(HIDDEN, len(families)))
    opt = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    ce = nn.CrossEntropyLoss()
    last = float("nan")
    for _ in range(int(epochs)):
        order = torch.from_numpy(gen.permutation(len(train_ids)))
        total = 0.0
        for b in range(0, len(order), BATCH):
            idx = order[b:b + BATCH]
            loss = ce(model(x[idx]), y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        last = total / len(order)

    model.eval()
    with torch.no_grad():
        train_accuracy = float((model(x).argmax(1) == y).float().mean())
    ckpt = out_dir / "selector.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "selector.onnx"
    torch.onnx.export(model, torch.zeros(1, x.shape[1]), str(onnx_path), input_names=[INPUT_NAME],
                      output_names=[OUTPUT_NAME], dynamic_axes={INPUT_NAME: {0: "batch"}, OUTPUT_NAME: {0: "batch"}},
                      opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    stats.save(out_dir / "norm_stats.json")
    info = {"seed": seed, "onnx": str(onnx_path), "stats": str(out_dir / "norm_stats.json"),
            "train_views": len(train_ids), "epochs": int(epochs), "final_train_loss": last,
            "train_accuracy": train_accuracy, "families": list(families)}
    (out_dir / "selector_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def select_families(poses: np.ndarray, selector_onnx: Path) -> List[int]:
    """The chosen family index per encoded pose row, in the configured family order."""
    import onnxruntime as ort

    sess = ort.InferenceSession(str(selector_onnx), providers=["CPUExecutionProvider"])
    logits = sess.run([OUTPUT_NAME], {INPUT_NAME: np.ascontiguousarray(poses, np.float32)})[0]
    return [int(i) for i in logits.argmax(axis=1)]


def select_family(pose: np.ndarray, selector_onnx: Path) -> int:
    """The chosen family index for one encoded pose."""
    return select_families(np.asarray(pose, np.float32).reshape(1, -1), selector_onnx)[0]
