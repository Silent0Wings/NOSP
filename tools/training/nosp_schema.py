"""
NOSP Dataset Schema Contract & Binary Parser (tools/training/nosp_schema.py)

Shared binary dataset format between C++ writers and PyTorch ML dataset loaders.
Header: 64 bytes.
Record: 684 bytes (schema v2: 672 + three trailing view-depth float32 fields).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import NamedTuple, Tuple, Union

import numpy as np

MAGIC = b"NOSPDS\x00\x00"
CURRENT_VERSION = 2
HEADER_SIZE = 64
RECORD_SIZE = 684
CANDIDATE_COUNT = 153

# Header struct format:
# magic: 8s
# version: uint16 (H)
# reserved16: uint16 (H)
# recordCount: uint32 (I)
# candidateCount: uint32 (I)
# axesCount: uint32 (I)
# tMin: float (f)
# tMax: float (f)
# tStep: float (f)
# ct: float (f)
# ci: float (f)
# recordSize: uint32 (I)
# payloadCrc32: uint32 (I)
# reserved: 12s
HEADER_FORMAT = "<8sHHIIIfffffII12s"
assert struct.calcsize(HEADER_FORMAT) == HEADER_SIZE, f"Header format size {struct.calcsize(HEADER_FORMAT)} != {HEADER_SIZE}"

# Numpy structured dtype matching C++ DatasetRecord bit-for-bit (packed, little-endian)
CAMERA_POSE_DTYPE = np.dtype([
    ("posX", "<f4"),
    ("posY", "<f4"),
    ("posZ", "<f4"),
    ("rotW", "<f4"),
    ("rotX", "<f4"),
    ("rotY", "<f4"),
    ("rotZ", "<f4"),
    ("fov", "<f4"),
    ("viewpointId", "<u4"),
], align=False)
assert CAMERA_POSE_DTYPE.itemsize == 36, f"CameraPoseRecord size {CAMERA_POSE_DTYPE.itemsize} != 36"

DATASET_RECORD_DTYPE = np.dtype([
    ("pose", CAMERA_POSE_DTYPE),
    ("bestAxis", "<u4"),
    ("bestT", "<f4"),
    ("bestCost", "<f4"),
    ("sahCost", "<f4"),
    ("headroomPct", "<f4"),
    ("nearTie", "u1"),
    ("_reserved8", "3u1"),
    ("costVector", f"<{CANDIDATE_COUNT}f4"),
    # Schema v2 trailing view-depth label, appended AFTER costVector so every
    # pre-existing field keeps its byte offset (frozen contract with the C++
    # DatasetRecord; viewDepthHeadroomPct > headroomPct means the view-aligned
    # family won for this viewpoint).
    ("viewDepthBestT", "<f4"),
    ("viewDepthBestDistance", "<f4"),
    ("viewDepthHeadroomPct", "<f4"),
], align=False)
assert DATASET_RECORD_DTYPE.itemsize == RECORD_SIZE, f"DatasetRecord size {DATASET_RECORD_DTYPE.itemsize} != {RECORD_SIZE}"


class DatasetHeader(NamedTuple):
    magic: bytes
    version: int
    record_count: int
    candidate_count: int
    axes_count: int
    t_min: float
    t_max: float
    t_step: float
    ct: float
    ci: float
    record_size: int
    payload_crc32: int


def load_nosp_dataset(filepath: Union[str, Path]) -> Tuple[DatasetHeader, np.ndarray]:
    """
    Load and strictly validate a NOSP binary dataset file.
    Raises ValueError or IOError if corrupted, truncated, or version-mismatched.
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    file_size = path.stat().st_size
    if file_size < HEADER_SIZE:
        raise ValueError(f"File size {file_size} is smaller than header size {HEADER_SIZE}")

    with path.open("rb") as f:
        header_bytes = f.read(HEADER_SIZE)
        (
            magic,
            version,
            _reserved16,
            record_count,
            candidate_count,
            axes_count,
            t_min,
            t_max,
            t_step,
            ct,
            ci,
            record_size,
            payload_crc32,
            _reserved,
        ) = struct.unpack(HEADER_FORMAT, header_bytes)

        if magic != MAGIC:
            raise ValueError(f"Invalid magic identifier: expected {MAGIC!r}, got {magic!r}")

        if version != CURRENT_VERSION:
            raise ValueError(f"Unsupported schema version: expected {CURRENT_VERSION}, got {version}")

        if record_size != RECORD_SIZE:
            raise ValueError(f"Record size mismatch: header says {record_size}, expected {RECORD_SIZE}")

        expected_payload_bytes = record_count * RECORD_SIZE
        if file_size != HEADER_SIZE + expected_payload_bytes:
            raise ValueError(
                f"File corruption: expected {HEADER_SIZE + expected_payload_bytes} bytes, "
                f"got {file_size} bytes"
            )

        payload_bytes = f.read(expected_payload_bytes)
        if len(payload_bytes) != expected_payload_bytes:
            raise ValueError("Unexpected EOF while reading records")

        # Verify CRC32 checksum
        actual_crc = zlib.crc32(payload_bytes) & 0xFFFFFFFF
        if actual_crc != payload_crc32:
            raise ValueError(
                f"CRC32 checksum mismatch: header says {payload_crc32:#010x}, "
                f"calculated {actual_crc:#010x}"
            )

    header = DatasetHeader(
        magic=magic,
        version=version,
        record_count=record_count,
        candidate_count=candidate_count,
        axes_count=axes_count,
        t_min=t_min,
        t_max=t_max,
        t_step=t_step,
        ct=ct,
        ci=ci,
        record_size=record_size,
        payload_crc32=payload_crc32,
    )

    records = np.frombuffer(payload_bytes, dtype=DATASET_RECORD_DTYPE, count=record_count)
    return header, records


