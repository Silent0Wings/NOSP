"""
Idea 207: the pure numpy rules of the tree-model picker. Arrays in, numbers out. No sklearn, no LightGBM, no torch,
no data files, no other idea's code. The standard flow interpreter and the tabular interpreter both import this file.

Pieces:
  tree_features          the 8 view features of every tree arm (float32)
  float32_below          the largest float32 not above a float64 threshold (so float32 x <= t decides as x <= t)
  build_flat / write_flat / read_flat / leaf_rows / flat_scores / flat_pick
                         one flat binary layout for all four arms (cpp/src/nosp_x207_tree_time.cpp reads it)
  propose_candidates     the re-rank candidates of a view: the picks of its 8 nearest stored views, de-duplicated,
                         plus the best fixed plane; leave-one-out through self_index
  pair_matrix            one row per (view, candidate) pair, 15 features
  prefer_smallest        among settings within 0.001 of the best inner ratio, the one with the fewest nodes
  split_fresh_cap_directions, check_fresh_leak, rbf_pick
                         copied from idea 201's rbf_core (read as a starting point; not imported from it)
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

KIND_RF_PICK, KIND_RF_COST, KIND_GBT_PICK, KIND_GBT_RERANK = 0, 1, 2, 3
KIND_NAMES = {KIND_RF_PICK: "rf_pick", KIND_RF_COST: "rf_cost", KIND_GBT_PICK: "gbt_pick",
              KIND_GBT_RERANK: "gbt_rerank"}
ARMS = ("rf_pick", "rf_cost", "gbt_pick", "gbt_rerank")
MAGIC = b"NX207TRE"        # flat tree model file
RERANK_MAGIC = b"NX207RRK"  # stored-view table for the re-rank arm
VIEW_FEATURES = 8
PAIR_FEATURES = 16         # 8 view features, 3 axis columns, offset, angle (deg), log gap, rank, is-the-table's-pick
NEAREST = 8
MAX_CANDIDATES = NEAREST + 2  # 8 proposals, the table's pick, the best fixed plane
EPS = 1e-9                    # knn_core.EPS: added to every distance before inverting it
SAME_SHELL_BETA = 1.0         # knn_core.SAME_SHELL_BETA
SETTING_TOL = 0.001        # "within 0.001 of the best": inner pooled ratio points (ratio units)


# -- small geometry -----------------------------------------------------------------------------------------------

def unit_rows(v: Any) -> np.ndarray:
    a = np.asarray(v, np.float64)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError(f"expected (n, 3) vectors, got {a.shape}")
    n = np.linalg.norm(a, axis=1, keepdims=True)
    if not np.all(n > 0.0):
        raise ValueError("a direction has zero length")
    return a / n


def angle_deg_from_dot(dot: Any) -> np.ndarray:
    """Angle in degrees from a dot product of unit vectors, as 2 asin(chord / 2): the same formula in every file."""
    chord = np.sqrt(np.maximum(2.0 - 2.0 * np.asarray(dot, np.float64), 1e-12))
    return np.degrees(2.0 * np.arcsin(np.minimum(chord * 0.5, 1.0)))


def min_angle_deg(a: Any, b: Any) -> np.ndarray:
    """For each row of a, the smallest angle in degrees to any row of b (arccos form, as idea 201)."""
    dots = unit_rows(a) @ unit_rows(b).T
    return np.degrees(np.arccos(np.clip(dots, -1.0, 1.0))).min(axis=1)


# -- features and thresholds --------------------------------------------------------------------------------------

def tree_features(key_direction: Any, key_log_radius: Any) -> np.ndarray:
    """(n, 8) float32: x, y, z, log radius, azimuth atan2(z, x), elevation asin(y) (y is the up axis: the cap is
    unit y above 0.7), sin(azimuth), cos(azimuth). Computed in float64, cast to float32 at the end."""
    d = unit_rows(key_direction)
    x, y, z = d[:, 0], d[:, 1], d[:, 2]
    az = np.arctan2(z, x)
    el = np.arcsin(np.clip(y, -1.0, 1.0))
    lr = np.asarray(key_log_radius, np.float64)
    cols = [x, y, z, lr, az, el, np.sin(az), np.cos(az)]
    return np.stack(cols, axis=1).astype(np.float32)


def float32_below(t: Any) -> np.ndarray:
    """The largest float32 not above each float64 threshold. For float32 x, x <= f32 equals x <= t exactly, which is
    how scikit-learn (x <= threshold, double) and LightGBM (x <= threshold, double) decide."""
    t64 = np.asarray(t, np.float64)
    f = t64.astype(np.float32)
    over = f.astype(np.float64) > t64
    f = np.where(over, np.nextafter(f, np.float32(-np.inf)), f)
    return np.asarray(f, np.float32)


# -- flat model: one layout for the four arms ---------------------------------------------------------------------

def build_flat(kind: int, trees: Sequence[Dict[str, Any]], out_plane: Sequence[int], n_features: int,
               payload_width: int) -> Dict[str, Any]:
    """trees: dicts with feature (int, -1 at a leaf), threshold (float64), left and right (local child index),
    value ((nodes, payload_width) float, read at leaves) and tree_class (int). Returns the global arrays:
    root, tree_class (per tree); feature int16, threshold float32, left, right (per node; at a leaf, left is the
    payload row and right is -1); payload float32 (rows, width); out_plane (the plane id of each output column)."""
    roots, tcls, feats, thrs, lefts, rights, pays = [], [], [], [], [], [], []
    offset, n_leaf = 0, 0
    C = int(payload_width)
    for tr in trees:
        feat = np.asarray(tr["feature"], np.int64)
        n = len(feat)
        leaf = feat < 0
        rows = np.where(leaf, n_leaf + np.cumsum(leaf) - 1, -1).astype(np.int64)
        val = np.asarray(tr["value"], np.float32).reshape(n, C)[leaf]
        pays.append(val)
        left = np.where(leaf, rows, np.asarray(tr["left"], np.int64) + offset)
        right = np.where(leaf, -1, np.asarray(tr["right"], np.int64) + offset)
        thr = np.where(leaf, 0.0, np.asarray(tr["threshold"], np.float64))
        feats.append(np.where(leaf, -1, feat).astype(np.int16))
        thrs.append(float32_below(thr))
        lefts.append(left.astype(np.int32))
        rights.append(right.astype(np.int32))
        roots.append(offset)
        tcls.append(int(tr.get("tree_class", 0)))
        offset += n
        n_leaf += int(leaf.sum())
    payload = np.concatenate(pays, axis=0) if pays else np.zeros((0, C), np.float32)
    return {"kind": int(kind), "n_features": int(n_features), "payload_width": C,
            "root": np.asarray(roots, np.int32), "tree_class": np.asarray(tcls, np.int32),
            "feature": np.concatenate(feats) if feats else np.zeros(0, np.int16),
            "threshold": np.concatenate(thrs) if thrs else np.zeros(0, np.float32),
            "left": np.concatenate(lefts) if lefts else np.zeros(0, np.int32),
            "right": np.concatenate(rights) if rights else np.zeros(0, np.int32),
            "payload": np.asarray(payload, np.float32).reshape(-1, C),
            "out_plane": np.asarray(list(out_plane), np.int32)}


def write_flat(path: Any, a: Dict[str, Any]) -> int:
    """Little-endian: 8 bytes magic b'NX207TRE'; u32 kind, trees, nodes, payload rows, payload width, features,
    outputs; then i32 root[T], i32 tree_class[T], i16 feature[N], f32 threshold[N], i32 left[N], i32 right[N],
    f32 payload[rows*width], i32 out_plane[M]. A leaf has feature -1, left = payload row, right = -1.
    Returns the file size in bytes."""
    T = len(a["root"])
    N = len(a["feature"])
    with open(path, "wb") as fh:
        fh.write(MAGIC)
        np.array([a["kind"], T, N, a["payload"].shape[0], a["payload_width"], a["n_features"],
                  len(a["out_plane"])], "<u4").tofile(fh)
        for name, dtype in (("root", "<i4"), ("tree_class", "<i4"), ("feature", "<i2"), ("threshold", "<f4"),
                            ("left", "<i4"), ("right", "<i4"), ("payload", "<f4"), ("out_plane", "<i4")):
            np.ascontiguousarray(a[name], dtype=dtype).tofile(fh)
    return int(Path(path).stat().st_size)


def read_flat(path: Any) -> Dict[str, Any]:
    with open(path, "rb") as fh:
        if fh.read(8) != MAGIC:
            raise ValueError(f"{path}: not a flat tree model")
        kind, T, N, L, C, F, M = [int(v) for v in np.frombuffer(fh.read(28), "<u4")]
        root = np.frombuffer(fh.read(4 * T), "<i4").astype(np.int32)
        tcls = np.frombuffer(fh.read(4 * T), "<i4").astype(np.int32)
        feature = np.frombuffer(fh.read(2 * N), "<i2").astype(np.int16)
        threshold = np.frombuffer(fh.read(4 * N), "<f4").astype(np.float32)
        left = np.frombuffer(fh.read(4 * N), "<i4").astype(np.int32)
        right = np.frombuffer(fh.read(4 * N), "<i4").astype(np.int32)
        payload = np.frombuffer(fh.read(4 * L * C), "<f4").astype(np.float32).reshape(L, C)
        out_plane = np.frombuffer(fh.read(4 * M), "<i4").astype(np.int32)
    return {"kind": kind, "root": root, "tree_class": tcls, "feature": feature, "threshold": threshold,
            "left": left, "right": right, "payload": payload, "out_plane": out_plane, "n_features": F,
            "payload_width": C}


def leaf_rows(a: Dict[str, Any], X: Any) -> np.ndarray:
    """(trees, n) payload row reached by each view in each tree. Comparisons are float32 x <= threshold."""
    X = np.asarray(X, np.float32)
    n = len(X)
    T = len(a["root"])
    rr = np.arange(n)
    out = np.empty((T, n), np.int64)
    for t in range(T):
        node = np.full(n, int(a["root"][t]), np.int64)
        while True:
            f = a["feature"][node].astype(np.int64)
            internal = f >= 0
            if not internal.any():
                break
            xv = X[rr, np.where(internal, f, 0)]
            go_left = xv <= a["threshold"][node]
            nxt = np.where(go_left, a["left"][node], a["right"][node]).astype(np.int64)
            node = np.where(internal, nxt, node)
        out[t] = a["left"][node]
    return out


def flat_scores(a: Dict[str, Any], X: Any) -> np.ndarray:
    """rf_pick: mean vote fractions (n, classes). rf_cost: mean cost per plane (n, planes). gbt_pick: raw class
    scores (n, classes). gbt_rerank: summed raw score per row (n,)."""
    rows = leaf_rows(a, X)
    pay = a["payload"]
    n = rows.shape[1]
    kind = a["kind"]
    if kind in (KIND_RF_PICK, KIND_RF_COST):
        acc = np.zeros((n, pay.shape[1]), np.float64)
        for t in range(rows.shape[0]):
            acc += pay[rows[t]]
        return acc / rows.shape[0]
    if kind == KIND_GBT_PICK:
        acc = np.zeros((n, len(a["out_plane"])), np.float64)
        for t in range(rows.shape[0]):
            acc[:, int(a["tree_class"][t])] += pay[rows[t], 0]
        return acc
    acc = np.zeros(n, np.float64)
    for t in range(rows.shape[0]):
        acc += pay[rows[t], 0]
    return acc


def flat_pick(a: Dict[str, Any], X: Any) -> np.ndarray:
    """Plane id per view for the three classifiers and regressors above (not for the re-rank arm)."""
    s = flat_scores(a, X)
    kind = a["kind"]
    if kind == KIND_RF_COST:
        return a["out_plane"][np.argmin(s, axis=1)].astype(np.int64)
    if kind in (KIND_RF_PICK, KIND_GBT_PICK):
        return a["out_plane"][np.argmax(s, axis=1)].astype(np.int64)
    raise ValueError("flat_pick is for the view arms; the re-rank arm picks among its candidates")


# -- re-rank candidates and pair features -------------------------------------------------------------------------

def propose_candidates(qdir: Any, qlogr: Any, sdir: Any, slogr: Any, splane: Any, fixed_plane: int,
                       self_index: Optional[Any] = None,
                       table_pick: Optional[Any] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Candidates of each query view. Distance: squared chord of the unit directions plus the squared log-radius gap
    (the kNN key with beta = 1 and no shell rule). The candidates are the labels (cheapest kept plane) of the 8 nearest
    stored views, in order of distance, de-duplicated (a plane keeps its first, nearest proposer), then the best fixed
    plane when it is not already there. The fixed plane's angle and gap are those of the nearest stored view.
    self_index[i] = index of the stored row that IS query i (leave-one-out), or -1: that row never proposes.
    Returns cand (m, 9) plane ids (-1 padding), angle (m, 9) degrees and gap (m, 9) to the proposer, count (m,)."""
    qd = unit_rows(qdir)
    sd = unit_rows(sdir)
    ql = np.asarray(qlogr, np.float64)
    sl = np.asarray(slogr, np.float64)
    sp = np.asarray(splane, np.int64)
    m = len(qd)
    dot = qd @ sd.T
    d2 = (2.0 - 2.0 * dot) + (ql[:, None] - sl[None, :]) ** 2
    if self_index is not None:
        si = np.asarray(self_index, np.int64)
        rows = np.flatnonzero(si >= 0)
        d2[rows, si[rows]] = np.inf
    order = np.argsort(d2, axis=1, kind="stable")[:, :NEAREST]
    cand = -np.ones((m, MAX_CANDIDATES), np.int64)
    ang = np.zeros((m, MAX_CANDIDATES), np.float64)
    gap = np.zeros((m, MAX_CANDIDATES), np.float64)
    count = np.zeros(m, np.int64)
    fixed = int(fixed_plane)
    for i in range(m):
        k = 0
        seen = set()
        for j in order[i]:
            p = int(sp[j])
            if p in seen:
                continue
            seen.add(p)
            cand[i, k] = p
            ang[i, k] = float(angle_deg_from_dot(dot[i, j]))
            gap[i, k] = abs(float(ql[i] - sl[j]))
            k += 1
        if table_pick is not None and int(table_pick[i]) >= 0 and int(table_pick[i]) not in seen:
            # the table's own pick (the refit kNN, from the other fit rows for a fit row): it always gets a candidate
            tp = int(table_pick[i])
            j = int(order[i, 0])
            seen.add(tp)
            cand[i, k] = tp
            ang[i, k] = float(angle_deg_from_dot(dot[i, j]))
            gap[i, k] = abs(float(ql[i] - sl[j]))
            k += 1
        if fixed not in seen:
            j = int(order[i, 0])
            cand[i, k] = fixed
            ang[i, k] = float(angle_deg_from_dot(dot[i, j]))
            gap[i, k] = abs(float(ql[i] - sl[j]))
            k += 1
        count[i] = k
    return cand, ang, gap, count


