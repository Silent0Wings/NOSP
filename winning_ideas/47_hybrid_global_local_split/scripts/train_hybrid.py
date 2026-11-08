"""
Idea 47: the config (configs/hybrid.json), the choice of the fixed root, and the trees of every arm.

The root is the sweep candidate with the lowest pooled measured cost over the training views: each
view's root cost vector (the 153 candidates nosp_hier_datagen traced for that view) is summed over
those views only, and the held-out views are never read.

The model below the root is idea 09's recipe unchanged: train_recursive_predictor.py, given the label
trees of hgl_label_below_root. The rollout is idea 09's too (CONTRACT.md section 4.1): a child's
features come from the plane applied at its parent, resolved by x38_family_tree. An arm with a given
root starts at level 1 and its model never decides the root.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`, with `node` the
label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the h < 0 side). This idea only
uses the axis family (id 0), whose params are {axis, t, 0, 0}.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
from nosp_hier_schema import HIER_CANDIDATE_COUNT, load_hier_dataset  # type: ignore # noqa: E402
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, NODE_FEATURE_DIM, ONNX_INPUT_CAMERA_FEATURES,  # type: ignore # noqa: E402
                                         ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX, ONNX_OUTPUT_AXIS_LOGITS,
                                         ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET, ROOT_PARENT_INDEX)

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "hybrid.json"
ROOT_TOOL = "hgl_label_below_root.exe"
TREE_TOOL = "x38_family_tree.exe"  # features (the walk), parity
AXIS_LABELS = "nosp_hier_datagen.exe"
AXIS_FAMILY = 0
ARMS = ("H0", "H1", "H2", "heuristic")
LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel
HEURISTIC_T = 0.5     # nosp_recursive_eval's model-free reference: the longest axis, at its middle
EXTENT_LANES = (3, 6)  # CONTRACT.md section 3.3: the node box's extents / scene radius

Row = List[float]

#: Mirror of NodeRecord in x38_family_tree.cpp (playground idea 38).
NODE_MAGIC = b"NOSPX38N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (NODE_FEATURE_DIM,)), ("camera", "<f4", (CAMERA_FEATURE_DIM,))])
assert NODE_RECORD.itemsize == 176


class TreeMismatch(ValueError):
    """A label file or a tool's output disagrees with what this flow reads."""


@dataclass(frozen=True)
class Config:
    levels: int
    label_depth: int
    split_seed: int
    sweep_steps: int
    max_ratio_vs_node_wise: float
    below_ratio_vs_heuristic: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if tuple(raw["arms"]) != ARMS or raw["gate_arm"] != "H1":
        raise ValueError(f"{path}: arms {raw['arms']}, gate arm {raw['gate_arm']}: the plan declares {ARMS} and gates H1")
    levels, label_depth = int(raw["levels"]), int(raw["label_depth"])
    if not 2 <= levels <= label_depth <= 3:
        raise ValueError(f"{path}: levels {levels}, label depth {label_depth}: a root and a level below it, within what "
                         "the labeler and nosp_pred_eval hold (depth 3, heap nodes 0..6)")
    steps = int(raw["sweep_steps"])
    if 3 * (steps + 1) != HIER_CANDIDATE_COUNT:
        raise ValueError(f"{path}: sweep_steps {steps} is not the frozen {HIER_CANDIDATE_COUNT}-candidate grid")
    return Config(levels, label_depth, int(raw["split"]["seed"]), steps, float(raw["gate"]["max_ratio_vs_node_wise"]),
                  float(raw["gate"]["below_ratio_vs_heuristic"]))


# -- the fixed root ---------------------------------------------------------------------

@dataclass(frozen=True)
class FixedRoot:
    candidate: int  # index in the frozen sweep grid
    axis: int
    t: float        # the grid's float32 value, exact in a double, so it reaches the tools unchanged


def fixed_root_of(candidate: int, sweep_steps: int) -> FixedRoot:
    """The grid of OptimalSliceEvaluator::GenerateCandidateGrid: axis major, then offset i / steps."""
    per_axis = int(sweep_steps) + 1
    if not 0 <= int(candidate) < 3 * per_axis:
        raise ValueError(f"candidate {candidate} is outside the {3 * per_axis}-candidate grid")
    axis, step = divmod(int(candidate), per_axis)
    return FixedRoot(int(candidate), axis, float(np.float32(step) / np.float32(sweep_steps)))


def root_cost_vectors(hier: Path, view_ids: Sequence[int]) -> Dict[int, np.ndarray]:
    """{view: its root's measured sweep costs}, for `view_ids` only. A view whose root is a leaf has
    no sweep to read."""
    _, views, nodes = load_hier_dataset(hier)
    out: Dict[int, np.ndarray] = {}
    for v in (int(view) for view in view_ids):
        root = nodes[int(views[v]["firstNodeIndex"])]
        if int(root["isLeaf"]):
            raise TreeMismatch(f"{Path(hier).name} view {v}: the root is a leaf, so it has no measured candidates")
        out[v] = np.asarray(root["costVector"], np.float64)
    return out


