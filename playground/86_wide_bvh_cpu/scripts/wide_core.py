"""
Idea 86: the pure rules of the wide-BVH timing. No binaries, no data; the tests check every function on toy rows.
Plan: .ignore/implementation/plan_wide_bvh_cpu.md.

The tool (cpp/src/nosp_x86_wide_timer.cpp) times five arms per view: sah, sah_b (a copy of sah's tree), plain, tb_bvh
(tinybvh's binary BVH) and tb_bvh8 (tinybvh's BVH8_CPU). This module reads its CSVs, checks them, and builds the arrays
the scoring needs. The order rule and the header checks come from idea 80 (called by run_flow.py, not copied here).
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain", "tb_bvh", "tb_bvh8")
GATED_PAIR: Tuple[str, str] = ("tb_bvh8", "sah")       # numerator, denominator: the gate
AA_PAIR: Tuple[str, str] = ("sah_b", "sah")            # the A/A control: two copies of one tree
REPORTED_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("tb_bvh8", "tb_bvh"),   # the layout gain with the code held fixed
    ("tb_bvh", "sah"),       # how much is code, not layout
    ("tb_bvh8", "plain"),    # against plain bvh-index
    ("plain", "sah"),        # plain bvh-index against the default tree
)
TIMING_COLUMNS: List[str] = ["view", "arm", "median_ns", "min_ns", "hits", "mismatches"]
TREES_COLUMNS: List[str] = ["arm", "bytes", "build_ns"]


# -- reading the tool's output -----------------------------------------------------------------------------------

def read_header(path: Path) -> Dict[str, str]:
    """The `# key=value` words of the tool's header comments, plus `order` (the text after `# order=`)."""
    out: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        body = line[1:].strip()
        if body.startswith("order="):
            out["order"] = body[len("order="):]
            continue
        for word in body.split():
            if "=" in word:
                key, _, value = word.partition("=")
                out[key] = value
    return out


def rays_problem(header: Mapping[str, str], rays: int) -> Optional[str]:
    """None when the header says the tool traced the density asked for; else the reason."""
    if header.get("rays") != str(rays):
        return f"rays {header.get('rays')!r}, expected {rays}"
    return None


def read_timing(path: Path) -> List[Dict[str, Any]]:
    """The timing rows, with the columns checked. Refused unless the header row is exactly TIMING_COLUMNS."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if list(reader.fieldnames or []) != TIMING_COLUMNS:
        raise ValueError(f"{path}: columns {reader.fieldnames}, expected {TIMING_COLUMNS}")
    return [{"view": int(r["view"]), "arm": r["arm"], "median_ns": float(r["median_ns"]), "min_ns": float(r["min_ns"]),
             "hits": int(r["hits"]), "mismatches": int(r["mismatches"])} for r in reader]


def read_trees(path: Path) -> List[Dict[str, Any]]:
    """The per-arm tree sizes and build times. build_ns is None when the cell is empty."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if list(reader.fieldnames or []) != TREES_COLUMNS:
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {TREES_COLUMNS}")
        return [{"arm": r["arm"], "bytes": int(r["bytes"]),
                 "build_ns": float(r["build_ns"]) if r["build_ns"] != "" else None} for r in reader]


# -- the view rows the tool reads --------------------------------------------------------------------------------

def view_rows_text(views: Sequence[int]) -> str:
    """The --view-rows file: one pose row per line. Refused when empty or when a row repeats; the tool checks the range."""
    rows = [int(v) for v in views]
    if not rows:
        raise ValueError("no view rows to time")
    if len(set(rows)) != len(rows):
        raise ValueError("a view row appears twice")
    if any(v < 0 for v in rows):
        raise ValueError("a view row is negative")
    return "".join(f"{v}\n" for v in rows)


# -- arrays per arm, refusing anything but one row per (view, arm) ------------------------------------------------

