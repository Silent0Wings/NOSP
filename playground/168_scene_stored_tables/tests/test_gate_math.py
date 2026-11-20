"""Gate arithmetic of idea 168: bootstrap, cells, the A/A control, per-arm verdicts, and the rule that holes never decide.

The gate object is the flow's own (run_flow.GATE_SPEC), so the test checks what the flow decides with.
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
    spec = importlib.util.spec_from_file_location("idea168_run_flow", SCRIPTS / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()
GATE = RF.GATE_SPEC


def _row(unit: str, med_all: float, hi_all: float, med_fr: float, hi_fr: float, **extra):
    row = {"unit": unit, "med_draw_all": med_all, "hi_draw_all": hi_all, "med_obj_frustum": med_fr, "hi_obj_frustum": hi_fr}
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


def test_arm_row_uses_the_worst_size():
    cells = {
        "S10": {"draw_all": {"worst_median": 0.80, "worst_hi": 0.85}, "obj_frustum": {"worst_median": 0.90, "worst_hi": 0.95}},
        "S160": {"draw_all": {"worst_median": 0.70, "worst_hi": 0.97}, "obj_frustum": {"worst_median": 0.96, "worst_hi": 0.99}},
    }
    row = F.arm_row("t147", cells)
    assert row["med_draw_all"] == 0.80 and row["hi_draw_all"] == 0.97
    assert row["med_obj_frustum"] == 0.96 and row["sizes_measured"] == 2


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


# -- the per-arm verdicts of the declared gate ---------------------------------------------------------------------

def test_gate_is_one_verdict_per_table_arm_on_speed_only():
    assert set(RF.TABLE_ARMS) == {"t145", "t147"}
    assert "draw_all" not in RF.TABLE_ARMS and "obj_frustum" not in RF.TABLE_ARMS
    metrics = {c.metric for c in GATE.criteria}
    assert metrics == {"med_draw_all", "hi_draw_all", "med_obj_frustum", "hi_obj_frustum"}
    assert GATE.model_scored is False
    assert GATE.min_units == 2


def test_each_arm_passes_only_when_all_four_criteria_hold():
    assert GATE.unit_passes(_row("t145", 0.9, 0.95, 0.92, 0.97))
    assert not GATE.unit_passes(_row("t145", 0.9, 0.95, 1.01, 0.97))   # slower than obj_frustum at the median
    assert not GATE.unit_passes(_row("t145", 0.9, 1.02, 0.92, 0.97))   # upper end of the range not below 1


def test_pass_needs_one_passing_arm_and_both_rows():
    one = GATE.evaluate([_row("t145", 0.9, 0.95, 0.92, 0.97), _row("t147", 1.2, 1.3, 1.1, 1.2)], expected=2)
    assert one.verdict == "PASS" and one.passed == 1
    none = GATE.evaluate([_row("t145", 1.2, 1.3, 1.1, 1.2), _row("t147", 1.2, 1.3, 1.1, 1.2)], expected=2)
    assert none.verdict == "FAIL"
    short = GATE.evaluate([_row("t145", 0.9, 0.95, 0.92, 0.97)], expected=2)
    assert short.verdict == "FAIL" and "incomplete" in short.detail


def test_hidden_pixels_and_groups_never_change_the_verdict():
    rows = [_row("t145", 0.9, 0.95, 0.92, 0.97), _row("t147", 1.2, 1.3, 1.1, 1.2)]
    plain = GATE.evaluate(rows, expected=2)
    holed = [dict(r, hidden_pixels_pct=99.0, hidden_groups_pct=99.0, table_hidden_groups=5000) for r in rows]
    with_holes = GATE.evaluate(holed, expected=2)
    assert (plain.verdict, plain.passed, plain.failing_units) == (with_holes.verdict, with_holes.passed, with_holes.failing_units)
    assert GATE.unit_passes(holed[0]) is True
