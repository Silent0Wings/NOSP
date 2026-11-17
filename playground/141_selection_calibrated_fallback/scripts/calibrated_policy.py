"""
Idea 141: a calibrated confidence and a fallback chain that is always feasible. Pure numpy, every step one batched
call over all views (no Python loop over views). It trains nothing, traces nothing and reads no file.

The chain, for every view (idea 40's three tiers plus a table tier):

    network      idea 46's selector pick, trusted when its expected cost gain over the answer below it beats a margin
    knn          the vote of the k nearest training views, trusted when the vote margin and the distance allow it
    table        the direction x distance-band cell's best structure, trusted when the cell has enough training views
    best_single  the one structure with the lowest pooled cost on the training and calibration views

Idea 40 tuned its thresholds to a precision target (97 % at 95 % confidence), which no setting reached on 5 of 6
units, so its tiers never fired. Here each tier's threshold is the one that gives the lowest pooled MEASURED cost on
the calibration fold, searched over a grid that always holds "never trust this tier". A tier therefore always has a
threshold, and adding it cannot raise the calibration cost. The tiers are fitted from the bottom up.

The network's confidence is calibrated first: one temperature T, fitted on the calibration fold by the negative log
likelihood of the measured winner. The trust rule is cost-aware: with p = softmax(logits / T) and M[w, e] the mean
measured cost of entrant e relative to the winner w on the training views, the expected relative cost of entrant e
is R(e) = sum_w p(w) M[w, e]; the pick is trusted when R(answer below) - R(pick) >= margin.

No decision reads a held-out cost: a held-out view is only scored, by a lookup of what was measured (rule 9).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

SOURCES: Tuple[str, ...] = ("network", "knn", "table", "best_single")
NO_WINNER = -1
NEVER = math.inf
CHUNK = 512  # query rows per block of a distance matrix: bounds memory, not the result


# -- calibration of the network's confidence ---------------------------------------------

def softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """(N, E) softmax(logits / T), float64, each row summing to 1."""
    if not (math.isfinite(temperature) and temperature > 0.0):
        raise ValueError(f"temperature must be finite and positive, got {temperature}")
    z = np.asarray(logits, np.float64) / float(temperature)
    if z.ndim != 2 or not np.isfinite(z).all():
        raise ValueError("logits must be (N, E) and finite")
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def negative_log_likelihood(logits: np.ndarray, winners: np.ndarray, temperature: float) -> float:
    """Mean -log p(winner) over the views that have a winner. NaN when none has."""
    winners = np.asarray(winners, np.int64)
    keep = winners != NO_WINNER
    if not keep.any():
        return math.nan
    p = softmax(np.asarray(logits)[keep], temperature)
    picked = p[np.arange(int(keep.sum())), winners[keep]]
    return float(-np.log(np.maximum(picked, 1e-300)).mean())


def temperature_grid(low: float = 0.05, high: float = 20.0, steps: int = 121) -> np.ndarray:
    """Log-spaced temperatures that include exactly 1.0 (no rescaling), so the fit can never be worse than T = 1."""
    grid = np.exp(np.linspace(math.log(low), math.log(high), int(steps)))
    return np.unique(np.concatenate([grid, [1.0]]))


def fit_temperature(logits: np.ndarray, winners: np.ndarray, grid: Optional[np.ndarray] = None) -> Dict[str, float]:
    """The temperature with the lowest NLL on the given (calibration) views. A tie keeps the value nearest 1.
    With no view that has a winner the temperature stays 1."""
    grid = temperature_grid() if grid is None else np.asarray(grid, np.float64)
    before = negative_log_likelihood(logits, winners, 1.0)
    if not math.isfinite(before):
        return {"temperature": 1.0, "nll_before": math.nan, "nll_after": math.nan}
    scores = np.array([negative_log_likelihood(logits, winners, float(t)) for t in grid])  # one pass per grid value
    best = float(scores.min())
    ties = grid[scores <= best]
    chosen = float(ties[np.argmin(np.abs(np.log(ties)))])
    return {"temperature": chosen, "nll_before": before, "nll_after": negative_log_likelihood(logits, winners, chosen)}


def expected_calibration_error(probs: np.ndarray, winners: np.ndarray, bins: int = 10) -> float:
    """ECE of the top pick: sum over confidence bins of (share of views) x |accuracy - mean confidence|."""
    probs = np.asarray(probs, np.float64)
    winners = np.asarray(winners, np.int64)
    keep = winners != NO_WINNER
    if not keep.any():
        return math.nan
    conf = probs[keep].max(axis=1)
    hit = (probs[keep].argmax(axis=1) == winners[keep]).astype(np.float64)
    which = np.minimum((conf * bins).astype(np.int64), bins - 1)
    count = np.bincount(which, minlength=bins).astype(np.float64)
    acc = np.bincount(which, hit, minlength=bins)
    mean_conf = np.bincount(which, conf, minlength=bins)
    used = count > 0
    return float((np.abs(acc[used] - mean_conf[used])).sum() / count.sum())


def isotonic_fit(x: np.ndarray, y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Pool-adjacent-violators: the non-decreasing step function of x closest to y in squared error. Returns the
    block upper edges (ascending x) and the block values. Used to report how a confidence maps to a hit rate."""
    x = np.asarray(x, np.float64)
    y = np.asarray(y, np.float64)
    if x.ndim != 1 or x.shape != y.shape or not len(x):
        raise ValueError("isotonic_fit needs two equal, non-empty 1-D arrays")
    order = np.argsort(x, kind="stable")
    values: List[float] = []
    weights: List[float] = []
    edges: List[float] = []
    for xi, yi in zip(x[order], y[order]):
        values.append(float(yi))
        weights.append(1.0)
        edges.append(float(xi))
        while len(values) > 1 and values[-2] > values[-1]:
            w = weights[-2] + weights[-1]
            v = (values[-2] * weights[-2] + values[-1] * weights[-1]) / w
            edge = edges[-1]
            del values[-1], weights[-1], edges[-1]
            values[-1], weights[-1], edges[-1] = v, w, edge
    return np.array(edges), np.array(values)