def select_fixed_root(costs: Mapping[int, np.ndarray], train_views: Sequence[int], sweep_steps: int) -> Tuple[FixedRoot, float]:
    """(the lowest pooled candidate over `train_views`, its pooled cost). Nothing else is read. A
    rejected candidate is +inf on a view, so its pool can never win; a tie takes the lowest index,
    the sweep's own rule (lowest axis, then lowest offset)."""
    views = [int(v) for v in train_views]
    if not views:
        raise ValueError("no training views to choose a root on")
    pooled = np.sum([costs[v] for v in views], axis=0)
    if not np.any(np.isfinite(pooled)):
        raise TreeMismatch("every candidate is rejected on some training view")
    candidate = int(np.argmin(pooled))
    return fixed_root_of(candidate, sweep_steps), float(pooled[candidate])


def root_regret(costs: Mapping[int, np.ndarray], root: FixedRoot, views: Sequence[int]) -> float:
    """Pooled cost of the fixed candidate / pooled cost of each view's own cheapest candidate: what
    the sweep says a per-view root is worth on `views`. Reported only."""
    fixed = sum(float(costs[int(v)][root.candidate]) for v in views)
    own = sum(float(np.min(costs[int(v)])) for v in views)
    return fixed / own


def check_label_roots(hier: Path, root: FixedRoot) -> int:
    """Plan Stage 3 Item 1, on the written file: the root is the fixed plane on every view, with the
    same triangles. Returns the view count."""
    _, views, nodes = load_hier_dataset(hier)
    first = nodes[views["firstNodeIndex"].astype(np.int64)]
    if (first["axis"] != root.axis).any() or (first["t"] != np.float32(root.t)).any() or first["isLeaf"].any():
        raise TreeMismatch(f"{Path(hier).name}: a root is not axis {root.axis}, t {root.t}")
    if len(set(first["triCount"].tolist())) != 1:
        raise TreeMismatch(f"{Path(hier).name}: the roots do not hold the same triangles")
    return len(views)


# -- trees ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Split:
    """One split: label heap index and axis-family params."""
    node: int
    axis: int
    t: float


