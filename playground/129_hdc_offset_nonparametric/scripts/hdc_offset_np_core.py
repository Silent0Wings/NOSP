"""
Idea 129 (hdc offset with a train-chosen constant and non-parametric offset arms): the gate sentence and its
GateSpec, the constants, the cost-cell arithmetic of the deployed lookup (cell = axis * 51 + round(offset * 50)),
the train-chosen constant plane, the kNN and gradient-boosted-tree offset arms (axis constant), the seeded inner
split, the arm CSVs, and the gate rows. Numbers in, numbers out; numpy only (sklearn is optional and imported inside
train_gbdt only). Imports no other idea.
Plan: .ignore/implementation/plan_hdc_offset_nonparametric.md (sections 2 and 3).

    GATE, GATE_NOTE, DECLARED, GATE_SPEC    the gate (plan section 2, verbatim sentence), its thresholds, its GateSpec
    load_config, pins_problems              configs/hdc_offset_np.json and the empty-or-sha256 pin rule
    cell_cost_ratio                         per view: cost of each of the 153 cells over the view's best finite cost
    best_constant_cell                      the cell with the lowest mean ratio over the given (training) rows only
    predicted_mean_ratio                    mean ratio of predicted (axis, offset) pairs over the given rows
    knn_neighbours, knn_offsets             k nearest training views in pose space; mean of their best offsets
    split_inner                             seeded inner train / validation split of the training views
    train_choose_k                          k from 1 to k_max chosen on the inner validation views (training data only)
    train_gbdt, train_gbdt_numpy, predict_gbdt   boosted trees: sklearn HistGradientBoostingRegressor, or numpy
    train_arms                              the three new arms for one seed x split: predictions and fitted parameters
    write_arm_csv, read_arm_csv             the headerless m2 prediction CSV that nosp_eval reads
    arm_gate_rows                           one row per new arm (the gate's units) from the nosp_eval rows
    unearned_note, summary_markdown         the unearned rule and the gate report text
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# Plan section 2, verbatim (the gate sentence plus the unearned rule). [ambigious] [need revision]: the owner confirms
# the wording and the thresholds before any run.
GATE = ("The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan "
        "section 2), applied to each new arm; the ResMLP of idea 21 is a reported arm. "
        "A PASS where `const_train` is at least as good is recorded unearned.")
GATE_NOTE = ("Thresholds of idea 21's gate, per new arm and per seed: the interleaved split passes nosp_eval (mean eta "
             ">= 0.85), and the cap_holdout pooled eta is > 0.514. The arm's worst seed decides the cap criterion.")
DECLARED = ("PROPOSED 2026-11-15 from plan_hdc_offset_nonparametric.md section 2 by a coding worker; [ambigious] "
            "[need revision]; the owner confirms before any run")

NEW_ARMS = ("const_train", "knn_offset", "gbdt_offset")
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
    quantifier_phrase="applied to each new arm",
    min_units=len(NEW_ARMS), model_scored=True, min_seeds_full=len(SEEDS_FULL),
    baseline="idea 21 gate: cap_holdout pooled eta > 0.514 on every seed, interleaved passes nosp_eval on every seed",
    notes="Units are the three new arms; each arm's row is built from its worst seed. The ResMLP is reported only.")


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
    for key in ("gate", "full", "quick", "common", "arms", "pins", "source_roots"):
        if key not in cfg:
            raise ValueError(f"config missing {key!r}")
    if not cfg["source_roots"]:
        raise ValueError("config source_roots must not be empty")
    problems = pins_problems(cfg["pins"])
    if problems:
        raise ValueError("; ".join(problems))
    return cfg


# -- cost cells ----------------------------------------------------------------

def cell_cost_ratio(costs: Any) -> np.ndarray:
    """(N, 153) costs -> (N, 153) cost / the view's best finite cost. Non-finite cells stay NaN (never chosen); a view
    with no finite positive cost is all NaN and is left out of every mean."""
    c = np.asarray(costs, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != CELLS:
        raise ValueError(f"costs must be (N, {CELLS}), got {c.shape}")
    finite = np.isfinite(c)
    best = np.where(finite, c, np.inf).min(axis=1)
    ok = np.isfinite(best) & (best > 0.0)
    denom = np.where(ok, best, 1.0)
    return np.where(finite & ok[:, None], c / denom[:, None], np.nan)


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
    """The constant plane: the one cell with the lowest mean ratio over `rows`. Only the rows given (the training
    views) are read; the held-out views never enter this choice."""
    rows = np.asarray(rows, dtype=np.int64)
    if rows.size == 0:
        raise ValueError("best_constant_cell needs at least one training row")
    block = ratio[rows]
    valid = ~np.isnan(block)
    counts = valid.sum(axis=0)
    sums = np.where(valid, block, 0.0).sum(axis=0)
    mean = np.where(counts > 0, sums / np.maximum(counts, 1), np.inf)
    cell = int(np.argmin(mean))
    axis, j, offset = cell_axis_offset(cell)
    return {"cell": cell, "axis": axis, "j": j, "offset": offset,
            "train_mean_ratio": float(mean[cell]), "train_rows": int(rows.size)}


def predicted_mean_ratio(ratio: np.ndarray, rows: Sequence[int], axes: Any, offsets: Any) -> float:
    """Mean cost ratio of the predicted (axis, offset) on the given rows (NaN rows left out; inf if none is valid)."""
    rows = np.asarray(rows, dtype=np.int64)
    vals = ratio[rows, cell_index_array(axes, offsets)]
    vals = vals[~np.isnan(vals)]
    return float(vals.mean()) if vals.size else float("inf")


# -- non-parametric offset arms -----------------------------------------------

def knn_neighbours(train_feat: np.ndarray, query_feat: np.ndarray, k_max: int) -> np.ndarray:
    """(Q, k_max) positions in `train_feat` of the nearest training views (Euclidean, stable order)."""
    a = np.asarray(train_feat, dtype=np.float64)
    b = np.asarray(query_feat, dtype=np.float64)
    if k_max < 1 or k_max > len(a):
        raise ValueError(f"k_max {k_max} must be between 1 and the {len(a)} training views")
    d2 = (b * b).sum(axis=1)[:, None] + (a * a).sum(axis=1)[None, :] - 2.0 * (b @ a.T)
    return np.argsort(d2, axis=1, kind="stable")[:, :k_max]


def knn_offsets(train_t: np.ndarray, neighbours: np.ndarray, k: int) -> np.ndarray:
    return np.asarray(train_t, dtype=np.float64)[neighbours[:, :k]].mean(axis=1)


def split_inner(train_idx: Sequence[int], seed: int, fraction: float) -> Tuple[np.ndarray, np.ndarray]:
    """Seeded inner split of the TRAINING views (used to choose k). Disjoint, union = the training views."""
    idx = np.sort(np.asarray(train_idx, dtype=np.int64))
    if idx.size < 2:
        raise ValueError("split_inner needs at least two training views")
    rng = np.random.default_rng(int(seed))
    perm = rng.permutation(idx)
    n_val = min(max(1, int(round(idx.size * float(fraction)))), idx.size - 1)
    return np.sort(perm[n_val:]), np.sort(perm[:n_val])


def train_choose_k(feat: np.ndarray, t: np.ndarray, ratio: np.ndarray, train_idx: Sequence[int], seed: int,
                   cfg: Mapping[str, Any]) -> Tuple[int, Dict[int, float], int]:
    """k in 1..k_max chosen on the inner validation views, with the axis constant chosen on the inner training views.
    Only training views are read. Ties go to the smaller k."""
    inner_tr, inner_va = split_inner(train_idx, seed, cfg["inner_val_fraction"])
    axis_in = best_constant_cell(ratio, inner_tr)["axis"]
    k_max = int(cfg["k_max"])
    nb = knn_neighbours(feat[inner_tr], feat[inner_va], k_max)
    table: Dict[int, float] = {}
    for k in range(1, k_max + 1):
        offs = knn_offsets(t[inner_tr], nb, k)
        table[k] = predicted_mean_ratio(ratio, inner_va, np.full(len(inner_va), axis_in), offs)
    k_best = min(table, key=lambda kk: (table[kk], kk))
    return int(k_best), table, int(axis_in)


def gbdt_backend(requested: str) -> str:
    if requested == "auto":
        try:
            import sklearn.ensemble  # noqa: F401
            return "sklearn"
        except ImportError:
            return "numpy"
    if requested not in ("sklearn", "numpy"):
        raise ValueError(f"unknown gbdt backend {requested!r}")
    return requested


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
    if fit["backend"] == "sklearn":
        return np.asarray(fit["model"].predict(X), dtype=np.float64)
    serial = fit["serial"]
    out = np.full(X.shape[0], serial["base"], dtype=np.float64)
    for tree in serial["trees"]:
        out += serial["learning_rate"] * _tree_predict(tree, X)
    return out


def train_gbdt(X: Any, y: Any, seed: int, cfg: Mapping[str, Any]) -> Dict[str, Any]:
    g = cfg["gbdt"]
    backend = gbdt_backend(cfg["gbdt_backend"])
    hyper = {"n_iter": int(g["n_iter"]), "learning_rate": float(g["learning_rate"]),
             "max_depth": int(g["max_depth"]), "bins": int(g["bins"]), "min_leaf": int(g["min_leaf"])}
    if backend == "sklearn":
        from sklearn.ensemble import HistGradientBoostingRegressor
        model = HistGradientBoostingRegressor(
            max_iter=hyper["n_iter"], learning_rate=hyper["learning_rate"], max_depth=hyper["max_depth"],
            min_samples_leaf=hyper["min_leaf"], max_bins=hyper["bins"], early_stopping=False,
            random_state=int(seed))
        model.fit(np.asarray(X, dtype=np.float64), np.asarray(y, dtype=np.float64))
        return {"backend": backend, "hyper": hyper, "model": model, "serial": None}
    serial = train_gbdt_numpy(X, y, n_iter=hyper["n_iter"], learning_rate=hyper["learning_rate"],
                              max_depth=hyper["max_depth"], bins=hyper["bins"], min_leaf=hyper["min_leaf"])
    return {"backend": backend, "hyper": hyper, "model": None, "serial": serial}


def train_arms(feat: np.ndarray, t: np.ndarray, ratio: np.ndarray, train_idx: Sequence[int],
               query_idx: Sequence[int], seed: int, cfg: Mapping[str, Any]
               ) -> Tuple[Dict[str, Any], Dict[str, Dict[str, np.ndarray]]]:
    """The three new arms for one seed and one split. Everything is fitted on `train_idx` only; the predictions are for
    `query_idx` (the held-out test views). Returns (JSON-safe fitted parameters, predictions per arm)."""
    train_idx = np.asarray(train_idx, dtype=np.int64)
    query_idx = np.asarray(query_idx, dtype=np.int64)
    const = best_constant_cell(ratio, train_idx)
    k, table, axis_in = train_choose_k(feat, t, ratio, train_idx, seed, cfg)
    nb = knn_neighbours(feat[train_idx], feat[query_idx], k)
    knn_off = np.clip(knn_offsets(t[train_idx], nb, k), 0.0, 1.0)
    fit = train_gbdt(feat[train_idx], t[train_idx], seed, cfg)
    gb_off = np.clip(predict_gbdt(fit, feat[query_idx]), 0.0, 1.0)

    q = int(query_idx.size)
    axes = np.full(q, const["axis"], dtype=np.int64)
    preds = {
        "const_train": {"axis": axes, "offset": np.full(q, const["offset"], dtype=np.float64)},
        "knn_offset": {"axis": axes.copy(), "offset": knn_off},
        "gbdt_offset": {"axis": axes.copy(), "offset": gb_off},
    }
    params = {
        "seed": int(seed), "train_rows": int(train_idx.size), "query_rows": q,
        "const_train": {k2: const[k2] for k2 in ("cell", "axis", "j", "offset", "train_mean_ratio")},
        "knn_offset": {"axis": const["axis"], "k": int(k), "inner_axis": int(axis_in),
                       "inner_table": {str(kk): float(v) for kk, v in table.items()}},
        "gbdt_offset": {"backend": fit["backend"], "hyper": fit["hyper"], "serial": fit["serial"],
                        "axis": const["axis"]},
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
                  arms: Sequence[str] = NEW_ARMS) -> List[Dict[str, Any]]:
    """One row per new arm (the gate's units): whether the interleaved split passed on every seed, and the worst
    seed's cap_holdout pooled eta. Raises ValueError when a seed is missing for an arm."""
    want = {int(s) for s in seeds}
    rows = []
    for arm in arms:
        mine = [r for r in eval_rows if r.get("arm") == arm]
        inter = [r for r in mine if r.get("split") == "interleaved"]
        cap = [r for r in mine if r.get("split") == "cap_holdout"]
        if {int(r["seed"]) for r in inter} != want or {int(r["seed"]) for r in cap} != want \
                or len(inter) != len(want) or len(cap) != len(want):
            raise ValueError(f"{arm}: expected one interleaved and one cap_holdout nosp_eval row per seed")
        rows.append({
            "unit": arm,
            "interleaved_pass_all_seeds": 1 if all(bool(r["passed"]) for r in inter) else 0,
            "cap_holdout_eta_min_seed": float(min(float(r["eta_pooled"]) for r in cap)),
            "seeds_measured": len(want),
        })
    return rows


def unearned_note(rows: Sequence[Mapping[str, Any]]) -> str:
    """A PASS where const_train is at least as good (worst-seed cap eta) as the best non-parametric arm is unearned."""
    by = {r["unit"]: r for r in rows}
    const = float(by["const_train"]["cap_holdout_eta_min_seed"])
    best_np = max(float(by["knn_offset"]["cap_holdout_eta_min_seed"]),
                  float(by["gbdt_offset"]["cap_holdout_eta_min_seed"]))
    if const >= best_np:
        return (f"unearned: const_train's worst-seed cap_holdout eta {const:.4f} is at least the best "
                f"non-parametric arm's {best_np:.4f}")
    return ""


def summary_markdown(mode: str, result: Any, rows: Sequence[Mapping[str, Any]], note: str) -> str:
    lines = [f"# idea 129 -- hdc offset, non-parametric arms ({mode} run)", "",
             f"**Verdict: {result.verdict}** -- {result.detail}", "",
             f"Gate ({DECLARED}):", "", f"> {GATE}", "", GATE_NOTE, "",
             "| arm | interleaved passes on every seed | worst-seed cap_holdout pooled eta | seeds |",
             "|---|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {'yes' if r['interleaved_pass_all_seeds'] else 'no'} | "
                     f"{r['cap_holdout_eta_min_seed']:.4f} | {r['seeds_measured']} |")
    if note:
        lines += ["", note]
    return "\n".join(lines) + "\n"
