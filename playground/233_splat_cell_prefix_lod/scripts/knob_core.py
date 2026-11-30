"""Pure helpers for the splat knob ideas (233, 234, 235).

Reads the truth file (magic 2331) written by the C++ tool, picks the knob
settings of each view under an SE budget, and reads and writes the knob
file (magic 2332). numpy and the standard library only. The only file write
is in write_knobs.
"""
from __future__ import annotations

import math
import struct
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

TRUTH_MAGIC = 2331
KNOB_MAGIC = 2332
FORMAT_VERSION = 1
MAX_REGIONS = 64

# Relative slack on the SE budget test inside greedy(). Float sums that are
# equal in exact arithmetic can differ in the last bit, so a move that fits
# exactly is not refused by rounding alone. Only greedy() uses it.
BUDGET_TOL = 1e-12

# Truth header: magic, version, width, height, regionTiles, regions,
# tRungs, capRungs, prefixRungs, recordCount.
_TRUTH_HEADER = struct.Struct("<10I")
# Truth record head: int64 viewId, int32 prefixRung, uint32 walked,
# uint32 survivors, uint64 keys. The se and iters arrays follow.
_TRUTH_RECORD_HEAD = struct.Struct("<qiIIQ")
# Knob header: magic, version, regionTiles, regions, viewCount, reserved.
_KNOB_HEADER = struct.Struct("<6I")


def psnr_of_se(se_total: float, width: int, height: int) -> float:
    """PSNR of a picture whose summed squared error is se_total."""
    se = float(se_total)
    if se <= 0.0:
        return 100.0
    return 10.0 * math.log10(3.0 * width * height / se)


def budget_se(level_db: float, width: int, height: int) -> float:
    """The summed squared error at which the PSNR is exactly level_db."""
    return 3.0 * width * height * 10.0 ** (-float(level_db) / 10.0)


def _array(values: Any, ndim: int, name: str) -> np.ndarray:
    arr = np.ascontiguousarray(np.asarray(values, dtype=np.float64))
    if arr.ndim != ndim:
        raise ValueError("%s must have %d dimensions, got %d" % (name, ndim, arr.ndim))
    return arr