def tree_rows(view: int, splits: Iterable[Split]) -> List[Row]:
    """A view's contract rows. nosp_pred_eval scores only views that have rows, so a tree with no
    split gets a row whose plane is refused: the view counts as the SAH tree and as degenerate."""
    ordered = sorted(splits, key=lambda s: s.node)
    if not ordered:
        return [[int(view), 0, AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]
    return [[int(view), s.node, AXIS_FAMILY, float(s.axis), float(s.t), 0.0, 0.0] for s in ordered]


def rows_of(trees: Mapping[int, Sequence[Split]]) -> List[Row]:
    rows: List[Row] = []
    for view in sorted(trees):
        rows += tree_rows(view, trees[view])
    return rows


def label_root_splits(hier: Path, view_ids: Sequence[int]) -> Dict[int, Optional[Split]]:
    """Each view's own label root, for arm H2. None where the labeler left the root a leaf."""
    _, views, nodes = load_hier_dataset(hier)
    out: Dict[int, Optional[Split]] = {}
    for v in view_ids:
        root = nodes[int(views[int(v)]["firstNodeIndex"])]
        out[int(v)] = None if int(root["isLeaf"]) else Split(0, int(root["axis"]), float(root["t"]))
    return out


def write_rows(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Rows only the tools read. Fingerprints are for nosp_pred_eval, which scores with its own CSV."""
    po.write_predictions_csv(path, "tree", rows, onnx=Path("none"), model_sha256="walk", train_sha256="walk",
                             eval_sha256="walk")


def read_node_records(path: Path) -> np.ndarray:
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:8] != NODE_MAGIC:
        raise TreeMismatch(f"{path}: not an x38_family_tree file")
    version, record_size = np.frombuffer(raw, "<u4", 2, 8)
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    if version != NODE_VERSION or record_size != NODE_RECORD.itemsize:
        raise TreeMismatch(f"{path}: version {version}, record size {record_size}; "
                           f"this flow reads version {NODE_VERSION}, size {NODE_RECORD.itemsize}")
    if len(raw) != 24 + count * NODE_RECORD.itemsize:
        raise TreeMismatch(f"{path}: {len(raw)} bytes do not hold {count} records")
    return np.frombuffer(raw, NODE_RECORD, count, 24)


#: walk(rows, view_ids, tag) -> {view: its node records, root first}.
Walk = Callable[[Sequence[Sequence[float]], Sequence[int], str], Dict[int, np.ndarray]]


def tree_walker(exe: Path, dataset: Path, work_dir: Path) -> Walk:
    """Every view of `view_ids` is present, since a view without rows still has a root."""
    work_dir.mkdir(parents=True, exist_ok=True)

    def walk(rows: Sequence[Sequence[float]], view_ids: Sequence[int], tag: str) -> Dict[int, np.ndarray]:
        csv_path = work_dir / f"{tag}_rows.csv"
        views = work_dir / f"{tag}_views.txt"
        out = work_dir / f"{tag}_nodes.bin"
        write_rows(csv_path, rows)
        views.write_text("".join(f"{int(v)}\n" for v in view_ids), encoding="utf-8")
        fc.run([exe, "features", "--dataset", dataset, "--rows", csv_path, "--views", views, "--out", out],
               log=work_dir / f"{tag}.log")
        records = read_node_records(out).copy()
        out.unlink()
        return {int(v): records[records["view"] == int(v)] for v in view_ids}

    return walk


def leaves_cover_root(records: np.ndarray) -> bool:
    """Plan Stage 3 Item 1, on a walked tree: the nodes with no child hold exactly the root's triangles."""
    parents = {int(p) for p in records["parentRow"]}
    leaves = [int(rec["triCount"]) for row, rec in enumerate(records) if row not in parents]
    return sum(leaves) == int(records["triCount"][0])


# -- what picks a node's split ------------------------------------------------------------

#: choose(records of a view, frontier rows) -> {row: its split, or None for no split}.
Chooser = Callable[[np.ndarray, Sequence[int]], Mapping[int, Optional[Split]]]


class StepSession:
    """One exported step graph, loaded once. Rows beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.batch = int({i.name: i.shape for i in self.session.get_inputs()}[ONNX_INPUT_NODE_FEATURES][0])

    def run(self, records: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(axis logits, t, leaf), one row per record."""
        n = len(records)
        if n > self.batch:
            raise ValueError(f"{n} tree rows do not fit the graph's static batch {self.batch}")
        features = np.zeros((self.batch, NODE_FEATURE_DIM), np.float32)
        camera = np.zeros((self.batch, CAMERA_FEATURE_DIM), np.float32)
        parents = np.full(self.batch, ROOT_PARENT_INDEX, np.int64)
        features[:n] = records["features"]
        camera[:n] = records["camera"]
        parents[:n] = records["parentRow"]
        out = self.session.run([ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF],
                               {ONNX_INPUT_NODE_FEATURES: features, ONNX_INPUT_CAMERA_FEATURES: camera,
                                ONNX_INPUT_PARENT_INDEX: parents})
        return out[0][:n], out[1].reshape(-1)[:n], out[2].reshape(-1)[:n]


def decode_split(logits: np.ndarray, t: float, leaf: float, node: int) -> Optional[Split]:
    """RecursivePredictor::StepLevel's reading: None when the leaf head stops the node, else argmax
    with ties to the lowest axis and t clamped."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t) and np.isfinite(leaf)):
        raise ValueError("the step graph emitted a non-finite value")
    if leaf >= LEAF_THRESHOLD:
        return None
    return Split(int(node), int(np.argmax(logits)), float(min(max(float(t), 0.0), 1.0)))


def model_chooser(step: StepSession) -> Chooser:
    def choose(records: np.ndarray, frontier: Sequence[int]) -> Dict[int, Optional[Split]]:
        logits, t, leaf = step.run(records)
        return {i: decode_split(logits[i], float(t[i]), float(leaf[i]), int(records[i]["slot"])) for i in frontier}
    return choose


def heuristic_chooser(records: np.ndarray, frontier: Sequence[int]) -> Dict[int, Optional[Split]]:
    """nosp_recursive_eval's reference: the longest axis of the node's tight box, t = 0.5, ties to
    the lowest axis. The extents come from the walk's own feature lanes, so the rule costs no model."""
    low, high = EXTENT_LANES
    return {i: Split(int(records[i]["slot"]), int(np.argmax(records[i]["features"][low:high])), HEURISTIC_T)
            for i in frontier}


def rollout(view_ids: Sequence[int], choose: Chooser, levels: int, walk: Walk, tag: str,
            roots: Optional[Mapping[int, Optional[Split]]] = None) -> Dict[int, List[Split]]:
    """Every view's tree, one walk and one choice per level. With `roots` the root is given and the
    chooser never sees it; a view whose given root is None has no tree. A refused plane creates no
    children, and it stays in the rows: nosp_pred_eval counts it as degenerate and builds SAH there."""
    views = [int(v) for v in view_ids]
    splits: Dict[int, List[Split]] = {v: [] for v in views}
    stopped = set()
    if roots is not None:
        for view in views:
            if roots[view] is None:
                stopped.add(view)
            else:
                splits[view].append(roots[view])

    for level in range(1 if roots is not None else 0, int(levels)):
        rows = rows_of({v: s for v, s in splits.items() if s})
        walked = walk(rows, views, f"{tag}_level{level}")
        for view, records in walked.items():
            if view in stopped:
                continue
            frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level and not int(rec["refused"])]
            if frontier:
                splits[view] += [s for s in choose(records, frontier).values() if s is not None]
    return splits


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))
