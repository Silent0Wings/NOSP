"""Idea 221 - pure helpers (numpy only; no file, no tool, no random). Forest layout as idea 217's flat file
(cpp/src/x217_picker.hpp and picker_models.write_forest): int32 header [magic 2171, mode, trees, nodes], then int32 roots[trees],
int32 feature[nodes], float32 threshold[nodes], int32 left[nodes], int32 right[nodes], float32 value[nodes]. Children are
global node ids of the file; a leaf has feature < 0 and left = right = -1. Mode 0 (random forest): score = mean of the leaves
of all trees. Mode 1 (boosted trees): score = sum of the leaves (the learning rate is already in the leaves).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

FOREST_MAGIC = 2171
MODE_MEAN = 0
MODE_SUM = 1
FOREST_KEYS = ("roots", "feature", "threshold", "left", "right", "value")
FOREST_TYPES = {"roots": "<i4", "feature": "<i4", "threshold": "<f4", "left": "<i4", "right": "<i4", "value": "<f4"}
GATE_CRITERIA = ("faster_than_growth", "below_engine_time", "tree_within_tolerance", "aa_control_ok")

Forest = Tuple[np.ndarray, Dict[str, np.ndarray]]


def merge_forests(forests: Sequence[Forest]) -> Forest:
    """Merge the forests of one vote (the seed models of one setting) into one forest whose score is the MEAN of their
    scores. Mean-mode forest i with T_i trees scores (1/T_i) * sum of its leaves; the merged forest has T = n * (trees)
    in total and each leaf of forest i is multiplied by T / (n * T_i), so (1/T) * sum gives (1/n) * sum_i score_i. A
    sum-mode forest (boosted trees) gets each leaf multiplied by 1/n. Mixed modes are refused."""
    if not forests:
        raise ValueError("merge_forests needs at least one forest")
    modes = {int(h[1]) for h, _ in forests}
    if len(modes) != 1:
        raise ValueError("the forests to merge have different modes")
    mode = modes.pop()
    if mode not in (MODE_MEAN, MODE_SUM):
        raise ValueError("mode must be 0 (mean) or 1 (sum)")
    n = len(forests)
    trees_total = sum(int(h[2]) for h, _ in forests)
    roots, feature, thr, left, right, value = [], [], [], [], [], []
    node_base = 0
    for h, a in forests:
        t_i, nodes = int(h[2]), int(h[3])
        if t_i <= 0 or nodes <= 0:
            raise ValueError("a forest with no trees or no nodes cannot be merged")
        factor = trees_total / float(n * t_i) if mode == MODE_MEAN else 1.0 / float(n)
        feat = np.asarray(a["feature"], np.int64)
        leaf = feat < 0
        roots.append(np.asarray(a["roots"], np.int64) + node_base)
        feature.append(feat)
        thr.append(np.asarray(a["threshold"], np.float64))
        lft = np.asarray(a["left"], np.int64)
        rgt = np.asarray(a["right"], np.int64)
        left.append(np.where(leaf, -1, lft + node_base))
        right.append(np.where(leaf, -1, rgt + node_base))
        val = np.asarray(a["value"], np.float64)
        value.append(np.where(leaf, val * factor, val))
        node_base += nodes
    header = np.array([FOREST_MAGIC, mode, trees_total, node_base], dtype="<i4")
    arrays = {
        "roots": np.concatenate(roots).astype("<i4"),
        "feature": np.concatenate(feature).astype("<i4"),
        "threshold": np.concatenate(thr).astype("<f4"),
        "left": np.concatenate(left).astype("<i4"),
        "right": np.concatenate(right).astype("<i4"),
        "value": np.concatenate(value).astype("<f4"),
    }
    return header, arrays


def forest_scores(header: np.ndarray, arrays: Mapping[str, np.ndarray], x: Any) -> np.ndarray:
    """Reference score of each row of x (plain Python walk; for the parity check and the tests, small inputs only)."""
    xs = np.asarray(x, np.float32)
    feat = np.asarray(arrays["feature"])
    thr = np.asarray(arrays["threshold"], np.float32)
    lft = np.asarray(arrays["left"])
    rgt = np.asarray(arrays["right"])
    val = np.asarray(arrays["value"], np.float64)
    roots = [int(r) for r in np.asarray(arrays["roots"])]
    out = np.zeros(xs.shape[0], np.float64)
    for i in range(xs.shape[0]):
        total = 0.0
        for k in roots:
            while feat[k] >= 0:
                k = int(lft[k]) if xs[i, int(feat[k])] <= thr[k] else int(rgt[k])
            total += float(val[k])
        out[i] = total / len(roots) if int(header[1]) == MODE_MEAN else total
    return out


def parity_error(merged: Sequence[float], singles: Sequence[Sequence[float]]) -> float:
    """Largest absolute difference between the merged score and the mean of the single-model scores, over all rows."""
    m = np.asarray(merged, np.float64)
    s = np.mean(np.asarray(singles, np.float64), axis=0)
    return float(np.max(np.abs(m - s)))


def median_of(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if math.isfinite(float(v))]
    if not vals:
        return float("nan")
    return float(np.median(np.asarray(vals, np.float64)))


def tree_eligible(per_mesh_pct: Mapping[str, float], median_max: float = 0.5, mesh_max: float = 1.5) -> bool:
    """One model's validation tree cost: the median over meshes at most median_max and the worst mesh at most mesh_max
    (percent against the growth rule). Any missing or non-finite value makes it not eligible."""
    vals = [float(v) for v in per_mesh_pct.values()]
    if not vals or not all(math.isfinite(v) for v in vals):
        return False
    return median_of(vals) <= float(median_max) and max(vals) <= float(mesh_max)


def arm_eligible(per_seed_mesh_pct: Mapping[str, Mapping[str, float]], median_max: float = 0.5,
                 mesh_max: float = 1.5) -> bool:
    """A candidate arm. A single-seed arm passes only when EVERY one of its seeds passes. A vote arm is one model: pass
    it as {"vote": per_mesh}. An empty input is not eligible."""
    if not per_seed_mesh_pct:
        return False
    return all(tree_eligible(v, median_max, mesh_max) for v in per_seed_mesh_pct.values())


def pick_gated(rows: Sequence[Mapping[str, Any]], go_min: float = 0.03) -> Dict[str, Any]:
    """The threshold pick. Each row: arm (name), eligible (bool), net_saving (predicted, a fraction of the update).
    Among the eligible rows the gated arm is the one with the largest net saving (ties: lower name). No eligible row:
    no gate, go False. Eligible but the largest saving under go_min: no gate, go False (the count stops as a no-go)."""
    eligible = [r for r in rows if bool(r["eligible"])]
    if not eligible:
        return {"gated": None, "go": False, "reason": "none eligible", "best": None}
    ranked = sorted(eligible, key=lambda r: (-float(r["net_saving"]) if math.isfinite(float(r["net_saving"])) else 1e9,
                                              str(r["arm"])))
    best = ranked[0]
    saving = float(best["net_saving"])
    if not (math.isfinite(saving) and saving >= float(go_min)):
        return {"gated": None, "go": False, "reason": "predicted net saving under the go rule", "best": best["arm"]}
    return {"gated": best["arm"], "go": True, "reason": "", "best": best["arm"]}


def gate_legs(stats: Mapping[str, float], tree_max_pct: float = 1.0, mesh_max_pct: float = 3.0,
              aa_ratio_max: float = 0.015, aa_half_max: float = 0.015) -> Dict[str, float]:
    """The four legs of gate C (owner pick, decision 358) as 0/1 values. stats keys: time_vs_growth_med,
    time_vs_growth_hi, time_vs_engine_med, tree_vs_growth_med_pct, tree_vs_growth_max_mesh_pct, aa_ratio, aa_half_width.
    A missing or nan value fails its leg."""
    def val(key: str) -> float:
        return float(stats.get(key, float("nan")))

    tree_med, tree_max = val("tree_vs_growth_med_pct"), val("tree_vs_growth_max_mesh_pct")
    aa_r, aa_h = val("aa_ratio"), val("aa_half_width")
    legs = {
        "faster_than_growth": math.isfinite(val("time_vs_growth_med")) and val("time_vs_growth_med") < 1.0
                              and math.isfinite(val("time_vs_growth_hi")) and val("time_vs_growth_hi") < 1.0,
        "below_engine_time": math.isfinite(val("time_vs_engine_med")) and val("time_vs_engine_med") < 1.0,
        "tree_within_tolerance": math.isfinite(tree_med) and tree_med <= tree_max_pct
                                 and math.isfinite(tree_max) and tree_max <= mesh_max_pct,
        "aa_control_ok": math.isfinite(aa_r) and abs(aa_r - 1.0) <= aa_ratio_max
                         and math.isfinite(aa_h) and aa_h <= aa_half_max,
    }
    return {k: (1.0 if legs[k] else 0.0) for k in GATE_CRITERIA}


def new_seed_problems(seeds: Mapping[str, Sequence[int]], earlier: Mapping[str, Sequence[int]]) -> List[str]:
    """Seeds of this idea that already appear in an earlier idea's list. Empty when every seed is new."""
    out: List[str] = []
    for name, mine in seeds.items():
        for label, old in earlier.items():
            clash = sorted(set(int(s) for s in mine) & set(int(s) for s in old))
            if clash:
                out.append(f"{name} seeds {clash} also appear in {label}")
    return out


