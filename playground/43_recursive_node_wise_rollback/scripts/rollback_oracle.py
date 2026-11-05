"""
Idea 43: the config (configs/rollback.json), trees and how they collapse, the measured oracle, and
the wrappers around the two tools that own the geometry.

"Collapse" means what every tool here can build and trace: the node's predicted plane and everything
predicted below it are dropped, and the builder takes that subtree with SAH. It does not make the
node a leaf holding all its triangles, because nosp_pred_eval tree mode, x38_family_tree and
x39_adaptive_tree all build SAH below the rows they are given (see the README).

Per-node costs are never summed (idea 09's contract): each test is the whole view retraced. A view's
cost table comes from one x39_adaptive_tree collapse run over every rooted mask, so the oracle only
reads numbers that were traced.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`, with `node`
the label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the h < 0 side). This idea
only uses the axis family (id 0), whose params are {axis, t, 0, 0}.
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
from nosp_train.models_recursive import CAMERA_FEATURE_DIM, NODE_FEATURE_DIM  # type: ignore # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "rollback.json"
TREE_TOOL = "x38_family_tree.exe"       # features (the walk), parity
COLLAPSE_TOOL = "x39_adaptive_tree.exe"  # collapse (one view, many masks)
AXIS_LABELS = "nosp_hier_datagen.exe"
AXIS_FAMILY = 0
LEVELS = 3  # the plan's depth 3: heap nodes 0..6, all nosp_pred_eval tree mode can hold
ARMS = ("no_rollback", "oracle", "learned")

Row = List[float]

#: Mirror of NodeRecord in x38_family_tree.cpp (playground idea 38).
NODE_MAGIC = b"NOSPX38N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (NODE_FEATURE_DIM,)), ("camera", "<f4", (CAMERA_FEATURE_DIM,))])
assert NODE_RECORD.itemsize == 176


class TreeMismatch(ValueError):
    """A node file or a tool's output disagrees with what this flow reads."""


@dataclass(frozen=True)
class Config:
    levels: int
    gate_arm: str
    split_seed: int
    head_threshold: float
    head_hidden: int
    head_learning_rate: float
    min_firing_rate: float
    min_oracle_gain: float
    gate_max_ratio: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    levels = int(raw["levels"])
    if levels != LEVELS:
        raise ValueError(f"{path}: levels {levels}: the plan's gate is at depth {LEVELS}")
    if tuple(raw["arms"]) != ARMS or raw["gate_arm"] != "learned":
        raise ValueError(f"{path}: arms {raw['arms']}, gate arm {raw['gate_arm']}: the plan declares {ARMS} and gates the learned one")
    threshold = float(raw["head_threshold"])
    if not 0.0 < threshold < 1.0:
        raise ValueError(f"{path}: head_threshold {threshold}: a probability strictly between 0 and 1")
    return Config(levels, raw["gate_arm"], int(raw["split"]["seed"]), threshold, int(raw["head_hidden"]),
                  float(raw["head_learning_rate"]), float(raw["precheck"]["min_firing_rate"]),
                  float(raw["precheck"]["min_oracle_gain"]), float(raw["gate_max_ratio"]))


# -- trees ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Split:
    """One predicted split: label heap index and axis-family params."""
    node: int
    axis: int
    t: float


@dataclass(frozen=True)
class Tree:
    """One view's predicted tree. `refused` holds the nodes whose plane could not split: SAH from
    there down, with or without the row."""
    view: int
    splits: Tuple[Split, ...]
    refused: Tuple[int, ...] = ()

    @property
    def nodes(self) -> Tuple[int, ...]:
        return tuple(s.node for s in self.splits)

    @property
    def mask(self) -> int:
        """The heap mask x39_adaptive_tree collapse names this tree by."""
        return sum(1 << s.node for s in self.splits)


def depth_of(node: int) -> int:
    return int(np.floor(np.log2(int(node) + 1)))


def is_at_or_below(node: int, ancestor: int) -> bool:
    current = int(node)
    while current > int(ancestor):
        current = (current - 1) // 2
    return current == int(ancestor)


def effective(tree: Tree) -> Tree:
    """The tree without its refused rows: the same BVH, and what x39_adaptive_tree collapse accepts.
    A refused node has no children, so this cannot orphan a row."""
    if not tree.refused:
        return tree
    return Tree(tree.view, tuple(s for s in tree.splits if s.node not in tree.refused))


def collapse(tree: Tree, node: int) -> Tree:
    """`tree` with `node`'s plane and everything predicted below it dropped: SAH from there down."""
    if int(node) not in tree.nodes:
        raise ValueError(f"view {tree.view}: node {node} is not in the tree {tree.nodes}")
    return replace(tree, splits=tuple(s for s in tree.splits if not is_at_or_below(s.node, node)),
                   refused=tuple(n for n in tree.refused if not is_at_or_below(n, node)))


def rollback(tree: Tree, nodes: Iterable[int]) -> Tree:
    """Collapse every node of `nodes`, skipping those an earlier collapse already removed. An empty
    set returns the same tree."""
    out = tree
    for node in sorted(int(n) for n in nodes):  # an ancestor comes before anything below it
        if node in out.nodes:
            out = collapse(out, node)
    return out


