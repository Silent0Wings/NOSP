"""
Idea 101 (learned skipping of GPU occlusion queries): the gate sentence, its note, its GateSpec, the two band thresholds, the
reached groups, the arm names and the tool's arguments, the pass time and the binary layouts the tool reads. Numbers in,
numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_occlusion_query_skip.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    ARMS_FIXED, QUERY_COLUMNS      the two A/A arms and the tool's query CSV layout (plan section 3)
    learned_arm, probs_name        the arm and the --probs name of one seed
    arm_names, arm_tokens          the arms of one run and their '--arm' tokens
    probs_tokens, tau_tokens       the '--probs' and '--tau' tokens (see TODO(main session) in tau_tokens)
    choose_band                    tau_lo and tau_hi per seed on the calibration poses (plan 3.3)
    reached_groups, hole_shares    the groups the band walk reaches, and the holes (visible groups it does not reach)
    pass_times                     per view GPU plus CPU ns of one arm, summed for the pooled statistic
    tree_bytes, probs_bytes        the binary files the tool reads (plan 3.5 and section 3)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at "
        "distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum "
        "over views of the GPU plus CPU time of the occlusion pass (a depth pre-pass of the previous view's visible groups, then "
        "one GL_ANY_SAMPLES_PASSED query per tested node box, read back level by level, then the kept groups drawn) with the "
        "learned skip (nodes with keep_prob above tau_hi taken as visible and below tau_lo as hidden, not queried) / the same "
        "pass querying every node the walk reaches < 1, and the upper end of its 95 % bootstrap CI over whole directions "
        "(10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control "
        "(the full query pass timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else "
        "INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. "
        "Holes (visible groups taken as hidden) are reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_query_skip.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_allquery", "<", 1.0), Criterion("ci_upper_vs_allquery", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same occlusion pass querying every node the walk reaches (GPU plus CPU time), on the same cap views, "
             "timed in the same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned skip pass) / (query-every-node pass), with a percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control (allquery_b / allquery, the same statistic) is read before the gate; the nodes queried per view, the ONNX "
          "inference time per view, the kept triangles and the hole shares are reported, never gated")

ARMS_FIXED: Tuple[str, ...] = ("allquery", "allquery_b")
QUERY_COLUMNS: Tuple[str, ...] = ("view", "arm", "queries", "kept_triangles", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median")


def learned_arm(seed: Any) -> str:
    return f"learned_seed{int(seed)}"


def probs_name(seed: Any) -> str:
    """The name a seed's keep-probability file is given on the tool's command line."""
    return f"seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool times for every view: the query pass twice (A/A), then one learned arm per seed."""
    return [*ARMS_FIXED, *(learned_arm(s) for s in seeds)]


def arm_tokens(seeds: Sequence[Any]) -> List[str]:
    """Flat '--arm' tokens: allquery=allquery, allquery_b=allquery (the A/A pair), learned_seedS=learned:seedS."""
    out: List[str] = ["--arm", "allquery=allquery", "--arm", "allquery_b=allquery"]
    for s in seeds:
        out += ["--arm", f"{learned_arm(s)}=learned:{probs_name(s)}"]
    return out


def probs_tokens(paths: Mapping[Any, Any]) -> List[str]:
    """Flat '--probs NAME=PATH' tokens, one per seed, in seed order (the file is (views, N) float32, see probs_bytes)."""
    out: List[str] = []
    for s in sorted(paths, key=lambda v: int(v)):
        out += ["--probs", f"{probs_name(s)}={paths[s]}"]
    return out


def tau_tokens(bands: Mapping[Any, Tuple[float, float]]) -> List[str]:
    """Flat '--tau NAME=LO,HI' tokens, one per seed.

    TODO(main session): the plan names '--probs NAME=PATH' and '--tree PATH' but no flag for the two thresholds; '--tau' is
    proposed here and must be confirmed against the C++ worker's tool before the first run."""
    out: List[str] = []
    for s in sorted(bands, key=lambda v: int(v)):
        lo, hi = bands[s]
        out += ["--tau", f"{probs_name(s)}={float(lo):.17g},{float(hi):.17g}"]
    return out


# -- thresholds (plan 3.3) --------------------------------------------------------------------------------------------

