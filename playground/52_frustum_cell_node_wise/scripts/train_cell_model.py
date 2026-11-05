"""
Idea 52: the two models of the model stage and their rollouts.

    plane model  idea 09's RecursiveNodeModel with its loss and its full-batch Adam loop
                 (tools/training/train_recursive_predictor.py). It gives the view its axis tree,
                 rolled out level by level on planes x39_adaptive_tree resolves (CONTRACT.md 4.1).
    depth model  this idea's own step, applied level by level to one cell:
                     h_next = tanh(W [h, cell, level]),  p_stop = sigmoid(w h_next)
                 starting from h = 0. The cell stops at the first level whose p_stop >= 0.5, or at
                 the ladder's top. Input: the view's 12 frozen camera lanes, the tile and the slice
                 of the cell, the level. Trained on the measured cheapest depth of each cell on the
                 plane model's own training-view trees, one stop decision per level walked.

Training is teacher-forced on the label trees for planes and on the measured depth for stops.
Only the deployed ONNX graphs run on held-out views.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402  (puts tools/training on sys.path)
import cell_tool as T  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
from nosp_train.models_recursive import (DEFAULT_LEVELS, DEFAULT_MAX_NODES, NODE_FEATURE_DIM,  # type: ignore # noqa: E402
                                         ONNX_INPUT_CAMERA_FEATURES, ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX,
                                         ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET,
                                         ROOT_PARENT_INDEX, build_onnx_model)

try:
    import torch
    from nosp_train.models_recursive import RecursiveNodeModel, batched_recursive_forward  # type: ignore
    from torch import nn
except ImportError:  # the flow's train stage turns this into Incomplete
    torch = None

LEARNING_RATE = 1e-3  # train_recursive_predictor's default
LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel
STOP_THRESHOLD = 0.5  # the same reading, for the depth model's stop
CAMERA_LANES = 12
CELL_LANES = 3        # tile x, tile y, slice, each the cell's centre in [0, 1]
DEPTH_INPUT = CAMERA_LANES + CELL_LANES + 1  # and the level
DEPTH_HIDDEN = 32
DEPTH_OPSET = 13

#: Mirror of NodeRecord in playground/39_recursive_node_wise_adaptive_depth/cpp/src/tools/x39_adaptive_tree.cpp.
NODE_MAGIC = b"NOSPX39N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (24,)), ("camera", "<f4", (12,))])
assert NODE_RECORD.itemsize == 176

Walk = Callable[[Sequence[Sequence[float]], Sequence[int], str], Dict[int, np.ndarray]]


# -- walking trees through idea 39's tool ----------------------------------------------------

def read_node_records(path: Path) -> np.ndarray:
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:8] != NODE_MAGIC:
        raise T.TableMismatch(f"{path}: not an x39_adaptive_tree features file")
    version, record_size = np.frombuffer(raw, "<u4", 2, 8)
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    if version != NODE_VERSION or record_size != NODE_RECORD.itemsize or len(raw) != 24 + count * NODE_RECORD.itemsize:
        raise T.TableMismatch(f"{path}: version {version}, record size {record_size}, {len(raw)} bytes: "
                              f"this flow reads version {NODE_VERSION}, size {NODE_RECORD.itemsize}")
    return np.frombuffer(raw, NODE_RECORD, count, 24)


def write_rows(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Rows only the tools read: no model is claimed for them."""
    po.write_predictions_csv(path, "tree", rows, onnx=Path("none"), model_sha256="walk", train_sha256="walk", eval_sha256="walk")


def tree_walker(exe: Path, dataset: Path, work_dir: Path) -> Walk:
    """walk(rows, view_ids, tag) -> {view: its node records, root first}. A view without rows
    still has a root."""
    work_dir.mkdir(parents=True, exist_ok=True)

    def walk(rows: Sequence[Sequence[float]], view_ids: Sequence[int], tag: str) -> Dict[int, np.ndarray]:
        csv_path, views, out = work_dir / f"{tag}_rows.csv", work_dir / f"{tag}_views.txt", work_dir / f"{tag}_nodes.bin"
        write_rows(csv_path, rows)
        views.write_text("".join(f"{int(v)}\n" for v in view_ids), encoding="utf-8")
        fc.run([exe, "features", "--dataset", dataset, "--rows", csv_path, "--views", views, "--out", out],
               log=work_dir / f"{tag}.log")
        records = read_node_records(out)
        return {int(v): records[records["view"] == int(v)] for v in view_ids}

    return walk


