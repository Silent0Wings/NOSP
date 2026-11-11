"""
Idea 87 (GPU draw of view-culled buckets): the pure rules of the flow. Files and numbers in, numbers out.
No binaries, no pipeline, no other idea's code. Plan: .ignore/implementation/plan_gpu_draw_culled_buckets.md.

    ARMS_FIXED, arm_names, net_arm      the arms of one view: full, full_b, backface, net_seed<s>
    DRAW_COLUMNS, UPLOAD_COLUMNS, HEADER_KEYS   the tool's CSV layout (plan section 5)
    split_header, read_draw_csv, read_upload_csv   the tool's files: '#' header lines, columns checked
    renderer_problem, header_problems     the RTX 3080 check (its own, Incomplete) and the other header checks
    check_rows, series, view_entries      rows per (view, arm): refuses missing, extra and repeated rows
    far_rows                              the view rows at the far shells, sorted
    worst_of_seeds, gate_row              the worst of the seeds per key, and the gate's row of a mesh
    tool_arguments                        the tool's geometry, view and timing arguments, in the plan's form
    config_mismatches                     this idea's copy of idea 79's geometry against idea 79's config
    pin_problems, disk_problem            sha256 pins (empty = not recorded) and free space
"""
from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b", "backface")
DRAW_COLUMNS: Tuple[str, ...] = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns")
UPLOAD_COLUMNS: Tuple[str, ...] = ("entry", "arm", "kept_triangles", "upload_ns")
HEADER_KEYS: Tuple[str, ...] = ("renderer", "vendor", "power_start", "power_end", "order_seed", "adjacent_same_mesh",
                                "warmup", "repeats")
GEOMETRY_KEYS: Tuple[str, ...] = ("directions", "max_group", "margin", "far_shell_indices", "seeds")
GIB = 1024 ** 3


def net_arm(seed: Any) -> str:
    return f"net_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool draws for every view: the two full uploads, the back-face arm, one net arm per seed."""
    return [*ARMS_FIXED, *(net_arm(s) for s in seeds)]


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _int_or_none(text: Any) -> Optional[int]:
    try:
        return int(str(text).strip())
    except ValueError:
        return None


# -- CSV readers ----------------------------------------------------------------------------------------------------

def split_header(lines: Sequence[str]) -> Tuple[Dict[str, str], List[str]]:
    """(header, body): '# key=value' lines become the header dict; every other non-blank line is body. A line may hold
    several space-separated pairs (the tool writes `# power_start=1 power_end=1 allow_battery=0`), except the renderer
    and vendor lines, whose values contain spaces and are taken whole."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in lines:
        if line.startswith("#"):
            text = line[1:].strip()
            if "=" not in text:
                continue
            key, value = text.split("=", 1)
            if key.strip() in ("renderer", "vendor"):
                header[key.strip()] = value.strip()
                continue
            for word in text.split():
                if "=" in word:
                    k, v = word.split("=", 1)
                    header[k.strip()] = v.strip()
        elif line.strip():
            body.append(line)
    return header, body


def _read(path: Path, columns: Sequence[str]) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    with open(path, newline="", encoding="utf-8") as f:
        header, body = split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != tuple(columns):
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(columns)}")
    return header, list(reader)


def _typed_int(text: str, what: str) -> int:
    value = _int_or_none(text)
    if value is None:
        raise ValueError(f"{what}: {text!r} is not an integer")
    return value


def _typed_float(text: str, what: str) -> float:
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"{what}: {text!r} is not a number") from exc


def read_draw_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv: (header, rows). Each row has view, entry, arm, kept_triangles, median_ns, min_ns."""
    header, raw = _read(Path(path), DRAW_COLUMNS)
    rows: List[Dict[str, Any]] = []
    for r in raw:
        where = f"{path} row {r.get('view')!r} arm {r.get('arm')!r}"
        rows.append({"view": _typed_int(r["view"], where), "entry": _typed_int(r["entry"], where), "arm": r["arm"],
                     "kept_triangles": _typed_int(r["kept_triangles"], where),
                     "median_ns": _typed_float(r["median_ns"], where), "min_ns": _typed_float(r["min_ns"], where)})
    return header, rows


