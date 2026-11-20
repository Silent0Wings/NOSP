"""Tests for the opt-in NO_DIFFERENCE outcome (patch tie_outcome_2026-11-20).

Made-up numbers only. Loads the patched modules from files/ and the untouched original gate_spec from
tests/baseline/. Run from the patch folder copy: python -m pytest tests -q
"""
import ast
import importlib.util
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PATCH = HERE.parent
NEW_DIR = PATCH / "files" / "playground" / "_shared"
OLD_PATH = HERE / "baseline" / "gate_spec_before.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # dataclasses look the module up by name
    spec.loader.exec_module(mod)
    return mod


NEW = _load("gate_spec_tie_new", NEW_DIR / "gate_spec.py")
OLD = _load("gate_spec_tie_old", OLD_PATH)
HALF = 0.0005                        # made-up A/A half-width used across the tests


def row(unit, ratio=None, lo=None, hi=None, **extra):
    r = {"unit": unit}
    if ratio is not None:
        r["ratio"] = ratio
    if lo is not None:
        r["ratio_lo"] = lo
    if hi is not None:
        r["ratio_hi"] = hi
    r.update(extra)
    return r


def tie_spec(quantifier="every", min_units=1, required=(), mod=NEW):
    kw = dict(quantifier="every", unit="seed x split", criteria=(mod.Criterion("ratio_hi", "<", 1.0),),
              quantifier_phrase="on every seed x split", min_units=min_units, tie_outcome=True,
              tie_metric="ratio", required_units=tuple(required))
    if quantifier == "any":
        kw.update(quantifier="any", quantifier_phrase="on at least one seed x split")
    return mod.GateSpec(**kw)


PASS_ROW = dict(ratio=0.90, lo=0.88, hi=0.92)
FAIL_ROW = dict(ratio=1.10, lo=1.08, hi=1.12)          # range does not span 1
TIE_ROW = dict(ratio=1.0001, lo=0.9998, hi=1.0004)     # the idea 104 shape: spans 1, inside the band


# -- clear cases ----------------------------------------------------------------------------------------
def test_clear_pass_is_pass():
    rows = [row("a", **PASS_ROW), row("b", **PASS_ROW)]
    res = tie_spec().evaluate(rows, control_half_width=HALF)
    assert res.verdict == "PASS" and res.passed == 2 and res.failing_units == ()


def test_clear_fail_is_fail():
    rows = [row("a", **PASS_ROW), row("b", **FAIL_ROW)]
    res = tie_spec().evaluate(rows, control_half_width=HALF)
    assert res.verdict == "FAIL" and res.failing_units == ("b",)


# -- the tie rule ---------------------------------------------------------------------------------------
def test_tie_inside_band_is_no_difference():
    res = tie_spec().evaluate([row("a", **TIE_ROW)], control_half_width=HALF)
    assert res.verdict == "NO_DIFFERENCE"
    assert res.failing_units == () and res.passed == 0 and res.total == 1
    assert "no measurable difference" in res.detail


def test_range_spans_1_but_outside_band_is_fail():
    unit = row("a", ratio=1.004, lo=0.99, hi=1.02)       # |1.004 - 1| = 0.004 > 0.0005
    res = tie_spec().evaluate([unit], control_half_width=HALF)
    assert res.verdict == "FAIL" and res.failing_units == ("a",)


def test_same_row_is_tie_once_the_band_is_wide_enough():
    unit = row("a", ratio=1.004, lo=0.99, hi=1.02)
    assert tie_spec().evaluate([unit], control_half_width=0.01).verdict == "NO_DIFFERENCE"


def test_band_edge_is_inclusive_and_zero_band_works():
    edge = row("a", ratio=1.25, lo=0.9, hi=1.5)          # |1.25 - 1| == 0.25 exactly
    assert tie_spec().evaluate([edge], control_half_width=0.25).verdict == "NO_DIFFERENCE"
    exact = row("a", ratio=1.0, lo=0.99, hi=1.01)
    assert tie_spec().evaluate([exact], control_half_width=0.0).verdict == "NO_DIFFERENCE"


def test_range_not_spanning_1_is_never_a_tie():
    just_above = row("a", ratio=1.0002, lo=1.0001, hi=1.0004)   # 1 is outside the range
    assert tie_spec().evaluate([just_above], control_half_width=HALF).verdict == "FAIL"


def test_missing_or_nan_or_bool_numbers_are_not_ties():
    for bad in (row("a", ratio=1.0001, lo=0.9998),                       # no hi
                row("a", ratio=float("nan"), lo=0.9998, hi=1.0004),      # NaN value
                row("a", ratio=1.0001, lo=True, hi=1.0004)):             # bool is not a number
        assert tie_spec().evaluate([bad], control_half_width=HALF).verdict == "FAIL"