# -- the plane model ------------------------------------------------------------------------

@dataclass
class PlaneBatch:
    """Many small trees, one forward pass; parents offset per tree."""
    features: np.ndarray
    camera: np.ndarray
    parent: np.ndarray
    axis: np.ndarray
    t: np.ndarray
    leaf: np.ndarray
    has_split: np.ndarray


def plane_batch(walked: Mapping[int, np.ndarray], rows: Sequence[Sequence[float]], levels: int) -> PlaneBatch:
    """Idea 09's training set: every node of the first `levels` levels of splits and their children."""
    labels: Dict[int, Dict[int, Sequence[float]]] = {}
    for row in rows:
        labels.setdefault(int(row[0]), {})[int(row[1])] = row
    parts: Dict[str, List[np.ndarray]] = {k: [] for k in ("features", "camera", "parent", "axis", "t", "leaf", "has_split")}
    offset = 0
    for view in sorted(walked):
        recs = walked[view]
        picked = recs[[int(r["depth"]) <= levels for r in recs]]
        slots = [int(s) for s in picked["slot"]]
        row_of = {s: i for i, s in enumerate(slots)}
        have = labels.get(view, {})
        axis, t, has_split = np.zeros(len(slots), np.int64), np.zeros(len(slots), np.float32), np.zeros(len(slots), bool)
        for i, s in enumerate(slots):
            if s in have and s < (1 << levels) - 1:
                axis[i], t[i], has_split[i] = int(have[s][3]), float(have[s][4]), True
        parts["features"].append(picked["features"].astype(np.float32))
        parts["camera"].append(picked["camera"].astype(np.float32))
        parts["parent"].append(np.array([ROOT_PARENT_INDEX if s == 0 else row_of[(s - 1) // 2] + offset for s in slots], np.int64))
        parts["axis"].append(axis)
        parts["t"].append(t)
        parts["leaf"].append((~has_split).astype(np.float32))
        parts["has_split"].append(has_split)
        offset += len(slots)
    return PlaneBatch(**{k: np.concatenate(v) for k, v in parts.items()})


def train_plane_model(batch: PlaneBatch, *, seed: int, epochs: int, out_dir: Path, dataset: Path) -> Dict[str, object]:
    """L = CE(axis) + MSE(t) + BCE(leaf), idea 09's loss."""
    import onnx
    import torch.nn.functional as F
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(int(seed))
    model = RecursiveNodeModel()
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    features, camera = torch.from_numpy(batch.features), torch.from_numpy(batch.camera)
    parent, axis = torch.from_numpy(batch.parent), torch.from_numpy(batch.axis)
    t, leaf = torch.from_numpy(batch.t).reshape(-1, 1), torch.from_numpy(batch.leaf).reshape(-1, 1)
    has_split = torch.from_numpy(batch.has_split)
    if not bool(has_split.any()):
        raise ValueError("the label trees hold no split: nothing to train on")
    first = last = float("nan")
    for epoch in range(int(epochs)):
        logits, offset, is_leaf, _ = batched_recursive_forward(model, features, camera, parent, levels=DEFAULT_LEVELS)
        loss = F.cross_entropy(logits[has_split], axis[has_split]) + F.mse_loss(offset[has_split], t[has_split]) + F.binary_cross_entropy(is_leaf, leaf)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        last = float(loss.detach())
        first = last if epoch == 0 else first
    model.eval()
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt = out_dir / "plane_model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "plane_model.onnx"
    onnx.save(build_onnx_model(model, levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES), str(onnx_path))
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(onnx_path), "first_loss": first, "final_loss": last, "rows": int(len(batch.parent))}


class PlaneSession:
    """One exported step graph, loaded once. Rows beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.batch = int({i.name: i.shape for i in self.session.get_inputs()}[ONNX_INPUT_NODE_FEATURES][0])

    def run(self, records: np.ndarray):
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        features = np.zeros((self.batch, NODE_FEATURE_DIM), np.float32)
        features[:n] = records["features"]
        parents = np.full(self.batch, ROOT_PARENT_INDEX, np.int64)
        parents[:n] = records["parentRow"]
        camera = np.zeros((self.batch, CAMERA_LANES), np.float32)
        camera[:n] = records["camera"]
        out = self.session.run([ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF],
                               {ONNX_INPUT_NODE_FEATURES: features, ONNX_INPUT_CAMERA_FEATURES: camera,
                                ONNX_INPUT_PARENT_INDEX: parents})
        return out[0], out[1].reshape(-1), out[2].reshape(-1)


def predict_planes(view_ids: Sequence[int], step: PlaneSession, levels: int, walk: Walk, tag: str) -> List[T.Row]:
    """Idea 09's rollout: level by level, every node decided once, its leaf head stops a node.
    Returns tree rows. A view whose root stops has no row, so all its rungs are the SAH tree."""
    trees: Dict[int, Dict[int, T.Row]] = {int(v): {} for v in view_ids}

    def as_rows() -> List[T.Row]:
        return [trees[v][s] for v in sorted(trees) for s in sorted(trees[v])]

    for level in range(int(levels)):
        nodes = walk(as_rows(), list(trees), f"{tag}_level{level}")
        for view, decided in trees.items():
            records = nodes[view]
            frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level and int(rec["slot"]) not in decided]
            if not frontier:
                continue
            logits, t, leaf = step.run(records)
            for i in frontier:
                if not (np.isfinite(leaf[i]) and np.isfinite(t[i]) and np.all(np.isfinite(logits[i]))):
                    raise ValueError("the step graph emitted a non-finite value")
                if leaf[i] < LEAF_THRESHOLD:
                    slot = int(records[i]["slot"])
                    decided[slot] = [int(view), slot, T.AXIS_FAMILY, float(int(np.argmax(logits[i]))),
                                     float(min(max(float(t[i]), 0.0), 1.0)), 0.0, 0.0]
    return as_rows()


# -- the depth model ------------------------------------------------------------------------

def cell_lanes(tiles: int, slices: int) -> np.ndarray:
    """(cells, 3): each cell's tile x, tile y and slice as its centre in [0, 1], by cell id."""
    out = np.zeros((tiles * tiles * slices, CELL_LANES), np.float32)
    for ty in range(tiles):
        for tx in range(tiles):
            for s in range(slices):
                out[T.cell_index(tx, ty, s, tiles, slices)] = (tx + 0.5) / tiles, (ty + 0.5) / tiles, (s + 0.5) / slices
    return out


def depth_inputs(camera: np.ndarray, tiles: int, slices: int) -> np.ndarray:
    """(views, 12) -> (views, cells, 15): camera lanes and cell lanes; the level comes per step."""
    lanes = cell_lanes(tiles, slices)
    views, cells = camera.shape[0], lanes.shape[0]
    return np.concatenate([np.repeat(camera[:, None, :].astype(np.float32), cells, axis=1),
                           np.broadcast_to(lanes, (views, cells, CELL_LANES))], axis=2)


def stop_targets(depth: np.ndarray, levels: int) -> Tuple[np.ndarray, np.ndarray]:
    """(n,) measured best depths -> (n, levels) stop targets and walked mask. A cell walks down to
    its depth: every level before it says go on, its own level says stop. Top-depth cells never stop."""
    level = np.arange(levels)[None, :]
    best = np.asarray(depth)[:, None]
    return (level == best).astype(np.float32), level <= best


if torch is not None:

    class DepthStep(nn.Module):
        """h_next = tanh(W [h, cell, level]), p_stop = sigmoid(w h_next)."""

        def __init__(self):
            super().__init__()
            self.step = nn.Linear(DEPTH_HIDDEN + DEPTH_INPUT, DEPTH_HIDDEN)
            self.stop = nn.Linear(DEPTH_HIDDEN, 1)

        def forward(self, hidden, cell):
            h_next = torch.tanh(self.step(torch.cat([hidden, cell], dim=1)))
            return h_next, torch.sigmoid(self.stop(h_next))


def _with_level(cells: np.ndarray, level: int, levels: int) -> np.ndarray:
    return np.concatenate([cells, np.full((len(cells), 1), level / float(levels), np.float32)], axis=1)


def train_depth_model(cells: np.ndarray, depth: np.ndarray, *, levels: int, seed: int, epochs: int, out_dir: Path, dataset: Path) -> Dict[str, object]:
    """Full-batch Adam on BCE over the walked levels of the given cells."""
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    if len(cells) == 0:
        raise ValueError("no cell where depth changes the cost: nothing to train on")
    torch.manual_seed(int(seed))
    model = DepthStep()
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    target, walked = (torch.from_numpy(x) for x in stop_targets(depth, levels))
    steps = [torch.from_numpy(_with_level(cells, level, levels)) for level in range(levels)]
    first = last = float("nan")
    for epoch in range(int(epochs)):
        hidden = torch.zeros(len(cells), DEPTH_HIDDEN)
        loss = torch.zeros(())
        for level in range(levels):
            hidden, stop = model(hidden, steps[level])
            mask = walked[:, level]
            if bool(mask.any()):
                loss = loss + torch.nn.functional.binary_cross_entropy(stop[mask, 0], target[mask, level])
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        last = float(loss.detach())
        first = last if epoch == 0 else first
    model.eval()
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt = out_dir / "depth_model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "depth_model.onnx"
    export_depth_graph(model, onnx_path)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    return {"onnx": str(onnx_path), "first_loss": first, "final_loss": last, "rows": int(len(cells)),
            "stop_rate": float((depth < levels).mean())}


def export_depth_graph(model, path: Path) -> Path:
    """One step as a plain ONNX graph, built by hand as models_recursive builds its own: the
    rollout runs it once per level, so what runs is what is scored."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    def tensor(name: str, param) -> str:
        inits.append(numpy_helper.from_array(param.detach().cpu().numpy().astype(np.float32), name=name))
        return name

    inits: List = []
    nodes = [
        helper.make_node("Concat", ["hidden", "cell"], ["joined"], axis=1),
        helper.make_node("Gemm", ["joined", tensor("step_w", model.step.weight), tensor("step_b", model.step.bias)], ["step_out"], transB=1),
        helper.make_node("Tanh", ["step_out"], ["hidden_next"]),
        helper.make_node("Gemm", ["hidden_next", tensor("stop_w", model.stop.weight), tensor("stop_b", model.stop.bias)], ["stop_logit"], transB=1),
        helper.make_node("Sigmoid", ["stop_logit"], ["stop"]),
    ]
    graph = helper.make_graph(
        nodes, "fcn_depth_step",
        [helper.make_tensor_value_info("hidden", TensorProto.FLOAT, ["n", DEPTH_HIDDEN]),
         helper.make_tensor_value_info("cell", TensorProto.FLOAT, ["n", DEPTH_INPUT])],
        [helper.make_tensor_value_info("hidden_next", TensorProto.FLOAT, ["n", DEPTH_HIDDEN]),
         helper.make_tensor_value_info("stop", TensorProto.FLOAT, ["n", 1])],
        inits)
    proto = helper.make_model(graph, opset_imports=[helper.make_opsetid("", DEPTH_OPSET)])
    proto.ir_version = min(proto.ir_version, 8)
    onnx.checker.check_model(proto)
    path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(proto, str(path))
    return path


def first_stop(stops: np.ndarray, levels: int) -> np.ndarray:
    """(n, levels) stop probabilities -> (n,) depths: the first level at or over the threshold,
    the ladder's top when none is."""
    if not np.all(np.isfinite(stops)):
        raise ValueError("the depth graph emitted a non-finite value")
    fired = stops >= STOP_THRESHOLD
    return np.where(fired.any(axis=1), fired.argmax(axis=1), levels)


def predict_depths(onnx_path: Path, inputs: np.ndarray, levels: int) -> np.ndarray:
    """(views, cells, 15) -> (views, cells) depths, from the deployed graph."""
    import onnxruntime as ort

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    views, cells = inputs.shape[0], inputs.shape[1]
    flat = inputs.reshape(views * cells, -1)
    hidden = np.zeros((len(flat), DEPTH_HIDDEN), np.float32)
    stops = np.zeros((len(flat), levels), np.float32)
    for level in range(levels):
        hidden, stop = session.run(["hidden_next", "stop"], {"hidden": hidden, "cell": _with_level(flat, level, levels)})
        stops[:, level] = stop[:, 0]
    return first_stop(stops, levels).reshape(views, cells)
