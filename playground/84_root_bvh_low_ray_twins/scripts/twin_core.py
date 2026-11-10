"""
Idea 84 (why idea 75's gain vanishes at 32 rays per side): the pure rules of the symmetric design. Arrays in, numbers
out; no binaries, no data, no import of another idea. Plan: .ignore/implementation/plan_root_bvh_low_ray_twins.md.

In the symmetric design every tree of a view is timed as two separate copies: `sah` and `sah_b` (the default SAH
tree), `plain` and `plain_b` (plain bvh-index), `pick` and `pick_b` (idea 75's joined tree for the view's plane). On a
view whose picked plane is rejected the pick IS plain bvh-index, so only the first four arms are timed and the pick
takes plain's two times. Tree ids are idea 80's: -2 the default SAH, -1 plain bvh-index, 0..152 a joined plane.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

SAH_TREE = -2
PLAIN_TREE = -1
TWIN_ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain", "plain_b", "pick", "pick_b")
PAIRS: Dict[str, Tuple[str, str]] = {"sah": ("sah", "sah_b"), "plain": ("plain", "plain_b"), "pick": ("pick", "pick_b")}


def twin_arm_rows(views: Sequence[int], picks: Sequence[int], rejected: Sequence[bool]) -> List[Tuple[int, str, int]]:
    """(view, arm, tree) lines for idea 80's tool, a view's lines consecutive: two copies of the default SAH tree, two
    of plain bvh-index and, unless the view's plane is rejected, two of its joined tree. Views are sorted by (pick
    plane, view), so a tree is built for a run of views and released."""
    if not len(views) == len(picks) == len(rejected):
        raise ValueError(f"{len(views)} views, {len(picks)} picks, {len(rejected)} rejected flags")
    rows: List[Tuple[int, str, int]] = []
    for i in sorted(range(len(views)), key=lambda j: (int(picks[j]), int(views[j]))):
        v, p = int(views[i]), int(picks[i])
        if not 0 <= p < 153:
            raise ValueError(f"pick {p} for view {v} is not a plane 0..152")
        rows += [(v, "sah", SAH_TREE), (v, "sah_b", SAH_TREE), (v, "plain", PLAIN_TREE), (v, "plain_b", PLAIN_TREE)]
        if not bool(rejected[i]):
            rows += [(v, "pick", p), (v, "pick_b", p)]
    return rows


def twin_series(rows: Sequence[Mapping[str, Any]], views: Sequence[int], picks: Sequence[int],
                rejected: Sequence[bool], key: str) -> Dict[str, np.ndarray]:
    """arm -> `key` per view, in the order of `views`, for the six arms. On a rejected view `pick` and `pick_b` take
    the values of `plain` and `plain_b`. Raises unless the rows are exactly those `twin_arm_rows` asks for, each on the
    tree it was asked to trace."""
    table: Dict[Tuple[int, str], Mapping[str, Any]] = {}
    for r in rows:
        k = (int(r["view"]), str(r["arm"]))
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice")
        table[k] = r
    expected = sum(4 if bool(x) else 6 for x in rejected)
    if len(table) != expected:
        raise ValueError(f"{len(table)} timed rows, expected {expected}")

    def take(view: int, arm: str, tree: int) -> float:
        if (view, arm) not in table:
            raise ValueError(f"view {view} has no arm {arm}")
        row = table[(view, arm)]
        if int(row["tree"]) != tree:
            raise ValueError(f"view {view} arm {arm} was timed on tree {row['tree']}, expected {tree}")
        return float(row[key])

    out: Dict[str, List[float]] = {a: [] for a in TWIN_ARMS}
    for v, p, rej in zip(views, picks, rejected):
        v = int(v)
        out["sah"].append(take(v, "sah", SAH_TREE))
        out["sah_b"].append(take(v, "sah_b", SAH_TREE))
        out["plain"].append(take(v, "plain", PLAIN_TREE))
        out["plain_b"].append(take(v, "plain_b", PLAIN_TREE))
        if bool(rej):
            out["pick"].append(out["plain"][-1])
            out["pick_b"].append(out["plain_b"][-1])
        else:
            out["pick"].append(take(v, "pick", int(p)))
            out["pick_b"].append(take(v, "pick_b", int(p)))
    return {a: np.asarray(x, np.float64) for a, x in out.items()}


def pair_sum(series: Mapping[str, np.ndarray], tree: str) -> np.ndarray:
    """The time of a tree on each view: the sum of its two copies' medians."""
    first, second = PAIRS[tree]
    return np.asarray(series[first], np.float64) + np.asarray(series[second], np.float64)


def unit_name(mesh: str, design: str, rays: int) -> str:
    return f"{mesh}__{design}{int(rays)}"
