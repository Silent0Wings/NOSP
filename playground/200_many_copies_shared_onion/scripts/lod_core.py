"""Idea 200, second count: a distance-aware zone (level of detail), an inference budget with priority by screen size,
and the pure helpers for the pixel-weighted holes. numpy only; no GPU, nothing trained.

This module does not change copies_core.py: the first count keeps its own replay. With a constant zone (z0 = zmax) the
replay here makes the same decisions as copies_core.replay: tests/test_many_copies.py checks this on toy data, and the
flow's count_budget stage raises StepFailed if its unbudgeted fixed zone 2 run differs from the first count's rows.

Distance-aware zone. The angular zone of a cache entry depends on the distance shell of the object-frame eye:
    zone_deg(d) = clamp(z0 * (d / d0) ** p, z0, zmax),  d in units of the mesh's unit radius.
It is evaluated per SHELL, at the shell's lower edge distance d_low = 2 ** (shell / shells_per_octave). The key is
(shell, elevation band, azimuth cell) with the band and cell counted at that shell's zone; the validity ball of an
entry uses the zone of the entry's own shell, halved.

Inference budget. Per frame at most `budget` network answers. The copies whose lookup missed are ranked by the screen
size of their eye, (1 / d)^2 in units (projected area is proportional to (unit / distance)^2), largest first, ties by
copy index. They are answered in that order: a miss whose key was already answered this frame and whose eye lies in
that answer's ball shares it (no call); otherwise it costs a call while the frame's budget lasts. A miss that is not
answered is served by its held entry if it has one ("stale", with the angle between the held entry's eye and the actual
eye and the number of frames it has been stale), else it is drawn whole ("unculled").

Every lookup of a kept copy ends in exactly one category: 0 fresh held hit, 1 fresh table hit, 2 answered this frame
(its own call or a shared answer), 3 stale served, 4 unculled.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from copies_core import KEY_SHELL_OFFSET, _store, inside_scaled

SHELL_OFF = 16          # statistics arrays index shell + SHELL_OFF
N_SHELL = 64            # shells -16 .. 47
CAT_NAMES = ("fresh_held", "fresh_table", "answered", "stale", "unculled")
RULE = ("fewest shared network calls per frame at S640_T100k1 among the settings whose zone at the nearest occupied "
        "shell is still z0; ties to the smaller zmax")


# -- zone ---------------------------------------------------------------------------------------------------------------

def zone_deg_of_distance(d_units: Any, z0: float, d0: float, p: float, zmax: float) -> np.ndarray:
    """zone_deg(d) = clamp(z0 * (d / d0) ** p, z0, zmax) for distances d in units of the unit radius."""
    d = np.asarray(d_units, np.float64)
    return np.clip(float(z0) * np.power(d / float(d0), float(p)), float(z0), float(zmax))


def zone_of_shell(shell: Any, z0: float, d0: float, p: float, zmax: float, spo: float) -> np.ndarray:
    """The zone of a distance shell: zone_deg at the shell's lower edge, 2 ** (shell / spo) units."""
    s = np.asarray(shell, np.float64)
    d_low = np.power(2.0, s / float(spo))
    return zone_deg_of_distance(d_low, z0, d0, p, zmax)


