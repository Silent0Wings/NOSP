"""
NOSP Structure-Selection Dataset Schema (tools/training/nosp_struct_schema.py)

Reader for the `.nospstruct` sidecar: per-view structure-selection labels, one
file per mesh. The C++ contract is include/nosp/spatial/StructureDatasetSchema.hpp
(frozen); this module mirrors its little-endian, packed layout field for field.

Layout, version 1:
    header            48 bytes: magic "NOSPSTRC", version, entrantCount,
                      gridVariantCount, viewCount, raysPerView, triangleCount,
                      traversalCost (f32), intersectionCost (f32),
                      meshFingerprint, payloadCrc32
    entrant rows      entrantCount x (id u16, status u8, pad u8,
                      nameLen u16, name, configLen u16, config,
                      reasonLen u16, reason)
    grid cell sizes   gridVariantCount x f32
    view records      viewCount x 439 bytes (see VIEW_DTYPE)

payloadCrc32 is the zlib CRC32 of every byte after the header.

`read_nospstruct` validates exactly what the C++ `StructureDatasetFile::Read`
validates. `write_nospstruct` exists for test fixtures only.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np

MAGIC = b"NOSPSTRC"
CURRENT_VERSION = 1

ENTRANT_COUNT = 11
GRID_VARIANT_COUNT = 6
# Grid variants 0..4 are the backend cell size x {0.5, 0.75, 1, 1.5, 2};
# variant 5 is the cube-root rule and is never a sweep point.
GRID_SWEEP_COUNT = 5

# Mirrors EntrantName() in src/spatial/StructureExporters.cpp, in id order.
ENTRANT_NAMES: List[str] = [
    "bruteforce",    # 0
    "bvh-index",     # 1
    "tinybvh",       # 2
    "flatbvh-sah",   # 3
    "octree",        # 4
    "uniform-grid",  # 5
    "kdtree",        # 6
    "rtree",         # 7
    "pca-oriented",  # 8
    "nosp-oracle",   # 9
    "quadtree",      # 10
]
NOSP_ORACLE_ID = ENTRANT_NAMES.index("nosp-oracle")  # reference row, never a winner

# ExportStatus values (StructureExporters.hpp).
STATUS_OK = 0
STATUS_UNCOUNTED = 1
STATUS_NOT_APPLICABLE = 2
MAX_STATUS = STATUS_NOT_APPLICABLE

HEADER_FORMAT = "<8sIIIIIIffII"
HEADER_SIZE = 48
assert struct.calcsize(HEADER_FORMAT) == HEADER_SIZE, (
    f"Header size {struct.calcsize(HEADER_FORMAT)} != {HEADER_SIZE}"
)
PAYLOAD_CRC_OFFSET = HEADER_SIZE - 4

ENTRANT_HEAD_FORMAT = "<HBB"
ENTRANT_HEAD_SIZE = 4

# One ExportStatus-tagged cost, packed (StructCostV1, 25 bytes).
COST_DTYPE = np.dtype(
    [
        ("nodeTests", "<u8"),
        ("triTests", "<u8"),
        ("composite", "<f8"),
        ("status", "u1"),
    ],
    align=False,
)

# One view, packed (StructViewRecordV1, 439 bytes).
VIEW_DTYPE = np.dtype(
    [
        ("viewIndex", "<u4"),
        ("costs", COST_DTYPE, (ENTRANT_COUNT,)),
        ("winner", "<u2"),
        ("marginPct", "<f4"),
        ("tieMask", "<u4"),
        ("gridVariants", COST_DTYPE, (GRID_VARIANT_COUNT,)),
    ],
    align=False,
)
assert COST_DTYPE.itemsize == 25, f"Cost itemsize {COST_DTYPE.itemsize} != 25"
assert VIEW_DTYPE.itemsize == 4 + 25 * 11 + 2 + 4 + 4 + 25 * 6, (
    f"View itemsize {VIEW_DTYPE.itemsize} != 439"
)
VIEW_SIZE = VIEW_DTYPE.itemsize


def _read_string(payload: bytes, offset: int, what: str) -> Tuple[str, int]:
    """Read a u16 length prefix and the bytes it names. Returns (text, next offset)."""
    if offset + 2 > len(payload):
        raise ValueError(f"truncated {what} length in entrant row")
    (length,) = struct.unpack_from("<H", payload, offset)
    offset += 2
    if offset + length > len(payload):
        raise ValueError(f"truncated {what} bytes in entrant row (need {length})")
    text = payload[offset:offset + length].decode("utf-8", errors="replace")
    return text, offset + length


def read_nospstruct(path: Union[str, Path]) -> Dict[str, Any]:
    """
    Load and strictly validate a `.nospstruct` file.

    Returns a dict with:
      header            dict of the 48-byte header fields
      entrants          list of dicts: id, status, name, config, reason
      grid_cell_sizes   np.ndarray float32, length GRID_VARIANT_COUNT
      views             structured np.ndarray of VIEW_DTYPE, length viewCount

    Raises ValueError on any defect (message names it), FileNotFoundError when
    the file is missing.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Structure dataset file not found: {path}")

    data = path.read_bytes()
    if len(data) < HEADER_SIZE:
        raise ValueError(f"truncated header ({len(data)} bytes < {HEADER_SIZE})")

    (
        magic,
        version,
        entrant_count,
        grid_count,
        view_count,
        rays_per_view,
        triangle_count,
        traversal_cost,
        intersection_cost,
        mesh_fingerprint,
        payload_crc32,
    ) = struct.unpack_from(HEADER_FORMAT, data, 0)

    if magic != MAGIC:
        raise ValueError(f"invalid magic: {magic!r} != {MAGIC!r}")
    if version != CURRENT_VERSION:
        raise ValueError(f"unsupported version {version} (expected {CURRENT_VERSION})")
    if entrant_count != ENTRANT_COUNT:
        raise ValueError(f"entrant count {entrant_count} (expected {ENTRANT_COUNT})")
    if grid_count != GRID_VARIANT_COUNT:
        raise ValueError(f"grid variant count {grid_count} (expected {GRID_VARIANT_COUNT})")

    payload = data[HEADER_SIZE:]
    computed_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if computed_crc != payload_crc32:
        raise ValueError(
            f"payload crc32 mismatch in {path.name}: header={payload_crc32}, computed={computed_crc}"
        )

    offset = 0
    entrants: List[Dict[str, Any]] = []
    for index in range(ENTRANT_COUNT):
        if offset + ENTRANT_HEAD_SIZE > len(payload):
            raise ValueError(f"truncated entrant row {index}")
        ent_id, status, _pad = struct.unpack_from(ENTRANT_HEAD_FORMAT, payload, offset)
        offset += ENTRANT_HEAD_SIZE

        if ent_id >= ENTRANT_COUNT:
            raise ValueError(
                f"entrant row {index} has unknown entrant id {ent_id} (kEntrantCount = {ENTRANT_COUNT})"
            )
        if ent_id != index:
            raise ValueError(
                f"entrant row {index} has id {ent_id}; ids must ascend 0..{ENTRANT_COUNT - 1} with no gaps"
            )
        if status > MAX_STATUS:
            raise ValueError(f"entrant {ent_id} has invalid status {status}")

        name, offset = _read_string(payload, offset, "name")
        config, offset = _read_string(payload, offset, "config")
        reason, offset = _read_string(payload, offset, "reason")
        entrants.append(
            {"id": ent_id, "status": status, "name": name, "config": config, "reason": reason}
        )

    grid_bytes = GRID_VARIANT_COUNT * 4
    if offset + grid_bytes > len(payload):
        raise ValueError("truncated grid variant cell sizes")
    grid_cell_sizes = np.frombuffer(
        payload, dtype="<f4", count=GRID_VARIANT_COUNT, offset=offset
    ).astype(np.float32)
    offset += grid_bytes

    remaining = len(payload) - offset
    if remaining < view_count * VIEW_SIZE:
        raise ValueError(
            f"truncated view records: {view_count} views need {view_count * VIEW_SIZE} bytes, "
            f"{remaining} remain"
        )
    if view_count == 0:
        views = np.zeros(0, dtype=VIEW_DTYPE)
    else:
        views = np.frombuffer(payload, dtype=VIEW_DTYPE, count=view_count, offset=offset).copy()
    offset += view_count * VIEW_SIZE

    if offset != len(payload):
        raise ValueError(f"payload contains {len(payload) - offset} trailing unparsed bytes")

    bad_index = np.nonzero(views["viewIndex"] != np.arange(view_count, dtype=np.uint32))[0]
    if bad_index.size:
        first = int(bad_index[0])
        raise ValueError(
            f"view record {first} has viewIndex {int(views['viewIndex'][first])}; "
            "indices must be 0..n-1 ascending with no gaps"
        )
    if view_count and np.any(views["costs"]["status"] > MAX_STATUS):
        raise ValueError("a view has an invalid cost status (> 2) for some entrant")
    if view_count and np.any(views["gridVariants"]["status"] > MAX_STATUS):
        raise ValueError("a view has an invalid cost status (> 2) for some grid variant")

    header = {
        "magic": magic,
        "version": version,
        "entrant_count": entrant_count,
        "grid_variant_count": grid_count,
        "view_count": view_count,
        "rays_per_view": rays_per_view,
        "triangle_count": triangle_count,
        "traversal_cost": traversal_cost,
        "intersection_cost": intersection_cost,
        "mesh_fingerprint": mesh_fingerprint,
        "payload_crc32": payload_crc32,
    }
    return {
        "header": header,
        "entrants": entrants,
        "grid_cell_sizes": grid_cell_sizes,
        "views": views,
    }


