"""
Idea 38: the arms and families (configs/families.json), label-tree rows read from a
.hier file, and the wrapper around the x38_family_tree tool.

Rows are the tree-mode rows of predictions CSV v1: `viewId,node,familyId,p0,p1,p2,p3`,
with `node` the label heap index (root 0, children 2i+1 on the h >= 0 side, 2i+2 on the
h < 0 side). Label trees, predicted trees and the scorer all share them.
"""
from __future__ import annotations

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

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "families.json"
ARM_A0, ARM_A1, ARM_A2 = "A0_axis", "A1_select_recurse", "A2_family_feature"
KNOWN_FAMILIES = ("axis", "camera_frame", "pca", "view_depth")
TREE_TOOL = "x38_family_tree.exe"
AXIS_LABELS = "nosp_hier_datagen.exe"

Row = List[float]

#: Mirror of NodeRecord in cpp/src/tools/x38_family_tree.cpp.
NODE_MAGIC = b"NOSPX38N"
NODE_VERSION = 1
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (24,)), ("camera", "<f4", (12,))])
assert NODE_RECORD.itemsize == 176


class LabelMismatch(ValueError):
    """A .hier file or a walked tree disagrees with what its family requires."""


@dataclass(frozen=True)
class FamilyArm:
    name: str                  # "A0_axis" | "A1_select_recurse" | "A2_family_feature"
    families: tuple[str, ...]  # subset of ("axis", "camera_frame", "pca", "view_depth")


@dataclass(frozen=True)
class TreeNode:
    """One predicted split: label heap index, family registry id, params in the family's layout."""
    node: int
    family_id: int
    params: tuple[float, float, float, float]


@dataclass(frozen=True)
class Config:
    families: tuple[str, ...]
    family_ids: Mapping[str, int]
    arms: tuple[FamilyArm, ...]
    split_seed: int
    gate_max_ratio: float
    precheck_min_gain_pct: float

    def arm(self, name: str) -> FamilyArm:
        return next(a for a in self.arms if a.name == name)


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    families = tuple(raw["families"])
    unknown = [f for f in families if f not in KNOWN_FAMILIES]
    if unknown:
        raise ValueError(f"{path}: unknown families {unknown}; v1 allows {KNOWN_FAMILIES}")
    arms = tuple(FamilyArm(a["name"], tuple(a["families"])) for a in raw["arms"])
    if {a.name for a in arms} != {ARM_A0, ARM_A1, ARM_A2}:
        raise ValueError(f"{path}: arms must be {ARM_A0}, {ARM_A1}, {ARM_A2}")
    for arm in arms:
        if set(arm.families) - set(families):
            raise ValueError(f"{path}: arm {arm.name} uses a family outside {families}")
    return Config(families, dict(raw["family_ids"]), arms, int(raw["split"]["seed"]),
                  float(raw["gate_max_ratio"]), float(raw["precheck_min_gain_pct"]))


def family_one_hot(family: str, families: Sequence[str]) -> np.ndarray:
    """A2's input lane, in the order of `families`. Family registry ids are not used: they
    have a gap (free_oriented, 3) and do not follow the configured order."""
    out = np.zeros(len(families), np.float32)
    out[list(families).index(family)] = 1.0
    return out


def params_of(family: str, index: int, t: float) -> Tuple[float, float, float, float]:
    """Params in the family's own layout: view_depth reads {t} (it has one depth direction),
    the sweep families read {normal index, t}."""
    if family == "view_depth":
        return (float(t), 0.0, 0.0, 0.0)
    return (float(index), float(t), 0.0, 0.0)


def no_split_row(view: int) -> Row:
    """A view with no root split. nosp_pred_eval scores only views that have rows, and it
    refuses this plane, so the view counts as the SAH tree and as degenerate. It stays
    family 0 whatever the view's family: view_depth would clamp -1 into a real plane."""
    return [int(view), 0, 0, -1.0, 0.0, 0.0, 0.0]


def is_no_split(row: Sequence[float]) -> bool:
    return int(row[1]) == 0 and int(row[2]) == 0 and float(row[3]) == -1.0


