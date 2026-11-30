"""Idea 238 (copy of winner 232) -- pure helpers for exact 3D cell frustum culling and a per-view stop level.

Reuses cells_core from idea 230 read-only. Because idea 232 keeps every cell inside the view frustum (exact box test
only, no cached or learned cell mask), the policy carries all-1s cell masks in the zone cache and a 1-leaf RF mask so
x230::DecidePolicy executes exact frustum culling + per-view stop level without masking out any in-frustum cell.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Sequence

import numpy as np

_PARENT_SCRIPTS = Path(__file__).resolve().parents[2] / "230_splat_cells_view_stop" / "scripts"
if str(_PARENT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_PARENT_SCRIPTS))

import cells_core as CC  # noqa: E402


def all_ones_mask(cells: int) -> np.ndarray:
    """Packed (1, 64) uint64 mask with bits 0..cells-1 set to 1."""
    c = int(cells)
    if c <= 0 or c > CC.MASK_BITS:
        raise ValueError(f"cells must be in 1..{CC.MASK_BITS}, got {cells}")
    raw = np.ones((1, c), dtype=bool)
    return CC.pack_mask(raw)


def identity_rf(cells: int) -> Dict[str, np.ndarray]:
    """Trivial 1-tree, 1-leaf RF whose leaf mask keeps every cell 0..cells-1."""
    return {
        "roots": np.array([0], dtype=np.int32),
        "feature": np.array([-1], dtype=np.int32),
        "thr": np.array([0.0], dtype=np.float32),
        "left": np.array([-1], dtype=np.int32),
        "right": np.array([-1], dtype=np.int32),
        "leaf_row": np.array([0], dtype=np.int32),
        "leaf_mask": all_ones_mask(cells),
    }


def dummy_gbt(cells: int) -> Dict[str, np.ndarray]:
    """Trivial 1-tree, 1-leaf GBT placeholder (mask_model is always 0)."""
    return {
        "roots": np.array([0], dtype=np.int32),
        "feature": np.array([-1], dtype=np.int32),
        "thr": np.array([0.0], dtype=np.float32),
        "left": np.array([-1], dtype=np.int32),
        "right": np.array([-1], dtype=np.int32),
        "value": np.array([1.0], dtype=np.float32),
        "prior": np.zeros(int(cells), dtype=np.float32),
    }


def _cache_hit(cache_keys: np.ndarray, query_keys: np.ndarray) -> tuple:
    ck = np.asarray(cache_keys, dtype=np.uint32)
    qk = np.asarray(query_keys, dtype=np.uint32)
    if ck.size == 0:
        return np.zeros(qk.shape, dtype=np.int64), np.zeros(qk.shape, dtype=bool)
    idx = np.searchsorted(ck, qk)
    safe = np.minimum(idx, ck.size - 1)
    hit = (idx < ck.size) & (ck[safe] == qk)
    return safe, hit


def build_level_cache(keys: Any, rungs: Any, *, cells: int, zone_ring: int, az_bins: int, min_views: int,
                      extra_rungs: int) -> Dict[str, Any]:
    """Sorted zone cache holding per-zone safe rungs and all-1s cell masks."""
    ks = np.asarray(keys, dtype=np.int64).reshape(-1)
    rg = np.asarray(rungs, dtype=np.int64).reshape(-1)
    if ks.size != rg.size:
        raise ValueError("keys and rungs must have the same length")
    ones = all_ones_mask(cells)[0]
    out_keys = []
    out_rungs = []
    out_own = []
    out_zone = []
    for k in sorted(set(int(v) for v in ks)):
        n_own = int(np.count_nonzero(ks == k))
        sel = np.isin(ks, np.fromiter(CC.zone_set(k, zone_ring, az_bins), dtype=np.int64))
        n_zone = int(np.count_nonzero(sel))
        if n_own < 1 or n_zone < int(min_views):
            continue
        out_keys.append(k)
        out_rungs.append(max(0, int(rg[sel].min()) - int(extra_rungs)))
        out_own.append(n_own)
        out_zone.append(n_zone)
    n = len(out_keys)
    masks = np.repeat(ones[None, :], n, axis=0) if n else np.zeros((0, CC.MASK_WORDS), dtype=np.uint64)
    return {
        "keys": np.asarray(out_keys, dtype=np.uint32),
        "rungs": np.asarray(out_rungs, dtype=np.int32),
        "masks": masks,
        "own": out_own,
        "zone": out_zone,
    }


def pick_level_cache(train_keys: Any, train_rungs: Any, calib_keys: Any, calib_rungs: Any, *, cells: int,
                     zone_rings: Sequence[int], az_bins: int, min_views: int,
                     extra_choices: Sequence[int]) -> Dict[str, Any]:
    """Pick (zone_ring, extra_rungs) on calib views only: clean (no hitting calib view above L*), then highest
    calib hit rate, then loosest mean rung on hitting calib views (tie-breaking toward larger zone_ring)."""
    ca_keys = np.asarray(calib_keys, dtype=np.uint32).reshape(-1)
    ca_rungs = np.asarray(calib_rungs, dtype=np.int64).reshape(-1)
    if ca_keys.size != ca_rungs.size or ca_keys.size == 0:
        raise ValueError("calib_keys and calib_rungs must be non-empty and have matching lengths")

    cands = []
    for zr in [int(z) for z in zone_rings]:
        base_cache = build_level_cache(train_keys, train_rungs, cells=cells, zone_ring=zr, az_bins=az_bins,
                                       min_views=min_views, extra_rungs=0)
        idx, hit = _cache_hit(base_cache["keys"], ca_keys)
        hits = np.nonzero(hit)[0]
        if hits.size:
            raw_rungs = np.asarray(base_cache["rungs"], dtype=np.int64)[idx[hits]]
            extra = int(CC.pick_cache_extra_rungs(raw_rungs, ca_rungs[hits], extra_choices))
            final_rungs = np.maximum(raw_rungs - extra, 0)
            overshoot = int(np.count_nonzero(final_rungs > ca_rungs[hits]))
            mean_rung = float(np.mean(final_rungs))
        else:
            extra = int(min(extra_choices))
            overshoot = 0
            mean_rung = -1.0
        final_cache = build_level_cache(train_keys, train_rungs, cells=cells, zone_ring=zr, az_bins=az_bins,
                                        min_views=min_views, extra_rungs=extra)
        hit_rate = float(hits.size) / float(ca_keys.size)
        cands.append({
            "zone_ring": zr,
            "extra_rungs": extra,
            "cache": final_cache,
            "calib_hit_rate": hit_rate,
            "calib_clean": overshoot == 0,
            "overshoot": overshoot,
            "mean_rung": mean_rung,
        })

    best = max(cands, key=lambda c: (int(c["calib_clean"]), -int(c["overshoot"]), float(c["calib_hit_rate"]),
                                     float(c["mean_rung"]), int(c["zone_ring"])))
    return best


def verify_all_ones_policy(policy_path: Path, cells: int) -> Dict[str, Any]:
    """Read back a written policy file and verify it cannot mask out any cell inside the frustum."""
    pol = CC.read_policy(str(policy_path))
    want = all_ones_mask(cells)[0]
    cm = np.asarray(pol["cache_mask"], dtype=np.uint64)
    lm = np.asarray(pol["rf"]["leaf_mask"], dtype=np.uint64)
    cache_ok = cm.shape[0] == 0 or bool(np.all(cm == want[None, :]))
    rf_ok = lm.shape[0] >= 1 and bool(np.all(lm == want[None, :]))
    ok = (int(pol["mask_model"]) == 0 and int(pol["both_extra_rungs"]) == 0 and cache_ok and rf_ok)
    if not ok:
        raise ValueError(f"policy {policy_path} is not an all-1s frustum-only policy")
    return {"entries": int(cm.shape[0]), "rf_leaves": int(lm.shape[0]), "mask_model": int(pol["mask_model"]),
            "both_extra_rungs": int(pol["both_extra_rungs"]), "all_ones_ok": True}
