"""
Idea 121 (one mesh on the GPU, a predicted 1/0 mask per spatial cell): the gate sentence, its note, its GateSpec, the mask
layout the tool reads, the degenerate-mask and hole guards, the memory figure (reported), the arm names and the tool's
arguments. Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 101's
query_core does).
Plan: .ignore/implementation/plan_occlusion_cell_mask_one_mesh.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the redesigned gate sentence (plan section 2, verbatim), its tag and its GateSpec (one row
                                   per tier; the criteria are the two ratios against exact back-face culling)
    ARMS_FIXED, BACKFACE_ARM,      the two A/A arms, the backface arm and the tool's draw CSV layout (plan section 3); the
    DRAW_COLUMNS                   tool always draws full and full_b itself, so they take no '--arm' token
    mask_arm, copies_arm           the arm names of one seed
    arm_names, arm_tokens          the arms of one run and their '--arm' tokens
    mask_rows, mask_bytes          the (views, G) uint8 mask the tool reads (1 = draw the cell)
    hole_shares, hole_problem      the visible cells the mask draws as 0, and the guard against 10 x idea 100's hole budget
    degenerate_reason              the network-must-decide guard (the complement, keeps or drops everything, same on every view, or 90 % on one mask;
                                   the complement of the removable cells); '' when the mask is not degenerate
    memory_ratio, memory_ok        the resident bytes of the masked arm over those of the full mesh, and the 1.10 x check
                                   (both reported only, never a GateSpec criterion: the bytes hold by construction)
    gpu_times                      per view GPU ns of one arm (the pooled statistic is GPU time only)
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

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED by the owner
# (round 51, item 5): the baseline is exact back-face culling at the camera point, and the degenerate-mask and hole guards are
# part of the gate. [ambigious] [need revision]: the owner reads it before any run.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each"
        " mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 (N = 512"
        " repeated draws per timer query) of drawing the predicted cells of the one shared mesh (one glMultiDrawElements"
        " over the cells marked 1, the network's mask) / that of exact back-face culling at the camera point alone (idea"
        " 100's backface_point arm, drawn in the same rounds on the same views) < 1, and the upper end of its 95 % bootstrap"
        " CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with"
        " two draws of one mesh never timed back to back; per tier, a pooled A/A control (two separate uploads of the full"
        " mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has"
        " fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes"
        " are reported; the run ends INCOMPLETE, recorded BLOCKED, when on any mesh and seed the pooled hole share on the"
        " cap views exceeds 10 x idea 100's hole budget, or more than 90 % of the views share one mask, keeps or drops everything,"
        " or equals the complement of the removable cells. The ratio to the full mesh, the resident GPU bytes of the masked"
        " arm against the full mesh (against 1.10 x, reported only), the copies, the cells arm, full over full_copy, the draw ranges, the inference time and the"
        " ablations are reported, never gated.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision]; not yet run "
            "(plan_occlusion_cell_mask_one_mesh.md section 2)")

UNITS_EXPECTED = 3
MEMORY_FACTOR = 1.10
HOLE_FACTOR = 10.0  # the hole guard: the pooled hole share may reach this many times idea 100's hole budget

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact back-face culling at the camera point alone (idea 100's backface_point arm, the tool's own culling and "
             "ball veto), drawn in the same rounds on the same cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (masked draw) / (exact back-face culling at the camera point), with a percentile CI from resampling "
          "the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (full_b / full, the same statistic) is read before the gate; the ratio to the full mesh, the "
          "memory ratio (reported against 1.10 x), the copies and the ablations are reported, never gated; holes are reported, "
          "and the hole and degenerate-mask guards end the run INCOMPLETE before any draw")

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b", "full_copy")
BACKFACE_ARM = "backface_point"
DRAW_COLUMNS: Tuple[str, ...] = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns", "ranges")


def mask_arm(seed: Any) -> str:
    """The masked arm of one seed: the predicted cells of the one shared buffer."""
    return f"mask_seed{int(seed)}"


def cells_arm(seed: Any) -> str:
    """The reported arm of one seed: the kept cells with exact per-triangle back-face removal (idea 100's net arm), which splits
    the cell mask's effect from the back-face removal's."""
    return f"cells_backface_seed{int(seed)}"


def copies_arm(seed: Any) -> str:
    """The reported arm of one seed: idea 96-style per-view uploaded copies of the same kept cells."""
    return f"copies_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool draws for every view: the full mesh twice (A/A), then per seed the masked arm and its copies,
    then the backface arm (idea 100's baseline)."""
    out: List[str] = list(ARMS_FIXED)
    for s in seeds:
        out += [mask_arm(s), copies_arm(s), cells_arm(s)]
    return out + [BACKFACE_ARM]


def arm_tokens(seeds: Sequence[Any], mask_paths: Mapping[Any, Any]) -> List[str]:
    """Flat '--arm' tokens in the tool's syntax for the per-view arms only, in arm_names order. The tool draws full and
    full_b itself and rejects those names as user arms. NAME=mask:PATH and NAME=copies:PATH read the same (views, G) uint8
    file (see mask_bytes); the tool splits at the first ':' after the kind, as a path has a drive colon."""
    out: List[str] = []
    for s in seeds:
        path = mask_paths[s] if s in mask_paths else mask_paths[str(s)]
        out += ["--arm", f"{mask_arm(s)}=mask:{path}", "--arm", f"{copies_arm(s)}=copies:{path}",
                "--arm", f"{cells_arm(s)}=cells:{path}"]
    out += ["--arm", f"{BACKFACE_ARM}={BACKFACE_ARM}"]
    return out


# -- the mask (plan 3.2) ----------------------------------------------------------------------------------------------

def mask_rows(kept_groups: Any) -> np.ndarray:
    """(views, G) uint8 mask, row-major: 1 = draw the cell, 0 = skip it. kept_groups is the walk's (views, G) bool (or
    anything that is 0 or 1 per cell). ValueError for a non-2-D or empty array."""
    kept = np.asarray(kept_groups)
    if kept.ndim != 2 or kept.shape[0] == 0 or kept.shape[1] == 0:
        raise ValueError(f"kept_groups must be a non-empty (views, G) array, got {kept.shape}")
    return np.ascontiguousarray(kept.astype(bool).astype(np.uint8))


def mask_bytes(mask: Any) -> bytes:
    """The mask file the tool reads: uint8 (views, G), row-major, no header; row k is row k of the tool's --view-rows file.
    ValueError for a non-2-D or empty array or a value other than 0 and 1."""
    m = np.asarray(mask)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] == 0:
        raise ValueError(f"mask must be a non-empty (views, G) array, got {m.shape}")
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the mask holds only 0 and 1")
    return np.ascontiguousarray(m, dtype=np.uint8).tobytes()