def assert_rows_in_family(rows: Sequence[Sequence[float]], family_of_view: Mapping[int, str],
                          family_ids: Mapping[str, int]) -> None:
    """Refuse any split outside its view's family: what makes A1 'recursion inside one family'."""
    for row in rows:
        view, family = int(row[0]), family_of_view[int(row[0])]
        if not is_no_split(row) and int(row[2]) != family_ids[family]:
            raise LabelMismatch(f"view {view} node {int(row[1])}: family id {int(row[2])}, but the view's "
                                f"family is {family} (id {family_ids[family]})")


# -- label trees --------------------------------------------------------------------

def label_rows(hier: Path, view_ids: Sequence[int], family: str,
               family_ids: Mapping[str, int]) -> Tuple[List[Row], Dict[Tuple[int, int], Tuple[int, int, int]]]:
    """Contract rows of the label trees of `view_ids`, plus (view, node) -> (triCount, rayCount,
    isLeaf) for every node. A split of any other family is refused: it would mean `hier` is
    not a single-family file (nosp_hier_datagen --families pca writes such a mixed file)."""
    header, views, nodes = load_hier_dataset(hier)
    v2 = header.version == HIER_VERSION_V2
    want = family_ids[family]
    rows: List[Row] = []
    index: Dict[Tuple[int, int], Tuple[int, int, int]] = {}
    for v in view_ids:
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        heap: Dict[int, int] = {}
        seen: Dict[int, int] = {}
        any_split = False
        for j in range(count):
            n = nodes[first + j]
            parent = int(n["parent"])
            if parent == HIER_INVALID_NODE:
                heap[j] = 0
            else:
                k = seen.get(parent, 0)
                seen[parent] = k + 1
                heap[j] = 2 * heap[parent] + 1 + k  # first child = the h >= 0 side
            is_leaf = int(n["isLeaf"]) != 0
            index[(int(v), heap[j])] = (int(n["triCount"]), int(n["rayCount"]), int(is_leaf))
            if is_leaf:
                continue
            got = int(n["familyId"]) if v2 else 0
            if got != want:
                raise LabelMismatch(f"{Path(hier).name} view {v} node {j}: family id {got}, expected {family} ({want})")
            params = [float(x) for x in n["params"]] if v2 else [float(n["axis"]), float(n["t"]), 0.0, 0.0]
            rows.append([int(v), heap[j], want, *params])
            any_split = True
        if not any_split:
            rows.append(no_split_row(int(v)))
    return rows, index


def split_views(view_count: int, holdout: int, seed: int) -> Tuple[List[int], List[int]]:
    """(train, held-out) view indices: tools/training/train_recursive_predictor.split_views,
    the control's split (asserted equal by tests/test_family_flow.py). That module is not
    imported: its run_seed calls np.random.seed, which rule 9's import scan would count as a
    new hit against this flow, and which this flow does not need."""
    if view_count < 2:
        raise ValueError(f"{view_count} view(s): a train/held-out split needs at least 2")
    holdout = max(1, min(int(holdout), view_count - 1))
    order = np.random.default_rng(seed).permutation(view_count)
    return sorted(int(i) for i in order[holdout:]), sorted(int(i) for i in order[:holdout])


# -- x38_family_tree ------------------------------------------------------------------

def read_node_records(path: Path) -> np.ndarray:
    raw = Path(path).read_bytes()
    if len(raw) < 24 or raw[:8] != NODE_MAGIC:
        raise LabelMismatch(f"{path}: not an x38_family_tree features file")
    version, record_size = np.frombuffer(raw, "<u4", 2, 8)
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    if version != NODE_VERSION or record_size != NODE_RECORD.itemsize:
        raise LabelMismatch(f"{path}: version {version}, record size {record_size}; "
                            f"this flow reads version {NODE_VERSION}, size {NODE_RECORD.itemsize}")
    if len(raw) != 24 + count * NODE_RECORD.itemsize:
        raise LabelMismatch(f"{path}: {len(raw)} bytes do not hold {count} records")
    return np.frombuffer(raw, NODE_RECORD, count, 24)