def write_nosp_dataset(
    filepath: Union[str, Path],
    records: np.ndarray,
    ct: float = 1.0,
    ci: float = 1.2,
) -> None:
    """
    Write records array to a binary NOSP dataset file with valid header and CRC32.
    """
    path = Path(filepath)
    if records.dtype != DATASET_RECORD_DTYPE:
        raise ValueError(f"Records must have dtype {DATASET_RECORD_DTYPE}, got {records.dtype}")

    record_count = len(records)
    payload_bytes = records.tobytes()
    payload_crc32 = (zlib.crc32(payload_bytes) & 0xFFFFFFFF) if record_count > 0 else 0

    header_bytes = struct.pack(
        HEADER_FORMAT,
        MAGIC,
        CURRENT_VERSION,
        0,
        record_count,
        CANDIDATE_COUNT,
        3,
        0.0,
        1.0,
        0.02,
        ct,
        ci,
        RECORD_SIZE,
        payload_crc32,
        b"\x00" * 12,
    )

    with path.open("wb") as f:
        f.write(header_bytes)
        f.write(payload_bytes)


# ---------------------------------------------------------------------------
# Provenance sidecar (PATH.provenance.json) -- bunny-ground-truth-dataset.
#
# Python mirror of include/nosp/spatial/DatasetProvenance.hpp. The C++
# collector writes one flat JSON object per dataset that identifies the scored
# geometry (scene_geometry_sha256, plus mesh_sha256 when the scene came from a
# file) and every effective orbit/evaluator parameter. The key set is CLOSED:
# an unknown or missing key is an error, exactly as in the C++ reader.
# ---------------------------------------------------------------------------

import json as _json

#: SHA-256 of the canonical Stanford Bunny asset (mirror of
#: nosp::render::kBunnyAssetSha256 in include/nosp/render/MeshAsset.hpp).
BUNNY_SHA256 = "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c"
#: Canonical bunny triangle count (mirror of kBunnyTriangleCount).
BUNNY_TRIANGLE_COUNT = 4968

PROVENANCE_FORMAT = "nosp-dataset-provenance"
#: Format version this reader prefers / the C++ writer currently emits.
#: Both version 1 (no radius_* keys; multi-distance-orbit-sampling.md's
#: "v1 implies fixed") and version 2 are accepted -- see
#: PROVENANCE_KEYS_BY_VERSION / load_provenance.
PROVENANCE_FORMAT_VERSION = 3
SUPPORTED_PROVENANCE_FORMAT_VERSIONS = (1, 2, 3)

