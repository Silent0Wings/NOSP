"""
Idea 44: the top-k rerank policy, its folds, its calibration and its scoring.

The selector ranks the entrants for a view. When an arm fires on that view, each of the top k
entrants is traced with a few rays, the lowest low-ray composite wins, and those traces are charged:

    net cost = full-ray cost of the choice + sum of the k low-ray composites

Both tables are nosp_structsel's measurements at the same Ct and Ci, and the low-ray composite is a
sum over its rays, so the two add in the same units. A view an arm does not fire on costs what the
top-1 selector costs. An arm with k = 1 has nothing to compare, so it traces nothing and is the
top-1 selector.

The margin is the top-1 logit minus the top-2 logit: softmax probabilities of a trained CE model
saturate at 1.0 and tie. Thresholds are tuned on the calibration fold and read no held-out cost.
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_scripts = Path(__file__).resolve().parent
_playground = _scripts.parents[1]
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_idea_46 = _playground / "46_per_view_selection_regret_loss" / "scripts"
if str(_idea_46) not in sys.path:
    sys.path.append(str(_idea_46))

import selector_core as C  # noqa: E402
from nosp_struct_schema import ENTRANT_NAMES, STATUS_OK, read_nospstruct  # type: ignore # noqa: E402

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow
# imports through another idea's folder. These reach this flow that way, so Params carries their
# sha256 and a change re-runs it (plan Stage 1, Item 4).
PINNED: Tuple[str, ...] = ("playground/46_per_view_selection_regret_loss/scripts/selector_core.py",
                           "playground/46_per_view_selection_regret_loss/scripts/train_selector.py",
                           "tools/training/nosp_struct_schema.py",
                           "tools/training/dataset_preprocessor.py",
                           "tools/training/onnx_provenance.py")


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


@dataclass(frozen=True)
class RerankConfig:
    k: int                   # 2 or 3; 1 is the top-1 selector
    margin_threshold: float  # rerank only below this selector margin; +inf: any margin
    every_n: int             # 1 = eligible on every view


@dataclass(frozen=True)
class Folds:
    train: np.ndarray
    calibration: np.ndarray
    test: np.ndarray


@dataclass(frozen=True)
class Estimates:
    costs: np.ndarray        # (N, E) float64: low-ray composite, +inf where not Ok
    rays_per_view: int
    traversal_cost: float
    intersection_cost: float
    mesh_fingerprint: int


# -- measured inputs --------------------------------------------------------------------

def read_estimates(path: Path, entrants: Sequence[str] = C.ENTRANTS) -> Estimates:
    """The low-ray sidecar, by entrant. Not read_cost_table: that refuses a composite of 0, and a
    low-ray grid can miss a structure's bounds on a far view. Zero is a measured charge here."""
    ds = read_nospstruct(path)
    ids = [ENTRANT_NAMES.index(n) for n in entrants]
    costs = ds["views"]["costs"]
    ok = (costs["status"] == STATUS_OK)[:, ids]
    raw = costs["composite"].astype(np.float64)[:, ids]
    if np.any(ok & ~(np.isfinite(raw) & (raw >= 0.0))):
        raise ValueError(f"{path}: an Ok entrant has a negative or non-finite composite")
    header = ds["header"]
    return Estimates(np.where(ok, raw, np.inf), int(header["rays_per_view"]), float(header["traversal_cost"]),
                     float(header["intersection_cost"]), int(header["mesh_fingerprint"]))


# -- folds ------------------------------------------------------------------------------

def _refuse_shared_direction(poses: C.Poses, a: np.ndarray, b: np.ndarray, what: str) -> None:
    if np.max(poses.directions[a] @ poses.directions[b].T) > C.SAME_DIRECTION_COS:
        raise ValueError(f"{what}: one direction is in both folds")


def three_folds(poses: C.Poses, split: str, cfg: Mapping[str, Any]) -> Folds:
    """Test is idea 46's held-out fold. Calibration comes out of the rest, so the selector sees
    neither fold. The folds partition the views, and a direction stays in one."""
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


# -- the policy -------------------------------------------------------------------------

