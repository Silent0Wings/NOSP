"""
Idea 40: the three-tier policy, its folds, its calibration and its scoring.

    selector     idea 46's choice, when the neighbours' signals for that choice pass
    knn          the neighbours' vote, when their signals for the vote pass
    global_best  the default entrant otherwise

Each tier has its own thresholds, fitted by idea 29's fit_gate.py on the calibration fold. fit_gate
finds no setting when none reaches its precision bound, and an infeasible tier then never fires:
nothing replaces it, and if both are infeasible the policy is the default entrant.

The default entrant is the cheapest on the training and calibration views. Idea 14's global best is
computed over the whole sidecar, held-out views included, so a policy may not read it. It remains
the gate's baseline. Choices read no held-out cost, and each is scored by a lookup (rule 9).
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

import numpy as np

_scripts = Path(__file__).resolve().parent
_playground = _scripts.parents[1]
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: both folders hold a run_flow.py, and this idea's own must win.
for _other in (_playground / "46_per_view_selection_regret_loss" / "scripts", _playground / "29_knn_confidence_gate" / "scripts"):
    if str(_other) not in sys.path:
        sys.path.append(str(_other))

import entrant_confidence as EC  # noqa: E402
import fit_gate as FG  # noqa: E402
import selector_core as C  # noqa: E402

SOURCES: Tuple[str, ...] = ("selector", "knn", "global_best")

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow
# imports through another idea's folder. These reach this flow that way, so Params carries their
# sha256 and a change re-runs it (plan Stage 1, Item 4).
PINNED: Tuple[str, ...] = ("playground/46_per_view_selection_regret_loss/scripts/selector_core.py",
                           "playground/46_per_view_selection_regret_loss/scripts/train_selector.py",
                           "playground/29_knn_confidence_gate/scripts/fit_gate.py",
                           "tools/training/nosp_struct_schema.py",
                           "tools/training/dataset_preprocessor.py",
                           "tools/training/onnx_provenance.py")


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


@dataclass(frozen=True)
class Choice:
    entrant: int
    source: Literal["selector", "knn", "global_best"]


@dataclass(frozen=True)
class Thresholds:
    k: int
    selector: Optional[Dict[str, float]]  # agree, margin, dist; None: infeasible, the tier never fires
    knn: Optional[Dict[str, float]]
    default_entrant: int


@dataclass(frozen=True)
class Folds:
    train: np.ndarray
    calibration: np.ndarray
    test: np.ndarray


# -- folds ------------------------------------------------------------------------------

def _refuse_shared_direction(poses: C.Poses, a: np.ndarray, b: np.ndarray, what: str) -> None:
    if np.max(poses.directions[a] @ poses.directions[b].T) > C.SAME_DIRECTION_COS:
        raise ValueError(f"{what}: one direction is in both folds")


def three_folds(poses: C.Poses, split: str, cfg: Mapping[str, Any]) -> Folds:
    """Test is idea 46's held-out fold. Calibration comes out of the rest, so the selector and the
    kNN index see neither fold. The folds partition the views, and a direction stays in one."""
    pool, test = C.split_views(poses, split, **cfg["splits"][split])
    rule = cfg["calibration"][split]
    if split == "interleaved":
        if rule["residue"] % cfg["splits"][split]["modulus"] == 0:
            raise ValueError("the calibration residue is the held-out one")
        chosen = poses.view_ids[pool] % cfg["splits"][split]["modulus"] == rule["residue"]
    elif split == "cap_holdout":
        chosen = poses.directions[pool, 1] > rule["min_direction_y"]
    else:
        raise ValueError(f"no calibration rule for split {split!r}")
    calibration, train = pool[chosen], pool[~chosen]
    if not len(calibration) or not len(train):
        raise ValueError(f"split {split!r}: {len(train)} training and {len(calibration)} calibration views")
    _refuse_shared_direction(poses, calibration, train, f"split {split!r} calibration / train")
    _refuse_shared_direction(poses, calibration, test, f"split {split!r} calibration / test")
    return Folds(train, calibration, test)


def default_entrant(table: C.CostTable, rows: np.ndarray) -> int:
    """Measured on every one of `rows`, with the lowest mean there. Refuses when none is."""
    costs = table.costs[rows]
    usable = np.isfinite(costs).all(axis=0)
    if not usable.any():
        raise ValueError("no entrant has a measured cost on every training and calibration view")
    return int(np.flatnonzero(usable)[np.argmin(costs[:, usable].mean(axis=0))])


def build_index(mesh: str, poses: C.Poses, table: C.CostTable, train: np.ndarray, default: int, fit: Mapping[str, Any]) -> EC.KnnIndex:
    return EC.KnnIndex(mesh, C.encode_poses(poses)[train], table.costs[train], table.costs[train, default], table.winner[train],
                       epsilon_flat=fit["epsilon_flat"], retention=fit["retention"])


# -- the decision -----------------------------------------------------------------------

def accepts(signal: Tuple[float, float, float], thresholds: Optional[Mapping[str, float]]) -> bool:
    """fit_gate.accept_mask on one pose: float32 comparisons, and NaN never passes. It leaves out
    the mask's flat test, since a deployed policy cannot know a view is flat."""
    if thresholds is None:
        return False
    dist, margin, agree = (np.float32(s) for s in signal)
    return bool(agree >= np.float32(thresholds["agree"]) and margin >= np.float32(thresholds["margin"])
                and dist <= np.float32(thresholds["dist"]))