def by_arm(rows: Sequence[Mapping[str, Any]], views: Sequence[int], key: str) -> Dict[str, np.ndarray]:
    """arm -> `key` per view, in the order of `views`. Raises ValueError on a missing, extra, repeated or unknown row."""
    views = [int(v) for v in views]
    if len(set(views)) != len(views):
        raise ValueError("the views given to by_arm repeat")
    table: Dict[Tuple[int, str], Mapping[str, Any]] = {}
    for r in rows:
        k = (int(r["view"]), str(r["arm"]))
        if k[1] not in ARMS:
            raise ValueError(f"unknown arm {k[1]!r}")
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice")
        table[k] = r
    expected = {(v, a) for v in views for a in ARMS}
    extra = sorted(set(table) - expected)
    if extra:
        raise ValueError(f"{len(extra)} rows that were not asked for, first {extra[0]}")
    missing = sorted(expected - set(table))
    if missing:
        raise ValueError(f"{len(missing)} rows missing, first view {missing[0][0]} arm {missing[0][1]}")
    return {arm: np.array([float(table[(v, arm)][key]) for v in views], np.float64) for arm in ARMS}


# -- correctness ---------------------------------------------------------------------------------------------------

MAX_MISMATCH_SHARE = 1.0e-4  # owner round 33: at most 1 differing ray in 10,000, every one reported


def mismatch_counts(rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    """arm -> the number of rays, over all views, whose closest hit differs from sah's."""
    out: Dict[str, int] = {}
    for r in rows:
        out[str(r["arm"])] = out.get(str(r["arm"]), 0) + int(r["mismatches"])
    return out


def mismatch_problems(rows: Sequence[Mapping[str, Any]], rays_per_view: int,
                      max_share: float = MAX_MISMATCH_SHARE) -> List[str]:
    """Owner round 33. BVH8_CPU's triangle test is not watertight, so a ray grazing a shared edge can miss. Allowed: at
    most `max_share` of an arm's rays over the mesh, and at most one ray on any view (with 64 x 64 rays a share of 1e-4
    of one view is under one ray). Anything more is a problem line; an empty list means within the rule."""
    found: List[str] = []
    for r in rows:
        if int(r["mismatches"]) > 1:
            found.append(f"view {r['view']} arm {r['arm']}: {int(r['mismatches'])} rays differ from sah (at most 1 per view)")
    views = {int(r["view"]) for r in rows}
    allowed = max_share * float(rays_per_view) * float(len(views))
    for arm, bad in sorted(mismatch_counts(rows).items()):
        if bad > allowed:
            found.append(f"arm {arm}: {bad} rays differ from sah over {len(views)} views, above {allowed:.1f} "
                         f"({max_share:g} of the rays)")
    return found


def sah_is_clean(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """sah is the reference: it can never mismatch itself. A nonzero count on sah says the tool is broken."""
    return [f"view {r['view']}: sah reports {r['mismatches']} mismatches" for r in rows
            if r["arm"] == "sah" and int(r["mismatches"]) != 0]


# -- the trees file ------------------------------------------------------------------------------------------------

def trees_problems(trees: Sequence[Mapping[str, Any]]) -> List[str]:
    """Every arm once, a positive size, and a build time for every arm but sah_b (a copy of sah's build)."""
    found: List[str] = []
    names = [t["arm"] for t in trees]
    if sorted(names) != sorted(ARMS):
        found.append(f"trees file arms {names}, expected {list(ARMS)}")
    for t in trees:
        if t["bytes"] <= 0:
            found.append(f"{t['arm']}: no bytes recorded")
        if t["arm"] != "sah_b" and (t["build_ns"] is None or not math.isfinite(t["build_ns"]) or t["build_ns"] <= 0.0):
            found.append(f"{t['arm']}: no build time recorded")
    return found


def build_ms(trees: Sequence[Mapping[str, Any]]) -> Dict[str, Optional[float]]:
    """arm -> build time in milliseconds (None when not recorded). sah_b carries sah's build time, as the tool writes it."""
    return {t["arm"]: (None if t["build_ns"] is None else t["build_ns"] / 1.0e6) for t in trees}


# -- the A/A control and the reported ratios ------------------------------------------------------------------------

def pair_key(num: str, den: str) -> str:
    return f"{num}_vs_{den}"
