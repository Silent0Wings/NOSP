"""
Shared core of playground idea 30 (knn-active-labelling).

Holds the frozen contracts that acquire.py and condense.py code against:
the Pool container and its loader, the LabelOracle reveal API, the flat /
retention / serving rules, brute-force kNN, the vote rule, the test-set
serve fraction and the id-file I/O.

The flat and retention rules mirror nosp::spatial::ComputeRetentionVerdict
and nosp::neural::EffectiveRetention (include/nosp/spatial/PlaneRetentionProbe.hpp,
include/nosp/neural/KnnConfidenceGate.hpp). Rule 9 (playground/PLAYGROUND_RULES.md):
every RNG call lives in split_random_order, and every cost comes from a
measured dataset record.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
TRAINING = ROOT / "tools" / "training"
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

EPS_FLAT = 0.005
RHO_MIN = 0.97
CANDIDATES = 153
SHELL_REL_TOL = 1e-3
# The C++ side keeps eps and rho in float32 (RetentionVerdict / EffectiveRetention), so the
# Python side compares the same float32 values (N8).
EPS_FLAT32 = float(np.float32(EPS_FLAT))
RHO_MIN32 = np.float32(RHO_MIN)
# Elements per distance block (block rows x reference rows x dims); bounds peak memory.
_CHUNK_ELEMS = 1 << 20


class BudgetExceeded(RuntimeError):
    """More distinct poses were revealed than the oracle budget allows."""


@dataclass
class Pool:
    """A labelled candidate pool. `costs` is measured (NaN already mapped to +inf)."""

    ids: np.ndarray       # int64 (N,), pose viewpointId (== record index)
    x: np.ndarray         # float64 (N, 4) features: unit(p - c), log(|p - c| / R)
    costs: np.ndarray     # float64 (N, 153)
    sah: np.ndarray       # float64 (N,)
    shell: np.ndarray     # int64 (N,), radius group id 0..S-1
    path: str = ""
    n_shells: int = 0          # distinct shell ids found in `shell`
    expected_shells: int = 0   # from provenance: 1 for fixed radius, else distinct radius_scales

    def __len__(self) -> int:
        return int(self.ids.shape[0])

    def rows_of(self, master_ids) -> np.ndarray:
        """Local row index of each master id, in the given order (ValueError if an id is absent)."""
        lookup = {int(v): i for i, v in enumerate(self.ids.tolist())}
        out = []
        for m in np.asarray(master_ids, dtype=np.int64).reshape(-1).tolist():
            if m not in lookup:
                raise ValueError(f"id {m} is not in this pool")
            out.append(lookup[m])
        return np.asarray(out, dtype=np.int64)

    def subset(self, master_ids) -> "Pool":
        """Pool restricted to the given master ids, in the given order. `ids` keep the master ids."""
        ids = np.asarray(master_ids, dtype=np.int64).reshape(-1)
        if np.unique(ids).size != ids.size:
            raise ValueError("duplicate ids in pool subset")
        rows = self.rows_of(ids)
        return Pool(ids=self.ids[rows], x=self.x[rows], costs=self.costs[rows],
                    sah=self.sah[rows], shell=self.shell[rows], path=self.path,
                    n_shells=int(np.unique(self.shell[rows]).size),
                    expected_shells=self.expected_shells)

    @classmethod
    def from_arrays(cls, x, costs, sah, shell=None, ids=None, path=""):
        """Build a pool in memory (tests and fixtures)."""
        x = np.asarray(x, dtype=np.float64)
        if x.ndim != 2 or x.shape[1] != 4:
            raise ValueError(f"Pool features must be (N, 4), got {x.shape}")
        n = x.shape[0]
        c = np.asarray(costs, dtype=np.float64)
        if c.shape != (n, CANDIDATES):
            raise ValueError(f"Pool costs must be ({n}, {CANDIDATES}), got {c.shape}")
        c = np.where(np.isnan(c), np.inf, c)
        s = np.asarray(sah, dtype=np.float64).reshape(-1)
        if s.shape[0] != n:
            raise ValueError(f"Pool sah must have {n} entries, got {s.shape[0]}")
        sh = (np.zeros(n, dtype=np.int64) if shell is None
              else np.asarray(shell, dtype=np.int64).reshape(-1))
        pool_ids = (np.arange(n, dtype=np.int64) if ids is None
                    else np.asarray(ids, dtype=np.int64).reshape(-1))
        n_sh = int(np.unique(sh).size)
        return cls(ids=pool_ids, x=x, costs=c, sah=s, shell=sh, path=str(path),
                   n_shells=n_sh, expected_shells=n_sh)


def shell_groups(radii) -> np.ndarray:
    """Radius group ids (0..S-1) for distinct radii, merging values within SHELL_REL_TOL."""
    r = np.asarray(radii, dtype=np.float64).reshape(-1)
    out = np.zeros(r.shape[0], dtype=np.int64)
    gid = -1
    ref = None
    for i in np.argsort(r, kind="stable"):
        v = float(r[i])
        if ref is None or (v - ref) > SHELL_REL_TOL * max(abs(ref), 1e-12):
            gid += 1
            ref = v
        out[i] = gid
    return out


def expected_shell_count(prov: dict) -> int:
    """Distinct radii the provenance promises: 1 for a fixed radius, else the distinct radius_scales_csv values."""
    if prov.get("radius_mode", "fixed") == "fixed":
        return 1
    scales = [t for t in str(prov.get("radius_scales_csv", "")).split(",") if t.strip()]
    return len({round(float(t), 9) for t in scales})


def load_pool(path) -> Pool:
    """Read a .nospds dataset and its provenance sidecar into a Pool.

    Centre c is the centre of the provenance scene bounds, R is half the bounds
    diagonal. For position p the feature is x = (unit(p - c), log(|p - c| / R)).
    Pool.n_shells (measured from the radii) and Pool.expected_shells (from the
    provenance) let callers check that the shell grouping matches the collection.
    """
    from nosp_schema import load_nosp_dataset_with_provenance  # tools/training on sys.path

    _header, records, prov = load_nosp_dataset_with_provenance(path)
    pose = records["pose"]
    ids = np.asarray(pose["viewpointId"], dtype=np.int64)
    if not np.array_equal(ids, np.arange(ids.shape[0], dtype=np.int64)):
        raise ValueError(f"{path}: viewpointId is not the record index; ids cannot be positional")
    pos = np.stack([np.asarray(pose[f], dtype=np.float64) for f in ("posX", "posY", "posZ")], axis=1)
    lo = np.array([float(prov[f"aabb_min_{a}"]) for a in "xyz"], dtype=np.float64)
    hi = np.array([float(prov[f"aabb_max_{a}"]) for a in "xyz"], dtype=np.float64)
    centre = 0.5 * (lo + hi)
    scene_radius = 0.5 * float(np.linalg.norm(hi - lo))
    d = pos - centre
    r = np.linalg.norm(d, axis=1)
    safe_r = np.maximum(r, 1e-12)
    unit = d / safe_r[:, None]
    x = np.column_stack([unit, np.log(safe_r / scene_radius)])
    costs = np.asarray(records["costVector"], dtype=np.float64)
    costs = np.where(np.isnan(costs), np.inf, costs)
    sah = np.asarray(records["sahCost"], dtype=np.float64)
    shell = shell_groups(r)
    return Pool(ids=ids, x=x, costs=costs, sah=sah, shell=shell, path=str(path),
                n_shells=int(np.unique(shell).size), expected_shells=expected_shell_count(prov))


def winners(costs) -> np.ndarray:
    """Argmin plane per row (ties: lowest index); -1 when a row has no finite entry."""
    c = np.asarray(costs, dtype=np.float64)
    c = np.where(np.isnan(c), np.inf, c)
    w = np.argmin(c, axis=-1).astype(np.int64)
    return np.where(np.isfinite(c).any(axis=-1), w, -1)


def cost_opt(costs) -> np.ndarray:
    """Optimum cost per row (min over the 153 candidates)."""
    return np.min(np.asarray(costs, dtype=np.float64), axis=-1)


def opt_and_flat(costs_rows, sah_rows):
    """(c_opt, flat) per row. Flat: no finite optimum, sah <= 0, or headroom/sah < EPS_FLAT."""
    c = np.asarray(costs_rows, dtype=np.float64)
    c = np.where(np.isnan(c), np.inf, c)
    s = np.asarray(sah_rows, dtype=np.float64)
    raw = np.min(c, axis=-1)
    no_opt = ~np.isfinite(raw)
    c_opt = np.where(no_opt, s, raw)
    with np.errstate(divide="ignore", invalid="ignore"):
        frac = (s - c_opt) / s
    flat = no_opt | ~(s > 0.0) | (frac < EPS_FLAT32)
    return c_opt, flat


def is_flat(costs, sah):
    """True where a pose is flat (headroom below EPS_FLAT of sah, or no optimum)."""
    _c_opt, flat = opt_and_flat(costs, sah)
    return flat


def retention_grid(c_opt, flat, sah, held, valid):
    """Broadcasting core of the retention rule.

    Flat: 1.0 when held <= c_opt * (1 + EPS_FLAT32), else 0.0.
    Non-flat: rho = (sah - held) / (sah - c_opt); held = +inf gives -inf.
    Invalid planes (valid False; plane -1 or outside the family): 0.0 at a flat pose
    (C++ EffectiveRetention parity: cHeld = +inf fails the flat pass), -inf at a non-flat pose.
    """
    held = np.where(np.isnan(held), np.inf, held)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        headroom = sah - c_opt
        rho = (sah - held) / headroom
        flat_val = np.where(held <= c_opt * (1.0 + EPS_FLAT32), 1.0, 0.0)
    rho = np.where(np.isposinf(held), -np.inf, rho)
    val = np.where(flat, flat_val, rho)
    return np.where(valid, val, np.where(flat, 0.0, -np.inf))


def retention_matrix(costs_rows, sah_rows, planes) -> np.ndarray:
    """Effective retention of every plane against every row: shape (len(rows), len(planes))."""
    c = np.asarray(costs_rows, dtype=np.float64).reshape(-1, CANDIDATES)
    c = np.where(np.isnan(c), np.inf, c)
    s = np.asarray(sah_rows, dtype=np.float64).reshape(-1)
    p = np.asarray(planes, dtype=np.int64).reshape(-1)
    c_opt, flat = opt_and_flat(c, s)
    valid = (p >= 0) & (p < CANDIDATES)
    held = c[:, np.where(valid, p, 0)]
    held = np.where(valid[None, :], held, np.inf)
    return retention_grid(c_opt[:, None], flat[:, None], s[:, None], held, valid[None, :])


def effective_retention(costs_row, sah, plane) -> float:
    """Retention of one plane at one measured cost vector (see retention_grid)."""
    row = np.asarray(costs_row, dtype=np.float64).reshape(1, -1)
    return float(retention_matrix(row, [float(sah)], [int(plane)])[0, 0])


def _pair_values(costs_rows, sah_rows, planes):
    c = np.asarray(costs_rows, dtype=np.float64).reshape(-1, CANDIDATES)
    c = np.where(np.isnan(c), np.inf, c)
    s = np.asarray(sah_rows, dtype=np.float64).reshape(-1)
    p = np.asarray(planes, dtype=np.int64).reshape(-1)
    c_opt, flat = opt_and_flat(c, s)
    valid = (p >= 0) & (p < CANDIDATES)
    held = c[np.arange(c.shape[0]), np.where(valid, p, 0)]
    held = np.where(valid, held, np.inf)
    return retention_grid(c_opt, flat, s, held, valid), flat


def serve_flags(costs_rows, sah_rows, planes) -> np.ndarray:
    """Per row: does its own plane serve it (flat: retention 1; non-flat: retention >= RHO_MIN)."""
    ret, flat = _pair_values(costs_rows, sah_rows, planes)
    # float32 compare: rho is cast to float like the C++ verdict before `rho >= threshold`.
    ret32 = ret.astype(np.float32)
    return np.where(flat, ret == 1.0, ret32 >= RHO_MIN32)


def serves(costs_row, sah, plane) -> bool:
    """Does `plane` serve the pose with this measured cost vector?"""
    row = np.asarray(costs_row, dtype=np.float64).reshape(1, -1)
    return bool(serve_flags(row, [float(sah)], [int(plane)])[0])


def _as_2d(v) -> np.ndarray:
    """Float64 rows array; a 1-D input is one row, or zero rows when empty (4 feature dims)."""
    arr = np.asarray(v, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr.reshape(0, 4) if arr.size == 0 else arr[None, :]
    return arr


def pairwise_dist(xq, xr) -> np.ndarray:
    """Euclidean distances, shape (len(xq), len(xr)), float64, computed in blocks."""
    a = _as_2d(xq)
    b = _as_2d(xr)
    out = np.empty((a.shape[0], b.shape[0]), dtype=np.float64)
    if a.shape[0] == 0 or b.shape[0] == 0:
        return out
    step = max(1, _CHUNK_ELEMS // (b.shape[0] * a.shape[1]))
    for s0 in range(0, a.shape[0], step):
        diff = a[s0:s0 + step, None, :] - b[None, :, :]
        out[s0:s0 + step] = np.sqrt(np.sum(diff * diff, axis=2))
    return out


def topk_stable(values, k) -> np.ndarray:
    """Column indices of the k smallest entries per row; ties go to the lower column index.

    argpartition picks the candidates, then every column with value <= the k-th
    smallest is stably sorted, so the result equals a full stable argsort's first k.
    """
    v = np.asarray(values, dtype=np.float64)
    q, m = v.shape
    kk = min(int(k), m)
    out = np.zeros((q, kk), dtype=np.int64)
    if kk == 0 or q == 0:
        return out
    part = np.argpartition(v, kk - 1, axis=1)[:, :kk]
    kth = np.take_along_axis(v, part, axis=1).max(axis=1)
    for r in range(q):
        cand = np.flatnonzero(v[r] <= kth[r])
        out[r] = cand[np.argsort(v[r, cand], kind="stable")][:kk]
    return out


def knn(xq, xref, k, exclude_self=False):
    """Brute-force k nearest reference rows per query, stable (ties to the lower ref index).

    Returns (idx int64 (Q, k'), dist float64 (Q, k')) with k' = min(k, len(xref)),
    or min(k, len(xref) - 1) when exclude_self (xq must then be xref: the diagonal is dropped).
    """
    a = np.atleast_2d(np.asarray(xq, dtype=np.float64))
    b = np.atleast_2d(np.asarray(xref, dtype=np.float64))
    nq, nr = a.shape[0], b.shape[0]
    avail = nr - 1 if exclude_self else nr
    kk = max(0, min(int(k), avail))
    idx = np.zeros((nq, kk), dtype=np.int64)
    dist = np.zeros((nq, kk), dtype=np.float64)
    if kk == 0 or nq == 0:
        return idx, dist
    step = max(1, _CHUNK_ELEMS // (nr * a.shape[1]))
    for s0 in range(0, nq, step):
        s1 = min(nq, s0 + step)
        block = pairwise_dist(a[s0:s1], b)
        if exclude_self:
            block[np.arange(s1 - s0), np.arange(s0, s1)] = np.inf
        order = topk_stable(block, kk)
        idx[s0:s1] = order
        dist[s0:s1] = np.take_along_axis(block, order, axis=1)
    return idx, dist


def vote(neigh_winners_row, neigh_order) -> int:
    """Plane with the most votes among the neighbours; -1 winners do not vote.

    neigh_order gives each neighbour's rank (smaller = nearer). A tie goes to the
    plane whose first voter has the lowest rank. Returns -1 when nothing votes.
    """
    w = np.asarray(neigh_winners_row, dtype=np.int64).reshape(-1)
    rank = np.asarray(neigh_order).reshape(-1)
    counts = {}
    first = {}
    for j in np.argsort(rank, kind="stable"):
        p = int(w[j])
        if p < 0:
            continue
        counts[p] = counts.get(p, 0) + 1
        if p not in first:
            first[p] = int(rank[j])
    if not counts:
        return -1
    return min(counts, key=lambda p: (-counts[p], first[p]))


def serve_fraction(test: Pool, labelled_x, labelled_winners, k=5) -> dict:
    """Fraction of test poses served by the kNN vote over the labelled set.

    Each test pose takes the vote of its k nearest labelled poses and is checked
    with `serves` against its own measured cost vector.
    """
    n = len(test)
    if n == 0:
        raise ValueError("serve_fraction: empty test pool")
    lx = np.asarray(labelled_x, dtype=np.float64)
    lw = np.asarray(labelled_winners, dtype=np.int64).reshape(-1)
    idx, _ = knn(test.x, lx, k)
    planes = np.empty(n, dtype=np.int64)
    for q in range(n):
        planes[q] = vote(lw[idx[q]], np.arange(idx.shape[1]))
    served = serve_flags(test.costs, test.sah, planes)
    nonflat = ~is_flat(test.costs, test.sah)
    n_nonflat = int(nonflat.sum())
    return {
        "all": float(served.mean()),
        "nonflat": float(served[nonflat].mean()) if n_nonflat else float("nan"),
        "n": int(n),
        "n_nonflat": n_nonflat,
    }


class LabelOracle:
    """Reveal-honesty API: the only way acquisition learns a pose's measured costs.

    `pool.costs` and `pool.sah` are kept private. reveal(i) returns (costs_row, sah),
    records i in `revealed` and counts every call in `calls`. Revealing an id again
    is not double-counted toward the budget. Going past `budget` distinct ids
    raises BudgetExceeded.
    """

    def __init__(self, pool: Pool, budget: int):
        self._costs = pool.costs
        self._sah = pool.sah
        self.budget = int(budget)
        self.revealed: set = set()
        self.calls = 0

    def reveal(self, i):
        i = int(i)
        if not 0 <= i < self._sah.shape[0]:
            raise IndexError(f"pool id {i} out of range")
        self.calls += 1
        if i not in self.revealed:
            if len(self.revealed) + 1 > self.budget:
                raise BudgetExceeded(f"budget {self.budget} exceeded by revealing pool id {i}")
            self.revealed.add(i)
        return self._costs[i], float(self._sah[i])


def split_random_order(n, seed) -> np.ndarray:
    """Seeded random permutation of range(n). The only RNG use in the flow."""
    return np.random.default_rng(int(seed)).permutation(int(n)).astype(np.int64)


def read_ids(path) -> np.ndarray:
    """Read ids written by write_ids. Blank lines and '#' comment lines are skipped."""
    out = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        out.append(int(line))
    return np.asarray(out, dtype=np.int64)


def write_ids(path, ids, header) -> None:
    """Write '# header' comment lines, then one id per line in the given order."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {line}" for line in str(header).splitlines()] or ["#"]
    lines += [str(int(i)) for i in np.asarray(ids).reshape(-1)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
