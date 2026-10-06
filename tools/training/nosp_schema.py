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
