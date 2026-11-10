"""
Idea 82: its gate and its fixed runs. The shared rules are tested in idea 81.
Run: pytest playground/82_root_bvh_time_robust/tests
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as F  # noqa: E402
import sweep_core as S  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_timing_sweep.md"


def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "configuration" and s.min_units == 20 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [c.metric for c in s.criteria] == ["ratio_vs_sah", "ci_upper_vs_sah", "ratio_vs_plain", "ci_upper_vs_plain"]


def test_the_runs_are_the_plans_twenty():
    units = F.CFG["units"]
    assert len(units) == 20 and set(F.CFG["meshes"]) == {"bunny", "dragon_res4", "dragon_res3", "crytek_sponza"}
    for mesh in F.CFG["meshes"]:
        got = {(units[f"{mesh}__{s}"]["rays"], units[f"{mesh}__{s}"]["seed"]) for s in ("seed1", "seed2", "seed3", "rays32", "rays128")}
        assert got == {(64, 20261111), (64, 20261112), (64, 20261113), (32, 20261110), (128, 20261110)}


def test_no_run_repeats_idea_80s_setting():
    assert not any(u["rays"] == 64 and u["seed"] == 20261110 for u in F.CFG["units"].values())


def test_pins_are_filled_and_include_the_shared_stages():
    assert any("sweep_core" in rel for rel in F.CFG["pins"])
    S.check_pins(F.CFG["pins"])


def test_quick_and_full_parameters():
    assert F.PARAMS.resolve(True)["units"] == ["bunny__rays32"] and F.PARAMS.resolve(True)["repeats"] == 5
    assert len(F.PARAMS.resolve(False)["units"]) == 20 and F.PARAMS.resolve(False)["expected_units"] == 20
