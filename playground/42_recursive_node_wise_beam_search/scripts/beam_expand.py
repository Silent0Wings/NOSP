"""
Idea 42: the config (configs/beam.json), the beam over idea 09's step graph, and the two ways to
choose a tree from it.

A node's candidates are its top-k axes, by the graph's logits, at the graph's one predicted t: the
frozen graph has three axis logits, one t head and one leaf head (CONTRACT.md section 4). A node the
leaf head stops has no candidates, at every k, because that is what the greedy reading does with it.
A child's features depend on its parent's plane, so every level is walked through x38_family_tree
before the graph sees it.

Trees are enumerated in rank order, so a view's first tree is always the greedy tree, and the trees
of a narrower beam are exactly those whose ranks all stay below its width.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`, with `node`
the label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the h < 0 side). This idea
only uses the axis family (id 0), whose params are {axis, t, 0, 0}.
"""
from __future__ import annotations

import itertools
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
from nosp_train.models_recursive import (CAMERA_FEATURE_DIM, NODE_FEATURE_DIM, ONNX_INPUT_CAMERA_FEATURES,  # type: ignore # noqa: E402
                                         ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_PARENT_INDEX, ONNX_OUTPUT_AXIS_LOGITS,
                                         ONNX_OUTPUT_IS_LEAF, ONNX_OUTPUT_T_OFFSET, ROOT_PARENT_INDEX)

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "beam.json"
TREE_TOOL = "x38_family_tree.exe"
AXIS_LABELS = "nosp_hier_datagen.exe"
AXIS_FAMILY = 0
AXIS_COUNT = 3    # the graph's axis_logits
MAX_LEVELS = 3    # heap nodes 0..6: kFamilyTreeInternalNodes, all nosp_pred_eval tree mode can hold
LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel

Row = List[float]

#: Mirror of NodeRecord in x38_family_tree.cpp (playground idea 38).
NODE_MAGIC = b"NOSPX38N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (NODE_FEATURE_DIM,)), ("camera", "<f4", (CAMERA_FEATURE_DIM,))])
assert NODE_RECORD.itemsize == 176


class TreeMismatch(ValueError):
    """A node file disagrees with what this flow reads."""


@dataclass(frozen=True)
class Config:
    levels: int
    beam_widths: Tuple[int, ...]
    gate_width: int
    split_seed: int
    gate_max_ratio: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    levels = int(raw["levels"])
    if not 1 <= levels <= MAX_LEVELS:
        raise ValueError(f"{path}: levels {levels}: nosp_pred_eval tree mode holds 1 to {MAX_LEVELS} split levels")
    widths = tuple(int(k) for k in raw["beam_widths"])
    if not widths or list(widths) != sorted(set(widths)) or widths[0] < 2 or widths[-1] > AXIS_COUNT:
        raise ValueError(f"{path}: beam_widths {widths}: rising, from 2 to {AXIS_COUNT}, the axes the graph ranks")
    gate_width = int(raw["gate_width"])
    if gate_width != widths[-1]:
        raise ValueError(f"{path}: gate_width {gate_width}: the gate's beam must be the widest one expanded")
    return Config(levels, widths, gate_width, int(raw["split"]["seed"]), float(raw["gate_max_ratio"]))


# -- trees ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Split:
    """One applied split: label heap index, axis-family params, and how the graph ranked it."""
    node: int
    axis: int
    t: float
    rank: int
    log_prob: float


@dataclass(frozen=True)
class Tree:
    """One candidate tree of one view. `refused` counts the splits the tool's walk could not apply."""
    view: int
    splits: Tuple[Split, ...]
    refused: int = 0

    @property
    def max_rank(self) -> int:
        return max((s.rank for s in self.splits), default=0)

    @property
    def mean_log_prob(self) -> float:
        return float(np.mean([s.log_prob for s in self.splits])) if self.splits else 0.0


def candidate_count(k: int, levels: int) -> int:
    """The declared formula: the most trees a view can have. A node has k candidates and two
    independent subtrees below each, so N(0) = 1 and N(L) = k * N(L-1)^2. At depth 2 that is k^3,
    the plan's 27 for k = 3. A stopped node or a refused plane only removes trees."""
    count = 1
    for _ in range(int(levels)):
        count = int(k) * count * count
    return count


def within_width(trees: Sequence[Tree], k: int) -> List[Tree]:
    """The trees a beam of width k keeps, in order. Rank order makes beams nested."""
    return [tree for tree in trees if tree.max_rank < int(k)]