def isotonic_apply(edges: np.ndarray, values: np.ndarray, x: np.ndarray) -> np.ndarray:
    """The fitted step function at x: the value of the first block whose upper edge is >= x (the last block above)."""
    at = np.minimum(np.searchsorted(np.asarray(edges, np.float64), np.asarray(x, np.float64), side="left"), len(values) - 1)
    return np.asarray(values, np.float64)[at]


def brier(confidence: np.ndarray, hit: np.ndarray) -> float:
    """Mean squared gap between a stated confidence and whether the pick was the measured winner. NaN when empty."""
    confidence = np.asarray(confidence, np.float64)
    hit = np.asarray(hit, np.float64)
    return float(((confidence - hit) ** 2).mean()) if confidence.size else math.nan


# -- the cost-aware rule -----------------------------------------------------------------

def regret_matrix(costs: np.ndarray, winners: np.ndarray, entrants: int) -> np.ndarray:
    """(E, E) M[w, e]: mean over the given (training) views whose winner is w of cost_e / cost_w, over the views
    where both are measured. M[w, w] is 1. A winner with no view takes the mean of the rows that have one (and 1 on
    its own diagonal). An entry with no measured pair is +inf: that entrant is never expected to be cheap there."""
    costs = np.asarray(costs, np.float64)
    winners = np.asarray(winners, np.int64)
    if costs.ndim != 2 or costs.shape[1] != entrants or len(costs) != len(winners):
        raise ValueError("costs must be (N, E) and pair with N winners")
    m = np.full((entrants, entrants), np.nan)
    for w in range(entrants):
        rows = costs[winners == w]
        if not len(rows):
            continue
        with np.errstate(invalid="ignore", divide="ignore"):
            ratio = rows / rows[:, [w]]
        ok = np.isfinite(ratio) & (ratio > 0.0)
        total = np.where(ok, ratio, 0.0).sum(axis=0)
        count = ok.sum(axis=0)
        m[w] = np.where(count > 0, total / np.maximum(count, 1), np.inf)
    seen = ~np.isnan(m).all(axis=1)
    if not seen.any():
        raise ValueError("no training view has a winner, so no regret matrix exists")
    finite = np.isfinite(m[seen])
    count = finite.sum(axis=0)
    column_mean = np.where(count > 0, np.where(finite, m[seen], 0.0).sum(axis=0) / np.maximum(count, 1), np.inf)
    for w in np.nonzero(~seen)[0]:
        m[w] = column_mean
        m[w, w] = 1.0
    return m


