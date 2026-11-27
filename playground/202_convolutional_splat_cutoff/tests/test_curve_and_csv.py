"""Pure tests of idea 202's curve math (idea 193's curve_core, loaded by path, read only) and of the prediction CSV
writer. No torch, no run, no bytecode."""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import export_predict as EP  # noqa: E402  (numpy and the standard library at import)

REPO = Path(__file__).resolve().parents[3]
CC_PATH = REPO / "playground" / "193_splat_cutoff_tradeoff_curve" / "scripts" / "curve_core.py"


def _load_cc():
    spec = importlib.util.spec_from_file_location("idea193_curve_core_test_202", CC_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CC = _load_cc()


def test_curve_point_on_a_four_view_toy():
    psnr = [41.0, 40.0, 36.0, 30.0]
    s = CC.arm_summary(psnr, arm_keys=80.0, b0_keys=100.0)
    assert abs(s["removal_pct"] - 20.0) < 1e-12
    assert s["share_40db"] == 0.5    # 41 and 40
    assert s["share_35db"] == 0.75   # 41, 40, 36
    assert s["share_30db"] == 1.0    # all four
    assert s["worst_psnr_db"] == 30.0
    assert abs(s["mean_psnr_db"] - 36.75) < 1e-12
    assert s["views_at_cap"] == 0.0


def test_matched_quality_on_a_four_view_toy():
    rows = [
        {"arm": "A", "margin": 0.00, "label": "list", "removal_pct": 10.0, "share_40db": 1.0},
        {"arm": "A", "margin": 0.05, "label": "list", "removal_pct": 25.0, "share_40db": 0.75},
        {"arm": "B", "margin": 0.00, "label": "list", "removal_pct": 18.0, "share_40db": 0.75},
    ]
    best = CC.matched_quality(rows, ["A", "B"], 40.0, 0.75)
    assert best["A"]["margin"] == 0.05 and best["A"]["removal_pct"] == 25.0
    assert abs(CC.points_minus(best, "A", "B") - 7.0) < 1e-12


def test_prediction_csv_has_the_64_grid_columns_in_order(tmp_path):
    n = 2
    grid = np.arange(n * 64, dtype=np.float64).reshape(n, 64) / 1000.0
    path = tmp_path / "pred.csv"
    EP.write_prediction_csv(path, [11, 12], [0.25, 0.5], grid)
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0][:2] == ["view_id", "t_scalar_pred"]
    assert rows[0][2:] == [f"t_grid_pred_{i:02d}" for i in range(64)]
    assert rows[1][0] == "11" and float(rows[1][1]) == 0.25
    assert abs(float(rows[2][2]) - grid[1, 0]) < 1e-12
    assert len(rows[1]) == 66


def test_prediction_csv_without_grid_writes_only_the_scalar(tmp_path):
    path = tmp_path / "scalar.csv"
    EP.write_prediction_csv(path, [3], [0.4], None)
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == ["view_id", "t_scalar_pred"]
    assert rows[1] == ["3", "0.4"]


def test_own_k_on_hand_values():
    # Four calibration views, two cells each, target 1 everywhere. Covered fraction per k:
    # k 0: 0; k 0.5: 0; k 1.0: 0.25 (view 1 only: 0.9 + 0.1 = 1.0); k 1.5: 0.25; k 2.0: 0.5 (views 1 and 2).
    cut = np.array([[0.5, 0.5], [0.9, 0.9], [0.2, 0.2], [0.99, 0.99]])
    mar = np.array([[0.1, 0.1], [0.1, 0.1], [0.4, 0.4], [0.0, 0.0]])
    tgt = np.ones((4, 2))
    ks = EP.fine_ks(0.0, 2.0, 0.5)
    assert ks == [0.0, 0.5, 1.0, 1.5, 2.0]
    res = EP.own_k_rule(cut, mar, tgt, ks, share=0.5)
    assert res["own_k"] == 2.0 and abs(res["share_covered"] - 0.5) < 1e-12
    res_none = EP.own_k_rule(cut, mar, tgt, ks, share=0.9)
    assert res_none["own_k"] is None
    res_low = EP.own_k_rule(cut, mar, tgt, ks, share=0.25)
    assert res_low["own_k"] == 1.0


def test_own_k_grid_is_the_planned_one():
    ks = EP.fine_ks(0.0, 6.0, 0.05)
    assert len(ks) == 121 and ks[0] == 0.0 and ks[-1] == 6.0 and ks[1] == 0.05


def test_disjoint_check_on_index_sets():
    assert EP.check_disjoint({"train": [0, 1], "selection": [2], "calibration": [3], "test": [4]}) == []
    problems = EP.check_disjoint({"train": [0, 1], "selection": [1, 2]})
    assert len(problems) == 1 and "train and selection share 1" in problems[0]


def test_arm_grid_clips_and_refuses_a_negative_multiplier():
    cut = np.array([[0.9, 0.2]])
    mar = np.array([[0.2, 0.1]])
    out = EP.arm_grid(cut, mar, 1.0)
    assert np.allclose(out, [[1.0, 0.3]])
    assert np.allclose(EP.arm_grid(cut, mar, 0.0), cut)
    try:
        EP.arm_grid(cut, mar, -0.5)
    except ValueError:
        return
    raise AssertionError("a negative multiplier was accepted")