def write_nospstruct(
    path: Union[str, Path],
    header: Mapping[str, Any],
    entrants: Sequence[Mapping[str, Any]],
    grid_cell_sizes: Sequence[float],
    views: Any,
) -> None:
    """
    Test-fixture writer. Produces bytes that `StructureDatasetFile::Read` accepts.

    `header` may carry rays_per_view, triangle_count, traversal_cost,
    intersection_cost and mesh_fingerprint (all optional, default 0 / 1.0 / 1.2).
    `views` is anything `np.asarray(views, dtype=VIEW_DTYPE)` accepts.
    Not used by production code.
    """
    if len(entrants) != ENTRANT_COUNT:
        raise ValueError(f"entrant table must have {ENTRANT_COUNT} rows, got {len(entrants)}")

    payload = bytearray()
    for index, row in enumerate(entrants):
        if int(row["id"]) != index:
            raise ValueError(f"entrant row {index} has id {row['id']}; ids must ascend")
        payload += struct.pack(ENTRANT_HEAD_FORMAT, index, int(row["status"]), 0)
        for what in ("name", "config", "reason"):
            raw = str(row.get(what, "")).encode("utf-8")
            if len(raw) > 0xFFFF:
                raise ValueError(f"entrant {index} {what} longer than 65535 bytes")
            payload += struct.pack("<H", len(raw)) + raw

    grid = np.asarray(grid_cell_sizes, dtype="<f4")
    if grid.shape != (GRID_VARIANT_COUNT,):
        raise ValueError(f"need {GRID_VARIANT_COUNT} grid cell sizes, got shape {grid.shape}")
    payload += grid.tobytes()

    view_array = np.asarray(views, dtype=VIEW_DTYPE)
    if view_array.ndim != 1:
        raise ValueError("views must be one-dimensional")
    if np.any(view_array["viewIndex"] != np.arange(len(view_array), dtype=np.uint32)):
        raise ValueError("view indices must be 0..n-1 ascending with no gaps")
    payload += view_array.tobytes()

    crc = zlib.crc32(bytes(payload)) & 0xFFFFFFFF
    head = struct.pack(
        HEADER_FORMAT,
        MAGIC,
        CURRENT_VERSION,
        ENTRANT_COUNT,
        GRID_VARIANT_COUNT,
        len(view_array),
        int(header.get("rays_per_view", 0)),
        int(header.get("triangle_count", 0)),
        float(header.get("traversal_cost", 1.0)),
        float(header.get("intersection_cost", 1.2)),
        int(header.get("mesh_fingerprint", 0)),
        crc,
    )
    Path(path).write_bytes(head + bytes(payload))


