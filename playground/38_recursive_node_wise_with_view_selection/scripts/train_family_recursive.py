"""
Idea 38: the recursive step models and their autoregressive rollout.

The model is idea 09's RecursiveNodeModel with its loss and its full-batch Adam loop
(tools/training/train_recursive_predictor.py), trained on label trees of one family:

    axis, camera_frame, pca   the 3-way axis head picks the normal index, the t head the offset
    view_depth                the t head picks the offset; the axis head has one class (index 0)

Arm A2 is the same model with the family one-hot appended to the camera lanes, so its
step graph differs only in the width of `camera_features` (12 + 4) and of the first layer.

Training is teacher-forced on the label tree. The rollout is autoregressive, as in
nosp_recursive_eval (idea 09's CONTRACT.md section 4.1): a child's features come from the
plane the model itself predicted for its parent, resolved by x38_family_tree.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import family_arms as A  # noqa: E402
import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, DEFAULT_LEVELS, DEFAULT_MAX_NODES,  # type: ignore # noqa: E402
                                         HIDDEN_SIZE, NODE_FEATURE_DIM, ONNX_INPUT_CAMERA_FEATURES,
                                         ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX, ONNX_OUTPUT_AXIS_LOGITS,
                                         ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET, ROOT_PARENT_INDEX,
                                         STEP_INPUT_DIM, RecursiveNodeModel, batched_recursive_forward,
                                         build_onnx_model)

LEARNING_RATE = 1e-3  # train_recursive_predictor's default
LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel


# -- training ------------------------------------------------------------------------

@dataclass
class NodeBatch:
    """Every node of a set of label trees, one forward pass. Parents are offset per view, so
    a gather over the whole batch computes what a per-view pass computes (views never mix)."""
    features: np.ndarray  # (N, 24)
    camera: np.ndarray    # (N, 12 or 12 + families)
    parent: np.ndarray    # (N,) int64, -1 for a root
    index: np.ndarray     # (N,) int64, the label's normal index (0 for view_depth and for leaves)
    t: np.ndarray         # (N,) float32
    is_leaf: np.ndarray   # (N,) float32
    internal: np.ndarray  # (N,) bool


def label_batch(walked: Mapping[int, np.ndarray], rows: Sequence[Sequence[float]], family: str,
                one_hot: Optional[np.ndarray] = None) -> NodeBatch:
    """Join walked nodes with their label rows. A no-split row labels nothing: the root is a leaf."""
    by_slot = {(int(r[0]), int(r[1])): r for r in rows if not A.is_no_split(r)}
    parts: Dict[str, List[np.ndarray]] = {k: [] for k in ("features", "camera", "parent", "index", "t", "leaf")}
    offset = 0
    for view in sorted(walked):
        recs = walked[view]
        n = len(recs)
        camera = recs["camera"].astype(np.float32)
        if one_hot is not None:
            camera = np.concatenate([camera, np.repeat(one_hot[None, :], n, axis=0)], axis=1)
        index = np.zeros(n, np.int64)
        t = np.zeros(n, np.float32)
        leaf = np.ones(n, np.float32)
        for i, rec in enumerate(recs):
            row = by_slot.get((view, int(rec["slot"])))
            if row is None:
                continue
            leaf[i] = 0.0
            if family == "view_depth":
                t[i] = float(row[3])
            else:
                index[i], t[i] = int(row[3]), float(row[4])
        parent = recs["parentRow"].astype(np.int64)
        parts["features"].append(recs["features"].astype(np.float32))
        parts["camera"].append(camera)
        parts["parent"].append(np.where(parent < 0, np.int64(ROOT_PARENT_INDEX), parent + offset))
        parts["index"].append(index)
        parts["t"].append(t)
        parts["leaf"].append(leaf)
        offset += n
    leaf = np.concatenate(parts["leaf"])
    return NodeBatch(np.concatenate(parts["features"]), np.concatenate(parts["camera"]),
                     np.concatenate(parts["parent"]), np.concatenate(parts["index"]),
                     np.concatenate(parts["t"]), leaf, leaf < 0.5)


def merge_batches(batches: Sequence[NodeBatch]) -> NodeBatch:
    """All families' trees in one batch: arm A2's training set."""
    parents, offset = [], 0
    for b in batches:
        parents.append(np.where(b.parent < 0, b.parent, b.parent + offset))
        offset += len(b.parent)
    return NodeBatch(np.concatenate([b.features for b in batches]), np.concatenate([b.camera for b in batches]),
                     np.concatenate(parents), np.concatenate([b.index for b in batches]),
                     np.concatenate([b.t for b in batches]), np.concatenate([b.is_leaf for b in batches]),
                     np.concatenate([b.internal for b in batches]))


def build_step_model(extra_camera: int = 0):
    """RecursiveNodeModel, with `extra_camera` more lanes after the camera's. Its step
    concatenates (hidden, node, camera), so only the first layer has to change."""
    import torch
    from torch import nn

    model = RecursiveNodeModel()
    if extra_camera:
        model.step_fc1 = nn.Linear(STEP_INPUT_DIM + int(extra_camera), HIDDEN_SIZE)
        nn.init.xavier_uniform_(model.step_fc1.weight)
        torch.nn.init.zeros_(model.step_fc1.bias)
    return model


def export_step_graph(model, path: Path, extra_camera: int = 0) -> Path:
    """The frozen section 4 graph. Its structure does not depend on the camera width, so A2
    only changes the declared shape of `camera_features` and the metadata."""
    import onnx

    proto = build_onnx_model(model, levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES)
    width = CAMERA_FEATURE_DIM + int(extra_camera)
    if extra_camera:
        for value in proto.graph.input:
            if value.name == ONNX_INPUT_CAMERA_FEATURES:
                value.type.tensor_type.shape.dim[1].dim_value = width
        for entry in proto.metadata_props:
            if entry.key == "camera_features":
                entry.value = str(width)
    path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(proto, str(path))
    return path


def train_step_model(batch: NodeBatch, *, seed: int, epochs: int, out_dir: Path, dataset: Path,
                     extra_camera: int = 0) -> Dict[str, object]:
    """L = CE(index) + MSE(t) + BCE(is_leaf): index and t on internal nodes only, the leaf flag on all."""
    import torch
    import torch.nn.functional as F

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(int(seed))
    model = build_step_model(extra_camera)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    features = torch.from_numpy(batch.features)
    camera = torch.from_numpy(batch.camera)
    parent = torch.from_numpy(batch.parent)
    index = torch.from_numpy(batch.index)
    t = torch.from_numpy(batch.t).reshape(-1, 1)
    is_leaf = torch.from_numpy(batch.is_leaf).reshape(-1, 1)
    internal = torch.from_numpy(batch.internal)
    if not bool(internal.any()):
        raise ValueError("the label trees hold no split: nothing to train on")

    first = last = float("nan")
    for epoch in range(int(epochs)):
        logits, offset, leaf, _ = batched_recursive_forward(model, features, camera, parent, levels=DEFAULT_LEVELS)
        loss = (F.cross_entropy(logits[internal], index[internal]) + F.mse_loss(offset[internal], t[internal])
                + F.binary_cross_entropy(leaf, is_leaf))
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        last = float(loss.detach())
        if epoch == 0:
            first = last
    model.eval()

    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = export_step_graph(model, out_dir / "model.onnx", extra_camera)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(onnx_path), "seed": int(seed), "epochs": int(epochs), "first_loss": first, "final_loss": last,
            "nodes": int(len(batch.parent)), "internal_nodes": int(batch.internal.sum())}


# -- rollout -------------------------------------------------------------------------

class StepSession:
    """One exported step graph, loaded once. Rows beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        shapes = {i.name: i.shape for i in self.session.get_inputs()}
        self.batch = int(shapes[ONNX_INPUT_NODE_FEATURES][0])
        self.camera_width = int(shapes[ONNX_INPUT_CAMERA_FEATURES][1])

    def run(self, records: np.ndarray, one_hot: Optional[np.ndarray]):
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        camera_row = records["camera"][0].astype(np.float32)
        if one_hot is not None:
            camera_row = np.concatenate([camera_row, one_hot])
        if len(camera_row) != self.camera_width:
            raise ValueError(f"{self.path.name} takes {self.camera_width} camera lanes, it was given {len(camera_row)}")
        features = np.zeros((self.batch, NODE_FEATURE_DIM), np.float32)
        features[:n] = records["features"]
        parents = np.full(self.batch, ROOT_PARENT_INDEX, np.int64)
        parents[:n] = records["parentRow"]
        camera = np.repeat(camera_row[None, :], self.batch, axis=0)
        out = self.session.run([ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF],
                               {ONNX_INPUT_NODE_FEATURES: features, ONNX_INPUT_CAMERA_FEATURES: camera,
                                ONNX_INPUT_PARENT_INDEX: parents})
        return out[0], out[1].reshape(-1), out[2].reshape(-1)


