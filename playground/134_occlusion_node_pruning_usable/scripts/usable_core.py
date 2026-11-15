"""
Idea 134 (idea 100b: idea 100's node network plus the usable-network rule, owner decision 40d, 2026-11-15). Pure: numpy
only, no random draw, no import of another idea. The gate sentence is idea 100's, copied verbatim (a test checks it against
idea 100's node_core.GATE); the only new rule is the retrain rule below.

    GATE, DECLARED              idea 100's gate sentence (verbatim copy) and its declaration note
    attempt_seeds               the training seeds of one original seed, in order: the original, then its fixed retries
    check_retry_map             problems with the fixed retry lists (missing, too short, a seed used twice)
    degenerate_reason           the network-must-decide guard of idea 121 (same rule, same wording); '' when usable
    first_usable                the index of the first attempt that is usable, -1 when none is

The guard is applied to a network's own validation views (the held-out far poses it is calibrated on, the same views
idea 100's tau uses). Idea 122 has the same purpose with a different form (per frame, pooled masks); idea 121's form is
the one copied here because idea 121 reads these networks.
"""
from __future__ import annotations

from typing import Any, List, Mapping, Sequence

import numpy as np

# Idea 100's gate sentence, copied verbatim from playground/100_occlusion_node_pruning/scripts/node_core.py (GATE).
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on "
        "the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree "
        "nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the "
        "camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one "
        "mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if "
        "the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(idea 100's plan section 2); idea 134 keeps it unchanged and adds only the usable-network rule (owner decision "
            "40d, 2026-11-15)")


def attempt_seeds(seed: int, retry_map: Mapping[str, Sequence[int]], max_retries: int) -> List[int]:
    """The training seeds of one original seed: [seed, then the first max_retries entries of its fixed retry list]. The
    list is read from the config (keys are the seeds as strings). ValueError for a seed without a list or a list shorter
    than max_retries."""
    key = str(int(seed))
    if key not in retry_map:
        raise ValueError(f"no retry list for seed {key}")
    retries = [int(v) for v in retry_map[key]]
    if len(retries) < int(max_retries):
        raise ValueError(f"the retry list of seed {key} has {len(retries)} entries, max_retries is {max_retries}")
    return [int(seed)] + retries[: int(max_retries)]


def check_retry_map(seeds: Sequence[int], retry_map: Mapping[str, Sequence[int]], max_retries: int) -> List[str]:
    """Problems with the fixed retry lists of the given original seeds, '' free when there are none: a seed without a list,
    a list shorter than max_retries, a retry seed that is an original seed or appears twice in the lists used. The
    retrain seeds also pick the held-out split, so a repeated seed would repeat a split."""
    problems: List[str] = []
    originals = {int(s) for s in seeds}
    used: List[int] = []
    for s in seeds:
        key = str(int(s))
        if key not in retry_map:
            problems.append(f"seed {key} has no retry list")
            continue
        retries = [int(v) for v in retry_map[key]]
        if len(retries) < int(max_retries):
            problems.append(f"seed {key} has {len(retries)} retries, max_retries is {max_retries}")
        for v in retries[: int(max_retries)]:
            if v in originals:
                problems.append(f"retry {v} of seed {key} is an original seed")
            used.append(v)
    for v in sorted(set(used)):
        if used.count(v) > 1:
            problems.append(f"retry seed {v} appears {used.count(v)} times")
    return problems


def degenerate_reason(mask: Any, removable: Any) -> str:
    """The network-must-decide guard (idea 121's rule). `mask` is the drawn mask (V, G) bool (kept groups, plus every
    non-removable group); `removable` (G,) bool. '' when the network decides something; otherwise the reason: the mask is
    the complement of the removable cells (no change beyond the baseline's rule) on every view, keeps or drops everything,
    is the same on every view, or more than 90 % of the views share one mask. ValueError on a shape mismatch."""
    m = np.asarray(mask).astype(bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] != rem.size:
        raise ValueError(f"mask {m.shape} must be (views, {rem.size}) with at least one view")
    if (m == ~rem[None, :]).all():
        return "the mask equals the complement of the removable cells on every view"
    share = float(m.mean())
    if share in (0.0, 1.0):
        return f"the mask keeps or drops everything (share drawn {share:g})"
    if (m == m[0:1]).all():
        return "the mask is the same on every view"
    _, counts = np.unique(m, axis=0, return_counts=True)
    top = float(counts.max()) / float(m.shape[0])
    if top > 0.9:
        return f"more than 90 % of the views share one mask ({100.0 * top:.1f} % of {m.shape[0]} views)"
    return ""


def first_usable(reasons: Sequence[str]) -> int:
    """The index of the first attempt whose degenerate reason is '' (usable), -1 when every attempt is degenerate."""
    for i, r in enumerate(reasons):
        if not r:
            return i
    return -1