#: Exact key order written by ProvenanceToJson (C++) for format_version 1.
#: Kept as a tuple so a test can assert the C++ output carries exactly these
#: keys in this order.
PROVENANCE_KEYS_V1 = (
    "format", "format_version", "complete", "tool", "build_git_commit",
    "scene_source", "mesh_path", "mesh_sha256", "scene_geometry_sha256",
    "triangle_count",
    "aabb_min_x", "aabb_min_y", "aabb_min_z", "aabb_max_x", "aabb_max_y", "aabb_max_z",
    "orbit_view_count", "orbit_radius_requested", "orbit_radius_effective",
    "orbit_fovy_deg", "orbit_relax_steps", "orbit_relax_seed",
    "orbit_elev_min_deg", "orbit_elev_max_deg", "seed",
    "grid_steps", "ray_grid", "aspect_ratio", "view_depth_steps",
    "min_triangle_ratio", "ct", "ci",
    "schema_version", "record_size", "record_count", "payload_crc32",
)

#: format_version 2 (multi-distance-orbit-sampling.md §1.2's "Provenance v2")
#: inserts six radius_* keys right after "seed", before "grid_steps" -- the
#: exact position DatasetProvenance.cpp's VisitFields writes them at.
_SEED_INDEX = PROVENANCE_KEYS_V1.index("seed")
PROVENANCE_KEYS_V2 = (
    PROVENANCE_KEYS_V1[:_SEED_INDEX + 1] +
    ("radius_mode", "radius_absolute", "radius_scales_csv", "radius_min", "radius_max", "radius_seed") +
    PROVENANCE_KEYS_V1[_SEED_INDEX + 1:]
)

#: format_version 3 (provenance-v3-key-set, 2026-10-15) inserts the camera-
#: convention keys right after "radius_seed", before "grid_steps" -- the
#: position DatasetProvenance.cpp's VisitFields writes them at. Pre-v3 files
#: read with the defaults in PROVENANCE_V3_DEFAULTS (what every pre-v3 dataset
#: actually used).
_RADIUS_SEED_INDEX = PROVENANCE_KEYS_V2.index("radius_seed")
PROVENANCE_V3_DEFAULTS = {
    "pose_quat_convention": "direction_yaw_pitch",
    "orbit_path_kind": "scatter",
    "orbit_path_params": "",
    "orbit_roll_deg": 0.0,
    "orbit_target_offset_frac": 0.0,
    "orbit_target_bearing_deg": 0.0,
    "orbit_up_mode": "world_pole_safe",
    "fovy_protocol": "refit_radius",
    "orbit_min_nn_deg_raw": 0.0,       # 0 = not recorded / not applicable (path)
    "orbit_min_nn_deg_relaxed": 0.0,
    "split_families": "axis,view_depth",  # extras live in PATH.nospfam
}
PROVENANCE_KEYS_V3 = (
    PROVENANCE_KEYS_V2[:_RADIUS_SEED_INDEX + 1] +
    tuple(PROVENANCE_V3_DEFAULTS.keys()) +
    PROVENANCE_KEYS_V2[_RADIUS_SEED_INDEX + 1:]
)

PROVENANCE_KEYS_BY_VERSION = { 1: PROVENANCE_KEYS_V1, 2: PROVENANCE_KEYS_V2, 3: PROVENANCE_KEYS_V3 }

#: Backward-compatible alias: existing callers that assumed a single closed
#: key set get the CURRENT (v3) set, matching what nosp_datagen now writes.
PROVENANCE_KEYS = PROVENANCE_KEYS_V3


def pose_quat_convention(prov: dict) -> str:
    """The record-quaternion convention of a loaded provenance dict; pre-v3
    files (no key) are "direction_yaw_pitch", which is what they used."""
    return prov.get("pose_quat_convention", PROVENANCE_V3_DEFAULTS["pose_quat_convention"])


def require_single_pose_convention(provs) -> str:
    """Refuse to combine datasets whose record quaternions mean different
    things (orbit-generator-reconciliation stage 2: "dataset_preprocessor
    refuses to concatenate datasets of different conventions"). Returns the
    shared convention; raises ProvenanceError naming the conventions found."""
    conventions = sorted({pose_quat_convention(p) for p in provs})
    if len(conventions) != 1:
        raise ProvenanceError(
            f"datasets use different pose quaternion conventions {conventions}; "
            f"the features would mean different things -- collect them with one convention")
    return conventions[0]


