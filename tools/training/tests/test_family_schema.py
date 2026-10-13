import struct
import zlib
from pathlib import Path
import pytest
import numpy as np

from tools.training.nosp_family_schema import (
    MAGIC,
    CURRENT_VERSION,
    HEADER_SIZE,
    DESCRIPTOR_SIZE,
    SUMMARY_SIZE,
    HEADER_FORMAT,
    DESCRIPTOR_FORMAT,
    SUMMARY_FORMAT,
    load_nosp_family_dataset,
)


def create_mock_sidecar(
    tmp_path: Path,
    family_id: int = 0,
    candidate_count: int = 153,
    view_count: int = 2,
    corrupt_crc: bool = False,
    bad_magic: bool = False,
    payload_size_offset: int = 0,
) -> Path:
    desc_bytes = struct.pack(
        DESCRIPTOR_FORMAT,
        family_id,
        b"axis\x00" + b"\x00" * 27,
        candidate_count,
        0,
        b"\x00" * 6,
    )

    payload = bytearray(desc_bytes)

    for v in range(view_count):
        payload.extend(struct.pack("<I", v))
        costs = np.full(candidate_count, 42.0 + v, dtype="<f4").tobytes()
        payload.extend(costs)
        summary = struct.pack(
            SUMMARY_FORMAT,
            0.0, 0.5, 0.0, 0.0, # bestParams
            10,                 # bestIndex
            42.0 + v,           # bestCost
            15.5,               # headroomPct
            0,                  # degenerateCount
            1,                  # valid
            b"\x00" * 3,        # reserved
        )
        payload.extend(summary)

    if payload_size_offset != 0:
        if payload_size_offset > 0:
            payload.extend(b"\x00" * payload_size_offset)
        else:
            payload = payload[:payload_size_offset]

    crc = zlib.crc32(payload) & 0xFFFFFFFF
    if corrupt_crc:
        crc ^= 0x12345678

    magic = b"WRONGMAG" if bad_magic else MAGIC
    header = struct.pack(
        HEADER_FORMAT,
        magic,
        CURRENT_VERSION,
        1,  # familyCount
        view_count,
        crc,
        b"\x00" * 12,
    )

    out_file = tmp_path / "test.nospfam"
    out_file.write_bytes(header + payload)
    return out_file


def test_valid_roundtrip(tmp_path: Path):
    path = create_mock_sidecar(tmp_path, family_id=0, candidate_count=153, view_count=2)
    hdr, descs, views = load_nosp_family_dataset(path)

    assert hdr.version == 1
    assert hdr.family_count == 1
    assert hdr.view_count == 2
    assert len(descs) == 1
    assert descs[0].family_id == 0
    assert descs[0].name == "axis"
    assert descs[0].candidate_count == 153

    assert len(views) == 2
    assert views[0].view_id == 0
    assert len(views[0].entries[0].costs) == 153
    assert views[0].entries[0].costs[0] == pytest.approx(42.0)
    assert views[0].entries[0].summary.best_index == 10
    assert views[0].entries[0].summary.valid is True


def test_rejects_unknown_family_id(tmp_path: Path):
    path = create_mock_sidecar(tmp_path, family_id=99, candidate_count=10, view_count=1)
    with pytest.raises(ValueError, match="Unknown family id 99"):
        load_nosp_family_dataset(path)


def test_rejects_count_mismatch(tmp_path: Path):
    path = create_mock_sidecar(tmp_path, family_id=0, candidate_count=153, view_count=2, payload_size_offset=-4)
    with pytest.raises(ValueError, match="CRC32 mismatch|Payload size mismatch"):
        load_nosp_family_dataset(path)


def test_rejects_corrupted_crc(tmp_path: Path):
    path = create_mock_sidecar(tmp_path, corrupt_crc=True)
    with pytest.raises(ValueError, match="CRC32 mismatch"):
        load_nosp_family_dataset(path)


def test_rejects_bad_magic(tmp_path: Path):
    path = create_mock_sidecar(tmp_path, bad_magic=True)
    with pytest.raises(ValueError, match="Invalid magic"):
        load_nosp_family_dataset(path)
