"""Idea 230: the flat tree format and the tree helpers of the cells and stop-level policy.

numpy only at import. The libraries (scikit-learn, LightGBM) are imported inside the functions that need them, and
require_library stops loudly when one is missing: no arm is dropped quietly.

The flat forest (magic 2303) has the layout of plan section 3.4 (the policy file reads the same arrays in the same
order): int32 header [magic, mode, trees, nodes], int32 roots[trees], int32 feature[nodes], float32 threshold[nodes],
int32 left[nodes], int32 right[nodes], float32 value[nodes]. Children are global node ids and always larger than their
parent's; a leaf has feature -1. Mode 0 averages the leaves (random forest), mode 1 sums them (boosted trees).
Thresholds are rounded DOWN to float32, so 'x <= threshold' gives the same answer for float32 inputs as the library's
float64 threshold does. check_flat_parity compares a flat model with the library's own prediction.
"""
from __future__ import annotations

import importlib
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

FOREST_MAGIC = 2303
MODE_MEAN, MODE_SUM = 0, 1
FOREST_KEYS = ("roots", "feature", "threshold", "left", "right", "value")
PARITY_TOLERANCE = 1e-4


class ParityError(RuntimeError):
    """Raised when a flat model does not reproduce the library's own prediction (or leaf ids)."""


# -- libraries ----------------------------------------------------------------------------------------------------------

def require_library(name: str) -> Any:
    """Import a library or stop loudly. The tree models need scikit-learn and LightGBM from tools/tabular/.venv."""
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise ImportError(f"idea 230 needs the library {name!r} (tools/tabular/.venv). The stage stops here; no arm is "
                          f"dropped. Install it or ask the owner. ({exc})") from exc


# -- thresholds and flattening -------------------------------------------------------------------------------------------

def floor_float32(values: Any) -> np.ndarray:
    """The largest float32 not above each value. For a float32 input x, 'x <= floor_float32(t)' equals 'x <= t' with the
    float64 threshold t, so the flat file routes every row as the library does."""
    v = np.asarray(values, np.float64)
    f = v.astype(np.float32)
    above = f.astype(np.float64) > v
    f[above] = np.nextafter(f[above], np.float32(-np.inf), dtype=np.float32)
    return f


def flatten_trees(trees: Sequence[Sequence[Mapping[str, Any]]], mode: int,
                  n_features: int) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """trees: per tree, a list of node dicts {feature, threshold, left, right, value} with tree-local child ids (a leaf
    has feature -1). Returns (the int32 header, the arrays in FOREST_KEYS order as a dict). Feature ids must be below
    n_features. A child id must be a later node of its own tree (the C++ loader refuses anything else)."""
    if mode not in (MODE_MEAN, MODE_SUM):
        raise ValueError("mode must be 0 (mean of leaves) or 1 (sum of leaves)")
    if not trees:
        raise ValueError("a forest needs at least one tree")
    if int(n_features) < 1:
        raise ValueError("n_features must be at least 1")
    feature: List[int] = []
    thr: List[float] = []
    left: List[int] = []
    right: List[int] = []
    value: List[float] = []
    roots: List[int] = []
    for nodes in trees:
        if not nodes:
            raise ValueError("a tree needs at least one node")
        base = len(feature)
        roots.append(base)
        for i, nd in enumerate(nodes):
            leaf = int(nd["feature"]) < 0
            if not leaf:
                if int(nd["feature"]) >= int(n_features):
                    raise ValueError(f"feature id {nd['feature']} is not one of the {n_features} inputs")
                if not (i < int(nd["left"]) < len(nodes) and i < int(nd["right"]) < len(nodes)):
                    raise ValueError("a child id must be a later node of its tree")
            feature.append(-1 if leaf else int(nd["feature"]))
            thr.append(0.0 if leaf else float(nd["threshold"]))
            left.append(-1 if leaf else base + int(nd["left"]))
            right.append(-1 if leaf else base + int(nd["right"]))
            value.append(float(nd["value"]))
    header = np.array([FOREST_MAGIC, int(mode), len(trees), len(feature)], dtype="<i4")
    arrays = {"roots": np.asarray(roots, "<i4"), "feature": np.asarray(feature, "<i4"),
              "threshold": floor_float32(thr).astype("<f4"), "left": np.asarray(left, "<i4"),
              "right": np.asarray(right, "<i4"), "value": np.asarray(value, "<f4")}
    return header, arrays


