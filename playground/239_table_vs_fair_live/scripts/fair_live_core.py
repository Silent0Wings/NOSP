"""
Idea 239 (owner request 2026-11-30): a fair re-time of idea 145's headline. Idea 145's table arm is timed against the
faster of two live occlusion cullers, each of which waits on its own query inside the frame. A fairer live baseline uses
the PREVIOUS view's query results: the groups the live culler found visible on view k-1 are drawn as one multi-draw on
view k (its pre-pass, without any query). Idea 145's tool already draws a mask arm that way, so nothing in the tool changes.

This module holds the rules that are new here, numpy only. Everything else (the frame cost, the faster live arm, the
pooled bootstrap, the A/A control, the tool's arguments and file formats) is idea 145's, imported from its scripts.

    LIVE, LIVE16, PREV, TABLE   the arm names; ARMS is every arm of the short run (the tool adds full and full_b)
    LIVE_TOKENS                 the tool's --arm tokens for the two live cullers (idea 145's)
    GATE, DECLARED, GATE_SPEC   the validity gate (A/A control and pins), one row per mesh
    groups_of, check_bits       size checks of the tool's (views x G) uint8 files, 1 = set
    previous_view_mask          live_prev: row k = visible[k-1], row 0 = visible[0] (stated in the README)
    holes_per_view              groups visible on view k that the previous view did not find visible (reported only)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
for _p in (_PLAYGROUND / "_shared", _PLAYGROUND / "145_table_vs_live_occlusion" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

LIVE = "live"
LIVE16 = "live16"
PREV = "live_prev"
TABLE = "table"
LIVE_TOKENS: Tuple[str, ...] = ("live=live", "live16=live:16")
ARMS: Tuple[str, ...] = ("full", "full_b", LIVE, LIVE16, PREV, TABLE)

GATE = ("for every mesh of the short run (T100k_1, T250k_1, T500k_1), on its 108 held-out far cap views, with idea 145's "
        "tool and timing settings: the pooled A/A control of the frame cost (full_b over full, summed over the views, per "
        "mesh over its directions) within 0.25 % of 1 with a bootstrap CI half-width of at most 0.5 % (10000 resamples, seed "
        "20261109), and the pinned inputs and every stage hold. PASS when every mesh holds these. The ratios of idea 145's "
        "table against the faster of its two live cullers (the headline, reproduced), the ratios of the table against the "
        "fair baseline live_prev (the live culler's previous-view visible set as one multi-draw, no query cost), and the "
        "holes of live_prev are reported and never gated.")

DECLARED = ("Declared 2026-11-30 by the main session as idea 239's fair re-time of idea 145's headline (owner request), "
            "before any run: the same tool, arms and settings as idea 145 with one added mask arm; the gate here is "
            "validity only, the ratios are the measurement")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("aa_abs_dev", "<=", 0.0025), Criterion("aa_half_width", "<=", 0.005)),
    quantifier_phrase="for every mesh of the short run",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="the faster of live and live16 (idea 145's headline) and live_prev (the previous-view fair baseline)",
    notes="validity only: per mesh, the pooled A/A control (full_b over full) within 0.25 % of 1 with a half-width of at "
          "most 0.5 %; the ratios and holes are reported")


def groups_of(size: int, views: int) -> int:
    """G from a (views x G) uint8 file of `size` bytes. ValueError when it does not divide or is empty."""
    if views < 1 or size < 1 or size % views:
        raise ValueError(f"{size} bytes is not {views} views x a whole number of groups")
    return size // views


def check_bits(raw, views: int, groups: int) -> np.ndarray:
    """(views, groups) uint8 from raw bytes, each 0 or 1 (the tool's mask and visible files). ValueError otherwise."""
    r = np.asarray(raw, np.uint8).reshape(-1)
    if r.size != int(views) * int(groups):
        raise ValueError(f"file has {r.size} bytes, expected {views} x {groups}")
    if np.setdiff1d(np.unique(r), np.asarray([0, 1], np.uint8)).size:
        raise ValueError("file bytes must be 0 or 1")
    return r.reshape(int(views), int(groups))


def previous_view_mask(visible) -> np.ndarray:
    """live_prev, the tool's mask format (views x G uint8, 1 = draw): row k is the live culler's visible set of view k-1.
    Row 0 has no previous view and uses its own row (the live culler's first pre-pass draws every group; this arm
    draws what the culler found on view 0, as stated in the README)."""
    v = np.asarray(visible, np.uint8)
    if v.ndim != 2 or v.shape[0] < 1:
        raise ValueError("visible must be a non-empty (views x groups) array")
    prev = np.empty_like(v)
    prev[0] = v[0]
    prev[1:] = v[:-1]
    return prev


def holes_per_view(visible) -> np.ndarray:
    """Per view, the groups visible on that view (the live culler's own result) that the previous view's set lacks: the
    wrongly hidden groups of the previous-view answer. Reported only, never a criterion. int64, one per view."""
    v = np.asarray(visible, np.uint8)
    prev = previous_view_mask(v)
    return np.count_nonzero((v == 1) & (prev == 0), axis=1).astype(np.int64)