def lod_keys(eo: np.ndarray, rig: np.ndarray, unit: np.ndarray, z0: float, d0: float, p: float, zmax: float,
             spo: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """For object-frame eyes eo (N, 3): (key int64, shell int64, zone float64, distance in units float64).
    The arithmetic is copies_core.zone_keys with the zone of each row's own shell."""
    d = (np.asarray(eo, np.float64) - np.asarray(rig, np.float64)).astype(np.float32)
    dist = np.maximum(np.sqrt(np.sum(d * d, axis=1)), np.float32(1.0e-12)).astype(np.float64)
    dist_u = dist / np.asarray(unit, np.float64)
    shell = np.floor(np.log2(dist_u) * float(spo)).astype(np.int64)
    zone = zone_of_shell(shell, z0, d0, p, zmax, spo)
    el = np.degrees(np.arcsin(np.clip(d[:, 1] / dist, -1.0, 1.0)))
    az = np.degrees(np.arctan2(d[:, 2], d[:, 0]))
    az = np.where(az < 0.0, az + 360.0, az)
    bands = np.maximum(1, np.rint(180.0 / zone)).astype(np.int64)
    band = np.clip(np.floor((el + 90.0) / 180.0 * bands), 0, bands - 1).astype(np.int64)
    mid = (band + 0.5) / bands * 180.0 - 90.0
    cells = np.maximum(1, np.rint(360.0 * np.cos(np.radians(mid)) / zone)).astype(np.int64)
    cell = np.clip(np.floor(az / 360.0 * cells), 0, cells - 1).astype(np.int64)
    key = ((shell + KEY_SHELL_OFFSET) << 40) | (band << 20) | cell
    return key, shell, zone, dist_u


def inside_z(e: np.ndarray, s: np.ndarray, rig: np.ndarray, zone: np.ndarray, spo: float, scale: float) -> np.ndarray:
    """The validity ball with a zone per row (the entry's own zone): rows (N, 3) -> (N,) bool. Same arithmetic as
    copies_core.inside_vec."""
    a = e - rig
    b = s - rig
    la = np.maximum(np.sqrt(np.einsum("ij,ij->i", a, a)), 1.0e-12)
    lb = np.maximum(np.sqrt(np.einsum("ij,ij->i", b, b)), 1.0e-12)
    cosv = np.clip(np.einsum("ij,ij->i", a, b) / (la * lb), -1.0, 1.0)
    ang = np.degrees(np.arccos(cosv))
    return (ang <= 0.5 * zone * scale) & (np.abs(np.log2(la / lb)) <= 0.5 / spo * scale)


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    la = math.sqrt(sum(x * x for x in a))
    lb = math.sqrt(sum(x * x for x in b))
    if la <= 0.0 or lb <= 0.0:
        return 0.0
    cosv = sum(x * y for x, y in zip(a, b)) / (la * lb)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosv))))


