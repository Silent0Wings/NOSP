"""
Label-budget acquisition for playground idea 30 (knn-active-labelling).

Arms: random, fibonacci-uniform, farthest-first, knn-vote, knn-outcome, full-pool.
Every acquisition function takes (pool_x, pool_shell, oracle, ...) and returns
ordered pool ids. Labels are revealed only through the LabelOracle, never by
reading Pool.costs. The CLI writes ids_<arm>_<B>.txt, learning_curve.csv and
acquire_summary.json. Exit 0 on success, 2 on a usage error or unreadable input.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

from active_common import (
    CANDIDATES,
    LabelOracle,
    load_pool,
    knn,
    opt_and_flat,
    retention_grid,
    serve_fraction,
    split_random_order,
    winners,
    read_ids,
    write_ids,
)

ALL_ARMS = ("random", "fibonacci-uniform", "farthest-first", "knn-vote", "knn-outcome", "full-pool")
# Greedy arms and the score each one uses.
ARM_SCORES = {"farthest-first": "dist", "knn-vote": "vote", "knn-outcome": "outcome"}


def _largest_remainder(total: int, sizes: np.ndarray) -> np.ndarray:
    """Split `total` across groups in proportion to `sizes` (largest remainder, ties to lower index)."""
    sizes = np.asarray(sizes, dtype=np.int64)
    whole = int(sizes.sum())
    if whole == 0:
        return np.zeros(sizes.shape[0], dtype=np.int64)
    exact = total * sizes / whole
    base = np.floor(exact).astype(np.int64)
    rest = total - int(base.sum())
    frac = exact - base
    bump = np.argsort(-frac, kind="stable")[:rest]
    base[bump] += 1
    return base


def _fibonacci_sphere(n: int) -> np.ndarray:
    """n points on the unit sphere (golden-angle spiral, phase 0)."""
    i = np.arange(n, dtype=np.float64)
    golden = math.pi * (3.0 - math.sqrt(5.0))
    z = 1.0 - (2.0 * i + 1.0) / n
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    phi = i * golden
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def fibonacci_select(pool_x, pool_shell, m) -> np.ndarray:
    """Deterministic Fibonacci-uniform subset of m poses.

    m is split across shells in proportion to shell size. Within each shell, an
    n-point Fibonacci sphere is generated and each target takes the nearest
    still-unselected pose of that shell by direction (first 3 feature dims).
    """
    x = np.asarray(pool_x, dtype=np.float64)
    shell = np.asarray(pool_shell, dtype=np.int64).reshape(-1)
    m = int(m)
    if m < 0 or m > x.shape[0]:
        raise ValueError(f"fibonacci_select: m={m} outside [0, {x.shape[0]}]")
    shells, sizes = np.unique(shell, return_counts=True)
    quotas = _largest_remainder(m, sizes)
    selected = []
    for shell_id, quota in zip(shells, quotas):
        if quota == 0:
            continue
        pts = np.flatnonzero(shell == shell_id)
        dirs = x[pts, :3]
        norms = np.linalg.norm(dirs, axis=1)
        dirs = dirs / np.where(norms > 0.0, norms, 1.0)[:, None]
        free = np.ones(pts.shape[0], dtype=bool)
        for target in _fibonacci_sphere(int(quota)):
            d2 = np.sum((dirs - target) ** 2, axis=1)
            d2 = np.where(free, d2, np.inf)
            j = int(np.argmin(d2))
            free[j] = False
            selected.append(int(pts[j]))
    return np.asarray(selected, dtype=np.int64)


def median_nn_distance(x) -> float:
    """Median distance from each pool pose to its nearest other pose."""
    x = np.asarray(x, dtype=np.float64)
    if x.shape[0] < 2:
        return 0.0
    _idx, dist = knn(x, x, 1, exclude_self=True)
    return float(np.median(dist[:, 0]))


def pick_batch(scores, candidates, x, want, min_sep) -> list:
    """Top-`want` candidates by score (ties to lower pool index), skipping any within min_sep
    of a pose already picked in this batch. If that leaves the batch short, fill from the
    skipped candidates in score order."""
    scores = np.asarray(scores, dtype=np.float64)
    candidates = np.asarray(candidates, dtype=np.int64)
    order = np.lexsort((candidates, -scores))
    picked: list = []
    skipped: list = []
    for pos in order:
        if len(picked) == want:
            break
        c = int(candidates[pos])
        if picked:
            gap = np.sqrt(np.sum((x[picked] - x[c]) ** 2, axis=1)).min()
            if gap < min_sep:
                skipped.append(c)
                continue
        picked.append(c)
    if len(picked) < want:
        picked.extend(skipped[: want - len(picked)])
    return picked


def _scores(x, labelled_ids, labelled_costs, labelled_sah, unlabelled_ids, k, score) -> np.ndarray:
    """Acquisition score of every unlabelled pose, from the labelled set only."""
    idx, dist = knn(x[unlabelled_ids], x[labelled_ids], k)
    if score == "dist":
        return dist[:, 0].copy()
    w_lab = winners(labelled_costs)
    w_nb = w_lab[idx]                                    # (U, kk) winner of each neighbour
    if score == "vote":
        valid = w_nb >= 0
        same = (w_nb[:, :, None] == w_nb[:, None, :]) & valid[:, :, None] & valid[:, None, :]
        top1 = same.sum(axis=2).max(axis=1)
        return 1.0 - top1 / float(k)
    # score == "outcome": 1 - min over i, j in kNN(q) of rho_i(winner_j), floor 1.0 at -inf.
    n_u, kk = idx.shape
    cost_nb = labelled_costs[idx]                        # (U, kk, 153)
    sah_nb = labelled_sah[idx]                           # (U, kk)
    c_opt, flat = opt_and_flat(cost_nb, sah_nb)          # (U, kk)
    valid_p = (w_nb >= 0) & (w_nb < CANDIDATES)
    safe = np.where(valid_p, w_nb, 0)
    held = np.take_along_axis(cost_nb, np.broadcast_to(safe[:, None, :], (n_u, kk, kk)), axis=2)
    held = np.where(valid_p[:, None, :], held, np.inf)   # (U, i, j): cost_i at winner_j
    ret = retention_grid(c_opt[:, :, None], flat[:, :, None], sah_nb[:, :, None],
                         held, valid_p[:, None, :])
    worst = ret.reshape(n_u, -1).min(axis=1)
    return _outcome_score(worst)


def _outcome_score(worst) -> np.ndarray:
    """a_outcome from the worst retention over i, j in kNN(q).

    Finite worst maps to clip(1 - worst, 0, 2). A -inf worst (a neighbour's winner
    rejected outright) maps to the ceiling 2.0, so the score is monotone in 1 - worst.
    """
    worst = np.asarray(worst, dtype=np.float64)
    neg_inf = np.isneginf(worst)
    finite = np.clip(1.0 - np.where(neg_inf, 0.0, worst), 0.0, 2.0)
    return np.where(neg_inf, 2.0, finite)


def acquire_random(pool_x, pool_shell, oracle: LabelOracle, seed, m) -> np.ndarray:
    """First m entries of the seeded random permutation. The seed set is not used."""
    order = split_random_order(np.asarray(pool_x).shape[0], seed)
    ids = order[: int(m)].astype(np.int64)
    for i in ids:
        oracle.reveal(int(i))
    return ids


def acquire_fibonacci_uniform(pool_x, pool_shell, oracle: LabelOracle, m) -> np.ndarray:
    """Fibonacci-uniform subset of size m (independent per budget)."""
    ids = fibonacci_select(pool_x, pool_shell, m)
    for i in ids:
        oracle.reveal(int(i))
    return ids


def acquire_full_pool(pool_x, pool_shell, oracle: LabelOracle) -> np.ndarray:
    """Every pose (upper reference)."""
    ids = np.arange(np.asarray(pool_x).shape[0], dtype=np.int64)
    for i in ids:
        oracle.reveal(int(i))
    return ids


def acquire_greedy(pool_x, pool_shell, oracle: LabelOracle, score, budgets, k=5,
                   seed_frac=0.02, batch_frac=0.01) -> dict:
    """Greedy kNN-guided acquisition with one snapshot per budget.

    Starts from the Fibonacci seed set, then adds rounds of s = max(1, round(batch_frac*N))
    picks. Each target budget is reached exactly (the last round is truncated), and a
    snapshot is taken there. Returns {budget_m: ids array of length budget_m}.
    """
    if score not in ("dist", "vote", "outcome"):
        raise ValueError(f"unknown score {score!r}")
    x = np.asarray(pool_x, dtype=np.float64)
    n = x.shape[0]
    budgets = sorted({int(b) for b in budgets})
    if not budgets or budgets[0] < 1 or budgets[-1] > n:
        raise ValueError(f"budgets must lie in [1, {n}]")
    m0 = max(k, int(round(seed_frac * n)))
    if budgets[0] < m0:
        raise ValueError(f"smallest budget {budgets[0]} is below the seed set size {m0}")
    round_size = max(1, int(round(batch_frac * n)))
    min_sep = median_nn_distance(x)

    labelled = np.zeros(n, dtype=bool)
    order: list = []
    rows: list = []
    sahs: list = []

    def reveal(i: int) -> None:
        costs_row, sah = oracle.reveal(int(i))
        order.append(int(i))
        rows.append(np.asarray(costs_row, dtype=np.float64))
        sahs.append(float(sah))
        labelled[int(i)] = True

    for i in fibonacci_select(x, pool_shell, m0):
        reveal(int(i))

    snapshots = {}
    for target in budgets:
        while len(order) < target:
            want = min(round_size, target - len(order))
            lab_ids = np.asarray(order, dtype=np.int64)
            lab_costs = np.vstack(rows)
            lab_sah = np.asarray(sahs, dtype=np.float64)
            unl = np.flatnonzero(~labelled)
            sc = _scores(x, lab_ids, lab_costs, lab_sah, unl, k, score)
            picks = pick_batch(sc, unl, x, want, min_sep)
            if len(picks) != want:
                raise RuntimeError(f"batch returned {len(picks)} of {want} picks")
            for i in picks:
                reveal(i)
        snapshots[target] = np.asarray(order[:target], dtype=np.int64)
    return snapshots


def _parse_budgets(text: str) -> list:
    out = []
    for tok in text.split(","):
        tok = tok.strip()
        if not tok:
            continue
        val = float(tok)
        if not 0.0 < val <= 100.0:
            raise ValueError(f"budget {tok} must lie in (0, 100]")
        out.append(val)
    if not out:
        raise ValueError("no budgets given")
    return sorted(set(out))


def _pct_label(pct: float) -> str:
    return str(int(pct)) if float(pct).is_integer() else str(pct)


def _run_arm(arm, pool, m_by_pct, args, n):
    """Return ({pct: local row ids}, reveal count).

    The reveal count is a {budget label: distinct reveals} map for random and
    fibonacci-uniform (one oracle per budget), else one int for the arm.
    """
    if arm == "full-pool":
        oracle = LabelOracle(pool, n)
        ids = acquire_full_pool(pool.x, pool.shell, oracle)
        return {100.0: ids}, len(oracle.revealed)
    if arm in ("random", "fibonacci-uniform"):
        out = {}
        reveals = {}
        for pct, m in m_by_pct.items():
            oracle = LabelOracle(pool, m)
            if arm == "random":
                out[pct] = acquire_random(pool.x, pool.shell, oracle, args.seed, m)
            else:
                out[pct] = acquire_fibonacci_uniform(pool.x, pool.shell, oracle, m)
            reveals[_pct_label(pct)] = len(oracle.revealed)
        return out, reveals
    oracle = LabelOracle(pool, max(m_by_pct.values()))
    snaps = acquire_greedy(pool.x, pool.shell, oracle, ARM_SCORES[arm],
                           list(m_by_pct.values()), k=args.k,
                           seed_frac=args.seed_frac, batch_frac=args.batch_frac)
    out = {pct: snaps[m] for pct, m in m_by_pct.items()}
    return out, len(oracle.revealed)


def _jsonable(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="kNN active labelling: acquisition arms and learning curves.")
    ap.add_argument("--pool", required=True, help="pool .nospds")
    ap.add_argument("--test", required=True, help="held-out test .nospds")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--budgets", default="5,10,20,30,50", help="budget percentages of |pool|")
    ap.add_argument("--arms", default=",".join(ALL_ARMS))
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed-frac", type=float, default=0.02)
    ap.add_argument("--batch-frac", type=float, default=0.01)
    ap.add_argument("--pool-ids", default=None,
                    help="read_ids file of master ids: the pool becomes this subset of --pool")
    args = ap.parse_args(argv)

    try:
        arms = [a.strip() for a in args.arms.split(",") if a.strip()]
        bad = [a for a in arms if a not in ALL_ARMS]
        if bad or not arms:
            raise ValueError(f"unknown arm(s) {bad or arms}; choose from {', '.join(ALL_ARMS)}")
        budgets_pct = _parse_budgets(args.budgets)
        if args.k < 1:
            raise ValueError("--k must be >= 1")
        if not 0.0 < args.seed_frac <= 1.0 or not 0.0 < args.batch_frac <= 1.0:
            raise ValueError("--seed-frac and --batch-frac must lie in (0, 1]")
    except ValueError as exc:
        print(f"acquire.py: usage error: {exc}", file=sys.stderr)
        return 2

    try:
        pool = load_pool(args.pool)
        test = load_pool(args.test)
        if args.pool_ids:
            pool = pool.subset(read_ids(args.pool_ids))
    except Exception as exc:  # any unreadable, out-of-range or duplicate input is exit 2
        print(f"acquire.py: cannot read input: {exc}", file=sys.stderr)
        return 2
    if pool.n_shells != pool.expected_shells:
        print(f"acquire.py: pool has {pool.n_shells} shell group(s) but its provenance declares "
              f"{pool.expected_shells}", file=sys.stderr)
        return 2

    n = len(pool)
    m_by_pct = {pct: max(1, int(round(pct / 100.0 * n))) for pct in budgets_pct}
    m0 = max(args.k, int(round(args.seed_frac * n)))
    greedy_arms = [a for a in arms if a in ARM_SCORES]
    if greedy_arms and min(m_by_pct.values()) < m0:
        print(f"acquire.py: usage error: smallest budget {min(m_by_pct.values())} is below the "
              f"seed set size {m0}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    curve = []
    reveals_by_arm = {}
    for arm in arms:
        try:
            ids_by_pct, reveals = _run_arm(arm, pool, m_by_pct, args, n)
        except ValueError as exc:
            print(f"acquire.py: usage error: {exc}", file=sys.stderr)
            return 2
        reveals_by_arm[arm] = reveals
        for pct in sorted(ids_by_pct):
            ids = ids_by_pct[pct]
            m = int(ids.shape[0])
            if arm != "full-pool":
                header = (f"arm={arm}\nbudget_pct={_pct_label(pct)}\nm={m}\nseed={args.seed}\n"
                          f"pool={args.pool}\npool_ids={args.pool_ids or 'all'}\nk={args.k}\n"
                          f"ids are MASTER pool ids (viewpointId of {args.pool})")
                # Algorithms work on local rows; the written ids are master ids (pool.ids).
                write_ids(out_dir / f"ids_{arm}_{_pct_label(pct)}.txt", pool.ids[ids], header)
            # Labelled winners come from oracle-revealed costs only.
            oracle = LabelOracle(pool, m)
            rows = [oracle.reveal(int(i))[0] for i in ids]
            lab_costs = np.vstack(rows)
            res = serve_fraction(test, pool.x[ids], winners(lab_costs), k=args.k)
            curve.append({"arm": arm, "budget_pct": pct, "labels": m,
                          "serve_all": res["all"], "serve_nonflat": res["nonflat"],
                          "n_test": res["n"], "n_test_nonflat": res["n_nonflat"]})

    with open(out_dir / "learning_curve.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["arm", "budget_pct", "labels", "serve_all", "serve_nonflat",
                         "n_test", "n_test_nonflat"])
        for row in curve:
            writer.writerow([row["arm"], _pct_label(row["budget_pct"]), row["labels"],
                             row["serve_all"], row["serve_nonflat"],
                             row["n_test"], row["n_test_nonflat"]])

    summary = {
        "pool": args.pool,
        "test": args.test,
        "seed": args.seed,
        "k": args.k,
        "pool_ids": args.pool_ids,
        "n_pool": n,
        "budgets": budgets_pct,
        "curve": curve,
        "oracle_reveals": reveals_by_arm,
    }
    with open(out_dir / "acquire_summary.json", "w", encoding="utf-8") as fh:
        json.dump(_jsonable(summary), fh, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
