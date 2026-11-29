"""Idea 230 -- pure helpers for splat cells and a per-view stop level (numpy and the standard library only; no tool,
no GPU; files are read and written only by the policy and oracle functions at the end).

  key_parts, zone_set                 the camera zone key of 3.4 and its neighbour zones (2.3)
  needed, dilate, kept_share          the needed cells of a view, their neighbours, the kept splat share
  loosest_rung, lstar_log10           the truth of a view: the loosest passing rung and its crossing level (2.2)
  rung_of                             the rung of a predicted level (3.4)
  build_cache                         the stored answer per zone: cell mask and rung (2.3)
  mask_misses                         the calibration proxy of a mask on a calib view (2.5)
  pick_mask_setting                   the mask setting rule of 2.5
  pick_level_margin, pick_cache_extra_rungs, pick_tau, pick_mask_family
                                      the other calibration rules of 2.5
  pack_mask, unpack_mask              the 64-word mask of 3.4
  write_policy, read_policy           the policy file of 3.4 (little endian; write returns the sha256)
  write_oracle, read_oracle           the oracle file of 3.4
  reference_decide                    numpy twin of the C++ Decide (3.4), for the parity checks
  arm_gate_rows                       the judged arms' gate rows, via idea 220's gate_row
"""
from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_REF_SCRIPTS = Path(__file__).resolve().parents[2] / "220_opacity_stop_real_scenes" / "scripts"
if str(_REF_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_REF_SCRIPTS))

import stop_core as STOP  # noqa: E402  (idea 220's helpers, read only; it imports idea 219's scene_core)

POLICY_MAGIC = 2301
ORACLE_MAGIC = 2302
POLICY_VERSION = 1
MASK_WORDS = 64
MASK_BITS = 64 * MASK_WORDS
HEAD_LEN = 16
PAR_LEN = 8
MAX_LADDER = 8
VIEW_FEATURES = 8
MASK_INPUTS = 14
JUDGED_ARMS = ("cells", "level", "both")
ARM_KINDS = ("fixed", "frustum", "cells", "level", "both", "both_model", "oracle_both")


# -- zone keys -----------------------------------------------------------------------------------------------------

def key_parts(key: int) -> Tuple[int, int, int, int]:
    """(azimuth bin, elevation bin, distance bin as stored, direction bin) of a 32-bit zone key (3.4 packing).
    The distance bin is the stored value (the signed log bin plus 128), not the signed bin."""
    k = int(key)
    if not 0 <= k < 2 ** 32:
        raise ValueError(f"a zone key is a 32-bit unsigned number: {key!r}")
    return k & 0xFF, (k >> 8) & 0xFF, (k >> 16) & 0xFF, (k >> 24) & 0xFF


def _make_key(az: int, el: int, di: int, dr: int) -> int:
    """The 32-bit zone key from its four bins (3.4 packing)."""
    return int(az) | (int(el) << 8) | (int(di) << 16) | (int(dr) << 24)


def zone_set(key: int, ring: int, az_bins: int) -> List[int]:
    """The zones a key stands for: the key itself at ring 0; with ring 1 its 9 zones (azimuth and elevation bin
    each plus or minus 1, same distance and direction bin). The azimuth wraps, the elevation does not. Sorted."""
    az, el, di, dr = key_parts(key)
    ring = int(ring)
    if ring < 0:
        raise ValueError("the zone ring must be 0 or more")
    if not 0 <= az < int(az_bins):
        raise ValueError(f"azimuth bin {az} is outside 0..{int(az_bins) - 1}")
    out = set()
    for da in range(-ring, ring + 1):
        for de in range(-ring, ring + 1):
            e = el + de
            if 0 <= e <= 255:
                out.add(_make_key((az + da) % int(az_bins), e, di, dr))
    return sorted(out)


# -- needed cells ----------------------------------------------------------------------------------------------------

def needed(cellmax: Any, eps: float) -> np.ndarray:
    """Bool array, same shape as cellmax: True where a cell's largest contribution is above eps."""
    return np.asarray(cellmax, dtype=np.float64) > float(eps)


def _any_neighbour_rows(rows: np.ndarray, nbr_start: np.ndarray, nbr: np.ndarray) -> np.ndarray:
    """For each row (a view's cells), True at a cell when any of its neighbour cells is True in that row."""
    out = np.zeros_like(rows)
    for r in range(rows.shape[0]):
        vals = rows[r][nbr].astype(np.int64)
        cs = np.concatenate(([0], np.cumsum(vals)))
        out[r] = (cs[nbr_start[1:]] - cs[nbr_start[:-1]]) > 0
    return out


