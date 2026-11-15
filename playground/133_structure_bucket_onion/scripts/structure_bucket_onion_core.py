"""
Idea 133: a bucket of spatial partitioning families on one mesh, chosen per camera view by k-means on
(view direction, log distance), with an onion envelope that decides when to switch structure.

Plan: .ignore/implementation/plan_structure_bucket_onion.md (sections 2 and 3). The gate is PROPOSED [ambigious]
[need revision]; the owner confirms it before any run.

Pure functions only (arrays in, numbers out), plus one pose-list reader. Costs are counted traversal costs (idea 72's
tool), never timed. Random draws live only in functions named split_* or train_* (PLAYGROUND_RULES.md rule 9).

Vocabulary:
    key         (N, 4) per view: the unit direction from the target to the eye (3 numbers), then the log distance.
    dir key     (N, 3): the unit direction only (the direction-only table arm, idea 65's keying).
    bucket      one k-means cluster of training views: a centre, and the family with the lowest pooled cost there.
    envelope    per bucket, 16 sectors of the (direction distance, log distance) half-plane: the radius inside which
                the bucket's family still counts as valid on the training path frames (idea 131's rule, in key space).
    onion       the frame keeps its current bucket while it lies inside that bucket's envelope; otherwise it looks
                up the nearest centre (a swap happens only when the family changes).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import numpy as np

CHUNK = 256      # rows per block in the distance matrices: bounds memory, not the result
BINS = 16        # envelope sectors: the 16-bin profile of idea 131's rule


# -- pose list and keys -----------------------------------------------------------------

def read_pose_rows(path: Path) -> Dict[str, np.ndarray]:
    """index, eye, target and radius of a poses.csv (comment lines skipped). The index must count 0..N-1."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise ValueError(f"{path} has no pose rows")
    index = np.array([int(r["index"]) for r in rows], dtype=np.int64)
    if not np.array_equal(index, np.arange(len(index), dtype=np.int64)):
        raise ValueError(f"{path}: the index column is not 0..N-1 in order")
    eye = np.array([[float(r[k]) for k in ("px", "py", "pz")] for r in rows], dtype=np.float64)
    target = np.array([[float(r[k]) for k in ("tx", "ty", "tz")] for r in rows], dtype=np.float64)
    radius = np.array([float(r["radius"]) for r in rows], dtype=np.float64)
    return {"index": index, "eye": eye, "target": target, "radius": radius}


def pose_keys(poses: Dict[str, np.ndarray], directions_per_shell: int) -> Dict[str, np.ndarray]:
    """Keys of every view. View i is shell i // directions_per_shell, direction i % directions_per_shell (the
    layout of idea 85's pose lists, checked by the flow). The radius column must match the eye-target distance."""
    offset = poses["eye"] - poses["target"]
    r = np.linalg.norm(offset, axis=1)
    if not np.all(r > 0.0):
        raise ValueError("a view sits on its target: its distance is not positive")
    if not np.allclose(r, poses["radius"], rtol=1e-3, atol=1e-6):
        raise ValueError("the radius column does not match the eye-target distance")
    n = len(r)
    if n % int(directions_per_shell):
        raise ValueError(f"{n} views do not split into shells of {directions_per_shell} directions")
    d = offset / r[:, None]
    keys = np.concatenate([d, np.log(r)[:, None]], axis=1)
    view = np.arange(n, dtype=np.int64)
    return {"keys": keys, "dir_keys": d, "dirs": view % int(directions_per_shell),
            "shells": view // int(directions_per_shell), "radius": r}


# -- costs and pooled ratios -------------------------------------------------------------

def clean_costs(costs: np.ndarray) -> np.ndarray:
    """(N, F) float64, every entry finite and positive. A missing entry is not filled in: it is an INCOMPLETE upstream."""
    c = np.array(costs, dtype=np.float64, copy=True)
    if c.ndim != 2 or c.shape[1] < 1:
        raise ValueError(f"costs must be (N, F), got {c.shape}")
    if not (np.isfinite(c).all() and np.all(c > 0.0)):
        raise ValueError("costs must be finite and positive on every view")
    return c


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline). NaN unless every value is finite and the baseline total is positive."""
    cost = np.asarray(cost, dtype=np.float64)
    baseline = np.asarray(baseline, dtype=np.float64)
    total = float(baseline.sum())
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all() and total > 0.0):
        return float("nan")
    return float(cost.sum() / total)


def best_family(costs: np.ndarray, rows: np.ndarray) -> int:
    """The family with the lowest pooled cost over `rows`; a tie keeps the lower index."""
    rows = np.asarray(rows, dtype=np.int64)
    return int(np.argmin(np.asarray(costs, dtype=np.float64)[rows].sum(axis=0)))


def inner_split(train: np.ndarray, dirs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, validation rows) of the training rows, for choosing k: every 4th training direction (in sorted
    order, from the 4th) is validation. Deterministic; the held-out rows never enter it."""
    train = np.asarray(train, dtype=np.int64)
    dirs = np.asarray(dirs)
    labels = np.unique(dirs[train])
    val_dirs = labels[3::4]
    in_val = np.isin(dirs[train], val_dirs)
    fit, val = train[~in_val], train[in_val]
    if len(fit) == 0 or len(val) == 0:
        raise ValueError("the inner split leaves no fit or no validation views")
    return fit, val


