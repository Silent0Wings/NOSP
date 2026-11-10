"""
Idea 80: the rules that differ from idea 77's. No binaries, no datasets. Run: pytest playground/80_root_bvh_retime/tests
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import retime_core as R  # noqa: E402
import run_flow as F  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402
from pipeline import Incomplete  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_retime.md"
TOOL_SOURCE = IDEA / "cpp" / "src" / "nosp_x80_timer.cpp"

GOOD = {"ratio_vs_sah": 0.97, "ci_upper_vs_sah": 0.99, "ratio_vs_plain": 0.98, "ci_upper_vs_plain": 0.995}
HEADER = {"power_start": "1", "power_end": "1", "allow_battery": "0", "order": R.ORDER_RULE, "order_seed": "20261110",
          "adjacent_same_tree": "0"}


# -- the gate sentence and the spec ---------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    lines = [ln for ln in PLAN.read_text(encoding="utf-8").splitlines() if ln.startswith("for every mesh")]
    assert lines == [F.GATE]


def test_gate_text_names_the_new_conditions():
    for piece in ("its own copy of its tree", "never timed back to back", "two separate copies of the default SAH tree",
                  "half-width of at most 0.5 %", "ratio within 0.25 % of 1", "INCOMPLETE, recorded BLOCKED"):
        assert piece in F.GATE


def test_spec_declares_the_plans_fields():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 4 and s.model_scored is False
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [
        ("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0),
        ("ratio_vs_plain", "<", 1.0), ("ci_upper_vs_plain", "<", 1.0)]


def test_quantifier_phrase_is_consistent_with_the_gate():
    assert F.GATE.startswith(F.GATE_SPEC.quantifier_phrase)
    assert phrase_quantifier_class(F.GATE_SPEC.quantifier_phrase) == "every"
    assert spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []


def test_every_mesh_must_pass():
    four = [{"unit": m, **GOOD} for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(four).verdict == "PASS"
    four[2] = {**four[2], "ci_upper_vs_plain": 1.0}
    result = F.GATE_SPEC.evaluate(four)
    assert result.verdict == "FAIL" and result.failing_units == ("dragon_res3",)


def test_quick_and_full_parameters():
    quick = F.PARAMS.resolve(True)
    assert quick["mesh_names"] == ["bunny"] and quick["repeats"] == 5 and quick["expected_units"] == 1
    full = F.PARAMS.resolve(False)
    assert full["mesh_names"] == list(F.MESHES) and full["repeats"] == 50 and full["expected_units"] == 4


# -- the A/A rule: half-width as idea 77, and now the ratio ------------------------------------------------

@pytest.mark.parametrize("ratio", [1.0, 0.9976, 1.0024, 0.9975, 1.0025])
def test_a_ratio_within_a_quarter_percent_is_fine(ratio):
    assert R.aa_ratio_problem("bunny", ratio, 0.0025 + 1e-12) is None


@pytest.mark.parametrize("ratio", [0.997, 1.003, 0.9895, 0.994])
def test_a_ratio_further_from_one_names_the_mesh_and_blocked(ratio):
    msg = R.aa_ratio_problem("dragon_res3", ratio, 0.0025)
    assert msg is not None and "dragon_res3" in msg and "BLOCKED" in msg


@pytest.mark.parametrize("ratio", [math.nan, math.inf])
def test_a_ratio_that_is_not_finite_is_a_problem(ratio):
    assert R.aa_ratio_problem("bunny", ratio, 0.0025) is not None


def test_idea_77s_controls_would_all_have_failed():
    for ratio in (0.990425, 0.989457, 0.990773, 0.993996):
        assert R.aa_ratio_problem("m", ratio, F.CFG["aa_ratio_max"]) is not None


def aa(lower, upper, ratio):
    return {"aa_ci_lower": lower, "aa_ci_upper": upper, "aa_ratio": ratio}


def test_check_aa_raises_on_either_condition():
    F.check_aa({"bunny": aa(0.999, 1.001, 1.0)}, 0.005, 0.0025)
    with pytest.raises(Incomplete, match="crytek_sponza"):
        F.check_aa({"crytek_sponza": aa(0.98, 1.02, 1.0)}, 0.005, 0.0025)
    with pytest.raises(Incomplete, match="ratio"):
        F.check_aa({"bunny": aa(0.9885, 0.9915, 0.99)}, 0.005, 0.0025)


def test_check_aa_names_every_failing_mesh():
    scores = {"bunny": aa(0.999, 1.001, 1.0), "dragon_res4": aa(0.9885, 0.9915, 0.99), "dragon_res3": aa(0.98, 1.02, 1.0)}
    with pytest.raises(Incomplete) as caught:
        F.check_aa(scores, 0.005, 0.0025)
    assert "dragon_res4" in str(caught.value) and "dragon_res3" in str(caught.value) and "bunny" not in str(caught.value)


def test_pins_are_checked_again_when_scoring():
    source = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert source.count("verify_pinned_files()") == 3  # the definition, build and score


# -- the tool's header -----------------------------------------------------------------------------------

def test_a_correct_header_has_no_problems():
    assert R.header_problems(HEADER, 20261110) == []


@pytest.mark.parametrize("bad", [{"power_start": "0"}, {"power_end": "-1"}, {"order": "rotate"}, {"order_seed": "7"},
                                 {"adjacent_same_tree": "1"}, {"adjacent_same_tree": None}])
def test_a_wrong_header_is_a_problem(bad):
    assert R.header_problems({**HEADER, **bad}, 20261110)


def test_the_tool_writes_the_order_rule_this_flow_expects():
    text = TOOL_SOURCE.read_text(encoding="utf-8")
    assert f"# order={R.ORDER_RULE}" in text
    assert "order_seed=" in text and "# adjacent_same_tree=" in text


def test_idea_77s_header_reader_returns_the_whole_rule_and_the_seed(tmp_path):
    p = tmp_path / "timing.csv"
    p.write_text(f"# nosp_x80_timer v1\n# order={R.ORDER_RULE}\n# rays=64 order_seed=20261110\nview,arm\n", encoding="utf-8")
    header = F.T.read_header(p)
    assert header["order"] == R.ORDER_RULE and header["order_seed"] == "20261110"


# -- the recipe and the pins -----------------------------------------------------------------------------

def test_recipe_is_idea_77s_with_the_new_keys():
    c = F.CFG
    assert (c["warmup"], c["repeats"], c["rays"], c["bucket"], c["bins"]) == (20, 50, 64, 4, 16)
    assert (c["ct"], c["ci"], c["cap_views"]) == (1.0, 1.2, 216)
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["order_seed"]) == (0.005, 0.0025, 20261110)
    assert c["arms"] == list(F.T.ARMS)
    assert F.BAR.CI_RESAMPLES == 10000 and F.BAR.CI_SEED == 20261109 and F.BAR.CI_LEVEL == 0.95


def test_every_pin_matches_its_file():
    assert any("timing_core" in rel for rel in F.CFG["pins"])
    for rel, want in F.CFG["pins"].items():
        assert want and fc.sha256_file(fc.REPO / rel) == want, rel


def test_the_sah_and_control_arms_name_one_tree_in_the_arms_file():
    rows = F.T.arm_rows([3], [7])
    trees = {arm: tree for _, arm, tree in rows}
    assert trees["sah"] == trees["sah_b"] == F.T.SAH_TREE


def test_the_tool_has_no_rotation_left():
    text = TOOL_SOURCE.read_text(encoding="utf-8")
    assert "ArmAt" not in text and not re.search(r"x77", text)


def test_the_flow_passes_the_seed_to_the_tool():
    assert '"--order-seed", CFG["order_seed"]' in (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