def summarize(ds: Mapping[str, Any]) -> Dict[str, Any]:
    """
    Per-mesh summary of a dataset returned by `read_nospstruct`.

    - winner_histogram: list of ENTRANT_COUNT counts; a view counts toward its
      winner only when the winner row is Ok (degenerate views with no Ok
      entrant are excluded).
    - per_entrant: per entrant, the number of Ok views and the mean / median
      composite over Ok rows only (NaN when there are none).
    - global_best: the entrant id with the lowest mean composite among entrants
      that are Ok on EVERY view (ties go to the lowest id); None when none is.
      nosp-oracle is never a candidate: it is a per-view reference that the
      selector never makes a winner (StructureSelector.cpp), so a global best
      it could be would make the view-dependence index 1 and the gain negative.
    - view_dependence_index: share of views whose winner is not global_best.
    - oracle_gain_pct: 100 * (mean global-best composite - mean per-view winner
      composite) / mean global-best composite, over views whose winner is Ok.
    - grid_sweep_best: index 0..4 of the sweep grid variant with the lowest mean
      composite over its Ok rows (ties to the lowest index); None if none is Ok.
    """
    views = ds["views"]
    n = len(views)

    status = views["costs"]["status"]                              # (n, 11) u1
    ok = status == STATUS_OK                                       # (n, 11) bool
    composite = views["costs"]["composite"].astype(np.float64)     # (n, 11)
    winners = views["winner"].astype(np.int64)                     # (n,)

    valid_winner = winners < ENTRANT_COUNT
    winner_ok = np.zeros(n, dtype=bool)
    if n:
        clipped = np.minimum(winners, ENTRANT_COUNT - 1)
        winner_ok = valid_winner & ok[np.arange(n), clipped]

    if winner_ok.any():
        histogram = np.bincount(winners[winner_ok], minlength=ENTRANT_COUNT)[:ENTRANT_COUNT]
    else:
        histogram = np.zeros(ENTRANT_COUNT, dtype=np.int64)

    per_entrant: List[Dict[str, Any]] = []
    for e in range(ENTRANT_COUNT):
        values = composite[ok[:, e], e]
        per_entrant.append(
            {
                "id": e,
                "name": ENTRANT_NAMES[e],
                "ok_views": int(values.size),
                "mean_composite": float(values.mean()) if values.size else math.nan,
                "median_composite": float(np.median(values)) if values.size else math.nan,
            }
        )

    global_best = None
    if n:
        all_ok = ok.all(axis=0)
        if all_ok.any():
            means = [
                float(composite[:, e].mean()) if all_ok[e] and e != NOSP_ORACLE_ID else math.inf
                for e in range(ENTRANT_COUNT)
            ]
            if min(means) < math.inf:
                global_best = int(np.argmin(means))

    view_dependence_index = math.nan
    oracle_gain_pct = math.nan
    if global_best is not None:
        view_dependence_index = float(np.mean(winners != global_best))
        if winner_ok.any():
            best_mean = float(composite[winner_ok, global_best].mean())
            winner_mean = float(composite[winner_ok, winners[winner_ok]].mean())
            if best_mean > 0.0:
                oracle_gain_pct = 100.0 * (best_mean - winner_mean) / best_mean

    grid_sizes = views["gridVariants"]
    grid_ok = grid_sizes["status"] == STATUS_OK
    grid_composite = grid_sizes["composite"].astype(np.float64)
    grid_means: List[float] = []
    for g in range(GRID_SWEEP_COUNT):
        sel = grid_ok[:, g]
        grid_means.append(float(grid_composite[sel, g].mean()) if sel.any() else math.inf)
    grid_sweep_best = None
    if any(math.isfinite(m) for m in grid_means):
        grid_sweep_best = int(np.argmin(grid_means))

    return {
        "view_count": n,
        "winner_histogram": [int(c) for c in histogram],
        "per_entrant": per_entrant,
        "global_best": global_best,
        "global_best_name": ENTRANT_NAMES[global_best] if global_best is not None else None,
        "view_dependence_index": view_dependence_index,
        "oracle_gain_pct": oracle_gain_pct,
        "grid_sweep_best": grid_sweep_best,
    }
