"""Gate arithmetic of idea 174 (the scene table with the GPU bin test): the bootstrap, the cells, the A/A control, the gate per
scene size, and the rule that holes never decide.

The gate object is the flow's own (run_flow.GATE_SPEC), so the test checks what the flow decides with. The numbers here are
MADE UP and test the arithmetic only; no measurement is read from them.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
SHARED = IDEA.parents[0] / "_shared"
for p in (SCRIPTS, SHARED):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import flow_math as F  # noqa: E402


def _flow():
    """run_flow.py loaded by path (its module name is not a package name)."""
    spec = importlib.util.spec_from_file_location("idea174_run_flow", SCRIPTS / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()
GATE = RF.GATE_SPEC
SIZES3 = ["S10", "S40", "S160"]


def _row(unit: str, md: float, hd: float, mf: float, hf: float, **extra):
    row = {"unit": unit, "med_draw_all": md, "hi_draw_all": hd, "med_obj_frustum": mf, "hi_obj_frustum": hf}
    row.update(extra)
    return row


# -- bootstrap and medians ----------------------------------------------------------------------------------------

def test_bootstrap_is_the_same_on_every_call():
    vals = [0.91, 0.95, 0.88, 0.97]
    assert F.median_with_range(vals, 500, 167, "x") == F.median_with_range(vals, 500, 167, "x")


def test_median_and_percentile():
    assert F.median([3.0, 1.0, 2.0]) == 2.0
    assert F.median([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert F.percentile([1, 2, 3, 4, 5], 50) == 3
    with pytest.raises(ValueError):
        F.median([])


def test_seed_cells_take_the_worst_seed():
    cells = F.seed_cells({1337: [0.90, 0.92], 2024: [0.99, 0.98], 7: [0.94, 0.95]}, 200, 167, "t")
    assert cells["worst_median"] == pytest.approx(max(r["median"] for r in cells["per_seed"].values()))
    assert cells["per_seed"]["2024"]["median"] > cells["per_seed"]["1337"]["median"]


def test_seed_cells_refuse_an_empty_seed():
    with pytest.raises(ValueError):
        F.seed_cells({1337: [0.9], 2024: []}, 100, 167, "t")


# -- the gate: one verdict unit per scene size -----------------------------------------------------------------------

def test_the_gate_is_per_scene_size_with_four_criteria():
    assert {c.metric for c in GATE.criteria} == {"med_draw_all", "hi_draw_all", "med_obj_frustum", "hi_obj_frustum"}
    assert all(c.op == "<" and c.threshold == 1.0 for c in GATE.criteria)
    assert GATE.quantifier == "every" and GATE.unit == "scene size"
    assert GATE.model_scored is False and GATE.min_units == 3
    assert GATE.quantifier_phrase == "Every scene size passes" and GATE.quantifier_phrase in RF.CFG["gate"]
    assert RF.GATED == "t147_gpu" and RF.REFERENCE == "t145" and RF.HOST_ARM == "t147" and RF.ORACLE_ARM == "t147_oracle"


def test_pass_when_every_size_is_below_both_baselines_with_upper_ends_below_one():
    rows = [_row("S10", 0.90, 0.95, 0.96, 0.99), _row("S40", 0.85, 0.88, 0.97, 0.98), _row("S160", 0.70, 0.80, 0.93, 0.97)]
    result = GATE.evaluate(rows)
    assert result.verdict == "PASS" and result.passed == 3 and result.total == 3


def test_one_failing_size_fails_the_whole_gate_and_is_named():
    rows = [_row("S10", 0.90, 0.95, 0.96, 0.99), _row("S40", 0.85, 0.88, 0.97, 1.001), _row("S160", 0.70, 0.80, 0.93, 0.97)]
    result = GATE.evaluate(rows)
    assert result.verdict == "FAIL" and result.passed == 2 and result.failing_units == ("S40",)


def test_a_median_of_exactly_one_is_not_below_one():
    result = GATE.evaluate([_row("S10", 1.0, 0.99, 0.9, 0.95), _row("S40", 0.9, 0.95, 0.9, 0.95), _row("S160", 0.9, 0.95, 0.9, 0.95)])
    assert result.verdict == "FAIL" and "S10" in result.failing_units


def test_an_upper_end_of_exactly_one_is_not_below_one():
    result = GATE.evaluate([_row("S10", 0.9, 1.0, 0.9, 0.95), _row("S40", 0.9, 0.95, 0.9, 0.95), _row("S160", 0.9, 0.95, 0.9, 0.95)])
    assert result.verdict == "FAIL"


def test_the_upper_end_against_obj_frustum_decides_too():
    result = GATE.evaluate([_row("S10", 0.9, 0.95, 0.95, 1.02), _row("S40", 0.9, 0.95, 0.9, 0.95), _row("S160", 0.9, 0.95, 0.9, 0.95)])
    assert result.verdict == "FAIL" and result.failing_units == ("S10",)


def test_a_missing_size_is_a_fail_never_a_pass():
    result = GATE.evaluate([_row("S10", 0.9, 0.95, 0.9, 0.95), _row("S40", 0.9, 0.95, 0.9, 0.95)])
    assert result.verdict == "FAIL" and "only 2/3" in result.detail


def test_a_missing_metric_fails_its_criterion():
    row = _row("S10", 0.9, 0.95, 0.9, 0.95)
    del row["hi_obj_frustum"]
    assert GATE.unit_passes(row) is False


def test_size_gate_row_takes_the_worst_seed_cells():
    cells = {"draw_all": {"worst_median": 0.91, "worst_hi": 0.97}, "obj_frustum": {"worst_median": 0.95, "worst_hi": 0.99}}
    row = F.size_gate_row("S10", cells)
    assert row == {"unit": "S10", "med_draw_all": 0.91, "hi_draw_all": 0.97, "med_obj_frustum": 0.95, "hi_obj_frustum": 0.99}
    assert GATE.unit_passes(row) is True


def test_size_gate_row_refuses_a_missing_baseline():
    with pytest.raises(ValueError, match="obj_frustum"):
        F.size_gate_row("S10", {"draw_all": {"worst_median": 0.9, "worst_hi": 0.95}})


# -- holes never decide ---------------------------------------------------------------------------------------------

def test_hidden_pixels_and_groups_never_change_the_verdict():
    clean = [_row(s, 0.9, 0.95, 0.9, 0.95) for s in SIZES3]
    holed = [dict(r, hidden_pixels_pct=99.0, hidden_groups_pct=99.0, table_hidden_groups=5000.0) for r in clean]
    assert GATE.evaluate(clean).verdict == GATE.evaluate(holed).verdict == "PASS"


def test_large_holes_do_not_fail_a_gate_that_passes_on_time():
    rows = [dict(_row(s, 0.8, 0.85, 0.9, 0.95), hidden_pixels_pct=12.0) for s in SIZES3]
    assert GATE.evaluate(rows).verdict == "PASS"


# -- the A/A control --------------------------------------------------------------------------------------------

def test_aa_passes_inside_both_limits():
    out = F.aa_check({"S10": [1.001, 0.999, 1.0005, 0.9995]}, 500, 167, 0.0025, 0.005)
    assert out["S10"]["ok"] is True
    assert F.aa_status(out, ["S10"]) is None


def test_aa_fails_outside_the_error_limit_and_names_it():
    out = F.aa_check({"S10": [1.01, 1.012, 1.011]}, 500, 167, 0.0025, 0.005)
    assert out["S10"]["ok"] is False
    assert "outside its limits" in F.aa_status(out, ["S10"])


def test_aa_missing_size_is_a_reason():
    out = F.aa_check({"S10": [1.0, 1.0]}, 200, 167, 0.0025, 0.005)
    assert "no A/A control at" in F.aa_status(out, ["S10", "S40"])