def stage_limit_problems(limits: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Each stage timeout must be exactly twice its estimate (minutes to seconds)."""
    out = []
    for name, v in limits.items():
        if abs(float(v["timeout_s"]) - 2.0 * 60.0 * float(v["estimate_min"])) > 1e-9:
            out.append(f"{name}: timeout_s {v['timeout_s']} is not twice the {v['estimate_min']} minute estimate")
    return out


# -- thresholds, arm rows, family choice -----------------------------------------------------------------------------------

def extra_thresholds(taus: Sequence[float], anchor: float, count: int = 4, direction: str = "lower") -> List[float]:
    """Extra, more cautious thresholds for one setting. A ratio-target model rebuilds a candidate when its score is ABOVE
    the threshold (idea 217 x217_picker.cpp NodeDecision: score > tau), so a lower threshold rebuilds more and keeps the
    tree closer to the growth rule: direction "lower" is the cautious one. The extras are `count` values evenly spaced
    strictly between two recorded thresholds: for "lower", the recorded one just below the anchor (0.0 when none) and the
    smallest recorded one at or above the anchor; for "higher", the mirror image (recorded one at or below the anchor and
    the next one above it, or twice it when none). For "lower", when the widest gap between adjacent recorded values at
    or below the anchor is wider than that gap, the extras are spread over the widest gap instead. The recorded values
    are never repeated."""
    vals = sorted({float(t) for t in taus if math.isfinite(float(t))})
    if not vals or int(count) < 1:
        return []
    eps = 1e-9
    if direction == "lower":
        above = [v for v in vals if v >= float(anchor) - eps]
        hi = min(above) if above else max(vals)
        below = [v for v in vals if v < hi - eps]
        lo = max(below) if below else 0.0
        # When a wider gap lies between two adjacent recorded values at or below the anchor, spread the extras over the
        # widest one instead (the gap just below the anchor may be tiny and leave the rest of the range uncovered).
        pts = [v for v in vals if v <= float(anchor) + eps]
        if len(pts) >= 2:
            widest = max(range(len(pts) - 1), key=lambda i: (pts[i + 1] - pts[i], -i))
            if pts[widest + 1] - pts[widest] > (hi - lo) + eps:
                lo, hi = pts[widest], pts[widest + 1]
    elif direction == "higher":
        below = [v for v in vals if v <= float(anchor) + eps]
        lo = max(below) if below else min(vals)
        above = [v for v in vals if v > lo + eps]
        hi = min(above) if above else (2.0 * lo if lo > 0.0 else 1.0)
    else:
        raise ValueError("direction must be 'lower' or 'higher'")
    n = int(count)
    return [lo + (hi - lo) * k / (n + 1) for k in range(1, n + 1)]


def candidate_thresholds(taus: Sequence[float], anchor: float, count: int = 4, direction: str = "lower") -> List[float]:
    """The recorded thresholds plus the extras, ascending, distinct."""
    base = [float(t) for t in taus if math.isfinite(float(t))]
    return sorted(set(base) | set(extra_thresholds(base, anchor, count, direction)))


def nearest_value(values: Sequence[float], target: float) -> float:
    """The value of the list nearest to target (ties: the lower one). Used to bench a model at the anchor threshold."""
    vals = sorted(float(v) for v in values if math.isfinite(float(v)))
    if not vals:
        raise ValueError("no value to pick from")
    return min(vals, key=lambda v: (abs(v - float(target)), v))


def quick_pair(values: Sequence[float]) -> List[float]:
    """Two thresholds for a wiring run: the first and the middle one of the ascending list."""
    vals = sorted(values)
    if len(vals) <= 2:
        return vals
    return [vals[0], vals[len(vals) // 2]]


def default_saving(share_avoided: float, rebuild_us: float, frame_us: float, infer_us: float) -> float:
    """Idea 217's predicted net saving (picker_core.predicted_net_saving), restated so the tests need no other file."""
    return (float(share_avoided) * float(rebuild_us) - float(infer_us)) / float(frame_us)


def arm_row(name: str, per_model: Mapping[str, Mapping[str, Any]], rebuild_us: float, frame_us: float,
            median_max: float = 0.5, mesh_max: float = 1.5, saving_fn: Optional[Any] = None) -> Dict[str, Any]:
    """One candidate arm over the validation meshes. per_model maps a model name (a seed, or "vote") to
    {"tree": {mesh: percent worse than growth}, "avoided": {mesh: share of rebuilt nodes avoided}, "cost_us": inputs plus
    model, "usable": bool}. A single-seed arm has one entry per seed and needs every seed eligible; its saving is
    predicted from the worst seed (smallest avoided share, largest cost). Returns arm, eligible, net_saving, avoided,
    cost_us, tree_median_pct and tree_max_mesh_pct (the worst model of each)."""
    fn = saving_fn if saving_fn is not None else default_saving
    if not per_model:
        return {"arm": name, "eligible": False, "net_saving": float("nan"), "avoided": float("nan"), "cost_us": float("nan"),
                "tree_median_pct": float("nan"), "tree_max_mesh_pct": float("nan"), "usable": False}
    usable = all(bool(m["usable"]) for m in per_model.values())
    tree_ok = arm_eligible({k: m["tree"] for k, m in per_model.items()}, median_max, mesh_max)
    avoided = min(median_of(list(m["avoided"].values())) for m in per_model.values())
    cost = max(float(m["cost_us"]) for m in per_model.values())
    med = [median_of(list(m["tree"].values())) for m in per_model.values()]
    worst = [max(float(v) for v in m["tree"].values()) for m in per_model.values()]
    saving = float(fn(avoided, rebuild_us, frame_us, cost)) if math.isfinite(avoided) and math.isfinite(cost) else float("nan")
    return {"arm": name, "eligible": bool(usable and tree_ok), "net_saving": saving, "avoided": avoided, "cost_us": cost,
            "tree_median_pct": max(med), "tree_max_mesh_pct": max(worst), "usable": bool(usable)}


def best_by_family(rows: Sequence[Mapping[str, Any]], skip: Optional[str] = None) -> Dict[str, Mapping[str, Any]]:
    """Per family (row["family"]) the eligible row with the largest finite net saving (ties: lower arm name). The family
    `skip` (the gated one) is left out."""
    out: Dict[str, Mapping[str, Any]] = {}
    for r in rows:
        fam = str(r["family"])
        if fam == skip or not bool(r["eligible"]) or not math.isfinite(float(r["net_saving"])):
            continue
        cur = out.get(fam)
        if cur is None or (float(r["net_saving"]), str(cur["arm"])) > (float(cur["net_saving"]), str(r["arm"])):
            out[fam] = r
    return out
