"""
Idea 183: the stored mask at the field's wrong-pixel level (the comparison a fair claim needs). numpy only.

Idea 179's nearest-view stored mask skips more than the field, but with many more wrongly hidden pixels, so the two
numbers do not compare. Its scripts give one direction only (the per-view curved fit cut at the mask's hidden pixels).
This file adds the other direction with the plainest way to make a stored mask safer:

    widened mask (k)   a unit is drawn when ANY of the k nearest stored views saw it (k = 1 is idea 179's stored mask).
                       More views, fewer wrong pixels, less skipped. Still a lookup: no model.

k is chosen on the VALIDATION views (training views that are not anchors, the views the field's own threshold was chosen
on): the smallest k whose median hidden-pixel share is at or below the field's there. Both are then read on the
held-out views. The nearest views are found with the field's own distance rule (idea 179, field_core.blend_weights):
|omega - omega_i|^2 + (rho_weight (rho - rho_i))^2.

Also here: the field cut at the mask's hidden pixels per view (the other direction, an oracle threshold per view).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

KS = (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128)


def nearest_order(anchor_omega: np.ndarray, anchor_rho: np.ndarray, omega: np.ndarray, rho: np.ndarray,
                  rho_weight: float, k: int) -> np.ndarray:
    """(V, k) indices of the k nearest anchors of each camera, nearest first (ties: the lower index)."""
    a = np.asarray(anchor_omega, np.float64)
    o = np.atleast_2d(np.asarray(omega, np.float64))
    d = ((o[:, None, :] - a[None, :, :]) ** 2).sum(axis=2) \
        + (float(rho_weight) * (np.asarray(anchor_rho, np.float64)[None, :] - np.atleast_1d(rho)[:, None])) ** 2
    return np.argsort(d, axis=1, kind="stable")[:, :min(int(k), a.shape[0])]


def view_numbers(draw: np.ndarray, pixels: np.ndarray, tri_count: np.ndarray) -> Dict[str, float]:
    """One view, one draw list (U booleans): the share of the triangles not drawn and the share of the covered pixels
    that sit on units not drawn (the wrongly hidden pixels)."""
    tri = np.asarray(tri_count, np.float64)
    px = np.asarray(pixels, np.float64)
    hidden = ~np.asarray(draw, bool)
    covered = float(px.sum())
    return {"tri_share": float(tri[hidden].sum() / tri.sum()),
            "hidden_px": float(px[hidden].sum() / covered) if covered > 0 else 0.0}


def mask_curve(draw: np.ndarray, order: np.ndarray, pixels: np.ndarray, tri_count: np.ndarray,
               ks: Sequence[int] = KS) -> Dict[int, List[Dict[str, float]]]:
    """k -> one row per view for the widened mask. draw: (K, U) booleans of the stored views; order: (V, >= max k)
    nearest stored views per camera."""
    ks = sorted(int(k) for k in ks if int(k) <= order.shape[1])
    out: Dict[int, List[Dict[str, float]]] = {k: [] for k in ks}
    for v in range(order.shape[0]):
        acc = np.zeros(draw.shape[1], bool)
        done = 0
        for k in ks:
            for i in order[v, done:k]:
                acc |= draw[i]
            done = k
            out[k].append(view_numbers(acc, pixels[v], tri_count))
    return out


def medians(curve: Dict[int, List[Dict[str, float]]]) -> Dict[int, Dict[str, float]]:
    """k -> the medians and the range over the views."""
    out = {}
    for k, rows in curve.items():
        t = np.asarray([r["tri_share"] for r in rows])
        h = np.asarray([r["hidden_px"] for r in rows])
        out[int(k)] = {"tri_share_median": float(np.median(t)), "tri_share_min": float(t.min()),
                       "tri_share_max": float(t.max()), "hidden_px_median": float(np.median(h)),
                       "hidden_px_max": float(h.max())}
    return out


def pick_k(hidden_px_median_by_k: Dict[int, float], target: float) -> Optional[int]:
    """The smallest k whose median hidden-pixel share is at or below the target; None when no k reaches it."""
    for k in sorted(hidden_px_median_by_k):
        if hidden_px_median_by_k[k] <= float(target):
            return int(k)
    return None


def cut_at_hidden_px(f: np.ndarray, pixels: np.ndarray, tri_count: np.ndarray, budget: float) -> Dict[str, float]:
    """One view: the units are hidden in ascending score for as long as the hidden-pixel share stays within the budget
    (never cutting inside a run of equal scores). The share of the triangles hidden and the hidden pixels reached."""
    f = np.asarray(f, np.float64)
    px = np.asarray(pixels, np.float64)
    order = np.argsort(f, kind="stable")
    covered = float(px.sum())
    if covered <= 0:
        return {"tri_share": 1.0, "hidden_px": 0.0}
    cum = np.cumsum(px[order]) / covered
    n = int(np.searchsorted(cum, float(budget), side="right"))
    fs = f[order]
    while 0 < n < len(fs) and fs[n] == fs[n - 1]:
        n -= 1
    draw = np.ones(len(f), bool)
    draw[order[:n]] = False
    return view_numbers(draw, px, tri_count)


def fold(rows: Sequence[Dict[str, float]]) -> Dict[str, Any]:
    t = np.asarray([r["tri_share"] for r in rows])
    h = np.asarray([r["hidden_px"] for r in rows])
    return {"tri_share": {"median": float(np.median(t)), "min": float(t.min()), "max": float(t.max())},
            "hidden_px": {"median": float(np.median(h)), "min": float(h.min()), "max": float(h.max())},
            "views": int(len(rows))}
