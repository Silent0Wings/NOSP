"""
Idea 183 step 2: the gate's arithmetic, as pure functions (numpy only; tested by tests/test_gate_math.py).

Option A (configs/gate.yaml, CONFIRMED by the owner 2026-11-25): PASS when arm `field` is faster than the whole-mesh draw
on at least 4 of the 5 large self-hiding meshes. One mesh passes when the median over the 108 held-out views of field /
whole is below 1 for the WORST seed (the largest median), AND the LARGEST 95 % bootstrap upper end over all seeds is below
1 (idea 179's rule, flow_math.seed_cells: a seed with a lower median but an upper end at or above 1 fails the mesh). The
A/A twin whole_b is checked with idea 179's own statistic, flow_math.aa_check (the mean ratio; error |mean - 1|; the
half-width of its 95 % bootstrap range), within 0.25 % and 0.5 %, else INCOMPLETE. Holes (wrongly hidden pixels) are
reported only and never enter any of these numbers.

Every number of the gate is READ from configs/gate.yaml by the flow (except the statistics block of configs/timed.json,
which holds the bootstrap resamples and seed, and the A/A limits written in prose in gate.yaml).
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

EXIT = {"PASS": 0, "FAIL": 4, "INCOMPLETE": 3, "ERROR": 1}
MEDIAN_LIMIT = 1.0
UPPER_LIMIT = 1.0


DECIDED = ("PASS", "FAIL")


def is_decided(existing: Optional[Dict[str, Any]]) -> bool:
    """True when an existing verdict.json holds a gate decision (PASS or FAIL). Such a verdict is archived, never
    silently overwritten, and a refusal does not replace it."""
    return bool(existing) and existing.get("verdict") in DECIDED


def refusal_action(existing: Optional[Dict[str, Any]]) -> str:
    """What a refused full run does with the verdict already on disk: "keep" (write nothing, exit 3) when it is a
    decided PASS or FAIL, else "write" (an INCOMPLETE verdict)."""
    return "keep" if is_decided(existing) else "write"


def arm_stats_row(stats: Dict[str, float], triangles: int) -> Dict[str, float]:
    """One arm's stats-pass row (sums over views, idea 179's _stats.csv) as per-frame numbers. triangles_drawn is
    summed over the SAMPLED frames only, so it is divided by sampled_frames (not by frames)."""
    frames = max(float(stats.get("frames", 0.0)), 1.0)
    sampled = max(float(stats.get("sampled_frames", 0.0)), 1.0)
    drawn = float(stats.get("triangles_drawn", 0.0)) / sampled
    covered = float(stats.get("covered_px", 0.0))
    return {"frames": frames, "sampled_frames": sampled, "triangles_drawn": drawn,
            "skipped_share": 1.0 - drawn / max(float(triangles), 1.0),
            "wrong_px_share": float(stats.get("wrong_px", 0.0)) / covered if covered > 0 else 0.0}


def ratios(numerator: Dict[str, float], denominator: Dict[str, float]) -> List[float]:
    """Per-view ratio numerator / denominator over the views both have, in a fixed (sorted by key) order."""
    common = sorted(set(numerator) & set(denominator), key=_view_key)
    out = []
    for v in common:
        d = float(denominator[v])
        if d <= 0.0:
            raise ValueError(f"view {v}: a non-positive frame time ({d})")
        out.append(float(numerator[v]) / d)
    return out


def _view_key(v: Any) -> Tuple[int, Any]:
    try:
        return (0, int(v))
    except (TypeError, ValueError):
        return (1, str(v))


def draw_index(seed: int, stream: str, r: int, i: int, n: int) -> int:
    """Index (in 0 .. n-1) of the i-th value of the r-th bootstrap resample: sha256("seed:stream:r:i") mod n."""
    return int.from_bytes(hashlib.sha256(f"{seed}:{stream}:{r}:{i}".encode("ascii")).digest()[:8], "big") % n


def bootstrap_median(values: Sequence[float], resamples: int, seed: int, stream: str) -> Tuple[float, float, float]:
    """(median, 2.5 %, 97.5 %) of the median of `values` by percentile bootstrap. Deterministic and counter-based, the
    same scheme as idea 179's flow_math.median_with_range (copied from idea 174): resample index (r, i) is
    sha256("seed:stream:r:i") mod n, so no random generator is involved and the same inputs always give the same numbers."""
    vals = [float(v) for v in values]
    n = len(vals)
    if n == 0:
        raise ValueError(f"{stream}: no values to bootstrap")
    mid = float(np.median(vals))
    if n == 1:
        return mid, mid, mid
    meds = []
    for r in range(int(resamples)):
        row = [vals[draw_index(seed, stream, r, i, n)] for i in range(n)]
        meds.append(float(np.median(row)))
    meds.sort()
    lo = meds[int(0.025 * (len(meds) - 1))]
    hi = meds[int(math.ceil(0.975 * (len(meds) - 1)))]
    return mid, lo, hi


def seed_cell(per_seed: Dict[str, Sequence[float]], resamples: int, seed: int, stream: str,
              expected_seeds: Optional[int] = None) -> Dict[str, Any]:
    """One mesh's cell. Per seed: the median and bootstrap range of field / whole. The gate reads the WORST seed's median
    (largest) and the LARGEST upper end over all seeds (idea 179's rule, flow_math.seed_cells): a seed with a lower
    median but an upper end at or above 1 fails the mesh. In full mode expected_seeds is the gate's seed count."""
    if not per_seed:
        raise ValueError(f"{stream}: no seeds")
    if expected_seeds is not None and len(per_seed) != int(expected_seeds):
        raise ValueError(f"{stream}: {len(per_seed)} seed(s), the gate needs {expected_seeds}")
    seeds: Dict[str, Dict[str, float]] = {}
    for s, vals in per_seed.items():
        med, lo, hi = bootstrap_median(vals, resamples, seed, f"{stream}|{s}")
        seeds[str(s)] = {"median": med, "lo": lo, "hi": hi, "views": len(vals)}
    worst = max(seeds, key=lambda s: seeds[s]["median"])
    return {"seeds": seeds, "worst_seed": worst, "worst_median": seeds[worst]["median"],
            "worst_hi": max(seeds[s]["hi"] for s in seeds)}


def mesh_passes(cell: Optional[Dict[str, Any]]) -> Optional[bool]:
    """None when the mesh has no cell (a missing mesh cannot pass, and is an ERROR upstream)."""
    if cell is None:
        return None
    return cell["worst_median"] < MEDIAN_LIMIT and cell["worst_hi"] < UPPER_LIMIT


def gate_pass(mesh_results: Dict[str, Optional[bool]], at_least: int, of: int, required: Sequence[str]) -> Dict[str, Any]:
    """The gate: at least `at_least` of the `of` required meshes pass. A required mesh with no result counts as a fail
    here, and the verdict maps it to ERROR before this is read."""
    if of != len(required):
        raise ValueError(f"gate.yaml says of: {of} but {len(required)} meshes are required")
    passed = sorted(m for m in required if mesh_results.get(m) is True)
    failed = sorted(m for m in required if mesh_results.get(m) is not True)
    return {"passed": len(passed), "total": of, "at_least": at_least, "passed_meshes": passed,
            "failed_meshes": failed, "gate_pass": len(passed) >= at_least}


def verdict(*, errors: Sequence[str], incomplete: Sequence[str], quick: bool, gate: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """(verdict, reason). Order: a broken or missing result is ERROR; a quick run is INCOMPLETE by design; an environment
    or control problem is INCOMPLETE; otherwise the gate decides PASS or FAIL. Holes never appear here."""
    if errors:
        return "ERROR", "; ".join(errors)
    if quick:
        return "INCOMPLETE", "quick run: wiring and rates only, never a result"
    if incomplete:
        return "INCOMPLETE", "; ".join(incomplete)
    if gate is None:
        return "ERROR", "the gate was not computed"
    if gate["gate_pass"]:
        return "PASS", f"field faster than the whole mesh on {gate['passed']} of {gate['total']} large meshes"
    return "FAIL", f"field faster than the whole mesh on {gate['passed']} of {gate['total']} large meshes (needs {gate['at_least']})"


def disclaimer(gate_spec: Dict[str, Any]) -> str:
    """The limitation disclaimer, read from configs/gate.yaml (the flow never retypes it)."""
    text = gate_spec.get("limitation_disclaimer")
    if not text or not str(text).strip():
        raise ValueError("gate.yaml has no limitation_disclaimer")
    return " ".join(str(text).split())


def parse_profile(lines: Sequence[str]) -> List[Dict[str, float]]:
    """The PROFILE lines of `nosp_x179_curved_field.exe --mode profile`: name=... gpu_us=... gpu_minus_draw_us=..."""
    out: List[Dict[str, float]] = []
    for ln in lines:
        if not ln.startswith("PROFILE"):
            continue
        row: Dict[str, float] = {}
        name = None
        for tok in ln.split()[1:]:
            if "=" not in tok:
                continue
            k, v = tok.split("=", 1)
            if k == "name":
                name = v
            else:
                try:
                    row[k] = float(v)
                except ValueError:
                    pass
        if name is not None:
            row["name"] = name  # type: ignore[assignment]
            out.append(row)  # type: ignore[arg-type]
    return out
