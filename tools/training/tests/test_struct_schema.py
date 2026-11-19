import struct
import zlib
from pathlib import Path

import numpy as np
import pytest

from tools.training.nosp_struct_schema import (
    CURRENT_VERSION,
    ENTRANT_COUNT,
    ENTRANT_NAMES,
    GRID_VARIANT_COUNT,
    HEADER_SIZE,
    MAGIC,
    PAYLOAD_CRC_OFFSET,
    VIEW_DTYPE,
    read_nospstruct,
    summarize,
    write_nospstruct,
)


def make_entrants():
    return [
        {
            "id": i,
            "status": 0,
            "name": ENTRANT_NAMES[i],
            "config": "bucket=8 depth=12 bins=16",
            "reason": "",
        }
        for i in range(ENTRANT_COUNT)
    ]


def make_header():
    return {
        "rays_per_view": 4096,
        "triangle_count": 12,
        "traversal_cost": 1.0,
        "intersection_cost": 1.2,
        "mesh_fingerprint": 0xABCD,
    }


GRID = [0.5, 0.75, 1.0, 1.5, 2.0, 1.25]


def make_views(n):
    views = np.zeros(n, dtype=VIEW_DTYPE)
    views["viewIndex"] = np.arange(n, dtype=np.uint32)
    views["costs"]["composite"] = 10.0
    views["costs"]["nodeTests"] = 3
    views["costs"]["triTests"] = 2
    views["winner"] = 1
    views["marginPct"] = 2.5
    views["tieMask"] = 0b10
    views["gridVariants"]["composite"] = 4.0
    views["gridVariants"]["status"] = 0
    return views


def write_fixture(tmp_path: Path, n_views: int = 3) -> Path:
    path = tmp_path / "fixture.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, make_views(n_views))
    return path


def recrc(path: Path) -> None:
    """Recompute the payload CRC so a structural defect is what gets rejected."""
    data = bytearray(path.read_bytes())
    crc = zlib.crc32(bytes(data[HEADER_SIZE:])) & 0xFFFFFFFF
    struct.pack_into("<I", data, PAYLOAD_CRC_OFFSET, crc)
    path.write_bytes(bytes(data))


def test_round_trip(tmp_path: Path):
    views = make_views(3)
    path = tmp_path / "rt.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, views)
    ds = read_nospstruct(path)

    hdr = ds["header"]
    assert hdr["magic"] == MAGIC
    assert hdr["version"] == CURRENT_VERSION
    assert hdr["entrant_count"] == ENTRANT_COUNT
    assert hdr["grid_variant_count"] == GRID_VARIANT_COUNT
    assert hdr["view_count"] == 3
    assert hdr["rays_per_view"] == 4096
    assert hdr["triangle_count"] == 12
    assert hdr["traversal_cost"] == pytest.approx(1.0)
    assert hdr["intersection_cost"] == pytest.approx(1.2, rel=1e-6)
    assert hdr["mesh_fingerprint"] == 0xABCD

    assert [e["id"] for e in ds["entrants"]] == list(range(ENTRANT_COUNT))
    assert ds["entrants"][3]["name"] == "flatbvh-sah"
    assert ds["entrants"][3]["config"] == "bucket=8 depth=12 bins=16"

    assert ds["grid_cell_sizes"].dtype == np.float32
    assert ds["grid_cell_sizes"].tolist() == pytest.approx(GRID)

    assert ds["views"].dtype == VIEW_DTYPE
    assert ds["views"].tobytes() == views.tobytes()


def test_mixed_status_and_reasons_round_trip(tmp_path: Path):
    entrants = make_entrants()
    entrants[4]["status"] = 1
    entrants[4]["reason"] = "attcs/OrthoTree parks stucked boxes on INTERNAL nodes"
    entrants[10]["status"] = 2
    entrants[10]["reason"] = "2-D; NotApplicable for 3-D workloads"
    views = make_views(2)
    views["costs"]["status"][:, 4] = 1
    views["costs"]["status"][:, 10] = 2
    path = tmp_path / "mixed.nospstruct"
    write_nospstruct(path, make_header(), entrants, GRID, views)

    ds = read_nospstruct(path)
    assert ds["entrants"][4]["status"] == 1
    assert ds["entrants"][4]["reason"].startswith("attcs/OrthoTree")
    assert ds["entrants"][10]["status"] == 2
    assert ds["views"]["costs"]["status"][0, 10] == 2


