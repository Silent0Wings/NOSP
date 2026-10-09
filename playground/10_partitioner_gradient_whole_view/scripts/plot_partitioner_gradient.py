"""
Gradient maps for the partitioner-gradient ideas (10 whole-view, 11 mesh-chunks,
12 frustum-cells).

    python plot_partitioner_gradient.py <COLLECTION_DIR> [--out DIR] [--no-png]

<COLLECTION_DIR> is what `nosp_partitioner_gradient --variant V --workload both --out DIR`
wrote: manifest.json, bucket_table.json, cells.csv, costs.csv and the record payload.
Per (workload, depth level) — and per cell when the variant has more than one cell —
the script writes

    gradient[_<workload>][_c<cell>]_d<L>.png   equirectangular map of the pose sphere,
                                               one categorical colour per winning slot
    margin[...]_d<L>.png                       winner margin (percent), sequential palette
    gradient[...]_d<L>.txt                     latitude x longitude binned majority
                                               winner, 6 x 12 bins in the |x_06||x_02| style

plus `win_share.csv` (win share per slot per workload x level), `gradient_summary.md`
(legend and per-level table) and `plots_status.json` (what was produced, from which
interpreter, and every degradation applied).

This module is also the table reader for `scripts/run_flow.py`: `read_cells`,
`read_costs`, `read_bucket_table` and `read_manifest` validate the tool's CSV columns at
run time and raise `TableError` when a column the flow needs is missing. Keep the import
cheap and side-effect free (matplotlib is imported lazily, inside `build_maps`).

Column contract (verified against the real `nosp_partitioner_gradient` 2026-10-09)
---------------------------------------------------------------------------------
cells.csv   workload, depthLevel, poseId, cell, posX, posY, posZ, winnerSlot, tieMask,
            marginPct, oracleCost, globalBestSlot, globalBestCost
costs.csv   workload, depthLevel, poseId, cell, slot, nodeTests, triTests, composite,
            overheadNodeTests, overheadObjectTests
`cell`/`posX`/`posY`/`posZ` (pose position, optional but always written today),
`lookOffsetIdx`/`lookAzimuthIdx` and `globalBestSlot`/`globalBestCost` (blank in
cells.csv: the global best is a dataset-wide quantity the tournament reports) are
optional; everything else is required and a missing one is a loud `TableError`.
Positions are preferred over the manifest for the pose-sphere geometry because they are
exact; without them the manifest is searched, and without that a pose-index grid is
drawn and labelled as such.

matplotlib is optional. When it cannot be imported in the running interpreter the PNG
maps are skipped, the text tables, CSV and Markdown are still written, and both stdout
and `plots_status.json` say so - the flow never fails over a missing plot library, and
it never pretends an image exists.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

CELLS_REQUIRED: Tuple[str, ...] = (
    "workload", "depthLevel", "poseId", "winnerSlot", "tieMask", "marginPct", "oracleCost")
CELLS_OPTIONAL: Tuple[str, ...] = (
    "cell", "lookOffsetIdx", "lookAzimuthIdx", "posX", "posY", "posZ", "globalBestSlot",
    "globalBestCost")
COSTS_REQUIRED: Tuple[str, ...] = (
    "workload", "depthLevel", "poseId", "slot", "nodeTests", "triTests", "composite",
    "overheadNodeTests", "overheadObjectTests")
COSTS_OPTIONAL: Tuple[str, ...] = ("cell", "entrantId")

WORKLOADS: Tuple[str, ...] = ("W_ray", "W_cull")
LAT_BINS, LON_BINS = 6, 12
GRID_COLUMNS = 12                       # pose-index grid: poses per row
TIE_MASK_TOLERANCE = 1e-3               # documented 0.1 % tie band the tool uses

SLOT_COLORS: Tuple[str, ...] = (
    "#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b",
    "#17becf", "#bcbd22", "#e377c2", "#7f7f7f", "#aec7e8", "#ffbb78")


class TableError(ValueError):
    """A tool table is missing a column (or a value) this flow programs against."""


# -- table readers ---------------------------------------------------------------


class Cell(NamedTuple):
    workload: str
    level: int
    pose: int
    cell: int
    winner: int
    tieMask: int
    marginPct: float
    oracleCost: float
    pos: Optional[Tuple[float, float, float]]
    globalBestSlot: Optional[int]
    globalBestCost: Optional[float]
    lookOffset: Optional[int]
    lookAzimuth: Optional[int]


class Cost(NamedTuple):
    workload: str
    level: int
    pose: int
    cell: int
    slot: int
    nodeTests: int
    triTests: int
    composite: float
    overheadNodeTests: int
    overheadObjectTests: int
    entrantId: Optional[int]


def normalize_key(key: Any) -> str:
    return "".join(ch for ch in str(key).lower() if ch.isalnum())


def normalize_workload(label: Any) -> str:
    """Map the tool's workload spelling onto W_ray / W_cull, or raise."""
    key = normalize_key(label)
    if key in ("wray", "ray", "wraytraversal"):
        return "W_ray"
    if key in ("wcull", "cull", "wculling"):
        return "W_cull"
    raise TableError(f"unknown workload label {label!r}; expected one of {list(WORKLOADS)}")


