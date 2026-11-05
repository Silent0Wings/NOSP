"""
Idea 41: the config (configs/arms.json), tree-mode rows, and the wrapper around the
x41_memory_tree tool.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`, with
`node` the label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the h < 0 side).
This idea only uses the axis family (id 0), whose params are {axis, t, 0, 0}.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
from nosp_hier_schema import HIER_INVALID_NODE, HIER_VERSION_V2, load_hier_dataset  # type: ignore # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "arms.json"
TREE_TOOL = "x41_memory_tree.exe"
PARITY_TOOL = "x38_family_tree.exe"
AXIS_LABELS = "nosp_hier_datagen.exe"
AXIS_FAMILY = 0
MAX_LEVELS = 3  # heap nodes 0..6: kFamilyTreeInternalNodes, all nosp_pred_eval tree mode can hold

INPUTS = ("parent_prediction", "geometric_residual", "measured_residual")
CONTROL_ARM, GATE_ARM, UPPER_BOUND_ARM = "M0", "M2", "M3"

#: x41::kLabelNotAsked, x41::kLabelNoSplit: the labelAxis of a node with no label.
LABEL_NOT_ASKED, LABEL_NO_SPLIT = -2, -1

Row = List[float]

#: Mirror of NodeRecord in cpp/src/tools/x41_memory_tree.cpp.
NODE_MAGIC = b"NOSPX41N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (24,)), ("camera", "<f4", (12,)),
                        ("labelAxis", "<i4"), ("labelT", "<f4"), ("appliedCost", "<f4"), ("referenceCost", "<f4")])
assert NODE_RECORD.itemsize == 192


class TreeMismatch(ValueError):
    """A label file, a config or a walked tree disagrees with what this flow requires."""


@dataclass(frozen=True)
class TreeNode:
    """One applied split: label heap index and its axis-family params."""
    node: int
    axis: int
    t: float


@dataclass(frozen=True)
class Arm:
    """An arm's name and the inputs it adds to idea 09's (hidden, node, camera)."""
    name: str
    inputs: Tuple[str, ...]

    def has(self, what: str) -> bool:
        return what in self.inputs


@dataclass(frozen=True)
class Config:
    arms: Tuple[Arm, ...]
    levels: int
    split_seed: int
    predicted_parent_rates: Tuple[float, ...]
    gate_max_ratio: float
    precheck_max_ratio: float

    def arm(self, name: str) -> Arm:
        return next(a for a in self.arms if a.name == name)


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    arms = tuple(Arm(name, tuple(inputs)) for name, inputs in raw["arms"].items())
    names = [a.name for a in arms]
    if names != [CONTROL_ARM, "M1", GATE_ARM, UPPER_BOUND_ARM]:
        raise ValueError(f"{path}: arms {names}: the plan declares M0, M1, M2 and M3")
    for i, arm in enumerate(arms):
        if arm.inputs != INPUTS[:i]:
            raise ValueError(f"{path}: arm {arm.name} holds {arm.inputs}: each arm adds one input to the one before, "
                             f"in the order {INPUTS}")
    levels = int(raw["levels"])
    if not 1 <= levels <= MAX_LEVELS:
        raise ValueError(f"{path}: levels {levels}: nosp_pred_eval tree mode holds 1 to {MAX_LEVELS} split levels")
    rates = tuple(float(r) for r in raw["predicted_parent_rates"])
    if len(rates) < 2 or rates[0] != 0.0 or rates[-1] != 1.0 or list(rates) != sorted(rates):
        raise ValueError(f"{path}: predicted_parent_rates {rates} must rise from 0 to 1, so training starts on the "
                         "label tree and ends on what inference sees")
    return Config(arms, levels, int(raw["split"]["seed"]), rates, float(raw["gate_max_ratio"]), float(raw["precheck_max_ratio"]))


def node_row(view: int, node: TreeNode) -> Row:
    return [int(view), node.node, AXIS_FAMILY, float(node.axis), float(node.t), 0.0, 0.0]


def no_split_row(view: int) -> Row:
    """A view with no root split. nosp_pred_eval scores only views that have rows, and refuses
    this plane, so the view counts as the SAH tree and as degenerate."""
    return [int(view), 0, AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]


def trees_to_rows(trees: Mapping[int, Sequence[TreeNode]], *, fill_empty: bool = True) -> List[Row]:
    """Contract rows, ordered by view then node. `fill_empty` gives a treeless view its no-split
    row, which every scored view needs."""
    rows: List[Row] = []
    for view in sorted(trees):
        nodes = sorted(trees[view], key=lambda n: n.node)
        if not nodes and fill_empty:
            rows.append(no_split_row(view))
        rows += [node_row(view, n) for n in nodes]
    return rows


def hier_rows(hier: Path, view_ids: Sequence[int]) -> List[Row]:
    """The axis label rows of a .hier file (nosp_hier_datagen), by heap index."""
    header, views, nodes = load_hier_dataset(hier)
    v2 = header.version == HIER_VERSION_V2
    rows: List[Row] = []
    for v in view_ids:
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        heap: Dict[int, int] = {}
        seen: Dict[int, int] = {}
        for j in range(count):
            n = nodes[first + j]
            parent = int(n["parent"])
            if parent == HIER_INVALID_NODE:
                heap[j] = 0
            else:
                k = seen.get(parent, 0)
                seen[parent] = k + 1
                heap[j] = 2 * heap[parent] + 1 + k  # first child = the h >= 0 side
            if int(n["isLeaf"]) != 0:
                continue
            if v2 and int(n["familyId"]) != AXIS_FAMILY:
                raise TreeMismatch(f"{Path(hier).name} view {v} node {j}: family {int(n['familyId'])}, not axis")
            params = [float(x) for x in n["params"]] if v2 else [float(n["axis"]), float(n["t"]), 0.0, 0.0]
            rows.append([int(v), heap[j], AXIS_FAMILY, *params])
    return rows


def assert_rows_match_hier(mine: Sequence[Sequence[float]], hier: Sequence[Sequence[float]]) -> int:
    """The tie to the engine labeler: a tree labelled node by node here is nosp_hier_datagen's
    tree, plane for plane. Returns the number of nodes compared."""
    ours = {(int(r[0]), int(r[1])): r for r in mine}
    theirs = {(int(r[0]), int(r[1])): r for r in hier}
    if set(ours) != set(theirs):
        raise TreeMismatch(f"the node labels and the .hier hold other nodes: {sorted(set(ours) ^ set(theirs))[:8]}")
    for key, row in ours.items():
        if int(row[3]) != int(theirs[key][3]) or abs(float(row[4]) - float(theirs[key][4])) > 1e-6:
            raise TreeMismatch(f"view {key[0]} node {key[1]}: node label {row[3:5]}, .hier {theirs[key][3:5]}")
    return len(ours)


def split_views(view_count: int, holdout: int, seed: int) -> Tuple[List[int], List[int]]:
    """(train, held-out) view indices: train_recursive_predictor.split_views, the control's split."""
    if view_count < 2:
        raise ValueError(f"{view_count} view(s): a train/held-out split needs at least 2")
    holdout = max(1, min(int(holdout), view_count - 1))
    order = np.random.default_rng(seed).permutation(view_count)
    return sorted(int(i) for i in order[holdout:]), sorted(int(i) for i in order[:holdout])


