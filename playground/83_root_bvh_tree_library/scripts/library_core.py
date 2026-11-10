"""
Idea 83 (a small tree library for idea 75's root split): the pure rules of the flow. Arrays in, numbers out; no
binaries, no data, no import of another idea. Plan: .ignore/implementation/plan_root_bvh_tree_library.md.

A library is a list of joined planes chosen on training views only, plus plain bvh-index, which is always kept as the
fallback and is not counted in K. A tree id is a plane 0..152, PLAIN_TREE (-1) or SAH_TREE (-2), as idea 80's tool
reads them.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

SAH_TREE = -2
PLAIN_TREE = -1
BASE_ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain")
SPARE_ARM = "plain_spare"


def lib_arm(k: int) -> str:
    return f"lib{int(k)}"


# -- the library ---------------------------------------------------------------------------------------------------

def greedy_library(priced: np.ndarray, plain: np.ndarray, fit_rows: Sequence[int], max_k: int) -> Tuple[List[int], List[float]]:
    """(planes in the order chosen, pooled fit-row cost after each step, starting with plain bvh-index alone).

    `priced` is (views, planes) with a rejected plane priced as plain. Each step adds the plane that most lowers the
    pooled cost over `fit_rows` of the best tree in the library per view; ties go to the lowest plane index. It stops at
    `max_k` planes, or earlier when no plane lowers the cost. Only fit rows are read."""
    fit = np.asarray(fit_rows, np.int64).reshape(-1)
    if fit.size == 0 or int(max_k) < 0:
        raise ValueError(f"need fit rows and max_k >= 0, got {fit.size} rows and max_k {max_k}")
    sub = np.asarray(priced, np.float64)[fit]
    current = np.asarray(plain, np.float64)[fit].copy()
    if not (np.isfinite(sub).all() and np.isfinite(current).all()):
        raise ValueError("a fit-row cost is not finite; price rejected planes as plain first")
    planes: List[int] = []
    curve: List[float] = [float(current.sum())]
    while len(planes) < int(max_k):
        # Every term is >= 0 and exactly 0 where a plane does not help, so a plane with no gain sums to exactly 0.
        gains = (current[:, None] - np.minimum(current[:, None], sub)).sum(axis=0)
        best = int(np.argmax(gains))
        if not gains[best] > 0.0:
            break
        planes.append(best)
        current = np.minimum(current, sub[:, best])
        curve.append(float(current.sum()))
    return planes, curve


def library_matrix(priced: np.ndarray, plain: np.ndarray, planes: Sequence[int]) -> np.ndarray:
    """(views, len(planes) + 1): one column per library plane, in library order, then plain bvh-index."""
    cols = [np.asarray(priced, np.float64)[:, int(p)] for p in planes] + [np.asarray(plain, np.float64)]
    return np.stack(cols, axis=1)


def column_trees(planes: Sequence[int]) -> np.ndarray:
    """The tree id of each column of `library_matrix`."""
    return np.asarray([int(p) for p in planes] + [PLAIN_TREE], np.int64)


def full_pick_trees(joined: np.ndarray, rows: Sequence[int], picks: Sequence[int]) -> np.ndarray:
    """The tree idea 75's full pick really traces on each row: its plane, or plain bvh-index when the plane is rejected."""
    rows, picks = np.asarray(rows, np.int64), np.asarray(picks, np.int64)
    return np.where(np.isfinite(np.asarray(joined, np.float64)[rows, picks]), picks, PLAIN_TREE).astype(np.int64)


def tree_costs(joined: np.ndarray, plain: np.ndarray, rows: Sequence[int], trees: Sequence[int]) -> np.ndarray:
    """The recorded counted cost of tree trees[i] on rows[i]. Raises on a rejected plane: no arm may trace one."""
    rows, trees = np.asarray(rows, np.int64), np.asarray(trees, np.int64)
    out = np.asarray(plain, np.float64)[rows].copy()
    is_plane = trees >= 0
    out[is_plane] = np.asarray(joined, np.float64)[rows[is_plane], trees[is_plane]]
    if (trees < PLAIN_TREE).any() or not np.isfinite(out).all():
        raise ValueError("an arm's tree is neither plain bvh-index nor a usable plane")
    return out


# -- the arms file ---------------------------------------------------------------------------------------------------

def plane_arm(tree: int) -> str:
    return f"p{int(tree)}"


