"""
Idea 75: small tests, no binaries and no data. Every array here is a test fixture and never reaches a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/75_root_split_bvh_index/tests -p no:cacheprovider

The C++ properties (each primitive once, parent boxes contain children, closest hit equal to the default SAH tree,
near-first at the root) are checked by `nosp_x75_root_bvh --self-check`, which the flow runs before measuring.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import root_core as R  # noqa: E402
import run_flow as F  # noqa: E402
import bar_core as BAR  # noqa: E402

PLAN_GATE = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
             "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its "
             "95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the "
             "measured panel members on that mesh, on the same views and rays.")

GOOD = {"ratio_vs_sah": 0.97, "ci_upper": 0.99, "panel_beaten_fraction": 0.75}
MESH_NAMES = [f"m{i}" for i in range(8)]


def rows(**override):
    return [{"unit": m, **{**GOOD, **override}} for m in MESH_NAMES]


# -- the gate -----------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    assert F.GATE == PLAN_GATE


def test_gate_spec_comes_from_bar_core_with_the_three_row_criteria():
    spec = BAR.make_gate_spec()
    assert {c.metric for c in spec.criteria} == {"ratio_vs_sah", "ci_upper", "panel_beaten_fraction"}
    assert F.GATE_SPEC.criteria == spec.criteria or {c.metric for c in F.GATE_SPEC.criteria} == set(GOOD)


def test_gate_row_passes_when_all_three_criteria_hold():
    assert F.GATE_SPEC.unit_passes(rows()[0])


@pytest.mark.parametrize("bad", [{"ratio_vs_sah": 1.0}, {"ci_upper": 1.0}, {"panel_beaten_fraction": 0.5},
                                 {"ratio_vs_sah": math.nan}])
def test_gate_row_fails_when_one_criterion_fails(bad):
    assert not F.GATE_SPEC.unit_passes(rows(**bad)[0])


def test_gate_row_takes_the_criteria_from_the_bar_row():
    score = {"bar": {**GOOD, "extra": 1.0}}
    assert F.gate_row("m", score) == {"unit": "m", **GOOD}


# -- the parity rule ----------------------------------------------------------------------------

def test_parity_error_is_zero_for_equal_columns():
    a = np.array([10.0, 20.0, 30.0])
    assert R.parity_error(a, a.copy()) == 0.0


def test_parity_within_tolerance_passes_and_above_fails():
    panel = np.full(1000, 1000.0)
    close = panel * (1.0 + 5e-7)
    far = panel * (1.0 + 5e-6)
    assert F.parity_gate("m", close, panel) == pytest.approx(5e-7)
    with pytest.raises(F.fc.StepFailed):
        F.parity_gate("m", far, panel)


def test_parity_is_on_the_pooled_cost_not_per_view():
    panel = np.array([100.0, 100.0])
    plain = np.array([90.0, 110.0])  # per view off by 10 %, pooled equal
    assert F.parity_gate("m", plain, panel) == pytest.approx(0.0)


def test_parity_nan_never_passes():
    panel = np.array([1.0, 2.0])
    assert math.isnan(R.parity_error(np.array([1.0, math.nan]), panel))
    assert not R.parity_ok(math.nan, 1.0)
    with pytest.raises(F.fc.StepFailed):
        F.parity_gate("m", np.array([1.0, math.nan]), panel)


def test_pins_a_null_pin_is_incomplete_and_a_wrong_one_fails():
    F.check_pins({"a.py": "abc"}, {"a.py": "abc"})
    with pytest.raises(F.Incomplete):
        F.check_pins({"a.py": None}, {"a.py": "abc"})
    with pytest.raises(F.fc.StepFailed):
        F.check_pins({"a.py": "abc"}, {"a.py": "def"})


# -- tuning price, per-shell ratios ---------------------------------------------------------------

def test_priced_matrix_charges_a_rejected_plane_plain_bvh_index():
    joined = np.array([[5.0, np.inf], [np.inf, 7.0]])
    plain = np.array([100.0, 200.0])
    m = F.priced_matrix(joined, plain)
    assert np.array_equal(m, np.array([[5.0, 100.0], [200.0, 7.0]]))
    assert np.isinf(joined[0, 1])  # the raw matrix is untouched, so rejected_pick_fraction stays honest


def test_rejected_pick_fraction_uses_the_raw_matrix():
    joined = np.array([[1.0, np.inf], [1.0, np.inf]])
    rep = R.arm_report(joined, np.full(2, 5.0), np.full(2, 5.0), np.array([0, 1]), [1, 0], static_plane=0)
    assert rep["rejected_pick_fraction"] == 0.5


def test_per_shell_ratios_pool_within_each_shell():
    from types import SimpleNamespace
    data = SimpleNamespace(shell_id=np.array([0, 0, 1, 1]), sah=np.array([10.0, 10.0, 20.0, 20.0]))
    out = F.per_shell_ratios(data, np.array([0, 1, 2, 3]), np.array([5.0, 5.0, 20.0, 10.0]))
    assert out == {"0": pytest.approx(0.5), "1": pytest.approx(0.75)}


# -- rejected cells and picks -------------------------------------------------------------------

def test_joined_matrix_turns_nan_into_inf():
    m = R.joined_matrix(np.array([[1.0, math.nan], [math.nan, 4.0]]))
    assert np.isinf(m[0, 1]) and np.isinf(m[1, 0]) and m[0, 0] == 1.0 and m[1, 1] == 4.0


def test_a_rejected_pick_costs_plain_bvh_index_not_the_default_sah():
    joined = np.array([[5.0, np.inf], [6.0, np.inf]])
    plain = np.array([100.0, 200.0])
    cost = R.pick_cost(joined, plain, np.array([0, 1]), [0, 1])
    assert list(cost) == [5.0, 200.0]


def test_pick_cost_rejects_a_pick_outside_the_plane_range_and_a_length_mismatch():
    joined = np.ones((2, 4))
    plain = np.ones(2)
    with pytest.raises(ValueError):
        R.pick_cost(joined, plain, np.array([0, 1]), [0, 4])
    with pytest.raises(ValueError):
        R.pick_cost(joined, plain, np.array([0, 1]), [0])


def test_static_best_root_uses_only_the_fit_rows_and_counts_rejected_as_plain():
    inf = np.inf
    joined = np.array([[10.0, 8.0, inf],
                       [10.0, 8.0, inf],
                       [1.0, 100.0, 0.5]])  # row 2 is not a fit row
    plain = np.array([9.0, 9.0, 9.0])
    assert R.static_best_root(joined, plain, np.array([0, 1])) == 1
    # a plane that is rejected on the fit rows costs plain (9.0), so it loses to 8.0 but beats 10.0
    joined2 = np.array([[10.0, inf], [10.0, inf]])
    assert R.static_best_root(joined2, plain, np.array([0, 1])) == 1


def test_oracle_takes_the_row_minimum_and_falls_back_to_plain_when_every_plane_is_rejected():
    inf = np.inf
    joined = np.array([[4.0, 3.0], [inf, inf]])
    plain = np.array([9.0, 7.0])
    assert list(R.oracle_cost(joined, plain, np.array([0, 1]))) == [3.0, 7.0]


def test_arm_report_ratios_against_plain_and_sah():
    joined = np.array([[8.0, 9.0], [8.0, 9.0], [8.0, 9.0], [8.0, 9.0]])
    plain = np.full(4, 10.0)
    sah = np.full(4, 20.0)
    rep = R.arm_report(joined, plain, sah, np.array([2, 3]), [0, 0], static_plane=0)
    assert rep["ratio_vs_plain"]["plain-bvh-index"] == 1.0
    assert rep["ratio_vs_plain"]["gated-knn"] == pytest.approx(0.8)
    assert rep["ratio_vs_plain"]["oracle-joined"] == pytest.approx(0.8)
    assert rep["ratio_vs_sah"]["plain-bvh-index"] == pytest.approx(0.5)
    assert rep["rejected_pick_fraction"] == 0.0


# -- readers ------------------------------------------------------------------------------------

def test_read_costs_bin_roundtrip_and_size_check(tmp_path):
    a = np.arange(6, dtype="<f8").reshape(2, 3)
    p = tmp_path / "c.bin"
    a.tofile(str(p))
    assert np.array_equal(R.read_costs_bin(p, 2, planes=3), a)
    with pytest.raises(ValueError):
        R.read_costs_bin(p, 3, planes=3)


def test_read_plain_csv_checks_view_order(tmp_path):
    p = tmp_path / "p.csv"
    p.write_text("view,plain_composite\n0,1.5\n1,2.5\n", encoding="utf-8")
    assert list(R.read_plain_csv(p, 2)) == [1.5, 2.5]
    p.write_text("view,plain_composite\n1,1.5\n0,2.5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        R.read_plain_csv(p, 2)


# -- run guards ---------------------------------------------------------------------------------

def test_projection_scales_linearly_in_triangles_and_skips_over_the_limit():
    prev = {"mesh": "a", "triangles": 1000, "seconds": 10.0}
    proj = R.project_seconds(prev, 5000)
    assert proj["total"] == pytest.approx(50.0)
    rec = R.skip_record("b", 5000, proj, 40.0)
    assert rec["projected_seconds"] == 50.0 and "exceeds" in rec["reason"]
    assert R.project_seconds(None, 5000) is None


def test_disk_stop_is_incomplete_below_the_minimum():
    F.check_free_space(10 * 1024 ** 3, 5, "m")
    with pytest.raises(F.Incomplete):
        F.check_free_space(1 * 1024 ** 3, 5, "m")


def test_meshes_are_ordered_cheapest_first():
    order = F.ordered_meshes(F.MESHES)
    assert order[0] == "high_depth_complexity" and order[-1] == "crytek_sponza"
