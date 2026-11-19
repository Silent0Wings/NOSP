"""
Idea 48: the config (configs/curriculum.json), out-of-fold hardness, the capped weights and the worst
decile.

A view's hardness is its measured model cost / its measured label-tree cost, read from a model that
never trained on it. The folds partition the training views only, so a held-out view can reach neither
a fold model's training nor a hardness score, and the function refuses to run if one is among them.

Which trees get built and traced is the caller's: `fold_cost` trains on `fit` and returns what the
tools measured on `fold`. This module holds only the bookkeeping, so the leak rules can be tested
without a model, and it invents no cost.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Mapping, Sequence, Tuple

import numpy as np

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "curriculum.json"
ARMS = ("control", "curriculum")
WEIGHTING = "excess_over_label"


@dataclass(frozen=True)
class Config:
    levels: int
    label_depth: int
    split_seed: int
    folds: int
    weight_cap: float
    worst_decile_fraction: float
    max_ratio_vs_control: float
    max_worst_decile_ratio: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if tuple(raw["arms"]) != ARMS or raw["gate_arm"] != "curriculum":
        raise ValueError(f"{path}: arms {raw['arms']}, gate arm {raw['gate_arm']}: the plan declares {ARMS} and gates the curriculum")
    levels, label_depth = int(raw["levels"]), int(raw["label_depth"])
    if not 1 <= levels <= label_depth <= 3:
        raise ValueError(f"{path}: levels {levels}, label depth {label_depth}: within what the labeler and "
                         "nosp_pred_eval hold (depth 3, heap nodes 0..6)")
    if raw["weighting"] != WEIGHTING:
        raise ValueError(f"{path}: weighting {raw['weighting']}: this build implements {WEIGHTING} only")
    folds, cap, fraction = int(raw["folds"]), float(raw["weight_cap"]), float(raw["worst_decile_fraction"])
    if folds < 2:
        raise ValueError(f"{path}: {folds} folds: out-of-fold needs at least 2")
    if cap <= 1.0:
        raise ValueError(f"{path}: weight_cap {cap}: a cap at or below the mean weight of 1 leaves nothing to reweight")
    if fraction != 0.1:
        raise ValueError(f"{path}: worst_decile_fraction {fraction}: the plan's gate reads a decile")
    return Config(levels, label_depth, int(raw["split"]["seed"]), folds, cap, fraction,
                  float(raw["gate"]["max_ratio_vs_control"]), float(raw["gate"]["max_worst_decile_ratio"]))


# -- folds and hardness -----------------------------------------------------------------

def split_folds(train_views: Sequence[int], folds: int, seed: int) -> List[List[int]]:
    """The training views, shuffled by `seed` and cut into `folds` parts: every view in exactly one."""
    views = sorted(int(v) for v in train_views)
    if len(set(views)) != len(views):
        raise ValueError("a training view is listed twice")
    if not 2 <= int(folds) <= len(views):
        raise ValueError(f"{len(views)} training views cannot make {folds} folds")
    order = np.random.default_rng(int(seed)).permutation(views)
    return [sorted(int(v) for v in part) for part in np.array_split(order, int(folds))]


#: fold_cost(fit views, fold views, fold index) -> {fold view: (measured model cost, measured label-tree cost)}.
FoldCost = Callable[[Sequence[int], Sequence[int], int], Mapping[int, Tuple[float, float]]]


def out_of_fold_hardness(train_views: Sequence[int], folds: int, seed: int, *, heldout: Sequence[int],
                         fold_cost: FoldCost) -> np.ndarray:
    """Measured model cost / label-tree cost per view, from models that never saw it: one value per
    view of sorted(train_views). `heldout` is only there to be refused."""
    views = sorted(int(v) for v in train_views)
    leaked = set(views) & {int(v) for v in heldout}
    if leaked:
        raise ValueError(f"held-out views {sorted(leaked)} are among the training views: hardness may not read them")
    hardness = {}
    for index, fold in enumerate(split_folds(views, folds, seed)):
        in_fold = set(fold)
        fit = [v for v in views if v not in in_fold]
        measured = fold_cost(fit, fold, index)
        if set(measured) != in_fold:
            raise ValueError(f"fold {index} returned views {sorted(measured)}, not its own {fold}")
        for view, (cost, label) in measured.items():
            if not (math.isfinite(cost) and math.isfinite(label) and cost > 0.0 and label > 0.0):
                raise ValueError(f"view {view}: model cost {cost}, label-tree cost {label}: not a measured positive cost")
            hardness[int(view)] = float(cost) / float(label)
    return np.array([hardness[v] for v in views], np.float64)


def weights(hardness: np.ndarray, cap: float) -> np.ndarray:
    """Weight in proportion to the cost above the label tree, mean 1, no weight above `cap`. A view
    the model already matches or beats gets 0. Weight a cap removes goes to the views below it, in
    proportion, so the mean stays 1. Refused when too few views are hard to hold a mean of 1 under
    the cap: such a curriculum would be a handful of views, not a reweighting."""
    h = np.asarray(hardness, np.float64)
    if h.ndim != 1 or not h.size or not np.all(np.isfinite(h)):
        raise ValueError("hardness must be a non-empty vector of finite values")
    if float(cap) <= 1.0:
        raise ValueError(f"cap {cap}: a mean of 1 needs a cap above 1")
    excess = np.maximum(h - 1.0, 0.0)
    hard = int(np.count_nonzero(excess))
    if hard * float(cap) <= h.size:
        raise ValueError(f"{hard} of {h.size} views cost more than their label tree: a cap of {cap} cannot hold a mean of 1")
    out = excess * h.size / excess.sum()
    capped = np.zeros(h.size, bool)
    while True:  # each pass caps at least one more view, so this ends
        over = (out > float(cap)) & ~capped
        if not over.any():
            return out
        capped |= over
        free = ~capped
        out[capped] = float(cap)
        out[free] = excess[free] * (h.size - float(cap) * np.count_nonzero(capped)) / excess[free].sum()


# -- the worst decile -------------------------------------------------------------------

def worst_decile(control: Mapping[int, float], fraction: float = 0.1) -> List[int]:
    """The costliest views under the control, at least one, ties to the lowest view id. Only the
    control's cost is read, so the set is fixed before any comparison."""
    if not control:
        raise ValueError("no views to take a decile of")
    count = max(1, math.ceil(round(float(fraction) * len(control), 9)))
    return sorted(sorted(control, key=lambda v: (-float(control[v]), int(v)))[:count])


def pooled_ratio_on(costs: Mapping[int, float], baseline: Mapping[int, float], views: Sequence[int]) -> float:
    """sum(costs) / sum(baseline) over `views`, refused unless both arms hold every one of them."""
    missing = [v for v in views if v not in costs or v not in baseline]
    if missing or not views:
        raise ValueError(f"the arms do not both cover these views: {missing[:8]}")
    return float(sum(costs[v] for v in views) / sum(baseline[v] for v in views))
