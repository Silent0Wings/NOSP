"""
Idea 179: the headroom check (plan step 3, idea 27's G1c run on large meshes, in units of 64 triangles). No timing.

For every held-out view of a mesh, at the same hide budget (the hidden-pixel share B of configs/field.yaml):
    curved    the per-view curved fit of that very view (fitted on the GPU by field_train_gpu.train_per_view), cut at its
              own best threshold: the most a curved surface can skip there
    planar    the planar cut f = x~ . omega (no learned part), cut at its own best threshold
    mask      the nearest-view stored mask (stored_mask.py): no threshold; its own hidden-pixel share is what it is
    curved at the mask's holes   the curved fit cut at the hidden-pixel share the mask had on that view ("equal holes")

Rows per view come out of view_rows(); mesh_row() folds them into the numbers the two early stops read:
    delta_points          median over views of (curved S - planar S), in percentage points      (stop 1: below 10)
    mask_matches_curved   the mask skips at least as much as the curved fit at equal holes, on the median view (stop 2)
numpy only; the scores f come from the GPU trainer.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

import numpy as np

import field_core as FC


def view_rows(f_curved: np.ndarray, eta: np.ndarray, pixels: np.ndarray, front: np.ndarray, budget: float,
              mask_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """f_curved, eta, pixels, front: (V, U). mask_rows: stored_mask.evaluate rows of the same views."""
    rows = []
    for v in range(f_curved.shape[0]):
        px = pixels[v]
        ff = front[v] | (px > 0)
        tau_c = FC.per_view_tau(f_curved[v], px, budget)
        tau_p = FC.per_view_tau(eta[v], px, budget)
        p_c, s_c = FC.pixel_loss_and_skip(f_curved[v], px, ff, tau_c)
        p_p, s_p = FC.pixel_loss_and_skip(eta[v], px, ff, tau_p)
        m = mask_rows[v]
        tau_eq = FC.per_view_tau(f_curved[v], px, max(float(m["P"]), 0.0))
        p_eq, s_eq = FC.pixel_loss_and_skip(f_curved[v], px, ff, tau_eq)
        rows.append({"view": v, "curved_S": s_c, "curved_P": p_c, "planar_S": s_p, "planar_P": p_p,
                     "mask_S": float(m["S"]), "mask_P": float(m["P"]), "mask_angle_deg": float(m["angle_deg"]),
                     "curved_S_at_mask_P": s_eq, "curved_P_at_mask_P": p_eq})
    return rows


def mesh_row(mesh: str, rows: Sequence[Dict[str, Any]], delta_min_points: float) -> Dict[str, Any]:
    """The mesh's headroom numbers (medians over its held-out views)."""
    if not rows:
        raise ValueError(f"{mesh}: no held-out views")

    def med(key: str) -> float:
        return float(np.median([r[key] for r in rows]))

    delta = float(np.median([100.0 * (r["curved_S"] - r["planar_S"]) for r in rows]))
    return {"mesh": mesh, "views": len(rows), "curved_S": med("curved_S"), "planar_S": med("planar_S"),
            "mask_S": med("mask_S"), "mask_P": med("mask_P"), "curved_S_at_mask_P": med("curved_S_at_mask_P"),
            "delta_points": delta, "has_headroom": bool(delta >= float(delta_min_points)),
            "mask_matches_curved": bool(med("mask_S") >= med("curved_S_at_mask_P"))}


def density_rows(angle_deg: np.ndarray, loss: np.ndarray, skipped: np.ndarray) -> Dict[str, Any]:
    """The data density check: the held-out views in three equal groups by their angle to the nearest anchor; per group
    the mean hidden-pixel share and the mean skipped share. grows = the far group loses at least twice the pixels of the
    near group (then the anchors are too sparse: raise K before the full run)."""
    angle_deg, loss, skipped = (np.asarray(x, np.float64) for x in (angle_deg, loss, skipped))
    order = np.argsort(angle_deg, kind="stable")
    parts = np.array_split(order, 3)
    groups = []
    for name, idx in zip(("near", "middle", "far"), parts):
        if len(idx) == 0:
            continue
        groups.append({"group": name, "views": int(len(idx)), "angle_deg_mean": float(angle_deg[idx].mean()),
                       "hidden_pixel_share_mean": float(loss[idx].mean()), "skipped_share_mean": float(skipped[idx].mean())})
    near, far = groups[0]["hidden_pixel_share_mean"], groups[-1]["hidden_pixel_share_mean"]
    return {"groups": groups, "grows_with_distance": bool(far > 2.0 * near and far > 1.0e-4),
            "angle_deg_median": float(np.median(angle_deg))}
