"""
Idea 40: idea 29's three confidence signals, on structure entrants instead of plane bins.

Idea 29's C++ gate reads plane-bin cost vectors, so it cannot read a sidecar. This module holds the
same definitions (include/nosp/neural/KnnConfidenceGate.hpp) over a view's measured entrant costs:

    s_dist    distance to the k-th neighbour / median leave-one-out k-th distance of the index
    s_margin  (votes of the top entrant - votes of the runner-up) / k; a neighbour votes its winner
    s_agree   min over the k neighbours of the retention of the proposed entrant

Retention follows ComputeRetentionVerdict, with the default entrant where idea 29 has SAH:
    flat      (baseline - best) / baseline < epsilon: passes when cost <= best * (1 + epsilon)
    otherwise rho = (baseline - cost) / (baseline - best): passes when rho >= threshold

An index holds one mesh's training views and nothing else. A query from another mesh raises, since
idea 31 measured cross-mesh kNN failing on 0/5 meshes. No signal is computed from the query's own
costs: those are labels, and a deployed policy does not have them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np


@dataclass(frozen=True)
class PoseQuery:
    mesh: str
    encoded: np.ndarray  # (POSE_DIM,) float32, selector_core.encode_poses


def retention_verdict(costs: np.ndarray, baseline: float, entrant: int, *, epsilon_flat: float,
                      retention: float) -> Tuple[bool, bool, float]:
    """(flat, passes, rho) of `entrant` on one view. rho is NaN on a flat view. A cost of +inf is
    an entrant with no measured cost: it never passes."""
    held = float(costs[entrant])
    best = float(np.min(costs))
    if not math.isfinite(best) or not (math.isfinite(baseline) and baseline > 0.0) or (baseline - best) / baseline < epsilon_flat:
        return True, math.isfinite(best) and held <= best * (1.0 + epsilon_flat), math.nan
    rho = (baseline - held) / (baseline - best)
    return False, rho >= retention, rho


class KnnIndex:
    """One mesh's training views: keys, measured costs and winners. Rows of the arrays are the
    training views only, so a calibration or test view can never be its own neighbour."""

    def __init__(self, mesh: str, keys: np.ndarray, costs: np.ndarray, baseline: np.ndarray, winners: np.ndarray,
                 *, epsilon_flat: float, retention: float):
        self.mesh = mesh
        self.keys = np.asarray(keys, np.float64)
        self.costs = np.asarray(costs, np.float64)
        self.baseline = np.asarray(baseline, np.float64)
        self.winners = np.asarray(winners, np.int64)
        self.epsilon_flat = float(epsilon_flat)
        self.retention = float(retention)
        if not len(self.keys) == len(self.costs) == len(self.baseline) == len(self.winners) or not len(self.keys):
            raise ValueError("a kNN index needs one key, cost row, baseline and winner per training view")
        if np.any(self.winners < 0):
            raise ValueError(f"mesh {mesh}: a training view has no measured winner, so it cannot vote")
        self._median_kth: Dict[int, float] = {}

    def nearest(self, pose: PoseQuery, k: int) -> Tuple[np.ndarray, np.ndarray]:
        """(rows, distances), nearest first. Equal distances keep the lower row, as PoseKnnIndex does."""
        if pose.mesh != self.mesh:
            raise ValueError(f"kNN is same-mesh only: a pose of {pose.mesh!r} queried the index of {self.mesh!r}")
        dist = np.linalg.norm(self.keys - np.asarray(pose.encoded, np.float64), axis=1)
        order = np.argsort(dist, kind="stable")[:k]
        return order, dist[order]

    def median_kth(self, k: int) -> float:
        """Median leave-one-out k-th distance, 1 when undefined (as in KnnConfidenceGate)."""
        if k not in self._median_kth:
            kth = []
            if len(self.keys) > k:
                for row in self.keys:  # sorted position k: position 0 is the key itself
                    kth.append(np.partition(np.linalg.norm(self.keys - row, axis=1), k)[k])
            median = float(np.median(kth)) if kth else 0.0
            self._median_kth[k] = median if median > 0.0 else 1.0
        return self._median_kth[k]

    def vote(self, rows: np.ndarray) -> Tuple[int, int, int]:
        """(top entrant, its votes, the runner-up's votes). A tie goes to the entrant whose first
        voter ranks nearest."""
        votes: Dict[int, int] = {}
        for winner in self.winners[rows]:  # a dict keeps first-voter order, and max() keeps the first maximum
            votes[int(winner)] = votes.get(int(winner), 0) + 1
        top = max(votes, key=lambda e: votes[e])
        return top, votes[top], max((v for e, v in votes.items() if e != top), default=0)


def signals(pose: PoseQuery, knn_index: KnnIndex, k: int, *, proposed: Optional[int] = None) -> Tuple[float, float, float]:
    """(s_dist, s_margin, s_agree) from the neighbours' measured entrant costs. `proposed` is the
    entrant s_agree judges: the neighbours' vote by default (idea 29's G1), or the selector's
    choice (G2, the held plane). The margin is always the vote's."""
    rows, dist = knn_index.nearest(pose, k)
    top, top_votes, runner_up = knn_index.vote(rows)
    entrant = top if proposed is None else int(proposed)
    agree = math.inf
    for row in rows:
        flat, passes, rho = retention_verdict(knn_index.costs[row], float(knn_index.baseline[row]), entrant,
                                              epsilon_flat=knn_index.epsilon_flat, retention=knn_index.retention)
        agree = min(agree, (1.0 if passes else 0.0) if flat else rho)
    return float(dist[-1]) / knn_index.median_kth(k), (top_votes - runner_up) / k, agree