def _depth(arrays: Mapping[str, np.ndarray]) -> int:
    """The longest walk from any root to a leaf, in splits (children are later nodes, so one reverse pass is enough)."""
    feature = np.asarray(arrays["feature"])
    depth = np.zeros(feature.size, np.int64)
    for k in range(feature.size - 1, -1, -1):
        if feature[k] >= 0:
            depth[k] = 1 + max(depth[int(arrays["left"][k])], depth[int(arrays["right"][k])])
    return int(max(depth[int(r)] for r in arrays["roots"]))


# -- walking the flat forest ----------------------------------------------------------------------------------------------

def forest_predict(header: np.ndarray, arrays: Mapping[str, np.ndarray], x: Any) -> np.ndarray:
    """The flat forest's score for each row of x (numpy reference for the C++ scorer). Rows are float32. The sum is
    taken in tree order in float32, as the C++ code does. Mode 0 divides by the number of trees."""
    xs = np.asarray(x, np.float32)
    if xs.ndim != 2:
        raise ValueError("x must be a 2-D array of rows")
    feature, thr = np.asarray(arrays["feature"]), np.asarray(arrays["threshold"], np.float32)
    left, right = np.asarray(arrays["left"]), np.asarray(arrays["right"])
    value = np.asarray(arrays["value"], np.float32)
    rows = np.arange(xs.shape[0])
    total = np.zeros(xs.shape[0], np.float32)
    steps = _depth(arrays)
    for root in np.asarray(arrays["roots"]):
        idx = np.full(xs.shape[0], int(root), np.int64)
        for _ in range(steps):
            f = feature[idx]
            leaf = f < 0
            go_left = xs[rows, np.maximum(f, 0)] <= thr[idx]
            idx = np.where(leaf, idx, np.where(go_left, left[idx], right[idx]))
        total = (total + value[idx]).astype(np.float32)
    if int(header[1]) == MODE_MEAN:
        total = (total / np.float32(len(arrays["roots"]))).astype(np.float32)
    return total


def forest_apply(arrays: Mapping[str, np.ndarray], x: Any) -> np.ndarray:
    """The global leaf node id that each row of x reaches in each tree: int64 array (rows, trees). Subtract the tree's
    root to get the tree-local node id that scikit-learn's apply() returns."""
    xs = np.asarray(x, np.float32)
    if xs.ndim != 2:
        raise ValueError("x must be a 2-D array of rows")
    feature, thr = np.asarray(arrays["feature"]), np.asarray(arrays["threshold"], np.float32)
    left, right = np.asarray(arrays["left"]), np.asarray(arrays["right"])
    roots = np.asarray(arrays["roots"], np.int64)
    rows = np.arange(xs.shape[0])
    out = np.zeros((xs.shape[0], roots.size), np.int64)
    steps = _depth(arrays)
    for t, root in enumerate(roots):
        idx = np.full(xs.shape[0], int(root), np.int64)
        for _ in range(steps):
            f = feature[idx]
            leaf = f < 0
            go_left = xs[rows, np.maximum(f, 0)] <= thr[idx]
            idx = np.where(leaf, idx, np.where(go_left, left[idx], right[idx]))
        out[:, t] = idx
    return out


