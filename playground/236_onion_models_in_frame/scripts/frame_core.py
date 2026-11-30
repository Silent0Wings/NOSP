"""Idea 236 -- pure helpers for the onion models timed inside a frame (numpy and the standard library only; no tool,
no GPU, no random draws). Winner 231's onion_core is imported by path (read only).

  strip_entries, strip_problems        the miss file: winner 231's onion file with no entries and nothing else changed
  pair_problems                        validity line 6: the miss and read frames of every (view, repeat, pair)
  pair_cost                            per view ratio of the miss frame to the read frame, and the median model time
  zone_table                           per zone: model then written, counted pairs, rungs
  replay_problems                      a replay of the pictures and routes against winner 231's quality rows
  gate_row                             the reported line against const_best (In force: reported only, no criterion)
  cost_row                             the cost of a miss against a limit, reported only
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

_PARENT_231 = Path(__file__).resolve().parents[2] / "231_splat_single_onion_cache" / "scripts"
if str(_PARENT_231) not in sys.path:
    sys.path.insert(0, str(_PARENT_231))

import onion_core as OC  # noqa: E402  (winner 231's helpers, read only; they import idea 230's cells_core by path)

ENTRY_FIELDS = ("key", "tag", "rung", "mask")
GATE_OPTIONS = ("A", "B", "C", "D")
ROUTE_MODEL = OC.ROUTES["model"]
ROUTE_WRITTEN = OC.ROUTES["written"]


# -- small helpers -----------------------------------------------------------------------------------------------------

def _int(v: Any) -> int:
    """An integer from a number or a numeric text (CSV cells arrive as text)."""
    return int(float(v))


def _float(v: Any) -> float:
    """A float from a number or a numeric text."""
    return float(v)


def _route_code(v: Any) -> int:
    """A route as its number (ROUTES of onion_core). Accepts the number, its text, or the route name."""
    if isinstance(v, str):
        s = v.strip()
        if s in OC.ROUTES:
            return int(OC.ROUTES[s])
        return int(float(s))
    return int(round(float(v)))


def _at_most(x: Any, limit: float) -> bool:
    """True when x is a finite number at or below limit (a missing or NaN value is not a pass)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return False
    return v == v and v not in (float("inf"), float("-inf")) and v <= float(limit)


def _same(a: Any, b: Any) -> bool:
    """Equal values: arrays by shape and content, everything else by ==."""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        aa = np.asarray(a)
        bb = np.asarray(b)
        return aa.shape == bb.shape and bool(np.array_equal(aa, bb))
    return bool(a == b)


# -- the miss file (plan 2.1, validity lines 8 and 9) -------------------------------------------------------------------

def strip_entries(onion: Mapping[str, Any]) -> Dict[str, Any]:
    """A copy of the onion dict with no entries: key and tag and rung empty, mask of shape (0, 64). Every other key is
    kept as it is, so the domain, the ladder, the probes, the flags and the layer 2 mask stay the same."""
    out = dict(onion)
    out["key"] = np.zeros(0, dtype=np.uint32)
    out["tag"] = np.zeros(0, dtype=np.int32)
    out["rung"] = np.zeros(0, dtype=np.int32)
    out["mask"] = np.zeros((0, OC.MASK_WORDS), dtype=np.uint64)
    return out


def strip_problems(onion: Mapping[str, Any], miss: Mapping[str, Any]) -> List[str]:
    """The texts of every way the miss file differs from the onion file, other than its entries. Empty when the miss
    file has no entries and every other key equals the onion file's."""
    out: List[str] = []
    if any(np.asarray(miss[k]).size != 0 for k in ENTRY_FIELDS):
        out.append("the miss file holds entries")
    for k in sorted(set(onion) | set(miss)):
        if k in ENTRY_FIELDS:
            continue
        if k not in miss:
            out.append(f"the miss file lacks {k}")
        elif k not in onion:
            out.append(f"the miss file has an extra {k}")
        elif not _same(onion[k], miss[k]):
            out.append(f"{k} differs from the onion file")
    return out


# -- validity line 6: the pairs of timed frames -------------------------------------------------------------------------

