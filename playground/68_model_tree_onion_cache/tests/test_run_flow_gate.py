"""Idea 68: the gate sentence and its GateSpec. Only the spec is tested here, on fixed rows; no flow is run."""
from __future__ import annotations

import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_flow as F  # noqa: E402

MESHES = ("bunny", "dragon_res4", "dragon_res3")


def rows(ratio, ci_upper, meshes=MESHES):
    return [{"unit": m, "ratio_vs_sah": ratio, "ratio_vs_sah_ci_upper": ci_upper} for m in meshes]


def test_the_quantifier_phrase_is_a_verbatim_part_of_the_gate_sentence():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.quantifier == "every"
    assert F.GATE_SPEC.unit == "mesh"
    assert F.GATE_SPEC.min_units == 3


def test_the_gate_sentence_is_the_plan_text():
    assert F.GATE == ("for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the "
                      "held-out views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1")


def test_the_spec_declares_the_plan_fields():
    assert F.GATE_SPEC.model_scored is True
    assert F.GATE_SPEC.baseline_nested is False
    assert F.GATE_SPEC.min_seeds_full == 3
    assert F.GATE_SPEC.min_views_full == 256


def test_pass_just_under_the_bound():
    assert F.GATE_SPEC.evaluate(rows(0.9999, 0.9999), expected=3).verdict == "PASS"


def test_fail_just_beyond_the_bound():
    assert F.GATE_SPEC.evaluate(rows(1.0001, 0.9999), expected=3).verdict == "FAIL"


def test_fail_when_the_ci_upper_bound_is_exactly_one():
    assert F.GATE_SPEC.evaluate(rows(0.99, 1.0), expected=3).verdict == "FAIL"


def test_fail_with_a_missing_mesh():
    result = F.GATE_SPEC.evaluate(rows(0.5, 0.6, meshes=("bunny", "dragon_res4")), expected=3)
    assert result.verdict == "FAIL"
    assert "only 2/3" in result.detail
