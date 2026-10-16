"""
Idea 28 -- offline window sweep (plan_knn_warm_start_split_search.md, Stage 2 Item 2: flow steps
02_offline_window and the training-fold input of 03_freeze_w).

Everything here is computed from the MEASURED cost vectors of the datasets (rule 9: no formula
labels, no simulated costs). No C++ tool is run; this is the offline reproduction of what the
masked evaluator would keep.

  offline_window.py --dataset SEED=PATH [--dataset ...] [--holdout-every 10] [--k-values 1,3,5]
                    [--windows 1,2,3,5,8,10] [--freeze-k 3] [--eps-flat 0.005] [--retention 0.97]
                    --out-sweep CSV --out-loo CSV

Per dataset (one datagen seed):
  test  = records with id % holdout_every == 0 (held out of the index, as nosp_knn_warm_start does)
  pool  = every other record (the labelled index)
  sweep (test queries): the window arm for every (k, W); the baselines at the same mean budget
        m = round(mean evaluated of that window row): global-top-m (the m most frequent pool
        winners) and uniform stride (every ceil(153/m)-th candidate); plus the 5-NN direct lookup
        and the constant-majority plane (both 0 evaluations; reference rows).
  loo   (pool, leave-one-out): the window arm at freeze_k for every W. 03_freeze_w reads this.

Pose feature: MakePoseKey of src/neural/PoseKnnIndex.cpp, float32, same operation order
(unit direction from the AABB centre, log(r / R) with R the half AABB diagonal, KeyFrame of
src/tools/KnnConfidenceMain.cpp). Ties: kNN by lower pool position (= lower id); winner = lowest
index among equal minima (the evaluator's tie rule).
Window: winner +- W offsets on the same axis (index = axis * 51 + offset), clipped to [0, 50].
Verdict: ComputeRetentionVerdict of src/spatial/PlaneRetentionProbe.cpp (flat rule eps_flat,
threshold in float32 as the C++ float parameter). A flat pose passes when cost <= cOpt (1 + eps).

Report: all-view AND non-flat numbers (plan D4). The gate uses non-flat only. Pure numpy.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
TRAINING = REPO / "tools" / "training"
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

import nosp_schema  # noqa: E402  (tools/training)

N_CAND = 153
AXIS_STEPS = 51
MIN_RADIUS = np.float32(1e-12)  # kMinRadius of src/neural/PoseKnnIndex.cpp

SWEEP_FIELDS = ["seed", "arm", "k", "half_width", "budget_m", "n_test", "n_nonflat", "flat_frac",
                "mean_evaluated", "mean_evaluated_frac", "pass_all_frac", "pass_nonflat_frac",
                "mean_rho_nonflat"]


# -- pose features (MakePoseKey) ---------------------------------------------------------------

def pose_features(records, prov) -> np.ndarray:
    f32 = np.float32
    pos = np.stack([records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"]],
                   axis=1).astype(f32)
    bmin = np.array([prov["aabb_min_x"], prov["aabb_min_y"], prov["aabb_min_z"]], dtype=f32)
    bmax = np.array([prov["aabb_max_x"], prov["aabb_max_y"], prov["aabb_max_z"]], dtype=f32)
    center = (f32(0.5) * (bmin + bmax)).astype(f32)
    ext = (bmax - bmin).astype(f32)
    radius = f32(0.5) * np.sqrt(ext[0] * ext[0] + ext[1] * ext[1] + ext[2] * ext[2]).astype(f32)
    scale = radius if radius > 0 else f32(1.0)

    d = (pos - center).astype(f32)
    r = np.sqrt(d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1] + d[:, 2] * d[:, 2]).astype(f32)
    ok = np.isfinite(r) & (r > 0)
    r_safe = np.where(ok, r, f32(1.0))
    unit = (d / r_safe[:, None]).astype(f32)
    unit[~ok] = np.array([0.0, 0.0, 1.0], dtype=f32)
    r_clamped = np.where(np.isfinite(r), np.maximum(r, MIN_RADIUS), MIN_RADIUS).astype(f32)
    log_r = np.log(r_clamped / scale).astype(f32)
    return np.column_stack([unit, log_r]).astype(f32)


def load_unit(path: Path):
    header, records = nosp_schema.load_nosp_dataset(path)
    prov = nosp_schema.load_provenance(path, header)
    feat = pose_features(records, prov)
    costs = np.asarray(records["costVector"], dtype=np.float64)
    sah = np.asarray(records["sahCost"], dtype=np.float64)
    if costs.shape[1] != N_CAND:
        raise ValueError(f"{path}: costVector has {costs.shape[1]} entries, expected {N_CAND}")
    return feat, costs, sah


# -- kNN, winners, windows, verdict ------------------------------------------------------------

def nearest(query: np.ndarray, pool: np.ndarray, k: int, exclude_self: bool = False,
            chunk: int = 512) -> np.ndarray:
    """(m, k) pool positions, nearest first. Squared distance in float32 (the C++ order);
    ties by lower pool position. exclude_self: query i is pool i (leave-one-out)."""
    m = query.shape[0]
    out = np.empty((m, k), dtype=np.int64)
    for s in range(0, m, chunk):
        q = query[s:s + chunk]
        diff = q[:, None, :] - pool[None, :, :]
        d2 = (diff[..., 0] * diff[..., 0] + diff[..., 1] * diff[..., 1]
              + diff[..., 2] * diff[..., 2] + diff[..., 3] * diff[..., 3])
        if exclude_self:
            rows = np.arange(q.shape[0])
            d2[rows, s + rows] = np.inf
        out[s:s + chunk] = np.argsort(d2, axis=1, kind="stable")[:, :k]
    return out


def min_finite(costs: np.ndarray) -> np.ndarray:
    """cOptRaw per pose: the minimum finite cost (+inf when none)."""
    return np.where(np.isfinite(costs), costs, np.inf).min(axis=1)


def winners_of(costs: np.ndarray) -> np.ndarray:
    """Argmin over finite entries, lowest index on ties; -1 when no entry is finite."""
    fin = np.isfinite(costs)
    masked = np.where(fin, costs, np.inf)
    w = np.argmin(masked, axis=1).astype(np.int64)
    w[~fin.any(axis=1)] = -1
    return w


def window_masks(nb_winners: np.ndarray, half_width: int) -> np.ndarray:
    """(m, 153) bool: union over the neighbour winners of their +-W same-axis offsets."""
    m = nb_winners.shape[0]
    masks = np.zeros((m, N_CAND), dtype=bool)
    for i in range(m):
        for b in nb_winners[i]:
            if b < 0:
                continue
            axis, off = divmod(int(b), AXIS_STEPS)
            lo = max(0, off - half_width)
            hi = min(AXIS_STEPS - 1, off + half_width)
            masks[i, axis * AXIS_STEPS + lo:axis * AXIS_STEPS + hi + 1] = True
    return masks


def majority_labels(nb_winners: np.ndarray) -> np.ndarray:
    """Most frequent neighbour winner per row (ties: lowest index); -1 when none is valid."""
    out = np.full(nb_winners.shape[0], -1, dtype=np.int64)
    for i in range(nb_winners.shape[0]):
        vals = nb_winners[i][nb_winners[i] >= 0]
        if vals.size:
            out[i] = int(np.argmax(np.bincount(vals, minlength=N_CAND)))
    return out


def evaluate_masks(masks: np.ndarray, costs: np.ndarray):
    """Masked argmin, as the masked evaluator: (winner, cost of winner, evaluated count)."""
    masked = np.where(masks & np.isfinite(costs), costs, np.inf)
    c_held = masked.min(axis=1)
    w = np.argmin(masked, axis=1).astype(np.int64)
    w[~np.isfinite(c_held)] = -1
    return w, c_held, masks.sum(axis=1)


def verdict(c_held: np.ndarray, c_opt_raw: np.ndarray, sah: np.ndarray, eps: float, thr: float):
    """ComputeRetentionVerdict, vectorised. Returns (flat, rho float32 (NaN on flat), pass)."""
    eps64 = float(np.float32(eps))
    thr32 = np.float32(thr)
    no_opt = ~np.isfinite(c_opt_raw)
    c_opt = np.where(no_opt, sah, c_opt_raw)
    head = sah - c_opt
    sah_pos = sah > 0
    safe_sah = np.where(sah_pos, sah, 1.0)
    ratio = head / safe_sah
    flat = no_opt | ~sah_pos | (ratio < eps64)
    safe_head = np.where(flat, 1.0, head)
    rho = ((sah - c_held) / safe_head).astype(np.float32)
    rho = np.where(flat, np.float32(np.nan), rho)
    pass_nonflat = rho >= thr32
    pass_flat = c_held <= c_opt * (1.0 + eps64)
    passed = np.where(flat, pass_flat, pass_nonflat)
    return flat, rho, passed


def _budget(mean_evaluated: float) -> int:
    return max(1, int(math.floor(mean_evaluated + 0.5)))


def summarize(seed, arm, k, half_width, budget, evaluated, flat, rho, passed) -> dict:
    nonflat = ~flat
    n_nf = int(nonflat.sum())
    # As nosp_knn_warm_start: rho = -inf (no finite masked candidate) counts as 0; NaN (flat) is skipped.
    rho_f = np.where(np.isneginf(rho), np.float32(0.0), rho)
    return {
        "seed": seed, "arm": arm, "k": k, "half_width": half_width, "budget_m": budget,
        "n_test": int(evaluated.size), "n_nonflat": n_nf,
        "flat_frac": float(flat.mean()) if evaluated.size else float("nan"),
        "mean_evaluated": float(evaluated.mean()) if evaluated.size else float("nan"),
        "mean_evaluated_frac": float(evaluated.mean()) / N_CAND if evaluated.size else float("nan"),
        "pass_all_frac": float(passed.mean()) if evaluated.size else float("nan"),
        "pass_nonflat_frac": float(passed[nonflat].mean()) if n_nf else float("nan"),
        "mean_rho_nonflat": float(np.nanmean(rho_f[nonflat])) if n_nf and np.any(np.isfinite(rho_f[nonflat])) else float("nan"),
    }


# -- main --------------------------------------------------------------------------------------

def _print_table(title: str, header, rows) -> None:
    print(f"\n## {title}\n")
    print("| " + " | ".join(header) + " |")
    print("|" + "|".join("---" for _ in header) + "|")
    for r in rows:
        print("| " + " | ".join(str(c) for c in r) + " |")


def _fmt(x: float, digits: int = 4) -> str:
    return "nan" if x is None or not math.isfinite(x) else f"{x:.{digits}f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", action="append", required=True, help="SEED=PATH.nospds (repeatable)")
    ap.add_argument("--holdout-every", type=int, default=10)
    ap.add_argument("--k-values", default="1,3,5")
    ap.add_argument("--windows", default="1,2,3,5,8,10")
    ap.add_argument("--freeze-k", type=int, default=3)
    ap.add_argument("--eps-flat", type=float, default=0.005)
    ap.add_argument("--retention", type=float, default=0.97)
    ap.add_argument("--out-sweep", required=True, type=Path)
    ap.add_argument("--out-loo", required=True, type=Path)
    a = ap.parse_args(argv)

    ks = [int(x) for x in a.k_values.split(",")]
    windows = [int(x) for x in a.windows.split(",")]
    kmax = max(max(ks), 5, a.freeze_k)
    datasets = []
    for item in a.dataset:
        seed, _, path = item.partition("=")
        if not path:
            ap.error(f"--dataset expects SEED=PATH, got {item!r}")
        datasets.append((int(seed), Path(path)))

    sweep_rows, loo_rows = [], []
    print("# idea 28 offline window sweep (measured cost vectors, no C++ run)")
    print(f"holdout_every={a.holdout_every} (test = id % N == 0), k in {ks}, W in {windows}, "
          f"freeze_k={a.freeze_k}, eps_flat={a.eps_flat}, retention={a.retention}")

    for seed, path in datasets:
        feat, costs, sah = load_unit(path)
        n = feat.shape[0]
        ids = np.arange(n)
        te = np.flatnonzero(ids % a.holdout_every == 0)
        tr = np.flatnonzero(ids % a.holdout_every != 0)
        tr_feat, tr_costs, tr_sah = feat[tr], costs[tr], sah[tr]
        tr_w = winners_of(tr_costs)
        tr_copt = min_finite(tr_costs)
        te_costs, te_sah = costs[te], sah[te]
        te_copt = min_finite(te_costs)

        freq = np.bincount(tr_w[tr_w >= 0], minlength=N_CAND)
        top_order = np.lexsort((np.arange(N_CAND), -freq))  # most frequent first, lower index on ties
        # Winners only, as RankGlobalTopWinners in C++: a budget above the distinct-winner
        # count evaluates fewer than m candidates on both sides (evaluated is reported).
        top_order = top_order[freq[top_order] > 0]
        nb_w = tr_w[nearest(feat[te], tr_feat, kmax)]

        full_flat, _, _ = verdict(te_copt, te_copt, te_sah, a.eps_flat, a.retention)
        headroom_pct = np.where(te_sah > 0, (te_sah - te_copt) / np.where(te_sah > 0, te_sah, 1.0) * 100.0,
                                np.nan)
        print(f"\n### seed {seed}: {path.name}")
        print(f"n={n} pool={tr.size} test={te.size}; distinct pool winners={int(np.count_nonzero(freq))}; "
              f"top winner share={freq.max() / max(1, freq.sum()) * 100:.1f} %; "
              f"test flat (all-view, full sweep)={full_flat.mean() * 100:.1f} %; "
              f"median test headroom={np.nanmedian(headroom_pct):.2f} %")

        for k in ks:
            for w_half in windows:
                masks = window_masks(nb_w[:, :k], w_half)
                w_arm, c_held, ev = evaluate_masks(masks, te_costs)
                flat, rho, passed = verdict(c_held, te_copt, te_sah, a.eps_flat, a.retention)
                row = summarize(seed, "window", k, w_half, None, ev, flat, rho, passed)
                row["budget_m"] = _budget(row["mean_evaluated"])
                sweep_rows.append(row)
                m = row["budget_m"]

                top_mask = np.zeros(N_CAND, dtype=bool)
                top_mask[top_order[:m]] = True
                _, c_g, ev_g = evaluate_masks(np.broadcast_to(top_mask, masks.shape), te_costs)
                fl_g, rho_g, ps_g = verdict(c_g, te_copt, te_sah, a.eps_flat, a.retention)
                sweep_rows.append(summarize(seed, "global_top_m", k, w_half, m, ev_g, fl_g, rho_g, ps_g))

                step = -(-N_CAND // m)  # ceil(153 / m)
                stride_mask = np.zeros(N_CAND, dtype=bool)
                stride_mask[0::step] = True
                _, c_s, ev_s = evaluate_masks(np.broadcast_to(stride_mask, masks.shape), te_costs)
                fl_s, rho_s, ps_s = verdict(c_s, te_copt, te_sah, a.eps_flat, a.retention)
                sweep_rows.append(summarize(seed, "stride", k, w_half, m, ev_s, fl_s, rho_s, ps_s))

        # Label-only references: no candidate is evaluated (0 evaluations).
        zero = np.zeros(te.size, dtype=np.int64)
        for arm, labels, k_ref in (("knn5_direct", majority_labels(nb_w[:, :5]), 5),
                                   ("constant_majority", np.full(te.size, top_order[0] if top_order.size else -1), None)):
            c_held = np.where(labels >= 0, te_costs[np.arange(te.size), np.maximum(labels, 0)], np.inf)
            flat, rho, passed = verdict(c_held, te_copt, te_sah, a.eps_flat, a.retention)
            sweep_rows.append(summarize(seed, arm, k_ref, None, 0, zero, flat, rho, passed))

        # Training-fold leave-one-out at the freeze k (03_freeze_w input).
        nb_loo_w = tr_w[nearest(tr_feat, tr_feat, a.freeze_k, exclude_self=True)]
        for w_half in windows:
            masks = window_masks(nb_loo_w, w_half)
            _, c_held, ev = evaluate_masks(masks, tr_costs)
            flat, rho, passed = verdict(c_held, tr_copt, tr_sah, a.eps_flat, a.retention)
            row = summarize(seed, "window_loo", a.freeze_k, w_half, None, ev, flat, rho, passed)
            row["budget_m"] = _budget(row["mean_evaluated"])
            loo_rows.append(row)

    for path_out, rows in ((a.out_sweep, sweep_rows), (a.out_loo, loo_rows)):
        path_out.parent.mkdir(parents=True, exist_ok=True)
        with path_out.open("w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=SWEEP_FIELDS)
            wr.writeheader()
            for r in rows:
                wr.writerow(r)

    # Cross-seed tables (stdout is the stage report).
    def agg(arm, k, w_half):
        sel = [r for r in sweep_rows if r["arm"] == arm and r["k"] == k and r["half_width"] == w_half]
        if not sel:
            return None
        return {"ev": np.mean([r["mean_evaluated_frac"] for r in sel]),
                "nf_mean": np.mean([r["pass_nonflat_frac"] for r in sel]),
                "nf_min": np.min([r["pass_nonflat_frac"] for r in sel]),
                "all": np.mean([r["pass_all_frac"] for r in sel])}

    table = []
    for k in ks:
        for w_half in windows:
            wv, gv, sv = agg("window", k, w_half), agg("global_top_m", k, w_half), agg("stride", k, w_half)
            table.append([k, w_half, _fmt(wv["ev"] * 100, 1), _fmt(wv["nf_mean"] * 100, 1),
                          _fmt(wv["nf_min"] * 100, 1), _fmt(wv["all"] * 100, 1),
                          _fmt(gv["nf_mean"] * 100, 1), _fmt(sv["nf_mean"] * 100, 1)])
    _print_table("Window sweep (test queries, mean over seeds; percentages)",
                 ["k", "W", "evaluated %", "rho>=0.97 non-flat %", "non-flat % (worst seed)",
                  "rho>=0.97 all-view %", "global-top-m non-flat %", "stride non-flat %"], table)

    ref = []
    for arm in ("knn5_direct", "constant_majority"):
        sel = [r for r in sweep_rows if r["arm"] == arm]
        ref.append([arm, _fmt(np.mean([r["pass_nonflat_frac"] for r in sel]) * 100, 1),
                    _fmt(np.mean([r["pass_all_frac"] for r in sel]) * 100, 1)])
    _print_table("Label-only references (0 evaluations)", ["arm", "rho>=0.97 non-flat %", "rho>=0.97 all-view %"], ref)

    loo = [[r["seed"], r["half_width"], r["n_test"],
            _fmt(r["pass_nonflat_frac"] * 100, 1), _fmt(r["pass_all_frac"] * 100, 1),
            _fmt(r["mean_evaluated_frac"] * 100, 1)] for r in loo_rows]
    _print_table(f"Training-fold leave-one-out, k={a.freeze_k} (freeze input)",
                 ["seed", "W", "train poses", "non-flat rho>=0.97 %", "all-view rho>=0.97 %", "evaluated %"], loo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
