"""Format tests for the native inputs of idea 188 (pure numpy, no binaries)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import native_infer as NI  # noqa: E402


def test_queries_file_layout(tmp_path):
    feat = np.arange(8, dtype=np.float32).reshape(2, 4)
    path = tmp_path / "q.bin"
    NI.write_queries(path, feat, [0, 3], [5, 23], np.ones((2, 3)), [0.1, 0.2])
    raw = np.fromfile(path, dtype=np.uint8)
    head = np.frombuffer(raw[:8].tobytes(), dtype="<u4")
    assert head.tolist() == [2, 4]
    body = raw[8:8 + 2 * 4 * 4].view("<f4")
    assert body.tolist() == feat.ravel().tolist()
    assert raw.size == 8 + 32 + 8 + 8 + 24 + 8


def test_queries_refuse_other_widths():
    with pytest.raises(ValueError):
        NI.write_queries(Path("unused"), np.zeros((1, 5), np.float32), [0], [0], np.zeros((1, 3)), [0.0])


def test_mlp_file_header_and_plane_ids(tmp_path):
    layers = [(np.zeros((64, 4), np.float32), np.zeros(64, np.float32)),
              (np.zeros((3, 64), np.float32), np.zeros(3, np.float32))]
    path = tmp_path / "m.bin"
    NI.write_mlp(path, layers, [2, 5, 9])
    raw = np.fromfile(path, dtype=np.uint8)
    assert np.frombuffer(raw[:4].tobytes(), "<u4")[0] == 2
    assert np.frombuffer(raw[4:16].tobytes(), "<u4").tolist() == [4, 64, 3]
    assert np.frombuffer(raw[16:28].tobytes(), "<i4").tolist() == [2, 5, 9]
    with pytest.raises(ValueError):
        NI.write_mlp(path, layers, [1, 2])


def test_table_layout_is_direction_major(tmp_path):
    pick_by_view = np.arange(240 * 6)  # view = shell * 240 + dir
    grid = NI.table_from_view_picks(pick_by_view, 240, 6)
    assert grid.shape == (240, 6)
    assert grid[7, 2] == 2 * 240 + 7
    path = tmp_path / "t.bin"
    NI.write_table(path, grid)
    raw = np.fromfile(path, dtype=np.uint8)
    assert np.frombuffer(raw[:8].tobytes(), "<u4").tolist() == [240, 6]
    assert np.frombuffer(raw[8:], "<i4")[7 * 6 + 2] == 2 * 240 + 7


def test_picks_csv_and_agreement(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text("arm,query,pick\nknn,1,4\nknn,0,7\nmlp,0,7\nmlp,1,4\n", encoding="utf-8")
    picks = NI.read_picks_csv(path)
    assert picks["knn"].tolist() == [7, 4]
    assert NI.agreement(picks["knn"], [7, 4]) == pytest.approx(1.0)
    assert NI.agreement(picks["knn"], [7, 5]) == pytest.approx(0.5)


def test_latency_csv_reader(tmp_path):
    path = tmp_path / "l.csv"
    path.write_text("arm,queries,samples,p50_us,p95_us,mean_us\nmlp,216,648,1.5,2.5,1.7\n", encoding="utf-8")
    lat = NI.read_latency_csv(path)
    assert lat["mlp"]["p50_us"] == pytest.approx(1.5) and lat["mlp"]["samples"] == 648
