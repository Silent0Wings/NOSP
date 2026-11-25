"""Idea 178: the owner's decision rule (confirmed 2026-11-24, option 1) in gate.yaml, recheck.json and the flow."""
import json
import math

import pytest
import yaml

import conftest  # noqa: F401
from conftest import IDEA
import recheck_math as rm

CFG = json.loads((IDEA / "configs" / "recheck.json").read_text(encoding="utf-8"))
RULE = CFG["common"]["decision_rule"]
GATE_YAML = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))


def cell(unit, free, priced=None, best=None, low=None, net=None):
    row = {"unit": unit, "free_gain_vs_whole_pct": free, "measured_run": priced is not None}
    if priced is not None:
        row.update(measured_gain_vs_whole_pct=priced, measured_gain_vs_best_single_pct=priced if best is None else best,
                   measured_gain_low95_pct=priced - 1.0 if low is None else low,
                   ms_saved_minus_swap_ms=1.0 if net is None else net)
    return row


def test_the_gate_file_is_confirmed_by_the_owner():
    assert GATE_YAML["status"] == "CONFIRMED"
    assert GATE_YAML["confirmed_by"] == "owner"
    assert str(GATE_YAML["confirmed_on"]) == "2026-11-24"
    assert GATE_YAML["option"] == 1
    text = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
    assert "CONFIRMED by the owner 2026-11-24" in text


def test_gate_file_config_and_flow_hold_the_same_numbers():
    values = GATE_YAML["values"]
    assert values["close_free_gain_below_pct"] == RULE["close_free_gain_below_pct"] == 2.0
    assert values["open_gain_at_least_pct"] == RULE["open_gain_at_least_pct"] == 5.0
    assert values["open_low95_at_least_pct"] == RULE["open_low95_at_least_pct"] == 2.0
    import run_flow
    spec = {c.metric: (c.op, c.threshold) for c in run_flow.GATE_SPEC.criteria}
    assert spec["measured_gain_vs_whole_pct"] == (">=", 5.0)
    assert spec["measured_gain_vs_best_single_pct"] == (">=", 5.0)
    assert spec["measured_gain_low95_pct"] == (">=", 2.0)
    assert spec["ms_saved_minus_swap_ms"] == (">", 0.0)
    assert run_flow.GATE_SPEC.quantifier == "any"
    assert run_flow.GATE_SPEC.quantifier_phrase in run_flow.GATE
    for words in ("under 2 %", "at least 5 %", "at least 2 %", "ms saved above the total swap ms", "at rest"):
        assert words in run_flow.GATE, words


def test_close_when_every_cell_is_under_two_percent():
    d = rm.apply_rule([cell("a", 0.9), cell("b", 1.99), cell("c", -0.3)], RULE)
    assert d["decision"] == rm.CLOSE and d["open_cells"] == 0


def test_two_percent_exactly_does_not_close():
    d = rm.apply_rule([cell("a", 0.9), cell("b", 2.0, priced=1.0)], RULE)
    assert d["decision"] == rm.AT_REST


def test_open_needs_every_part_on_the_same_cell():
    good = cell("a", 9.0, priced=5.0, best=5.0, low=2.0, net=0.001)
    assert rm.apply_rule([cell("z", 0.5), good], RULE)["decision"] == rm.OPEN
    for bad in (cell("a", 9.0, priced=4.99, best=8.0, low=3.0),      # under 5 % over the whole-path tree
                cell("a", 9.0, priced=8.0, best=4.99, low=3.0),      # under 5 % over the best single tree
                cell("a", 9.0, priced=8.0, best=8.0, low=1.99),      # low end under 2 %
                cell("a", 9.0, priced=8.0, best=8.0, low=3.0, net=0.0),   # ms saved not above the swap ms
                cell("a", 9.0, priced=8.0, best=8.0, low=math.nan)):
        assert rm.apply_rule([bad], RULE)["decision"] == rm.AT_REST, bad


def test_parts_from_different_cells_do_not_add_up():
    a = cell("a", 9.0, priced=8.0, best=8.0, low=1.0)
    b = cell("b", 9.0, priced=3.0, best=3.0, low=2.5)
    assert rm.apply_rule([a, b], RULE)["decision"] == rm.AT_REST


def test_a_missing_free_gain_never_closes():
    assert rm.apply_rule([cell("a", math.nan)], RULE)["decision"] == rm.AT_REST
    assert rm.apply_rule([], RULE)["decision"] == rm.AT_REST


def test_the_fallback_mesh_or_a_bad_conversion_goes_back_to_the_owner():
    d = rm.apply_rule([cell("a", 0.5)], RULE, rest_reasons=["measured on the fallback mesh dragon_res2"])
    assert d["decision"] == rm.AT_REST and "CLOSE" in d["reason"] and "dragon_res2" in d["reason"]
    good = cell("a", 9.0, priced=6.0, low=3.0)
    d = rm.apply_rule([good], RULE, rest_reasons=["cost units do not stand for ms"])
    assert d["decision"] == rm.AT_REST and "OPEN_STAGE_2" in d["reason"]


def test_the_gate_spec_passes_exactly_when_the_rule_opens():
    import run_flow
    samples = [
        [cell(f"c{i}", 0.5) for i in range(5)],
        [cell(f"c{i}", 3.0, priced=1.0) for i in range(5)],
        [cell(f"c{i}", 3.0, priced=1.0) for i in range(4)] + [cell("c4", 9.0, priced=6.0, low=2.5)],
        [cell(f"c{i}", 9.0, priced=6.0, low=2.5, net=-1.0) for i in range(5)],
    ]
    for rows in samples:
        for r in rows:
            r["rule_applies"] = 1
        opened = rm.apply_rule(rows, RULE)["decision"] == rm.OPEN
        assert (run_flow.GATE_SPEC.evaluate(rows).verdict == "PASS") == opened
    assert run_flow.GATE_SPEC.evaluate(samples[2]).verdict == "PASS"
    assert run_flow.GATE_SPEC.evaluate(samples[2][1:]).verdict == "FAIL"   # fewer than the five base cells
    for r in samples[2]:
        r["rule_applies"] = 0      # the fallback mesh: the rule cannot open alone
    assert run_flow.GATE_SPEC.evaluate(samples[2]).verdict == "FAIL"


def test_control_tolerance_is_in_percentage_points():
    assert rm.control_matches(1.74, 1.7229, 0.05)
    assert not rm.control_matches(1.80, 1.7229, 0.05)
    assert not rm.control_matches(math.nan, 1.7229, 0.05)


def test_decision_codes():
    assert rm.DECISION_CODE == {"CLOSE": 0, "AT_REST": 1, "OPEN_STAGE_2": 2}
    with pytest.raises(KeyError):
        rm.DECISION_CODE["PASS"]
