"""
Idea 41: the memory step model, its scheduled-sampling training and its rollout.

Every arm is idea 09's RecursiveNodeModel with its loss and its full-batch Adam loop
(tools/training/train_recursive_predictor.py). An arm differs only in the lanes it reads after the
camera's (residual_features.py), so its graph is the frozen section 4 graph with `camera_features`
wider, and M0 is the frozen graph itself.

Training runs in rounds, one per predicted-parent rate. In each round every node of a tree-in-
progress applies the model's split with that probability and the labeler's split otherwise, so
later rounds see the trees inference produces. The target of every node is the labeler's answer
on the node the tree actually reached (x41_memory_tree), not the label tree's node of the same
heap index: that one is a different set of triangles once a parent differs, and could not teach
a child to compensate. Each round trains on its trees and on all earlier rounds' trees.

The rollout is idea 09's (CONTRACT.md section 4.1): a child's features come from the plane applied
at its parent, resolved by the tool. Inference is the same function at rate 1, so training and
inference build their lanes in one place.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
import memory_tool as T  # noqa: E402
import residual_features as RF  # noqa: E402
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, DEFAULT_LEVELS, DEFAULT_MAX_NODES,  # type: ignore # noqa: E402
                                         HIDDEN_SIZE, NODE_FEATURE_DIM, ONNX_INPUT_CAMERA_FEATURES,
                                         ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX, ONNX_OUTPUT_AXIS_LOGITS,
                                         ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET, ROOT_PARENT_INDEX,
                                         STEP_INPUT_DIM, build_onnx_model)

try:
    import torch
    from nosp_train.models_recursive import RecursiveNodeModel, batched_recursive_forward  # type: ignore
    from torch import nn
except ImportError:  # the flow's train stage turns this into Incomplete
    torch = None

LEARNING_RATE = 1e-3  # train_recursive_predictor's default
LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel


# -- the model -----------------------------------------------------------------------

def build_core(extra_lanes: int):
    """RecursiveNodeModel, with more lanes after the camera's for an arm with memory. Its step
    concatenates (hidden, node, camera), so only the first layer has to change."""
    model = RecursiveNodeModel()
    if extra_lanes:
        model.step_fc1 = nn.Linear(STEP_INPUT_DIM + int(extra_lanes), HIDDEN_SIZE)
        nn.init.xavier_uniform_(model.step_fc1.weight)
        nn.init.zeros_(model.step_fc1.bias)
    return model


if torch is not None:

    class MemoryStep(nn.Module):
        """h_child = f(h_parent, g_local, v_cam, parent_pred, residual), and idea 09's heads."""

        def __init__(self, extra_lanes: int):
            super().__init__()
            self.core = build_core(extra_lanes)

        def forward(self, h, g, v, parent_pred, residual):
            """One step: (h_child, axis_logits, t, is_leaf)."""
            h_child = self.core.step(h, g, torch.cat([v, parent_pred, residual], dim=1))
            logits, t, leaf = self.core.heads(h_child)
            return h_child, logits, t, leaf


def export_step_graph(core, path: Path, extra_lanes: int) -> Path:
    """The frozen section 4 graph. Its structure does not depend on the camera width, so an arm
    with memory only changes the declared shape of `camera_features` and the metadata."""
    import onnx

    proto = build_onnx_model(core, levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES)
    if extra_lanes:
        width = CAMERA_FEATURE_DIM + int(extra_lanes)
        for value in proto.graph.input:
            if value.name == ONNX_INPUT_CAMERA_FEATURES:
                value.type.tensor_type.shape.dim[1].dim_value = width
        for entry in proto.metadata_props:
            if entry.key == "camera_features":
                entry.value = str(width)
    path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(proto, str(path))
    return path


class StepSession:
    """One exported step graph, loaded once. Rows beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        shapes = {i.name: i.shape for i in self.session.get_inputs()}
        self.batch = int(shapes[ONNX_INPUT_NODE_FEATURES][0])
        self.camera_width = int(shapes[ONNX_INPUT_CAMERA_FEATURES][1])

    def run(self, records: np.ndarray, parent_pred: np.ndarray, residual: np.ndarray):
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        lanes = np.concatenate([records["camera"].astype(np.float32), parent_pred, residual], axis=1)
        if lanes.shape[1] != self.camera_width:
            raise ValueError(f"{self.path.name} takes {self.camera_width} camera lanes, it was given {lanes.shape[1]}")
        features = np.zeros((self.batch, NODE_FEATURE_DIM), np.float32)
        features[:n] = records["features"]
        parents = np.full(self.batch, ROOT_PARENT_INDEX, np.int64)
        parents[:n] = records["parentRow"]
        camera = np.zeros((self.batch, self.camera_width), np.float32)
        camera[:n] = lanes
        out = self.session.run([ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF],
                               {ONNX_INPUT_NODE_FEATURES: features, ONNX_INPUT_CAMERA_FEATURES: camera,
                                ONNX_INPUT_PARENT_INDEX: parents})
        return out[0], out[1].reshape(-1), out[2].reshape(-1)


def decode_split(logits: np.ndarray, t: float, leaf: float, node: int) -> Optional[T.TreeNode]:
    """RecursivePredictor::StepLevel's reading: None when the leaf head stops the node, else argmax
    with ties to the lowest axis and t clamped."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t) and np.isfinite(leaf)):
        raise ValueError("the step graph emitted a non-finite value")
    if leaf >= LEAF_THRESHOLD:
        return None
    return T.TreeNode(int(node), int(np.argmax(logits)), float(min(max(float(t), 0.0), 1.0)))