@dataclass(frozen=True)
class StepChoice:
    """What decides one view's splits: its family, that family's graph, and A2's one-hot."""
    family: str
    session: StepSession
    one_hot: Optional[np.ndarray] = None


def decide_node(logits: np.ndarray, t: float, leaf: float, family: str, family_ids: Mapping[str, int],
                node: int) -> Optional[A.TreeNode]:
    """RecursivePredictor::StepLevel's reading of the heads: a leaf below nothing at
    LEAF_THRESHOLD, argmax with ties to the lowest index, t clamped to [0, 1]. The family
    comes from the caller, never from the model: a node outside it cannot be expressed."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t) and np.isfinite(leaf)):
        raise ValueError("the step graph emitted a non-finite value")
    if leaf >= LEAF_THRESHOLD:
        return None
    clamped = float(min(max(float(t), 0.0), 1.0))
    return A.TreeNode(int(node), int(family_ids[family]), A.params_of(family, int(np.argmax(logits)), clamped))


def predict_trees(view_ids: Sequence[int], choice_of_view: Callable[[int], StepChoice], levels: int, walk: A.Walk,
                  family_ids: Mapping[str, int], tag: str) -> Dict[int, List[A.TreeNode]]:
    """Autoregressive rollout of many views: one walk and one graph run per level per view.
    A node is decided once: a split creates its children, a predicted leaf stays a leaf
    (SAH below it), and a split the resolver refuses creates none."""
    trees: Dict[int, Dict[int, A.TreeNode]] = {int(v): {} for v in view_ids}
    for level in range(int(levels)):
        rows = trees_to_rows({v: list(t.values()) for v, t in trees.items()}, fill_empty=False)
        nodes = walk(rows, list(trees), f"{tag}_level{level}")
        for view, decided in trees.items():
            records = nodes[view]
            frontier = [i for i, rec in enumerate(records)
                        if int(rec["depth"]) == level and int(rec["slot"]) not in decided]
            if not frontier:
                continue
            step = choice_of_view(view)
            logits, t, leaf = step.session.run(records, step.one_hot)
            for i in frontier:
                split = decide_node(logits[i], float(t[i]), float(leaf[i]), step.family, family_ids,
                                    int(records[i]["slot"]))
                if split is not None:
                    decided[split.node] = split
    return {v: [t[k] for k in sorted(t)] for v, t in trees.items()}


def predict_tree(view: int, family: str, step_onnx: Path, levels: int, walk: A.Walk,
                 family_ids: Mapping[str, int]) -> List[A.TreeNode]:
    """One view's tree inside one family. The plan's `pose` is the dataset's view id here,
    because the geometry that needs the pose lives in x38_family_tree."""
    choice = StepChoice(family, StepSession(step_onnx))
    return predict_trees([view], lambda _: choice, levels, walk, family_ids, f"view{view}")[int(view)]


def trees_to_rows(trees: Mapping[int, Sequence[A.TreeNode]], *, fill_empty: bool = True) -> List[A.Row]:
    """Contract rows, ordered by view then node. `fill_empty` gives a treeless view its no-split
    row, which every scored view needs."""
    rows: List[A.Row] = []
    for view in sorted(trees):
        nodes = trees[view]
        if not nodes and fill_empty:
            rows.append(A.no_split_row(view))
        rows += [[int(view), n.node, n.family_id, *n.params] for n in nodes]
    return rows