def read_upload_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_upload.csv: (header, rows). Each row has entry, arm, kept_triangles, upload_ns."""
    header, raw = _read(Path(path), UPLOAD_COLUMNS)
    rows: List[Dict[str, Any]] = []
    for r in raw:
        where = f"{path} entry {r.get('entry')!r} arm {r.get('arm')!r}"
        rows.append({"entry": _typed_int(r["entry"], where), "arm": r["arm"],
                     "kept_triangles": _typed_int(r["kept_triangles"], where),
                     "upload_ns": _typed_float(r["upload_ns"], where)})
    return header, rows


# -- header checks --------------------------------------------------------------------------------------------------

def renderer_problem(header: Mapping[str, str], required: str) -> Optional[str]:
    """None when the renderer named in the header contains `required` (the RTX 3080), else what it says."""
    renderer = header.get("renderer", "")
    if required not in renderer:
        return f"renderer {renderer!r} does not contain {required!r}"
    return None


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int,
                    allow_battery: bool = False) -> List[str]:
    """Every header problem except the renderer (see renderer_problem). Empty when the header is as asked."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    if header["adjacent_same_mesh"] != "0":
        problems.append(f"adjacent_same_mesh is {header['adjacent_same_mesh']!r}, two draws of one mesh were back to back")
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats)):
        if _int_or_none(header[key]) != int(want):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


# -- rows per (view, arm) -------------------------------------------------------------------------------------------

def check_rows(rows: Sequence[Mapping[str, Any]], views: Sequence[int], arms: Sequence[str]) -> None:
    """ValueError unless rows hold exactly one row for every (view, arm) asked for, and nothing else."""
    view_set = {int(v) for v in views}
    if len(view_set) != len(views):
        raise ValueError("a view is asked for twice")
    arm_set = set(arms)
    counts: Dict[Tuple[int, str], int] = {}
    for r in rows:
        if r["arm"] not in arm_set:
            raise ValueError(f"a row for arm {r['arm']!r}, which was not asked for")
        if int(r["view"]) not in view_set:
            raise ValueError(f"a row for view {r['view']}, which was not asked for")
        key = (int(r["view"]), r["arm"])
        counts[key] = counts.get(key, 0) + 1
    repeated = [k for k, n in counts.items() if n > 1]
    if repeated:
        raise ValueError(f"repeated rows for {repeated[:4]}")
    missing = [(v, a) for v in sorted(view_set) for a in arms if (v, a) not in counts]
    if missing:
        raise ValueError(f"{len(missing)} (view, arm) rows are missing, e.g. {missing[:4]}")


def series(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int], value: str = "median_ns") -> np.ndarray:
    """float64 `value` of one arm on each requested view, in the order of `views`. ValueError on a missing, an extra
    or a repeated view, or a value that is not finite and positive."""
    wanted = [int(v) for v in views]
    if len(set(wanted)) != len(wanted):
        raise ValueError(f"arm {arm!r}: a view is asked for twice")
    seen: Dict[int, Mapping[str, Any]] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        if int(r["view"]) in seen:
            raise ValueError(f"arm {arm!r} repeats view {r['view']}")
        seen[int(r["view"])] = r
    extra = sorted(set(seen) - set(wanted))
    if extra:
        raise ValueError(f"arm {arm!r} has views that were not asked for: {extra[:8]}")
    missing = [v for v in wanted if v not in seen]
    if missing:
        raise ValueError(f"arm {arm!r} is missing views {missing[:8]}")
    out = np.array([float(seen[v][value]) for v in wanted], np.float64)
    if not (np.isfinite(out).all() and (out > 0.0).all()):
        raise ValueError(f"arm {arm!r} has a {value} that is not finite and positive")
    return out


def view_entries(rows: Sequence[Mapping[str, Any]], views: Sequence[int]) -> Dict[int, int]:
    """The bucket entry each view was drawn with (-1: served by the full mesh). An arm whose entry kept all or nothing
    reports -1 beside the others' entry, as in idea 79, so a view may hold -1 and one entry; the entry wins. ValueError
    when a view has no rows or its arms name two different entries."""
    found: Dict[int, set] = {}
    for r in rows:
        found.setdefault(int(r["view"]), set()).add(int(r["entry"]))
    out: Dict[int, int] = {}
    for v in views:
        entries = found.get(int(v))
        if not entries:
            raise ValueError(f"view {v} has no rows")
        real = sorted(e for e in entries if e != -1)
        if len(real) > 1:
            raise ValueError(f"view {v}: its arms name different entries {real}")
        out[int(v)] = real[0] if real else -1
    return out