# -- rollout -------------------------------------------------------------------------

@dataclass
class ViewTree:
    """One view's tree as a rollout built it. `targets` holds the labeler's answer by slot, None
    when it leaves the node unsplit; `records` the last walk."""
    applied: Dict[int, T.TreeNode] = field(default_factory=dict)
    targets: Dict[int, Optional[Tuple[int, float]]] = field(default_factory=dict)
    measured: Dict[int, float] = field(default_factory=dict)
    records: Optional[np.ndarray] = None


def rollout(view_ids: Sequence[int], step: Optional[StepSession], arm: T.Arm, levels: int, walk: T.Walk, tag: str, *,
            rate: float = 1.0, rng=None, with_targets: bool = False) -> Dict[int, ViewTree]:
    """Build each view's tree level by level. At each node the model's split applies with
    probability `rate` and the labeler's otherwise. Rate 1 without targets is inference: the tool
    is asked for no label, and only M3 asks it to trace. With targets the walk goes one level
    further, to the children of the last splits, which are training rows too."""
    if rate > 0.0 and step is None:
        raise ValueError("a rate above 0 needs a step graph")
    if rate < 1.0 and not with_targets:
        raise ValueError("a rate below 1 applies labels, so it needs them asked for")
    if 0.0 < rate < 1.0 and rng is None:
        raise ValueError("a rate between 0 and 1 needs a generator")
    views = [int(v) for v in view_ids]
    trees = {v: ViewTree() for v in views}
    measures = arm.has("measured_residual")
    for level in range(int(levels) + (1 if with_targets else 0)):
        rows = T.trees_to_rows({v: list(tree.applied.values()) for v, tree in trees.items()}, fill_empty=False)
        nodes = walk(rows, views, f"{tag}_level{level}", level if with_targets and level < levels else None,
                     level - 1 if measures and level > 0 else None)
        for view in views:
            tree, records = trees[view], nodes[view]
            tree.records = records
            for rec in records:
                if measures and level > 0 and int(rec["depth"]) == level - 1 and int(rec["slot"]) in tree.applied \
                        and not int(rec["refused"]):
                    tree.measured[int(rec["slot"])] = RF.measured_residual(rec)
            if level >= levels:
                continue
            frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level and int(rec["slot"]) not in tree.applied]
            if not frontier:
                continue
            if with_targets:
                for i in frontier:
                    rec = records[i]
                    axis = int(rec["labelAxis"])
                    if axis == T.LABEL_NOT_ASKED:
                        raise T.TreeMismatch(f"view {view} node {int(rec['slot'])}: the tool did not label it")
                    tree.targets[int(rec["slot"])] = None if axis == T.LABEL_NO_SPLIT else (axis, float(rec["labelT"]))
            draws = np.full(len(frontier), rate == 1.0) if rate in (0.0, 1.0) else rng.random(len(frontier)) < rate
            if bool(np.any(draws)):
                prediction, residual = RF.memory_lanes(records, tree.applied, tree.measured, arm)
                logits, t, leaf = step.run(records, prediction, residual)
            for i, use_model in zip(frontier, draws):
                slot = int(records[i]["slot"])
                if use_model:
                    node = decode_split(logits[i], float(t[i]), float(leaf[i]), slot)
                else:
                    target = tree.targets[slot]
                    node = None if target is None else T.TreeNode(slot, target[0], target[1])
                if node is not None:
                    tree.applied[slot] = node
    return trees


def tree_rows(trees: Dict[int, ViewTree], *, fill_empty: bool = True) -> List[T.Row]:
    return T.trees_to_rows({v: list(tree.applied.values()) for v, tree in trees.items()}, fill_empty=fill_empty)


# -- training batches ----------------------------------------------------------------

@dataclass
class NodeBatch:
    """Many trees, one forward pass. Parents are offset per tree, so a gather over the whole
    batch computes what a per-tree pass computes."""
    features: np.ndarray  # (N, 24)
    camera: np.ndarray    # (N, 12 + the arm's lanes)
    parent: np.ndarray    # (N,) int64, -1 for a root
    axis: np.ndarray      # (N,) int64, the label's axis (0 where no label)
    t: np.ndarray         # (N,) float32
    stop: np.ndarray      # (N,) float32: leaf target
    has_split: np.ndarray # (N,) bool: axis and t are labels here