# -- several units --------------------------------------------------------------------------------------
def test_all_units_tie_is_no_difference():
    rows = [row("a", **TIE_ROW), row("b", **TIE_ROW), row("c", ratio=0.9999, lo=0.9997, hi=1.0002)]
    res = tie_spec().evaluate(rows, control_half_width=HALF)
    assert res.verdict == "NO_DIFFERENCE" and res.failing_units == ()


def test_one_fail_outside_band_makes_the_gate_fail():
    rows = [row("a", **TIE_ROW), row("b", **TIE_ROW), row("c", **FAIL_ROW)]
    res = tie_spec().evaluate(rows, control_half_width=HALF)
    assert res.verdict == "FAIL" and res.failing_units == ("c",)


def test_any_with_one_pass_and_one_tie_is_pass():
    rows = [row("a", **PASS_ROW), row("b", **TIE_ROW)]
    assert tie_spec("any").evaluate(rows, control_half_width=HALF).verdict == "PASS"


def test_any_with_only_ties_is_no_difference():
    rows = [row("a", **TIE_ROW), row("b", **TIE_ROW)]
    assert tie_spec("any").evaluate(rows, control_half_width=HALF).verdict == "NO_DIFFERENCE"


def test_every_with_a_pass_and_a_tie_is_fail_literal_rule():
    # Owner's wording: "any pass and none fail -> as the quantifier says". "every" needs every unit to pass,
    # so a tie counts as not passing here. This is the MCQ option 2 in the README; a test pins the default.
    rows = [row("a", **PASS_ROW), row("b", **TIE_ROW)]
    res = tie_spec().evaluate(rows, control_half_width=HALF)
    assert res.verdict == "FAIL" and res.failing_units == ()


def test_too_few_rows_never_becomes_a_tie():
    res = tie_spec(min_units=3).evaluate([row("a", **TIE_ROW), row("b", **TIE_ROW)], control_half_width=HALF)
    assert res.verdict == "FAIL" and "incomplete" in res.detail


def test_required_unit_rules():
    tie_req = tie_spec(required=("bunny",))
    assert tie_req.evaluate([row("bunny", **TIE_ROW), row("x", **TIE_ROW)],
                            control_half_width=HALF).verdict == "NO_DIFFERENCE"
    assert tie_req.evaluate([row("bunny", **TIE_ROW), row("x", **PASS_ROW)],
                            control_half_width=HALF).verdict == "FAIL"
    assert tie_req.evaluate([row("x", **TIE_ROW)], control_half_width=HALF).verdict == "FAIL"   # not measured


# -- arguments and spec -----------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [None, -0.1, float("nan"), float("inf")])
def test_tie_needs_a_valid_half_width(bad):
    with pytest.raises(ValueError):
        tie_spec().evaluate([row("a", **TIE_ROW)], control_half_width=bad)


def test_tie_outcome_needs_tie_metric():
    with pytest.raises(ValueError):
        NEW.GateSpec(quantifier="every", unit="seed x split", criteria=(NEW.Criterion("ratio_hi", "<", 1.0),),
                     quantifier_phrase="on every seed x split", tie_outcome=True, tie_metric="")


def test_to_dict_shows_tie_fields_only_when_on():
    on = tie_spec().to_dict()
    assert on["tie_outcome"] is True and on["tie_metric"] == "ratio"
    off = NEW.GateSpec(quantifier="every", unit="seed x split", criteria=(NEW.Criterion("ratio", "<", 1.0),),
                       quantifier_phrase="on every seed x split")
    assert "tie_outcome" not in off.to_dict() and "tie_metric" not in off.to_dict()


# -- opt-out: must behave as before, byte for byte -----------------------------------------------------
def _sample_specs(mod):
    crit = mod.Criterion
    return [
        # shape of playground/_shared/stages.py m2_gate_spec
        mod.GateSpec(quantifier="every", unit="seed x split", criteria=(crit("nosp_eval_pass", ">=", 1),),
                     quantifier_phrase="on every seed x split", min_units=6, model_scored=True,
                     baseline="SAH and the per-view oracle", min_seeds_full=3),
        # shape of playground/_shared/family_root.py gate_spec
        mod.GateSpec(quantifier="every", unit="seed x split", criteria=(crit("meanEta", ">=", 0.5),),
                     quantifier_phrase="on all 3 seeds x 2 splits", min_units=6, model_scored=True),
        mod.GateSpec(quantifier="any", unit="K x workload", criteria=(crit("meanEta", ">", 0.1),),
                     quantifier_phrase="on any K x workload", min_units=2),
        mod.GateSpec(quantifier="at_least", at_least=2, unit="seed x split",
                     criteria=(crit("ratio_hi", "<", 1.0), crit("nosp_eval_pass", "==", 1)),
                     quantifier_phrase="on at least 2 seed x split", min_units=4, required_units=("bunny",)),
        mod.GateSpec(quantifier="every", unit="run", criteria=(crit("ratio", "<=", 1.0), crit("ratio_hi", "<", 1.0)),
                     quantifier_phrase="on the single run", min_units=1),
    ]