def selector_choice(pose: EC.PoseQuery, selector: Callable[[np.ndarray], Any]) -> int:
    logits = np.asarray(selector(pose.encoded[None, :]))
    if logits.ndim != 2 or logits.shape[0] != 1 or not np.all(np.isfinite(logits)):
        raise ValueError(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    return int(np.argmax(logits[0]))


def choose(pose: EC.PoseQuery, selector: Callable[[np.ndarray], Any], knn_index: EC.KnnIndex, thresholds: Thresholds) -> Choice:
    """The plan's decide(): renamed because integrity.py reads any call named decide as a gate decision."""
    choice = selector_choice(pose, selector)
    if accepts(EC.signals(pose, knn_index, thresholds.k, proposed=choice), thresholds.selector):
        return Choice(choice, "selector")
    if accepts(EC.signals(pose, knn_index, thresholds.k), thresholds.knn):
        return Choice(knn_index.vote(knn_index.nearest(pose, thresholds.k)[0])[0], "knn")
    return Choice(thresholds.default_entrant, "global_best")


def choose_rows(mesh: str, poses: C.Poses, rows: np.ndarray, selector: Callable[[np.ndarray], Any], knn_index: EC.KnnIndex,
                thresholds: Thresholds) -> List[Choice]:
    encoded = C.encode_poses(poses)
    return [choose(EC.PoseQuery(mesh, encoded[r]), selector, knn_index, thresholds) for r in rows]


# -- calibration ------------------------------------------------------------------------

def calibration_table(mesh: str, poses: C.Poses, table: C.CostTable, rows: np.ndarray, knn_index: EC.KnnIndex, k: int, default: int,
                      fit: Mapping[str, Any], selector: Optional[Callable[[np.ndarray], Any]]) -> Dict[str, np.ndarray]:
    """fit_gate's signal table for one tier: the selector's when `selector` is given, else the
    vote's. Signals come from the training views, and labels from each view's own measured costs."""
    encoded = C.encode_poses(poses)
    plane, dist, margin, agree, flat, passed = [], [], [], [], [], []
    for row in rows:
        pose = EC.PoseQuery(mesh, encoded[row])
        if selector is None:
            entrant = knn_index.vote(knn_index.nearest(pose, k)[0])[0]
            signal = EC.signals(pose, knn_index, k)
        else:
            entrant = selector_choice(pose, selector)
            signal = EC.signals(pose, knn_index, k, proposed=entrant)
        is_flat, passes, _ = EC.retention_verdict(table.costs[row], float(table.costs[row, default]), entrant,
                                                  epsilon_flat=fit["epsilon_flat"], retention=fit["retention"])
        plane.append(entrant)
        dist.append(signal[0])
        margin.append(signal[1])
        agree.append(signal[2])
        flat.append(is_flat)
        passed.append(passes)
    return {"plane": np.asarray(plane, np.int64), "s_agree": np.asarray(agree, np.float32), "s_margin": np.asarray(margin, np.float32),
            "s_dist": np.asarray(dist, np.float32), "flat": np.asarray(flat, bool), "passed": np.asarray(passed, bool)}


def fit_tier(signal_table: Dict[str, np.ndarray], k: int, fit: Mapping[str, Any]) -> Dict[str, Any]:
    """Idea 29's g1 search, all three signals, unchanged."""
    return FG.search_arm(signal_table, "g1", FG.build_grids(signal_table, k), k, fit["precision"], fit["confidence"])


def thresholds_of(result: Mapping[str, Any]) -> Optional[Dict[str, float]]:
    if not result["feasible"]:
        return None
    return {s: float(result[FG.SIGNAL_KEY[s]]) for s in FG.SIGNAL_ORDER}


# -- scoring ----------------------------------------------------------------------------

def _pooled(values: np.ndarray) -> float:
    """Mean over the rows, NaN if any row has no measured cost."""
    return float(values.mean()) if values.size and np.all(np.isfinite(values)) else math.nan


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def score(choices: Sequence[Choice], poses: C.Poses, table: C.CostTable, rows: np.ndarray, selector_costs: np.ndarray,
          default: int, fit: Mapping[str, Any]) -> Dict[str, Any]:
    """The policy's actual choices on `rows`, each looked up in the measured table. The per-tier
    labels are reported only: no decision reads them."""
    rows = np.asarray(rows, np.int64)
    entrants = np.array([c.entrant for c in choices], np.int64)
    sources = np.array([c.source for c in choices])
    measured = table.costs[rows]
    chosen = measured[np.arange(len(rows)), entrants]
    oracle = measured.min(axis=1)
    baseline = table.global_best_costs[rows]
    pooled = _pooled(chosen)
    tiers: Dict[str, Any] = {}
    for source in SOURCES:
        sel = sources == source
        verdicts = [EC.retention_verdict(table.costs[r], float(table.costs[r, default]), int(e), epsilon_flat=fit["epsilon_flat"],
                                         retention=fit["retention"]) for r, e in zip(rows[sel], entrants[sel])]
        nonflat = [v for v in verdicts if not v[0]]
        flat = [v for v in verdicts if v[0]]
        tiers[source] = {"views": int(sel.sum()), "rate": float(sel.mean()), "pooled_cost": _pooled(chosen[sel]),
                         "pooled_selector_only": _pooled(selector_costs[sel]), "pooled_global_best": _pooled(baseline[sel]),
                         "pooled_oracle": _pooled(oracle[sel]), "nonflat_views": len(nonflat),
                         "nonflat_passed": sum(1 for v in nonflat if v[1]), "flat_views": len(flat),
                         "flat_passed": sum(1 for v in flat if v[1])}
    shells = poses.shells[rows]
    per_shell = {}
    for shell in np.unique(shells):
        sel = shells == shell
        per_shell[str(int(shell))] = {
            "views": int(sel.sum()), "radius": float(poses.radii[rows][sel][0]), "pooled_cost": _pooled(chosen[sel]),
            "ratio_vs_global_best": _ratio(_pooled(chosen[sel]), _pooled(baseline[sel])),
            "ratio_vs_selector": _ratio(_pooled(chosen[sel]), _pooled(selector_costs[sel])),
            "oracle_vs_global_best": _ratio(_pooled(oracle[sel]), _pooled(baseline[sel]))}
    return {"views": int(len(rows)), "entrants": entrants, "sources": sources, "chosen_costs": chosen,
            "pooled_cost": pooled, "pooled_global_best": _pooled(baseline), "pooled_oracle": _pooled(oracle),
            "pooled_selector_only": _pooled(selector_costs), "ratio_vs_global_best": _ratio(pooled, _pooled(baseline)),
            "ratio_vs_selector": _ratio(pooled, _pooled(selector_costs)), "unmeasured_choices": int((~np.isfinite(chosen)).sum()),
            "tiers": tiers, "per_shell": per_shell}