def _largest_ok(cands: np.ndarray, ok: Any) -> float:
    """The largest candidate for which ok holds, when ok holds up to some point and fails after it. cands[0] must hold."""
    lo, hi = 0, cands.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ok(float(cands[mid])):
            lo = mid
        else:
            hi = mid - 1
    return float(cands[lo])


def _smallest_ok(cands: np.ndarray, ok: Any) -> float:
    """The smallest candidate for which ok holds, when ok fails up to some point and holds after it. cands[-1] must hold."""
    lo, hi = 0, cands.size - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if ok(float(cands[mid])):
            hi = mid
        else:
            lo = mid + 1
    return float(cands[lo])


def choose_band(probs: Any, labels: Any, tree: Any, *, drop_budget: float = 0.001,
                rise_budget: float = 0.01) -> Tuple[float, float]:
    """(tau_lo, tau_hi) for one seed, on the calibration poses.

    probs (V, N) in [0, 1] are the keep probabilities of the calibration poses; labels (V, N) bool are their node
    visibilities (a node is visible when any group under it is). tree supplies N only (its left array). Plan 3.3 sets
    the two budgets: tau_lo is the largest threshold under which at most `drop_budget` (0.1 %) of the visible nodes fall
    below it (dropped without a query); tau_hi is the smallest threshold above which at most `rise_budget` (1 %) of the
    hidden nodes rise (kept without a query). Both are read from the candidates 0 (or 1) and every distinct probability.
    The shares only move one way with the threshold, so a binary search finds each. The band is then ordered:
    tau_hi is raised to tau_lo when it lies below it. With no visible node the drop share is 0 and tau_lo is the largest
    candidate; with no hidden node the rise share is 0 and tau_hi is the smallest candidate (as idea 100's choose_tau).

    TODO(main session): plan 3.3 gives the signature choose_band(probs, labels, tree, budget_hidden=0.001,
    budget_visible=0.01), whose names do not match its own text (0.1 % of visible nodes, 1 % of hidden nodes). This
    function takes the text's values under drop_budget and rise_budget. ValueError for a negative budget, a shape
    mismatch or a probability outside [0, 1]."""
    p = np.asarray(probs, np.float64)
    vis = np.asarray(labels, bool)
    n = int(np.asarray(tree.left).shape[0])
    if float(drop_budget) < 0.0 or float(rise_budget) < 0.0:
        raise ValueError("budgets must not be negative")
    if p.ndim != 2 or p.shape[1] != n or vis.shape != p.shape:
        raise ValueError(f"probs {p.shape} and labels {vis.shape} must be (V, {n}) over the tree's nodes")
    if p.shape[0] == 0 or not (np.isfinite(p).all() and (p >= 0.0).all() and (p <= 1.0).all()):
        raise ValueError("probs must be a non-empty array of finite values in [0, 1]")
    n_vis = int(vis.sum())
    n_hid = int(vis.size - n_vis)
    cands_lo = np.unique(np.concatenate([[0.0], p.reshape(-1)]))
    cands_hi = np.unique(np.concatenate([[1.0], p.reshape(-1)]))

    def drop_share(t: float) -> float:
        return 0.0 if n_vis == 0 else float((vis & (p < t)).sum()) / n_vis

    def rise_share(t: float) -> float:
        return 0.0 if n_hid == 0 else float((~vis & (p > t)).sum()) / n_hid

    tau_lo = _largest_ok(cands_lo, lambda t: drop_share(t) <= float(drop_budget))
    tau_hi = _smallest_ok(cands_hi, lambda t: rise_share(t) <= float(rise_budget))
    return tau_lo, max(tau_hi, tau_lo)


