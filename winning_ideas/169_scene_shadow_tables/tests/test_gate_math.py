"""Gate arithmetic of idea 169: bootstrap, worst of the three suns, the A/A control, one verdict per scene size, and the
rule that dropped casters and differing texels never decide. The gate object is the flow's own (run_flow.GATE_SPEC).

The numbers in these tests are MADE UP on purpose: they test the arithmetic, not any measurement.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import flow_math as F  # noqa: E402


def _flow():
    """run_flow.py loaded by path (its module name is not a package name)."""
    spec = importlib.util.spec_from_file_location("idea169_run_flow", SCRIPTS / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()
GATE = RF.GATE_SPEC


def _row(size: str, med_all: float, hi_all: float, med_grp: float, hi_grp: float, **extra):
    row = {"unit": size, "med_shadow_all": med_all, "hi_shadow_all": hi_all,
           "med_grp_frustum_tuned": med_grp, "hi_grp_frustum_tuned": hi_grp}
    row.update(extra)
    return row


def test_bootstrap_is_the_same_on_every_call():
    vals = [0.91, 0.95, 0.88, 0.97]
    assert F.median_with_range(vals, 500, 20261109, "x") == F.median_with_range(vals, 500, 20261109, "x")


def test_median_and_percentile():
    assert F.median([3.0, 1.0, 2.0]) == 2.0
    assert F.median([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert F.percentile([1, 2, 3, 4, 5], 50) == 3
    with pytest.raises(ValueError):
        F.median([])


def test_bootstrap_range_brackets_the_median():
    mid, lo, hi = F.median_with_range([0.5, 0.9, 1.1, 1.3, 0.7, 0.8, 1.2], 2000, 20261109, "spread")
    assert lo <= mid <= hi


def test_seed_cells_take_the_worst_sun():
    cells = F.seed_cells({1337: [0.90, 0.92, 0.91], 2024: [0.99, 0.98, 0.99], 7: [0.94, 0.95, 0.93]}, 200, 20261109, "t")
    assert cells["worst_median"] == pytest.approx(max(r["median"] for r in cells["per_seed"].values()))
    assert cells["per_seed"]["2024"]["median"] > cells["per_seed"]["1337"]["median"]


def test_one_slow_sun_fails_the_size_even_if_the_other_two_are_fast():
    fast = [0.80] * 6
    cells = {base: F.seed_cells({1337: fast, 2024: fast, 7: [1.05] * 6}, 200, 20261109, base)
             for base in ("shadow_all", "grp_frustum_tuned")}
    row = F.size_row("S10", cells)
    assert row["med_shadow_all"] > 1.0 and not GATE.unit_passes(row)


def test_seed_cells_refuse_an_empty_sun():
    with pytest.raises(ValueError):
        F.seed_cells({1337: [0.9], 2024: []}, 100, 20261109, "t")


def test_size_row_needs_both_baselines():
    with pytest.raises(ValueError):
        F.size_row("S10", {"shadow_all": F.seed_cells({1337: [0.9]}, 50, 1, "a")})


def test_aa_passes_inside_both_limits():
    out = F.aa_check({"S10": [1.001, 0.999, 1.0005, 0.9995] * 4}, 500, 20261109, 0.0025, 0.005)
    assert out["S10"]["ok"] is True
    assert F.aa_status(out, ["S10"]) is None


def test_aa_fails_outside_the_error_limit_and_names_it():
    out = F.aa_check({"S10": [1.01, 1.012, 1.011]}, 500, 20261109, 0.0025, 0.005)
    assert out["S10"]["ok"] is False
    assert "outside its limits" in F.aa_status(out, ["S10"])


def test_aa_missing_size_is_a_reason():
    out = F.aa_check({"S10": [1.0, 1.0]}, 200, 20261109, 0.0025, 0.005)
    assert "no A/A control at" in F.aa_status(out, ["S10", "S40"])


def test_gate_is_one_verdict_per_scene_size_on_four_criteria():
    assert RF.SIZES == ["S10", "S40", "S160"]
    assert {c.metric for c in GATE.criteria} == {"med_shadow_all", "hi_shadow_all", "med_grp_frustum_tuned",
                                                 "hi_grp_frustum_tuned"}
    assert GATE.quantifier == "every" and GATE.unit == "scene size" and GATE.min_units == 3
    assert GATE.model_scored is False


def test_a_size_passes_only_when_all_four_criteria_hold():
    assert GATE.unit_passes(_row("S10", 0.9, 0.95, 0.92, 0.97))
    assert not GATE.unit_passes(_row("S10", 0.9, 0.95, 1.01, 0.97))   # slower than the group test at the median
    assert not GATE.unit_passes(_row("S10", 0.9, 1.02, 0.92, 0.97))   # upper end not below 1


def test_pass_needs_all_three_sizes():
    three = [_row("S10", 0.9, 0.95, 0.92, 0.97), _row("S40", 0.85, 0.9, 0.9, 0.95), _row("S160", 0.8, 0.9, 0.88, 0.94)]
    assert GATE.evaluate(three, expected=3).verdict == "PASS"
    two = GATE.evaluate(three[:2], expected=3)
    assert two.verdict == "FAIL" and "incomplete" in two.detail
    one_bad = GATE.evaluate(three[:2] + [_row("S160", 1.2, 1.3, 1.1, 1.2)], expected=3)
    assert one_bad.verdict == "FAIL" and one_bad.failing_units == ("S160",)


def test_dropped_casters_and_differing_texels_never_change_the_verdict():
    rows = [_row("S10", 0.9, 0.95, 0.92, 0.97), _row("S40", 0.9, 0.95, 0.92, 0.97), _row("S160", 1.2, 1.3, 1.1, 1.2)]
    plain = GATE.evaluate(rows, expected=3)
    holed = [dict(r, wrongly_dropped_groups=99999, wrongly_dropped_pct=99.0, differing_texels_pct=100.0,
                  hidden_by_other_groups=5000) for r in rows]
    with_holes = GATE.evaluate(holed, expected=3)
    assert (plain.verdict, plain.passed, plain.failing_units) == (with_holes.verdict, with_holes.passed,
                                                                  with_holes.failing_units)
    assert GATE.unit_passes(holed[0]) is True


def test_the_quantifier_phrase_is_quoted_in_the_gate_text():
    assert RF.CFG["gate_quantifier_phrase"] in RF.CFG["gate"]
    assert "every" in RF.CFG["gate_quantifier_phrase"]