def test_rejects_unknown_entrant(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = bytearray(path.read_bytes())
    data[HEADER_SIZE] = ENTRANT_COUNT  # row 0 id 0 -> 11
    path.write_bytes(bytes(data))
    recrc(path)
    with pytest.raises(ValueError, match="unknown entrant"):
        read_nospstruct(path)


def test_rejects_out_of_order_entrant(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = bytearray(path.read_bytes())
    data[HEADER_SIZE] = 1  # row 0 claims id 1
    path.write_bytes(bytes(data))
    recrc(path)
    with pytest.raises(ValueError, match="ids must ascend"):
        read_nospstruct(path)


def test_rejects_crc_mismatch(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01  # flip one byte in the last view record
    path.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="crc"):
        read_nospstruct(path)


def test_rejects_bad_magic(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = bytearray(path.read_bytes())
    data[0:8] = b"WRONGMAG"
    path.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="invalid magic"):
        read_nospstruct(path)


def test_rejects_truncated(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = path.read_bytes()
    path.write_bytes(data[:-1])
    with pytest.raises(ValueError):
        read_nospstruct(path)

    path.write_bytes(data[:10])
    with pytest.raises(ValueError, match="truncated header"):
        read_nospstruct(path)


def test_rejects_trailing_bytes(tmp_path: Path):
    path = write_fixture(tmp_path)
    path.write_bytes(path.read_bytes() + b"\x00")
    recrc(path)  # CRC is valid, so only the trailing-bytes rule can reject it
    with pytest.raises(ValueError, match="trailing"):
        read_nospstruct(path)


def test_rejects_bad_version(tmp_path: Path):
    path = write_fixture(tmp_path)
    data = bytearray(path.read_bytes())
    struct.pack_into("<I", data, 8, 2)
    path.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="unsupported version"):
        read_nospstruct(path)


def test_summarize_four_views_known_winners(tmp_path: Path):
    # Four views, 11 entrants, all Ok. Only entrants 1, 3 and 5 are cheap; the
    # rest sit at 100. Winners by construction: 1, 3, 5, 1.
    #   entrant 1 composites: 10, 14, 12, 10  -> mean 11.5
    #   entrant 3 composites: 12, 10, 12, 14  -> mean 12.0
    #   entrant 5 composites: 20, 20,  8, 12  -> mean 15.0
    views = np.zeros(4, dtype=VIEW_DTYPE)
    views["viewIndex"] = np.arange(4, dtype=np.uint32)
    views["costs"]["composite"] = 100.0
    views["costs"]["status"] = 0
    views["costs"]["composite"][:, 1] = [10.0, 14.0, 12.0, 10.0]
    views["costs"]["composite"][:, 3] = [12.0, 10.0, 12.0, 14.0]
    views["costs"]["composite"][:, 5] = [20.0, 20.0, 8.0, 12.0]
    views["winner"] = [1, 3, 5, 1]
    views["marginPct"] = 1.0
    views["gridVariants"]["status"] = 0
    # Grid variant 5 is the cube-root rule and is the cheapest; it must not win the sweep.
    views["gridVariants"]["composite"] = [5.0, 6.0, 3.0, 4.0, 9.0, 1.0]

    path = tmp_path / "four.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, views)
    summary = summarize(read_nospstruct(path))

    assert summary["view_count"] == 4
    assert summary["winner_histogram"] == [0, 2, 0, 1, 0, 1, 0, 0, 0, 0, 0]
    assert summary["global_best"] == 1
    assert summary["global_best_name"] == "bvh-index"
    assert summary["view_dependence_index"] == pytest.approx(0.5)
    # mean best 11.5, mean winner composite (10 + 10 + 8 + 10) / 4 = 9.5
    assert summary["oracle_gain_pct"] == pytest.approx(100.0 * (11.5 - 9.5) / 11.5)
    assert summary["grid_sweep_best"] == 2

    per = summary["per_entrant"]
    assert per[1]["mean_composite"] == pytest.approx(11.5)
    assert per[1]["median_composite"] == pytest.approx(11.0)
    assert per[1]["ok_views"] == 4


def test_global_best_requires_ok_on_every_view(tmp_path: Path):
    views = np.zeros(4, dtype=VIEW_DTYPE)
    views["viewIndex"] = np.arange(4, dtype=np.uint32)
    views["costs"]["composite"] = 100.0
    views["costs"]["status"] = 0
    views["costs"]["composite"][:, 1] = [10.0, 14.0, 12.0, 10.0]
    views["costs"]["composite"][:, 3] = [12.0, 10.0, 12.0, 14.0]
    views["costs"]["composite"][:, 5] = [20.0, 20.0, 8.0, 12.0]
    views["winner"] = [1, 3, 5, 1]
    # Entrant 1 is Uncounted on view 3: its 0.0 is meaningless and must not win.
    views["costs"]["status"][3, 1] = 1
    views["costs"]["composite"][3, 1] = 0.0

    path = tmp_path / "ok_every.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, views)
    summary = summarize(read_nospstruct(path))
    assert summary["global_best"] == 3
    assert summary["per_entrant"][1]["ok_views"] == 3


def test_summarize_grid_sweep_none_when_no_ok_rows(tmp_path: Path):
    views = make_views(2)
    views["gridVariants"]["status"] = 1
    path = tmp_path / "no_grid.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, views)
    summary = summarize(read_nospstruct(path))
    assert summary["grid_sweep_best"] is None
    # All entrants tie at 10.0, so global best is id 0; every winner is 1.
    assert summary["global_best"] == 0
    assert summary["view_dependence_index"] == pytest.approx(1.0)


def test_global_best_never_nosp_oracle(tmp_path: Path):
    # nosp-oracle (id 9) is the cheapest on every view, but it is a reference
    # the selector never makes a winner, so it must not be the global best.
    views = make_views(3)
    views["costs"]["composite"][:, 9] = 1.0
    views["costs"]["composite"][:, 2] = 5.0
    views["winner"] = 2
    path = tmp_path / "oracle.nospstruct"
    write_nospstruct(path, make_header(), make_entrants(), GRID, views)
    summary = summarize(read_nospstruct(path))
    assert summary["global_best"] == 2
    assert summary["view_dependence_index"] == pytest.approx(0.0)
