"""
Idea 177: two baselines that need no network, as picks and nothing else. numpy only.

  nearest-trained-view lookup   a test view answers with the measured best split (axis, t) of the training view
                                at the nearest training direction and the same distance. Idea 22's knn_baseline
                                idea, turned into a pick that nosp_pred_eval rebuilds and traces.
  best fixed plane              the one cell of the 153-cell grid that is cheapest over the training views
                                (idea 56's best constant cell); a view that rejects it costs its SAH tree, as
                                nosp_pred_eval scores a rejected pick.

Both read training views only. Only (view, axis, t) rows leave this module: the cost of a pick is measured by the
tool, never taken from here.
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

import numpy as np

AXIS_FAMILY = 0
OFFSETS_PER_AXIS = 51
CANDIDATE_COUNT = 153


def root_row(view: int, axis: int, t: float) -> List[float]:
    """A nosp_predictions root row: viewId, familyId, axis, t, 0, 0."""
    if int(axis) not in (0, 1, 2) or not np.isfinite(t):
        raise ValueError(f"view {view}: axis {axis}, t {t} is not a split")
    return [int(view), AXIS_FAMILY, int(axis), float(min(max(float(t), 0.0), 1.0)), 0.0, 0.0]


def candidate_params(candidate: int) -> Tuple[int, float]:
    """(axis, t) of a cell of the cost vector: axis * 51 + step, t = step / 50."""
    if not 0 <= int(candidate) < CANDIDATE_COUNT:
        raise ValueError(f"candidate {candidate} is outside 0..{CANDIDATE_COUNT - 1}")
    axis, step = divmod(int(candidate), OFFSETS_PER_AXIS)
    return axis, step / (OFFSETS_PER_AXIS - 1)


def best_constant_cell(train_costs: np.ndarray, train_sah: np.ndarray) -> int:
    """The cell with the lowest summed cost over the training views. A view where a cell is rejected (non-finite)
    is charged its SAH cost for that cell. A tie goes to the lowest cell id."""
    costs = np.asarray(train_costs, np.float64)
    sah = np.asarray(train_sah, np.float64)
    if costs.ndim != 2 or costs.shape[1] != CANDIDATE_COUNT or len(sah) != len(costs) or not len(costs):
        raise ValueError(f"costs {costs.shape} and SAH {sah.shape} are not (N, {CANDIDATE_COUNT}) and (N,)")
    charged = np.where(np.isfinite(costs), costs, sah[:, None])
    return int(np.argmin(charged.sum(axis=0)))


def constant_cost(costs: np.ndarray, sah: np.ndarray, cell: int) -> np.ndarray:
    """The label grid's cost of one fixed cell per view (rejected -> the view's SAH cost). For the headroom check
    only; the scored number comes from the tool."""
    col = np.asarray(costs, np.float64)[:, int(cell)]
    return np.where(np.isfinite(col), col, np.asarray(sah, np.float64))


def constant_rows(views: Sequence[int], cell: int) -> List[List[float]]:
    axis, t = candidate_params(cell)
    return [root_row(v, axis, t) for v in views]


def nearest_train_views(test_views: Sequence[int], unit_directions: np.ndarray, train_directions: Sequence[int],
                        directions: int) -> np.ndarray:
    """For each test view: the training view at the nearest training direction, in the same shell."""
    views = np.asarray(test_views, np.int64)
    train = np.asarray(train_directions, np.int64)
    dirs = np.asarray(unit_directions, np.float64)
    if dirs.shape != (int(directions), 3) or not len(train):
        raise ValueError(f"directions {dirs.shape} for {directions} directions, {len(train)} training directions")
    d_of, shell_of = views % int(directions), views // int(directions)
    if np.isin(d_of, train).any():
        raise ValueError("a test view lies on a training direction: the lookup would read its own answer")
    nearest = np.empty(len(views), np.int64)
    for start in range(0, len(views), 4096):
        nearest[start:start + 4096] = (dirs[d_of[start:start + 4096]] @ dirs[train].T).argmax(axis=1)
    return shell_of * int(directions) + train[nearest]


def lookup_rows(test_views: Sequence[int], unit_directions: np.ndarray, train_directions: Sequence[int], directions: int,
                best_axis: np.ndarray, best_t: np.ndarray) -> List[List[float]]:
    """The lookup's picks: each test view takes (bestAxis, bestT) of its nearest training view."""
    source = nearest_train_views(test_views, unit_directions, train_directions, directions)
    return [root_row(v, int(best_axis[s]), float(best_t[s])) for v, s in zip(np.asarray(test_views, np.int64), source)]