def rollback_oracle(tree: Tree, cost_of: Callable[[Tree], float]) -> Tuple[Tree, List[int]]:
    """(the rolled-back tree, the nodes that fired). Deepest first; a collapse stays only if the
    measured whole-view cost falls, and a tie keeps the split. Falling heap order visits every node
    after all its descendants, so each node is tested once, against what is left below it."""
    current = tree
    fired: List[int] = []
    if not tree.splits:
        return current, fired
    cost = float(cost_of(current))
    for node in sorted(tree.nodes, reverse=True):
        candidate = collapse(current, node)
        candidate_cost = float(cost_of(candidate))
        if candidate_cost < cost:
            current, cost = candidate, candidate_cost
            fired.append(node)
    return current, fired


def rooted_masks(levels: int = LEVELS) -> List[int]:
    """Every heap mask of up to `levels` levels whose nodes all keep their parent, the empty one
    included: f(0) = 1, f(L) = 1 + f(L-1)^2, so 26 at depth 3. Every tree the oracle or the head can
    reach is one of them."""
    def below(node: int, left: int) -> List[int]:
        if left == 0:
            return [0]
        children = [a | b for a in below(2 * node + 1, left - 1) for b in below(2 * node + 2, left - 1)]
        return [0] + [(1 << node) | c for c in children]

    return sorted(below(0, int(levels)))


# -- rows -------------------------------------------------------------------------------

def tree_rows(tree: Tree) -> List[Row]:
    """The tree's contract rows. nosp_pred_eval scores only views that have rows, so a tree with no
    split gets a row whose plane is refused: the view counts as the SAH tree and as degenerate."""
    if not tree.splits:
        return [[int(tree.view), 0, AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]
    return [[int(tree.view), s.node, AXIS_FAMILY, float(s.axis), float(s.t), 0.0, 0.0]
            for s in sorted(tree.splits, key=lambda s: s.node)]


def rows_of(trees: Iterable[Tree]) -> List[Row]:
    rows: List[Row] = []
    for tree in sorted(trees, key=lambda tree: tree.view):
        rows += tree_rows(tree)
    return rows


def write_rows(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Rows only the tools read. Fingerprints are for nosp_pred_eval, which scores with its own CSV."""
    po.write_predictions_csv(path, "tree", rows, onnx=Path("none"), model_sha256="walk", train_sha256="walk",
                             eval_sha256="walk")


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
    """Plan Stage 3 Item 1, on a walked tree: the nodes with no child hold exactly the root's
    triangles, so a collapse lost and duplicated none."""
    parents = {int(p) for p in records["parentRow"]}
    leaves = [int(rec["triCount"]) for row, rec in enumerate(records) if row not in parents]
    return sum(leaves) == int(records["triCount"][0])


# -- x39_adaptive_tree ------------------------------------------------------------------

CostTable = Dict[int, Dict[int, float]]


def collapse_table(exe: Path, dataset: Path, trees: Iterable[Tree], work_dir: Path, tag: str) -> CostTable:
    """{view: {mask: the whole view traced with only that mask's planes kept}}, every rooted mask.
    The tool traces a mask once per distinct tree, and refuses a refused plane, so `trees` must be
    effective. A view with no split has no row and no table: it has nothing to collapse."""
    with_rows = [tree for tree in trees if tree.splits]
    if not with_rows:
        return {}
    work_dir.mkdir(parents=True, exist_ok=True)
    rows_path, masks_path, out = work_dir / f"{tag}_rows.csv", work_dir / f"{tag}_masks.txt", work_dir / f"{tag}_costs.csv"
    write_rows(rows_path, rows_of(with_rows))
    masks = rooted_masks()
    masks_path.write_text("".join(f"{m}\n" for m in masks), encoding="utf-8")
    fc.run([exe, "collapse", "--dataset", dataset, "--rows", rows_path, "--masks", masks_path, "--out", out],
           log=work_dir / f"{tag}.log")
    table: CostTable = {}
    with open(out, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            table.setdefault(int(row["view"]), {})[int(row["mask"])] = float(row["cost"])
    want = {tree.view for tree in with_rows}
    if set(table) != want or any(len(costs) != len(masks) for costs in table.values()):
        raise TreeMismatch(f"{out}: {len(table)} views for {len(want)} trees, or a view without all {len(masks)} masks")
    return table


@dataclass(frozen=True)
class OracleResult:
    tree: Tree                 # rolled back
    fired: Tuple[int, ...]     # the nodes whose collapse stayed
    tested: int                # internal nodes tested: every split of the effective tree
    cost: Optional[float]      # the kept tree's traced cost; None for a view with no split


def run_oracle(trees: Mapping[int, Tree], table: CostTable) -> Dict[int, OracleResult]:
    """rollback_oracle on each effective tree, reading the traced table."""
    out: Dict[int, OracleResult] = {}
    for view, tree in trees.items():
        if not tree.splits:
            out[view] = OracleResult(tree, (), 0, None)
            continue
        costs = table[view]
        kept, fired = rollback_oracle(tree, lambda t: costs[t.mask])
        out[view] = OracleResult(kept, tuple(fired), len(tree.splits), costs[kept.mask])
    return out


def firing_rate(results: Iterable[OracleResult]) -> Tuple[int, int]:
    """(collapses that stayed, internal nodes tested): the plan's firing rate, as counts."""
    fired = tested = 0
    for result in results:
        fired += len(result.fired)
        tested += result.tested
    return fired, tested


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))
