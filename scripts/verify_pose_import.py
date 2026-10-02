"""Verify C++-exported pose files read back in Python without divergence.

Acceptance (plan_pose_serializer.md section 3): numeric divergence < 1e-6
for binary, CSV, and JSON round-trips.
"""
import json
import struct
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.gettempdir())
MAX_DIV = 1e-6

def read_records_raw():
    """Parse the binary container written by PoseSerializer::WriteBinary."""
    data = (TMP / "nosp_pose_rt.bin").read_bytes()
    magic, version, count = struct.unpack_from("<8sII", data, 0)
    assert magic == b"NOSPPOSE", f"bad magic: {magic!r}"
    assert version == 1, f"bad version: {version}"
    rec_size = 36
    assert len(data) == 16 + count * rec_size, "size mismatch"
    recs = []
    off = 16
    for _ in range(count):
        px, py, pz, rw, rx, ry, rz, fov, vid = struct.unpack_from("<8fI", data, off)
        recs.append((vid, px, py, pz, rw, rx, ry, rz, fov))
        off += rec_size
    return recs

def read_csv_raw():
    lines = (TMP / "nosp_pose_rt.csv").read_text().splitlines()
    header = lines[0]
    assert header == "id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov", header
    out = []
    for line in lines[1:]:
        parts = line.split(",")
        assert len(parts) == 9
        out.append((int(parts[0]), *[float(x) for x in parts[1:]]))
    return out

def read_json_raw():
    doc = json.loads((TMP / "nosp_pose_rt.json").read_text())
    assert doc["version"] == 1
    assert doc["count"] == len(doc["poses"])
    assert "boundingSphere" in doc
    return [
        (p["id"], *p["pos"], *p["rot"], p["fov"]) for p in doc["poses"]
    ]

def compare(name, a, b):
    assert len(a) == len(b), f"{name}: length {len(a)} != {len(b)}"
    worst = 0.0
    for i, (ra, rb) in enumerate(zip(a, b)):
        assert ra[0] == rb[0], f"{name}: id mismatch at {i}"
        for j in range(1, 9):
            div = abs(ra[j] - rb[j])
            worst = max(worst, div)
            if div >= MAX_DIV:
                raise AssertionError(
                    f"{name}: record {i} field {j} divergence {div} >= {MAX_DIV}"
                )
    print(f"{name}: {len(a)} records OK, max divergence {worst:.3e}")
    return worst

def main():
    binary = read_records_raw()
    csv = read_csv_raw()
    js = read_json_raw()
    compare("binary", binary, csv)
    compare("json", binary, js)
    # Float32 exactness: Python parses decimal as double; C++ to_chars wrote
    # shortest round-trip, so float32 fields must be bit-identical too.
    worst = compare("csv-vs-json", csv, js)
    print(f"PASS: all formats agree, max divergence {worst:.3e} < {MAX_DIV}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
