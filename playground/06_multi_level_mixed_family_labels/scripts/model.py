"""
Idea 06 model: camera pose -> a depth <= 3 mixed-family split tree (one-shot,
non-autoregressive; plan_fake_data_idea_06.md stage 5).

Labels are the MEASURED mixed-family label trees from nosp_hier_datagen
(.hier NOSPHIE v2): per internal node its winning family and params. Trees are
stored in label heap order: node 0 = root, node i's children 2i+1 (the h >= 0
side) and 2i+2 (the h < 0 side) -- the order nosp_pred_eval's tree mode reads.

Per heap slot (7 internal slots) the network emits 41 values:
  present(1) | family(5) | axis idx(3) t(1) | view_depth t(1) | camera_frame idx(3) t(1)
  | free_oriented idx(21) t(1) | pca idx(3) t(1)
Loss (plain supervised; no expected-cost term): BCE(present) on every slot +
for label-present slots CE(family) + CE(index of the label family) + T_WEIGHT *
MSE(t of the label family). Decoding keeps a node only when its parent is kept,
so a predicted tree is always well-formed (no node under an absent parent).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import family_root as F  # type: ignore # noqa: E402
from dataset_preprocessor import NormalizationStats, compute_norm_stats  # type: ignore # noqa: E402
from nosp_hier_schema import HIER_INVALID_NODE, HIER_VERSION_V2, load_hier_dataset  # type: ignore # noqa: E402

SLOTS = 7
FAMILIES = 5
# (index head size, offset of the index head, offset of the t head) per family id
HEADS = {0: (3, 6, 9), 1: (0, None, 10), 2: (3, 11, 14), 3: (21, 15, 36), 4: (3, 37, 40)}
WIDTH = 41
INPUT_NAME = "pose"
OUTPUT_NAME = "tree"
LOSS = "bce(present) + ce(family) + ce(index) + T_WEIGHT * mse(t), on label-present slots"
T_WEIGHT = 10.0


def NO_SPLIT_ROW(view: int) -> List[float]:
    """A view with no root split: node 0, axis family, axis -1. nosp_pred_eval refuses
    that plane, so the view is scored as the plain SAH tree and counted degenerate
    (every scored view needs at least one row)."""
    return [int(view), 0, 0, -1.0, 0.0, 0.0, 0.0]


class TreeLabelError(ValueError):
    """The .hier file cannot serve as idea-06 labels."""


def load_tree_labels(hier: Path, view_count: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict]:
    """(present (V,7) bool, family (V,7) int64, params (V,7,4) float32, stats) in heap order."""
    header, views, nodes = load_hier_dataset(hier)
    v2 = header.version == HIER_VERSION_V2  # v1 (axis-only labels) reads as family 0, params {axis, t}
    if header.view_count != view_count:
        raise TreeLabelError(f"{hier.name} has {header.view_count} views, the dataset has {view_count}")
    present = np.zeros((view_count, SLOTS), bool)
    family = np.zeros((view_count, SLOTS), np.int64)
    params = np.zeros((view_count, SLOTS, 4), np.float32)
    wins = np.zeros((3, FAMILIES), np.int64)
    for v in range(view_count):
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        heap = {}
        seen_children: Dict[int, int] = {}
        for j in range(count):
            n = nodes[first + j]
            parent = int(n["parent"])
            if parent == HIER_INVALID_NODE:
                heap[j] = 0
            else:
                k = seen_children.get(parent, 0)
                seen_children[parent] = k + 1
                heap[j] = 2 * heap[parent] + 1 + k  # first child = h >= 0 side
            h = heap[j]
            if int(n["isLeaf"]) == 0:
                if h >= SLOTS:
                    raise TreeLabelError(f"view {v}: internal node at heap slot {h} (deeper than 3)")
                present[v, h] = True
                family[v, h] = int(n["familyId"]) if v2 else 0
                params[v, h] = n["params"] if v2 else (float(n["axis"]), float(n["t"]), 0.0, 0.0)
                wins[int(n["depth"]), int(family[v, h])] += 1
    return present, family, params, {"wins_by_depth": wins.tolist()}


def truncated(present: np.ndarray, depth: int) -> np.ndarray:
    """Keep only slots with depth < `depth` (slot 0 depth 0, 1-2 depth 1, 3-6 depth 2)."""
    keep = np.array([0, 1, 1, 2, 2, 2, 2]) < depth
    return present & keep[None, :]


def tree_rows(view_ids: Sequence[int], present: np.ndarray, family: np.ndarray,
              params: np.ndarray) -> List[List[float]]:
    """Contract rows `viewId,node,familyId,p0..p3` for the given views (index-aligned arrays)."""
    rows = []
    for i, v in enumerate(view_ids):
        if not present[i, 0]:
            rows.append(NO_SPLIT_ROW(v))
        for s in range(SLOTS):
            if present[i, s]:
                rows.append([int(v), s, int(family[i, s]), *[float(x) for x in params[i, s]]])
    return rows


def train_one(records: np.ndarray, present: np.ndarray, family: np.ndarray, params: np.ndarray,
              split: Dict[str, List[int]], *, seed: int, epochs: int, out_dir: Path, dataset: Path,
              hidden: int = 256, lr: float = 1e-3, batch: int = 64) -> Dict[str, object]:
    import torch
    from torch import nn

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    tr = np.asarray(split["train"], np.int64)
    va = np.asarray(split["val"], np.int64)
    stats = compute_norm_stats(records[tr])
    x_all = torch.from_numpy(F.features(records, stats))
    y_present = torch.from_numpy(present.astype(np.float32))
    y_family = torch.from_numpy(family)
    y_params = torch.from_numpy(params)

    model = nn.Sequential(nn.Linear(x_all.shape[1], hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                          nn.Linear(hidden, SLOTS * WIDTH))
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    bce, ce, mse = nn.BCEWithLogitsLoss(), nn.CrossEntropyLoss(), nn.MSELoss()

    def loss_of(out, idx):
        o = out.view(-1, SLOTS, WIDTH)
        loss = bce(o[:, :, 0], y_present[idx])
        mask = y_present[idx] > 0.5
        if mask.any():
            om, fam, prm = o[mask], y_family[idx][mask], y_params[idx][mask]
            loss = loss + ce(om[:, 1:1 + FAMILIES], fam)
            for f, (n_idx, i0, t0) in HEADS.items():
                sel = fam == f
                if not sel.any():
                    continue
                if n_idx:
                    loss = loss + ce(om[sel, i0:i0 + n_idx], prm[sel, 0].round().long())
                    loss = loss + T_WEIGHT * mse(torch.sigmoid(om[sel, t0]), prm[sel, 1])
                else:  # view_depth: params[0] is the band slider t
                    loss = loss + T_WEIGHT * mse(torch.sigmoid(om[sel, t0]), prm[sel, 0])
        return loss

    history = []
    for _ in range(epochs):
        model.train()
        order = tr[gen.permutation(len(tr))]
        total = 0.0
        for b in range(0, len(order), batch):
            idx = torch.from_numpy(order[b:b + batch])
            loss = loss_of(model(x_all[idx]), idx)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        history.append(total / max(1, len(tr)))

    model.eval()
    val = {}
    if len(va):
        with torch.no_grad():
            o = model(x_all[torch.from_numpy(va)]).view(-1, SLOTS, WIDTH)
        pres = (o[:, :, 0] > 0).numpy()
        val = {"val_present_acc": float((pres == present[va]).mean()),
               "val_family_acc_on_present": float(
                   (o[:, :, 1:1 + FAMILIES].argmax(-1).numpy() == family[va])[present[va]].mean())
               if present[va].any() else None}

    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "tree.onnx"
    torch.onnx.export(model, torch.zeros(1, x_all.shape[1]), str(onnx_path),
                      input_names=[INPUT_NAME], output_names=[OUTPUT_NAME],
                      dynamic_axes={INPUT_NAME: {0: "batch"}, OUTPUT_NAME: {0: "batch"}},
                      opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    stats.save(out_dir / "norm_stats.json")
    info = {"seed": seed, "onnx": str(onnx_path), "stats": str(out_dir / "norm_stats.json"),
            "train_views": len(tr), "val_views": len(va), "epochs": epochs,
            "final_train_loss": history[-1] if history else None, "features": F.FEATURES,
            "loss": LOSS, "t_weight": T_WEIGHT, "hidden": hidden, "lr": lr, "batch": batch, **val}
    (out_dir / "train_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def encode(records: np.ndarray, view_ids: Sequence[int], stats_path: Path) -> Dict[str, np.ndarray]:
    stats = NormalizationStats.load(stats_path)
    return {INPUT_NAME: F.features(records[np.asarray(view_ids, np.int64)], stats)}


def decode(outputs: Dict[str, np.ndarray], view_ids: Sequence[int]) -> List[List[float]]:
    o = outputs[OUTPUT_NAME].reshape(-1, SLOTS, WIDTH)

    def sig(x):
        return 1.0 / (1.0 + np.exp(-x))

    rows = []
    for i, v in enumerate(view_ids):
        kept = [False] * SLOTS
        for s in range(SLOTS):
            parent_ok = s == 0 or kept[(s - 1) // 2]
            if not (parent_ok and o[i, s, 0] > 0.0):
                continue
            kept[s] = True
            f = int(o[i, s, 1:1 + FAMILIES].argmax())
            n_idx, i0, t0 = HEADS[f]
            t = float(sig(o[i, s, t0]))
            p = [float(o[i, s, i0:i0 + n_idx].argmax()), t, 0.0, 0.0] if n_idx else [t, 0.0, 0.0, 0.0]
            rows.append([int(v), s, f, *p])
        if not kept[0]:
            rows.append(NO_SPLIT_ROW(v))
    return rows
