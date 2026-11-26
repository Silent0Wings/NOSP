"""Idea 200 -- many copies of one mesh sharing one onion cache: the pure helpers (numpy only, no GPU, nothing trained).

Object frame. A copy has the transform M = [R t; 0 1] (idea 166's object_transform: T(p) RotY(yaw) T(-rig); no
scaling). Its local frame sees the camera at eye_o = R^T (eye - t) and the view direction dir_o = R^T dir.

Zone key and validity ball: the same arithmetic as idea 149's x149_math.hpp (ZoneKey, InsideBall) and its Python
mirror visibility_core.zone_key / inside_ball. The key is (shell, band, cell) packed into one int64 as the tool does.

Frustum: idea 166's view (fovy 45 degrees, near 0.1, far 4000, square image: 166's tool uses width = height = 1024).
The sphere test is conservative: a sphere that touches the frustum is kept.

Cache models (both use the same key, the same ball, the same capacity and the same eviction rule; the only difference
is who shares the table):
  per_object  one cache per scene object: a copy reads and fills only its own table.
  shared      one cache per unique mesh: every copy of that mesh reads and fills the same table.
  Ideas 167 and 171 use other slot rules (64 direct-mapped slots; 4 ring anchors); they are not reproduced here.
Capacity: entries per table; None is unbounded. When a table is full and a new key arrives, the entry written
longest ago is replaced (the oldest in write order).
Hysteresis: each copy keeps the entry it used last (its held entry). The held entry still answers while the camera is
inside the ball scaled by leave_scale (angle and distance shell both scaled). Only when the camera leaves that reach is
the table searched again. leave_scale = 1.0 means no extra reach.
Frame rule: all lookups of a frame see the tables as they stood at the start of the frame. The misses of the frame are
then answered: one network call and one stored answer per (table, key), unless a later miss's eye lies outside the
ball of the answer already made for that key in this frame; such a miss costs its own call and stores its own answer.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

import numpy as np

KEY_SHELL_OFFSET = 512  # as the tool's key: shell + 512 in the top bits


# -- object frame ---------------------------------------------------------------------------------------------------

def copy_frames(M: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(C, 4, 4) transforms -> rotation blocks (C, 3, 3) and translations (C, 3). No scale is assumed or removed."""
    a = np.asarray(M, np.float64).reshape(-1, 4, 4)
    return a[:, :3, :3].copy(), a[:, :3, 3].copy()


def object_frame_eyes(eyes: Any, R: np.ndarray, t: np.ndarray) -> np.ndarray:
    """eyes (F, 3) world -> (F, C, 3) object-frame eyes: R^T (eye - t) per copy."""
    e = np.asarray(eyes, np.float64)
    v = e[:, None, :] - t[None, :, :]
    return np.einsum("fci,cij->fcj", v, R)


def object_frame_dirs(dirs: Any, R: np.ndarray) -> np.ndarray:
    """dirs (F, 3) world -> (F, C, 3) object-frame view directions R^T dir (no translation)."""
    d = np.asarray(dirs, np.float64)
    return np.einsum("fi,cij->fcj", d, R)


# -- frustum --------------------------------------------------------------------------------------------------------

def frustum_kept(centres: Any, radii: Any, eyes: Any, dirs: Any, fovy_deg: float = 45.0, aspect: float = 1.0,
                 near: float = 0.1, far: float = 4000.0) -> np.ndarray:
    """(F, C) bool: the bounding sphere of each copy touches the view frustum of each frame (conservative)."""
    c = np.asarray(centres, np.float64).reshape(-1, 3)
    r = np.asarray(radii, np.float64).reshape(-1)
    e = np.asarray(eyes, np.float64).reshape(-1, 3)
    d = np.asarray(dirs, np.float64).reshape(-1, 3)
    d = d / np.linalg.norm(d, axis=1, keepdims=True)
    up = np.array([0.0, 1.0, 0.0])
    right = np.cross(d, up)
    n = np.linalg.norm(right, axis=1, keepdims=True)
    alt = np.cross(d, np.array([1.0, 0.0, 0.0]))
    right = np.where(n < 1e-9, alt, right)
    right = right / np.linalg.norm(right, axis=1, keepdims=True)
    upc = np.cross(right, d)
    v = c[None, :, :] - e[:, None, :]
    z = np.einsum("fci,fi->fc", v, d)
    x = np.einsum("fci,fi->fc", v, right)
    y = np.einsum("fci,fi->fc", v, upc)
    th = math.tan(math.radians(fovy_deg) / 2.0)
    tw = th * aspect
    rr = r[None, :]
    ok = (z + rr >= near) & (z - rr <= far)
    ok &= np.abs(y) <= th * z + rr * math.sqrt(1.0 + th * th)
    ok &= np.abs(x) <= tw * z + rr * math.sqrt(1.0 + tw * tw)
    return ok


# -- zone key and validity ball -------------------------------------------------------------------------------------

