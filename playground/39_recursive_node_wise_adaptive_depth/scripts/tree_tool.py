"""
Idea 39: the config (configs/budgets.json), tree-mode rows, and the wrapper around the
x39_adaptive_tree tool.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`, with
`node` the label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the h < 0 side).
This idea only uses the axis family (id 0), whose params are {axis, t, 0, 0}.
"""
from __future__ import annotations

import csv
import json
import re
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
from nosp_hier_schema import HIER_INVALID_NODE, HIER_VERSION_V2, load_hier_dataset  # type: ignore # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "budgets.json"
TREE_TOOL = "x39_adaptive_tree.exe"
AXIS_LABELS = "nosp_hier_datagen.exe"
AXIS_FAMILY = 0
DEEP_NODES = 15  # heap nodes 0..14: four split levels, x39::kDeepNodes

Row = List[float]

#: Mirror of NodeRecord in cpp/src/tools/x39_adaptive_tree.cpp.
NODE_MAGIC = b"NOSPX39N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (24,)), ("camera", "<f4", (12,))])
assert NODE_RECORD.itemsize == 176


class TreeMismatch(ValueError):
    """A label file, a table or a predicted tree disagrees with what this flow requires."""


@dataclass(frozen=True)
class TreeNode:
    """One predicted split: label heap index and its axis-family params."""
    node: int
    axis: int
    t: float


@dataclass(frozen=True)
class Config:
    node_caps: Tuple[int, ...]
    gate_node_cap: int
    max_levels: int
    split_seed: int
    gate_max_ratio: float
    precheck_min_gain_pct: float


def splits_for_cap(node_cap: int) -> int:
    """s splits make 2s + 1 nodes, so a cap of n nodes holds (n - 1) // 2 splits."""
    if node_cap < 1:
        raise ValueError(f"a node cap must be positive, got {node_cap}")
    return (int(node_cap) - 1) // 2


def fixed_levels_for_cap(node_cap: int) -> int:
    """The full tree of a cap: 7 nodes are 2 levels of splits, 15 are 3. Other caps have none."""
    levels = 0
    while (1 << (levels + 1)) - 1 < node_cap:
        levels += 1
    if (1 << (levels + 1)) - 1 != node_cap or levels < 1:
        raise ValueError(f"no full tree has {node_cap} nodes, so a fixed-depth arm has no equal node count")
    return levels


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    caps = tuple(int(c) for c in raw["node_caps"])
    gate_cap = int(raw["gate_node_cap"])
    levels = int(raw["max_levels"])
    if gate_cap not in caps:
        raise ValueError(f"{path}: gate_node_cap {gate_cap} is not one of node_caps {caps}")
    if not 1 <= levels <= 4:
        raise ValueError(f"{path}: max_levels {levels}: x39_adaptive_tree holds 1 to 4 split levels")
    for cap in caps:
        if fixed_levels_for_cap(cap) >= levels:
            raise ValueError(f"{path}: cap {cap} is a full tree of {fixed_levels_for_cap(cap)} levels, and max_levels "
                             f"{levels} leaves it no deeper level to reallocate to")
    return Config(caps, gate_cap, levels, int(raw["split"]["seed"]), float(raw["gate_max_ratio"]),
                  float(raw["precheck_min_gain_pct"]))


def node_row(view: int, node: TreeNode) -> Row:
    return [int(view), node.node, AXIS_FAMILY, float(node.axis), float(node.t), 0.0, 0.0]


def no_split_row(view: int) -> Row:
    """A view with no root split. nosp_pred_eval scores only views that have rows, and refuses
    this plane, so the view counts as the SAH tree and as degenerate."""
    return [int(view), 0, AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]


def is_no_split(row: Sequence[float]) -> bool:
    return int(row[1]) == 0 and float(row[3]) == -1.0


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


def splits_by_view(rows: Sequence[Sequence[float]]) -> Dict[int, int]:
    """Rows per view, a no-split row counting as none."""
    out: Dict[int, int] = {}
    for row in rows:
        out[int(row[0])] = out.get(int(row[0]), 0) + (0 if is_no_split(row) else 1)
    return out


def assert_within_cap(rows: Sequence[Sequence[float]], node_cap: int) -> None:
    """The equal-node-count rule: refuse any view whose tree holds more nodes than its cap."""
    for view, splits in splits_by_view(rows).items():
        if 2 * splits + 1 > node_cap:
            raise TreeMismatch(f"view {view}: {splits} splits are {2 * splits + 1} nodes, over the cap of {node_cap}")


