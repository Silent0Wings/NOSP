"""
Idea 204 step 1 (the count): the rules and the numbers. Pure numpy; no GPU, no torch, nothing trained here.

Conventions (idea 179's, unchanged): a unit is drawn when f >= tau and hidden when f < tau. Both arms use this rule on
their own f (the atlas's f is 179's field; the sine arm's f is the planar term plus the network, sine_core.field_f).
"Wrong pixels" are the covered pixels on hidden units (idea 179's hidden_px), reported, never a pass criterion alone.
A wrongly hidden cell is a hidden cell with at least one pixel; a wrongly kept cell is a drawn cell with no pixel.
The facing share is the share of the camera-facing cells (flag bit 0) that are skipped (179's facing_share).

    validation_tau(fs, pixels, cfg)    idea 179's rule: select_tau on the validation views (budget 0.0025, caps)
    matched_tau(fs, pixels, target)    the largest tau (one value for all the given views) whose MEDIAN wrong-pixel share
                                       is at or below the target. Used on the VALIDATION views (the go rule) and, as a
                                       description only, on the held views.
    wrong_px_stats(values)             median, 95th percentile and largest of a list of per-view wrong-pixel shares
    view_numbers(...)                  one view: triangles skipped, cells hidden, wrongly hidden / kept, wrong px, facing
    go_rule(rows, ...)                 the count's verdict (a count, not a winner)
    converged(...)                     the under-training rule: best epoch not in the last `patience` epochs
    time_calls / time_device_pass      warm-up excluded; the device pass timed alone, host preparation timed apart
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

import numpy as np

_S179 = Path(__file__).resolve().parents[2] / "179_curved_occlusion_large_meshes" / "scripts"
if str(_S179) not in sys.path:
    sys.path.append(str(_S179))

import field_core as FC  # noqa: E402  (idea 179, read only: select_tau)


def margin_of(tau: float) -> float:
    """A sine margin for a 179 threshold: hidden when the network's o exceeds margin (f = -o with the planar term at 0)."""
    return -float(tau)


def hidden_by_margin(o: np.ndarray, margin: float) -> np.ndarray:
    """Hidden cells of one view: the network value above the margin."""
    return np.asarray(o, np.float64) > float(margin)


def validation_tau(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """179's rule on the validation views: the largest tau with median <= budget_B, p95 <= p95_cap, p99 <= p99_cap."""
    tau, stats = FC.select_tau(list(fs), list(pixels), float(cfg["budget_B"]), float(cfg["p95_cap"]),
                               float(cfg["p99_cap"]))
    return {"tau": float(tau), **stats}


def _median_wrong_px(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], tau: float) -> float:
    vals = []
    for f, px in zip(fs, pixels):
        covered = max(float(px.sum()), 1.0)
        vals.append(float(px[np.asarray(f) < tau].sum()) / covered)
    return float(np.median(vals))


def view_wrong_px(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], tau: float) -> List[float]:
    """Per view: the share of the covered pixels on hidden units at threshold tau."""
    return [float(px[np.asarray(f) < tau].sum()) / max(float(px.sum()), 1.0) for f, px in zip(fs, pixels)]


def matched_tau(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], target: float) -> Dict[str, float]:
    """The largest tau (one value for every given view) whose MEDIAN wrong-pixel share is at or below the target. The
    candidates are the quantiles of all scores (as select_tau's), plus one that hides nothing. Returns tau, the median
    reached and the target. Used with validation views for the go rule (no held label is read)."""
    allf = np.concatenate([np.asarray(f, np.float64).ravel() for f in fs])
    cand = np.unique(np.quantile(allf, np.linspace(0.0, 1.0, 512)))
    cand = np.concatenate([[allf.min() - 1.0], cand])
    lo, hi = 0, len(cand) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _median_wrong_px(fs, pixels, float(cand[mid])) <= float(target):
            lo = mid
        else:
            hi = mid - 1
    return {"tau": float(cand[lo]), "median_wrong_px": _median_wrong_px(fs, pixels, float(cand[lo])),
            "target_wrong_px": float(target)}


def wrong_px_stats(values: Sequence[float]) -> Dict[str, float]:
    a = np.asarray(list(values), np.float64)
    return {"median": float(np.median(a)), "p95": float(np.percentile(a, 95)), "max": float(a.max()), "views": int(a.size)}


def view_numbers(drawn: np.ndarray, pixels: np.ndarray, tri_count: np.ndarray, vis: np.ndarray,
                 facing: np.ndarray) -> Dict[str, float]:
    """One view. drawn: (U,) booleans; pixels: covered pixels per unit; tri_count: triangles per unit; vis: pixels > 0;
    facing: a triangle of the unit faces the camera."""
    drawn = np.asarray(drawn, bool)
    hidden = ~drawn
    tri = np.asarray(tri_count, np.float64)
    px = np.asarray(pixels, np.float64)
    vis = np.asarray(vis, bool)
    facing = np.asarray(facing, bool)
    total_tri = float(tri.sum())
    covered = float(px.sum())
    n_face = int(facing.sum())
    return {
        "skipped_tri_share": float(tri[hidden].sum() / total_tri) if total_tri > 0 else 0.0,
        "cells_hidden_share": float(hidden.mean()) if hidden.size else 0.0,
        "cells_wrongly_hidden": int((hidden & vis).sum()),
        "cells_wrongly_kept": int((drawn & ~vis).sum()),
        "wrong_px": float(px[hidden].sum() / covered) if covered > 0 else 0.0,
        "facing_skipped_share": float((hidden & facing).sum() / n_face) if n_face > 0 else 0.0,
    }