def expected_relative_cost(probs: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """(N, E) R[i, e] = sum_w p[i, w] * M[w, e]. A zero probability times an infinite entry counts as 0."""
    probs = np.asarray(probs, np.float64)
    matrix = np.asarray(matrix, np.float64)
    finite = np.where(np.isfinite(matrix), matrix, 0.0)
    out = probs @ finite
    blocked = (probs @ (~np.isfinite(matrix)).astype(np.float64)) > 0.0  # some weight on an unmeasured pair
    return np.where(blocked, np.inf, out)


# -- the kNN tier (batched) ----------------------------------------------------------------

@dataclass(frozen=True)
class KnnResult:
    vote: np.ndarray    # (Q,) the neighbours' majority entrant; a tie goes to the entrant whose first voter is nearest
    margin: np.ndarray  # (Q,) (votes of the top entrant - votes of the runner-up) / k
    dist: np.ndarray    # (Q,) distance to the k-th neighbour / the index's median leave-one-out k-th distance


def _sq_dists(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2)


def median_kth_distance(keys: np.ndarray, k: int) -> float:
    """Median over the keys of the distance to their k-th other key (idea 29's normaliser); 1 when undefined."""
    keys = np.asarray(keys, np.float64)
    if len(keys) <= k:
        return 1.0
    kth = np.zeros(len(keys))
    for start in range(0, len(keys), CHUNK):  # blocks of rows, not single rows
        d2 = _sq_dists(keys[start:start + CHUNK], keys)
        kth[start:start + CHUNK] = np.sqrt(np.partition(d2, k, axis=1)[:, k])  # position 0 is the key itself
    median = float(np.median(kth))
    return median if median > 0.0 else 1.0


def knn_batch(keys: np.ndarray, winners: np.ndarray, queries: np.ndarray, k: int, entrants: int,
              median_kth: Optional[float] = None) -> KnnResult:
    """The kNN tier for every query at once. `keys` and `winners` are the training views only, so a calibration or
    held-out view is never its own neighbour. Equal distances keep the lower row."""
    keys = np.asarray(keys, np.float64)
    queries = np.asarray(queries, np.float64)
    winners = np.asarray(winners, np.int64)
    k = int(k)
    if k < 1 or k > len(keys):
        raise ValueError(f"k = {k} with {len(keys)} training views")
    if np.any(winners < 0) or np.any(winners >= entrants):
        raise ValueError("a training view has no measured winner, so it cannot vote")
    scale = median_kth_distance(keys, k) if median_kth is None else float(median_kth)
    vote = np.zeros(len(queries), np.int64)
    margin = np.zeros(len(queries))
    dist = np.zeros(len(queries))
    ranks = np.arange(k)
    for start in range(0, len(queries), CHUNK):
        d2 = _sq_dists(queries[start:start + CHUNK], keys)
        order = np.argsort(d2, axis=1, kind="stable")[:, :k]
        labels = winners[order]                                             # (q, k), nearest first
        onehot = labels[:, :, None] == np.arange(entrants)[None, None, :]   # (q, k, E)
        counts = onehot.sum(axis=1)
        first = np.where(onehot, ranks[None, :, None], k).min(axis=1)       # rank of each entrant's first voter
        top = counts.max(axis=1)
        choice = np.where(counts == top[:, None], first, k).argmin(axis=1)
        rest = np.where(np.arange(entrants)[None, :] == choice[:, None], -1, counts).max(axis=1)
        block = slice(start, start + len(d2))
        vote[block] = choice
        margin[block] = (top - np.maximum(rest, 0)) / k
        dist[block] = np.sqrt(np.take_along_axis(d2, order[:, -1:], axis=1)[:, 0]) / scale
    return KnnResult(vote, margin, dist)


# -- the table tier ------------------------------------------------------------------------

def fit_key_answers(costs: np.ndarray, keys: np.ndarray, key_count: int) -> Tuple[np.ndarray, np.ndarray]:
    """(answer per key, training views per key). A key's answer is the entrant with the lowest pooled cost over its
    training views, among the entrants measured on all of them (a tie keeps the lower index); -1 for a key with no
    training view or no such entrant."""
    costs = np.asarray(costs, np.float64)
    keys = np.asarray(keys, np.int64)
    if costs.ndim != 2 or len(costs) != len(keys):
        raise ValueError("costs must be (N, E) and pair with N keys")
    if len(keys) and (keys.min() < 0 or keys.max() >= key_count):
        raise ValueError("a key is outside the table")
    entrants = costs.shape[1]
    counts = np.bincount(keys, minlength=key_count)
    pooled = np.zeros((key_count, entrants))
    measured = np.zeros((key_count, entrants), np.int64)
    ok = np.isfinite(costs)
    for e in range(entrants):  # one pass per entrant (4 of them), never per view
        pooled[:, e] = np.bincount(keys, np.where(ok[:, e], costs[:, e], 0.0), minlength=key_count)
        measured[:, e] = np.bincount(keys, ok[:, e].astype(np.float64), minlength=key_count).astype(np.int64)
    usable = (measured == counts[:, None]) & (counts[:, None] > 0)
    answers = np.where(usable, pooled, np.inf).argmin(axis=1).astype(np.int64)
    answers[~usable.any(axis=1)] = -1
    return answers, counts


# -- the chain -----------------------------------------------------------------------------

@dataclass(frozen=True)
class Thresholds:
    table_min_views: float   # the table tier answers when its key holds at least this many training views
    knn_min_margin: float    # the kNN tier answers when the vote margin is at least this ...
    knn_max_dist: float      # ... and the normalised k-th distance is at most this (NEVER margin: never)
    net_min_gain: float      # the network tier answers when R(below) - R(pick) is at least this (NEVER: never)


@dataclass(frozen=True)
class Signals:
    """Everything the chain needs for a set of views, computed once in batch. No held-out cost is in here."""
    net_pick: np.ndarray       # (N,) argmax of the logits
    expected: np.ndarray       # (N, E) expected relative cost of every entrant, from the calibrated probabilities
    knn: KnnResult
    table_answer: np.ndarray   # (N,) the view's key answer, -1 when the key has none
    table_views: np.ndarray    # (N,) training views in the view's key


def build_signals(logits: np.ndarray, temperature: float, matrix: np.ndarray, knn: KnnResult,
                  table_answers: np.ndarray, table_counts: np.ndarray, view_keys: np.ndarray) -> Signals:
    """The chain's inputs for a set of views. `logits` come from one batched network call over those views, `knn`
    from one `knn_batch` call, and `view_keys` are the views' table keys."""
    logits = np.asarray(logits, np.float64)
    view_keys = np.asarray(view_keys, np.int64)
    if not len(logits) == len(view_keys) == len(knn.vote):
        raise ValueError("logits, kNN results and table keys must cover the same views")
    return Signals(net_pick=logits.argmax(axis=1).astype(np.int64),
                   expected=expected_relative_cost(softmax(logits, temperature), matrix), knn=knn,
                   table_answer=np.asarray(table_answers, np.int64)[view_keys],
                   table_views=np.asarray(table_counts, np.int64)[view_keys])


def table_entries(answers: np.ndarray, counts: np.ndarray, min_views: float) -> np.ndarray:
    """The table tier as the tool reads it: a key's answer where it holds at least `min_views` training views,
    else -1 (the view goes on to the best single)."""
    answers = np.asarray(answers, np.int64)
    return np.where((answers >= 0) & (np.asarray(counts) >= min_views), answers, -1).astype(np.int32)


def chain(signals: Signals, thresholds: Thresholds, best_single: int) -> Tuple[np.ndarray, np.ndarray]:
    """(entrant per view, index into SOURCES per view). Bottom-up: the table over the best single, the vote over
    that, the network over that."""
    n = len(signals.net_pick)
    rows = np.arange(n)
    picks = np.full(n, int(best_single), np.int64)
    source = np.full(n, SOURCES.index("best_single"), np.int64)
    table_ok = (signals.table_answer >= 0) & (signals.table_views >= thresholds.table_min_views)
    picks = np.where(table_ok, signals.table_answer, picks)
    source = np.where(table_ok, SOURCES.index("table"), source)
    knn_ok = (signals.knn.margin >= thresholds.knn_min_margin) & (signals.knn.dist <= thresholds.knn_max_dist)
    picks = np.where(knn_ok, signals.knn.vote, picks)
    source = np.where(knn_ok, SOURCES.index("knn"), source)
    with np.errstate(invalid="ignore"):  # inf - inf is NaN, and NaN >= x is False: an unmeasurable gain never trusts
        gain = signals.expected[rows, picks] - signals.expected[rows, signals.net_pick]
    net_ok = gain >= thresholds.net_min_gain
    picks = np.where(net_ok, signals.net_pick, picks)
    source = np.where(net_ok, SOURCES.index("network"), source)
    return picks.astype(np.int64), source.astype(np.int64)


def pooled_cost(costs: np.ndarray, picks: np.ndarray) -> float:
    """Sum of the measured cost of each view's pick; +inf when any pick has no measured cost."""
    chosen = np.asarray(costs, np.float64)[np.arange(len(picks)), np.asarray(picks, np.int64)]
    return float(chosen.sum()) if np.isfinite(chosen).all() else math.inf


def fit_thresholds(signals: Signals, costs: np.ndarray, best_single: int, grids: Mapping[str, Sequence[float]]) -> Dict[str, Any]:
    """The thresholds with the lowest pooled measured cost on the calibration views, one tier at a time from the
    bottom. Every grid is searched together with "never", and a tie keeps the more cautious setting (never first,
    then the stricter value), so a tier that does not help stays off. Returns the thresholds and, per tier, the
    calibration cost with the tier never firing and with the fitted setting."""
    costs = np.asarray(costs, np.float64)
    never = Thresholds(NEVER, NEVER, 0.0, NEVER)
    report: Dict[str, Any] = {"views": int(len(costs)), "cost_best_single": pooled_cost(costs, chain(signals, never, best_single)[0])}

    def cost_of(t: Thresholds) -> float:
        return pooled_cost(costs, chain(signals, t, best_single)[0])

    # Table tier: candidates from the most cautious (never) to the least.
    best_t, best_cost = never, cost_of(never)
    for min_views in sorted((float(v) for v in grids["table_min_views"]), reverse=True):
        cand = Thresholds(min_views, NEVER, 0.0, NEVER)
        c = cost_of(cand)
        if c < best_cost:
            best_t, best_cost = cand, c
    report["table"] = {"cost_without": report["cost_best_single"], "cost_with": best_cost, "fires": best_t.table_min_views != NEVER}
    base = best_t

    # kNN tier: stricter settings first (high margin, short distance).
    without = best_cost
    for margin in sorted((float(v) for v in grids["knn_min_margin"]), reverse=True):
        for dist in sorted(float(v) for v in grids["knn_max_dist"]):
            cand = Thresholds(base.table_min_views, margin, dist, NEVER)
            c = cost_of(cand)
            if c < best_cost:
                best_t, best_cost = cand, c
    report["knn"] = {"cost_without": without, "cost_with": best_cost, "fires": best_t.knn_min_margin != NEVER}
    base = best_t

    # Network tier: larger required gains first.
    without = best_cost
    for gain in sorted((float(v) for v in grids["net_min_gain"]), reverse=True):
        cand = Thresholds(base.table_min_views, base.knn_min_margin, base.knn_max_dist, gain)
        c = cost_of(cand)
        if c < best_cost:
            best_t, best_cost = cand, c
    report["network"] = {"cost_without": without, "cost_with": best_cost, "fires": best_t.net_min_gain != NEVER}
    report["thresholds"] = thresholds_to_json(best_t)
    report["cost_chain"] = best_cost
    return report


def thresholds_to_json(t: Thresholds) -> Dict[str, Optional[float]]:
    """JSON has no infinity: a tier that never fires is stored as null."""
    def value(v: float) -> Optional[float]:
        return None if v == NEVER else float(v)
    return {"table_min_views": value(t.table_min_views), "knn_min_margin": value(t.knn_min_margin),
            "knn_max_dist": value(t.knn_max_dist), "net_min_gain": value(t.net_min_gain)}


def thresholds_from_json(entry: Mapping[str, Optional[float]]) -> Thresholds:
    def value(v: Optional[float]) -> float:
        return NEVER if v is None else float(v)
    return Thresholds(value(entry["table_min_views"]), value(entry["knn_min_margin"]), value(entry["knn_max_dist"]),
                      value(entry["net_min_gain"]))


# -- scoring -------------------------------------------------------------------------------

def _mean(values: np.ndarray) -> float:
    """Mean over the rows, NaN if empty or any row has no measured cost."""
    values = np.asarray(values, np.float64)
    return float(values.mean()) if values.size and np.isfinite(values).all() else math.nan


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def score(picks: np.ndarray, source: np.ndarray, costs: np.ndarray, global_best_costs: np.ndarray,
          selector_picks: np.ndarray, best_single: int, shells: np.ndarray) -> Dict[str, Any]:
    """The chain's choices on the given (held-out) views, each looked up in the measured costs. `costs` is (N, E) for
    those views. The two gate ratios are idea 40's: policy / global best and policy / selector only."""
    costs = np.asarray(costs, np.float64)
    picks = np.asarray(picks, np.int64)
    source = np.asarray(source, np.int64)
    rows = np.arange(len(picks))
    chosen = costs[rows, picks]
    selector = costs[rows, np.asarray(selector_picks, np.int64)]
    single = costs[:, int(best_single)]
    oracle = costs.min(axis=1)
    baseline = np.asarray(global_best_costs, np.float64)
    paths: Dict[str, Any] = {}
    for i, name in enumerate(SOURCES):
        sel = source == i
        paths[name] = {"views": int(sel.sum()), "share": float(sel.mean()) if len(sel) else 0.0,
                       "pooled_cost": _mean(chosen[sel]), "pooled_selector_only": _mean(selector[sel]),
                       "pooled_best_single": _mean(single[sel]), "pooled_oracle": _mean(oracle[sel])}
    per_shell: Dict[str, Any] = {}
    shells = np.asarray(shells, np.int64)
    for shell in np.unique(shells):
        sel = shells == shell
        per_shell[str(int(shell))] = {"views": int(sel.sum()),
                                      "ratio_vs_global_best": _ratio(_mean(chosen[sel]), _mean(baseline[sel])),
                                      "ratio_vs_selector": _ratio(_mean(chosen[sel]), _mean(selector[sel])),
                                      "oracle_vs_global_best": _ratio(_mean(oracle[sel]), _mean(baseline[sel]))}
    pooled = _mean(chosen)
    return {"views": int(len(picks)), "entrants": picks, "sources": np.array([SOURCES[i] for i in source]),
            "chosen_costs": chosen, "pooled_cost": pooled, "pooled_global_best": _mean(baseline),
            "pooled_selector_only": _mean(selector), "pooled_best_single": _mean(single), "pooled_oracle": _mean(oracle),
            "ratio_vs_global_best": _ratio(pooled, _mean(baseline)), "ratio_vs_selector": _ratio(pooled, _mean(selector)),
            "ratio_vs_best_single": _ratio(pooled, _mean(single)),
            "selector_ratio_vs_global_best": _ratio(_mean(selector), _mean(baseline)),
            "oracle_vs_global_best": _ratio(_mean(oracle), _mean(baseline)),
            "unmeasured_choices": int((~np.isfinite(chosen)).sum()), "paths": paths, "per_shell": per_shell}


def unit_limits(unit: Mapping[str, Any], rule: Mapping[str, Any]) -> Tuple[bool, float, float]:
    """(has headroom, limit of policy / global best, limit of policy / selector) of one seed x split. A unit has
    headroom when the per-view oracle / global best on its held-out views is at most `headroom_max_oracle`. The mark
    only picks the limits; no choice of the policy reads it."""
    oracle = unit["oracle_vs_global_best"]
    has_room = bool(isinstance(oracle, (int, float)) and math.isfinite(oracle) and oracle <= float(rule["headroom_max_oracle"]))
    limits = rule["headroom"] if has_room else rule["no_headroom"]
    return has_room, float(limits["max_ratio_vs_global_best"]), float(limits["max_ratio_vs_selector"])


def gate_rows(results: Mapping[str, Mapping[str, Mapping[str, Any]]], splits: Sequence[str], seeds: Sequence[Any],
              rule: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """One row per seed x split for the deciding gate (owner proposal accepted, item 64). The limits differ per unit,
    so the criteria are on each ratio minus its own limit: `excess_vs_global_best_limit <= 0` and
    `excess_vs_selector_limit <= 0`. A NaN ratio stays NaN, and a NaN fails its criterion."""
    rows = []
    for split in splits:
        for seed in seeds:
            unit = results[split][str(seed)]
            has_room, max_best, max_selector = unit_limits(unit, rule)
            a, b = float(unit["ratio_vs_global_best"]), float(unit["ratio_vs_selector"])
            rows.append({"unit": f"{split}/{seed}", "headroom": has_room,
                         "ratio_vs_global_best": a, "ratio_vs_selector": b,
                         "max_ratio_vs_global_best": max_best, "max_ratio_vs_selector": max_selector,
                         "excess_vs_global_best_limit": a - max_best, "excess_vs_selector_limit": b - max_selector})
    return rows


def original_reading(results: Mapping[str, Mapping[str, Mapping[str, Any]]], splits: Sequence[str], seeds: Sequence[Any],
                     original: Mapping[str, Any]) -> Dict[str, Any]:
    """Idea 40's gate applied to the same measured rows: the same two limits for every unit. It is printed beside
    the verdict as the original gate reading and never decides."""
    max_best, max_selector = float(original["max_ratio_vs_global_best"]), float(original["max_ratio_vs_selector"])
    rows = []
    for split in splits:
        for seed in seeds:
            unit = results[split][str(seed)]
            a, b = unit["ratio_vs_global_best"], unit["ratio_vs_selector"]
            ok = bool(math.isfinite(a) and math.isfinite(b) and a <= max_best and b <= max_selector)
            rows.append({"unit": f"{split}/{seed}", "ratio_vs_global_best": a, "ratio_vs_selector": b, "passes": ok})
    return {"rows": rows, "passed": sum(1 for r in rows if r["passes"]), "total": len(rows),
            "max_ratio_vs_global_best": max_best, "max_ratio_vs_selector": max_selector}


def composed_decision_ns(summary: Mapping[str, Mapping[str, Any]], arms: Sequence[str]) -> float:
    """The exact chain evaluates every tier for every view (the network's trust rule needs the answer below it), so
    its decision time per view is the sum of the measured medians of the given arms. A sum of measurements, labelled
    as composed wherever it is printed."""
    missing = [a for a in arms if a not in summary]
    if missing or not arms:
        raise ValueError(f"arms missing from the timing summary: {missing or 'none given'}")
    return float(sum(float(summary[a]["median_ns_per_view"]) for a in arms))
