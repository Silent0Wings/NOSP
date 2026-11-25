"""
Idea 179: the nearest-view stored mask (reported arm stored_mask, the table stand-in for meshes with no table).

For every training view the mask stores which units had at least one pixel. A camera uses the mask of its nearest
training view (the same distance rule as the field's blend, field_core.blend_weights) and skips the units that view did
not see. No model, no threshold: it is the plain lookup the curved field has to beat. In idea 27's quick run this
lookup skipped more than the single-set field (30 % against 1.2 % on dragon_res4).

    build(labels)                      the (K, U) draw rows of the training views
    write(path, labels, centre, R, w)  the .x179m file the tool reads
    evaluate(...)                      per held-out view: nearest row, hidden-pixel share P, skipped share S, angle
numpy only.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

import numpy as np

import field_core as FC


def build(labels: FC.Labels) -> np.ndarray:
    """(K, U) booleans: unit u is drawn by the mask of training view k when that view saw at least one of its pixels."""
    return labels.visible()


def write(path: Path, labels: FC.Labels, centre: Sequence[float], radius: float, rho_weight: float) -> Path:
    return FC.write_mask(path, labels.eyes.astype(np.float32), build(labels), centre, radius, rho_weight)


def evaluate(train: FC.Labels, held: FC.Labels, centre: Sequence[float], radius: float,
             rho_weight: float) -> List[Dict[str, Any]]:
    """One row per held-out view: the nearest training view, the angle to it (degrees), the hidden-pixel share P and the
    skipped share S of camera-facing units when its mask is used."""
    draw = build(train)
    a_omega, a_rho = FC.view_terms(train.eyes, centre, radius)
    omega, rho = FC.view_terms(held.eyes, centre, radius)
    ff = held.front_facing() | held.visible()
    rows = []
    for v in range(len(omega)):
        k, angle = FC.nearest_anchor(a_omega, a_rho, omega[v], float(rho[v]), rho_weight)
        hidden = ~draw[k]
        px = held.pixels[v].astype(np.float64)
        covered = float(px.sum())
        p = float(px[hidden].sum() / covered) if covered > 0 else 0.0
        nff = int(ff[v].sum())
        s = float((hidden & ff[v]).sum() / nff) if nff else 0.0
        rows.append({"view": v, "anchor": int(k), "angle_deg": float(angle), "P": p, "S": s})
    return rows