class ProvenanceError(ValueError):
    """A dataset's provenance sidecar is missing, malformed, or inconsistent."""


def provenance_path(dataset_path: Union[str, Path]) -> Path:
    """Sidecar path for a dataset: '<dataset>.provenance.json'."""
    return Path(str(dataset_path) + ".provenance.json")


def load_provenance(dataset_path: Union[str, Path],
                    header: "DatasetHeader | None" = None) -> dict:
    """
    Read and validate the provenance sidecar of `dataset_path`.

    Raises ProvenanceError when the sidecar is missing, is not the closed
    nosp-dataset-provenance format (version 1 or 2 -- see
    SUPPORTED_PROVENANCE_FORMAT_VERSIONS), describes an unfinished collection,
    or (when `header` is given) disagrees with the dataset header's record
    count or payload CRC32. Version 1 has no radius_* keys; downstream code
    should treat an absent "radius_mode" as "fixed" (prov.get("radius_mode",
    "fixed")), exactly like the C++ reader's DatasetProvenance defaults.
    """
    side = provenance_path(dataset_path)
    if not side.is_file():
        raise ProvenanceError(
            f"provenance sidecar missing: {side} -- the dataset's geometry cannot be "
            f"identified (regenerate it with nosp_datagen)")
    try:
        prov = _json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProvenanceError(f"unreadable provenance sidecar {side}: {exc}") from exc
    if not isinstance(prov, dict):
        raise ProvenanceError(f"provenance sidecar {side} is not a JSON object")

    version = prov.get("format_version")
    if version not in SUPPORTED_PROVENANCE_FORMAT_VERSIONS:
        raise ProvenanceError(f"{side}: unsupported format_version {version!r}")
    expected_keys = PROVENANCE_KEYS_BY_VERSION[version]

    keys = tuple(prov.keys())
    missing = [k for k in expected_keys if k not in prov]
    unknown = [k for k in keys if k not in expected_keys]
    if missing:
        raise ProvenanceError(f"provenance sidecar {side} is missing key(s): {missing}")
    if unknown:
        raise ProvenanceError(f"provenance sidecar {side} has unknown key(s): {unknown}")
    if prov["format"] != PROVENANCE_FORMAT:
        raise ProvenanceError(f"{side}: not a {PROVENANCE_FORMAT} file (format={prov['format']!r})")
    if prov["complete"] is not True:
        raise ProvenanceError(f"{side}: collection did not finish (complete=false)")

    crc_text = prov["payload_crc32"]
    try:
        crc = int(crc_text, 16)
    except (TypeError, ValueError) as exc:
        raise ProvenanceError(f"{side}: bad payload_crc32 {crc_text!r}") from exc
    prov["payload_crc32_int"] = crc

    if header is not None:
        if prov["record_count"] != header.record_count:
            raise ProvenanceError(
                f"{side}: record_count {prov['record_count']} != dataset header "
                f"{header.record_count}")
        if crc != header.payload_crc32:
            raise ProvenanceError(
                f"{side}: payload_crc32 {crc:#010x} != dataset header "
                f"{header.payload_crc32:#010x} (sidecar belongs to a different file)")
    return prov


def load_nosp_dataset_with_provenance(filepath: Union[str, Path]):
    """load_nosp_dataset + load_provenance cross-checked: (header, records, provenance)."""
    header, records = load_nosp_dataset(filepath)
    prov = load_provenance(filepath, header)
    return header, records, prov


def require_canonical_bunny(prov: dict) -> None:
    """Raise ProvenanceError unless `prov` describes a collection on the canonical bunny."""
    if prov.get("scene_source") != "file":
        raise ProvenanceError(
            f"dataset was collected on an {prov.get('scene_source')!r} scene, not a mesh file")
    if prov.get("mesh_sha256") != BUNNY_SHA256:
        raise ProvenanceError(
            f"dataset mesh sha256 {prov.get('mesh_sha256')!r} is not the canonical bunny "
            f"({BUNNY_SHA256})")
    if prov.get("triangle_count") != BUNNY_TRIANGLE_COUNT:
        raise ProvenanceError(
            f"dataset scored {prov.get('triangle_count')} triangles, the bunny has "
            f"{BUNNY_TRIANGLE_COUNT}")