def fold(values: Sequence[float]) -> Dict[str, float]:
    a = np.asarray(list(values), np.float64)
    if a.size == 0:
        raise ValueError("no views")
    return {"median": float(np.median(a)), "min": float(a.min()), "max": float(a.max()), "views": int(a.size)}


def go_rule(rows: Sequence[Dict[str, Any]], *, min_pp: float, max_ratio: float, at_least: int, of: int) -> Dict[str, Any]:
    """The count's verdict: a statue passes when its worst-seed skip gain (points) is at least min_pp AND its GPU device
    pass cost ratio (sine over atlas, batch 1) is at most max_ratio. GO when at least `at_least` of `of` statues pass
    and `of` were measured; NO GO otherwise (also when a value is missing). A count, not a winner."""
    passed, detail = [], []
    for r in rows:
        gain, ratio = r.get("delta_pp_worst"), r.get("cost_ratio")
        ok = gain is not None and ratio is not None and np.isfinite(gain) and np.isfinite(ratio) \
            and float(gain) >= float(min_pp) and float(ratio) <= float(max_ratio)
        if ok:
            passed.append(str(r.get("unit")))
        detail.append(f"{r.get('unit')}: gain {gain} pp, cost ratio {ratio}, {'pass' if ok else 'fail'}")
    go = len(rows) >= int(of) and len(passed) >= int(at_least)
    return {"verdict": "GO" if go else "NO GO", "passed": len(passed), "total": int(of),
            "passed_units": passed, "detail": "; ".join(detail)}


def converged(best_epoch: int, max_epochs: int, patience: int) -> bool:
    """Under-training guard: the best validation epoch must lie before the last `patience` epochs of the budget.
    best_epoch > max_epochs - patience means the run was still improving at its end: not converged."""
    return int(best_epoch) <= int(max_epochs) - int(patience)


def flat_at_end(val_losses: Sequence[float], patience: int, limit: float) -> Tuple[bool, float]:
    """Measured under-training guard (the owner's pick, 2026-11-27, made after the full run's training: with a cosine
    learning-rate decay the best epoch always lies near the end, so `converged` could never pass). Returns (ok, gain):
    gain is the relative fall of the validation loss over the last `patience` epochs, (loss `patience` epochs before
    the end minus the lowest loss) / the lowest loss; ok when gain <= limit. Too short a history is not ok."""
    vals = [float(v) for v in val_losses]
    if len(vals) <= int(patience) or min(vals) <= 0.0:
        return False, float("inf")
    best = min(vals)
    gain = (vals[len(vals) - 1 - int(patience)] - best) / best
    return bool(gain <= float(limit)), float(gain)


def time_calls(call: Callable[[], Any], warmup: int, repeats: int) -> List[float]:
    """Seconds of each whole call after `warmup` untimed calls (used for the CPU rows: preparation included there)."""
    for _ in range(int(warmup)):
        call()
    out: List[float] = []
    for _ in range(int(repeats)):
        t0 = time.perf_counter()
        call()
        out.append(time.perf_counter() - t0)
    return out


def time_device_pass(prepare: Callable[[], Any], device_pass: Callable[[Any], Any], warmup: int,
                     repeats: int) -> Dict[str, List[float]]:
    """GPU rows. Each repeat: the host preparation (inputs built and uploaded) runs OUTSIDE the timed interval; only the
    device pass (device_pass must end with torch.cuda.synchronize) is timed. Returns both lists in seconds: the device
    pass ("device") and the preparation ("prep", reported only)."""
    for _ in range(int(warmup)):
        device_pass(prepare())
    dev_s: List[float] = []
    prep_s: List[float] = []
    for _ in range(int(repeats)):
        t0 = time.perf_counter()
        prepared = prepare()
        t1 = time.perf_counter()
        device_pass(prepared)
        t2 = time.perf_counter()
        prep_s.append(t1 - t0)
        dev_s.append(t2 - t1)
    return {"device": dev_s, "prep": prep_s}


def per_camera_us(seconds: Sequence[float], cameras: int) -> np.ndarray:
    return np.asarray(seconds, np.float64) * 1.0e6 / float(max(cameras, 1))


def p50_p95(values: Sequence[float]) -> Dict[str, float]:
    a = np.asarray(list(values), np.float64)
    return {"p50": float(np.percentile(a, 50)), "p95": float(np.percentile(a, 95)), "n": int(a.size)}