def tree_rows(tree: Tree) -> List[Row]:
    """The tree's contract rows. nosp_pred_eval scores only views that have rows, so a tree with no
    split gets a row whose plane is refused: the view counts as the SAH tree and as degenerate."""
    if not tree.splits:
        return [[int(tree.view), 0, AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]
    return [[int(tree.view), s.node, AXIS_FAMILY, float(s.axis), float(s.t), 0.0, 0.0]
            for s in sorted(tree.splits, key=lambda s: s.node)]


def rows_of(trees: Sequence[Tree]) -> List[Row]:
    rows: List[Row] = []
    for tree in sorted(trees, key=lambda tree: tree.view):
        rows += tree_rows(tree)
    return rows


def top_splits(logits: np.ndarray, t: float, leaf: float, node: int, k: int) -> List[Split]:
    """A node's candidates, best first. k = 1 is RecursivePredictor::StepLevel's reading: nothing
    when the leaf head stops the node, else argmax with ties to the lowest axis and t clamped."""
    if not (np.all(np.isfinite(logits)) and np.isfinite(t) and np.isfinite(leaf)):
        raise ValueError("the step graph emitted a non-finite value")
    if leaf >= LEAF_THRESHOLD:
        return []
    shifted = logits.astype(np.float64) - float(np.max(logits))
    log_probs = shifted - float(np.log(np.sum(np.exp(shifted))))
    clamped = float(min(max(float(t), 0.0), 1.0))
    order = np.argsort(-logits, kind="stable")  # stable: a tie stays on the lowest axis
    return [Split(int(node), int(axis), clamped, rank, float(log_probs[axis])) for rank, axis in enumerate(order[:int(k)])]


# -- the step graph ---------------------------------------------------------------------

class StepSession:
    """One exported step graph, loaded once. Rows beyond the tree are inert padding roots."""

    def __init__(self, onnx_path: Path):
        import onnxruntime as ort

        self.path = Path(onnx_path)
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.batch = int({i.name: i.shape for i in self.session.get_inputs()}[ONNX_INPUT_NODE_FEATURES][0])

    def run(self, records: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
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
        return out[0], out[1].reshape(-1), out[2].reshape(-1)


# -- x38_family_tree --------------------------------------------------------------------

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


def write_rows(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Rows only the tools read. Fingerprints are for nosp_pred_eval, which scores with its own CSV."""
    po.write_predictions_csv(path, "tree", rows, onnx=Path("none"), model_sha256="walk", train_sha256="walk",
                             eval_sha256="walk")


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


def _walk_all(partial: Mapping[int, Sequence[Tuple[Split, ...]]], walk: Walk, tag: str) -> Dict[int, List[np.ndarray]]:
    """The records of every partial tree, aligned with `partial`. The tool holds one tree per view,
    so the i-th trees of all views share a walk. A rowless view is just its root."""
    out: Dict[int, List[np.ndarray]] = {v: [] for v in partial}
    for i in range(max((len(trees) for trees in partial.values()), default=0)):
        views = sorted(v for v, trees in partial.items() if i < len(trees))
        rows = rows_of([Tree(v, partial[v][i]) for v in views if partial[v][i]])
        for view, records in walk(rows, views, f"{tag}_tree{i}").items():
            out[view].append(records)
    return out


# -- the beam ---------------------------------------------------------------------------

def beam_trees(view_ids: Sequence[int], step: StepSession, k: int, levels: int, walk: Walk, tag: str) -> Dict[int, List[Tree]]:
    """Every view's candidate trees, in rank order, so the first is the greedy tree. Each level:
    walk the trees so far, run the graph once per tree, and take the product of the new nodes'
    candidates. The same top-k rule applies to every view and there is no other pruning."""
    partial: Dict[int, List[Tuple[Split, ...]]] = {int(v): [()] for v in view_ids}
    for level in range(int(levels)):
        walked = _walk_all(partial, walk, f"{tag}_level{level}")
        grown: Dict[int, List[Tuple[Split, ...]]] = {}
        for view, trees in partial.items():
            grown[view] = []
            for splits, records in zip(trees, walked[view]):
                logits, t, leaf = step.run(records)
                frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level]
                # A stopped node has no candidates, which is one choice: no row.
                options = [top_splits(logits[i], float(t[i]), float(leaf[i]), int(records[i]["slot"]), k) or [None]
                           for i in frontier]
                grown[view] += [splits + tuple(s for s in combo if s is not None) for combo in itertools.product(*options)]
        partial = grown
    walked = _walk_all(partial, walk, f"{tag}_final")
    return {view: [Tree(view, splits, int(np.sum(records["refused"]))) for splits, records in zip(trees, walked[view])]
            for view, trees in partial.items()}


def best_by_measured_cost(trees: Sequence[Tree], cost_of: Callable[[Tree], float]) -> Tuple[Tree, float, int]:
    """Arm B1: (the cheapest tree, its cost, how many trees were traced). A tie keeps the earlier
    tree, so a view whose beam gains nothing keeps its greedy tree."""
    if not trees:
        raise ValueError("no candidate trees")
    best, best_cost = trees[0], float(cost_of(trees[0]))
    for tree in trees[1:]:
        cost = float(cost_of(tree))
        if cost < best_cost:
            best, best_cost = tree, cost
    return best, best_cost, len(trees)


def best_by_model_score(trees: Sequence[Tree]) -> Tree:
    """Arm B2, no ray traced: the highest mean log P(axis) over the tree's splits. A mean, since a
    sum of negatives would prefer smaller trees. A tree with a refused plane loses to any tree
    without one, or a refused root, with its single term, would beat a tree that really splits. A
    tie keeps the earlier tree."""
    if not trees:
        raise ValueError("no candidate trees")
    return max(trees, key=lambda tree: (tree.refused == 0, tree.mean_log_prob))


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))
