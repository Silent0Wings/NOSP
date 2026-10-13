"""
NOSP Split-Family Dataset Schema Contract & Binary Parser (tools/training/nosp_family_schema.py)

Shared binary sidecar format (.nospfam) between C++ writers and PyTorch ML pipelines.
Header: 32 bytes (NOSPFAM\\0, version, familyCount, viewCount, payloadCrc32, reserved[12]).
Descriptor: 48 bytes (familyId, name[32], candidateCount, paramLayout, reserved[6]).
Summary: 36 bytes (bestParams[4], bestIndex, bestCost, headroomPct, degenerateCount, valid, reserved[3]).
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple, Union

import numpy as np

MAGIC = b"NOSPFAM\x00"
CURRENT_VERSION = 1
HEADER_SIZE = 32
DESCRIPTOR_SIZE = 48
SUMMARY_SIZE = 36

KNOWN_FAMILY_IDS = {
    0: "axis",
    1: "view_depth",
    2: "camera_frame",
    3: "free_oriented",
    4: "pca",
}

HEADER_FORMAT = "<8sHHII12s"
assert struct.calcsize(HEADER_FORMAT) == HEADER_SIZE, f"Header size {struct.calcsize(HEADER_FORMAT)} != {HEADER_SIZE}"

DESCRIPTOR_FORMAT = "<H32sII6s"
assert struct.calcsize(DESCRIPTOR_FORMAT) == DESCRIPTOR_SIZE, f"Descriptor size {struct.calcsize(DESCRIPTOR_FORMAT)} != {DESCRIPTOR_SIZE}"

SUMMARY_FORMAT = "<4fIffIB3s"
assert struct.calcsize(SUMMARY_FORMAT) == SUMMARY_SIZE, f"Summary size {struct.calcsize(SUMMARY_FORMAT)} != {SUMMARY_SIZE}"


class FamilyHeader(NamedTuple):
    magic: bytes
    version: int
    family_count: int
    view_count: int
    payload_crc32: int


class FamilyDescriptor(NamedTuple):
    family_id: int
    name: str
    candidate_count: int
    param_layout: int


class FamilySummary(NamedTuple):
    best_params: Tuple[float, float, float, float]
    best_index: int
    best_cost: float
    headroom_pct: float
    degenerate_count: int
    valid: bool


class FamilyEntry(NamedTuple):
    family_id: int
    costs: np.ndarray
    summary: FamilySummary


class ViewFamily(NamedTuple):
    view_id: int
    entries: List[FamilyEntry]


def load_nosp_family_dataset(
    filepath: Union[str, Path]
) -> Tuple[FamilyHeader, List[FamilyDescriptor], List[ViewFamily]]:
    """
    Load and strictly validate a .nospfam binary sidecar file.
    Raises ValueError, IOError, or FileNotFoundError if invalid.
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Family dataset file not found: {path}")

    with open(path, "rb") as f:
        header_bytes = f.read(HEADER_SIZE)
        if len(header_bytes) < HEADER_SIZE:
            raise ValueError(f"Truncated header ({len(header_bytes)} bytes < {HEADER_SIZE})")

        magic, version, family_count, view_count, payload_crc32, _ = struct.unpack(
            HEADER_FORMAT, header_bytes
        )

        if magic != MAGIC:
            raise ValueError(f"Invalid magic: {magic!r} != {MAGIC!r}")
        if version != CURRENT_VERSION:
            raise ValueError(f"Unsupported version {version} (expected {CURRENT_VERSION})")

        payload = f.read()

    # CRC32 validation
    computed_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if computed_crc != payload_crc32:
        raise ValueError(
            f"CRC32 mismatch in {path.name}: header=0x{payload_crc32:08X}, computed=0x{computed_crc:08X}"
        )

    offset = 0
    descriptors: List[FamilyDescriptor] = []
    for _ in range(family_count):
        if offset + DESCRIPTOR_SIZE > len(payload):
            raise ValueError("Truncated family descriptor table")
        fam_id, raw_name, cand_count, param_layout, _ = struct.unpack_from(
            DESCRIPTOR_FORMAT, payload, offset
        )
        offset += DESCRIPTOR_SIZE
        name = raw_name.split(b"\x00", 1)[0].decode("utf-8", errors="replace")

        if fam_id not in KNOWN_FAMILY_IDS:
            raise ValueError(f"Unknown family id {fam_id} in {path.name} (known: {list(KNOWN_FAMILY_IDS.keys())})")

        descriptors.append(FamilyDescriptor(fam_id, name, cand_count, param_layout))

    # Calculate exact expected bytes per view
    bytes_per_view = 4  # uint32 viewId
    for desc in descriptors:
        bytes_per_view += desc.candidate_count * 4 + SUMMARY_SIZE

    expected_payload_size = family_count * DESCRIPTOR_SIZE + view_count * bytes_per_view
    if len(payload) != expected_payload_size:
        raise ValueError(
            f"Payload size mismatch: expected {expected_payload_size} bytes for {view_count} views, got {len(payload)}"
        )

    header = FamilyHeader(magic, version, family_count, view_count, payload_crc32)
    views: List[ViewFamily] = []

    for _ in range(view_count):
        (view_id,) = struct.unpack_from("<I", payload, offset)
        offset += 4

        entries: List[FamilyEntry] = []
        for desc in descriptors:
            cost_bytes = desc.candidate_count * 4
            costs = np.frombuffer(
                payload, dtype="<f4", count=desc.candidate_count, offset=offset
            ).copy()
            offset += cost_bytes

            p0, p1, p2, p3, b_idx, b_cost, headroom, degen, valid_byte, _ = struct.unpack_from(
                SUMMARY_FORMAT, payload, offset
            )
            offset += SUMMARY_SIZE

            summary = FamilySummary(
                best_params=(p0, p1, p2, p3),
                best_index=b_idx,
                best_cost=b_cost,
                headroom_pct=headroom,
                degenerate_count=degen,
                valid=bool(valid_byte),
            )
            entries.append(FamilyEntry(desc.family_id, costs, summary))

        views.append(ViewFamily(view_id, entries))

    return header, descriptors, views