def zone_keys(eyes_o: Any, rig: Any, unit: Any, zone_deg: float, shells_per_octave: float) -> np.ndarray:
    """int64 key per row, as idea 149's ZoneKey: elevation band, azimuth cell (fewer near the poles), distance shell.
    eyes_o (N, 3) object-frame eyes; rig (N, 3) or (3,); unit (N,) or scalar. Does not depend on leave scale."""
    d = (np.asarray(eyes_o, np.float64) - np.asarray(rig, np.float64)).astype(np.float32)
    dist = np.maximum(np.sqrt(np.sum(d * d, axis=1)), np.float32(1.0e-12)).astype(np.float64)
    el = np.degrees(np.arcsin(np.clip(d[:, 1] / dist, -1.0, 1.0)))
    az = np.degrees(np.arctan2(d[:, 2], d[:, 0]))
    az = np.where(az < 0.0, az + 360.0, az)
    bands = max(1, int(round(180.0 / zone_deg)))
    band = np.clip(np.floor((el + 90.0) / 180.0 * bands), 0, bands - 1).astype(np.int64)
    mid = (band + 0.5) / bands * 180.0 - 90.0
    cells = np.maximum(1, np.rint(360.0 * np.cos(np.radians(mid)) / zone_deg)).astype(np.int64)
    cell = np.clip(np.floor(az / 360.0 * cells), 0, cells - 1).astype(np.int64)
    unit_arr = np.asarray(unit, np.float64)
    shell = np.floor(np.log2(dist / unit_arr) * shells_per_octave).astype(np.int64)
    return ((shell + KEY_SHELL_OFFSET) << 40) | (band << 20) | cell


def inside_scaled(e: Tuple[float, float, float], s: Tuple[float, float, float], rig: Tuple[float, float, float],
                  zone_deg: float, shells_per_octave: float, scale: float = 1.0) -> bool:
    """Idea 149's InsideBall with its reach scaled: angle within zone_deg / 2 * scale of the stored direction, and the
    distance within half a shell / shells_per_octave * scale of the stored distance. Scalar, pure Python floats."""
    ax, ay, az = e[0] - rig[0], e[1] - rig[1], e[2] - rig[2]
    bx, by, bz = s[0] - rig[0], s[1] - rig[1], s[2] - rig[2]
    la = max(math.sqrt(ax * ax + ay * ay + az * az), 1.0e-12)
    lb = max(math.sqrt(bx * bx + by * by + bz * bz), 1.0e-12)
    cosv = (ax * bx + ay * by + az * bz) / (la * lb)
    cosv = -1.0 if cosv < -1.0 else (1.0 if cosv > 1.0 else cosv)
    ang = math.degrees(math.acos(cosv))
    return ang <= 0.5 * zone_deg * scale and abs(math.log2(la / lb)) <= 0.5 / shells_per_octave * scale


def inside_vec(e: np.ndarray, s: np.ndarray, rig: np.ndarray, zone_deg: float, shells_per_octave: float,
               scale: float) -> np.ndarray:
    """The same test as inside_scaled, for rows: e, s, rig (N, 3) float64 -> (N,) bool."""
    a = e - rig
    b = s - rig
    la = np.maximum(np.sqrt(np.einsum("ij,ij->i", a, a)), 1.0e-12)
    lb = np.maximum(np.sqrt(np.einsum("ij,ij->i", b, b)), 1.0e-12)
    cosv = np.clip(np.einsum("ij,ij->i", a, b) / (la * lb), -1.0, 1.0)
    ang = np.degrees(np.arccos(cosv))
    return (ang <= 0.5 * zone_deg * scale) & (np.abs(np.log2(la / lb)) <= 0.5 / shells_per_octave * scale)


# -- cache replay ----------------------------------------------------------------------------------------------------

def _store(tab: Dict[int, Any], k: int, ent: Any, capacity: Optional[int]) -> None:
    """Writes one entry. A key already present is rewritten (it becomes the newest). A new key in a full table
    replaces the entry written longest ago (dict order is write order)."""
    if k in tab:
        del tab[k]
    elif capacity is not None and len(tab) >= capacity:
        del tab[next(iter(tab))]
    tab[k] = ent


def cache_ids(model: str, mesh_of_copy: np.ndarray) -> Tuple[np.ndarray, int]:
    """Which table each copy uses: per_object -> its own copy index; shared -> its mesh index."""
    n = int(mesh_of_copy.shape[0])
    if model == "per_object":
        return np.arange(n, dtype=np.int64), n
    if model == "shared":
        m = np.asarray(mesh_of_copy, np.int64)
        return m, int(m.max()) + 1 if n else 0
    raise ValueError(f"unknown cache model {model!r}")