def _read_table(path: Path, required: Sequence[str], optional: Sequence[str]
                ) -> List[Dict[str, str]]:
    if not path.is_file():
        raise TableError(f"{path.name} not found in {path.parent}")
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        header = list(reader.fieldnames or [])
        missing = [c for c in required if c not in header]
        if missing:
            raise TableError(
                f"{path.name}: columns missing that this flow needs: {missing}; "
                f"header {header} (required {list(required)}, optional {list(optional)})")
        unknown = [c for c in header if c not in required and c not in optional]
        if unknown:
            print(f"  note: {path.name} carries columns this flow ignores: {unknown}", flush=True)
        return [dict(r) for r in reader]


def _f(row: Dict[str, str], key: str, path: Path) -> float:
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise TableError(f"{path.name}: cannot read {key}={row.get(key)!r} in row {row}") from exc


def _i(row: Dict[str, str], key: str, path: Path) -> int:
    return int(_f(row, key, path))


def _opt_f(row: Dict[str, str], key: str) -> Optional[float]:
    """A numeric column that may be absent or blank (the tool leaves global-best blank)."""
    raw = row.get(key)
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _opt_i(row: Dict[str, str], key: str) -> Optional[int]:
    value = _opt_f(row, key)
    return None if value is None else int(value)


def _mask(row: Dict[str, str], key: str, path: Path) -> int:
    raw = row.get(key)
    try:
        return int(str(raw), 0)
    except (TypeError, ValueError) as exc:
        raise TableError(f"{path.name}: cannot read {key}={raw!r} as an integer mask") from exc


def read_cells(directory: Path) -> List[Cell]:
    """cells.csv -> one row per (workload, depthLevel, poseId, cell)."""
    path = Path(directory) / "cells.csv"
    rows = _read_table(path, CELLS_REQUIRED, CELLS_OPTIONAL)
    cells = []
    for r in rows:
        x, y, z = (_opt_f(r, "posX"), _opt_f(r, "posY"), _opt_f(r, "posZ"))
        cells.append(Cell(
            workload=normalize_workload(r["workload"]), level=_i(r, "depthLevel", path),
            pose=_i(r, "poseId", path), cell=_opt_i(r, "cell") or 0,
            winner=_i(r, "winnerSlot", path), tieMask=_mask(r, "tieMask", path),
            marginPct=_f(r, "marginPct", path), oracleCost=_f(r, "oracleCost", path),
            pos=None if None in (x, y, z) else (x, y, z),
            globalBestSlot=_opt_i(r, "globalBestSlot"),
            globalBestCost=_opt_f(r, "globalBestCost"),
            lookOffset=_opt_i(r, "lookOffsetIdx"), lookAzimuth=_opt_i(r, "lookAzimuthIdx")))
    if not cells:
        raise TableError(f"{path} has no data rows")
    return cells