def node_batch(trees: Dict[int, ViewTree], arm: T.Arm, levels: int) -> NodeBatch:
    """Every node a rollout reached. A node at the last level has no decision left: leaf target
    1, as in idea 09's training set."""
    parts: Dict[str, List[np.ndarray]] = {k: [] for k in ("features", "camera", "parent", "axis", "t", "stop", "has_split")}
    offset = 0
    for view in sorted(trees):
        tree = trees[view]
        records = tree.records
        n = len(records)
        axis, t = np.zeros(n, np.int64), np.zeros(n, np.float32)
        has_split = np.zeros(n, bool)
        for i, rec in enumerate(records):
            slot = int(rec["slot"])
            if int(rec["depth"]) >= levels:
                continue
            if slot not in tree.targets:
                raise T.TreeMismatch(f"view {view} node {slot}: no label for a node the tree reached")
            target = tree.targets[slot]
            if target is not None:
                axis[i], t[i], has_split[i] = target[0], target[1], True
        prediction, residual = RF.memory_lanes(records, tree.applied, tree.measured, arm)
        parent = records["parentRow"].astype(np.int64)
        parent[parent >= 0] += offset
        parts["features"].append(records["features"].astype(np.float32))
        parts["camera"].append(np.concatenate([records["camera"].astype(np.float32), prediction, residual], axis=1))
        parts["parent"].append(parent)
        parts["axis"].append(axis)
        parts["t"].append(t)
        parts["stop"].append((~has_split).astype(np.float32))
        parts["has_split"].append(has_split)
        offset += n
    return NodeBatch(**{k: np.concatenate(v) for k, v in parts.items()})


def merge_batches(batches: Sequence[NodeBatch]) -> NodeBatch:
    parents, offset = [], 0
    for batch in batches:
        parent = batch.parent.copy()
        parent[parent >= 0] += offset
        parents.append(parent)
        offset += len(batch.parent)
    merged = {k: np.concatenate([getattr(b, k) for b in batches]) for k in ("features", "camera", "axis", "t", "stop", "has_split")}
    return NodeBatch(parent=np.concatenate(parents), **merged)


# -- training ------------------------------------------------------------------------

def train_arm(arm: T.Arm, base: Dict[int, ViewTree], *, seed: int, epochs: int, rates: Sequence[float], levels: int,
              walk: T.Walk, out_dir: Path, dataset: Path, tag: str) -> Dict[str, object]:
    """L = CE(axis) + MSE(t) + BCE(leaf): axis and t where the labeler splits, the leaf head on
    every node. `base` is the rate-0 rollout, the label tree, which every arm and seed shares.
    Epochs divide evenly among the rounds."""
    import torch.nn.functional as F

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    if rates[0] != 0.0:
        raise ValueError(f"rates {list(rates)} must start at 0: the first round's trees are the label trees")
    if int(epochs) % len(rates):
        raise ValueError(f"{epochs} epochs do not divide among {len(rates)} rounds")
    per_round = int(epochs) // len(rates)
    extra = RF.lane_count(arm)
    views = sorted(base)

    torch.manual_seed(int(seed))
    rng = np.random.default_rng(int(seed))
    model = build_core(extra)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    out_dir.mkdir(parents=True, exist_ok=True)

    batches = [node_batch(base, arm, levels)]
    first = last = float("nan")
    for index, rate in enumerate(rates):
        if index:
            graph = export_step_graph(model, out_dir / f"round{index}.onnx", extra)
            trees = rollout(views, StepSession(graph), arm, levels, walk, f"{tag}_round{index}", rate=float(rate), rng=rng, with_targets=True)
            batches.append(node_batch(trees, arm, levels))
        batch = merge_batches(batches)
        features = torch.from_numpy(batch.features)
        camera = torch.from_numpy(batch.camera)
        parent = torch.from_numpy(batch.parent)
        axis = torch.from_numpy(batch.axis)
        t = torch.from_numpy(batch.t).reshape(-1, 1)
        stop = torch.from_numpy(batch.stop).reshape(-1, 1)
        has_split = torch.from_numpy(batch.has_split)
        if not bool(has_split.any()):
            raise ValueError("the trees hold no labelled split: nothing to train on")
        for _ in range(per_round):
            logits, offset, leaf, _hidden = batched_recursive_forward(model, features, camera, parent, levels=DEFAULT_LEVELS)
            loss = (F.cross_entropy(logits[has_split], axis[has_split]) + F.mse_loss(offset[has_split], t[has_split])
                    + F.binary_cross_entropy(leaf, stop))
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            last = float(loss.detach())
            if first != first:
                first = last
    model.eval()

    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = export_step_graph(model, out_dir / "model.onnx", extra)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(onnx_path), "seed": int(seed), "epochs": per_round * len(rates), "first_loss": first, "final_loss": last,
            "rows": int(sum(len(b.parent) for b in batches))}