def precompute_keys(eo: np.ndarray, rig: np.ndarray, unit: np.ndarray, z0: float, d0: float, p: float, zmax: float,
                    spo: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """lod_keys for every (frame, copy) of a path: (key, shell, zone, dist_u), each (F, C). Depends on the zone
    parameters and the eyes only, so it is shared by every leave scale and cache model that uses the same zone."""
    F, C, _ = eo.shape
    rig_b = np.broadcast_to(np.asarray(rig, np.float64)[None], (F, C, 3)).reshape(-1, 3)
    unit_b = np.broadcast_to(np.asarray(unit, np.float64)[None], (F, C)).reshape(-1)
    k, s, z, du = lod_keys(np.asarray(eo, np.float64).reshape(-1, 3), rig_b, unit_b, z0, d0, p, zmax, spo)
    return k.reshape(F, C), s.reshape(F, C), z.reshape(F, C), du.reshape(F, C)


# -- budget ranking ------------------------------------------------------------------------------------------------------

def budget_order(screen: Sequence[float], copy_index: Sequence[int]) -> List[int]:
    """Positions of the misses in answer order: largest screen size first, ties by copy index (smaller first)."""
    return sorted(range(len(screen)), key=lambda t: (-float(screen[t]), int(copy_index[t])))


# -- the replay ---------------------------------------------------------------------------------------------------------

def lod_replay(eo: np.ndarray, kept: np.ndarray, cache_of: np.ndarray, rig_arr: np.ndarray, unit_arr: np.ndarray,
               parts_of_cache: np.ndarray, z0: float, d0: float, p: float, zmax: float, spo: float,
               leave_scale: float, budget: Optional[int] = None, capacity: Optional[int] = None,
               record: bool = False, pre: Optional[Tuple[np.ndarray, ...]] = None) -> Dict[str, Any]:
    """Replays one path through one cache model with the distance-aware zone and an optional per-frame budget.

    eo (F, C, 3) object-frame eyes; kept (F, C) bool; cache_of (C,) table per copy; rig_arr (C, 3); unit_arr (C,);
    parts_of_cache (T,); budget None = unbounded (every miss answered, as copies_core); capacity per table (None = all).
    record=True returns the events of every kept lookup: rows (frame, copy, stored frame, stored copy, category), with
    stored frame/copy -1 for unculled lookups."""
    F, C, _ = eo.shape
    rig_arr = np.asarray(rig_arr, np.float64)
    unit_arr = np.asarray(unit_arr, np.float64)
    tables: list = [dict() for _ in range(len(parts_of_cache))]
    cache_py = np.asarray(cache_of, np.int64).tolist()
    rig_t = [(float(r[0]), float(r[1]), float(r[2])) for r in rig_arr]
    h_has = np.zeros(C, bool)
    h_e = np.zeros((C, 3))
    h_f = np.zeros(C, np.int64)
    h_c = np.zeros(C, np.int64)
    h_z = np.zeros(C)
    stale_run = np.zeros(C, np.int64)
    shell_cat = np.zeros((N_SHELL, 5), np.int64)
    cat_tot = np.zeros(5, np.int64)
    calls = np.zeros(F, np.int64)
    misses_pf = np.zeros(F, np.int64)
    kept_total = int(kept.sum())
    lookups = 0
    budget_bad = 0
    identity_bad = 0
    angles: List[float] = []
    runs: List[int] = []
    rec: List[np.ndarray] = []

    def _hold(c: int, ent: Tuple[Any, int, int, float]) -> None:
        h_has[c] = True
        h_e[c] = ent[0]
        h_f[c] = ent[1]
        h_c[c] = ent[2]
        h_z[c] = ent[3]

    for f in range(F):
        idx = np.flatnonzero(kept[f])
        n = int(idx.size)
        if n == 0:
            continue
        lookups += n
        e = eo[f, idx]
        rg = rig_arr[idx]
        un = unit_arr[idx]
        if pre is None:
            key, shell, zone, dist_u = lod_keys(e, rg, un, z0, d0, p, zmax, spo)
        else:  # keys precomputed for the whole path (precompute_keys): the same values, computed once
            key, shell, zone, dist_u = pre[0][f, idx], pre[1][f, idx], pre[2][f, idx], pre[3][f, idx]
        cat = np.full(n, -1, np.int64)
        src_f = np.full(n, -1, np.int64)
        src_c = np.full(n, -1, np.int64)
        hh = np.flatnonzero(h_has[idx])
        if hh.size:
            ci = idx[hh]
            ins = inside_z(e[hh], h_e[ci], rg[hh], h_z[ci], spo, leave_scale)
            pos = hh[ins]
            cpos = idx[pos]
            cat[pos] = 0
            src_f[pos] = h_f[cpos]
            src_c[pos] = h_c[cpos]
        rest = np.flatnonzero(cat < 0)
        misses: list = []
        cs = idx[rest].tolist()
        ks = key[rest].tolist()
        es = [tuple(v) for v in e[rest].tolist()]
        zs = zone[rest].tolist()
        rl = rest.tolist()
        for jj, c in enumerate(cs):
            cid = cache_py[c]
            ent = tables[cid].get(ks[jj])
            if ent is not None and inside_scaled(es[jj], ent[0], rig_t[c], zs[jj], spo, 1.0):
                j = rl[jj]
                cat[j] = 1
                src_f[j] = ent[1]
                src_c[j] = ent[2]
                _hold(c, ent)
            else:
                misses.append((rl[jj], c, cid, ks[jj], es[jj], zs[jj]))
        m = len(misses)
        misses_pf[f] = m
        calls_f = 0
        if m:
            if budget is None:
                order: Any = range(m)
            else:
                dl = dist_u.tolist()
                screen = [1.0 / (dl[t[0]] ** 2) for t in misses]
                order = budget_order(screen, [t[1] for t in misses])
            first: Dict[Tuple[int, int], Any] = {}
            for t in order:
                j, c, cid, k, ej, zj = misses[t]
                ent = first.get((cid, k))
                if ent is not None and inside_scaled(ej, ent[0], rig_t[c], zj, spo, 1.0):
                    cat[j] = 2
                    src_f[j] = ent[1]
                    src_c[j] = ent[2]
                    _hold(c, ent)
                    continue
                if budget is None or calls_f < budget:
                    ent = (ej, f, c, zj)
                    first[(cid, k)] = ent
                    _store(tables[cid], k, ent, capacity)
                    calls_f += 1
                    cat[j] = 2
                    src_f[j] = f
                    src_c[j] = c
                    _hold(c, ent)
                    continue
                if h_has[c]:
                    cat[j] = 3
                    src_f[j] = h_f[c]
                    src_c[j] = h_c[c]
                    stale_run[c] += 1
                    angles.append(angle_deg(h_e[c] - rig_arr[c], np.asarray(ej) - rig_arr[c]))
                    runs.append(int(stale_run[c]))
                else:
                    cat[j] = 4
        calls[f] = calls_f
        if budget is not None and calls_f > budget:
            budget_bad += 1
        fresh = idx[(cat >= 0) & (cat <= 2)]
        stale_run[fresh] = 0
        valid = cat >= 0
        if not bool(valid.all()):
            identity_bad += 1
        cat_tot += np.bincount(cat[valid], minlength=5)[:5]
        sh = np.clip(shell + SHELL_OFF, 0, N_SHELL - 1)
        np.add.at(shell_cat, (sh[valid], cat[valid]), 1)
        if record:
            rec.append(np.stack([np.full(n, f, np.int64), idx.astype(np.int64), src_f, src_c, cat],
                                axis=1).astype(np.int32))
    entries = [len(t) for t in tables]
    parts_l = [int(q) for q in np.asarray(parts_of_cache)]
    bytes_end = sum(nn * ((q + 7) // 8) for nn, q in zip(entries, parts_l))
    out: Dict[str, Any] = {
        "frames": F, "lookups": lookups, "kept_total": kept_total, "cat_tot": cat_tot, "shell_cat": shell_cat,
        "calls_per_frame": calls, "misses_per_frame": misses_pf, "misses": int(misses_pf.sum()),
        "network_calls": int(calls.sum()), "max_calls_per_frame": int(calls.max()) if F else 0,
        "zero_call_frames": int(np.sum(calls == 0)), "budget_violations": budget_bad,
        "identity_violations": identity_bad, "entries_end": int(sum(entries)),
        "cache_bytes_end": int(bytes_end), "stale_angles": np.asarray(angles, np.float64),
        "stale_runs": np.asarray(runs, np.int64),
    }
    if record:
        out["events"] = np.concatenate(rec, axis=0) if rec else np.zeros((0, 5), np.int32)
    return out


# -- pixel weighting and the choice of the distance-aware setting ------------------------------------------------------

def pooled_share(wrong: Sequence[float], vis: Sequence[float]) -> float:
    """Screen-weighted share: sum of wrongly hidden pixels over the sum of visible pixels (large copies weigh more)."""
    tv = float(sum(vis))
    return float(sum(wrong)) / tv if tv > 0 else float("nan")


def mean_share(wrong: Sequence[float], vis: Sequence[float]) -> float:
    """Per-pair mean of wrong / visible (each pair weighs the same)."""
    vals = [w / v for w, v in zip(wrong, vis) if v > 0]
    return float(np.mean(vals)) if vals else float("nan")


def choose_best(rows: Sequence[Dict[str, Any]], nearest_shell: int, z0: float, spo: float) -> Dict[str, Any]:
    """The distance-aware setting: fewest shared network calls per frame over the rows (one scene, shared model), among
    the settings whose zone at the nearest occupied shell is still z0; ties to the smaller zmax, then grid order."""
    agg: Dict[Tuple[float, float, float, float], List[int]] = {}
    order: List[Tuple[float, float, float, float]] = []
    for r in rows:
        key = (float(r["d0"]), float(r["p"]), float(r["zmax"]), float(r["leave_scale"]))
        if key not in agg:
            agg[key] = [0, 0]
            order.append(key)
        agg[key][0] += int(float(r["network_calls"]))
        agg[key][1] += int(float(r["frames"]))
    cands = []
    for i, key in enumerate(order):
        d0, p, zmax, L = key
        z = float(zone_of_shell(nearest_shell, z0, d0, p, zmax, spo))
        if abs(z - float(z0)) > 1e-9:
            continue
        calls = agg[key][0] / float(max(agg[key][1], 1))
        cands.append((calls, zmax, i, key, z))
    if not cands:
        raise ValueError("no setting keeps the zone at the nearest occupied shell at z0")
    calls, zmax, _i, key, z = min(cands, key=lambda t: (t[0], t[1], t[2]))
    d0, p, zmax_, L = key
    return {"d0": d0, "p": p, "zmax": zmax_, "z0": float(z0), "L": L, "zone_at_nearest": z,
            "nearest_shell": int(nearest_shell), "calls_per_frame": calls, "candidates": len(cands),
            "label": f"lod d0={d0:g} p={p:g} zmax={zmax_:g} L={L:g}", "rule": RULE}
