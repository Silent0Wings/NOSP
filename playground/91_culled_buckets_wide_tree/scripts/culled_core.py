"""
Idea 91 (idea 89's culled buckets over tinybvh's BVH8_CPU): the pure rules of the flow. Files and numbers in, numbers out.
No binaries, no pipeline, no other idea's code. Plan: .ignore/implementation/plan_culled_buckets_wide_tree.md.

    ARMS_FIXED, arm_names, net_arm           the arms of one view: full8, full8_b, back8, net8_seed<s>
    TIME_COLUMNS, TREES_COLUMNS, CHECK_COLUMNS, read_time_csv, read_trees_csv, read_check_csv
                                             the tool's files: '#' header lines skipped, columns checked
    GEOMETRY_CHECK                           idea 79's geometry keys checked against this idea's config
    count_problems                           warmup and repeats of the tool's header (the rest: idea 80's, idea 86's)
    mismatch_problems                        owner round 33: full8 against the SAH tree, at most 1 ray per view
    tool_arguments                           the tool's geometry, view and timing arguments (plan section 5)
    hole_shares, worst_hole_share, hole_violators   idea 89's recorded worst-view hole share, the limit
    gate_row, combine_gate                   the headline's row, and the strict reading of the hole limit
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from gate_spec import GateResult  # type: ignore # noqa: E402  (playground/_shared, put on sys.path by the caller)

ARMS_FIXED: Tuple[str, ...] = ("full8", "full8_b", "back8")
TIME_COLUMNS: Tuple[str, ...] = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns", "hits")
TREES_COLUMNS: Tuple[str, ...] = ("entry", "arm", "kept_triangles", "bytes", "build_ns")
CHECK_COLUMNS: Tuple[str, ...] = ("view", "full8_mismatches")
# Idea 79's geometry (the shared keys of idea 87, plus the bucket, bins, ct, ci and rays of idea 79's tool call).
GEOMETRY_CHECK: Tuple[str, ...] = ("directions", "max_group", "margin", "far_shell_indices", "seeds", "rays",
                                   "bucket", "bins", "ct", "ci")
MAX_MISMATCH_SHARE = 1.0e-4  # owner round 33: at most 1 differing ray in 10,000, and at most 1 ray on any view


def net_arm(seed: Any) -> str:
    return f"net8_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool times for every view: the two full-mesh trees, the back-face tree, one net tree per seed."""
    return [*ARMS_FIXED, *(net_arm(s) for s in seeds)]


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _int(text: Any, what: str) -> int:
    try:
        return int(str(text).strip())
    except ValueError as exc:
        raise ValueError(f"{what}: {text!r} is not an integer") from exc


def _float(text: Any, what: str) -> float:
    try:
        return float(str(text).strip())
    except ValueError as exc:
        raise ValueError(f"{what}: {text!r} is not a number") from exc


# -- CSV readers ----------------------------------------------------------------------------------------------------

def _body_rows(path: Path, columns: Sequence[str]) -> List[Dict[str, str]]:
    text = Path(path).read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != tuple(columns):
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(columns)}")
    return list(reader)


def read_time_csv(path: Path) -> List[Dict[str, Any]]:
    """PREFIX_time.csv rows: view, entry, arm, kept_triangles, median_ns, min_ns, hits."""
    out: List[Dict[str, Any]] = []
    for r in _body_rows(Path(path), TIME_COLUMNS):
        where = f"{path} view {r.get('view')!r} arm {r.get('arm')!r}"
        out.append({"view": _int(r["view"], where), "entry": _int(r["entry"], where), "arm": r["arm"],
                    "kept_triangles": _int(r["kept_triangles"], where),
                    "median_ns": _float(r["median_ns"], where), "min_ns": _float(r["min_ns"], where),
                    "hits": _int(r["hits"], where)})
    return out


def read_trees_csv(path: Path) -> List[Dict[str, Any]]:
    """PREFIX_trees.csv rows: entry, arm, kept_triangles, bytes, build_ns (build_ns None when the cell is empty)."""
    out: List[Dict[str, Any]] = []
    for r in _body_rows(Path(path), TREES_COLUMNS):
        where = f"{path} entry {r.get('entry')!r} arm {r.get('arm')!r}"
        build = str(r["build_ns"]).strip()
        out.append({"entry": _int(r["entry"], where), "arm": r["arm"],
                    "kept_triangles": _int(r["kept_triangles"], where), "bytes": _int(r["bytes"], where),
                    "build_ns": _float(build, where) if build else None})
    return out


def read_check_csv(path: Path) -> List[Dict[str, Any]]:
    """PREFIX_check.csv rows: view, full8_mismatches (full8 against the default SAH tree's closest hit)."""
    out: List[Dict[str, Any]] = []
    for r in _body_rows(Path(path), CHECK_COLUMNS):
        where = f"{path} view {r.get('view')!r}"
        out.append({"view": _int(r["view"], where), "full8_mismatches": _int(r["full8_mismatches"], where)})
    return out


# -- header and correctness -----------------------------------------------------------------------------------------

