"""Idea 189 stage 0 tests: pure arithmetic on hand-made tables. No binary, no file I/O beyond the config. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/189_fine_cell_view_bucket/tests -q"""
import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True  # never write __pycache__ into this folder

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import stage0_math as M  # noqa: E402

CFG = json.loads((IDEA / "configs" / "cells.json").read_text(encoding="utf-8"))


def test_pooled_gain_is_a_ratio_of_sums():
    assert M.pooled_gain_pct(80.0, 100.0) == pytest.approx(20.0)
    rows = [{"tree_ray": 10.0, "static_ray": 10.0}, {"tree_ray": 50.0, "static_ray": 100.0}]
    # ratio of sums: 60 / 110, not the mean of the two ratios
    assert M.gain_pct(rows) == pytest.approx(100.0 * (1.0 - 60.0 / 110.0))


def test_pooled_gain_refuses_empty_static():
    with pytest.raises(ValueError):
        M.pooled_gain_pct(1.0, 0.0)


def test_mean_over_normals_counts_each_normal_once():
    # normal 0: one row, gain 50 %; normal 1: three rows, pooled gain 10 %. Mean over normals = 30 %, not a pooled figure.
    rows = [{"k": 0, "tree_ray": 50.0, "static_ray": 100.0},
            {"k": 1, "tree_ray": 27.0, "static_ray": 30.0},
            {"k": 1, "tree_ray": 27.0, "static_ray": 30.0},
            {"k": 1, "tree_ray": 27.0, "static_ray": 30.0}]
    assert M.mean_normal_gain_pct(rows) == pytest.approx(30.0)
    assert M.gain_pct(rows) != pytest.approx(30.0)


def test_half_gain_angle_interpolates():
    curve = [(0.0, 10.0), (2.0, 8.0), (5.0, 4.0), (10.0, 2.0), (20.0, 1.0)]
    # target 5: the crossing lies between 2 deg (8) and 5 deg (4): 2 + (8 - 5) / (8 - 4) * 3 = 4.25
    assert M.half_gain_angle(curve) == pytest.approx(4.25)


def test_half_gain_angle_never_reached_is_none():
    assert M.half_gain_angle([(0.0, 10.0), (2.0, 9.0), (5.0, 6.0)]) is None


def test_half_gain_angle_zero_when_no_positive_gain():
    assert M.half_gain_angle([(0.0, -1.0), (2.0, -2.0)]) == 0.0


def test_half_gain_value_counts_unreached_as_largest_sample():
    assert M.half_gain_value(None, 20.0) == 20.0
    assert M.half_gain_value(7.5, 20.0) == 7.5


def test_median_odd_and_even():
    assert M.median([3.0, 1.0, 2.0]) == 2.0
    assert M.median([4.0, 1.0, 3.0, 2.0]) == 2.5


def test_stop_rule_continues_when_two_meshes_count_on_their_own_numbers():
    cfg = CFG["stop_rule"]
    m2 = {"a": 6.0, "b": 5.5, "c": 1.0}
    half = {"a": 9.0, "b": 7.0, "c": 9.0}
    stop = M.stop_rule(m2, half, 20.0, cfg)
    assert stop["outcome"] == "continue"
    assert stop["counted_meshes"] == ["a", "b"]
    assert stop["half_gain_median_deg"] == pytest.approx(9.0)


def test_stop_rule_needs_each_mesh_to_pass_both_numbers_itself():
    cfg = CFG["stop_rule"]
    # a: gain passes, half-gain narrow; b: half-gain wide, gain low; c: both low. Nothing counts on both numbers.
    stop = M.stop_rule({"a": 6.0, "b": 4.9, "c": 1.0}, {"a": 3.0, "b": 9.0, "c": 9.0}, 20.0, cfg)
    assert stop["counted_meshes"] == []
    assert stop["outcome"] == "stop"
    assert stop["per_mesh"]["a"]["counts"] is False and stop["per_mesh"]["b"]["counts"] is False


def test_stop_rule_stops_with_only_one_counted_mesh():
    cfg = CFG["stop_rule"]
    stop = M.stop_rule({"a": 6.0, "b": 6.0, "c": 6.0}, {"a": 9.0, "b": 2.0, "c": 3.0}, 20.0, cfg)
    assert stop["counted_meshes"] == ["a"]
    assert stop["outcome"] == "stop"


def test_stop_rule_gain_below_five_does_not_count_even_with_wide_half_gain():
    cfg = CFG["stop_rule"]
    stop = M.stop_rule({"a": 4.9, "b": 6.0, "c": 6.0}, {"a": 9.0, "b": 9.0, "c": 9.0}, 20.0, cfg)
    assert stop["counted_meshes"] == ["b", "c"]
    assert stop["outcome"] == "continue"


def test_stop_rule_unreached_half_gain_is_twenty_and_counts():
    cfg = CFG["stop_rule"]
    stop = M.stop_rule({"a": 6.0, "b": 6.0, "c": 1.0}, {"a": None, "b": None, "c": 1.0}, 20.0, cfg)
    assert stop["per_mesh"]["a"]["half_gain_deg"] == 20.0
    assert stop["per_mesh"]["a"]["half_gain_beyond_sampled"] is True
    assert stop["counted_meshes"] == ["a", "b"]
    assert stop["outcome"] == "continue"


def test_seeds_disjoint_accepts_the_config_plan():
    s = CFG["seeds"]
    ok, _ = M.seeds_disjoint(s["build_37"], s["build"], s["select"], s["score"])
    assert ok


def test_seeds_equal_are_refused():
    ok, why = M.seeds_disjoint(0, 1, 1, [3, 4])
    assert not ok and "used by" in why
    ok, _ = M.seeds_disjoint(0, 1, 2, [2, 5])
    assert not ok
    ok, _ = M.seeds_disjoint(0, 1, 2, [])
    assert not ok


def test_validity_row_is_one_or_zero():
    row = M.validity_row("bunny", True, False, True)
    assert row == {"unit": "bunny", "fidelity_equal": 1.0, "sets_disjoint": 0.0, "parity_ok": 1.0}


def test_config_declares_the_plan_numbers():
    assert CFG["grids_measure1"] == [32, 48]
    assert len(CFG["seeds"]["score"]) == 8
    assert CFG["offsets_deg"] == [2, 5, 10, 20]
    assert CFG["azimuths"] == 6
    assert CFG["stop_rule"]["measure2_min_pct"] == 5.0
    assert CFG["stop_rule"]["meshes_needed"] == 2
    assert CFG["stop_rule"]["half_gain_min_deg"] == 5.0
    assert CFG["stage_limits"]["stage0"]["timeout_s"] == 900