def hole_shares(visible: Any, mask: Any) -> Tuple[float, float]:
    """(pooled, worst view) share of the visible cells the mask draws as 0. A view with no visible cell counts 0.
    ValueError on a shape mismatch."""
    vis = np.asarray(visible, bool)
    drawn = np.asarray(mask).astype(bool)
    if vis.shape != drawn.shape or vis.ndim != 2:
        raise ValueError(f"visible {vis.shape} and mask {drawn.shape} must be the same (views, G) shape")
    holes = vis & ~drawn
    total = int(vis.sum())
    pooled = float(holes.sum()) / total if total else 0.0
    per_view = vis.sum(axis=1)
    worst = float(np.max(np.where(per_view > 0, holes.sum(axis=1) / np.maximum(per_view, 1), 0.0))) if vis.shape[0] else 0.0
    return pooled, worst


def hole_problem(pooled: Any, hole_budget: Any, factor: float = HOLE_FACTOR) -> str:
    """'' when the pooled hole share is at most factor x idea 100's hole budget, else the reason the run ends INCOMPLETE.
    ValueError for a negative budget or factor."""
    if not (float(hole_budget) >= 0.0 and float(factor) >= 0.0):
        raise ValueError("the hole budget and the factor must not be negative")
    limit = float(factor) * float(hole_budget)
    if float(pooled) > limit:
        return (f"the pooled hole share on the cap views is {float(pooled):.5f}, above {factor:g} x idea 100's hole budget "
                f"({float(hole_budget):g}) = {limit:.5f}")
    return ""


def degenerate_reason(mask: Any, removable: Any) -> str:
    """The network-must-decide guard (owner round 51). '' when the mask is not degenerate; otherwise the reason the run ends
    INCOMPLETE (BLOCKED: degenerate): a mask that equals the complement of the removable cells (the baseline's own rule, no
    change beyond it), keeps or drops everything (share drawn 0 or 1), is the same on every view, or has more than 90 % of the
    views on one mask. ValueError on a shape mismatch."""
    m = np.asarray(mask).astype(bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] != rem.size:
        raise ValueError(f"mask {m.shape} must be (views, {rem.size}) with at least one view")
    if (m == ~rem[None, :]).all():  # checked first: it is also 'the same on every view', and says more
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


# -- memory (plan 3 Memory; reported, never a gate criterion) --------------------------------------------------------

def memory_ratio(bytes_mask: Any, bytes_full: Any) -> float:
    """The masked arm's resident bytes over the full mesh's. ValueError when the full mesh's bytes are not positive."""
    if not float(bytes_full) > 0.0:
        raise ValueError(f"the full mesh's bytes must be positive, got {bytes_full!r}")
    return float(bytes_mask) / float(bytes_full)


def memory_ok(bytes_mask: Any, bytes_full: Any, factor: float = MEMORY_FACTOR) -> bool:
    """True when the masked arm's resident bytes are at most factor x those of the full mesh (the 1.10 x figure, reported)."""
    if not float(factor) >= 0.0:
        raise ValueError("factor must not be negative")
    if not float(bytes_full) > 0.0:
        raise ValueError(f"the full mesh's bytes must be positive, got {bytes_full!r}")
    return float(bytes_mask) <= float(factor) * float(bytes_full)


# -- pass time -------------------------------------------------------------------------------------------------------

def gpu_times(gpu_ns: Any, arm: str = "") -> np.ndarray:
    """Per view GPU ns of one arm (float64). The pooled statistic is GPU time only (plan section 2). ValueError when a value
    is not finite and positive."""
    g = np.asarray(gpu_ns, np.float64).reshape(-1)
    if not (np.isfinite(g).all() and (g > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a GPU time is not finite and positive")
    return g