def read_truth(path: str) -> Dict[str, Any]:
    """Parse a truth file (plan 3.5). Raises ValueError on any mismatch."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < _TRUTH_HEADER.size:
        raise ValueError("truth file is shorter than its header")
    (magic, version, width, height, region_tiles, regions,
     t_rungs, c_rungs, p_rungs, record_count) = _TRUTH_HEADER.unpack_from(data, 0)
    if magic != TRUTH_MAGIC:
        raise ValueError("bad truth magic %d" % magic)
    if version != FORMAT_VERSION:
        raise ValueError("bad truth version %d" % version)
    if width < 1 or height < 1 or region_tiles < 1:
        raise ValueError("truth picture size or region size is zero")
    if not (1 <= regions <= MAX_REGIONS):
        raise ValueError("truth regions %d outside 1..%d" % (regions, MAX_REGIONS))
    if t_rungs < 1 or c_rungs < 1 or p_rungs < 1:
        raise ValueError("truth ladder counts must be at least 1")
    if record_count < 1 or record_count % p_rungs != 0:
        raise ValueError("truth record count is not views times prefix rungs")
    n_views = record_count // p_rungs

    off = _TRUTH_HEADER.size
    n_lad = t_rungs + c_rungs + p_rungs
    if len(data) < off + 8 * n_lad:
        raise ValueError("truth file is too short for its ladders")
    lad = np.frombuffer(data, dtype="<f8", count=n_lad, offset=off).astype(np.float64)
    ladder = [float(x) for x in lad[:t_rungs]]
    cap_ladder = [float(x) for x in lad[t_rungs:t_rungs + c_rungs]]
    prefix_ladder = [float(x) for x in lad[t_rungs + c_rungs:]]
    off += 8 * n_lad

    cells = regions * t_rungs * c_rungs
    rec_dtype = np.dtype([
        ("view", "<i8"),
        ("prefix", "<i4"),
        ("walked", "<u4"),
        ("survivors", "<u4"),
        ("keys", "<u8"),
        ("se", "<f8", (cells,)),
        ("iters", "<f8", (cells,)),
    ])
    if len(data) != off + record_count * rec_dtype.itemsize:
        raise ValueError("truth file size does not match its header")

    recs = np.frombuffer(data, dtype=rec_dtype, count=record_count, offset=off)
    recs = recs.reshape(n_views, p_rungs)

    # Records come view by view; prefix rungs run 0, 1, ... inside a view.
    expect_p = np.broadcast_to(np.arange(p_rungs, dtype=np.int64), (n_views, p_rungs))
    if not np.array_equal(recs["prefix"].astype(np.int64), expect_p):
        raise ValueError("truth prefix rungs are not ascending inside a view")
    view = recs["view"].astype(np.int64)
    if not np.all(view == view[:, :1]):
        raise ValueError("records of one view are not stored together")
    view_ids = view[:, 0].copy()
    if len(np.unique(view_ids)) != n_views:
        raise ValueError("a view id appears more than once in the truth file")

    shape = (n_views, p_rungs, regions, t_rungs, c_rungs)
    return {
        "width": int(width),
        "height": int(height),
        "region_tiles": int(region_tiles),
        "regions": int(regions),
        "ladder": ladder,
        "cap_ladder": cap_ladder,
        "prefix_ladder": prefix_ladder,
        "view_ids": view_ids,
        "walked": recs["walked"].astype(np.int64),
        "survivors": recs["survivors"].astype(np.int64),
        "keys": recs["keys"].astype(np.int64),
        "se": recs["se"].astype(np.float64).reshape(shape),
        "iters": recs["iters"].astype(np.float64).reshape(shape),
    }


def greedy(se: Any, cost: Any, budget: float, start: Any) -> np.ndarray:
    """Greedy choice of one option per region under a summed SE budget.

    se and cost are (R, K) arrays; start is (R,) and must fit the budget.
    Repeatedly take the move (region, option) to an option with a strictly
    lower cost than the region's current one, whose SE rise fits what is left
    of the budget. A move whose SE rise is 0 or less is taken first, largest
    cost drop first. Otherwise the move with the largest cost drop per unit
    of SE rise is taken. Ties go to the lower region, then the lower option
    (np.argmax returns the first maximum in row-major order). Stops when no
    move fits. Cost never rises from start.
    """
    se_arr = _array(se, 2, "se")
    cost_arr = _array(cost, 2, "cost")
    if se_arr.shape != cost_arr.shape:
        raise ValueError("se and cost must have the same (R, K) shape")
    n_reg, n_opt = se_arr.shape
    choice = np.asarray(start, dtype=np.int64).reshape(-1).copy()
    if choice.shape[0] != n_reg:
        raise ValueError("start must give one option per region")
    if n_opt < 1 or np.any(choice < 0) or np.any(choice >= n_opt):
        raise ValueError("start option out of range")

    rows = np.arange(n_reg)
    # BUDGET_TOL: a relative slack for float rounding of the sums (see above).
    limit = budget + BUDGET_TOL * abs(budget)
    if float(se_arr[rows, choice].sum()) > limit:
        raise ValueError("start does not fit the budget")

    while True:
        cur_se = se_arr[rows, choice]
        cur_cost = cost_arr[rows, choice]
        spare = limit - float(cur_se.sum())
        rise = se_arr - cur_se[:, None]
        drop = cur_cost[:, None] - cost_arr
        valid = (drop > 0.0) & (rise <= spare)
        if not valid.any():
            break
        zero = valid & (rise <= 0.0)
        if zero.any():
            score = np.where(zero, drop, -np.inf)
        else:
            score = np.where(valid, drop / np.where(valid, rise, 1.0), -np.inf)
        flat = int(np.argmax(score))
        r, k = divmod(flat, n_opt)
        choice[r] = k
    return choice


def pick_uniform(se_rt: Any, iters_rt: Any, budget: float) -> int:
    """The largest rung t whose summed SE fits the budget; -1 when none.

    Every rung is scanned; SE is not assumed to rise with t.
    """
    se = _array(se_rt, 2, "se_rt")
    iters = _array(iters_rt, 2, "iters_rt")
    if se.shape != iters.shape:
        raise ValueError("se_rt and iters_rt must have the same shape")
    sums = se.sum(axis=0)
    best = -1
    for t in range(sums.shape[0]):
        if sums[t] <= budget:
            best = t
    return best


def pick_region_stop(se_rt: Any, iters_rt: Any, budget: float) -> Dict[str, Any]:
    """Per-region stop rung (idea 234). se_rt and iters_rt are (R, T)."""
    se = _array(se_rt, 2, "se_rt")
    iters = _array(iters_rt, 2, "iters_rt")
    if se.shape != iters.shape:
        raise ValueError("se_rt and iters_rt must have the same shape")
    n_reg = se.shape[0]
    rows = np.arange(n_reg)
    uniform = pick_uniform(se, iters, budget)
    if uniform < 0:
        # Nothing fits: rung 0 everywhere. uniform_cost then holds rung 0's cost.
        return {
            "rungs": np.zeros(n_reg, dtype=np.int64),
            "cost": float(iters[:, 0].sum()),
            "se": float(se[:, 0].sum()),
            "uniform_rung": -1,
            "uniform_cost": float(iters[:, 0].sum()),
            "fits": False,
        }
    start = np.full(n_reg, uniform, dtype=np.int64)
    rungs = greedy(se, iters, budget, start)
    return {
        "rungs": rungs,
        "cost": float(iters[rows, rungs].sum()),
        "se": float(se[rows, rungs].sum()),
        "uniform_rung": int(uniform),
        "uniform_cost": float(iters[:, uniform].sum()),
        "fits": True,
    }


def pick_region_cap(se_rtc: Any, iters_rtc: Any, budget: float) -> Dict[str, Any]:
    """One T rung for the view, a cap rung per region (idea 235).

    For every T rung t whose no-cap uniform SE fits, run greedy over the cap
    rungs of each region at t, starting from no cap. Keep the cheapest result
    (ties to the lower t). se_rtc and iters_rtc are (R, T, C); the last cap
    rung is no cap.
    """
    se = _array(se_rtc, 3, "se_rtc")
    iters = _array(iters_rtc, 3, "iters_rtc")
    if se.shape != iters.shape:
        raise ValueError("se_rtc and iters_rtc must have the same shape")
    n_reg, n_t, n_c = se.shape
    rows = np.arange(n_reg)
    no_cap = n_c - 1
    best = None  # type: Any
    for t in range(n_t):
        if se[:, t, no_cap].sum() > budget:
            continue
        start = np.full(n_reg, no_cap, dtype=np.int64)
        caps = greedy(se[:, t, :], iters[:, t, :], budget, start)
        cost = float(iters[rows, t, caps].sum())
        if best is None or cost < best["cost"]:
            best = {
                "rung": t,
                "caps": caps,
                "cost": cost,
                "se": float(se[rows, t, caps].sum()),
                "fits": True,
            }
    if best is None:
        best = {
            "rung": 0,
            "caps": np.full(n_reg, no_cap, dtype=np.int64),
            "cost": float(iters[:, 0, no_cap].sum()),
            "se": float(se[:, 0, no_cap].sum()),
            "fits": False,
        }
    return best


def pick_region_stop_cap(se_rtc: Any, iters_rtc: Any, budget: float) -> Dict[str, Any]:
    """Per-region (T rung, cap rung) pair (idea 235, second table).

    Options per region are all (t, c) pairs flattened, index t * C + c. Start
    from the uniform pick with no cap. se_rtc and iters_rtc are (R, T, C).
    """
    se = _array(se_rtc, 3, "se_rtc")
    iters = _array(iters_rtc, 3, "iters_rtc")
    if se.shape != iters.shape:
        raise ValueError("se_rtc and iters_rtc must have the same shape")
    n_reg, n_t, n_c = se.shape
    rows = np.arange(n_reg)
    no_cap = n_c - 1
    uniform = pick_uniform(se[:, :, no_cap], iters[:, :, no_cap], budget)
    if uniform < 0:
        return {
            "rungs": np.zeros(n_reg, dtype=np.int64),
            "caps": np.full(n_reg, no_cap, dtype=np.int64),
            "cost": float(iters[:, 0, no_cap].sum()),
            "se": float(se[:, 0, no_cap].sum()),
            "fits": False,
        }
    flat_se = se.reshape(n_reg, n_t * n_c)
    flat_cost = iters.reshape(n_reg, n_t * n_c)
    start = np.full(n_reg, uniform * n_c + no_cap, dtype=np.int64)
    choice = greedy(flat_se, flat_cost, budget, start)
    return {
        "rungs": choice // n_c,
        "caps": choice % n_c,
        "cost": float(flat_cost[rows, choice].sum()),
        "se": float(flat_se[rows, choice].sum()),
        "fits": True,
    }


def pick_prefix(se_prtc: Any, iters_prtc: Any, keys_p: Any, walked_p: Any,
                budget: float, w_key: float, w_walk: float) -> Dict[str, Any]:
    """Prefix share and T rung for the view (idea 233).

    se_prtc and iters_prtc are (P, R, T, C); keys_p and walked_p are (P,).
    Every (p, t) with no cap and a summed SE that fits is a candidate with
    cost sum_r iters[p, r, t, no cap] + w_key * keys[p] + w_walk * walked[p].
    The cheapest wins; ties go to the larger p, then the lower t.
    """
    se = _array(se_prtc, 4, "se_prtc")
    iters = _array(iters_prtc, 4, "iters_prtc")
    if se.shape != iters.shape:
        raise ValueError("se_prtc and iters_prtc must have the same shape")
    keys = _array(keys_p, 1, "keys_p")
    walked = _array(walked_p, 1, "walked_p")
    n_p, n_reg, n_t, n_c = se.shape
    if keys.shape[0] != n_p or walked.shape[0] != n_p:
        raise ValueError("keys_p and walked_p need one value per prefix rung")
    no_cap = n_c - 1
    best = None  # type: Any
    for p in range(n_p):
        for t in range(n_t):
            total_se = float(se[p, :, t, no_cap].sum())
            if total_se > budget:
                continue
            cost = (float(iters[p, :, t, no_cap].sum())
                    + w_key * float(keys[p]) + w_walk * float(walked[p]))
            # p runs upward, so an equal cost at a larger p wins; at equal p
            # the lower t was seen first and is kept.
            if best is None or cost < best["cost"] or (cost == best["cost"] and p > best["prefix"]):
                best = {"prefix": p, "rung": t, "cost": cost, "se": total_se, "fits": True}
    if best is None:
        p = n_p - 1
        cost = (float(iters[p, :, 0, no_cap].sum())
                + w_key * float(keys[p]) + w_walk * float(walked[p]))
        best = {"prefix": p, "rung": 0, "cost": cost,
                "se": float(se[p, :, 0, no_cap].sum()), "fits": False}
    return best


def write_knobs(path: str, region_tiles: int, regions: int, rows: Sequence[Tuple[Any, Any, Any, Any]]) -> None:
    """Write a knob file (plan 3.1). rows: (view_id, prefix_frac, stop (R,), cap (R,)).

    Rows are sorted by view id. Duplicate ids, wrong lengths and values out of
    range (as the C++ loader checks them) raise ValueError.
    """
    region_tiles = int(region_tiles)
    regions = int(regions)
    if not (1 <= region_tiles <= MAX_REGIONS):
        raise ValueError("region_tiles outside 1..%d" % MAX_REGIONS)
    if not (1 <= regions <= MAX_REGIONS):
        raise ValueError("regions outside 1..%d" % MAX_REGIONS)

    prepared = []  # type: List[Tuple[int, float, List[float], List[float]]]
    for row in rows:
        view_id, prefix_frac, stop, cap = row
        stop_arr = np.asarray(stop, dtype=np.float64).reshape(-1)
        cap_arr = np.asarray(cap, dtype=np.float64).reshape(-1)
        if stop_arr.shape[0] != regions or cap_arr.shape[0] != regions:
            raise ValueError("view %d: stop and cap need %d values" % (int(view_id), regions))
        pf = float(prefix_frac)
        if not (0.0 < pf <= 1.0):
            raise ValueError("view %d: prefix_frac outside (0, 1]" % int(view_id))
        if np.any(~np.isfinite(stop_arr)) or np.any(stop_arr <= 0.0) or np.any(stop_arr >= 1.0):
            raise ValueError("view %d: stop outside (0, 1)" % int(view_id))
        if np.any(~np.isfinite(cap_arr)) or np.any(cap_arr <= 0.0) or np.any(cap_arr > 1.0):
            raise ValueError("view %d: cap outside (0, 1]" % int(view_id))
        prepared.append((int(view_id), pf, stop_arr.tolist(), cap_arr.tolist()))

    prepared.sort(key=lambda item: item[0])
    for before, after in zip(prepared, prepared[1:]):
        if before[0] == after[0]:
            raise ValueError("duplicate view id %d" % before[0])

    rec = struct.Struct("<qf%df%df" % (regions, regions))
    header = _KNOB_HEADER.pack(KNOB_MAGIC, FORMAT_VERSION, region_tiles, regions, len(prepared), 0)
    with open(path, "wb") as fh:
        fh.write(header)
        for view_id, pf, stop_list, cap_list in prepared:
            fh.write(rec.pack(view_id, pf, *stop_list, *cap_list))


def read_knobs(path: str) -> Dict[str, Any]:
    """Read a knob file written by write_knobs (or the C++ tool)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < _KNOB_HEADER.size:
        raise ValueError("knob file is shorter than its header")
    magic, version, region_tiles, regions, count, _reserved = _KNOB_HEADER.unpack_from(data, 0)
    if magic != KNOB_MAGIC:
        raise ValueError("bad knob magic %d" % magic)
    if version != FORMAT_VERSION:
        raise ValueError("bad knob version %d" % version)
    if not (1 <= region_tiles <= MAX_REGIONS):
        raise ValueError("knob region_tiles outside 1..%d" % MAX_REGIONS)
    if not (1 <= regions <= MAX_REGIONS):
        raise ValueError("knob regions outside 1..%d" % MAX_REGIONS)
    rec = struct.Struct("<qf%df%df" % (regions, regions))
    if len(data) != _KNOB_HEADER.size + count * rec.size:
        raise ValueError("knob file size does not match its view count")

    view_ids = np.zeros(count, dtype=np.int64)
    prefix = np.zeros(count, dtype=np.float64)
    stop = np.zeros((count, regions), dtype=np.float64)
    cap = np.zeros((count, regions), dtype=np.float64)
    prev = None  # type: Any
    for i in range(count):
        vals = rec.unpack_from(data, _KNOB_HEADER.size + i * rec.size)
        if prev is not None and vals[0] <= prev:
            raise ValueError("knob view ids are not strictly ascending")
        prev = vals[0]
        view_ids[i] = vals[0]
        prefix[i] = vals[1]
        stop[i, :] = vals[2:2 + regions]
        cap[i, :] = vals[2 + regions:2 + 2 * regions]
    return {
        "region_tiles": int(region_tiles),
        "regions": int(regions),
        "view_ids": view_ids,
        "prefix": prefix,
        "stop": stop,
        "cap": cap,
    }