def read_costs(directory: Path) -> List[Cost]:
    """costs.csv -> one row per (workload, depthLevel, poseId, cell, slot)."""
    path = Path(directory) / "costs.csv"
    rows = _read_table(path, COSTS_REQUIRED, COSTS_OPTIONAL)
    costs = [Cost(workload=normalize_workload(r["workload"]),
                  level=_i(r, "depthLevel", path), pose=_i(r, "poseId", path),
                  cell=_opt_i(r, "cell") or 0, slot=_i(r, "slot", path),
                  nodeTests=_i(r, "nodeTests", path), triTests=_i(r, "triTests", path),
                  composite=_f(r, "composite", path),
                  overheadNodeTests=_i(r, "overheadNodeTests", path),
                  overheadObjectTests=_i(r, "overheadObjectTests", path),
                  entrantId=_opt_i(r, "entrantId")) for r in rows]
    if not costs:
        raise TableError(f"{path} has no data rows")
    return costs


def _num_or_none(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def iter_dicts(node: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from iter_dicts(value)
    elif isinstance(node, list):
        for item in node:
            yield from iter_dicts(item)


def _first_number(flat: Dict[str, Any], keys: Sequence[str]) -> Optional[int]:
    for key in keys:
        value = _num_or_none(flat.get(key))
        if value is not None:
            return int(value)
    return None


def _first_text(flat: Dict[str, Any], keys: Sequence[str]) -> Optional[str]:
    for key in keys:
        value = flat.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def read_bucket_table(directory: Path) -> Dict[str, Any]:
    """bucket_table.json -> {"slots": [...], "excluded": [...], "totalMemoryBytes": int|None,
    "notes": [...]}.

    Entries are found tolerantly (any dict carrying a slot index is a slot; one with a
    status but no slot index is an excluded entrant) and their keys are normalised to
    slot / entrantId / name / status / reason / memoryBytes. Runtime memory falls back
    to the table's own total (`totalMemoryBytes` in the real tool) and is reported as
    unavailable when neither exists - never invented. A file whose Windows paths are not
    escaped is re-read by `load_json_tolerant` and the repair is noted.
    """
    path = Path(directory) / "bucket_table.json"
    notes: List[str] = []
    data = load_json_tolerant(path, notes)
    if data is None:
        return {"slots": [], "excluded": [], "totalMemoryBytes": None, "notes": notes}

    total_memory: Optional[int] = None
    for node in iter_dicts(data):
        flat = {normalize_key(k): v for k, v in node.items()}
        for key in ("totalmemorybytes", "totalmemory", "memorybytes"):
            value = _num_or_none(flat.get(key))
            if value is not None:
                total_memory = int(value)
                break
        if total_memory is not None:
            break

    slots: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for node in iter_dicts(data):
        if not any(normalize_key(k) in ("slot", "slotid", "slotindex") for k in node):
            continue
        flat = {normalize_key(k): v for k, v in node.items()}
        # `slot 0` is falsy: test for the key, never for the truth of the value.
        slot: Optional[float] = None
        for key in ("slot", "slotid", "slotindex"):
            if key in flat:
                slot = _num_or_none(flat[key])
                break
        entry = {
            "slot": int(slot) if slot is not None else len(slots),
            "entrantId": _first_number(flat, ("entrantid", "entrant", "id")),
            "name": _first_text(flat, ("name", "label", "entrantname")),
            "status": _first_text(flat, ("status", "exportstatus")) or "-",
            "reason": _first_text(flat, ("reason", "note", "why")) or "",
            "memoryBytes": _first_number(flat, ("memorybytes", "memory", "bytes")),
        }
        if slot is None:
            excluded.append(entry)
            continue
        if entry["memoryBytes"] is None:
            notes.append(f"slot {entry['slot']}: no per-slot memory column found")
        slots.append(entry)
    if not slots:
        notes.append(f"{path.name}: no slot entries found; slot legend and memory unavailable")
    return {"slots": slots, "excluded": excluded, "totalMemoryBytes": total_memory,
            "notes": notes}


def read_manifest(directory: Path) -> Dict[str, Any]:
    data = load_json_tolerant(Path(directory) / "manifest.json", None)
    if not isinstance(data, dict):
        return {}
    return data


def load_json_tolerant(path: Path, notes: Optional[List[str]]) -> Any:
    """Parse a tool JSON file, repairing unescaped backslashes (Windows paths).

    `nosp_partitioner_gradient` currently writes `"mesh": "C:\\Users\\..."` with single
    backslashes, which is not valid JSON. The file is re-read after escaping the stray
    backslashes so runtime memory and the slot legend are still available; the repair is
    always reported, never silent. Returns None when the file cannot be read at all.
    """
    if not path.is_file():
        if notes is not None:
            notes.append(f"{path.name} not found in {path.parent}")
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        if notes is not None:
            notes.append(f"{path.name} unreadable: {exc}")
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        repaired = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", text)
        try:
            data = json.loads(repaired)
        except json.JSONDecodeError:
            if notes is not None:
                notes.append(f"{path.name} unreadable: {exc}")
            return None
        message = (f"{path.name} is not valid JSON ({exc.msg} at line {exc.lineno}); read after "
                   f"escaping stray backslashes (unescaped Windows path in the tool's output)")
        if notes is not None:
            notes.append(message)
        print(f"  warning: {message}", flush=True)
        return data


def load_collection(directory: Path) -> Dict[str, Any]:
    directory = Path(directory)
    return {"directory": directory, "cells": read_cells(directory),
            "costs": read_costs(directory), "bucket": read_bucket_table(directory),
            "manifest": read_manifest(directory)}


def bucket_memory_bytes(bucket: Dict[str, Any]) -> Optional[int]:
    """Summed per-slot memory when the table has it, else the table's own total."""
    values = [s["memoryBytes"] for s in bucket["slots"] if s["memoryBytes"] is not None]
    if values and len(values) == len(bucket["slots"]):
        return int(sum(values))
    return bucket.get("totalMemoryBytes")


# -- pose geometry ---------------------------------------------------------------

_GEO_GOOD = ("pose", "poses", "position", "positions", "camera", "cameras", "direction",
             "directions", "dir", "sample", "samples", "view", "views", "orbit", "eye")
_GEO_BAD = ("quat", "orientation", "rotation", "rot", "normal", "color", "colour",
            "logits", "weights", "prob", "seed", "depth", "scale", "radius")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _dict_vector(node: Dict[str, Any]) -> Optional[Tuple[List[float], Optional[int]]]:
    flat = {normalize_key(k): v for k, v in node.items()}
    vec = None
    for keys in (("x", "y", "z"), ("px", "py", "pz"), ("x0", "x1", "x2")):
        if all(_is_number(flat.get(k)) for k in keys):
            vec = [float(flat[k]) for k in keys]
            break
    if vec is None:
        return None
    return vec, _first_number(flat, ("poseid", "id", "index", "sampleid"))


def _as_vectors(seq: Sequence[Any]) -> Optional[Tuple[List[List[float]], Optional[List[int]]]]:
    """Interpret `seq` as per-pose vectors; None when it is something else."""
    if not isinstance(seq, (list, tuple)) or len(seq) < 4:
        return None
    vectors: List[List[float]] = []
    ids: List[int] = []
    ids_ok = True
    for item in seq:
        if isinstance(item, dict):
            got = _dict_vector(item)
            if got is None:
                return None
            vec, ident = got
            ids_ok = ids_ok and ident is not None
            ids.append(ident if ident is not None else -1)
        elif isinstance(item, (list, tuple)) and len(item) >= 3 and all(
                _is_number(x) for x in item[:3]):
            vec = [float(x) for x in item[:3]]
            ids_ok = False
        else:
            return None
        vectors.append(vec)
    return vectors, (ids if ids_ok else None)


def _iter_vector_candidates(node: Any, path: Tuple[str, ...] = ()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _iter_vector_candidates(value, path + (str(key),))
    elif isinstance(node, (list, tuple)):
        parsed = _as_vectors(node)
        if parsed is not None:
            yield path, parsed
        else:
            for index, item in enumerate(node):
                if isinstance(item, (dict, list, tuple)):
                    yield from _iter_vector_candidates(item, path + (str(index),))


def _look_geometry(positions: Dict[int, Tuple[float, float, float]]
                   ) -> Optional[Dict[int, Tuple[float, float]]]:
    """(lon, lat) of the look direction, taken from the camera towards the centroid."""
    if not positions:
        return None
    centre = [sum(p[i] for p in positions.values()) / len(positions) for i in range(3)]
    geometry: Dict[int, Tuple[float, float]] = {}
    for pose, p in positions.items():
        direction = [centre[i] - p[i] for i in range(3)]
        norm = math.sqrt(sum(d * d for d in direction))
        if norm <= 0.0:
            return None
        geometry[pose] = (math.degrees(math.atan2(direction[1], direction[0])),
                          math.degrees(math.asin(max(-1.0, min(1.0, direction[2] / norm)))))
    return geometry


def level_geometry(rows: Sequence[Cell], manifest: Dict[str, Any]
                   ) -> Tuple[Optional[Dict[int, Tuple[float, float]]], str]:
    """Pose-sphere geometry for one level: exact positions, then the manifest, then none."""
    poses = sorted({c.pose for c in rows})
    positions = {c.pose: c.pos for c in rows if c.pos is not None}
    if len(positions) == len(poses):
        geometry = _look_geometry(positions)
        if geometry is not None:
            return geometry, ("cells.csv posX/posY/posZ (look direction towards the "
                              "sampled-position centroid)")
    found, source = pose_geometry(manifest, poses)
    if found is not None:
        return found, source
    return None, "pose index (no pose position in cells.csv and none in manifest.json)"


def pose_geometry(manifest: Dict[str, Any], pose_ids: Sequence[int]
                  ) -> Tuple[Optional[Dict[int, Tuple[float, float]]], str]:
    """Fallback: a pose table inside manifest.json, matched by poseId or record order."""
    wanted = sorted({int(p) for p in pose_ids})
    best: Optional[Tuple[int, Tuple[str, ...], List[List[float]], Optional[List[int]]]] = None
    for path, (vectors, ids) in _iter_vector_candidates(manifest):
        if len(vectors) != len(wanted):
            continue
        label = " ".join(path).lower()
        score = 2 if any(token in label for token in _GEO_GOOD) else 0
        if any(token in label for token in _GEO_BAD):
            score -= 3
        if best is None or (score, -len(path)) > (best[0], -len(best[1])):
            best = (score, path, vectors, ids)
    if best is None or best[0] <= -3:
        return None, "pose index (no usable pose table in manifest.json)"
    _, path, vectors, ids = best
    positions = {}
    for index, vec in enumerate(vectors):
        pose = ids[index] if ids is not None and index < len(ids) else wanted[index]
        positions[int(pose)] = (vec[0], vec[1], vec[2])
    geometry = _look_geometry(positions)
    if geometry is None or len(geometry) != len(wanted):
        return None, "pose index (pose table did not cover every poseId)"
    ident = "poseId" if ids is not None else "record order"
    return geometry, f"manifest.json:{'/'.join(path)} (matched by {ident})"


# -- statistics ------------------------------------------------------------------


def binned_majority(keys: Sequence[Tuple[int, int]], slots: Sequence[int],
                    n_bins: Tuple[int, int] = (LAT_BINS, LON_BINS)
                    ) -> Dict[Tuple[int, int], Counter]:
    bins: Dict[Tuple[int, int], Counter] = defaultdict(Counter)
    for (row, col), slot in zip(keys, slots):
        bins[(row, col)][slot] += 1
    return bins


def level_layout(cells: Sequence[Cell], geometry: Optional[Dict[int, Tuple[float, float]]]
                 ) -> Tuple[List[float], List[float], List[Tuple[int, int]], str]:
    """(xs, ys, (row_bin, col_bin) per cell, axis description) for one level.

    With pose geometry the map is equirectangular (longitude, latitude) and the bins are
    latitude x longitude. Without it the pose index is laid out in reading order over a
    12-column grid and the bins are contiguous index blocks, clearly labelled.
    """
    xs: List[float] = []
    ys: List[float] = []
    bins: List[Tuple[int, int]] = []
    if geometry is not None:
        for c in cells:
            lon, lat = geometry[c.pose]
            xs.append(lon)
            ys.append(lat)
            col = min(LON_BINS - 1, max(0, int((lon + 180.0) / 360.0 * LON_BINS)))
            row = min(LAT_BINS - 1, max(0, int((lat + 90.0) / 180.0 * LAT_BINS)))
            bins.append((row, col))
        return xs, ys, bins, "equirectangular (longitude x latitude)"

    count = len(cells)
    rows = max(1, math.ceil(count / GRID_COLUMNS))
    for index in range(count):
        xs.append(float(index % GRID_COLUMNS))
        ys.append(float(-(index // GRID_COLUMNS)))
        row = min(LAT_BINS - 1, (index // GRID_COLUMNS) * LAT_BINS // rows)
        bins.append((row, index % GRID_COLUMNS))
    return xs, ys, bins, "pose index grid (12 poses per row, 6 x 12 binned blocks)"


def render_table(bins: Dict[Tuple[int, int], Counter], legend: Dict[int, str],
                 width: int = 4) -> str:
    """The sketch's `|x_06||x_02|...` majority table ('.' = bin with no cells)."""
    lines = []
    for row in range(LAT_BINS):
        cells = []
        for col in range(LON_BINS):
            counter = bins.get((row, col))
            if not counter:
                cells.append("|" + "." * width)
                continue
            top = max(counter.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            cells.append("|" + legend.get(top, f"x_{top:02d}")[:width].ljust(width))
        lines.append("".join(cells) + "|")
    ambiguous = sum(1 for counter in bins.values()
                    if counter and max(counter.values()) * 2 <= sum(counter.values()))
    lines.append(f"# bins with no strict majority: {ambiguous}/{len(bins)}")
    return "\n".join(lines)


def _tie_bits(mask: int) -> int:
    try:
        return int(mask).bit_count()
    except AttributeError:  # pragma: no cover - Python < 3.10
        return bin(int(mask)).count("1")


# -- outputs ---------------------------------------------------------------------


def build_maps(coll: Dict[str, Any], out_dir: Path, *, emit_png: bool = True) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cells: List[Cell] = coll["cells"]
    bucket = coll["bucket"]
    notes: List[str] = []
    files: List[str] = []

    plt = None
    mpl_version: Optional[str] = None
    if emit_png:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt_mod  # lazy on purpose
            plt = plt_mod
            mpl_version = matplotlib.__version__
        except Exception as exc:  # noqa: BLE001 - a degradation must never crash the flow
            emit_png = False
            reason = f"matplotlib unavailable in {sys.executable}: {exc}"
            notes.append(reason + "; PNG maps skipped, text tables/CSV/Markdown written instead")
            print(f"NOTICE: {reason}", flush=True)

    # Every winner must have a colour and a legend entry even when bucket_table.json
    # could not be parsed (reported in a note, never silent).
    bucket_slots = {s["slot"] for s in bucket["slots"]}
    winner_slots = {c.winner for c in cells}
    slots = sorted(bucket_slots | winner_slots)
    missing_from_bucket = sorted(winner_slots - bucket_slots)
    if missing_from_bucket:
        notes.append(f"cells.csv winners {missing_from_bucket} are not listed in "
                     f"bucket_table.json; legend falls back to the slot index")
    slot_meta = {s["slot"]: s for s in bucket["slots"]}
    # The plan's sketch labels slots by entrant id (x_06); several slots can share one
    # entrant (the three flatbvh leaf sizes), so fall back to slot ids when they collide.
    entrant_ids = [slot_meta.get(s, {}).get("entrantId", s) for s in slots]
    by_entrant = len(set(entrant_ids)) == len(entrant_ids)
    legend = {s: f"x_{(slot_meta.get(s, {}).get('entrantId', s) if by_entrant else s):02d}"
              for s in slots}
    legend_text = " | ".join(
        f"{legend[s]} = slot {s}" + (f" ({slot_meta[s]['name']})" if slot_meta.get(s, {}).get("name")
                                     else "") for s in slots)

    workloads = sorted({c.workload for c in cells})
    cell_ids = sorted({c.cell for c in cells})
    single_workload = len(workloads) == 1
    multi_cell = len(cell_ids) > 1

    def stem(prefix: str, workload: str, cell: int, level: int) -> str:
        tag = "" if single_workload else f"_{workload}"
        if multi_cell:
            tag += f"_c{cell}"
        return f"{prefix}{tag}_d{level}"

    win_rows: List[Dict[str, Any]] = []
    geometry_sources: set = set()
    summary: List[str] = [
        f"# Gradient maps — {coll['directory']}",
        "",
        f"- cells: {len(cells)} rows, workloads: {', '.join(workloads)}, "
        f"cell index: {cell_ids[0] if not multi_cell else cell_ids}",
        f"- PNG maps: {'yes (matplotlib ' + str(mpl_version) + ')' if emit_png else 'no'}",
        f"- table style: {LAT_BINS} (latitude) x {LON_BINS} (longitude) majority winner",
        "",
        "| slot | entrant | name | status | memory (bytes) |",
        "|---:|---:|---|---|---:|",
    ]
    for slot in slots:
        meta = slot_meta.get(slot, {})
        summary.append(f"| {slot} | {meta.get('entrantId', slot)} | {meta.get('name') or '?'} | "
                       f"{meta.get('status', 'unknown')} | "
                       f"{meta.get('memoryBytes') if meta.get('memoryBytes') is not None else '?'} |")
    summary += ["", "| workload | level | cell | cells | winning slots (share) | ties | "
                   "mean margin % |", "|---|---:|---:|---:|---|---:|---:|"]
    for workload, level, cell in sorted({(c.workload, c.level, c.cell) for c in cells}):
        rows = sorted((c for c in cells
                       if (c.workload, c.level, c.cell) == (workload, level, cell)),
                      key=lambda c: (c.lookOffset or 0, c.lookAzimuth or 0, c.pose))
        geometry, source = level_geometry(rows, coll["manifest"])
        geometry_sources.add(source)
        xs, ys, bins, axis = level_layout(rows, geometry)
        winners = [c.winner for c in rows]
        margins = [c.marginPct for c in rows]
        ties = [i for i, c in enumerate(rows) if _tie_bits(c.tieMask) > 1]
        share = Counter(winners)
        base = stem("gradient", workload, cell, level)

        table_path = out_dir / f"{base}.txt"
        table_path.write_text(
            f"# {coll['directory'].name} — gradient map, workload {workload}, depth level "
            f"{level}, cell {cell}\n"
            f"# {len(rows)} pose cells | {axis} | geometry: {source}\n"
            f"# legend: {legend_text}\n"
            + render_table(binned_majority(bins, winners), legend) + "\n", encoding="utf-8")
        files.append(table_path.name)

        if plt is not None:
            fig, ax = plt.subplots(figsize=(12.0, 6.0), dpi=110)
            for slot in slots:
                picked = [i for i, s in enumerate(winners) if s == slot]
                if not picked:
                    continue
                meta = slot_meta.get(slot, {})
                label = f"{legend[slot]} slot {slot}" + (
                    f" ({meta['name']})" if meta.get("name") else "")
                ax.scatter([xs[i] for i in picked], [ys[i] for i in picked],
                           color=SLOT_COLORS[slot % len(SLOT_COLORS)], marker="s", s=46,
                           linewidths=0.0, label=label)
            if ties:
                ax.scatter([xs[i] for i in ties], [ys[i] for i in ties], facecolors="none",
                           edgecolors="black", marker="s", s=64, linewidths=0.8,
                           label=f"tie within {TIE_MASK_TOLERANCE * 100:.1f} %")
            if geometry is not None:
                ax.set_xlim(-180, 180)
                ax.set_ylim(-90, 90)
                ax.set_xticks(range(-180, 181, 30))
                ax.set_yticks(range(-90, 91, 30))
                ax.set_xlabel("longitude (deg)")
                ax.set_ylabel("latitude (deg)")
            else:
                ax.set_xlabel("pose index within row")
                ax.set_ylabel("row (top = lowest poseId)")
            ax.set_title(f"Winning structure per pose cell — {workload}, depth level {level}"
                         + (f", cell {cell}" if multi_cell else "")
                         + f" ({len(rows)} cells, {source})", fontsize=11)
            ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=4, fontsize=8)
            fig.tight_layout()
            png = out_dir / f"{base}.png"
            fig.savefig(png)
            plt.close(fig)
            files.append(png.name)

            fig, ax = plt.subplots(figsize=(12.0, 6.0), dpi=110)
            scatter = ax.scatter(xs, ys, c=margins, cmap="viridis", marker="s", s=46,
                                 linewidths=0.0)
            fig.colorbar(scatter, ax=ax, label="winner margin (%)")
            if geometry is not None:
                ax.set_xlim(-180, 180)
                ax.set_ylim(-90, 90)
                ax.set_xticks(range(-180, 181, 30))
                ax.set_yticks(range(-90, 91, 30))
                ax.set_xlabel("longitude (deg)")
                ax.set_ylabel("latitude (deg)")
            else:
                ax.set_xlabel("pose index within row")
                ax.set_ylabel("row (top = lowest poseId)")
            ax.set_title(f"Winner margin — {workload}, depth level {level}"
                         + (f", cell {cell}" if multi_cell else ""), fontsize=11)
            fig.tight_layout()
            mpng = out_dir / (stem("margin", workload, cell, level) + ".png")
            fig.savefig(mpng)
            plt.close(fig)
            files.append(mpng.name)

        summary.append(
            f"| {workload} | {level} | {cell} | {len(rows)} | "
            + ", ".join(f"{legend[s]} {share[s] / len(rows):.1%}" for s in sorted(share))
            + f" | {len(ties)} | {sum(margins) / len(margins):.4f} |")
        for slot in slots:
            win_rows.append({"workload": workload, "depthLevel": level, "cell": cell,
                             "slot": slot,
                             "entrantId": slot_meta.get(slot, {}).get("entrantId", slot),
                             "name": slot_meta.get(slot, {}).get("name") or "",
                             "winCount": share.get(slot, 0),
                             "winShare": round(share.get(slot, 0) / len(rows), 6),
                             "cellCount": len(rows)})

    share_path = out_dir / "win_share.csv"
    with share_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["workload", "depthLevel", "cell", "slot",
                                                "entrantId", "name", "winCount", "winShare",
                                                "cellCount"])
        writer.writeheader()
        writer.writerows(win_rows)
    files.append(share_path.name)

    if bucket["excluded"]:
        summary += ["", "## Entrants excluded from the bucket (never labelled, never scored)", "",
                    "| entrant | name | status | reason |", "|---:|---|---|---|"]
        summary += [f"| {e.get('entrantId')} | {e.get('name') or '?'} | {e.get('status')} | "
                    f"{e.get('reason') or '-'} |" for e in bucket["excluded"][:20]]
    summary += ["", f"- slot table notes: {'; '.join(bucket['notes']) if bucket['notes'] else 'none'}",
                f"- geometry: {'; '.join(sorted(geometry_sources)) or 'unknown'}",
                f"- degradations: {'; '.join(notes) if notes else 'none'}"]
    summary_path = out_dir / "gradient_summary.md"
    summary_path.write_text("\n".join(summary) + "\n", encoding="utf-8")
    files.append(summary_path.name)

    status = {"directory": str(coll["directory"]), "out": str(out_dir), "python": sys.executable,
              "matplotlib": mpl_version, "png": bool(emit_png and plt is not None),
              "png_skipped_reason": None if (emit_png and plt is not None) else (
                  notes[0] if notes else "disabled by --no-png"),
              "cellRows": len(cells), "workloads": workloads, "cells": cell_ids,
              "slots": slots, "geometry": sorted(geometry_sources), "files": sorted(files),
              "notes": notes}
    (out_dir / "plots_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Partitioner-gradient maps and tables")
    ap.add_argument("directory", type=Path, help="collection dir written by nosp_partitioner_gradient")
    ap.add_argument("--out", type=Path, help="output dir (default: the collection dir)")
    ap.add_argument("--no-png", action="store_true", help="text tables, CSV and Markdown only")
    a = ap.parse_args(argv)
    out_dir = a.out or a.directory
    try:
        coll = load_collection(a.directory)
    except TableError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    status = build_maps(coll, out_dir, emit_png=not a.no_png)
    print(f"gradient maps -> {out_dir} ({len(status['files'])} files, "
          f"png={'yes' if status['png'] else 'no'})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
