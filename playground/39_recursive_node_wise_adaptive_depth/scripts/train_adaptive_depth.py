"""
Idea 39: the adaptive step model, the fixed-depth control and their rollouts.

Both models are idea 09's RecursiveNodeModel with its loss and its full-batch Adam loop
(tools/training/train_recursive_predictor.py). The adaptive step differs in two ways only:

    remaining-budget input   one more lane after the camera's, remaining nodes / NODE_SCALE
    stop head                idea 09's leaf head, trained on the oracle's stop decisions

so its graph is the frozen section 4 graph with `camera_features` one lane wider, and its
`is_leaf` output reads "stop". Stop labels come from stop_labels.py, measured whole-view cost.

Training is teacher-forced on the deep label tree. The rollout is autoregressive (idea 09's
CONTRACT.md section 4.1): a child's features come from the plane the model predicted for its
parent, resolved by x39_adaptive_tree. The adaptive rollout is best-first: every step scores the
whole frontier at the current budget and splits the node least likely to stop, until the
budget is spent or every frontier node says stop. It can never exceed the cap.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
import stop_labels as SL  # noqa: E402
import tree_tool as T  # noqa: E402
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
STOP_THRESHOLD = 0.5  # the same reading of the same head
NODE_SCALE = 15.0     # the largest cap, so the budget lane stays in [0, 1]
BUDGET_LANES = 1


def budget_lane(remaining_splits: int) -> float:
    """Remaining nodes: each split left adds two nodes to the tree."""
    return 2.0 * float(remaining_splits) / NODE_SCALE


# -- the model -----------------------------------------------------------------------

def build_core(budget: bool):
    """RecursiveNodeModel, with one more lane after the camera's for the adaptive step. Its step
    concatenates (hidden, node, camera), so only the first layer has to change."""
    model = RecursiveNodeModel()
    if budget:
        model.step_fc1 = nn.Linear(STEP_INPUT_DIM + BUDGET_LANES, HIDDEN_SIZE)
        nn.init.xavier_uniform_(model.step_fc1.weight)
        nn.init.zeros_(model.step_fc1.bias)
    return model


if torch is not None:

    class AdaptiveStep(nn.Module):
        """h_child = f(h_parent, g_local, v_cam, remaining_nodes), and its heads."""

        def __init__(self):
            super().__init__()
            self.core = build_core(budget=True)

        def forward(self, h, g, v, budget):
            """One step: (h_child, axis_logits, t, stop_logit)."""
            h_child = self.core.step(h, g, torch.cat([v, budget], dim=1))
            return h_child, self.core.axis_head(h_child), torch.sigmoid(self.core.t_head(h_child)), \
                self.core.leaf_head(h_child)


def export_step_graph(core, path: Path, budget: bool) -> Path:
    """The frozen section 4 graph. Its structure does not depend on the camera width, so the
    adaptive step only changes the declared shape of `camera_features` and the metadata."""
    import onnx

    proto = build_onnx_model(core, levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES)
    if budget:
        width = CAMERA_FEATURE_DIM + BUDGET_LANES
        for value in proto.graph.input:
            if value.name == ONNX_INPUT_CAMERA_FEATURES:
                value.type.tensor_type.shape.dim[1].dim_value = width
        for entry in proto.metadata_props:
            if entry.key == "camera_features":
                entry.value = str(width)
    path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(proto, str(path))
    return path


# -- training batches ----------------------------------------------------------------

@dataclass
class NodeBatch:
    """Many small trees, one forward pass. Parents are offset per tree, so a gather over the
    whole batch computes what a per-tree pass computes."""
    features: np.ndarray  # (N, 24)
    camera: np.ndarray    # (N, 12) or (N, 13) with the budget lane
    parent: np.ndarray    # (N,) int64, -1 for a root
    axis: np.ndarray      # (N,) int64, the label's axis (0 where no label)
    t: np.ndarray         # (N,) float32
    stop: np.ndarray      # (N,) float32: stop / leaf target
    has_split: np.ndarray # (N,) bool: axis and t are labels here
    decide: np.ndarray    # (N,) bool: the stop target counts here


class _Rows:
    def __init__(self) -> None:
        self.parts: Dict[str, List[np.ndarray]] = {k: [] for k in ("features", "camera", "parent", "axis", "t", "stop",
                                                                   "has_split", "decide")}
        self.offset = 0

    def add(self, recs: np.ndarray, slots: Sequence[int], labels: Mapping[int, Sequence[float]],
            stop: Mapping[int, float], decide: Sequence[int], budgets: Optional[Mapping[int, float]]) -> None:
        """One tree of `slots`, each a node of the walked `recs`, parents first."""
        by_slot = {int(r["slot"]): i for i, r in enumerate(recs)}
        row_of = {s: i for i, s in enumerate(slots)}
        picked = recs[[by_slot[s] for s in slots]]
        n = len(slots)
        camera = picked["camera"].astype(np.float32)
        if budgets is not None:
            lane = np.array([budgets[s] for s in slots], np.float32).reshape(-1, 1)
            camera = np.concatenate([camera, lane], axis=1)
        axis = np.zeros(n, np.int64)
        t = np.zeros(n, np.float32)
        has_split = np.zeros(n, bool)
        for i, s in enumerate(slots):
            if s in labels:
                axis[i], t[i], has_split[i] = int(labels[s][3]), float(labels[s][4]), True
        parent = np.array([ROOT_PARENT_INDEX if s == 0 else row_of[(s - 1) // 2] + self.offset for s in slots], np.int64)
        self.parts["features"].append(picked["features"].astype(np.float32))
        self.parts["camera"].append(camera)
        self.parts["parent"].append(parent)
        self.parts["axis"].append(axis)
        self.parts["t"].append(t)
        self.parts["stop"].append(np.array([stop.get(s, 0.0) for s in slots], np.float32))
        self.parts["has_split"].append(has_split)
        self.parts["decide"].append(np.array([s in set(decide) for s in slots], bool))
        self.offset += n

    def batch(self) -> NodeBatch:
        return NodeBatch(**{k: np.concatenate(v) for k, v in self.parts.items()})


def _labels_by_view(rows: Sequence[Sequence[float]]) -> Dict[int, Dict[int, Sequence[float]]]:
    out: Dict[int, Dict[int, Sequence[float]]] = {}
    for row in rows:
        out.setdefault(int(row[0]), {})[int(row[1])] = row
    return out


def fixed_batch(walked: Mapping[int, np.ndarray], rows: Sequence[Sequence[float]], levels: int) -> NodeBatch:
    """Idea 09's training set, from the deep trees: every node of the first `levels` levels of
    splits and their children, with the labeler's leaf flag on all of them."""
    labels = _labels_by_view(rows)
    out = _Rows()
    for view in sorted(walked):
        recs = walked[view]
        slots = sorted(int(r["slot"]) for r in recs if int(r["depth"]) <= levels)
        have = {s for s in labels.get(view, {}) if s < (1 << levels) - 1}
        out.add(recs, slots, {s: labels[view][s] for s in have}, {s: 0.0 if s in have else 1.0 for s in slots}, slots, None)
    return out.batch()