def pair_matrix(view_feat: Any, cand: Any, angle: Any, gap: Any, plane_axis: Any,
                plane_offset: Any, table_pick: Optional[Any] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """One row per valid (view, candidate): [8 view features, 3 axis columns (0/1), offset, angle deg, log gap, rank,
    is the table's pick (0/1)]. Rank is the candidate's slot (0 = nearest proposer). Returns X (pairs, 16) float32,
    view index, slot, plane id."""
    vf = np.asarray(view_feat, np.float32)
    cand = np.asarray(cand, np.int64)
    vi, si = np.nonzero(cand >= 0)
    p = cand[vi, si]
    axis = np.asarray(plane_axis, np.int64)
    off = np.asarray(plane_offset, np.float64)
    onehot = np.eye(3, dtype=np.float32)[axis[p]]
    if table_pick is None:
        is_table = np.zeros(len(p), np.float64)
    else:
        is_table = (p == np.asarray(table_pick, np.int64)[vi]).astype(np.float64)
    X = np.column_stack([vf[vi], onehot, off[p], np.asarray(angle, np.float64)[vi, si],
                         np.asarray(gap, np.float64)[vi, si], si.astype(np.float64), is_table]).astype(np.float32)
    return X, vi.astype(np.int64), si.astype(np.int64), p


def pick_per_view(pred: Any, view_index: Any, plane: Any, n_views: int) -> np.ndarray:
    """Plane of the lowest prediction in each view (ties to the lower slot, which comes first in the pair order)."""
    pred = np.asarray(pred, np.float64)
    vi = np.asarray(view_index, np.int64)
    order = np.lexsort((np.arange(len(pred)), pred, vi))
    first = np.full(n_views, -1, np.int64)
    seen = np.zeros(n_views, bool)
    for idx in order:
        v = vi[idx]
        if not seen[v]:
            seen[v] = True
            first[v] = np.asarray(plane)[idx]
    if not seen.all():
        raise ValueError("a view has no candidate")
    return first


def knn_pick(qdir: Any, qlogr: Any, qshell: Any, fdir: Any, flogr: Any, fshell: Any, fratio: Any, cbar: Any,
             k: int, beta: Any, lam: float, self_index: Optional[Any] = None) -> np.ndarray:
    """The table's own pick, in numpy, with idea 76's rule (knn_core.fit_predict) restricted to the kept planes:
    distance = squared chord + (beta * log-radius gap)^2 (beta 'same_shell' = 1.0 with the shell rule: other shells are
    not neighbours); the k nearest fit rows; weight 1 / (distance + EPS); value = (sum w r + lam cbar) / (sum w + lam)
    with r = cost / SAH on the kept planes and cbar the pooled fit-row constant; argmin, ties to the lower column.
    self_index[i] = the fit row that is query i (leave-one-out), or -1. Returns the kept plane id (column of fratio
    mapped by the caller). fratio (n, K) is cost / SAH on the kept planes; cbar (K) the pooled constant."""
    qd = unit_rows(qdir)
    fd = unit_rows(fdir)
    same = isinstance(beta, str)
    w_beta = SAME_SHELL_BETA if same else float(beta)
    d2 = (2.0 - 2.0 * (qd @ fd.T)) + (w_beta ** 2) * (np.asarray(qlogr, np.float64)[:, None] -
                                                       np.asarray(flogr, np.float64)[None, :]) ** 2
    if same:
        d2 = np.where(np.asarray(qshell)[:, None] == np.asarray(fshell)[None, :], d2, np.inf)
    if self_index is not None:
        si = np.asarray(self_index, np.int64)
        rows = np.flatnonzero(si >= 0)
        d2[rows, si[rows]] = np.inf
    kk = min(int(k), fd.shape[0])
    order = np.argsort(d2, axis=1, kind="stable")[:, :kk]
    dist = np.sqrt(np.take_along_axis(d2, order, axis=1))
    weight = np.where(np.isfinite(dist), 1.0 / (dist + EPS), 0.0)
    r = np.asarray(fratio, np.float64)[order]                      # (q, kk, K)
    wsum = weight.sum(axis=1)[:, None]
    wv = np.einsum("qk,qkc->qc", weight, r)
    cb = np.asarray(cbar, np.float64)[None, :]
    den = wsum + lam
    value = (wv + lam * cb) / np.where(den > 0, den, 1.0)
    value = np.where(den > 0, value, cb)           # no evidence: the best constant, as knn_core does
    cols = np.argmin(value, axis=1)
    return cols.astype(np.int64)


# -- hyperparameter rule ------------------------------------------------------------------------------------------

def prefer_smallest(inner_scores: Sequence[float], nodes: Sequence[float], tol: float = SETTING_TOL) -> int:
    """Index of the setting to use: among settings whose inner ratio is within tol of the best, the one with the fewest
    total nodes (then the lower inner ratio, then the lower index). Inner rows only; never fresh views."""
    s = np.asarray(inner_scores, np.float64)
    nd = np.asarray(nodes, np.float64)
    best = float(s.min())
    eligible = np.flatnonzero(s <= best + tol)
    return int(min(eligible, key=lambda i: (nd[i], s[i], i)))


def pooled_ratio(cost: Any, sah: Any) -> float:
    return float(np.sum(np.asarray(cost, np.float64)) / np.sum(np.asarray(sah, np.float64)))


# -- fresh held-out cap directions (copied from idea 201's rbf_core) ----------------------------------------------

def check_fresh_leak(fresh_dirs: Any, known_dirs: Any, old_cap_dirs: Any, guard_deg: float, gap_deg: float) -> Dict[str, float]:
    """Raises ValueError if a fresh direction is closer than guard_deg to any training or dense direction, or closer
    than gap_deg to an old cap direction (188's cap or idea 201's fresh directions) or to another fresh direction."""
    fresh = unit_rows(fresh_dirs)
    to_known = float(min_angle_deg(fresh, known_dirs).min())
    to_cap = float(min_angle_deg(fresh, old_cap_dirs).min())
    if len(fresh) > 1:
        dots = fresh @ fresh.T
        np.fill_diagonal(dots, -1.0)
        to_fresh = float(np.degrees(np.arccos(np.clip(dots.max(), -1.0, 1.0))))
    else:
        to_fresh = math.inf
    if to_known < guard_deg - 1e-9:
        raise ValueError(f"leak: a fresh direction is {to_known:.4f} degrees from a training or dense direction, "
                         f"below the guard {guard_deg:.4f}")
    if to_cap < gap_deg - 1e-9:
        raise ValueError(f"a fresh direction is {to_cap:.4f} degrees from an old cap direction, below {gap_deg}")
    if to_fresh < gap_deg - 1e-9:
        raise ValueError(f"two fresh directions are {to_fresh:.4f} degrees apart, below {gap_deg}")
    return {"closest_known_deg": to_known, "closest_old_cap_deg": to_cap, "closest_fresh_deg": to_fresh}


def split_fresh_cap_directions(count: int, old_cap_dirs: Any, known_dirs: Any, guard_deg: float, gap_deg: float,
                               seed: int, cap_unit_y: float = 0.7, max_tries: int = 200000) -> np.ndarray:
    """New unit directions inside the held-out top-down cap (unit y > cap_unit_y). Each keeps at least gap_deg to every
    old cap direction and to the directions drawn so far, and at least guard_deg to every training or dense direction.
    Seeded; the only random draws are in this function."""
    rng = np.random.default_rng(int(seed))
    old = unit_rows(old_cap_dirs)
    known = unit_rows(known_dirs)
    cos_gap = math.cos(math.radians(gap_deg))
    cos_guard = math.cos(math.radians(guard_deg))
    accepted = np.zeros((0, 3), np.float64)
    tries = 0
    while len(accepted) < count:
        tries += 1
        if tries > max_tries:
            raise RuntimeError(f"could not place {count} fresh cap directions in {max_tries} tries")
        v = rng.normal(size=3)
        v = v / np.linalg.norm(v)
        if v[1] <= cap_unit_y:
            continue
        if (old @ v).max() > cos_gap:
            continue
        if (known @ v).max() > cos_guard:
            continue
        if len(accepted) and (accepted @ v).max() > cos_gap:
            continue
        accepted = np.vstack([accepted, v])
    return accepted


# -- idea 201's radial basis reference (copied forward pass, numpy) -----------------------------------------------

def rbf_pick(params: Dict[str, np.ndarray], X: Any, keep: Sequence[int]) -> np.ndarray:
    """Idea 201's picker as a fixed reference: softmax over centres of -(angle/wa)^2 - ((logr - logr_k)/wr)^2, the
    blend of the centre cost vectors, argmin over the kept planes (ties to the lowest plane id)."""
    x = np.asarray(X, np.float32)
    d = (x[:, :3] / np.maximum(np.linalg.norm(x[:, :3], axis=1, keepdims=True), 1e-12)).astype(np.float32)
    dirs = np.asarray(params["dirs"], np.float32)
    u = dirs / np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    dot = d @ u.T
    chord = np.sqrt(np.maximum(np.float32(2.0) - np.float32(2.0) * dot, np.float32(1e-12))).astype(np.float32)
    ang = (np.float32(2.0) * np.arcsin(np.minimum(chord * np.float32(0.5), np.float32(1.0)))).astype(np.float32)
    wa = np.asarray(params["wa"], np.float32)[None, :]
    wr = np.asarray(params["wr"], np.float32)[None, :]
    lw = -((ang / wa) ** 2) - (((x[:, 3:4] - np.asarray(params["logr"], np.float32)[None, :]) / wr) ** 2)
    lw = lw - lw.max(axis=1, keepdims=True)
    w = np.exp(lw).astype(np.float32)
    w = w / w.sum(axis=1, keepdims=True)
    y = (w @ np.asarray(params["cost"], np.float32)).astype(np.float32)
    best = np.argmin(y, axis=1)
    return np.asarray(keep, np.int64)[best]


def write_pick_csv(path: Any, picks: Sequence[int]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("query,pick\n")
        for i, p in enumerate(picks):
            fh.write(f"{i},{int(p)}\n")


def write_rerank_table(path: Any, stored_dir: Any, stored_logr: Any, stored_plane: Any, plane_axis: Any,
                       plane_offset: Any, fixed_plane: int) -> int:
    """Stored-view table for the native re-rank arm, little-endian: 8 bytes b'NX207RRK'; u32 stored rows, u32 planes
    (153, indexed by plane id), i32 fixed plane; f32 dir[rows*3] (unit); f32 logr[rows]; i32 label plane[rows];
    i32 axis[planes]; f32 offset[planes]. Returns the file size."""
    sd = np.asarray(stored_dir, np.float32)
    n = len(sd)
    with open(path, "wb") as fh:
        fh.write(RERANK_MAGIC)
        np.array([n, len(plane_axis)], "<u4").tofile(fh)
        np.array([int(fixed_plane)], "<i4").tofile(fh)
        np.ascontiguousarray(sd, "<f4").tofile(fh)
        np.ascontiguousarray(stored_logr, "<f4").tofile(fh)
        np.ascontiguousarray(stored_plane, "<i4").tofile(fh)
        np.ascontiguousarray(plane_axis, "<i4").tofile(fh)
        np.ascontiguousarray(plane_offset, "<f4").tofile(fh)
    return int(Path(path).stat().st_size)
