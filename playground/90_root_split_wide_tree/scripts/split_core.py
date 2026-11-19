"""
Idea 90: the pure rules of the root-split-over-BVH8 timing. No binaries, no data; the tests check every function on toy rows.
Plan: .ignore/implementation/plan_root_split_wide_tree.md (sections 3 and 5).

The tool (cpp/src/nosp_x90_split_timer.cpp) times four arms per view: sah (our default SAH tree), plain8 and plain8_b (two
separately built tinybvh BVH8_CPU over all triangles) and split8 (idea 75's picked plane, one BVH8_CPU per side). This module
writes the --views file, reads the tool's CSVs and checks them. The generic checks (header, timing rows, correctness, the
A/A control) are idea 86's wide_core and idea 81's sweep_core, imported by run_flow.py and not copied here.
"""
from __future__ import annotations

import csv
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ARMS: Tuple[str, ...] = ("sah", "plain8", "plain8_b", "split8")
GATED_PAIR: Tuple[str, str] = ("split8", "plain8")        # numerator, denominator: the gate
AA_PAIR: Tuple[str, str] = ("plain8_b", "plain8")         # the A/A control: two separately built copies of one tree
REPORTED_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("split8", "sah"),       # the split with the layout of idea 86, against our default tree
    ("plain8", "sah"),       # the plain BVH8_CPU against our default tree
)
CANDIDATES = 153             # idea 75's AxisFamily(50) planes, ids 0..152
VIEWS_COLUMNS: List[str] = ["view", "plane", "rejected", "near_high", "low_triangles", "high_triangles"]
TREES_COLUMNS: List[str] = ["tree", "bytes", "build_ns"]
FIXED_TREES: Tuple[str, ...] = ("sah", "plain8", "plain8_b", "plain8_c")  # plain8_c: the copy rejected views trace


def pair_key(num: str, den: str) -> str:
    return f"{num}_vs_{den}"


# -- the --views file --------------------------------------------------------------------------------------------------

def views_text(views: Sequence[int], picks: Sequence[int], rejected: Sequence[bool]) -> str:
    """The --views file: header `view,plane`, then one line per view. The plane is the pick, or -1 where it is rejected.
    Refused when the lengths differ, a view repeats, or a pick that is not rejected is outside 0..152."""
    views = [int(v) for v in views]
    picks = [int(p) for p in picks]
    rejected = [bool(r) for r in rejected]
    if not views:
        raise ValueError("no views to time")
    if not (len(views) == len(picks) == len(rejected)):
        raise ValueError(f"{len(views)} views, {len(picks)} picks, {len(rejected)} rejected flags")
    if len(set(views)) != len(views):
        raise ValueError("a view row appears twice")
    if any(v < 0 for v in views):
        raise ValueError("a view row is negative")
    lines = ["view,plane"]
    for v, p, r in zip(views, picks, rejected):
        if not r and not (0 <= p < CANDIDATES):
            raise ValueError(f"view {v}: pick {p} is outside 0..{CANDIDATES - 1}")
        lines.append(f"{v},{-1 if r else p}")
    return "\n".join(lines) + "\n"


def distinct_planes(picks: Sequence[int], rejected: Sequence[bool]) -> int:
    """How many distinct planes are not rejected: the tool builds one BVH8 pair for each."""
    return len({int(p) for p, r in zip(picks, rejected) if not r})


def rejected_share(rejected: Sequence[bool]) -> float:
    """The share of views whose pick was rejected; NaN for no views."""
    flags = np.asarray(rejected, bool)
    return float(flags.mean()) if flags.size else math.nan


# -- reading the tool's CSVs ----------------------------------------------------------------------------------------------

def read_views(path) -> List[Dict[str, Any]]:
    """The `<out>_views.csv` rows. Refused unless the header row is exactly VIEWS_COLUMNS."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if list(reader.fieldnames or []) != VIEWS_COLUMNS:
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {VIEWS_COLUMNS}")
        return [{k: int(r[k]) for k in VIEWS_COLUMNS} for r in reader]


def read_trees(path) -> List[Dict[str, Any]]:
    """The `<out>_trees.csv` rows. build_ns is None when the cell is empty. Refused unless the header is TREES_COLUMNS."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if list(reader.fieldnames or []) != TREES_COLUMNS:
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {TREES_COLUMNS}")
        return [{"tree": r["tree"], "bytes": int(r["bytes"]),
                 "build_ns": float(r["build_ns"]) if r["build_ns"] != "" else None} for r in reader]


