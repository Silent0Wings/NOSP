"""Idea 214 - per-bin statistics of the longer-motion measurement (numpy only; no tool, no files).

The bootstrap draws (an index matrix of shape (resamples, paths)) are an argument of every bootstrap function here; they are
made by the flow from idea 118's core through idea 184's flow, so this module holds no random generator.

Shapes: time arrays are (meshes, paths) of nanoseconds per run of a whole path (the timed block divided by its K runs, made in
the flow). Update arrays are (meshes, paths, frames), the frame index 0-based as the tool writes it. Frame bins are
1-based and inclusive, as the summary states them: bin [lo, hi] holds the 0-based frames lo-1 to hi-1 (clipped to frames).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np


def bin_frames(bins: Sequence[Sequence[int]], frames: int) -> List[Tuple[str, np.ndarray]]:
    """(label, 0-based frame indices) of each bin. A bin past the last frame is empty (for example 201-400 on a quick run)."""
    out: List[Tuple[str, np.ndarray]] = []
    for lo, hi in bins:
        lo, hi = int(lo), int(hi)
        if lo < 1 or hi < lo:
            raise ValueError(f"bad frame bin {lo}-{hi}")
        top = min(hi, int(frames))
        idx = np.arange(lo - 1, top) if top >= lo else np.arange(0)
        out.append((f"{lo}-{hi}", idx))
    return out


def sah_ratio_by_bin(sah_arm: Any, sah_base: Any, bins: Sequence[Sequence[int]], frames: int) -> Dict[str, Dict[str, float]]:
    """Pooled SAH ratio arm / baseline per frame bin: the sums over meshes, paths and the bin's frames."""
    a = np.asarray(sah_arm, np.float64)
    b = np.asarray(sah_base, np.float64)
    out: Dict[str, Dict[str, float]] = {}
    for label, idx in bin_frames(bins, frames):
        if idx.size == 0:
            out[label] = {"ratio": float("nan"), "frames": 0}
            continue
        den = float(b[:, :, idx].sum())
        out[label] = {"ratio": float(a[:, :, idx].sum() / den) if den > 0 else float("nan"), "frames": int(idx.size)}
    return out


def sah_ratio_all(sah_arm: Any, sah_base: Any) -> float:
    """Pooled SAH ratio arm / baseline over every mesh, path and frame (nan when the baseline sums to zero)."""
    den = float(np.asarray(sah_base, np.float64).sum())
    return float(np.asarray(sah_arm, np.float64).sum() / den) if den > 0 else float("nan")


def time_ratio(arm_ns: Any, base_ns: Any, draws: np.ndarray, level: float = 0.95) -> Dict[str, float]:
    """Pooled time ratio arm / base over the meshes, with the bootstrap range (the given level, e.g. 0.95) over whole paths."""
    a = np.asarray(arm_ns, np.float64).sum(axis=0)
    b = np.asarray(base_ns, np.float64).sum(axis=0)
    point = float(a.sum() / b.sum())
    boot = a[draws].sum(axis=1) / b[draws].sum(axis=1)
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.quantile(boot, [alpha, 1.0 - alpha])
    return {"ratio": point, "lo": float(lo), "hi": float(hi)}


def control(base_b_ns: Any, base_ns: Any, draws: np.ndarray, level: float = 0.95) -> Dict[str, float]:
    """The A/A control: the engine rule timed twice. Ratio, and the half-width of its bootstrap range."""
    r = time_ratio(base_b_ns, base_ns, draws, level)
    return {"ratio": r["ratio"], "lo": r["lo"], "hi": r["hi"], "half_width": (r["hi"] - r["lo"]) / 2.0}


def control_problems(name: str, ctrl: Dict[str, float], ratio_max: float, half_max: float) -> List[str]:
    """The A/A limits as fractions: the ratio within ratio_max of 1 and the half-width at most half_max. Empty when both hold."""
    out: List[str] = []
    med = float(ctrl["ratio"])
    hw = float(ctrl["half_width"])
    if not math.isfinite(med) or abs(med - 1.0) > float(ratio_max):
        out.append(f"{name}: ratio {med:.4f}, limit 1 +/- {float(ratio_max):g}")
    if not math.isfinite(hw) or hw > float(half_max):
        out.append(f"{name}: half-width {hw:.4f}, limit {float(half_max):g}")
    return out


def us_per_frame(run_ns: Any, frames: int) -> float:
    """Time per frame in microseconds. run_ns holds one value per (mesh, path) cell: the timed block divided by its K runs,
    so the nanoseconds of one run of a whole path. Each cell counts once (paths are not weighted by K): the mean of the cells
    divided by the frame count."""
    b = np.asarray(run_ns, np.float64)
    if b.size == 0 or int(frames) < 1:
        return float("nan")
    return float(b.mean() / int(frames) / 1e3)


def cycle_bins(cycle_frames: int, frames: int) -> List[List[int]]:
    """1-based inclusive frame bins of the growing motion's cycles: full cycles, then a partial one if frames is not a
    multiple of cycle_frames."""
    c, f = int(cycle_frames), int(frames)
    full = f // c
    bins = [[k * c + 1, (k + 1) * c] for k in range(full)]
    if f % c:
        bins.append([full * c + 1, f])
    return bins


def rebuilds_per_frame(rebuilt: Any, bins: Sequence[Sequence[int]], frames: int) -> Dict[str, float]:
    """Mean rebuilt subtrees per frame, over every mesh and path ('all'), and per frame bin."""
    r = np.asarray(rebuilt, np.float64)
    out: Dict[str, float] = {"all": float(r.mean())}
    for label, idx in bin_frames(bins, frames):
        out[label] = float(r[:, :, idx].mean()) if idx.size else float("nan")
    return out


def model_line(saved_us: float, sah_ratio: float) -> Dict[str, Any]:
    """A MODEL, not a measurement. In a cost model where traversal time scales with the SAH sum, the growth rule's tree adds
    the SAH excess q of traversal time per frame. It pays when the update time it saves per frame, S, is at least q times the
    traversal time, so the rule pays below a traversal time of S / q. Ray traversal is not measured here."""
    if not (math.isfinite(saved_us) and math.isfinite(sah_ratio)):
        return {"threshold_us": float("nan"), "text": "a model, not a measurement: no data, so no line."}
    excess = float(sah_ratio) - 1.0
    if saved_us <= 0.0:
        return {"threshold_us": 0.0,
                "text": (f"a model, not a measurement: the growth rule saves no update time per frame here "
                         f"({saved_us:.1f} us), so it pays at no traversal time.")}
    if excess <= 0.0:
        return {"threshold_us": None,
                "text": (f"a model, not a measurement: the growth rule's SAH sum is not above the engine rule's here, "
                         f"so the model sets no limit ({saved_us:.1f} us saved per frame).")}
    t = saved_us / excess
    return {"threshold_us": t,
            "text": (f"a model, not a measurement: the rule pays when the traversal time per frame is below {t:.1f} us "
                     f"({saved_us:.1f} us saved per frame, divided by the tree's SAH excess of {100.0 * excess:.1f} %).")}
