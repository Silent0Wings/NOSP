"""Idea 220 -- pure helpers for the opacity stop on real scenes (standard library only; no numpy, no files, no tool).

The statistics and the validity checks that idea 219 already has are imported from idea 219's scene_core.py BY PATH
(read only, that file is not edited). What is new here is small: the stop level and its guard floor, the three legs
of the gate, the seeded bootstrap wrapper, the 2-degree separation check and the lost-part summary.

  stop_level, stop_floor_db   the stop arm's remaining light and the PSNR floor it guarantees
  all_at_level                every value finite and at the level or above
  gate_row                    one scene's row for the gate spec (three legs)
  split_bootstrap_ci          the seeded 95 % range of the median over views (idea 219's routine, same seed rule)
  directions                  the view directions (camera minus target) of a view list
  separation_problems         the smallest angle from the new views to idea 219's views, against the floor
  check_twin                  full_twin's time ratio within the tolerance of 1
  lost_part_summary           the largest lost region per view, reported only
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_REF_SCRIPTS = Path(__file__).resolve().parents[2] / "219_constant_splat_cutoff_real_scenes" / "scripts"
if str(_REF_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_REF_SCRIPTS))

import scene_core as SC  # noqa: E402  (idea 219's pure helpers, read only; standard library only)

GATE_LEG_NAMES = ("median_ratio_below_1", "ci_upper_below_1", "all_views_at_level")


def stop_level(spec: str) -> float:
    """The remaining-light level of a 'stop:S' arm spec (0 < S < 1)."""
    kind, _, rest = str(spec).partition(":")
    if kind != "stop":
        raise ValueError(f"not a stop arm: {spec!r}")
    level = float(rest)
    if not (0.0 < level < 1.0):
        raise ValueError(f"stop level must be between 0 and 1: {spec!r}")
    return level


def stop_floor_db(spec: str) -> float:
    """The PSNR a stop level guarantees: every pixel error is at most the level, so PSNR >= -20 log10(level).
    Rounded DOWN to 0.01 dB, so the check tests the guarantee itself (stop:0.03 gives 30.45, not 30.46)."""
    return math.floor(SC.stop_guard_floor_db(stop_level(spec)) * 100.0 + 1e-9) / 100.0


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))


def all_at_level(psnrs: Sequence[Any], level_db: float) -> bool:
    """True when there is at least one value and every value is finite and at the level or above."""
    vals = list(psnrs)
    return len(vals) > 0 and all(_finite(p) and float(p) >= float(level_db) for p in vals)


def gate_row(name: str, median_ratio: Any, ci_hi: Any, psnrs: Sequence[Any], level_db: float) -> Dict[str, Any]:
    """One scene's row for the gate spec: the median per-view ratio below 1, the upper end of its 95 % range below
    1, and every judged view at the level. A value that is not a finite number is not a pass."""
    m_ok = _finite(median_ratio) and float(median_ratio) < 1.0
    h_ok = _finite(ci_hi) and float(ci_hi) < 1.0
    return {"unit": name,
            "median_ratio_below_1": 1.0 if m_ok else 0.0,
            "ci_upper_below_1": 1.0 if h_ok else 0.0,
            "all_views_at_level": 1.0 if all_at_level(psnrs, level_db) else 0.0}


def split_bootstrap_ci(values: Sequence[float], *, resamples: int, seed: int, alpha: float = 0.05) -> Tuple[float, float]:
    """The seeded percentile range of the median over resamples of the views (idea 219's routine). The same seed
    gives the same range on a rerun. The random draws are made inside idea 219's split_bootstrap_ci only."""
    return SC.split_bootstrap_ci(values, resamples=int(resamples), seed=int(seed), alpha=float(alpha))


def directions(rows: Sequence[Dict[str, str]]) -> List[List[float]]:
    """The view directions of a view list: camera position minus look-at point."""
    return [[float(r["pos_x"]) - float(r["tgt_x"]), float(r["pos_y"]) - float(r["tgt_y"]),
             float(r["pos_z"]) - float(r["tgt_z"])] for r in rows]


def separation_problems(new_dirs: Sequence[Sequence[float]], ref_dirs: Sequence[Sequence[float]],
                        min_deg: float) -> List[str]:
    """Empty when every new view is at least min_deg degrees from every reference view (idea 219's lists)."""
    if not new_dirs or not ref_dirs:
        return ["no views to compare: the new and the reference lists must both be non-empty"]
    smallest = SC.smallest_angle(new_dirs, ref_dirs)
    if not (smallest >= float(min_deg)):
        return [f"a new view is {smallest:.4f} degrees from a view of idea 219; the floor is {float(min_deg):g} degrees"]
    return []


def check_twin(twin_ratio_median: Any, tolerance: float) -> bool:
    """full_twin's median time ratio to full is within the tolerance of 1 (a finite number is required)."""
    return _finite(twin_ratio_median) and abs(float(twin_ratio_median) - 1.0) <= float(tolerance)


def lost_part_summary(shares: Sequence[float], threshold: float) -> Dict[str, Any]:
    """The largest lost region per view (share of the picture): how many views have one above the threshold, and
    the median and the largest share. Reported only; never a criterion."""
    vals = [float(v) for v in shares if _finite(v)]
    if not vals:
        return {"views": 0, "over_threshold": 0, "median_share": None, "max_share": None}
    return {"views": len(vals), "over_threshold": sum(1 for v in vals if v > float(threshold)),
            "median_share": SC.median(vals), "max_share": max(vals)}


def arm_specs(arms: Sequence[Dict[str, str]]) -> Optional[str]:
    """None when the arm list is well formed for this idea (a first 'none' baseline, unique names, stop arms only
    besides none); otherwise the problem as text."""
    names = [a["name"] for a in arms]
    if len(set(names)) != len(names):
        return f"arm names must be unique: {names}"
    if not arms or arms[0]["spec"] != "none":
        return "the first arm must be the baseline (spec none)"
    for a in arms[1:]:
        if a["spec"] != "none":
            try:
                stop_level(a["spec"])
            except ValueError as exc:
                return str(exc)
    return None