def dilate(mask: Any, nbr_start: Any, nbr: Any, rings: int) -> np.ndarray:
    """The mask grown by `rings` rings of neighbour cells (CSR neighbour lists from 2.1). Works on (cells,) or
    (views, cells) bool arrays and returns the same shape."""
    m = np.asarray(mask, dtype=bool)
    cells = m.shape[-1]
    ns = np.asarray(nbr_start, dtype=np.int64).reshape(-1)
    nb = np.asarray(nbr, dtype=np.int64).reshape(-1)
    if ns.size != cells + 1 or int(ns[-1]) != nb.size or (nb.size and (nb.min() < 0 or nb.max() >= cells)):
        raise ValueError("the neighbour lists do not fit the cells")
    rows = m.reshape(-1, cells).copy()
    for _ in range(int(rings)):
        rows = rows | _any_neighbour_rows(rows, ns, nb)
    return rows.reshape(m.shape)


def kept_share(keep: Any, cell_splats: Any) -> np.ndarray:
    """Per view, the share of all splats that lie in the kept cells. keep: (views, cells) bool."""
    kp = np.asarray(keep, dtype=bool)
    cs = np.asarray(cell_splats, dtype=np.float64).reshape(-1)
    total = float(cs.sum())
    if not total > 0.0:
        raise ValueError("the cells hold no splats")
    return (kp * cs).sum(axis=1) / total


# -- truth of a view -------------------------------------------------------------------------------------------------

def loosest_rung(psnr: Any, level_db: float, slack_db: float) -> np.ndarray:
    """Per view (row), the largest rung r such that every rung 0..r is at level_db + slack_db or more.
    -1 when rung 0 itself is under the bar. A NaN rung is under the bar. A rung above a failing one is not counted."""
    p = np.asarray(psnr, dtype=np.float64)
    if p.ndim != 2:
        raise ValueError("psnr must be a (views, rungs) table")
    ok = p >= float(level_db) + float(slack_db)
    run = np.logical_and.accumulate(ok, axis=1)
    return run.sum(axis=1).astype(np.int64) - 1


def lstar_log10(psnr: Any, ladder: Any, level_db: float, slack_db: float) -> np.ndarray:
    """Per view, log10 of the level where the PSNR crosses level_db + slack_db: straight-line interpolation in
    (log10 level, PSNR) between the loosest passing rung and the next one. Clipped to the ladder's ends: a view
    with no passing rung gives log10 of the first rung, one that passes the last rung gives log10 of the last."""
    p = np.asarray(psnr, dtype=np.float64)
    lad = np.asarray(ladder, dtype=np.float64).reshape(-1)
    if p.ndim != 2 or p.shape[1] != lad.size or lad.size < 1:
        raise ValueError("psnr must be (views, rungs) with one column per ladder rung")
    if np.any(lad <= 0.0) or (lad.size > 1 and np.any(np.diff(lad) <= 0.0)):
        raise ValueError("the ladder must be positive and ascending")
    lg = np.log10(lad)
    thr = float(level_db) + float(slack_db)
    rung = loosest_rung(p, level_db, slack_db)
    out = np.empty(p.shape[0], dtype=np.float64)
    for v in range(p.shape[0]):
        r = int(rung[v])
        if r < 0:
            out[v] = lg[0]
        elif r >= lad.size - 1:
            out[v] = lg[-1]
        else:
            y0 = float(p[v, r])
            y1 = float(p[v, r + 1])
            if not math.isfinite(y1):
                out[v] = lg[r]
            else:
                out[v] = lg[r] + (y0 - thr) * (lg[r + 1] - lg[r]) / (y0 - y1)
    return out


def rung_of(pred: Any, ladder: Any, margin: float) -> np.ndarray:
    """The largest rung r with log10(ladder[r]) <= pred - margin, at least 0 (3.4). Any shape in, same shape out."""
    lg = np.log10(np.asarray(ladder, dtype=np.float64).reshape(-1))
    thr = np.asarray(pred, dtype=np.float64) - float(margin)
    count = np.sum(lg <= thr[..., None], axis=-1)
    return np.maximum(count - 1, 0).astype(np.int64)


# -- the cache -------------------------------------------------------------------------------------------------------

def build_cache(keys: Any, need: Any, rungs: Any, *, zone_ring: int, cell_ring: int, nbr_start: Any, nbr: Any,
                az_bins: int, min_views: int, extra_rungs: int) -> dict:
    """The stored answer per zone (2.3). keys: (views,) zone keys of the train views; need: (views, cells) bool;
    rungs: (views,) the truth rung L* of each train view. An entry exists for every key with at least one train view
    of its own and at least min_views train views in its zone set. Its mask is the OR of the needed cells of the zone
    set's views, dilated by cell_ring rings; its rung is the smallest L* of those views minus extra_rungs, at 0 or more.
    Returns sorted 'keys' (uint32), 'rungs' (int32), 'masks' (uint64 (entries, 64): the packed words the policy file
    stores, as pack_mask gives them) and 'own' and 'zone' view counts (lists)."""
    ks = np.asarray(keys, dtype=np.int64).reshape(-1)
    nd = np.asarray(need, dtype=bool)
    rg = np.asarray(rungs, dtype=np.int64).reshape(-1)
    if nd.ndim != 2 or nd.shape[0] != ks.size or rg.size != ks.size:
        raise ValueError("keys, need and rungs must describe the same views")
    out_keys: List[int] = []
    out_rungs: List[int] = []
    out_masks: List[np.ndarray] = []
    out_own: List[int] = []
    out_zone: List[int] = []
    for k in sorted(set(int(v) for v in ks)):
        n_own = int(np.count_nonzero(ks == k))
        sel = np.isin(ks, np.fromiter(zone_set(k, zone_ring, az_bins), dtype=np.int64))
        n_zone = int(np.count_nonzero(sel))
        if n_own < 1 or n_zone < int(min_views):
            continue
        mask = dilate(nd[sel].any(axis=0), nbr_start, nbr, cell_ring)
        out_keys.append(k)
        out_rungs.append(max(0, int(rg[sel].min()) - int(extra_rungs)))
        out_masks.append(mask)
        out_own.append(n_own)
        out_zone.append(n_zone)
    masks = pack_mask(np.stack(out_masks)) if out_masks else np.zeros((0, MASK_WORDS), dtype=np.uint64)
    return {"keys": np.asarray(out_keys, dtype=np.uint32),
            "rungs": np.asarray(out_rungs, dtype=np.int32),
            "masks": masks, "own": out_own, "zone": out_zone}


