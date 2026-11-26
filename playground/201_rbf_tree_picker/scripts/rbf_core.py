"""
Idea 201: the pure rules of a radial basis tree picker. Arrays in, numbers out. No GPU, no torch, no data files.

The picker maps a view to one of the kept joined trees (plane ids), as idea 188's picker does. A view's key is
(unit direction x, y, z; log radius). Centre k has a unit direction, a log radius, an angle width wa_k (radians),
a log-radius width wr_k (both positive) and a cost vector over the kept planes (cost / default SAH):

  logw_k    = -(angle(view, centre_k) / wa_k)^2 - ((logr - logr_k) / wr_k)^2
  blended_p = sum_k w_k cost_k[p] / sum_k w_k,      w_k = exp(logw_k)
  pick      = argmin_p blended_p   (ties to the lowest plane id, as idea 188's argmin_pick)

The blend is computed as a softmax over k of logw: the same number, without overflow.
Shared rules (unit rows, argmin, pooled ratio, paired bootstrap, gate rules) come from idea 188's picker_core,
imported by path. Nothing is copied from it.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

import numpy as np

_IDEA188_SCRIPTS = Path(__file__).resolve().parents[2] / "188_root_bvh_network_picker" / "scripts"
if str(_IDEA188_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_IDEA188_SCRIPTS))
import picker_core as PC  # noqa: E402  (idea 188, read only)

WIDTH_FLOOR = 0.02  # added to softplus(raw width) so a width never falls below 0.02 (radians or log units)


# -- parameters and the forward pass -------------------------------------------------------------------------------

def inv_softplus(y: Any) -> np.ndarray:
    """Inverse of softplus for positive y (numerically stable)."""
    y = np.maximum(np.asarray(y, np.float64), 1e-6)
    return y + np.log(-np.expm1(-y))


def angle_rad(d: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Angle in radians between unit rows d (n, 3) and unit rows u (K, 3), as 2 asin(chord / 2). float32."""
    dot = d @ u.T
    chord = np.sqrt(np.maximum(np.float32(2.0) - np.float32(2.0) * dot, np.float32(1e-12))).astype(np.float32)
    return (np.float32(2.0) * np.arcsin(np.minimum(chord * np.float32(0.5), np.float32(1.0)))).astype(np.float32)


def blend(params: Mapping[str, np.ndarray], X: Any) -> np.ndarray:
    """Blended cost per kept plane, (n, P) float32. X is (n, 4): unit direction x, y, z and log radius (the features
    of idea 188 with kind dir_logr). params: dirs (K, 3), logr (K), wa (K), wr (K), cost (K, P)."""
    x = np.asarray(X, np.float32)
    d = (x[:, :3] / np.maximum(np.linalg.norm(x[:, :3], axis=1, keepdims=True), 1e-12)).astype(np.float32)
    u = (np.asarray(params["dirs"], np.float32) /
         np.maximum(np.linalg.norm(np.asarray(params["dirs"], np.float32), axis=1, keepdims=True), 1e-12))
    ang = angle_rad(d, u)
    wa = np.asarray(params["wa"], np.float32)[None, :]
    wr = np.asarray(params["wr"], np.float32)[None, :]
    lw = -((ang / wa) ** 2) - (((x[:, 3:4] - np.asarray(params["logr"], np.float32)[None, :]) / wr) ** 2)
    lw = lw - lw.max(axis=1, keepdims=True)
    w = np.exp(lw).astype(np.float32)
    w = w / w.sum(axis=1, keepdims=True)
    return (w @ np.asarray(params["cost"], np.float32)).astype(np.float32)


def pick(params: Mapping[str, np.ndarray], X: Any, keep: Sequence[int]) -> np.ndarray:
    """Plane id per row: argmin over the kept planes, as idea 188's picker (default SAH is not a separate candidate;
    idea 188 runs its argmin over the kept planes only)."""
    return PC.argmin_pick(blend(params, X), keep)


def save_model(path: Any, params: Mapping[str, np.ndarray], keep: Sequence[int]) -> None:
    np.savez(path, dirs=np.asarray(params["dirs"], np.float32), logr=np.asarray(params["logr"], np.float32),
             wa=np.asarray(params["wa"], np.float32), wr=np.asarray(params["wr"], np.float32),
             cost=np.asarray(params["cost"], np.float32), keep=np.asarray(keep, np.int64))


def load_model(path: Any) -> Tuple[Dict[str, np.ndarray], np.ndarray]:
    with np.load(path) as z:
        params = {k: np.asarray(z[k], np.float32) for k in ("dirs", "logr", "wa", "wr", "cost")}
        keep = np.asarray(z["keep"], np.int64)
    return params, keep


def write_pick_csv(path: Any, picks: Sequence[int]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("query,pick\n")
        for i, p in enumerate(picks):
            fh.write(f"{i},{int(p)}\n")


def rbf_file_bytes(K: int, P: int) -> int:
    """Size of the file write_rbf writes: 8-byte header, P plane ids, 6 K floats (dirs, logr, wa, wr), K x P costs."""
    return 8 + 4 * P + 4 * (6 * K + K * P)


def write_rbf(path: Any, params: Mapping[str, np.ndarray], plane_ids: Sequence[int]) -> None:
    """Binary model for cpp/src/nosp_x201_rbf_time.cpp, little-endian:
    u32 K, u32 P; i32 plane_ids[P]; f32 dirs[K*3] (unit); f32 logr[K]; f32 wa[K] (radians); f32 wr[K]; f32 cost[K*P]."""
    K, P = np.asarray(params["cost"]).shape
    with open(path, "wb") as fh:
        np.array([K, P], "<u4").tofile(fh)
        np.asarray(plane_ids, "<i4").tofile(fh)
        for name, dtype in (("dirs", "<f4"), ("logr", "<f4"), ("wa", "<f4"), ("wr", "<f4"), ("cost", "<f4")):
            np.ascontiguousarray(params[name], dtype=dtype).tofile(fh)


# -- fresh held-out cap directions ----------------------------------------------------------------------------------

def check_fresh_leak(fresh_dirs: Any, known_dirs: Any, old_cap_dirs: Any, guard_deg: float, gap_deg: float) -> Dict[str, float]:
    """Raises ValueError if a fresh direction is closer than guard_deg to any training or dense direction, or closer
    than gap_deg to an old cap direction or to another fresh direction. Returns the closest distances (degrees)."""
    fresh = PC.unit_rows(fresh_dirs)
    to_known = float(PC.min_angle_deg(fresh, known_dirs).min())
    to_cap = float(PC.min_angle_deg(fresh, old_cap_dirs).min())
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
    """New unit directions inside the held-out top-down cap (unit y > cap_unit_y, the cap rule of idea 56's split).
    Each keeps at least gap_deg to every old cap direction and to the directions drawn so far, and at least guard_deg
    to every training or dense direction (known_dirs), so nothing in the fit or the inner rows is near them. Seeded."""
    rng = np.random.default_rng(int(seed))
    old = PC.unit_rows(old_cap_dirs)
    known = PC.unit_rows(known_dirs)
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
