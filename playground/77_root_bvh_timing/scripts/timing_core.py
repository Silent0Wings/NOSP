"""
Idea 77 (time idea 75's root split over bvh-index): the pure rules of the flow. Arrays and text in, numbers out; no
binaries, no data, no import of another idea.

The tool nosp_x77_timer times four arms per cap view: `sah` (default SAH tree), `sah_b` (the SAME tree traced again, the
A/A control), `plain` (bvh-index) and `pick` (idea 75's joined tree for the view's plane; a rejected plane is traced as
plain bvh-index and flagged). Every number here is read back from the tool's CSV or from idea 75's recorded matrices.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain", "pick")
SAH_TREE = -2
PLAIN_TREE = -1
ORDER_RULE = "rotate: in round r the k-th arm timed is arm (k + r) mod n"
TIMING_COLUMNS = ["view", "arm", "tree", "median_ns", "min_ns", "composite", "rejected"]
TREES_COLUMNS = ["tree", "status", "nodes", "prims", "bytes", "build_ns", "used"]


# -- the arm order (the tool's rule, restated so the flow can test and check it) ---------------------------------

def arm_order(n: int, round_index: int) -> List[int]:
    """The arms in the order they are timed in round `round_index`: arm (k + r) mod n at position k."""
    if n < 1 or round_index < 0:
        raise ValueError(f"arm_order needs n >= 1 and round >= 0, got {n} and {round_index}")
    return [(k + round_index) % n for k in range(n)]


def position_counts(n: int, rounds: int) -> np.ndarray:
    """(arms, positions) counts of how often each arm was timed at each position over `rounds` rounds."""
    counts = np.zeros((n, n), np.int64)
    for r in range(rounds):
        for position, arm in enumerate(arm_order(n, r)):
            counts[arm, position] += 1
    return counts


# -- the arms file -----------------------------------------------------------------------------------------------

def view_order(views: Sequence[int], picks: Sequence[int]) -> List[int]:
    """Indices into `views`, sorted by (pick plane, view): a tree is then built for a run of views and released."""
    return sorted(range(len(views)), key=lambda i: (int(picks[i]), int(views[i])))


def arm_rows(views: Sequence[int], picks: Sequence[int]) -> List[Tuple[int, str, int]]:
    """(view, arm, tree) lines, the four arms consecutive per view: sah and sah_b both -2 (one tree object), plain -1,
    pick the raw pick plane (the tool flags a rejected plane and traces plain for it)."""
    rows: List[Tuple[int, str, int]] = []
    for i in view_order(views, picks):
        v, p = int(views[i]), int(picks[i])
        if not 0 <= p < 153:
            raise ValueError(f"pick {p} for view {v} is not a plane 0..152")
        rows += [(v, "sah", SAH_TREE), (v, "sah_b", SAH_TREE), (v, "plain", PLAIN_TREE), (v, "pick", p)]
    return rows


def write_arms(path: Path, rows: Sequence[Tuple[int, str, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("view,arm,tree\n" + "".join(f"{v},{a},{t}\n" for v, a, t in rows), encoding="utf-8")


# -- reading the tool's output -----------------------------------------------------------------------------------

def read_header(path: Path) -> Dict[str, str]:
    """The `# key=value` words of the tool's header comments, plus `order` (the text after `# order=`)."""
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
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