def reached_groups(probs: Any, tau_lo: float, tree: Any) -> np.ndarray:
    """(V, G) bool: the groups the band walk reaches. From the root, a tested node with keep_prob below tau_lo drops its
    whole subtree; a tested node at or above tau_lo tests its children (above tau_hi it is kept without a query, between
    the two it is queried, and either way its children are tested). A tested leaf at or above tau_lo keeps its group.
    This is idea 100's walk_batch with the same rule. Children have larger ids than their parent, so one pass in id order
    tests every node."""
    p = np.asarray(probs, np.float64)
    left, right, group = (np.asarray(a, np.int64) for a in (tree.left, tree.right, tree.group))
    n = int(left.shape[0])
    if p.ndim != 2 or p.shape[1] != n:
        raise ValueError(f"probs must be (V, {n}), got {p.shape}")
    passes = p >= float(tau_lo)
    tested = np.zeros((p.shape[0], n), bool)
    tested[:, 0] = True
    for k in range(n):
        if left[k] >= 0:
            go = tested[:, k] & passes[:, k]
            tested[:, int(left[k])] |= go
            tested[:, int(right[k])] |= go
    leaves = np.flatnonzero(left < 0)
    out = np.zeros((p.shape[0], int(np.count_nonzero(group >= 0))), bool)
    out[:, group[leaves]] = tested[:, leaves] & passes[:, leaves]
    return out


def hole_shares(visible: Any, reached: Any) -> Tuple[float, float]:
    """(pooled, worst view) share of the visible groups the band walk does not reach (reported only). A view with no
    visible group counts 0. ValueError on a shape mismatch."""
    vis = np.asarray(visible, bool)
    rea = np.asarray(reached, bool)
    if vis.shape != rea.shape or vis.ndim != 2:
        raise ValueError(f"visible {vis.shape} and reached {rea.shape} must be the same (V, G) shape")
    dropped = vis & ~rea
    total = int(vis.sum())
    pooled = float(dropped.sum()) / total if total else 0.0
    per_view = vis.sum(axis=1)
    worst = float(np.max(np.where(per_view > 0, dropped.sum(axis=1) / np.maximum(per_view, 1), 0.0))) if vis.shape[0] else 0.0
    return pooled, worst


# -- pass time, binary layouts --------------------------------------------------------------------------------------

def pass_times(gpu_ns: Any, cpu_ns: Any, arm: str = "") -> np.ndarray:
    """Per view GPU plus CPU ns of one arm's occlusion pass (float64). ValueError on a shape mismatch or a value that is not
    finite and not positive."""
    g = np.asarray(gpu_ns, np.float64)
    c = np.asarray(cpu_ns, np.float64)
    if g.shape != c.shape:
        raise ValueError(f"arm {arm!r}: GPU {g.shape} and CPU {c.shape} differ")
    total = g + c
    if not (np.isfinite(total).all() and (total > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a pass time is not finite and positive")
    return total


def tree_bytes(tree: Any) -> bytes:
    """The tree file the tool reads (plan section 3): N as int32, then left, right and group as int32 (N each), then
    box_min and box_max as float32 (N x 3 each). Little endian, no header."""
    left, right, group = (np.asarray(a, np.int64).reshape(-1) for a in (tree.left, tree.right, tree.group))
    n = int(left.shape[0])
    bmin = np.asarray(tree.box_min, np.float64).reshape(-1, 3)
    bmax = np.asarray(tree.box_max, np.float64).reshape(-1, 3)
    if right.shape[0] != n or group.shape[0] != n or bmin.shape[0] != n or bmax.shape[0] != n or n == 0:
        raise ValueError("tree arrays must all cover the same N nodes")
    parts = [np.asarray([n], "<i4").tobytes()]
    parts += [np.asarray(a, "<i4").tobytes() for a in (left, right, group)]
    parts += [np.asarray(a, "<f4").reshape(-1).tobytes() for a in (bmin, bmax)]
    return b"".join(parts)


def probs_bytes(probs: Any, n_nodes: int) -> bytes:
    """The keep-probability file the tool reads for one seed: (views, N) float32, row-major, little endian, row k for the
    k-th row of the tool's --view-rows file. ValueError on a shape mismatch or a value outside [0, 1]."""
    p = np.asarray(probs, np.float32)
    if p.ndim != 2 or p.shape[1] != int(n_nodes) or p.shape[0] == 0:
        raise ValueError(f"probs must be a non-empty (V, {int(n_nodes)}) array, got {p.shape}")
    if not (np.isfinite(p).all() and (p >= 0.0).all() and (p <= 1.0).all()):
        raise ValueError("probs must be finite and in [0, 1]")
    return np.ascontiguousarray(p, dtype="<f4").tobytes()