def pair_problems(timing_rows: Sequence[Mapping[str, Any]], pairs: Sequence[Mapping[str, Any]],
                  entries_in_miss_file: int) -> List[str]:
    """The texts of every broken check of validity line 6 (plan 1.6): for each (view, repeat) and each pair, the miss
    frame is on route model with model time above 0 and no full store, the read frame runs after it on route written
    with no model time, the same rung, cells and tile keys, and both have used_after equal to the miss file's entry
    count plus 1. Each broken check gives one text."""
    want_used = int(entries_in_miss_file) + 1
    out: List[str] = []
    by_key: Dict[tuple, Dict[str, Mapping[str, Any]]] = {}
    for r in timing_rows:
        key = (_int(r["view_id"]), _int(r["repeat"]))
        by_key.setdefault(key, {}).setdefault(str(r["arm"]), r)
    for pair in pairs:
        name = str(pair["name"])
        m_arm = str(pair["miss"])
        r_arm = str(pair["read"])
        for (vid, rep), arms in sorted(by_key.items()):
            tag = f"view {vid} repeat {rep} pair {name}"
            miss = arms.get(m_arm)
            read = arms.get(r_arm)
            if miss is None or read is None:
                out.append(f"{tag}: a frame of the pair is missing")
                continue
            if _int(miss["order_pos"]) >= _int(read["order_pos"]):
                out.append(f"{tag}: the read frame did not run after the miss frame")
            if _route_code(miss["route"]) != ROUTE_MODEL:
                out.append(f"{tag}: the miss frame is not on route model")
            if not _float(miss["model_ns"]) > 0.0:
                out.append(f"{tag}: the miss frame has no model time")
            if _int(miss["store_full"]) != 0:
                out.append(f"{tag}: the miss frame found the store full")
            if _route_code(read["route"]) != ROUTE_WRITTEN:
                out.append(f"{tag}: the read frame is not on route written")
            if _float(read["model_ns"]) != 0.0:
                out.append(f"{tag}: the read frame ran a model")
            if _int(read["rung"]) != _int(miss["rung"]):
                out.append(f"{tag}: the read frame has another rung")
            if _int(read["cells_kept"]) != _int(miss["cells_kept"]):
                out.append(f"{tag}: the read frame keeps other cells")
            if _int(read["tile_keys"]) != _int(miss["tile_keys"]):
                out.append(f"{tag}: the read frame has other tile keys")
            if _int(miss["used_after"]) != want_used:
                out.append(f"{tag}: the miss frame's used_after is not {want_used}")
            if _int(read["used_after"]) != want_used:
                out.append(f"{tag}: the read frame's used_after is not {want_used}")
    return out


# -- costs (plan 2.4) ---------------------------------------------------------------------------------------------------

def _per_view_median(rows: Sequence[Mapping[str, Any]], arm: str, field: str, warm: int) -> Dict[int, float]:
    """The median of one field per view over the counted repeats (repeat at or above warm) of one arm."""
    acc: Dict[int, List[float]] = {}
    for r in rows:
        if str(r["arm"]) != arm or _int(r["repeat"]) < warm:
            continue
        acc.setdefault(_int(r["view_id"]), []).append(_float(r[field]))
    return {v: float(np.median(vals)) for v, vals in acc.items()}


def pair_cost(timing_rows: Sequence[Mapping[str, Any]], miss_arm: str, read_arm: str,
              warm_repeats: int) -> Dict[str, Any]:
    """The cost of a miss against its read: per view (sorted by view id, only views with both arms) the ratio of the
    median total_ns of the miss frame to the median of the read frame, the difference in milliseconds, and the median
    model_ns of the counted miss frames in milliseconds."""
    warm = int(warm_repeats)
    tm = _per_view_median(timing_rows, miss_arm, "total_ns", warm)
    tr = _per_view_median(timing_rows, read_arm, "total_ns", warm)
    views = sorted(set(tm) & set(tr))
    ratios = [tm[v] / tr[v] if tr[v] > 0.0 else float("nan") for v in views]
    diff_ms = [(tm[v] - tr[v]) / 1.0e6 for v in views]
    model_vals = [_float(r["model_ns"]) for r in timing_rows
                  if str(r["arm"]) == miss_arm and _int(r["repeat"]) >= warm]
    model_ms = float(np.median(model_vals)) / 1.0e6 if model_vals else float("nan")
    return {"ratios": ratios, "diff_ms": diff_ms, "model_ms_median": model_ms}


def zone_table(timing_rows: Sequence[Mapping[str, Any]], zkey_of: Any, pair: Mapping[str, Any],
               warm_repeats: int) -> List[Dict[str, Any]]:
    """One row per zone key (sorted), over the counted repeats of the pair's two arms: the timed views in the zone,
    the counted pairs (a miss and a read of the same view and repeat), the miss frames on route model, the read frames
    on route written, the rung range, and model_then_written (1 when every counted pair is model then written).
    zkey_of maps a view id to its zone key: a callable, or a mapping."""
    warm = int(warm_repeats)
    m_arm = str(pair["miss"])
    r_arm = str(pair["read"])
    zones: Dict[int, Dict[str, Any]] = {}
    for r in timing_rows:
        arm = str(r["arm"])
        if arm not in (m_arm, r_arm) or _int(r["repeat"]) < warm:
            continue
        vid = _int(r["view_id"])
        zk = int(zkey_of(vid)) if callable(zkey_of) else int(zkey_of[vid])
        ent = zones.setdefault(zk, {"views": set(), "miss_keys": set(), "read_keys": set(), "miss_model": 0,
                                    "read_written": 0, "rungs": []})
        ent["views"].add(vid)
        ent["rungs"].append(_int(r["rung"]))
        rep = _int(r["repeat"])
        if arm == m_arm:
            ent["miss_keys"].add((vid, rep))
            if _route_code(r["route"]) == ROUTE_MODEL:
                ent["miss_model"] += 1
        else:
            ent["read_keys"].add((vid, rep))
            if _route_code(r["route"]) == ROUTE_WRITTEN:
                ent["read_written"] += 1
    out: List[Dict[str, Any]] = []
    for zk in sorted(zones):
        ent = zones[zk]
        pairs_n = len(ent["miss_keys"] & ent["read_keys"])
        mtw = pairs_n > 0 and ent["miss_model"] == pairs_n and ent["read_written"] == pairs_n
        out.append({"zkey": zk, "views": len(ent["views"]), "pairs": pairs_n,
                    "miss_model": int(ent["miss_model"]), "read_written": int(ent["read_written"]),
                    "rung_min": min(ent["rungs"]), "rung_max": max(ent["rungs"]),
                    "model_then_written": 1 if mtw else 0})
    return out