def adaptive_batch(walked: Mapping[int, np.ndarray], rows: Sequence[Sequence[float]],
                   masks_by_cap: Mapping[int, Mapping[int, int]], max_levels: int) -> NodeBatch:
    """One small tree per replay step, per cap: what the tree holds at that step, its frontier
    up for a decision at that step's budget, and the oracle's answer on the frontier."""
    labels = _labels_by_view(rows)
    out = _Rows()
    for cap in sorted(masks_by_cap):
        split_cap = T.splits_for_cap(cap)
        for view in sorted(walked):
            for step in SL.replay(masks_by_cap[cap][view], split_cap, max_levels):
                slots = sorted(step.decided + step.frontier)
                budgets = {s: budget_lane(step.remaining) for s in step.frontier}
                budgets.update({s: budget_lane(b) for s, b in zip(step.decided, step.decided_budgets)})
                stop = {s: 0.0 if s in step.split else 1.0 for s in step.frontier}
                out.add(walked[view], slots, labels.get(view, {}), stop, step.frontier, budgets)
    return out.batch()


def train_step_model(batch: NodeBatch, *, seed: int, epochs: int, out_dir: Path, dataset: Path,
                     budget: bool) -> Dict[str, object]:
    """L = CE(axis) + MSE(t) + BCE(stop): axis and t where a label split exists, the stop head
    where a decision is being made."""
    import torch.nn.functional as F

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(int(seed))
    model = build_core(budget)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    features = torch.from_numpy(batch.features)
    camera = torch.from_numpy(batch.camera)
    parent = torch.from_numpy(batch.parent)
    axis = torch.from_numpy(batch.axis)
    t = torch.from_numpy(batch.t).reshape(-1, 1)
    stop = torch.from_numpy(batch.stop).reshape(-1, 1)
    has_split = torch.from_numpy(batch.has_split)
    decide = torch.from_numpy(batch.decide)
    if not bool(has_split.any()):
        raise ValueError("the label trees hold no split: nothing to train on")

    first = last = float("nan")
    for epoch in range(int(epochs)):
        logits, offset, leaf, _ = batched_recursive_forward(model, features, camera, parent, levels=DEFAULT_LEVELS)
        loss = (F.cross_entropy(logits[has_split], axis[has_split]) + F.mse_loss(offset[has_split], t[has_split])
                + F.binary_cross_entropy(leaf[decide], stop[decide]))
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
    onnx_path = export_step_graph(model, out_dir / "model.onnx", budget)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(onnx_path), "seed": int(seed), "epochs": int(epochs), "first_loss": first, "final_loss": last,
            "rows": int(len(batch.parent)), "stop_rate": float(batch.stop[batch.decide].mean())}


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

    def run(self, records: np.ndarray, budgets: Optional[np.ndarray] = None):
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        lanes = records["camera"].astype(np.float32)
        if budgets is not None:
            lanes = np.concatenate([lanes, np.asarray(budgets, np.float32).reshape(-1, 1)], axis=1)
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