def arm_rows(views: Sequence[int], arm_trees: Mapping[str, Sequence[int]], order_by: str) -> List[Tuple[int, str, int]]:
    """(view, arm, tree) lines for idea 80's tool: per view `sah` and `sah_b` (two copies of the default SAH tree),
    `plain`, then one line per distinct plane any arm uses on that view, named p<plane>. Views are sorted by the tree of
    arm `order_by`, then by view, so a tree is built for a run of views and released.

    A view on which every arm traces plain bvh-index gets a second plain line, SPARE_ARM, whose time no arm reads: with
    only sah, sah_b and plain, the tool has no order that keeps the two SAH copies apart from the second round on."""
    n = len(views)
    for name, trees in arm_trees.items():
        if len(trees) != n:
            raise ValueError(f"arm {name}: {len(trees)} trees for {n} views")
    order = sorted(range(n), key=lambda i: (int(arm_trees[order_by][i]), int(views[i])))
    rows: List[Tuple[int, str, int]] = []
    for i in order:
        v = int(views[i])
        rows += [(v, "sah", SAH_TREE), (v, "sah_b", SAH_TREE), (v, "plain", PLAIN_TREE)]
        planes = sorted({int(trees[i]) for trees in arm_trees.values()} - {PLAIN_TREE})
        for t in planes:
            if not 0 <= t < 153:
                raise ValueError(f"tree {t} for view {v} is not plain bvh-index or a plane 0..152")
            rows.append((v, plane_arm(t), t))
        if not planes:
            rows.append((v, SPARE_ARM, PLAIN_TREE))
    return rows


def arm_series(rows: Sequence[Mapping[str, Any]], views: Sequence[int], arm_trees: Mapping[str, Sequence[int]],
               key: str) -> Dict[str, np.ndarray]:
    """name -> `key` per view, in the order of `views`, for sah, sah_b, plain and every arm of `arm_trees`. An arm takes
    the value of the row that timed its tree on that view. Raises unless the rows are exactly those `arm_rows` asks for,
    each on the tree it was asked to trace. A SPARE_ARM row is expected where every arm is on plain, and is not read."""
    table: Dict[Tuple[int, str], Mapping[str, Any]] = {}
    for r in rows:
        k = (int(r["view"]), str(r["arm"]))
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice")
        table[k] = r
    used = set()

    def take(view: int, arm: str, tree: int) -> float:
        if (view, arm) not in table:
            raise ValueError(f"view {view} has no arm {arm}")
        row = table[(view, arm)]
        if int(row["tree"]) != tree:
            raise ValueError(f"view {view} arm {arm} was timed on tree {row['tree']}, expected {tree}")
        used.add((view, arm))
        return float(row[key])

    base_tree = {"sah": SAH_TREE, "sah_b": SAH_TREE, "plain": PLAIN_TREE}
    out: Dict[str, np.ndarray] = {a: np.array([take(int(v), a, base_tree[a]) for v in views], np.float64) for a in BASE_ARMS}
    for name, trees in arm_trees.items():
        out[name] = np.array([take(int(v), "plain" if int(t) == PLAIN_TREE else plane_arm(int(t)), int(t))
                              for v, t in zip(views, trees)], np.float64)
    for i, v in enumerate(views):
        if all(int(trees[i]) == PLAIN_TREE for trees in arm_trees.values()):
            take(int(v), SPARE_ARM, PLAIN_TREE)
    if len(used) != len(table):
        raise ValueError(f"{len(table) - len(used)} timed rows belong to no arm")
    return out


# -- memory ----------------------------------------------------------------------------------------------------------

def library_bytes(trees: Sequence[Mapping[str, Any]], planes: Sequence[int]) -> int:
    """Bytes of the library's joined trees plus plain bvh-index, from the tool's trees file."""
    wanted = {int(p) for p in planes} | {PLAIN_TREE}
    found = [t for t in trees if int(t["tree"]) in wanted and t["status"] == "ok"]
    if len(found) != len(wanted):
        raise ValueError(f"{len(wanted) - len(found)} library trees are missing from the trees file or rejected")
    return int(sum(int(t["bytes"]) for t in found))


# -- the swap measurement --------------------------------------------------------------------------------------------

