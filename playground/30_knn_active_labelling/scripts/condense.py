"""
Lossless condensing for playground idea 30 (knn-active-labelling, plan D2).

Works in outcome space on a training set T0 (the whole pool, or the --pool-ids subset,
plus each --ids subset). A pose is served by S when the kNN vote over S (the pose
itself included when it is in S) gets `serves` on the pose's own measured costs.
Servable poses are those served when S = T0. Hart CNN keeps a subset that serves every
servable pose, and reduced-NN drops kept poses while that stays true.

Speed: one N x N distance matrix and the per-pose kNN rows are built once per set and
updated incrementally (insert on add, recompute only affected rows on removal). The
repair step after the Hart passes adds poses in batches and rechecks only the poses
whose neighbourhood changed.

Ids: all algorithms use local rows of the (sub)pool. --ids files hold master ids and
are mapped to local rows; condense.csv and condense_summary.json hold counts only.
Exit 0 on success, 2 on a usage error or unreadable input, 1 if the invariant breaks.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from active_common import (
    load_pool,
    knn,
    pairwise_dist,
    read_ids,
    serve_fraction,
    serve_flags,
    split_random_order,
    topk_stable,
    vote,
    winners,
)


def served_by(x, costs, sah, S, k, queries) -> np.ndarray:
    """Bool per query: served by the kNN vote over the set S (ids into x).

    Independent of _Problem (plain knn), so it doubles as the invariant checker.
    """
    S = np.sort(np.asarray(S, dtype=np.int64))
    queries = np.asarray(queries, dtype=np.int64)
    if S.size == 0 or queries.size == 0:
        return np.zeros(queries.shape[0], dtype=bool)
    idx, _ = knn(x[queries], x[S], k)
    rows = winners(costs[S])[idx]
    ranks = np.arange(idx.shape[1])
    planes = np.array([vote(rows[q], ranks) for q in range(queries.shape[0])], dtype=np.int64)
    return serve_flags(costs[queries], sah[queries], planes)


def served_by_all(x, costs, sah, S, k, servable) -> bool:
    """True when every servable pose is served by the set S."""
    return bool(served_by(x, costs, sah, S, k, servable).all())


def servable_ids(x, costs, sah, k) -> np.ndarray:
    """Poses served when S = T0 (the whole training set)."""
    everyone = np.arange(np.asarray(x).shape[0], dtype=np.int64)
    return np.flatnonzero(served_by(x, costs, sah, everyone, k, everyone)).astype(np.int64)


class _Problem:
    """State shared by Hart and reduced-NN for one training set T0.

    Holds the winners of every pose, the full N x N distance matrix (float64), and the
    cached servable mask. Rows are the k nearest members of S per query, sorted by
    (distance, id); empty slots hold id n and distance inf.
    """

    def __init__(self, x, costs, sah, k):
        self.x = np.asarray(x, dtype=np.float64)
        self.costs = np.asarray(costs, dtype=np.float64)
        self.sah = np.asarray(sah, dtype=np.float64)
        self.k = int(k)
        self.n = self.x.shape[0]
        self.winners = winners(self.costs)
        self.D = pairwise_dist(self.x, self.x)
        self._servable = None

    def rows_for(self, queries, members):
        """(ids, d) shape (q, k): the k nearest members of each query. `members` ascending."""
        queries = np.asarray(queries, dtype=np.int64)
        members = np.asarray(members, dtype=np.int64)
        q = queries.shape[0]
        ids = np.full((q, self.k), self.n, dtype=np.int64)
        d = np.full((q, self.k), np.inf)
        if q == 0 or members.size == 0:
            return ids, d
        block = self.D[np.ix_(queries, members)]
        pos = topk_stable(block, self.k)
        kk = pos.shape[1]
        ids[:, :kk] = members[pos]
        d[:, :kk] = np.take_along_axis(block, pos, axis=1)
        return ids, d

    def serve(self, queries, ids) -> np.ndarray:
        """Bool per query: served by the vote over its neighbour row `ids` (sentinel = absent)."""
        queries = np.asarray(queries, dtype=np.int64)
        planes = np.where(ids < self.n, self.winners[np.minimum(ids, self.n - 1)], -1)
        ranks = np.arange(self.k)
        votes = np.array([vote(planes[r], ranks) for r in range(queries.shape[0])], dtype=np.int64)
        return serve_flags(self.costs[queries], self.sah[queries], votes)

    def servable_mask(self) -> np.ndarray:
        """Bool per pose: served when S = T0 (cached)."""
        if self._servable is None:
            everyone = np.arange(self.n, dtype=np.int64)
            ids, _ = self.rows_for(everyone, everyone)
            self._servable = self.serve(everyone, ids)
        return self._servable


def _insert(problem: _Problem, ids, d, p: int) -> np.ndarray:
    """Add pose p to the member set. Updates every query row whose top-k changes (in place).

    Returns the indices of the changed rows.
    """
    newd = problem.D[:, p]
    kd = d[:, -1]
    kid = ids[:, -1]
    changed = np.flatnonzero((newd < kd) | ((newd == kd) & (p < kid)))
    if changed.size == 0:
        return changed
    cat_ids = np.concatenate([ids[changed], np.full((changed.size, 1), p, dtype=np.int64)], axis=1)
    cat_d = np.concatenate([d[changed], newd[changed][:, None]], axis=1)
    o1 = np.argsort(cat_ids, axis=1, kind="stable")
    ids1 = np.take_along_axis(cat_ids, o1, axis=1)
    d1 = np.take_along_axis(cat_d, o1, axis=1)
    o2 = np.argsort(d1, axis=1, kind="stable")
    ids[changed] = np.take_along_axis(ids1, o2, axis=1)[:, : problem.k]
    d[changed] = np.take_along_axis(d1, o2, axis=1)[:, : problem.k]
    return changed


def hart_cnn(x, costs, sah, order, k, problem=None) -> np.ndarray:
    """Hart condensed nearest neighbour in outcome space.

    S starts as order[:1]. Passes run over `order`, adding each servable pose that
    S does not serve, and stop at the first pass that adds nothing.

    Addition to the textbook rule: a member of S can end up unserved, because a
    pose's own presence does not force its vote to its own winner. Such a pose
    cannot be re-added, so a repair runs after the passes. Each repair sweep, for every
    unserved member, adds the nearest outside pose (deduplicated); an unserved
    non-member is added directly. Every sweep adds at least one pose, and at S = T0
    all servable poses are served, so the repair terminates.
    """
    P = problem if problem is not None else _Problem(x, costs, sah, k)
    n = P.n
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    order = np.asarray(order, dtype=np.int64)
    servable = P.servable_mask()
    in_s = np.zeros(n, dtype=bool)
    in_s[int(order[0])] = True
    everyone = np.arange(n, dtype=np.int64)
    ids, d = P.rows_for(everyone, np.flatnonzero(in_s))
    while True:
        added = False
        for p in order.tolist():
            if not servable[p] or in_s[p]:
                continue
            if not P.serve(np.array([p]), ids[p:p + 1])[0]:
                _insert(P, ids, d, p)
                in_s[p] = True
                added = True
        if not added:
            break

    srv = np.flatnonzero(servable)
    served = np.zeros(n, dtype=bool)
    served[srv] = P.serve(srv, ids[srv])
    while True:
        bad = srv[~served[srv]]
        if bad.size == 0:
            break
        outside = np.flatnonzero(~in_s)
        targets = set()
        for q in bad.tolist():
            if not in_s[q]:
                targets.add(q)
            elif outside.size:
                gap = P.D[q, outside]
                targets.add(int(outside[int(np.argmin(gap))]))
        if not targets:
            raise RuntimeError("Hart repair found no pose to add")
        touched = []
        for t in sorted(targets):
            if in_s[t]:
                continue
            touched.append(_insert(P, ids, d, t))
            in_s[t] = True
        changed = np.unique(np.concatenate(touched + [np.zeros(0, dtype=np.int64)]))
        changed = changed[servable[changed]]
        served[changed] = P.serve(changed, ids[changed])
    return np.flatnonzero(in_s).astype(np.int64)


def reduced_nn(x, costs, sah, kept, servable, k, on_removal=None, order=None,
               problem=None) -> np.ndarray:
    """Reduced nearest neighbour: drop kept poses while every servable pose stays served.

    Kept ids are tried in `order` (the shuffle order restricted to the kept set); with
    order=None they are tried in the given `kept` order. A removal is accepted only if
    every servable pose is still served. Only the servable poses whose kNN-in-S contained
    the removed id (and the removed pose itself) are recomputed. `on_removal(S_now)` runs
    after each accepted removal. Returns the kept ids, sorted.
    """
    P = problem if problem is not None else _Problem(x, costs, sah, k)
    n = P.n
    in_s = np.zeros(n, dtype=bool)
    in_s[np.asarray(kept, dtype=np.int64)] = True
    is_serv = np.zeros(n, dtype=bool)
    is_serv[np.asarray(servable, dtype=np.int64)] = True
    serv_ids = np.flatnonzero(is_serv)
    if order is None:
        trial = np.asarray(kept, dtype=np.int64)
    else:
        order_arr = np.asarray(order, dtype=np.int64)
        trial = order_arr[in_s[order_arr]]

    everyone = np.arange(n, dtype=np.int64)
    ids, d = P.rows_for(everyone, np.flatnonzero(in_s))
    for r in trial.tolist():
        if not in_s[r]:
            continue
        aff = serv_ids[(ids[serv_ids] == r).any(axis=1)].tolist()
        if is_serv[r] and r not in aff:
            aff.append(r)
        in_s[r] = False
        aff_arr = np.asarray(aff, dtype=np.int64)
        new_ids, new_d = P.rows_for(aff_arr, np.flatnonzero(in_s))
        if bool(P.serve(aff_arr, new_ids).all()):
            ids[aff_arr] = new_ids
            d[aff_arr] = new_d
            if on_removal is not None:
                on_removal(np.flatnonzero(in_s))
        else:
            in_s[r] = True
    return np.flatnonzero(in_s).astype(np.int64)


def _stats(values) -> dict:
    arr = np.asarray(values, dtype=np.float64)
    if arr.size == 0 or np.all(np.isnan(arr)):
        return {"mean": None, "min": None, "max": None}
    return {"mean": float(np.nanmean(arr)), "min": float(np.nanmin(arr)), "max": float(np.nanmax(arr))}


def _jsonable(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def _parse_sets(tokens):
    out = []
    names = set(["full"])
    for tok in tokens or []:
        if "=" not in tok:
            raise ValueError(f"--ids expects NAME=IDS.txt, got {tok!r}")
        name, path = tok.split("=", 1)
        name = name.strip()
        if not name or name in names:
            raise ValueError(f"--ids set name {name!r} is empty or repeated")
        names.add(name)
        out.append((name, path))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="kNN active labelling: lossless condensing (Hart CNN + reduced NN).")
    ap.add_argument("--pool", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--shuffles", type=int, default=5)
    ap.add_argument("--ids", nargs="+", metavar="NAME=IDS.txt", default=None,
                    help="read_ids files of MASTER ids; each must lie in the pool")
    ap.add_argument("--pool-ids", default=None,
                    help="read_ids file of master ids: the pool becomes this subset of --pool")
    args = ap.parse_args(argv)

    try:
        if args.k < 1 or args.shuffles < 1:
            raise ValueError("--k and --shuffles must be >= 1")
        named = _parse_sets(args.ids)
    except ValueError as exc:
        print(f"condense.py: usage error: {exc}", file=sys.stderr)
        return 2

    try:
        pool = load_pool(args.pool)
        test = load_pool(args.test)
        if args.pool_ids:
            pool = pool.subset(read_ids(args.pool_ids))
        if pool.n_shells != pool.expected_shells:
            raise ValueError(f"pool has {pool.n_shells} shell group(s) but its provenance declares "
                             f"{pool.expected_shells}")
        set_defs = [("full", np.arange(len(pool), dtype=np.int64))]
        for name, path in named:
            rows = np.unique(pool.rows_of(read_ids(path)))
            if rows.size == 0:
                raise ValueError(f"{path}: no ids")
            set_defs.append((name, rows))
    except Exception as exc:  # unreadable, out-of-range or inconsistent input is exit 2
        print(f"condense.py: cannot read input: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_rows = []
    summary = {}
    try:
        for name, t0 in set_defs:
            x0 = pool.x[t0]
            c0 = pool.costs[t0]
            s0 = pool.sah[t0]
            n = t0.shape[0]
            problem = _Problem(x0, c0, s0, args.k)
            servable = np.flatnonzero(problem.servable_mask()).astype(np.int64)
            per_shuffle = []
            for r in range(args.shuffles):
                t_start = time.perf_counter()
                order = split_random_order(n, args.seed + r)
                kept_cnn = hart_cnn(x0, c0, s0, order, args.k, problem=problem)
                kept_rnn = reduced_nn(x0, c0, s0, kept_cnn, servable, args.k,
                                      order=order, problem=problem)
                wall = time.perf_counter() - t_start
                print(f"condense set={name} shuffle={r} n_train={n} servable={servable.shape[0]} "
                      f"kept_cnn={kept_cnn.shape[0]} kept_rnn={kept_rnn.shape[0]} wall={wall:.2f}s",
                      flush=True)
                if not served_by_all(x0, c0, s0, kept_rnn, args.k, servable):
                    raise RuntimeError(f"set {name} shuffle {r}: condensing invariant violated")
                lab = t0[kept_rnn]
                res = serve_fraction(test, pool.x[lab], winners(pool.costs[lab]), k=args.k)
                kept_frac = kept_rnn.shape[0] / n
                per_shuffle.append((kept_frac, res))
                csv_rows.append([name, r, n, servable.shape[0], kept_cnn.shape[0],
                                 kept_rnn.shape[0], kept_frac, res["all"], res["nonflat"]])
            fracs = [p[0] for p in per_shuffle]
            summary[name] = {
                "n_train": int(n),
                "n_servable": int(servable.shape[0]),
                "shuffles": int(args.shuffles),
                "kept_frac": _stats(fracs),
                "order_spread": float(max(fracs) - min(fracs)),
                "test_serve_all": _stats([p[1]["all"] for p in per_shuffle]),
                "test_serve_nonflat": _stats([p[1]["nonflat"] for p in per_shuffle]),
            }
    except RuntimeError as exc:
        print(f"condense.py: {exc}", file=sys.stderr)
        return 1

    with open(out_dir / "condense.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["set", "shuffle", "n_train", "n_servable", "n_kept_cnn", "n_kept_rnn",
                         "kept_frac", "test_serve_all", "test_serve_nonflat"])
        writer.writerows(csv_rows)
    with open(out_dir / "condense_summary.json", "w", encoding="utf-8") as fh:
        json.dump(_jsonable({"pool": args.pool, "pool_ids": args.pool_ids, "test": args.test,
                             "seed": args.seed, "k": args.k, "shuffles": args.shuffles,
                             "n_pool": len(pool), "sets": summary}),
                  fh, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