# -- replay against winner 231 (plan 1.6, validity line 4) --------------------------------------------------------------

def replay_problems(new_rows: Sequence[Mapping[str, Any]], old_rows: Sequence[Mapping[str, Any]],
                    arms: Sequence[str], tol_db: float) -> List[str]:
    """The texts of every replay row that differs from winner 231's quality row of the same view and arm: psnr_vs_full
    to within tol_db (two NaN values are equal), and for arm onion the route and the rung."""
    old = {(_int(r["view_id"]), str(r["arm"])): r for r in old_rows}
    wanted = set(str(a) for a in arms)
    tol = float(tol_db)
    out: List[str] = []
    for r in new_rows:
        arm = str(r["arm"])
        if arm not in wanted:
            continue
        vid = _int(r["view_id"])
        tag = f"view {vid} arm {arm}"
        o = old.get((vid, arm))
        if o is None:
            out.append(f"{tag}: no row in the winner's quality file")
            continue
        a = _float(r["psnr_vs_full"])
        b = _float(o["psnr_vs_full"])
        if math.isnan(a) or math.isnan(b):
            if not (math.isnan(a) and math.isnan(b)):
                out.append(f"{tag}: one PSNR is not a number")
        elif abs(a - b) > tol:
            out.append(f"{tag}: PSNR differs by {abs(a - b):.3g} dB")
        if arm == "onion":
            if _route_code(r["route"]) != _route_code(o["route"]):
                out.append(f"{tag}: the route differs from the winner's")
            if _int(r["rung"]) != _int(o["rung"]):
                out.append(f"{tag}: the rung differs from the winner's")
    return out


# -- reported lines (In force: reported only) ---------------------------------------------------------------------------

def gate_row(scene: str, option: str, ratio_median: Any, ratio_hi: Any, psnrs: Sequence[Any], limit: float,
             level_db: float) -> Dict[str, Any]:
    """One scene's reported line of miss_trees against const_best. The two ratio flags are 1 when the median ratio and
    the upper end of its 95 % range are at or below limit. all_views_at_level is 1 when every judged view is at
    level_db or more against the full sort. counted is 0 for option A (reported only, the In force paragraph of the
    plan), so no line here is a pass or a fail of any arm."""
    opt = str(option)
    if opt not in GATE_OPTIONS:
        raise ValueError(f"the gate option is one of {GATE_OPTIONS}: {option!r}")
    vals = [float(v) for v in np.asarray(psnrs, dtype=np.float64).reshape(-1)]
    finite = [v for v in vals if v == v]
    at_level = bool(vals) and bool(OC.CC.STOP.all_at_level(vals, float(level_db)))
    return {
        "scene": str(scene),
        "option": opt,
        "counted": 0 if opt == "A" else 1,
        "ratio_median": float(ratio_median),
        "ratio_hi": float(ratio_hi),
        "limit": float(limit),
        "median_ratio_vs_const_ok": 1 if _at_most(ratio_median, limit) else 0,
        "ci_upper_vs_const_ok": 1 if _at_most(ratio_hi, limit) else 0,
        "all_views_at_level": 1 if at_level else 0,
        "views": len(vals),
        "worst_db": min(finite) if finite else float("nan"),
        "median_db": float(np.median(finite)) if finite else float("nan"),
        "level_db": float(level_db),
    }


def cost_row(pair: str, ratios: Sequence[Any], hi: Any, limit: float) -> Dict[str, Any]:
    """The reported cost line of a miss against its read: the median of the per view ratios, the upper end hi of its
    95 % range (computed by the caller), and ok = 1 when both are at or below limit. Reported only."""
    arr = np.asarray(ratios, dtype=np.float64).reshape(-1)
    med = float(np.median(arr)) if arr.size else float("nan")
    ok = _at_most(med, limit) and _at_most(hi, limit)
    return {"pair": str(pair), "ratio_median": med, "ratio_hi": float(hi), "limit": float(limit),
            "ok": 1 if ok else 0}
