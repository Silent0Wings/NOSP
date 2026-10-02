"""
Unit tests for Python NOSP Dataset Schema (tools/training/tests/test_schema.py)
"""

import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure tools/training is on import path
REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from nosp_schema import (
    MAGIC,
    CURRENT_VERSION,
    HEADER_SIZE,
    RECORD_SIZE,
    CANDIDATE_COUNT,
    CAMERA_POSE_DTYPE,
    DATASET_RECORD_DTYPE,
    load_nosp_dataset,
    write_nosp_dataset,
)


def test_schema_sizes():
    assert HEADER_SIZE == 64
    assert RECORD_SIZE == 672
    assert CANDIDATE_COUNT == 153
    assert CAMERA_POSE_DTYPE.itemsize == 36
    assert DATASET_RECORD_DTYPE.itemsize == 672


def test_write_and_load_roundtrip(tmp_path):
    filepath = tmp_path / "test_dataset.bin"

    count = 10
    records = np.zeros(count, dtype=DATASET_RECORD_DTYPE)

    for i in range(count):
        records[i]["pose"]["posX"] = 1.0 + float(i)
        records[i]["pose"]["posY"] = 2.0
        records[i]["pose"]["posZ"] = 3.0
        records[i]["pose"]["rotW"] = 1.0
        records[i]["pose"]["rotX"] = 0.0
        records[i]["pose"]["rotY"] = 0.0
        records[i]["pose"]["rotZ"] = 0.0
        records[i]["pose"]["fov"] = 45.0
        records[i]["pose"]["viewpointId"] = i

        records[i]["bestAxis"] = i % 3
        records[i]["bestT"] = 0.02 * i
        records[i]["bestCost"] = 150.0 + i
        records[i]["sahCost"] = 200.0
        records[i]["headroomPct"] = 25.0
        records[i]["nearTie"] = 1 if i % 2 == 0 else 0
        records[i]["costVector"][:] = np.linspace(100.0, 500.0, CANDIDATE_COUNT, dtype=np.float32)

    write_nosp_dataset(filepath, records, ct=1.0, ci=1.2)

    header, loaded_records = load_nosp_dataset(filepath)

    assert header.magic == MAGIC
    assert header.version == CURRENT_VERSION
    assert header.record_count == count
    assert header.candidate_count == CANDIDATE_COUNT
    assert header.axes_count == 3
    assert header.ct == pytest.approx(1.0)
    assert header.ci == pytest.approx(1.2)
    assert len(loaded_records) == count

    for i in range(count):
        assert loaded_records[i]["pose"]["viewpointId"] == i
        assert loaded_records[i]["pose"]["posX"] == pytest.approx(1.0 + float(i))
        assert loaded_records[i]["bestAxis"] == (i % 3)
        assert loaded_records[i]["bestCost"] == pytest.approx(150.0 + i)
        assert loaded_records[i]["nearTie"] == (1 if i % 2 == 0 else 0)
        assert np.allclose(loaded_records[i]["costVector"], records[i]["costVector"])


def test_corrupted_crc_rejected(tmp_path):
    filepath = tmp_path / "corrupted.bin"
    records = np.zeros(2, dtype=DATASET_RECORD_DTYPE)
    records[0]["bestCost"] = 42.0
    write_nosp_dataset(filepath, records)

    # Flip a byte inside the payload
    data = bytearray(filepath.read_bytes())
    data[HEADER_SIZE + 5] ^= 0xFF
    filepath.write_bytes(data)

    with pytest.raises(ValueError, match="CRC32 checksum mismatch"):
        load_nosp_dataset(filepath)


def test_bad_magic_rejected(tmp_path):
    filepath = tmp_path / "bad_magic.bin"
    records = np.zeros(1, dtype=DATASET_RECORD_DTYPE)
    write_nosp_dataset(filepath, records)

    data = bytearray(filepath.read_bytes())
    data[:8] = b"BADMAGIC"
    filepath.write_bytes(data)

    with pytest.raises(ValueError, match="Invalid magic identifier"):
        load_nosp_dataset(filepath)


def test_version_mismatch_rejected(tmp_path):
    filepath = tmp_path / "bad_version.bin"
    records = np.zeros(1, dtype=DATASET_RECORD_DTYPE)
    write_nosp_dataset(filepath, records)

    data = bytearray(filepath.read_bytes())
    data[8] = 99
    data[9] = 0
    filepath.write_bytes(data)

    with pytest.raises(ValueError, match="Unsupported schema version"):
        load_nosp_dataset(filepath)


def test_truncated_file_rejected(tmp_path):
    filepath = tmp_path / "truncated.bin"
    records = np.zeros(5, dtype=DATASET_RECORD_DTYPE)
    write_nosp_dataset(filepath, records)

    data = filepath.read_bytes()
    # Truncate by 10 bytes
    filepath.write_bytes(data[:-10])

    with pytest.raises(ValueError, match="File corruption"):
        load_nosp_dataset(filepath)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