def count_problems(header: Mapping[str, str], *, warmup: int, repeats: int) -> List[str]:
    """The header's warmup and repeats against the declared ones (AC power, order, seed, adjacency and rays are checked
    by idea 80's header_problems and idea 86's rays_problem, called by run_flow)."""
    problems: List[str] = []
    for key, want in (("warmup", warmup), ("repeats", repeats)):
        if header.get(key) != str(int(want)):
            problems.append(f"{key} {header.get(key)!r}, expected {want}")
    return problems


def mismatch_problems(check_rows: Sequence[Mapping[str, Any]], views: Sequence[int], rays_per_view: int,
                      max_share: float = MAX_MISMATCH_SHARE) -> List[str]:
    """Owner round 33. BVH8_CPU's triangle test is not watertight, so a grazing ray can miss. Allowed: at most one
    differing ray on any view, and at most `max_share` of all rays over the timed views. Empty list = within the rule.
    The check file must hold exactly the timed views, once each."""
    found: List[str] = []
    by_view = {int(r["view"]): int(r["full8_mismatches"]) for r in check_rows}
    if len(by_view) != len(check_rows):
        found.append("the check file repeats a view")
    if sorted(by_view) != sorted(int(v) for v in views):
        found.append("the check file does not hold exactly the timed views")
    for view, bad in sorted(by_view.items()):
        if bad > 1:
            found.append(f"view {view}: {bad} rays of full8 differ from the SAH tree (at most 1 per view)")
    allowed = max_share * float(rays_per_view) * float(len(by_view))
    total = sum(by_view.values())
    if total > allowed:
        found.append(f"full8 differs from the SAH tree on {total} rays over {len(by_view)} views, above {allowed:.2f} "
                     f"({max_share:g} of the rays)")
    return found


# -- tool arguments -------------------------------------------------------------------------------------------------

def tool_arguments(*, rig_centre: Sequence[float], distances: Sequence[float], directions: int, max_group: int,
                   margin: float, poses: Any, view_rows: Any, out: Any, rays: int, fovy: float, bucket: int, bins: int,
                   ct: float, ci: float, warmup: int, repeats: int, order_seed: int, arms: Sequence[str],
                   allow_battery: bool = False) -> List[str]:
    """The tool's arguments after the mesh, in the form of plan section 5. `arms` is the flat list of '--arm', 'NAME=...'
    tokens. No window size: the tool traces the measure rays of idea 79 (rays x rays, closest hit)."""
    args = ["--target", ",".join(_num(v) for v in rig_centre),
            "--shell-distances", ",".join(_num(v) for v in distances),
            "--directions", str(int(directions)), "--max-group", str(int(max_group)), "--margin", _num(margin),
            "--poses", str(poses), "--view-rows", str(view_rows), "--out", str(out),
            "--rays", str(int(rays)), "--fovy", _num(fovy),
            "--bucket", str(int(bucket)), "--bins", str(int(bins)), "--ct", _num(ct), "--ci", _num(ci),
            "--warmup", str(int(warmup)), "--repeats", str(int(repeats)), "--order-seed", str(int(order_seed)),
            *arms]
    if allow_battery:
        args.append("--allow-battery")
    return args


# -- idea 89's hole shares ------------------------------------------------------------------------------------------

def hole_shares(per_seed: Sequence[Mapping[str, Any]]) -> Dict[str, float]:
    """seed -> the network arm's worst-view hole share, from idea 89's gated[mesh]["per_seed"] records."""
    return {str(int(r["seed"])): float(r["gate"]["worst_view_hole_share"]) for r in per_seed}


def worst_hole_share(shares: Mapping[str, float], seeds: Sequence[Any]) -> float:
    """The largest share over the seeds (the worst seed). NaN when a seed has no share or a share is not finite."""
    values: List[float] = []
    for s in seeds:
        key = str(int(s))
        if key not in shares:
            return math.nan
        values.append(float(shares[key]))
    if not values:
        raise ValueError("no seeds")
    if any(not math.isfinite(v) for v in values):
        return math.nan
    return max(values)


def hole_violators(holes: Mapping[str, float], limit: float) -> List[str]:
    """The meshes whose worst-view hole share is above `limit`. A share that is not recorded (NaN) counts as a
    violation: a limit that cannot be read cannot be held."""
    return [m for m, h in holes.items() if not (math.isfinite(float(h)) and float(h) <= limit)]


# -- gate rows -----------------------------------------------------------------------------------------------------

def gate_row(mesh: str, gate: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, "ratio_vs_full8": gate["ratio_vs_full8"], "ci_upper_vs_full8": gate["ci_upper_vs_full8"]}


def combine_gate(headline: GateResult, hole: GateResult, violators: Sequence[str], limit: float) -> GateResult:
    """The strict reading (owner round 40: the hole limit applies to every mesh). Any hole failure makes the decision
    FAIL whatever the headline says; the headline's count is kept in the result."""
    if hole.verdict == "PASS":
        return headline
    named = ", ".join(violators) if violators else "none named"
    detail = (f"FAIL by the hole limit (strict reading: every mesh): worst-view hole share above {limit:g} or not "
              f"recorded on {len(violators)} mesh(es) ({named}); hole rule: {hole.detail}; headline: {headline.detail}")
    return GateResult("FAIL", headline.passed, headline.total, detail, headline.failing_units)