Walk = Callable[[Sequence[Sequence[float]], Sequence[int], str], Dict[int, np.ndarray]]


def tree_walker(exe: Path, dataset: Path, work_dir: Path) -> Walk:
    """walk(rows, view_ids, tag) -> {view: its node records, root first}. Every view of
    `view_ids` is present, since a view without rows still has a root."""
    work_dir.mkdir(parents=True, exist_ok=True)

    def walk(rows: Sequence[Sequence[float]], view_ids: Sequence[int], tag: str) -> Dict[int, np.ndarray]:
        csv = work_dir / f"{tag}_rows.csv"
        views = work_dir / f"{tag}_views.txt"
        out = work_dir / f"{tag}_nodes.bin"
        # Only the geometry is read: the fingerprints are for nosp_pred_eval, which scores.
        po.write_predictions_csv(csv, "tree", rows, onnx=Path("none"), model_sha256="walk",
                                 train_sha256="walk", eval_sha256="walk")
        views.write_text("".join(f"{int(v)}\n" for v in view_ids), encoding="utf-8")
        fc.run([exe, "features", "--dataset", dataset, "--rows", csv, "--views", views, "--out", out],
               log=work_dir / f"{tag}.log")
        records = read_node_records(out)
        return {int(v): records[records["view"] == int(v)] for v in view_ids}

    return walk


def assert_walk_matches_labels(walked: Mapping[int, np.ndarray],
                               index: Mapping[Tuple[int, int], Tuple[int, int, int]]) -> None:
    """The tie between the walk and the labeler, checked on every node: the tree the model
    trains on is the label tree, with the same triangles and rays at the same heap slot."""
    seen = 0
    for view, records in walked.items():
        for rec in records:
            key = (view, int(rec["slot"]))
            if key not in index:
                raise LabelMismatch(f"view {view} node {key[1]}: walked, but not in the label tree")
            tris, rays, _ = index[key]
            if int(rec["triCount"]) != tris or int(rec["rayCount"]) != rays:
                raise LabelMismatch(f"view {view} node {key[1]}: walk has {int(rec['triCount'])} triangles and "
                                    f"{int(rec['rayCount'])} rays, the label has {tris} and {rays}")
            if int(rec["refused"]):
                raise LabelMismatch(f"view {view} node {key[1]}: the label tree's own split was refused")
            seen += 1
    expected = sum(1 for (v, _) in index if v in walked)
    if seen != expected:
        raise LabelMismatch(f"walked {seen} nodes, the label trees hold {expected}")


def parse_eval_json(text: str) -> Dict:
    """nosp_pred_eval's report. Its %.9g prints a non-finite eta as bare nan or inf, which is not
    JSON: those read as None, so a field the flow needs can never turn into a made-up number."""
    return json.loads(re.sub(r"(?<=: )-?(?:nan|inf)\b", "null", text))


def pooled_ratio(costs: Mapping[int, float], baseline: Mapping[int, float]) -> float:
    """sum(costs) / sum(baseline), refused unless both cover exactly the same views."""
    if set(costs) != set(baseline) or not costs:
        raise ValueError(f"the arms were not scored on the same views: {sorted(set(costs) ^ set(baseline))[:8]}")
    return float(sum(costs.values()) / sum(baseline.values()))


def best_family_per_view(costs_by_family: Mapping[str, Mapping[int, float]],
                         families: Sequence[str]) -> Dict[int, str]:
    """argmin of the measured label-tree cost per view; ties take the earlier family."""
    views = costs_by_family[families[0]]
    return {v: min(families, key=lambda f: (costs_by_family[f][v], families.index(f))) for v in views}


def oracle_gain_pct(costs_by_family: Mapping[str, Mapping[int, float]], families: Sequence[str],
                    view_ids: Sequence[int]) -> float:
    """The pre-check: pooled gain of the per-view best family over the axis label tree, in %."""
    axis = sum(costs_by_family["axis"][v] for v in view_ids)
    best = sum(min(costs_by_family[f][v] for f in families) for v in view_ids)
    return 100.0 * (1.0 - best / axis)