def igpu_problem(header: Mapping[str, str], discrete_name: str) -> Optional[str]:
    """None when the --no-discrete run really drew on another GPU; else why its rows must not be read as the iGPU's."""
    renderer = header.get("renderer", "")
    if not renderer:
        return "the header names no renderer"
    if discrete_name.lower() in renderer.lower():
        return f"drew on {renderer}, not the iGPU: the discrete-GPU exports are compiled into the tool"
    return None


def far_rows(rows: Sequence[int], shell_id: Sequence[int], far_shells: Sequence[int]) -> np.ndarray:
    """The view rows whose shell (shell_id indexed by view) is one of far_shells, sorted. Same rule as idea 79's."""
    r = np.asarray(rows, np.int64).reshape(-1)
    shells = np.asarray(shell_id, np.int64)[r]
    keep = np.isin(shells, np.asarray(list(far_shells), np.int64))
    return np.sort(r[keep])


# -- seeds, gate row, tool arguments --------------------------------------------------------------------------------

def worst_of_seeds(rows: Sequence[Mapping[str, Any]], keys: Sequence[str]) -> Dict[str, float]:
    """Per key the largest value over the seed rows (every key here is lower-is-better). NaN in any row gives NaN."""
    rows = list(rows)
    if not rows:
        raise ValueError("no seed rows")
    out: Dict[str, float] = {}
    for key in keys:
        values = [float(r[key]) for r in rows]
        out[key] = math.nan if any(math.isnan(v) for v in values) else float(max(values))
    return out


def gate_row(mesh: str, gate: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, "ratio_vs_backface": gate["ratio_vs_backface"],
            "ci_upper_vs_backface": gate["ci_upper_vs_backface"]}


def tool_arguments(*, rig_centre: Sequence[float], distances: Sequence[float], directions: int, max_group: int,
                   margin: float, poses: Any, view_rows: Any, out: Any, width: int, height: int, fovy: float,
                   warmup: int, repeats: int, order_seed: int, arms: Sequence[str]) -> List[str]:
    """The tool's arguments after the mesh, in the form of plan section 5. `arms` is the flat list of '--arm', 'N=...'
    tokens. Idea 79's bucket, bins, ct and ci are not in the tool's interface, so they are not passed."""
    return ["--target", ",".join(_num(v) for v in rig_centre),
            "--shell-distances", ",".join(_num(v) for v in distances),
            "--directions", str(int(directions)), "--max-group", str(int(max_group)), "--margin", _num(margin),
            "--poses", str(poses), "--view-rows", str(view_rows), "--out", str(out),
            "--width", str(int(width)), "--height", str(int(height)), "--fovy", _num(fovy),
            "--warmup", str(int(warmup)), "--repeats", str(int(repeats)), "--order-seed", str(int(order_seed)),
            *arms]


# -- config, pins, disk ---------------------------------------------------------------------------------------------

def config_mismatches(mine: Mapping[str, Any], theirs: Mapping[str, Any], keys: Sequence[str]) -> List[str]:
    """Each geometry key whose value here differs from idea 79's config (or is missing there)."""
    problems: List[str] = []
    for k in keys:
        if k not in theirs:
            problems.append(f"{k} is missing from idea 79's config")
        elif mine.get(k) != theirs[k]:
            problems.append(f"{k} is {mine.get(k)!r} here and {theirs[k]!r} in idea 79's config")
    return problems


def pin_problems(pins: Mapping[str, str], repo: Path) -> Tuple[List[str], List[str], Dict[str, str]]:
    """(unrecorded, wrong, digests). Unrecorded: a file that is missing, or whose pin is empty (the flow ends
    INCOMPLETE naming it). Wrong: a sha256 that differs from its pin (the flow ends ERROR)."""
    unrecorded: List[str] = []
    wrong: List[str] = []
    digests: Dict[str, str] = {}
    for rel, pinned in pins.items():
        path = Path(repo) / rel
        if not path.is_file():
            unrecorded.append(f"{rel}: missing")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        digests[rel] = digest
        if not pinned:
            unrecorded.append(f"{rel}: sha256 {digest} is not recorded in configs/gpu.json")
        elif digest != pinned:
            wrong.append(f"{rel}: sha256 {digest}, pinned {pinned}")
    return unrecorded, wrong, digests


def disk_problem(free_bytes: float, min_gb: float) -> Optional[str]:
    free_gb = float(free_bytes) / GIB
    if free_gb < float(min_gb):
        return f"{free_gb:.1f} GB free, below min_free_gb {min_gb}; the run is INCOMPLETE"
    return None