def read_timing(path: Path) -> List[Dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if list(reader.fieldnames or []) != TIMING_COLUMNS:
        raise ValueError(f"{path}: columns {reader.fieldnames}, expected {TIMING_COLUMNS}")
    return [{"view": int(r["view"]), "arm": r["arm"], "tree": int(r["tree"]), "median_ns": float(r["median_ns"]),
             "min_ns": float(r["min_ns"]), "composite": float(r["composite"]), "rejected": int(r["rejected"])}
            for r in reader]


def read_trees(path: Path) -> List[Dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if list(reader.fieldnames or []) != TREES_COLUMNS:
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {TREES_COLUMNS}")
        return [{"tree": int(r["tree"]), "status": r["status"], "nodes": int(r["nodes"]), "prims": int(r["prims"]),
                 "bytes": int(r["bytes"]), "build_ns": float(r["build_ns"]) if r["build_ns"] != "" else None,
                 "used": int(r["used"])} for r in reader]


def by_arm(rows: Sequence[Mapping[str, Any]], views: Sequence[int], key: str) -> Dict[str, np.ndarray]:
    """arm -> `key` per view, in the order of `views`. Raises ValueError unless every view has every arm exactly once."""
    table: Dict[Tuple[int, str], Mapping[str, Any]] = {}
    for r in rows:
        k = (int(r["view"]), str(r["arm"]))
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice")
        table[k] = r
    if len(table) != len(views) * len(ARMS):
        raise ValueError(f"{len(table)} rows for {len(views)} views x {len(ARMS)} arms")
    out: Dict[str, np.ndarray] = {}
    for arm in ARMS:
        try:
            out[arm] = np.array([float(table[(int(v), arm)][key]) for v in views], np.float64)
        except KeyError as exc:
            raise ValueError(f"view {exc.args[0][0]} has no arm {arm}") from exc
    return out


def header_problems(header: Mapping[str, str]) -> List[str]:
    """What is wrong with the tool's header: not on AC at either end, or an order rule other than the declared one."""
    problems: List[str] = []
    for key in ("power_start", "power_end"):
        if header.get(key) != "1" and header.get("allow_battery") != "1":
            problems.append(f"{key}={header.get(key)!r}, expected 1 (AC power)")
    if header.get("order") != ORDER_RULE:
        problems.append(f"order rule {header.get('order')!r}, expected {ORDER_RULE!r}")
    return problems


# -- parity ------------------------------------------------------------------------------------------------------

def parity_error(counted: np.ndarray, recorded: np.ndarray) -> float:
    """The worst per-view |counted / recorded - 1|. NaN (never accepted) when a value is not finite or recorded <= 0."""
    a, b = np.asarray(counted, np.float64), np.asarray(recorded, np.float64)
    if a.shape != b.shape or not (np.isfinite(a).all() and np.isfinite(b).all()) or (b <= 0.0).any():
        return math.nan
    return float(np.max(np.abs(a / b - 1.0))) if a.size else math.nan


def parity_ok(error: float, tolerance: float) -> bool:
    return math.isfinite(error) and error <= tolerance


def picks_match(recomputed: float, stored: float, tolerance: float) -> bool:
    """The recomputed gated ratio equals idea 75's stored one within `tolerance` (absolute). NaN never matches."""
    return math.isfinite(recomputed) and math.isfinite(stored) and abs(recomputed - stored) <= tolerance


# -- the A/A control -----------------------------------------------------------------------------------------------

def half_width(lower: float, upper: float) -> float:
    """Half the width of a CI of a ratio near 1 (ratio units, which is a fraction of the time)."""
    return 0.5 * (upper - lower) if math.isfinite(lower) and math.isfinite(upper) else math.nan


def aa_problem(mesh: str, lower: float, upper: float, limit: float) -> Optional[str]:
    """None when the A/A CI half-width is finite and at most `limit`; else the reason, naming the mesh."""
    hw = half_width(lower, upper)
    if not math.isfinite(hw):
        return f"{mesh}: the A/A control has no CI; the machine was too noisy to judge, BLOCKED"
    if hw > limit:
        return (f"{mesh}: the A/A control's CI half-width is {100.0 * hw:.3f} %, above {100.0 * limit:.3f} %; "
                "the machine was too noisy, BLOCKED")
    return None


# -- reported statistics -------------------------------------------------------------------------------------------

def pearson_and_slope(x: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    """(Pearson correlation, OLS slope of y on x). NaN for both when x or y does not vary or there are < 3 points."""
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    if x.shape != y.shape or x.size < 3 or not (np.isfinite(x).all() and np.isfinite(y).all()):
        return math.nan, math.nan
    sx, sy = float(np.std(x)), float(np.std(y))
    if sx <= 0.0 or sy <= 0.0:
        return math.nan, math.nan
    r = float(np.corrcoef(x, y)[0, 1])
    return r, r * sy / sx


def break_even_rays(build_ns: Optional[float], base_ns_per_ray: float, pick_ns_per_ray: float) -> float:
    """build time / (baseline ns per ray - pick ns per ray). +inf when the pick saves nothing (never pays back);
    NaN when the build time was not measured."""
    if build_ns is None or not all(math.isfinite(v) for v in (build_ns, base_ns_per_ray, pick_ns_per_ray)):
        return math.nan
    saved = base_ns_per_ray - pick_ns_per_ray
    return build_ns / saved if saved > 0.0 else math.inf


def median_build_ns(trees: Sequence[Mapping[str, Any]]) -> Optional[float]:
    """Median build time over the sampled joined planes (those with a measured build_ns); None when none."""
    values = [t["build_ns"] for t in trees if t["tree"] >= 0 and t["status"] == "ok" and t["build_ns"] is not None]
    return float(np.median(values)) if values else None


def tree_by_id(trees: Sequence[Mapping[str, Any]], tree_id: int) -> Optional[Mapping[str, Any]]:
    return next((t for t in trees if t["tree"] == tree_id), None)


def usable_bytes(trees: Sequence[Mapping[str, Any]]) -> int:
    """Bytes of all usable (non-rejected) joined trees."""
    return int(sum(t["bytes"] for t in trees if t["tree"] >= 0 and t["status"] == "ok"))


def picked_bytes(trees: Sequence[Mapping[str, Any]], picks: Sequence[int]) -> Tuple[int, int]:
    """(distinct picked non-rejected trees, their bytes)."""
    wanted = {int(p) for p in picks}
    chosen = [t for t in trees if t["tree"] in wanted and t["tree"] >= 0 and t["status"] == "ok"]
    return len(chosen), int(sum(t["bytes"] for t in chosen))


def gate_row(mesh: str, m: Mapping[str, Any]) -> Dict[str, Any]:
    """The unit row of the gate from one mesh's scored ratios."""
    return {"unit": mesh, "ratio_vs_sah": m["ratio_vs_sah"], "ci_upper_vs_sah": m["ci_upper_vs_sah"],
            "ratio_vs_plain": m["ratio_vs_plain"], "ci_upper_vs_plain": m["ci_upper_vs_plain"]}