def decode_split(logits: np.ndarray, t: float, node: int) -> T.TreeNode:
    """RecursivePredictor::StepLevel's reading: argmax with ties to the lowest axis, t clamped."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t)):
        raise ValueError("the step graph emitted a non-finite value")
    return T.TreeNode(int(node), int(np.argmax(logits)), float(min(max(float(t), 0.0), 1.0)))


def pick_split(frontier: Sequence[Tuple[int, float]]) -> Optional[int]:
    """Best-first by stop score: the row of the lowest stop probability, ties to the first
    listed, or None when even that one says stop."""
    best: Optional[Tuple[int, float]] = None
    for row, stop in frontier:
        if not np.isfinite(stop):
            raise ValueError("the step graph emitted a non-finite stop score")
        if best is None or stop < best[1]:
            best = (row, stop)
    return best[0] if best is not None and best[1] < STOP_THRESHOLD else None


def expand_views(view_ids: Sequence[int], step: StepSession, node_cap: int, max_levels: int, walk: T.Walk,
                 tag: str) -> Dict[int, List[T.TreeNode]]:
    """Best-first expansion of many views: per step one walk and one graph run per view. A node's
    budget lane keeps the value it was decided at, so a parent's hidden state does not change
    as the budget falls. A split the resolver refuses still spends its budget and has no children."""
    split_cap = T.splits_for_cap(node_cap)
    limit = (1 << max_levels) - 1
    trees: Dict[int, Dict[int, T.TreeNode]] = {int(v): {} for v in view_ids}
    decided_at: Dict[int, Dict[int, int]] = {int(v): {} for v in view_ids}
    active = sorted(trees)
    round_no = 0
    while active:
        active = [v for v in active if len(trees[v]) < split_cap]
        if not active:
            break
        rows = T.trees_to_rows({v: list(trees[v].values()) for v in active}, fill_empty=False)
        nodes = walk(rows, active, f"{tag}_step{round_no}")
        still = []
        for view in active:
            records = nodes[view]
            remaining = split_cap - len(trees[view])
            slots = [int(r["slot"]) for r in records]
            frontier = [i for i, s in enumerate(slots) if s < limit and s not in trees[view]]
            if not frontier:
                continue
            budgets = np.array([budget_lane(decided_at[view].get(s, remaining)) for s in slots], np.float32)
            logits, t, stop = step.run(records, budgets)
            row = pick_split([(i, float(stop[i])) for i in frontier])
            if row is None:
                continue
            trees[view][slots[row]] = decode_split(logits[row], float(t[row]), slots[row])
            decided_at[view][slots[row]] = remaining
            still.append(view)
        active = still
        round_no += 1
    return {v: [t[k] for k in sorted(t)] for v, t in trees.items()}


def expand(view: int, step: StepSession, node_cap: int, max_levels: int, walk: T.Walk) -> List[T.TreeNode]:
    """One view's tree. The plan's `view` is the dataset's view id here, because the geometry
    that needs the pose lives in x39_adaptive_tree."""
    return expand_views([view], step, node_cap, max_levels, walk, f"view{view}")[int(view)]


def predict_fixed(view_ids: Sequence[int], step: StepSession, levels: int, walk: T.Walk,
                  tag: str) -> Dict[int, List[T.TreeNode]]:
    """Idea 09's rollout: level by level, every node decided once, its leaf head stops a node."""
    trees: Dict[int, Dict[int, T.TreeNode]] = {int(v): {} for v in view_ids}
    for level in range(int(levels)):
        rows = T.trees_to_rows({v: list(t.values()) for v, t in trees.items()}, fill_empty=False)
        nodes = walk(rows, list(trees), f"{tag}_level{level}")
        for view, decided in trees.items():
            records = nodes[view]
            frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level and int(rec["slot"]) not in decided]
            if not frontier:
                continue
            logits, t, leaf = step.run(records)
            for i in frontier:
                if not np.isfinite(leaf[i]):
                    raise ValueError("the step graph emitted a non-finite value")
                if leaf[i] < LEAF_THRESHOLD:
                    slot = int(records[i]["slot"])
                    decided[slot] = decode_split(logits[i], float(t[i]), slot)
    return {v: [t[k] for k in sorted(t)] for v, t in trees.items()}