def rank_entrants(logits: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(order, margins). order[i, 0] is the np.argmax the top-1 selector takes: a stable sort keeps
    the first of tied logits first."""
    logits = np.asarray(logits, np.float64)
    if logits.ndim != 2 or logits.shape[1] < 2 or not np.all(np.isfinite(logits)):
        raise ValueError(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    order = np.argsort(-logits, axis=1, kind="stable")
    rows = np.arange(len(logits))
    return order, logits[rows, order[:, 0]] - logits[rows, order[:, 1]]


def fires(config: RerankConfig, margins: np.ndarray) -> np.ndarray:
    """Which rows this arm reranks. every_n counts positions in the row list, not view ids, because
    the interleaved test fold holds only ids divisible by 5. The orbit has no frame order, so a
    rerank carries over to no other view: every_n only thins the charge and the gain alike."""
    if config.k < 2:
        return np.zeros(len(margins), bool)
    return (np.arange(len(margins)) % config.every_n == 0) & (margins < config.margin_threshold)


def net_cost(view_costs: np.ndarray, choice: int, estimate_charge: float) -> float:
    """Measured cost of the choice + charged estimate, in the same composite units."""
    return float(view_costs[choice]) + float(estimate_charge)


def rerank(config: RerankConfig, order: np.ndarray, margins: np.ndarray, full_costs: np.ndarray,
           estimate_costs: np.ndarray) -> Dict[str, np.ndarray]:
    """Per row: the choice, the charge and the net cost. The estimate alone picks among the
    candidates, lowest first and the selector's rank on a tie; no full-ray cost is read until the
    choice is made. A candidate with no measured estimate has no charge to apply, so its charge is
    +inf and the view's net cost does not count as measured."""
    mask = fires(config, margins)
    choices = order[:, 0].copy()
    charges = np.zeros(len(order), np.float64)
    net = np.zeros(len(order), np.float64)
    for row in range(len(order)):
        if mask[row]:
            candidates = order[row, :config.k]
            estimates = estimate_costs[row, candidates]
            choices[row] = candidates[int(np.argmin(estimates))]
            charges[row] = float(estimates.sum())
        net[row] = net_cost(full_costs[row], int(choices[row]), charges[row])
    return {"fired": mask, "choices": choices, "charges": charges, "net": net}


def charged_oracle(config: RerankConfig, order: np.ndarray, margins: np.ndarray, full_costs: np.ndarray,
                   estimate_costs: np.ndarray) -> np.ndarray:
    """Per row: the plan's pre-check. The arm's own views and charge, but the choice is whichever
    of its candidates is really cheapest at full rays. No estimate can do better than this."""
    mask = fires(config, margins)
    net = full_costs[np.arange(len(order)), order[:, 0]].astype(np.float64)
    for row in np.flatnonzero(mask):
        candidates = order[row, :config.k]
        net[row] = float(full_costs[row, candidates].min()) + float(estimate_costs[row, candidates].sum())
    return net


# -- calibration ------------------------------------------------------------------------

def margin_threshold(margins: np.ndarray, fraction: float) -> Optional[float]:
    """The threshold that fires on about `fraction` of `margins`; +inf at 1.0. None when ties mean
    it would fire on no view: an arm that never reranks does not test this idea."""
    if fraction >= 1.0:
        return math.inf
    ranked = np.sort(np.asarray(margins, np.float64))
    threshold = float(ranked[min(len(ranked) - 1, max(1, math.ceil(fraction * len(ranked))))])
    return threshold if ranked[0] < threshold else None


def candidate_arms(arms_cfg: Mapping[str, Any], calibration_margins: np.ndarray) -> List[Dict[str, Any]]:
    """Every arm tuning may pick: margin-gated at each fraction, or periodic at each N, for each k.
    Each fires somewhere, so tuning cannot pick the no-rerank arm that the gate's second criterion
    would accept at exactly 1.0."""
    arms: List[Dict[str, Any]] = []
    for k in arms_cfg["k"]:
        seen = set()
        for fraction in arms_cfg["margin_rerank_fractions"]:
            threshold = margin_threshold(calibration_margins, float(fraction))
            if threshold is None or threshold in seen:
                continue
            seen.add(threshold)
            arms.append({"label": f"k={k}, lowest {float(fraction):.0%} margins", "config": RerankConfig(int(k), threshold, 1)})
        for every_n in arms_cfg["every_n"]:
            arms.append({"label": f"k={k}, 1 view in {int(every_n)}", "config": RerankConfig(int(k), math.inf, int(every_n))})
    return arms


def pooled(values: np.ndarray) -> float:
    """Mean over the rows, NaN if any row has no measured cost."""
    return float(values.mean()) if values.size and np.all(np.isfinite(values)) else math.nan


def ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def tune(arms: Sequence[Mapping[str, Any]], order: np.ndarray, margins: np.ndarray, full_costs: np.ndarray,
         estimate_costs: np.ndarray) -> Tuple[int, List[float]]:
    """(index of the arm with the lowest pooled net cost, every arm's pooled net cost), on the rows
    given: the calibration fold's. The earlier arm wins a tie. Refuses when no arm is measured."""
    costs = [pooled(rerank(a["config"], order, margins, full_costs, estimate_costs)["net"]) for a in arms]
    usable = [i for i, c in enumerate(costs) if math.isfinite(c)]
    if not usable:
        raise ValueError("no rerank arm has a measured cost on the calibration fold")
    return min(usable, key=lambda i: costs[i]), costs


def config_to_json(config: RerankConfig) -> Dict[str, Any]:
    return {"k": config.k, "every_n": config.every_n,
            "margin_threshold": None if math.isinf(config.margin_threshold) else config.margin_threshold}


def config_from_json(entry: Mapping[str, Any]) -> RerankConfig:
    threshold = entry["margin_threshold"]
    return RerankConfig(int(entry["k"]), math.inf if threshold is None else float(threshold), int(entry["every_n"]))


# -- scoring ----------------------------------------------------------------------------

def score(config: RerankConfig, order: np.ndarray, margins: np.ndarray, poses: C.Poses, table: C.CostTable,
          rows: np.ndarray, estimate_costs: np.ndarray) -> Dict[str, Any]:
    """The arm's actual choices on `rows`, each looked up in the full-ray table, plus its charge.
    `order` and `margins` are per row of `rows`. Top-1, the arm and the baselines read one table on
    one set of views. Labels of what the estimate got right are reported only: no choice reads them."""
    rows = np.asarray(rows, np.int64)
    measured = table.costs[rows]
    estimates = estimate_costs[rows]
    index = np.arange(len(rows))
    done = rerank(config, order, margins, measured, estimates)
    fired, choices, charges, net = done["fired"], done["choices"], done["charges"], done["net"]
    top1 = measured[index, order[:, 0]]
    chosen = measured[index, choices]
    oracle = measured.min(axis=1)
    baseline = table.global_best_costs[rows]
    pooled_net, pooled_top1, pooled_baseline = pooled(net), pooled(top1), pooled(baseline)
    per_shell = {}
    shells = poses.shells[rows]
    for shell in np.unique(shells):
        sel = shells == shell
        per_shell[str(int(shell))] = {
            "views": int(sel.sum()), "radius": float(poses.radii[rows][sel][0]), "reranked_views": int(fired[sel].sum()),
            "net_ratio_vs_global_best": ratio(pooled(net[sel]), pooled(baseline[sel])),
            "net_ratio_vs_top1": ratio(pooled(net[sel]), pooled(top1[sel])),
            "top1_ratio_vs_global_best": ratio(pooled(top1[sel]), pooled(baseline[sel])),
            "oracle_ratio_vs_global_best": ratio(pooled(oracle[sel]), pooled(baseline[sel]))}
    best_of_candidates = np.array([measured[r, order[r, :config.k]].min() for r in np.flatnonzero(fired)], np.float64)
    picked_best = int((chosen[fired] <= best_of_candidates).sum())
    return {"views": int(len(rows)), "reranked_views": int(fired.sum()), "rerank_rate": float(fired.mean()),
            "changed_choices": int((choices != order[:, 0]).sum()), "estimate_picked_best": picked_best,
            "choices": choices, "top1_choices": order[:, 0], "fired": fired, "charges": charges, "chosen_costs": chosen,
            "pooled_net": pooled_net, "pooled_top1": pooled_top1, "pooled_global_best": pooled_baseline,
            "pooled_oracle": pooled(oracle), "pooled_gross": pooled(chosen), "pooled_charge": pooled(charges),
            "net_ratio_vs_global_best": ratio(pooled_net, pooled_baseline), "net_ratio_vs_top1": ratio(pooled_net, pooled_top1),
            "gross_ratio_vs_top1": ratio(pooled(chosen), pooled_top1),
            "top1_ratio_vs_global_best": ratio(pooled_top1, pooled_baseline),
            "oracle_ratio_vs_global_best": ratio(pooled(oracle), pooled_baseline),
            "charged_oracle_ratio_vs_global_best": ratio(pooled(charged_oracle(config, order, margins, measured, estimates)), pooled_baseline),
            "unmeasured_choices": int((~np.isfinite(chosen)).sum()), "unmeasured_charges": int((~np.isfinite(charges)).sum()),
            "per_shell": per_shell}