def swap_partners(trees: Sequence[int], library: Sequence[int]) -> Optional[np.ndarray]:
    """For each view, the other tree its picked tree is swapped against: the most picked tree over all views that
    differs from the view's own (ties to the lowest tree id). When every view picks one tree, the first member of
    `library` that differs, then plain bvh-index. None when the library holds plain bvh-index alone."""
    trees = np.asarray(trees, np.int64)
    values, counts = np.unique(trees, return_counts=True)
    ranked = [int(v) for v, _ in sorted(zip(values.tolist(), counts.tolist()), key=lambda vc: (-vc[1], vc[0]))]
    ranked += [int(t) for t in list(library) + [PLAIN_TREE] if int(t) not in ranked]
    if len(ranked) < 2:
        return None
    return np.asarray([next(t for t in ranked if t != int(own)) for own in trees], np.int64)


def write_swap(path: Path, views: Sequence[int], trees: Sequence[int], others: Sequence[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("view,tree,other\n" + "".join(f"{int(v)},{int(t)},{int(o)}\n"
                                                    for v, t, o in zip(views, trees, others))).encode("utf-8"))


def _unit(vectors: np.ndarray) -> np.ndarray:
    v = np.asarray(vectors, np.float64)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def write_knn_fit(path: Path, data: Any, fit_rows: Sequence[int], matrix: np.ndarray) -> None:
    """dx,dy,dz,logr,shell,sah,c0..cN per fit row: what the C++ lookup is fitted on. repr() round-trips a double."""
    fit = np.asarray(fit_rows, np.int64)
    direction = _unit(np.asarray(data.key_direction)[fit])
    logr = np.asarray(data.key_log_radius, np.float64)[fit]
    shell = np.asarray(data.shell_id)[fit]
    sah = np.asarray(data.sah, np.float64)[fit]
    cost = np.asarray(matrix, np.float64)[fit]
    lines = ["dx,dy,dz,logr,shell,sah," + ",".join(f"c{j}" for j in range(cost.shape[1]))]
    for i in range(len(fit)):
        cells = [repr(float(x)) for x in (*direction[i], logr[i])] + [str(int(shell[i])), repr(float(sah[i]))]
        lines.append(",".join(cells + [repr(float(c)) for c in cost[i]]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def write_knn_query(path: Path, data: Any, query_rows: Sequence[int]) -> None:
    """view,dx,dy,dz,logr,shell per query row, in the order of `query_rows`."""
    rows = np.asarray(query_rows, np.int64)
    direction = _unit(np.asarray(data.key_direction)[rows])
    logr = np.asarray(data.key_log_radius, np.float64)[rows]
    shell = np.asarray(data.shell_id)[rows]
    lines = ["view,dx,dy,dz,logr,shell"]
    for i in range(len(rows)):
        lines.append(",".join([str(int(rows[i]))] + [repr(float(x)) for x in (*direction[i], logr[i])] + [str(int(shell[i]))]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


FRAME_COLUMNS = ["view", "tree", "other", "swap_ns", "same_ns", "knn_column"]


def read_frame(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """(header words, rows) of nosp_x83_frame's output."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            for word in line[1:].split():
                if "=" in word:
                    key, _, value = word.partition("=")
                    header[key] = value
        elif line.strip():
            body.append(line)
    if not body or body[0].split(",") != FRAME_COLUMNS:
        raise ValueError(f"{path}: columns {body[0] if body else None!r}, expected {FRAME_COLUMNS}")
    rows = []
    for line in body[1:]:
        f = line.split(",")
        rows.append({"view": int(f[0]), "tree": int(f[1]), "other": int(f[2]), "swap_ns": float(f[3]),
                     "same_ns": float(f[4]), "knn_column": int(f[5])})
    return header, rows


def frame_header_problems(header: Mapping[str, str]) -> List[str]:
    return [f"{key}={header.get(key)!r}, expected 1 (AC power)" for key in ("power_start", "power_end")
            if header.get(key) != "1" and header.get("allow_battery") != "1"]


def payback_rays(fixed_ns: float, base_ns_per_ray: float, pick_ns_per_ray: float) -> float:
    """Rays per frame at which a fixed per-frame cost is paid back by the per-ray saving. +inf when nothing is saved."""
    saved = base_ns_per_ray - pick_ns_per_ray
    if not all(np.isfinite(v) for v in (fixed_ns, base_ns_per_ray, pick_ns_per_ray)):
        return float("nan")
    if fixed_ns <= 0.0:
        return 0.0
    return fixed_ns / saved if saved > 0.0 else float("inf")