# -- x41_memory_tree ------------------------------------------------------------------

def read_node_records(path: Path) -> np.ndarray:
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:8] != NODE_MAGIC:
        raise TreeMismatch(f"{path}: not an x41_memory_tree file")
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


#: walk(rows, view_ids, tag, label_depth, measure_depth) -> {view: its node records, root first}.
Walk = Callable[[Sequence[Sequence[float]], Sequence[int], str, Optional[int], Optional[int]], Dict[int, np.ndarray]]


def tree_walker(exe: Path, dataset: Path, work_dir: Path) -> Walk:
    """Every view of `view_ids` is present, since a view without rows still has a root. The node
    file is dropped once read: a training run walks hundreds of times."""
    work_dir.mkdir(parents=True, exist_ok=True)

    def walk(rows: Sequence[Sequence[float]], view_ids: Sequence[int], tag: str, label_depth: Optional[int] = None,
             measure_depth: Optional[int] = None) -> Dict[int, np.ndarray]:
        csv_path = work_dir / f"{tag}_rows.csv"
        views = work_dir / f"{tag}_views.txt"
        out = work_dir / f"{tag}_nodes.bin"
        write_rows(csv_path, rows)
        views.write_text("".join(f"{int(v)}\n" for v in view_ids), encoding="utf-8")
        cmd = [exe, "walk", "--dataset", dataset, "--rows", csv_path, "--views", views, "--out", out]
        if label_depth is not None:
            cmd += ["--label-depth", str(int(label_depth))]
        if measure_depth is not None:
            cmd += ["--measure-depth", str(int(measure_depth))]
        fc.run(cmd, log=work_dir / f"{tag}.log")
        records = read_node_records(out).copy()
        out.unlink()
        return {int(v): records[records["view"] == int(v)] for v in view_ids}

    return walk


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))