def _sample_rows():
    tie = dict(ratio=1.0001, ratio_lo=0.9998, ratio_hi=1.0004)
    return [
        [row("s1/a", nosp_eval_pass=True, meanEta=0.9, **tie)],
        [row("s1/a", nosp_eval_pass=True, meanEta=0.9, ratio=0.9, ratio_lo=0.88, ratio_hi=0.92),
         row("s1/b", nosp_eval_pass=False, meanEta=0.3, ratio=1.1, ratio_lo=1.08, ratio_hi=1.12)],
        [row("bunny", nosp_eval_pass=True, meanEta=0.6, ratio=0.9, ratio_lo=0.88, ratio_hi=0.92),
         row("x", nosp_eval_pass=True, meanEta=0.7, ratio=0.95, ratio_lo=0.9, ratio_hi=0.97),
         row("y", nosp_eval_pass=False, meanEta=float("nan"), ratio=1.0, ratio_lo=0.99, ratio_hi=1.01)],
        [row("bunny", nosp_eval_pass=False, meanEta=0.6, **tie), row("z", nosp_eval_pass=True, meanEta=0.2)],
        [row("run", nosp_eval_pass=1, meanEta=0.5, ratio=0.97, ratio_lo=0.95, ratio_hi=0.99)],
        [],
    ]


def _outcome(res):
    return (res.verdict, res.passed, res.total, res.detail, tuple(res.failing_units))


@pytest.mark.parametrize("idx", range(5))
def test_opt_out_matches_the_original_byte_for_byte(idx):
    old_spec = _sample_specs(OLD)[idx]
    new_spec = _sample_specs(NEW)[idx]
    assert json.dumps(old_spec.to_dict(), sort_keys=True) == json.dumps(new_spec.to_dict(), sort_keys=True)
    for rows in _sample_rows():
        for expected in (None, 1, 6):
            want = _outcome(old_spec.evaluate(rows, expected=expected))
            assert _outcome(new_spec.evaluate(rows, expected=expected)) == want
            # a half-width passed to an opt-out spec is ignored
            assert _outcome(new_spec.evaluate(rows, expected=expected, control_half_width=HALF)) == want
            assert want[0] in ("PASS", "FAIL")


def test_opt_out_never_returns_no_difference_for_the_104_shape():
    spec = _sample_specs(NEW)[0]
    res = spec.evaluate([row("s1/a", nosp_eval_pass=0, ratio=1.0001, ratio_lo=0.9998, ratio_hi=1.0004)],
                        control_half_width=HALF)
    assert res.verdict == "FAIL"


def test_no_difference_is_not_a_pass():
    res = tie_spec().evaluate([row("a", **TIE_ROW)], control_half_width=HALF)
    assert res.verdict != "PASS"


# -- exit code and integrity list (read from the patched files) -----------------------------------------
def test_exit_codes_and_verdict_map():
    fc = _load("flow_common_tie_new", NEW_DIR / "flow_common.py")
    assert fc.VERDICT_EXIT == {"PASS": 0, "FAIL": 4, "INCOMPLETE": 3, "NOT_IMPLEMENTED": 3, "ERROR": 1,
                               "NO_DIFFERENCE": 7}
    assert fc.EXIT_NO_DIFFERENCE == 7 and fc.EXIT_NO_DIFFERENCE not in (0, 1, 2, 3, 4)


def test_integrity_treats_no_difference_as_a_decision():
    tree = ast.parse((NEW_DIR / "integrity.py").read_text(encoding="utf-8"))
    decided = [n for n in tree.body if isinstance(n, ast.Assign) and any(
        getattr(t, "id", "") == "DECIDED" for t in n.targets)]
    assert len(decided) == 1
    words = tuple(ast.literal_eval(decided[0].value))
    assert words == ("PASS", "FAIL", "NO_DIFFERENCE")