def replay(eyes_o: np.ndarray, keys: np.ndarray, kept: np.ndarray, cache_of: np.ndarray,
           rig_of: np.ndarray, parts_of_cache: np.ndarray, zone_deg: float, spo: float, leave_scale: float,
           capacity: Optional[int] = None, record: bool = False) -> Dict[str, Any]:
    """Replays one path through one cache model. eyes_o (F, C, 3), keys (F, C) int64 (from zone_keys, the same for
    every leave scale), kept (F, C) bool, cache_of (C,) table index per copy, rig_of (C, 3) local rig per copy,
    parts_of_cache (T,) parts per table, capacity per table (None = unbounded).

    record=True also returns the hit records: rows (frame, copy, stored frame, stored copy) for every hit."""
    F, C, _ = eyes_o.shape
    tables: list = [dict() for _ in range(len(parts_of_cache))]
    rig_arr = np.asarray(rig_of, np.float64)
    rig_t = [(float(r[0]), float(r[1]), float(r[2])) for r in rig_arr]
    cache_py = np.asarray(cache_of, np.int64).tolist()
    h_has = np.zeros(C, bool)
    h_e = np.zeros((C, 3))
    h_f = np.zeros(C, np.int64)
    h_c = np.zeros(C, np.int64)
    calls = np.zeros(F, np.int64)
    misses_pf = np.zeros(F, np.int64)
    lookups = hits = held_hits = 0
    n_kept = int(kept.sum())
    rec_parts: list = []
    for f in range(F):
        idx = np.flatnonzero(kept[f])
        if idx.size == 0:
            continue
        lookups += int(idx.size)
        ins = np.zeros(idx.size, bool)
        hh = np.flatnonzero(h_has[idx])
        if hh.size:
            ci = idx[hh]
            ins[hh] = inside_vec(eyes_o[f, ci], h_e[ci], rig_arr[ci], zone_deg, spo, leave_scale)
        nh = int(ins.sum())
        if nh:
            hi = idx[ins]
            hits += nh
            held_hits += nh
            if record:
                rec_parts.append(np.stack([np.full(nh, f, np.int64), hi, h_f[hi], h_c[hi]], axis=1))
        rest = idx[~ins]
        cs = rest.tolist()
        ks = keys[f, rest].tolist()
        es = [tuple(v) for v in eyes_o[f, rest].tolist()]
        rec_loop: list = []
        new: list = []
        for j, c in enumerate(cs):
            e = es[j]
            cid = cache_py[c]
            ent = tables[cid].get(ks[j])
            if ent is not None and inside_scaled(e, ent[0], rig_t[c], zone_deg, spo, 1.0):
                hits += 1
                h_has[c] = True
                h_e[c] = ent[0]
                h_f[c] = ent[1]
                h_c[c] = ent[2]
                if record:
                    rec_loop.append((f, c, ent[1], ent[2]))
                continue
            new.append((c, cid, ks[j], e))
        if record and rec_loop:
            rec_parts.append(np.asarray(rec_loop, np.int64))
        # the frame's misses are answered at the end of the frame: one call per (table, key) unless the eye lies
        # outside the ball of the answer already made for that key in this frame
        first: Dict[Tuple[int, int], Any] = {}
        n_calls = 0
        for c, cid, k, e in new:
            ent = first.get((cid, k))
            if ent is None or not inside_scaled(e, ent[0], rig_t[c], zone_deg, spo, 1.0):
                ent = (e, f, c)
                first[(cid, k)] = ent
                _store(tables[cid], k, ent, capacity)
                n_calls += 1
            h_has[c] = True
            h_e[c] = ent[0]
            h_f[c] = ent[1]
            h_c[c] = ent[2]
        calls[f] = n_calls
        misses_pf[f] = len(new)
    entries = [len(t) for t in tables]
    parts_l = [int(p) for p in np.asarray(parts_of_cache)]
    bytes_end = sum(n * ((p + 7) // 8) for n, p in zip(entries, parts_l))
    misses = int(misses_pf.sum())
    out: Dict[str, Any] = {
        "frames": F, "frustum_kept_lookups": n_kept, "lookups": lookups, "hits": hits,
        "held_hits": held_hits, "misses": misses, "network_calls": int(calls.sum()),
        "zero_call_frames": int(np.sum(calls == 0)), "entries_end": int(sum(entries)),
        "cache_bytes_end": int(bytes_end), "calls_per_frame": calls, "misses_per_frame": misses_pf,
    }
    if record:
        out["hit_records"] = (np.concatenate(rec_parts, axis=0) if rec_parts
                              else np.zeros((0, 4), np.int64))
    return out


def band_of_distance(dist_units: Any, edges: Tuple[float, ...]) -> np.ndarray:
    """Distance band index of distances in units: band i holds edges[i] <= d < edges[i+1]."""
    d = np.asarray(dist_units, np.float64)
    idx = np.searchsorted(np.asarray(edges, np.float64), d, side="right") - 1
    return np.clip(idx, 0, len(edges) - 2)


def hit_rate(hits: int, lookups: int) -> float:
    return float(hits) / float(lookups) if lookups else 0.0