# -- nearest centre, k-means, buckets -----------------------------------------------------

def assign(x: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """(N,) index of the nearest centre of each row."""
    x = np.asarray(x, dtype=np.float64)
    centres = np.asarray(centres, dtype=np.float64)
    out = np.zeros(len(x), dtype=np.int64)
    for start in range(0, len(x), CHUNK):
        block = x[start:start + CHUNK]
        d2 = ((block[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        out[start:start + CHUNK] = d2.argmin(axis=1)
    return out


def kmeans(x: np.ndarray, centres0: np.ndarray, iters: int) -> Tuple[np.ndarray, np.ndarray]:
    """Lloyd's algorithm from the given starting centres for `iters` rounds. An empty cluster keeps its centre.
    Returns (centres, nearest final centre of each row)."""
    x = np.asarray(x, dtype=np.float64)
    centres = np.array(centres0, dtype=np.float64, copy=True)
    for _ in range(int(iters)):
        labels = assign(x, centres)
        for j in range(len(centres)):
            member = labels == j
            if member.any():
                centres[j] = x[member].mean(axis=0)
    return centres, assign(x, centres)


def bucket_families(costs: np.ndarray, labels: np.ndarray, k: int, fallback: int) -> np.ndarray:
    """(k,) each bucket's family: the lowest pooled cost over its members (a tie keeps the lower index). A bucket
    with no member takes the fallback family (the best single over the training views)."""
    costs = np.asarray(costs, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    fams = np.full(int(k), int(fallback), dtype=np.int64)
    for j in range(int(k)):
        member = labels == j
        if member.any():
            fams[j] = int(np.argmin(costs[member].sum(axis=0)))
    return fams


def lookup(keys: np.ndarray, centres: np.ndarray, families: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(family of each row, bucket of each row): view -> nearest centre -> bucket -> family."""
    b = assign(keys, centres)
    return np.asarray(families, dtype=np.int64)[b], b


def train_view_buckets(keys: np.ndarray, costs: np.ndarray, rows: np.ndarray, k: int, seed: int,
                       iters: int) -> Dict[str, Any]:
    """k-means over the training rows' keys, then each bucket's family from the training costs only."""
    rows = np.asarray(rows, dtype=np.int64)
    x = np.asarray(keys, dtype=np.float64)[rows]
    fallback = best_family(costs, rows)
    centres0 = split_kmeans_centres(x, k, seed)
    centres, labels = kmeans(x, centres0, iters)
    fams = bucket_families(np.asarray(costs, dtype=np.float64)[rows], labels, k, fallback)
    return {"k": int(k), "centres": centres, "families": fams, "fallback": int(fallback),
            "empty": int(k - len(np.unique(labels)))}


def choose_k(keys: np.ndarray, costs: np.ndarray, fit: np.ndarray, val: np.ndarray, candidates: Iterable[int],
             seed: int, iters: int) -> Tuple[int, Dict[int, float]]:
    """The k with the lowest pooled ratio, on the validation rows, against the best single family of the fit rows.
    Buckets are fit on `fit` only. A tie keeps the smaller k (candidates are tried in increasing order)."""
    base = np.asarray(costs, dtype=np.float64)[val, best_family(costs, fit)]
    tried: Dict[int, float] = {}
    best = None
    for k in sorted({int(c) for c in candidates}):
        if k < 1 or k > len(fit):
            continue
        b = train_view_buckets(keys, costs, fit, k, seed, iters)
        fam, _ = lookup(np.asarray(keys)[val], b["centres"], b["families"])
        ratio = pooled_ratio(np.asarray(costs)[val, fam], base)
        tried[k] = ratio
        if best is None or ratio < best[1]:
            best = (k, ratio)
    if best is None:
        raise ValueError("no candidate k fits the fit views")
    return best[0], tried


# -- envelopes (the onion) ----------------------------------------------------------------

def radial(keys: np.ndarray, centre: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """For each row (4 key dims): r = distance to the centre in the (direction distance, log distance) plane, and
    its sector in 0..BINS-1 by the angle atan2(d log, d direction) in [-pi/2, pi/2]."""
    keys = np.atleast_2d(np.asarray(keys, dtype=np.float64))
    centre = np.asarray(centre, dtype=np.float64)
    dd = np.linalg.norm(keys[:, :3] - centre[:3], axis=1)
    dl = keys[:, 3] - centre[3]
    r = np.sqrt(dd * dd + dl * dl)
    theta = np.arctan2(dl, dd)
    bins = np.clip(np.floor((theta + np.pi / 2.0) / np.pi * BINS).astype(np.int64), 0, BINS - 1)
    return r, bins


def fit_envelopes(keys: np.ndarray, costs: np.ndarray, centres: np.ndarray, families: np.ndarray,
                  probe_rows: np.ndarray, tol: float) -> np.ndarray:
    """(k, BINS) envelope radii, calibrated on the probe rows (the training path frames). A probe is valid for its
    bucket when the bucket's family costs at most (1 + tol) times the view's best family. Per bucket and sector:
    the smallest radius of an invalid probe; with no invalid probe, the largest radius of the probes there; with no
    probe, 0 (a miss: the lookup runs)."""
    keys = np.asarray(keys, dtype=np.float64)
    costs = np.asarray(costs, dtype=np.float64)
    probe_rows = np.asarray(probe_rows, dtype=np.int64)
    k = len(centres)
    env = np.zeros((k, BINS), dtype=np.float64)
    owner = assign(keys[probe_rows], centres)
    for b in range(k):
        sel = probe_rows[owner == b]
        if len(sel) == 0:
            continue
        r, bins = radial(keys[sel], centres[b])
        best_here = costs[sel].min(axis=1)
        valid = costs[sel, int(families[b])] <= (1.0 + float(tol)) * best_here
        for j in range(BINS):
            m = bins == j
            if not m.any():
                continue
            inv = m & ~valid
            env[b, j] = float(r[inv].min()) if inv.any() else float(r[m].max())
    return env


def run_onion(keys_seq: np.ndarray, rows_seq: np.ndarray, costs: np.ndarray, centres: np.ndarray,
              families: np.ndarray, env: np.ndarray) -> Dict[str, Any]:
    """Replay one path. A frame keeps the current bucket when it lies inside that bucket's envelope (a hit, no
    lookup); otherwise it looks up the nearest centre (a miss). A swap is a change of family between frames."""
    keys_seq = np.asarray(keys_seq, dtype=np.float64)
    rows_seq = np.asarray(rows_seq, dtype=np.int64)
    costs = np.asarray(costs, dtype=np.float64)
    fams = np.asarray(families, dtype=np.int64)
    T = len(rows_seq)
    cost = np.zeros(T, dtype=np.float64)
    fam_seq = np.zeros(T, dtype=np.int64)
    cur = -1
    hits = lookups = swaps = 0
    for t in range(T):
        hit = False
        if cur >= 0:
            r, bins = radial(keys_seq[t:t + 1], centres[cur])
            hit = bool(r[0] < env[cur, bins[0]])
        if hit:
            hits += 1
        else:
            lookups += 1
            nxt = int(assign(keys_seq[t:t + 1], centres)[0])
            if cur >= 0 and fams[nxt] != fams[cur]:
                swaps += 1
            cur = nxt
        fam_seq[t] = fams[cur]
        cost[t] = costs[rows_seq[t], fam_seq[t]]
    return {"cost": cost, "families": fam_seq, "hits": hits, "lookups": lookups, "swaps": swaps, "frames": T}


def run_lookup(keys_seq: np.ndarray, rows_seq: np.ndarray, costs: np.ndarray, centres: np.ndarray,
               families: np.ndarray) -> Dict[str, Any]:
    """Replay one path with no envelope: every frame does the nearest-centre lookup (the bucket arm)."""
    rows_seq = np.asarray(rows_seq, dtype=np.int64)
    fam_seq, _ = lookup(np.asarray(keys_seq, dtype=np.float64), centres, families)
    cost = np.asarray(costs, dtype=np.float64)[rows_seq, fam_seq]
    swaps = int(np.count_nonzero(fam_seq[1:] != fam_seq[:-1]))
    return {"cost": cost, "families": fam_seq, "swaps": swaps, "frames": len(rows_seq)}


# -- guard, oracle --------------------------------------------------------------------------

def collapsed(families: np.ndarray) -> bool:
    """True when every bucket picks the same family (the selector then is the single family)."""
    return len(np.unique(np.asarray(families))) <= 1


# -- splits and paths (random draws only in split_*) ----------------------------------------

def split_held_rows(dirs: np.ndarray, dir_keys: np.ndarray, split: str, *, stride: int,
                    cap_threshold: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(train rows, held-out rows, held-out directions). interleaved: every stride-th view (reported). cap_holdout:
    every view whose unit direction has y > cap_threshold, on every shell (gated); the repository's cap protocol
    (tools/training/dataset_preprocessor.py CAP_DEFAULT; playground/46 selector_core.split_views). A direction must
    not span both folds: a held-out view would then be trained on at another distance, so that raises."""
    dirs = np.asarray(dirs, dtype=np.int64)
    n = len(dirs)
    if split == "interleaved":
        held = np.nonzero(np.arange(n) % int(stride) == 0)[0]
    elif split == "cap_holdout":
        held = np.nonzero(np.asarray(dir_keys, dtype=np.float64)[:, 1] > float(cap_threshold))[0]
    else:
        raise ValueError(f"unknown split {split!r}")
    train = np.setdiff1d(np.arange(n, dtype=np.int64), held)
    if len(held) == 0 or len(train) == 0:
        raise ValueError(f"{split}: held-out {len(held)} views, training {len(train)} views")
    if np.intersect1d(dirs[train], dirs[held]).size:
        raise ValueError(f"{split}: a direction spans both folds")
    return train, held.astype(np.int64), np.unique(dirs[held])


def split_kmeans_centres(x: np.ndarray, k: int, seed: int) -> np.ndarray:
    """Starting centres: k distinct training rows drawn with the seed."""
    x = np.asarray(x, dtype=np.float64)
    if k < 1 or k > len(x):
        raise ValueError(f"cannot start {k} buckets from {len(x)} training views")
    rng = np.random.default_rng(int(seed))
    return x[rng.choice(len(x), size=int(k), replace=False)].copy()


def split_paths(keys: np.ndarray, pool: np.ndarray, n_paths: int, frames: int, seed: int) -> np.ndarray:
    """(n_paths, frames) view rows. Each path starts at a seeded row of the pool and walks to the nearest pool view
    not yet used on that path (all used: the walk starts over). A walk, not a synthetic orbit: every frame is a
    measured view."""
    keys = np.asarray(keys, dtype=np.float64)
    pool = np.asarray(pool, dtype=np.int64)
    if len(pool) == 0:
        raise ValueError("an empty pool has no paths")
    rng = np.random.default_rng(int(seed))
    pk = keys[pool]
    out = np.zeros((int(n_paths), int(frames)), dtype=np.int64)
    for p in range(int(n_paths)):
        used = np.zeros(len(pool), dtype=bool)
        cur = int(rng.integers(len(pool)))
        used[cur] = True
        out[p, 0] = pool[cur]
        for t in range(1, int(frames)):
            if used.all():
                used[:] = False
                used[cur] = True
            d = np.linalg.norm(pk - pk[cur], axis=1)
            d[used] = np.inf
            cur = int(np.argmin(d))
            used[cur] = True
            out[p, t] = pool[cur]
    return out


def split_bootstrap_draws(n: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, n) indices drawn with replacement: whole directions, resampled."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n), size=(int(resamples), int(n)))


# -- gate statistics ------------------------------------------------------------------------

def draw_ratios(sel_dir: np.ndarray, fam_dir: np.ndarray, held_dirs: np.ndarray, draws: np.ndarray) -> np.ndarray:
    """(B,) pooled ratio of the selector over one family, with the held-out directions resampled by `draws`
    (indices into held_dirs). Sums are per direction, over the held-out views and path frames of that direction."""
    held_dirs = np.asarray(held_dirs, dtype=np.int64)
    s = np.asarray(sel_dir, dtype=np.float64)[held_dirs][draws].sum(axis=1)
    f = np.asarray(fam_dir, dtype=np.float64)[held_dirs][draws].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(f > 0.0, s / f, np.nan)


def category_median_ci(point_by_mesh: Sequence[float], ratio_by_mesh: np.ndarray,
                       level: float) -> Tuple[float, float, float]:
    """(median point over meshes, lower and upper end of the CI of the median over meshes). ratio_by_mesh is (M, B):
    each draw's ratio per mesh, with the same direction draw for every mesh (joint resampling)."""
    point = float(np.median(np.asarray(point_by_mesh, dtype=np.float64)))
    med_b = np.median(np.asarray(ratio_by_mesh, dtype=np.float64), axis=0)
    lo = float(np.percentile(med_b, 100.0 * (1.0 - level) / 2.0))
    hi = float(np.percentile(med_b, 100.0 * (1.0 + level) / 2.0))
    return point, lo, hi