def leaf_union_masks(leaf_ids: Any, need: Any) -> Tuple[np.ndarray, np.ndarray]:
    """The union rule of a leaf. leaf_ids: global leaf node ids, int (rows, trees), from forest_apply. need: bool
    (rows, cells). Returns (ids, masks): ids are the distinct leaf ids in ascending order, masks[i] is the OR of the
    need rows of every training row that reaches leaf ids[i] (bool (len(ids), cells)). Leaves are global ids, so leaves
    of different trees never mix. A leaf that no training row reaches is absent from ids."""
    ids_in = np.asarray(leaf_ids, np.int64)
    nd = np.asarray(need, bool)
    if ids_in.ndim != 2:
        raise ValueError("leaf_ids must be (rows, trees)")
    if nd.ndim != 2 or nd.shape[0] != ids_in.shape[0]:
        raise ValueError("need must be (rows, cells) with the same rows as leaf_ids")
    trees = ids_in.shape[1]
    flat_ids = ids_in.reshape(-1)
    rep = np.repeat(nd, trees, axis=0)  # flat position r * trees + t holds need[r]
    ids, inv = np.unique(flat_ids, return_inverse=True)
    masks = np.zeros((ids.size, nd.shape[1]), bool)
    np.logical_or.at(masks, inv.reshape(-1), rep)
    return ids, masks


# -- reading the library's trees -------------------------------------------------------------------------------------------

def sklearn_nodes(model: Any, output_value: bool = True) -> List[List[Dict[str, Any]]]:
    """Node lists of a fitted scikit-learn forest regressor. With output_value, each leaf carries the mean target of the
    first output (single-output models). With output_value False the leaves carry 0.0: the leaf ids are then all that
    is used (the mask forests, whose leaves hold a whole cell mask, not one number)."""
    out: List[List[Dict[str, Any]]] = []
    for est in model.estimators_:
        t = est.tree_
        nodes = []
        for i in range(t.node_count):
            leaf = t.children_left[i] == -1
            val = float(t.value[i][0][0]) if output_value else 0.0
            nodes.append({"feature": -1 if leaf else int(t.feature[i]), "threshold": float(t.threshold[i]),
                          "left": int(t.children_left[i]), "right": int(t.children_right[i]), "value": val})
        out.append(nodes)
    return out


def lightgbm_nodes(booster: Any) -> List[List[Dict[str, Any]]]:
    """Node lists of a LightGBM model dumped as JSON. The raw prediction is the sum of every tree's leaf value; the
    learning rate is inside the leaves and the initial score is inside the first tree's leaves, so there is no separate
    term. check_flat_parity compares the flat file with booster.predict(raw_score=True) and fails on a mismatch. Only
    numeric '<=' splits are taken."""
    dump = booster.dump_model()
    out: List[List[Dict[str, Any]]] = []

    def walk(node: Dict[str, Any], nodes: List[Dict[str, Any]]) -> int:
        idx = len(nodes)
        nodes.append({})
        if "leaf_value" in node:
            nodes[idx] = {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": float(node["leaf_value"])}
            return idx
        if node.get("decision_type") != "<=":
            raise ValueError(f"unsupported LightGBM split {node.get('decision_type')!r}; the flat format takes '<=' only")
        li = walk(node["left_child"], nodes)
        ri = walk(node["right_child"], nodes)
        nodes[idx] = {"feature": int(node["split_feature"]), "threshold": float(node["threshold"]), "left": li,
                      "right": ri, "value": 0.0}
        return idx

    for tree in dump["tree_info"]:
        nodes: List[Dict[str, Any]] = []
        walk(tree["tree_structure"], nodes)
        out.append(nodes)
    return out


# -- checks ------------------------------------------------------------------------------------------------------------------

def check_flat_parity(flat: Any, reference: Any, what: str, tol: float = PARITY_TOLERANCE) -> float:
    """The largest absolute difference between the flat values and the reference values. Raises ParityError above tol,
    on a length mismatch, on an empty input, or on a non-finite value. Leaf ids are compared as floats: integers below
    2**24 are exact, so any different leaf fails."""
    a = np.asarray(flat, np.float64).reshape(-1)
    b = np.asarray(reference, np.float64).reshape(-1)
    if a.size != b.size or a.size == 0:
        raise ParityError(f"{what}: {a.size} flat values against {b.size} reference values")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ParityError(f"{what}: a value is not finite")
    worst = float(np.max(np.abs(a - b)))
    if worst > float(tol):
        raise ParityError(f"{what}: the flat file differs from the reference by {worst:.6g} (limit {tol:g})")
    return worst