def build_ms(trees: Sequence[Mapping[str, Any]]) -> Dict[str, Optional[float]]:
    """tree -> build time in milliseconds (None when not recorded)."""
    return {t["tree"]: (None if t["build_ns"] is None else t["build_ns"] / 1.0e6) for t in trees}


# -- arrays per arm, refusing anything but one row per (view, arm) ----------------------------------------------------

def by_arm(rows: Sequence[Mapping[str, Any]], views: Sequence[int], key: str,
           arms: Sequence[str] = ARMS) -> Dict[str, np.ndarray]:
    """arm -> `key` per view, in the order of `views`. Raises ValueError on a missing, extra, repeated or unknown row."""
    views = [int(v) for v in views]
    if len(set(views)) != len(views):
        raise ValueError("the views given to by_arm repeat")
    table: Dict[Tuple[int, str], Mapping[str, Any]] = {}
    for r in rows:
        k = (int(r["view"]), str(r["arm"]))
        if k[1] not in arms:
            raise ValueError(f"unknown arm {k[1]!r}")
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice")
        table[k] = r
    expected = {(v, a) for v in views for a in arms}
    extra = sorted(set(table) - expected)
    if extra:
        raise ValueError(f"{len(extra)} rows that were not asked for, first {extra[0]}")
    missing = sorted(expected - set(table))
    if missing:
        raise ValueError(f"{len(missing)} rows missing, first view {missing[0][0]} arm {missing[0][1]}")
    return {arm: np.array([float(table[(v, arm)][key]) for v in views], np.float64) for arm in arms}


# -- the views file the tool wrote, against the picks the flow recorded -----------------------------------------------

def views_problems(view_rows: Sequence[Mapping[str, Any]], cap: Sequence[int], picks: Sequence[int],
                   rejected: Sequence[bool]) -> List[str]:
    """The tool's per-view record against the picks: the same views in the same order, the rejected flag and the plane
    equal to the recorded ones (plane -1 where rejected), and zero counts on every rejected view (the plain copy is traced)."""
    found: List[str] = []
    got = [int(r["view"]) for r in view_rows]
    if got != [int(v) for v in cap]:
        found.append(f"the tool's views are not the cap views in order ({len(got)} rows, {len(cap)} expected)")
        return found
    for r, p, flag in zip(view_rows, picks, rejected):
        v = int(r["view"])
        if bool(r["rejected"]) != bool(flag):
            found.append(f"view {v}: tool rejected={r['rejected']}, the record {int(bool(flag))}")
            continue
        want = -1 if flag else int(p)
        if int(r["plane"]) != want:
            found.append(f"view {v}: tool plane {r['plane']}, the record {want}")
        if flag and (r["near_high"] or r["low_triangles"] or r["high_triangles"]):
            found.append(f"view {v}: rejected view with split counts (they must be 0)")
    return found


# -- the trees file -------------------------------------------------------------------------------------------------------

def expected_trees(planes: Sequence[int]) -> List[str]:
    """Every tree the tool builds: the four fixed ones, and low and high for each distinct non-rejected plane."""
    names = list(FIXED_TREES)
    for p in sorted({int(p) for p in planes}):
        names += [f"plane{p}_low", f"plane{p}_high"]
    return names


def trees_problems(trees: Sequence[Mapping[str, Any]], planes: Sequence[int]) -> List[str]:
    """Every expected tree once, a positive size, and a positive finite build time for every tree (each arm is built)."""
    found: List[str] = []
    names = [t["tree"] for t in trees]
    want = expected_trees(planes)
    if sorted(names) != sorted(want):
        found.append(f"trees file has {len(names)} trees, expected {len(want)}: {sorted(set(names) ^ set(want))}")
    for t in trees:
        if int(t["bytes"]) <= 0:
            found.append(f"{t['tree']}: no bytes recorded")
        b = t["build_ns"]
        if b is None or not math.isfinite(b) or b <= 0.0:
            found.append(f"{t['tree']}: no build time recorded")
    return found