# -- calibration rules (2.5) -----------------------------------------------------------------------------------------

def mask_misses(keep: Any, cellmax: Any, eps: float) -> Tuple[np.ndarray, np.ndarray]:
    """Per calib view: missed = the needed cells the mask skips; worst = the largest cellmax among the skipped cells
    (0 when it skips none). keep and cellmax are (views, cells)."""
    kp = np.asarray(keep, dtype=bool)
    cm = np.asarray(cellmax, dtype=np.float64)
    if kp.shape != cm.shape or kp.ndim != 2:
        raise ValueError("keep and cellmax must have the same (views, cells) shape")
    skipped = ~kp
    missed = np.count_nonzero(skipped & needed(cm, eps), axis=1).astype(np.int64)
    if cm.shape[1] == 0:
        return missed, np.zeros(cm.shape[0], dtype=np.float64)
    worst = np.where(skipped, cm, 0.0).max(axis=1)
    return missed, worst


def _worst_max(c: Dict[str, Any]) -> float:
    """The largest 'worst' value of a candidate (0 when it has none)."""
    return max([float(w) for w in np.asarray(c["worst"]).reshape(-1)] or [0.0])


def pick_mask_setting(candidates: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The mask setting rule of 2.5. Each candidate is a dict with 'setting' (any value), 'missed' (per calib view
    that hits: the missed cell counts, an array), 'worst' (per calib view: the largest skipped cellmax, an array) and
    'kept_share' (mean kept splat share, a float). Other keys (for example 'hits') are carried along.
    A clean candidate misses nothing on every such view; among clean ones the smallest kept_share wins. When none is
    clean, the one with the smallest largest 'worst' wins. Ties keep the earlier candidate.
    Returns a copy of the chosen candidate with 'calibration_clean' (bool) and 'worst_max' (float) added."""
    if not candidates:
        raise ValueError("no mask candidates")
    clean = [c for c in candidates if all(int(m) == 0 for m in np.asarray(c["missed"]).reshape(-1))]
    if clean:
        best = min(clean, key=lambda c: float(c["kept_share"]))
    else:
        best = min(candidates, key=_worst_max)
    out = dict(best)
    out["calibration_clean"] = bool(clean)
    out["worst_max"] = _worst_max(best)
    return out


def pick_level_margin(pred: Any, true_rung: Any, ladder: Any, grid: Sequence[float], extra: float) -> float:
    """level_margin (2.5): the smallest grid value for which no calib view gets a rung above its L*, plus extra.
    When no grid value does, the largest grid value plus extra (the most cautious choice)."""
    p = np.asarray(pred, dtype=np.float64)
    t = np.asarray(true_rung, dtype=np.int64)
    values = sorted(float(g) for g in grid)
    for m in values:
        if not np.any(rung_of(p, ladder, m) > t):
            return round(m + float(extra), 10)
    return round(values[-1] + float(extra), 10)


def pick_cache_extra_rungs(cache_rung: Any, true_rung: Any, choices: Sequence[int]) -> int:
    """cache_extra_rungs (2.5): the smallest e in choices for which no hitting calib view gets a rung above its L*.
    cache_rung is the zone-set rung before the extra rungs are taken off (as build_cache uses it). When none
    passes, the largest choice."""
    cr = np.asarray(cache_rung, dtype=np.int64).reshape(-1)
    t = np.asarray(true_rung, dtype=np.int64).reshape(-1)
    opts = sorted(int(c) for c in choices)
    if not opts:
        raise ValueError("no extra-rung choices")
    for e in opts:
        if not np.any(np.maximum(cr - e, 0) > t):
            return e
    return opts[-1]


def pick_tau(scores: Any, need: Any, in_frustum: Any, grid: Sequence[float]) -> Tuple[float, bool]:
    """gbt_tau (2.5): half of the largest grid value at which no needed cell is missed on any calib view (a cell is
    kept at score >= value and inside the frustum). None clean: (0.01, False)."""
    s = np.asarray(scores, dtype=np.float64)
    nd = np.asarray(need, dtype=bool)
    fr = np.asarray(in_frustum, dtype=bool)
    for g in sorted((float(x) for x in grid), reverse=True):
        keep = (s >= g) & fr
        if not np.any(np.count_nonzero(nd & ~keep, axis=1)):
            return g / 2.0, True
    return 0.01, False


def pick_const_best(psnr_table: Any, calib_db: float) -> int:
    """The best constant rung of a scene (decision 397): the LARGEST rung r at which every calibration view has PSNR
    >= calib_db. psnr_table is (calib views, rungs). A NaN counts as failing. Rung 0 failing on any view raises
    ValueError: the constant is not fair there, and the flow stops INCOMPLETE."""
    p = np.asarray(psnr_table, dtype=np.float64)
    if p.ndim != 2 or p.shape[0] == 0 or p.shape[1] == 0:
        raise ValueError("psnr_table must be (calib views, rungs) with at least one view and one rung")
    ok = np.all(p >= float(calib_db), axis=0)  # a NaN compares False: it fails
    if not bool(ok[0]):
        raise ValueError("rung 0 (the stop guard level) is under the calibration bar on a calib view")
    return int(np.nonzero(ok)[0].max())


def pick_mask_family(rf: Dict[str, Any], gbt: Dict[str, Any]) -> str:
    """'rf_union' or 'gbt_cell' (2.5). Each dict holds 'clean', 'kept_share' (mean kept splat share), 'pre_blend_ms'
    (the scene's measured pre-blend time, from the truth log) and 'infer_ms' (the measured inference). Cost =
    kept_share x pre_blend_ms + infer_ms. A clean family beats one that is not clean; a tie goes to rf_union."""
    def cost(f: Dict[str, Any]) -> float:
        return float(f["kept_share"]) * float(f["pre_blend_ms"]) + float(f["infer_ms"])
    rf_ok = bool(rf["clean"])
    gbt_ok = bool(gbt["clean"])
    if rf_ok != gbt_ok:
        return "rf_union" if rf_ok else "gbt_cell"
    return "gbt_cell" if cost(gbt) < cost(rf) else "rf_union"


# -- mask words ------------------------------------------------------------------------------------------------------

def pack_mask(mask: Any) -> np.ndarray:
    """Bool masks as 64 uint64 words each: (..., cells) -> (..., 64). Bit c is word c // 64, bit c % 64; unused
    bits are 0. A 1-D mask of up to 4096 cells gives shape (64,); a (views, cells) table gives (views, 64)."""
    m = np.asarray(mask, dtype=bool)
    if m.ndim == 0:
        raise ValueError("a mask needs at least one axis (the cells)")
    cells = int(m.shape[-1])
    if cells > MASK_BITS:
        raise ValueError(f"a mask holds at most {MASK_BITS} cells: {cells}")
    lead = m.shape[:-1]
    rows = int(np.prod(lead)) if lead else 1
    bits = np.zeros((rows, MASK_BITS), dtype=np.uint8)
    bits[:, :cells] = m.reshape(rows, cells)
    packed = np.packbits(bits.reshape(rows * MASK_WORDS, 64), axis=1, bitorder="little")
    words = np.ascontiguousarray(packed).view("<u8").reshape(rows, MASK_WORDS).astype(np.uint64)
    return words.reshape(lead + (MASK_WORDS,))


def unpack_mask(words: Any, cells: int) -> np.ndarray:
    """The first `cells` bits of mask words as bool: (..., 64) -> (..., cells). The inverse of pack_mask; a single
    64-word mask gives shape (cells,), a (rows, 64) table gives (rows, cells)."""
    w = np.asarray(words).astype("<u8")
    if w.ndim == 0 or w.shape[-1] != MASK_WORDS:
        raise ValueError(f"a mask is {MASK_WORDS} words: last axis {w.shape[-1] if w.ndim else 'missing'}")
    cells = int(cells)
    if not 0 <= cells <= MASK_BITS:
        raise ValueError(f"cells must be 0..{MASK_BITS}: {cells}")
    lead = w.shape[:-1]
    rows = int(np.prod(lead)) if lead else 1
    raw = np.ascontiguousarray(w.reshape(rows, MASK_WORDS)).view(np.uint8).reshape(rows, MASK_WORDS * 8)
    bits = np.unpackbits(raw, axis=1, bitorder="little")[:, :cells]
    return bits.reshape(lead + (cells,)).astype(bool)


# -- policy and oracle files (3.4) -----------------------------------------------------------------------------------

def _vec(x: Any, dtype: str, cols: int = 0) -> np.ndarray:
    """An array of one dtype, flat, or (rows, cols) when cols is given."""
    a = np.asarray(x, dtype=dtype)
    return a.reshape(-1, cols) if cols else a.reshape(-1)


def _check_tree(name: str, roots: np.ndarray, feature: np.ndarray, thr: np.ndarray, left: np.ndarray,
                right: np.ndarray, n_features: int) -> None:
    """A flat tree: equal lengths, roots inside, split features inside, children later than their parent."""
    n = feature.size
    if thr.size != n or left.size != n or right.size != n:
        raise ValueError(f"{name}: feature, thr, left and right differ in length")
    if roots.size and (int(roots.min()) < 0 or int(roots.max()) >= n):
        raise ValueError(f"{name}: a root is outside the node list")
    for i in range(n):
        f = int(feature[i])
        if f == -1:
            continue
        if not 0 <= f < int(n_features):
            raise ValueError(f"{name}: node {i} splits on feature {f}, outside 0..{int(n_features) - 1}")
        for c in (int(left[i]), int(right[i])):
            if not i < c < n:
                raise ValueError(f"{name}: child {c} of node {i} is not a later node")


def _policy_bytes(p: Dict[str, Any]) -> bytes:
    """The policy file's bytes (3.4). Every array is written little endian, in the order of the layout."""
    cells = int(p["cells"])
    if not 1 <= cells <= MASK_BITS:
        raise ValueError(f"cells must be 1..{MASK_BITS}: {cells}")
    ladder = _vec(p["ladder"], "<f4")
    n_lad = ladder.size
    if not 1 <= n_lad <= MAX_LADDER:
        raise ValueError(f"the ladder holds 1..{MAX_LADDER} rungs: {n_lad}")
    if n_lad > 1 and np.any(np.diff(ladder.astype(np.float64)) <= 0.0):
        raise ValueError("the ladder must be ascending")
    ckey = _vec(p["cache_key"], "<u4")
    crung = _vec(p["cache_rung"], "<i4")
    cmask = _vec(p["cache_mask"], "<u8", MASK_WORDS)
    n = ckey.size
    if crung.size != n or cmask.shape[0] != n:
        raise ValueError("cache_key, cache_rung and cache_mask differ in length")
    if n > 1 and np.any(np.diff(ckey.astype(np.int64)) <= 0):
        raise ValueError("cache keys must be strictly ascending")
    mask_model = int(p["mask_model"])
    lvl_mode = int(p["lvl_mode"])
    if mask_model not in (0, 1) or lvl_mode not in (0, 1):
        raise ValueError("mask_model and lvl_mode are 0 or 1")

    rf = p["rf"]
    rf_roots = _vec(rf["roots"], "<i4")
    rf_feat = _vec(rf["feature"], "<i4")
    rf_thr = _vec(rf["thr"], "<f4")
    rf_left = _vec(rf["left"], "<i4")
    rf_right = _vec(rf["right"], "<i4")
    rf_leaf_row = _vec(rf["leaf_row"], "<i4")
    rf_leaf_mask = _vec(rf["leaf_mask"], "<u8", MASK_WORDS)
    _check_tree("rf", rf_roots, rf_feat, rf_thr, rf_left, rf_right, VIEW_FEATURES)
    if rf_leaf_row.size != rf_feat.size:
        raise ValueError("rf: leaf_row must have one entry per node")
    leaves = rf_leaf_mask.shape[0]
    is_leaf = rf_feat == -1
    if np.any(rf_leaf_row[is_leaf] < 0) or np.any(rf_leaf_row[is_leaf] >= leaves) or np.any(rf_leaf_row[~is_leaf] != -1):
        raise ValueError("rf: leaf_row must name a mask row at each leaf and -1 at each split")

    g = p["gbt"]
    g_roots = _vec(g["roots"], "<i4")
    g_feat = _vec(g["feature"], "<i4")
    g_thr = _vec(g["thr"], "<f4")
    g_left = _vec(g["left"], "<i4")
    g_right = _vec(g["right"], "<i4")
    g_value = _vec(g["value"], "<f4")
    g_prior = _vec(g.get("prior", np.zeros(cells)), "<f4")
    _check_tree("gbt", g_roots, g_feat, g_thr, g_left, g_right, MASK_INPUTS)
    if g_value.size != g_feat.size or g_prior.size != cells:
        raise ValueError("gbt: value must have one entry per node and prior one per cell")

    lv = p["lvl"]
    l_roots = _vec(lv["roots"], "<i4")
    l_feat = _vec(lv["feature"], "<i4")
    l_thr = _vec(lv["thr"], "<f4")
    l_left = _vec(lv["left"], "<i4")
    l_right = _vec(lv["right"], "<i4")
    l_value = _vec(lv["value"], "<f4")
    _check_tree("lvl", l_roots, l_feat, l_thr, l_left, l_right, VIEW_FEATURES)
    if l_value.size != l_feat.size:
        raise ValueError("lvl: value must have one entry per node")

    head = np.array([POLICY_MAGIC, POLICY_VERSION, cells, MASK_WORDS, n_lad, n, mask_model,
                     rf_roots.size, rf_feat.size, leaves, g_roots.size, g_feat.size, lvl_mode,
                     l_roots.size, l_feat.size, int(p["both_extra_rungs"])], dtype="<i4")
    par = np.array([float(p["az_step_deg"]), float(p["el_step_deg"]), float(p["dist_log_step"]),
                    float(p["off_axis_deg"]), float(p["level_margin"]), float(p["gbt_tau"]), 0.0, 0.0],
                   dtype="<f4")
    ladder_pad = np.zeros(MAX_LADDER, dtype="<f4")
    ladder_pad[:n_lad] = ladder
    parts = [head, par, ladder_pad, ckey, crung, cmask,
             rf_roots, rf_feat, rf_thr, rf_left, rf_right, rf_leaf_row, rf_leaf_mask,
             g_roots, g_feat, g_thr, g_left, g_right, g_value, g_prior,
             l_roots, l_feat, l_thr, l_left, l_right, l_value]
    return b"".join(np.ascontiguousarray(a).tobytes() for a in parts)


def write_policy(path: Any, policy: Dict[str, Any]) -> str:
    """Write the policy file (3.4) and return its sha256 (hex)."""
    data = _policy_bytes(policy)
    Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _take(buf: bytes, pos: int, dtype: str, count: int) -> Tuple[np.ndarray, int]:
    """The next `count` items of a dtype from buf at pos, and the new position."""
    dt = np.dtype(dtype)
    count = int(count)
    if count < 0:
        raise ValueError("a negative count in the file")
    nbytes = dt.itemsize * count
    if pos + nbytes > len(buf):
        raise ValueError("the file is shorter than its head says")
    if count == 0:
        return np.zeros(0, dtype=dt), pos
    return np.frombuffer(buf, dtype=dt, count=count, offset=pos).copy(), pos + nbytes


def read_policy(path: Any) -> Dict[str, Any]:
    """Read a policy file written by write_policy. Checks the magic, the version, the sizes and the trees."""
    buf = Path(path).read_bytes()
    head, pos = _take(buf, 0, "<i4", HEAD_LEN)
    if int(head[0]) != POLICY_MAGIC or int(head[1]) != POLICY_VERSION or int(head[3]) != MASK_WORDS:
        raise ValueError("not a policy file of this version")
    cells, n_lad, n = int(head[2]), int(head[4]), int(head[5])
    if not 1 <= cells <= MASK_BITS or not 1 <= n_lad <= MAX_LADDER or n < 0:
        raise ValueError("the policy head holds a size out of range")
    mask_model, lvl_mode = int(head[6]), int(head[12])
    if mask_model not in (0, 1) or lvl_mode not in (0, 1):
        raise ValueError("mask_model and lvl_mode are 0 or 1")
    par, pos = _take(buf, pos, "<f4", PAR_LEN)
    ladder_pad, pos = _take(buf, pos, "<f4", MAX_LADDER)
    ckey, pos = _take(buf, pos, "<u4", n)
    crung, pos = _take(buf, pos, "<i4", n)
    cmask, pos = _take(buf, pos, "<u8", n * MASK_WORDS)
    rf_roots, pos = _take(buf, pos, "<i4", head[7])
    rf_feat, pos = _take(buf, pos, "<i4", head[8])
    rf_thr, pos = _take(buf, pos, "<f4", head[8])
    rf_left, pos = _take(buf, pos, "<i4", head[8])
    rf_right, pos = _take(buf, pos, "<i4", head[8])
    rf_leaf_row, pos = _take(buf, pos, "<i4", head[8])
    rf_leaf_mask, pos = _take(buf, pos, "<u8", int(head[9]) * MASK_WORDS)
    g_roots, pos = _take(buf, pos, "<i4", head[10])
    g_feat, pos = _take(buf, pos, "<i4", head[11])
    g_thr, pos = _take(buf, pos, "<f4", head[11])
    g_left, pos = _take(buf, pos, "<i4", head[11])
    g_right, pos = _take(buf, pos, "<i4", head[11])
    g_value, pos = _take(buf, pos, "<f4", head[11])
    g_prior, pos = _take(buf, pos, "<f4", cells)
    l_roots, pos = _take(buf, pos, "<i4", head[13])
    l_feat, pos = _take(buf, pos, "<i4", head[14])
    l_thr, pos = _take(buf, pos, "<f4", head[14])
    l_left, pos = _take(buf, pos, "<i4", head[14])
    l_right, pos = _take(buf, pos, "<i4", head[14])
    l_value, pos = _take(buf, pos, "<f4", head[14])
    if pos != len(buf):
        raise ValueError("the file is longer than its head says")
    _check_tree("rf", rf_roots, rf_feat, rf_thr, rf_left, rf_right, VIEW_FEATURES)
    _check_tree("gbt", g_roots, g_feat, g_thr, g_left, g_right, MASK_INPUTS)
    _check_tree("lvl", l_roots, l_feat, l_thr, l_left, l_right, VIEW_FEATURES)
    return {
        "cells": cells,
        "az_step_deg": float(par[0]), "el_step_deg": float(par[1]), "dist_log_step": float(par[2]),
        "off_axis_deg": float(par[3]), "level_margin": float(par[4]), "gbt_tau": float(par[5]),
        "ladder": ladder_pad[:n_lad].copy(),
        "both_extra_rungs": int(head[15]),
        "mask_model": mask_model, "lvl_mode": lvl_mode,
        "cache_key": ckey, "cache_rung": crung, "cache_mask": cmask.reshape(n, MASK_WORDS),
        "rf": {"roots": rf_roots, "feature": rf_feat, "thr": rf_thr, "left": rf_left, "right": rf_right,
               "leaf_row": rf_leaf_row, "leaf_mask": rf_leaf_mask.reshape(-1, MASK_WORDS)},
        "gbt": {"roots": g_roots, "feature": g_feat, "thr": g_thr, "left": g_left, "right": g_right,
                "value": g_value, "prior": g_prior},
        "lvl": {"roots": l_roots, "feature": l_feat, "thr": l_thr, "left": l_left, "right": l_right,
                "value": l_value},
    }


def write_oracle(path: Any, view_ids: Any, rungs: Any, masks: Any) -> None:
    """Write the oracle file (3.4). view_ids must be strictly ascending. masks: (views, cells) bool, packed here,
    or (views, 64) uint64 words already."""
    ids = _vec(view_ids, "<i8")
    rg = _vec(rungs, "<i4")
    m = np.asarray(masks)
    if ids.size and np.any(np.diff(ids) <= 0):
        raise ValueError("oracle view ids must be strictly ascending")
    if rg.size != ids.size:
        raise ValueError("one rung per oracle view")
    if m.ndim == 2 and m.dtype == bool:
        words = np.stack([pack_mask(r) for r in m]) if ids.size else np.zeros((0, MASK_WORDS), dtype="<u8")
    else:
        words = _vec(m, "<u8", MASK_WORDS)
    if words.shape[0] != ids.size:
        raise ValueError("one mask per oracle view")
    head = np.array([ORACLE_MAGIC, ids.size, MASK_WORDS, 0], dtype="<i4")
    data = b"".join([head.tobytes(), ids.tobytes(), rg.tobytes(), np.ascontiguousarray(words).tobytes()])
    Path(path).write_bytes(data)


def read_oracle(path: Any) -> Dict[str, Any]:
    """Read an oracle file: 'view_ids' (int64), 'rungs' (int32), 'masks' (uint64, (views, 64))."""
    buf = Path(path).read_bytes()
    head, pos = _take(buf, 0, "<i4", 4)
    if int(head[0]) != ORACLE_MAGIC or int(head[2]) != MASK_WORDS or int(head[3]) != 0:
        raise ValueError("not an oracle file of this version")
    v = int(head[1])
    ids, pos = _take(buf, pos, "<i8", v)
    rg, pos = _take(buf, pos, "<i4", v)
    words, pos = _take(buf, pos, "<u8", v * MASK_WORDS)
    if pos != len(buf):
        raise ValueError("the oracle file is longer than its head says")
    if v > 1 and np.any(np.diff(ids) <= 0):
        raise ValueError("oracle view ids must be strictly ascending")
    return {"view_ids": ids, "rungs": rg, "masks": words.reshape(v, MASK_WORDS)}


# -- the numpy twin of Decide (3.4) -----------------------------------------------------------------------------------

def _walk(tree: Dict[str, Any], root: int, x: np.ndarray) -> int:
    """The leaf node a flat tree reaches from root: x[feature] <= threshold goes left."""
    feat = np.asarray(tree["feature"])
    thr = np.asarray(tree["thr"])
    left = np.asarray(tree["left"])
    right = np.asarray(tree["right"])
    node = int(root)
    while int(feat[node]) >= 0:
        node = int(left[node]) if float(x[int(feat[node])]) <= float(thr[node]) else int(right[node])
    return node


def _lookup(policy: Dict[str, Any], key: int) -> int:
    """The entry index of a zone key in the sorted cache keys, or -1 (a binary search, as the tool does)."""
    keys = np.asarray(policy["cache_key"], dtype=np.int64).reshape(-1)
    idx = int(np.searchsorted(keys, int(key)))
    if idx < keys.size and int(keys[idx]) == int(key):
        return idx
    return -1


def _level_pred(policy: Dict[str, Any], x: np.ndarray) -> float:
    """The level prediction of the policy's level trees: the mean of the leaves (lvl_mode 0) or their sum (1)."""
    lv = policy["lvl"]
    roots = np.asarray(lv["roots"]).reshape(-1)
    if roots.size == 0:
        raise ValueError("the policy holds no level trees")
    vals = [float(np.asarray(lv["value"])[_walk(lv, int(r), x)]) for r in roots]
    total = sum(vals)
    return total / len(vals) if int(policy["lvl_mode"]) == 0 else total


def _model_mask(policy: Dict[str, Any], x: np.ndarray, score_gbt: Any, cells: int) -> np.ndarray:
    """The fall-back mask of a miss: rf_union (mask_model 0, the OR of the reached leaves) or gbt_cell (mask_model 1,
    the cells whose score is at least gbt_tau; the scores come from the caller)."""
    if int(policy["mask_model"]) == 0:
        rf = policy["rf"]
        leaf_mask = np.asarray(rf["leaf_mask"], dtype=np.uint64).reshape(-1, MASK_WORDS)
        out = np.zeros(MASK_WORDS, dtype=np.uint64)
        for r in np.asarray(rf["roots"]).reshape(-1):
            row = int(np.asarray(rf["leaf_row"])[_walk(rf, int(r), x)])
            if row < 0:
                raise ValueError("a forest walk ended at a split")
            out |= leaf_mask[row]
        return unpack_mask(out, cells)
    if score_gbt is None:
        raise ValueError("mask_model 1 needs the boosted-tree scores of the cells")
    s = np.asarray(score_gbt, dtype=np.float64).reshape(-1)
    return s >= float(policy["gbt_tau"])


def _level_stop(ladder: np.ndarray, rung: int) -> float:
    """Level(rung): the remaining-light level of a ladder rung."""
    if not 0 <= int(rung) < ladder.size:
        raise ValueError(f"rung {rung} is outside the ladder")
    return float(ladder[int(rung)])


def reference_decide(policy: Dict[str, Any], key: int, f: Any, score_gbt: Any, in_frustum: Any, kind: str, *,
                     fixed_stop: float = 0.03, oracle: Any = None, view_id: Any = None) -> Dict[str, Any]:
    """The decision table of 3.4 for one view, in numpy, for the parity checks with the C++ Decide.
    kind: one of ARM_KINDS (fixed, frustum, cells, level, both, both_model, oracle_both).
    f: the 8 view features; score_gbt: the (cells,) boosted scores when mask_model is 1, else None;
    in_frustum: (cells,) bool; oracle: dict view id -> (rung, (cells,) bool mask), used by oracle_both only.
    Returns keep (bool (cells,)), useCells, stopT, rung, hit (1 hit, 0 miss or model only, -1 no lookup) and
    cellsKept (the kept cells; all cells for an arm that uses no mask)."""
    if kind not in ARM_KINDS:
        raise ValueError(f"unknown arm kind: {kind!r}")
    cells = int(policy["cells"])
    fr = np.asarray(in_frustum, dtype=bool).reshape(-1)
    if fr.size != cells:
        raise ValueError("in_frustum must hold one bit per cell")
    x = np.asarray(f, dtype=np.float32).reshape(-1)
    if x.size != VIEW_FEATURES:
        raise ValueError(f"the view has {VIEW_FEATURES} features: {x.size}")
    ladder = np.asarray(policy["ladder"], dtype=np.float32).reshape(-1)
    margin = float(policy["level_margin"])
    extra = int(policy["both_extra_rungs"])
    ones = np.ones(cells, dtype=bool)
    keep, use_cells, stop, rung, hit = ones, False, float(fixed_stop), -1, -1

    if kind == "frustum":
        keep, use_cells = fr.copy(), True
    elif kind == "oracle_both":
        row = oracle.get(int(view_id)) if (oracle is not None and view_id is not None) else None
        if row is None:
            rung, keep = 0, ones.copy()
        else:
            rung, keep = int(row[0]), np.asarray(row[1], dtype=bool).reshape(-1)
        use_cells, stop = True, _level_stop(ladder, rung)
    elif kind in ("cells", "level", "both", "both_model"):
        idx = -1 if kind == "both_model" else _lookup(policy, key)
        hit = 1 if idx >= 0 else 0
        if kind in ("cells", "both", "both_model"):
            if idx >= 0:
                mask = unpack_mask(np.asarray(policy["cache_mask"])[idx], cells)
            else:
                mask = _model_mask(policy, x, score_gbt, cells)
            keep, use_cells = mask & fr, True
        if kind in ("level", "both", "both_model"):
            if idx >= 0:
                rung = int(np.asarray(policy["cache_rung"])[idx])
            else:
                rung = int(rung_of(_level_pred(policy, x), ladder, margin))
            if kind != "level":
                rung = max(0, rung - extra)
            stop = _level_stop(ladder, rung)
    return {"keep": keep, "useCells": use_cells, "stopT": stop, "rung": rung, "hit": hit,
            "cellsKept": int(np.count_nonzero(keep))}


# -- the gate rows (220's gate_row for the judged arms) --------------------------------------------------------------

def arm_gate_rows(unit: str, judged: Dict[str, Dict[str, Any]], level_db: float,
                  arms: Sequence[str] = JUDGED_ARMS) -> Dict[str, Dict[str, Any]]:
    """One gate row per judged arm of a scene, by idea 220's gate_row. judged: arm name -> {'median_ratio': the
    median per-view frame time ratio against winner 220's arm, 'ci_hi': the upper end of its 95 % range,
    'psnrs': the PSNR of every judged view}. Each arm is judged on its own; a missing arm is an error."""
    out: Dict[str, Dict[str, Any]] = {}
    for arm in arms:
        if arm not in judged:
            raise KeyError(f"no numbers for the judged arm {arm!r}")
        r = judged[arm]
        out[arm] = STOP.gate_row(unit, r["median_ratio"], r["ci_hi"], r["psnrs"], level_db)
    return out
