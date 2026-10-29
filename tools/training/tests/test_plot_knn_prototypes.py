"""Tests for tools/training/plot_knn_prototypes.py on a tiny synthetic prototypes CSV
(the `nosp_knn_prototype condense --prototypes-csv` layout). Skipped without matplotlib."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("matplotlib")

_TRAINING = Path(__file__).resolve().parents[1]
if str(_TRAINING) not in sys.path:
    sys.path.insert(0, str(_TRAINING))

import plot_knn_prototypes as pkp  # noqa: E402

HEADER = "proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable\n"


def _unit(lon_deg, lat_deg):
    lon, lat = np.radians(lon_deg), np.radians(lat_deg)
    return np.cos(lat) * np.cos(lon), np.sin(lat), np.cos(lat) * np.sin(lon)


def _write(path, rows):
    lines = [HEADER]
    for i, (lon, lat, log_r, b, unr) in enumerate(rows):
        ux, uy, uz = _unit(lon, lat)
        axis, off = b // 51, b % 51
        lines.append(f"{i},{100 + i},{b},{axis},{off},{ux:.9g},{uy:.9g},{uz:.9g},{log_r:.9g},{int(unr)}\n")
    path.write_text("".join(lines))


# two shells (log_r -0.9 and 0.4), three prototypes on the first, two on the second
ROWS = [
    (0.0, 0.0, -0.9, 10, 0),
    (120.0, 20.0, -0.9, 60, 1),
    (-120.0, -20.0, -0.9, 120, 0),
    (0.0, 0.0, 0.4, 10, 0),
    (170.0, 0.0, 0.4, 60, 0),
]


def test_read_and_shells(tmp_path):
    csv = tmp_path / "p.csv"
    _write(csv, ROWS)
    p = pkp.read_prototypes_csv(csv)
    assert len(p.proto) == 5 and p.key.shape == (5, 4)
    assert list(p.bin) == [10, 60, 120, 10, 60]
    assert list(p.unremovable) == [False, True, False, False, False]
    assert np.allclose(np.linalg.norm(p.key[:, :3], axis=1), 1.0, atol=1e-6)
    shells = pkp.group_shells(p.key[:, 3], 0.05)
    assert [sorted(s.tolist()) for s in shells] == [[0, 1, 2], [3, 4]]
    assert len(pkp.group_shells(p.key[:, 3], 5.0)) == 1


def test_owner_map_is_nearest_prototype(tmp_path):
    csv = tmp_path / "p.csv"
    _write(csv, ROWS)
    p = pkp.read_prototypes_csv(csv)
    w, h = 72, 36
    owner = pkp.voronoi_owner_map(p, -0.9, w, h)
    assert owner.shape == (h, w)
    # brute-force check on a few pixels
    dirs, _, _ = pkp.grid_directions(w, h)
    for pix in (0, 77, 500, 1500, 2500):
        q = np.append(dirs[pix], -0.9)
        assert owner.ravel()[pix] == int(np.argmin(((p.key - q) ** 2).sum(axis=1)))
    # at the shell value the first shell's prototypes own the sky around them
    lon0 = int((0.0 + 180.0) / 360.0 * w)
    lat0 = int((90.0 - 0.0) / 180.0 * h)
    assert owner[lat0, lon0] == 0
    assert set(np.unique(owner)) <= {0, 1, 2, 3, 4}
    edges = pkp.boundary_mask(owner)
    assert edges.any() and not edges.all()


def test_render_pngs(tmp_path):
    csv = tmp_path / "p.csv"
    _write(csv, ROWS)
    out = tmp_path / "plots"
    results = pkp.run(csv, out, width=90, height=45, shell_tol=0.05, prefix="t")
    assert len(results) == 2
    assert results[0]["members"] == 3 and results[0]["unremovable"] == 1
    assert results[1]["members"] == 2 and results[1]["unremovable"] == 0
    for r in results:
        f = Path(r["path"])
        assert f.is_file() and f.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert sorted(f.name for f in out.glob("*.png")) == ["t_shell0_logr-0.900.png", "t_shell1_logr+0.400.png"]


def test_cli_exit_codes(tmp_path):
    csv = tmp_path / "p.csv"
    _write(csv, ROWS)
    assert pkp.main(["--prototypes-csv", str(csv), "--out-dir", str(tmp_path / "o"), "--width", "40",
                     "--height", "20"]) == 0
    assert len(list((tmp_path / "o").glob("*.png"))) == 2
    assert pkp.main(["--prototypes-csv", str(tmp_path / "missing.csv"), "--out-dir", str(tmp_path / "o2")]) == 2
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b,c\n1,2,3\n")
    assert pkp.main(["--prototypes-csv", str(bad), "--out-dir", str(tmp_path / "o3")]) == 2
    short = tmp_path / "short.csv"
    short.write_text(HEADER + "0,1,2\n")
    assert pkp.main(["--prototypes-csv", str(short), "--out-dir", str(tmp_path / "o4")]) == 2
    nan = tmp_path / "nan.csv"
    nan.write_text(HEADER + "0,1,2,0,2,nan,0,0,0,0\n")
    assert pkp.main(["--prototypes-csv", str(nan), "--out-dir", str(tmp_path / "o5")]) == 2
    empty = tmp_path / "empty.csv"
    empty.write_text(HEADER)
    assert pkp.main(["--prototypes-csv", str(empty), "--out-dir", str(tmp_path / "o6")]) == 2
    assert pkp.main(["--out-dir", str(tmp_path / "o7")]) == 3
    assert pkp.main(["--prototypes-csv", str(csv), "--out-dir", str(tmp_path / "o8"), "--width", "2"]) == 3
