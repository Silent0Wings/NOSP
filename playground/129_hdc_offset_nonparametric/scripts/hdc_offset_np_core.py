"""
Idea 129 (hdc offset with a train-chosen constant and non-parametric offset arms): the gate sentence and its GateSpec,
the constants, the cost-cell arithmetic of the deployed lookup (cell = axis * 51 + round(offset * 50)), the
train-chosen constant plane (HeadroomAudit's rule, train views only), the offset target (best offset on the constant
axis, per training view), the kNN and gradient-boosted-tree arms (axis constant, k chosen on the repo's validation
fold), the arm CSVs, the cell-usage report and the gate rows. Numbers in, numbers out; numpy only. Imports no other idea.
Plan: .ignore/implementation/plan_hdc_offset_nonparametric.md (sections 2 and 3), as amended by the owner 2026-11-15.

    GATE, GATE_NOTE, DECLARED, GATE_SPEC     the gate (plan section 2 as answered by the owner) and its GateSpec
    load_config, pins_problems                configs/hdc_offset_np.json and the empty-or-sha256 pin rule
    cell_cost_ratio                           per cell: costVector / sahCost (HeadroomAudit's normaliser); NaN if unusable
    best_constant_cell                        lowest mean ratio over the TRAINING rows, among cells finite on every row
    target_offsets                            per row, the best offset on a given axis (the offset target)
    predicted_mean_ratio, cell_usage          mean ratio of predicted (axis, offset); distinct cells and share differing
    knn_neighbours, knn_offsets               nearest training rows in pose space; mean of their targets
    train_choose_k                            k from 1 to k_max chosen on the validation fold (repo's sp.val)
    train_gbdt, train_gbdt_numpy, predict_gbdt   the hand-written numpy booster (deterministic, no sampling)
    train_arms                                the three arms for one split: predictions and fitted parameters
    write_arm_csv, read_arm_csv               the headerless m2 prediction CSV that nosp_eval reads
    arm_gate_rows, per_arm_unearned           gate rows per gated arm (worst seed) and the per-arm unearned rule
    summary_markdown                          the gate report text
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# Plan section 2, as answered by the owner 2026-11-15: the gate is applied to the gated arms only; const_train is the
# reported ablation. The thresholds are idea 21's.
GATE = ("The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan section 2), "
        "applied to each gated arm (`knn_offset` and `gbdt_offset`); `const_train` is the reported ablation and the "
        "ResMLP of idea 21 is a reported arm. A gated arm whose worst-seed cap_holdout eta is at or below "
        "`const_train`'s is recorded unearned.")
GATE_NOTE = ("Thresholds of idea 21's gate, per gated arm and per seed: the interleaved split passes nosp_eval (mean eta "
             ">= 0.85), and the cap_holdout pooled eta is > 0.514. The arm's worst seed decides the cap criterion.")
DECLARED = ("declared, owner 2026-11-15 (plan_hdc_offset_nonparametric.md section 2, as answered: gated arms "
            "knn_offset and gbdt_offset; const_train reported as the ablation)")

ABLATION_ARM = "const_train"
GATED_ARMS = ("knn_offset", "gbdt_offset")
NEW_ARMS = (ABLATION_ARM,) + GATED_ARMS
REPORTED_ARM = "resmlp"          # idea 21's ResMLP: reported next to the arms, never decides
SPLITS = ("interleaved", "cap_holdout")
SEEDS_FULL = (1337, 2024, 7, 11, 23, 42, 99, 314)   # idea 21's eight seeds
SEEDS_QUICK = (1337, 2024)
REQUIRED_ETA = 0.85
CAP_ETA_MIN = 0.514
CAP_THRESHOLD = 0.7

AXES = 3
OFFSET_STEPS = 50                # the deployed lookup rounds offset * 50
CELLS_PER_AXIS = OFFSET_STEPS + 1
CELLS = AXES * CELLS_PER_AXIS    # 153 candidates, the records' costVector

GATE_SPEC = GateSpec(
    quantifier="every", unit="arm",
    criteria=(Criterion("interleaved_pass_all_seeds", ">=", 1),
              Criterion("cap_holdout_eta_min_seed", ">", CAP_ETA_MIN)),
    quantifier_phrase="applied to each gated arm",
    min_units=len(GATED_ARMS), model_scored=True, min_seeds_full=len(SEEDS_FULL),
    baseline="idea 21 gate: cap_holdout pooled eta > 0.514 on every seed, interleaved passes nosp_eval on every seed",
    notes="Units are the gated arms (knn_offset, gbdt_offset); each row uses the arm's worst seed. const_train is the "
          "ablation (reported only); the ResMLP is reported only.")


# -- config --------------------------------------------------------------------

def pins_problems(pins: Mapping[str, str]) -> List[str]:
    """A pin is an empty string (the main session fills it) or a 64-character lowercase hex sha256."""
    bad = []
    for key, value in pins.items():
        if not isinstance(value, str):
            bad.append(f"pin {key!r} is not a string")
        elif value and (len(value) != 64 or any(c not in "0123456789abcdef" for c in value)):
            bad.append(f"pin {key!r} is neither empty nor a 64-character hex sha256")
    return bad


def load_config(path: Path) -> Dict[str, Any]:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("gate", "full", "quick", "common", "arms", "pins", "source_roots", "gated_arms", "ablation_arm"):
        if key not in cfg:
            raise ValueError(f"config missing {key!r}")
    if not cfg["source_roots"]:
        raise ValueError("config source_roots must not be empty")
    problems = pins_problems(cfg["pins"])
    if problems:
        raise ValueError("; ".join(problems))
    return cfg


# -- cost cells ----------------------------------------------------------------

def cell_cost_ratio(costs: Any, sah: Any) -> np.ndarray:
    """(N, 153) costVector and (N,) sahCost -> (N, 153) cost / sahCost (HeadroomAudit's normaliser). A cell is NaN when
    its cost is not finite or the view's sahCost is not finite and positive."""
    c = np.asarray(costs, dtype=np.float64)
    s = np.asarray(sah, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != CELLS:
        raise ValueError(f"costs must be (N, {CELLS}), got {c.shape}")
    if s.shape != (c.shape[0],):
        raise ValueError(f"sah must be ({c.shape[0]},), got {s.shape}")
    usable = np.isfinite(s) & (s > 0.0)
    ok = np.isfinite(c) & usable[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(ok, c / np.where(usable, s, 1.0)[:, None], np.nan)


def cell_index_array(axes: Any, offsets: Any) -> np.ndarray:
    """The deployed lookup: axis * 51 + round(offset * 50) clamped to [0, 50] (round half up, as the C++ side)."""
    a = np.asarray(axes, dtype=np.int64)
    o = np.asarray(offsets, dtype=np.float64)
    j = np.clip(np.floor(o * OFFSET_STEPS + 0.5), 0, OFFSET_STEPS).astype(np.int64)
    return a * CELLS_PER_AXIS + j


def cell_axis_offset(cell: int) -> Tuple[int, int, float]:
    axis, j = divmod(int(cell), CELLS_PER_AXIS)
    return axis, j, j / OFFSET_STEPS


def best_constant_cell(ratio: np.ndarray, rows: Sequence[int]) -> Dict[str, Any]:
    """The constant plane, as HeadroomAudit chooses it: the lowest mean ratio over `rows` among the cells finite on EVERY
    row of `rows` (a cell rejected on some view cannot be pose-independent). Ties go to the lowest index. Only the given
    (training) rows are read."""
    rows = np.asarray(rows, dtype=np.int64)
    if rows.size == 0:
        raise ValueError("best_constant_cell needs at least one training row")
    block = ratio[rows]
    finite_all = ~np.isnan(block).any(axis=0)
    if not finite_all.any():
        raise ValueError("no cell is finite on every training row")
    total = np.where(np.isnan(block), 0.0, block).sum(axis=0)
    mean = np.where(finite_all, total / rows.size, np.inf)
    cell = int(np.argmin(mean))
    axis, j, offset = cell_axis_offset(cell)
    return {"cell": cell, "axis": axis, "j": j, "offset": offset,
            "train_mean_ratio": float(mean[cell]), "train_rows": int(rows.size),
            "cells_finite_everywhere": int(finite_all.sum())}


def target_offsets(ratio: np.ndarray, rows: Sequence[int], axis: int) -> Tuple[np.ndarray, np.ndarray]:
    """Offset target per row: the best offset on `axis` (argmin of the row's ratio over that axis's 51 cells).
    Returns (offsets, valid); a row with no finite cell on the axis is not valid."""
    rows = np.asarray(rows, dtype=np.int64)
    block = ratio[rows][:, int(axis) * CELLS_PER_AXIS:(int(axis) + 1) * CELLS_PER_AXIS]
    filled = np.where(np.isnan(block), np.inf, block)
    j = filled.argmin(axis=1)
    valid = np.isfinite(filled[np.arange(rows.size), j])
    return j / OFFSET_STEPS, valid


def predicted_mean_ratio(ratio: np.ndarray, rows: Sequence[int], axes: Any, offsets: Any) -> float:
    """Mean cost ratio of the predicted (axis, offset) on the given rows (NaN cells left out; inf if none is valid)."""
    rows = np.asarray(rows, dtype=np.int64)
    vals = ratio[rows, cell_index_array(axes, offsets)]
    vals = vals[~np.isnan(vals)]
    return float(vals.mean()) if vals.size else float("inf")


def cell_usage(axes: Any, offsets: Any, const_cell: int) -> Dict[str, Any]:
    """Reported only: how many distinct cells the predictions use, and the share that differ from the constant cell."""
    cells = cell_index_array(axes, offsets)
    return {"distinct_cells": int(np.unique(cells).size),
            "share_differing_from_constant": float(np.mean(cells != int(const_cell)))}


# -- non-parametric offset arms -----------------------------------------------

def knn_neighbours(train_feat: np.ndarray, query_feat: np.ndarray, k_max: int) -> np.ndarray:
    """(Q, k_max) positions in `train_feat` of the nearest training rows (Euclidean, stable order)."""
    a = np.asarray(train_feat, dtype=np.float64)
    b = np.asarray(query_feat, dtype=np.float64)
    if k_max < 1 or k_max > len(a):
        raise ValueError(f"k_max {k_max} must be between 1 and the {len(a)} training rows")
    d2 = (b * b).sum(axis=1)[:, None] + (a * a).sum(axis=1)[None, :] - 2.0 * (b @ a.T)
    return np.argsort(d2, axis=1, kind="stable")[:, :k_max]


def knn_offsets(targets: np.ndarray, neighbours: np.ndarray, k: int) -> np.ndarray:
    return np.asarray(targets, dtype=np.float64)[neighbours[:, :k]].mean(axis=1)


def train_choose_k(feat: np.ndarray, ratio: np.ndarray, train_rows: Sequence[int], val_rows: Sequence[int],
                   cfg: Mapping[str, Any]) -> Tuple[int, Dict[int, float], int]:
    """k in 1..k_max chosen on the validation fold (the repo's sp.val: whole unseen directions), scored by the cost
    ratio of the kNN offsets on the constant axis. Fitted on the training rows only. Ties go to the smaller k."""
    train_rows = np.asarray(train_rows, dtype=np.int64)
    val_rows = np.asarray(val_rows, dtype=np.int64)
    if val_rows.size == 0:
        raise ValueError("the validation fold is empty")
    axis = best_constant_cell(ratio, train_rows)["axis"]
    targets, valid = target_offsets(ratio, train_rows, axis)
    pool, pool_t = train_rows[valid], targets[valid]
    k_max = int(cfg["k_max"])
    nb = knn_neighbours(feat[pool], feat[val_rows], k_max)
    table: Dict[int, float] = {}
    for k in range(1, k_max + 1):
        table[k] = predicted_mean_ratio(ratio, val_rows, np.full(val_rows.size, axis), knn_offsets(pool_t, nb, k))
    k_best = min(table, key=lambda kk: (table[kk], kk))
    return int(k_best), table, int(axis)


def train_gbdt(X: Any, y: Any, cfg: Mapping[str, Any]) -> Dict[str, Any]:
    """The hand-written numpy booster, always (the config must say numpy: no switching on what is installed)."""
    if cfg["gbdt_backend"] != "numpy":
        raise ValueError(f"gbdt_backend must be 'numpy', got {cfg['gbdt_backend']!r}")
    g = cfg["gbdt"]
    hyper = {"n_iter": int(g["n_iter"]), "learning_rate": float(g["learning_rate"]),
             "max_depth": int(g["max_depth"]), "bins": int(g["bins"]), "min_leaf": int(g["min_leaf"])}
    serial = train_gbdt_numpy(X, y, n_iter=hyper["n_iter"], learning_rate=hyper["learning_rate"],
                              max_depth=hyper["max_depth"], bins=hyper["bins"], min_leaf=hyper["min_leaf"])
    return {"backend": "numpy", "hyper": hyper, "serial": serial}


def _quantile_thresholds(X: np.ndarray, bins: int) -> List[List[float]]:
    qs = np.linspace(0.0, 1.0, bins + 2)[1:-1]
    return [sorted({float(v) for v in np.quantile(X[:, f], qs)}) for f in range(X.shape[1])]


def _fit_tree(X: np.ndarray, r: np.ndarray, thresholds: List[List[float]], depth: int, min_leaf: int) -> Dict[str, Any]:
    def build(idx: np.ndarray, d: int) -> Dict[str, Any]:
        rs = r[idx]
        n = int(idx.size)
        leaf = {"leaf": float(rs.mean()) if n else 0.0}
        if d == 0 or n < 2 * min_leaf:
            return leaf
        total = float(rs.sum())
        xs_all = X[idx]
        best = None
        for f, ths in enumerate(thresholds):
            xs = xs_all[:, f]
            for th in ths:
                m = xs <= th
                nl = int(m.sum())
                nr = n - nl
                if nl < min_leaf or nr < min_leaf:
                    continue
                sl = float(rs[m].sum())
                sr = total - sl
                gain = sl * sl / nl + sr * sr / nr
                if best is None or gain > best[0]:
                    best = (gain, f, th, m)
        if best is None:
            return leaf
        _, f, th, m = best
        return {"f": int(f), "th": float(th), "left": build(idx[m], d - 1), "right": build(idx[~m], d - 1)}
    return build(np.arange(X.shape[0]), depth)


def _tree_predict(tree: Mapping[str, Any], X: np.ndarray) -> np.ndarray:
    out = np.zeros(X.shape[0], dtype=np.float64)

    def rec(node: Mapping[str, Any], idx: np.ndarray) -> None:
        if "leaf" in node:
            out[idx] = node["leaf"]
            return
        m = X[idx, node["f"]] <= node["th"]
        rec(node["left"], idx[m])
        rec(node["right"], idx[~m])

    rec(tree, np.arange(X.shape[0]))
    return out


def train_gbdt_numpy(X: Any, y: Any, *, n_iter: int, learning_rate: float, max_depth: int, bins: int,
                     min_leaf: int) -> Dict[str, Any]:
    """Squared-error gradient boosting with exact greedy depth-limited trees over quantile thresholds. Deterministic
    (no sampling). Returns a JSON-serialisable model."""
    X = np.asarray(X, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    thresholds = _quantile_thresholds(X, bins)
    base = float(y.mean())
    pred = np.full(y.shape[0], base)
    trees = []
    for _ in range(int(n_iter)):
        tree = _fit_tree(X, y - pred, thresholds, int(max_depth), int(min_leaf))
        pred = pred + float(learning_rate) * _tree_predict(tree, X)
        trees.append(tree)
    return {"base": base, "learning_rate": float(learning_rate), "trees": trees}


def predict_gbdt(fit: Mapping[str, Any], X: Any) -> np.ndarray:
    X = np.asarray(X, dtype=np.float64)
    serial = fit["serial"]
    out = np.full(X.shape[0], serial["base"], dtype=np.float64)
    for tree in serial["trees"]:
        out += serial["learning_rate"] * _tree_predict(tree, X)
    return out


def train_arms(feat: np.ndarray, ratio: np.ndarray, train_rows: Sequence[int], val_rows: Sequence[int],
               query_rows: Sequence[int], cfg: Mapping[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Dict[str, np.ndarray]]]:
    """The three arms for one split. Fitted on `train_rows` only (k is chosen on `val_rows`, the repo's validation fold);
    predictions are for `query_rows` (the held-out test views). Returns (JSON-safe parameters, predictions per arm).
    The routine is deterministic, so the seed does not enter it."""
    train_rows = np.asarray(train_rows, dtype=np.int64)
    val_rows = np.asarray(val_rows, dtype=np.int64)
    query_rows = np.asarray(query_rows, dtype=np.int64)
    const = best_constant_cell(ratio, train_rows)
    k, table, axis = train_choose_k(feat, ratio, train_rows, val_rows, cfg)
    targets, valid = target_offsets(ratio, train_rows, axis)
    pool, pool_t = train_rows[valid], targets[valid]

    nb = knn_neighbours(feat[pool], feat[query_rows], k)
    knn_off = np.clip(knn_offsets(pool_t, nb, k), 0.0, 1.0)
    fit = train_gbdt(feat[pool], pool_t, cfg)
    gb_off = np.clip(predict_gbdt(fit, feat[query_rows]), 0.0, 1.0)

    q = int(query_rows.size)
    axes = np.full(q, axis, dtype=np.int64)
    preds = {
        "const_train": {"axis": axes, "offset": np.full(q, const["offset"], dtype=np.float64)},
        "knn_offset": {"axis": axes.copy(), "offset": knn_off},
        "gbdt_offset": {"axis": axes.copy(), "offset": gb_off},
    }
    params = {
        "train_rows": int(train_rows.size), "target_valid_rows": int(pool.size),
        "val_rows": int(val_rows.size), "query_rows": q,
        "constant": {k2: const[k2] for k2 in ("cell", "axis", "j", "offset", "train_mean_ratio",
                                              "cells_finite_everywhere")},
        "knn_offset": {"axis": int(axis), "k": int(k), "val_table": {str(kk): float(v) for kk, v in table.items()}},
        "gbdt_offset": {"backend": fit["backend"], "hyper": fit["hyper"], "serial": fit["serial"], "axis": int(axis)},
    }
    return params, preds


# -- CSV and gate rows ---------------------------------------------------------

def write_arm_csv(path: Path, view_ids: Any, axes: Any, offsets: Any, comments: Sequence[str]) -> int:
    """Headerless m2 CSV (viewId,axis,offset) with '#' provenance lines, the format export_predictions.py writes."""
    vid = np.asarray(view_ids, dtype=np.int64)
    ax = np.asarray(axes, dtype=np.int64)
    off = np.asarray(offsets, dtype=np.float64)
    if not (vid.shape == ax.shape == off.shape):
        raise ValueError("view_ids, axes and offsets must have the same length")
    if not np.all(np.isfinite(off)):
        raise ValueError("non-finite offset in an arm's predictions")
    if np.any((off < 0.0) | (off > 1.0)):
        raise ValueError("offset outside [0, 1]; clip before writing")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {c}" for c in comments]
    lines += [f"{int(v)},{int(a)},{float(o):.6f}" for v, a, o in zip(vid, ax, off)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return int(vid.size)


def read_arm_csv(path: Path) -> List[Tuple[int, int, float]]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        v, a, o = s.split(",")
        rows.append((int(v), int(a), float(o)))
    return rows


def arm_gate_rows(eval_rows: Sequence[Mapping[str, Any]], seeds: Sequence[int],
                  arms: Sequence[str] = GATED_ARMS) -> List[Dict[str, Any]]:
    """One row per arm (the gate's units): whether the interleaved split passed on every seed, and the worst seed's
    cap_holdout pooled eta. A non-finite eta on any seed makes the worst-seed value NaN (never a silent min).
    Raises ValueError when a seed is missing for an arm."""
    want = {int(s) for s in seeds}
    rows = []
    for arm in arms:
        mine = [r for r in eval_rows if r.get("arm") == arm]
        inter = [r for r in mine if r.get("split") == "interleaved"]
        cap = [r for r in mine if r.get("split") == "cap_holdout"]
        if {int(r["seed"]) for r in inter} != want or {int(r["seed"]) for r in cap} != want \
                or len(inter) != len(want) or len(cap) != len(want):
            raise ValueError(f"{arm}: expected one interleaved and one cap_holdout nosp_eval row per seed")
        vals = [float(r["eta_pooled"]) for r in cap]
        cap_min = min(vals) if all(math.isfinite(v) for v in vals) else float("nan")
        rows.append({
            "unit": arm,
            "interleaved_pass_all_seeds": 1 if all(bool(r["passed"]) for r in inter) else 0,
            "cap_holdout_eta_min_seed": cap_min,
            "seeds_measured": len(want),
        })
    return rows


def per_arm_unearned(gated_rows: Sequence[Mapping[str, Any]], ablation_row: Mapping[str, Any]) -> Dict[str, str]:
    """Per gated arm: a gated arm that passes its gate but whose worst-seed cap eta is at or below const_train's is
    unearned (the verdict is kept). Returns arm -> message ('' when earned or not passing)."""
    const = float(ablation_row["cap_holdout_eta_min_seed"])
    out: Dict[str, str] = {}
    for r in gated_rows:
        msg = ""
        if GATE_SPEC.unit_passes(r):
            cap = float(r["cap_holdout_eta_min_seed"])
            if not math.isfinite(const):
                msg = "not comparable: const_train's worst-seed cap eta is not finite"
            elif cap <= const:
                msg = f"unearned: worst-seed cap eta {cap:.4f} is at or below const_train's {const:.4f}"
        out[r["unit"]] = msg
    return out


def summary_markdown(mode: str, result: Any, gated_rows: Sequence[Mapping[str, Any]],
                     ablation_row: Mapping[str, Any], unearned: Mapping[str, str],
                     usage_rows: Sequence[Mapping[str, Any]]) -> str:
    lines = [f"# idea 129 -- hdc offset, non-parametric arms ({mode} run)", "",
             f"**Verdict: {result.verdict}** -- {result.detail}", "",
             f"Gate ({DECLARED}):", "", f"> {GATE}", "", GATE_NOTE, "",
             "| gated arm | interleaved passes on every seed | worst-seed cap_holdout pooled eta | seeds | note |",
             "|---|---:|---:|---:|---|"]
    for r in gated_rows:
        lines.append(f"| {r['unit']} | {'yes' if r['interleaved_pass_all_seeds'] else 'no'} | "
                     f"{r['cap_holdout_eta_min_seed']:.4f} | {r['seeds_measured']} | {unearned.get(r['unit'], '')} |")
    lines += ["", f"Ablation, reported only (not gated): `{ablation_row['unit']}` interleaved passes on every seed: "
              f"{'yes' if ablation_row['interleaved_pass_all_seeds'] else 'no'}; worst-seed cap_holdout pooled eta "
              f"{ablation_row['cap_holdout_eta_min_seed']:.4f}.", "",
              "Cell usage (reported only): distinct cells used, and share of test views whose cell differs from the "
              "constant cell.", "",
              "| arm | seed | split | distinct cells | share differing from constant |", "|---|---:|---|---:|---:|"]
    for u in usage_rows:
        lines.append(f"| {u['arm']} | {u['seed']} | {u['split']} | {u['distinct_cells']} | "
                     f"{u['share_differing_from_constant']:.4f} |")
    return "\n".join(lines) + "\n"
