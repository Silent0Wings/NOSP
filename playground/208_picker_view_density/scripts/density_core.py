"""
Idea 208: the pure rules of the view-density measurement. Arrays in, numbers out. No sklearn, no torch, no data files.

  split_extra_directions   extra training directions inside the held-out cap, at least gap_deg from every test direction
                           and at least spacing_deg from every other extra direction (the only random draws)
  nearest_distance_deg     for each row of a, the smallest angle in degrees to any row of b
  level_min_gap_deg        the smallest angle between any test direction and any extra direction in a level
  leak_violations          the leak check: every level's extras keep their gap from every test direction
  gap_closed               the share of the level-13-to-oracle gap an arm has closed
  knn_table_bytes          the size of idea 76/188's kNN table for a given number of rows and kept planes
"""
from __future__ import annotations

import math
from typing import Any, List, Optional, Sequence

import numpy as np

BASELINE = "13"  # the level with no extra views: idea 207's situation (the realised guard is about 13 degrees)
SPACING_DEG = 1.0


def unit_rows(v: Any) -> np.ndarray:
    a = np.asarray(v, np.float64)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError(f"expected (n, 3) vectors, got {a.shape}")
    n = np.linalg.norm(a, axis=1, keepdims=True)
    if not np.all(n > 0.0):
        raise ValueError("a direction has zero length")
    return a / n


def nearest_distance_deg(a: Any, b: Any) -> np.ndarray:
    dots = unit_rows(a) @ unit_rows(b).T
    return np.degrees(np.arccos(np.clip(dots, -1.0, 1.0))).min(axis=1)


def level_min_gap_deg(extra_dirs: Any, test_dirs: Any) -> float:
    if len(extra_dirs) == 0:
        return math.inf
    return float(nearest_distance_deg(test_dirs, extra_dirs).min())


def split_extra_directions(count: int, gap_deg: float, test_dirs: Any, existing_dirs: Any, seed: int,
                           cap_unit_y: float = 0.7, spacing_deg: float = SPACING_DEG,
                           max_tries: int = 200000, max_deg: Optional[float] = None) -> np.ndarray:
    """Up to count new unit directions inside the held-out cap (unit y > cap_unit_y). Each is at least gap_deg from
    every test direction, and when max_deg is given at most max_deg from its nearest test direction (so a pool fills
    the band between its gap and the next larger gap). At least spacing_deg from every direction in existing_dirs and
    from the ones drawn here.
    Stops early (fewer directions) after max_tries draws. Seeded; the only random draws are in this function."""
    rng = np.random.default_rng(int(seed))
    test = unit_rows(test_dirs)
    ex = unit_rows(existing_dirs) if len(existing_dirs) else np.zeros((0, 3), np.float64)
    cos_gap = math.cos(math.radians(gap_deg))
    cos_sp = math.cos(math.radians(spacing_deg))
    accepted = np.zeros((0, 3), np.float64)
    tries = 0
    while len(accepted) < count and tries < max_tries:
        tries += 1
        v = rng.normal(size=3)
        v = v / np.linalg.norm(v)
        if v[1] <= cap_unit_y:
            continue
        if (test @ v).max() > cos_gap:
            continue
        if max_deg is not None and (test @ v).max() < math.cos(math.radians(max_deg)):
            continue  # nearest test direction farther than max_deg: outside this pool's band
        if len(ex) and (ex @ v).max() > cos_sp:
            continue
        if len(accepted) and (accepted @ v).max() > cos_sp:
            continue
        accepted = np.vstack([accepted, v])
    return accepted


def level_mask(distance_deg: Any, gap_deg: Any) -> np.ndarray:
    """Nested levels: an extra view is used at level g when its realised distance to the nearest test direction is
    at least g. gap None is the baseline (no extra views)."""
    d = np.asarray(distance_deg, np.float64)
    if gap_deg is None:
        return np.zeros(len(d), bool)
    return d >= float(gap_deg) - 1e-9


def leak_violations(extra_dirs: Any, test_dirs: Any, gaps: Sequence[float]) -> List[str]:
    """No extra direction may be closer to a test direction than the smallest gap of the design: a closer one would be
    used at no level and shows a fault in the pools. (Level membership itself is taken from the realised distance, so a
    level cannot hold a view closer than its gap; the flow checks that again on the rows each level really stores.)"""
    out: List[str] = []
    if len(extra_dirs) == 0 or len(gaps) == 0:
        return out
    dist = nearest_distance_deg(extra_dirs, test_dirs)
    floor = float(min(gaps))
    bad = int(np.sum(dist < floor - 1e-6))
    if bad:
        out.append(f"{bad} extra directions are closer than {floor:g} degrees to a test direction (closest "
                   f"{float(dist.min()):.4f} degrees)")
    return out


def gap_closed(ref_13: float, value: float, oracle: float) -> float:
    """Share of the baseline-to-oracle gap closed: 1 at the oracle, 0 at the baseline, nan if there is no gap."""
    if not ref_13 - oracle > 0.0:
        return float("nan")
    return float((ref_13 - value) / (ref_13 - oracle))


def knn_table_bytes(rows: int, kept: int) -> int:
    """Idea 188's kNN table layout: 24-byte header, keys (4 floats) and shell per row, cbar (kept floats), and a
    kept-wide ratio row per stored view."""
    return 24 + rows * (16 + 4 + 4 * kept) + 4 * kept