def read_tree_rows(path: Path) -> List[Row]:
    """The rows of a predictions CSV v1, tree mode."""
    rows: List[Row] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            parts = line.split(",")
            rows.append([int(parts[0]), int(parts[1]), int(parts[2]), *[float(x) for x in parts[3:]]])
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


def assert_deep_extends_hier(deep: Sequence[Sequence[float]], hier: Sequence[Sequence[float]]) -> int:
    """The tie between the labelers: the deep tree's nodes 0..6 are the engine labeler's tree,
    plane for plane. Returns the number of nodes compared."""
    top = {(int(r[0]), int(r[1])): r for r in deep if int(r[1]) < 7}
    theirs = {(int(r[0]), int(r[1])): r for r in hier}
    if set(top) != set(theirs):
        raise TreeMismatch(f"the deep labels and the .hier hold other nodes: {sorted(set(top) ^ set(theirs))[:8]}")
    for key, row in top.items():
        if int(row[3]) != int(theirs[key][3]) or abs(float(row[4]) - float(theirs[key][4])) > 1e-6:
            raise TreeMismatch(f"view {key[0]} node {key[1]}: deep label {row[3:5]}, .hier {theirs[key][3:5]}")
    return len(top)


def split_views(view_count: int, holdout: int, seed: int) -> Tuple[List[int], List[int]]:
    """(train, held-out) view indices: train_recursive_predictor.split_views, the control's split."""
    if view_count < 2:
        raise ValueError(f"{view_count} view(s): a train/held-out split needs at least 2")
    holdout = max(1, min(int(holdout), view_count - 1))
    order = np.random.default_rng(seed).permutation(view_count)
    return sorted(int(i) for i in order[holdout:]), sorted(int(i) for i in order[:holdout])


# -- x39_adaptive_tree ----------------------------------------------------------------

def read_node_records(path: Path) -> np.ndarray:
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:8] != NODE_MAGIC:
        raise TreeMismatch(f"{path}: not an x39_adaptive_tree features file")
    version, record_size = np.frombuffer(raw, "<u4", 2, 8)
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    if version != NODE_VERSION or record_size != NODE_RECORD.itemsize:
        raise TreeMismatch(f"{path}: version {version}, record size {record_size}; "
                           f"this flow reads version {NODE_VERSION}, size {NODE_RECORD.itemsize}")
    if len(raw) != 24 + count * NODE_RECORD.itemsize:
        raise TreeMismatch(f"{path}: {len(raw)} bytes do not hold {count} records")
    return np.frombuffer(raw, NODE_RECORD, count, 24)


def write_rows(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Rows only the tool reads. Fingerprints are for nosp_pred_eval, which scores with its own CSV."""
    po.write_predictions_csv(path, "tree", rows, onnx=Path("none"), model_sha256="walk", train_sha256="walk",
                             eval_sha256="walk")


Walk = Callable[[Sequence[Sequence[float]], Sequence[int], str], Dict[int, np.ndarray]]


def tree_walker(exe: Path, dataset: Path, work_dir: Path) -> Walk:
    """walk(rows, view_ids, tag) -> {view: its node records, root first}. Every view of
    `view_ids` is present, since a view without rows still has a root."""
    work_dir.mkdir(parents=True, exist_ok=True)

    def walk(rows: Sequence[Sequence[float]], view_ids: Sequence[int], tag: str) -> Dict[int, np.ndarray]:
        csv_path = work_dir / f"{tag}_rows.csv"
        views = work_dir / f"{tag}_views.txt"
        out = work_dir / f"{tag}_nodes.bin"
        write_rows(csv_path, rows)
        views.write_text("".join(f"{int(v)}\n" for v in view_ids), encoding="utf-8")
        fc.run([exe, "features", "--dataset", dataset, "--rows", csv_path, "--views", views, "--out", out],
               log=work_dir / f"{tag}.log")
        records = read_node_records(out)
        return {int(v): records[records["view"] == int(v)] for v in view_ids}

    return walk


def read_score_csv(path: Path) -> Dict[int, Dict[str, float]]:
    """x39_adaptive_tree score's table: {view: {cost, forced, refused, bvh_nodes}}."""
    with open(path, newline="", encoding="utf-8") as f:
        return {int(r["view"]): {"cost": float(r["cost"]), "forced": int(r["forced"]), "refused": int(r["refused"]),
                                 "bvh_nodes": int(r["bvh_nodes"])} for r in csv.DictReader(f)}


def parse_eval_json(text: str) -> Dict:
    """nosp_pred_eval's report. Its %.9g prints a non-finite eta as bare nan or inf, which is not
    JSON: those read as None, so a field the flow needs can never turn into a made-up number."""
    return json.loads(re.sub(r"(?<=: )-?(?:nan|inf)\b", "null", text))


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))
