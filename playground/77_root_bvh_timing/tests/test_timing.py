"""
Idea 77: the pure rules of the flow. No binaries, no datasets. Run: pytest playground/77_root_bvh_timing/tests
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

import timing_core as T  # noqa: E402
import run_flow as F  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402
from pipeline import Incomplete  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_timing.md"

GOOD = {"ratio_vs_sah": 0.97, "ci_upper_vs_sah": 0.99, "ratio_vs_plain": 0.98, "ci_upper_vs_plain": 0.995}


def rows(**override):
    return [{"unit": "bunny", **GOOD, **override}]


# -- the gate sentence and the spec ---------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    lines = [ln for ln in PLAN.read_text(encoding="utf-8").splitlines() if ln.startswith("for every mesh")]
    assert lines, "the plan's gate paragraph was not found"
    assert F.GATE == lines[0]


def test_gate_text_names_every_declared_element():
    for piece in ("bunny, dragon_res4, dragon_res3, crytek_sponza", "cap_holdout", "pooled median traversal time",
                  "default SAH tree < 1", "95 % bootstrap CI over whole directions < 1", "plain bvh-index",
                  "A/A control", "half-width of at most 0.5 %", "INCOMPLETE, recorded BLOCKED"):
        assert piece in F.GATE


def test_spec_declares_the_plans_fields():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh"
    assert s.min_units == 4 and s.model_scored is False
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [
        ("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0),
        ("ratio_vs_plain", "<", 1.0), ("ci_upper_vs_plain", "<", 1.0)]


def test_quantifier_phrase_is_a_verbatim_substring_of_the_gate():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE.startswith(F.GATE_SPEC.quantifier_phrase)


def test_quantifier_phrase_states_every():
    assert phrase_quantifier_class(F.GATE_SPEC.quantifier_phrase) == "every"
    assert spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []


def test_spec_decides_the_four_named_meshes_only():
    assert set(F.MESHES) == {"bunny", "dragon_res4", "dragon_res3", "crytek_sponza"}
    assert F.ordered_meshes(F.MESHES) == ["bunny", "dragon_res4", "dragon_res3", "crytek_sponza"]


# -- pass and fail on each criterion ----------------------------------------------------------------------

def test_a_row_passes_when_all_four_criteria_hold():
    assert F.GATE_SPEC.unit_passes(rows()[0])


@pytest.mark.parametrize("bad", [
    {"ratio_vs_sah": 1.0}, {"ratio_vs_sah": 1.02},
    {"ci_upper_vs_sah": 1.0}, {"ci_upper_vs_sah": 1.01},
    {"ratio_vs_plain": 1.0}, {"ratio_vs_plain": 1.03},
    {"ci_upper_vs_plain": 1.0}, {"ci_upper_vs_plain": 1.004},
    {"ratio_vs_sah": math.nan}, {"ci_upper_vs_plain": math.nan}])
def test_a_row_fails_when_one_criterion_fails(bad):
    assert not F.GATE_SPEC.unit_passes(rows(**bad)[0])


def test_gate_passes_with_four_passing_meshes_and_fails_with_one_failing():
    four = [{"unit": m, **GOOD} for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(four).verdict == "PASS"
    four[2] = {**four[2], "ci_upper_vs_sah": 1.0}
    result = F.GATE_SPEC.evaluate(four)
    assert result.verdict == "FAIL" and result.failing_units == ("dragon_res3",)


def test_three_meshes_cannot_pass_the_full_gate():
    three = [{"unit": m, **GOOD} for m in F.MESHES[:3]]
    assert F.GATE_SPEC.evaluate(three).verdict == "FAIL"


def test_quick_run_gets_a_normal_gate_result_with_one_expected_unit():
    quick = F.PARAMS.resolve(True)
    assert quick["mesh_names"] == ["bunny"] and quick["repeats"] == 5 and quick["expected_units"] == 1
    full = F.PARAMS.resolve(False)
    assert full["mesh_names"] == list(F.MESHES) and full["repeats"] == 50 and full["expected_units"] == 4
    result = F.GATE_SPEC.evaluate(rows(), expected=1)
    assert result.verdict == "PASS" and result.total == 1
    assert F.GATE_SPEC.evaluate([], expected=1).verdict == "FAIL"


def test_gate_row_is_built_from_the_scored_ratios():
    m = {**GOOD, "aa_ratio": 1.0}
    assert T.gate_row("bunny", m) == {"unit": "bunny", **GOOD}


# -- the A/A rule ----------------------------------------------------------------------------------------

def test_aa_within_the_limit_is_fine():
    assert T.aa_problem("bunny", 0.998, 1.002, 0.005) is None
    assert T.aa_problem("bunny", 0.995, 1.005, 0.005 + 1e-12) is None


def test_aa_above_the_limit_names_the_mesh_and_blocked():
    msg = T.aa_problem("dragon_res3", 0.99, 1.01, 0.005)
    assert msg is not None and "dragon_res3" in msg and "BLOCKED" in msg


def test_aa_without_a_ci_is_a_problem():
    assert T.aa_problem("bunny", math.nan, math.nan, 0.005) is not None


def test_aa_failure_raises_incomplete_naming_the_mesh():
    with pytest.raises(Incomplete, match="crytek_sponza"):
        F.check_aa("crytek_sponza", 0.98, 1.02, 0.005)
    F.check_aa("bunny", 0.999, 1.001, 0.005)


def test_half_width():
    assert T.half_width(0.99, 1.01) == pytest.approx(0.01)
    assert math.isnan(T.half_width(math.nan, 1.0))


# -- parity and the picks check ------------------------------------------------------------------------------

def test_parity_passes_within_float32_rounding():
    recorded = np.array([100.0, 2000.0, 35.5])
    assert F.check_parity("bunny", "sah", recorded * (1 + 5e-8), recorded, 1e-6) < 1e-6


def test_parity_failure_is_step_failed():
    recorded = np.array([100.0, 2000.0, 35.5])
    off = recorded.copy()
    off[1] *= 1.01
    with pytest.raises(fc.StepFailed, match="sah"):
        F.check_parity("bunny", "sah", off, recorded, 1e-6)


def test_parity_with_a_non_finite_value_never_passes():
    recorded = np.array([1.0, 2.0])
    with pytest.raises(fc.StepFailed):
        F.check_parity("bunny", "pick", np.array([1.0, math.nan]), recorded, 1e-6)
    assert math.isnan(T.parity_error(recorded, np.array([1.0, 0.0])))


def test_picks_that_differ_from_scores_json_are_step_failed():
    F.check_picks_against_scores("bunny", {"r": 0.97}, {"r": 0.97 + 1e-12}, 1e-9)
    with pytest.raises(fc.StepFailed, match="bunny"):
        F.check_picks_against_scores("bunny", {"r": 0.97}, {"r": 0.971}, 1e-9)
    with pytest.raises(fc.StepFailed):
        F.check_picks_against_scores("bunny", {"r": math.nan}, {"r": 0.97}, 1e-9)


def test_priced_matrix_and_pick_cost_follow_idea_75():
    joined = np.array([[1.0, np.inf], [np.inf, 3.0]])
    plain = np.array([10.0, 20.0])
    priced = F.priced_matrix(joined, plain)
    assert priced.tolist() == [[1.0, 10.0], [20.0, 3.0]]
    assert F.pick_costs(joined, plain, np.array([0, 1]), np.array([1, 0])).tolist() == [10.0, 20.0]


# -- the arm order ---------------------------------------------------------------------------------------

def test_arm_order_rotates_each_round():
    assert T.arm_order(4, 0) == [0, 1, 2, 3]
    assert T.arm_order(4, 1) == [1, 2, 3, 0]
    assert T.arm_order(4, 3) == [3, 0, 1, 2]
    assert T.arm_order(4, 4) == T.arm_order(4, 0)


def test_every_round_times_each_arm_once_and_positions_balance_over_n_rounds():
    for n in (1, 2, 4, 5):
        for r in range(2 * n):
            assert sorted(T.arm_order(n, r)) == list(range(n))
        assert (T.position_counts(n, n) == 1).all()


def test_fifty_rounds_over_four_arms_are_balanced_within_one():
    counts = T.position_counts(4, 50)
    assert counts.sum(axis=1).tolist() == [50] * 4
    assert counts.max() - counts.min() <= 1


def test_arm_order_rejects_bad_input():
    with pytest.raises(ValueError):
        T.arm_order(0, 0)
    with pytest.raises(ValueError):
        T.arm_order(4, -1)


def test_header_must_declare_the_order_rule_and_ac_power():
    ok = {"power_start": "1", "power_end": "1", "allow_battery": "0", "order": T.ORDER_RULE}
    assert T.header_problems(ok) == []
    assert T.header_problems({**ok, "order": "fixed"})
    assert T.header_problems({**ok, "power_end": "0"})


# -- the arms file and the tool's CSVs -------------------------------------------------------------------------

def test_arm_rows_keep_four_arms_per_view_and_sah_twice_on_one_tree():
    rows_ = T.arm_rows([10, 11, 12], [7, 3, 7])
    assert [r[0] for r in rows_] == [11] * 4 + [10] * 4 + [12] * 4  # sorted by (plane, view)
    first = rows_[:4]
    assert [r[1] for r in first] == ["sah", "sah_b", "plain", "pick"]
    assert [r[2] for r in first] == [T.SAH_TREE, T.SAH_TREE, T.PLAIN_TREE, 3]


def test_arm_rows_refuse_a_pick_outside_the_planes():
    with pytest.raises(ValueError):
        T.arm_rows([1], [153])


def test_timing_csv_round_trip(tmp_path):
    arms = T.arm_rows([5, 6], [1, 2])
    p = tmp_path / "timing.csv"
    lines = ["# nosp_x77_timer v1", f"# order={T.ORDER_RULE}", "# power_start=1 power_end=1 allow_battery=0",
             ",".join(T.TIMING_COLUMNS)]
    for i, (v, a, t) in enumerate(arms):
        lines.append(f"{v},{a},{t},{1000 + i}.0,{990 + i}.0,{50 + i}.5,{1 if a == 'pick' and v == 6 else 0}")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert T.header_problems(T.read_header(p)) == []
    got = T.read_timing(p)
    ns = T.by_arm(got, [5, 6], "median_ns")
    assert set(ns) == set(T.ARMS) and ns["sah"].shape == (2,)
    assert T.by_arm(got, [5, 6], "rejected")["pick"].tolist() == [0.0, 1.0]
    with pytest.raises(ValueError):
        T.by_arm(got[:-1], [5, 6], "median_ns")


def test_trees_csv_and_derived_columns(tmp_path):
    p = tmp_path / "timing_trees.csv"
    p.write_text("tree,status,nodes,prims,bytes,build_ns,used\n"
                 "-2,ok,100,50,4200,3000.0,1\n-1,ok,90,50,3800,2000.0,1\n"
                 "0,rejected,0,0,0,,0\n1,ok,95,50,4000,5000.0,1\n2,ok,97,50,4100,,1\n3,ok,96,50,4050,7000.0,0\n",
                 encoding="utf-8")
    trees = T.read_trees(p)
    assert T.usable_bytes(trees) == 4000 + 4100 + 4050
    assert T.picked_bytes(trees, [1, 1, 2, 0]) == (2, 8100)
    assert T.median_build_ns(trees) == pytest.approx(6000.0)
    assert T.tree_by_id(trees, T.SAH_TREE)["bytes"] == 4200


def test_break_even_rays():
    assert T.break_even_rays(1.0e6, 100.0, 90.0) == pytest.approx(1.0e5)
    assert T.break_even_rays(1.0e6, 90.0, 100.0) == math.inf
    assert math.isnan(T.break_even_rays(None, 100.0, 90.0))


def test_pearson_and_slope():
    x = np.arange(10, dtype=float)
    r, slope = T.pearson_and_slope(x, 3.0 * x + 1.0)
    assert r == pytest.approx(1.0) and slope == pytest.approx(3.0)
    assert all(math.isnan(v) for v in T.pearson_and_slope(np.ones(5), np.arange(5.0)))
    assert all(math.isnan(v) for v in T.pearson_and_slope(x[:2], x[:2]))


# -- guards ----------------------------------------------------------------------------------------------

def test_empty_pins_end_incomplete_naming_the_digest():
    with pytest.raises(Incomplete, match="abc"):
        F.check_pins({"a.py": ""}, {"a.py": "abc"})


def test_pin_mismatch_is_step_failed_and_a_match_is_fine():
    with pytest.raises(fc.StepFailed):
        F.check_pins({"a.py": "aaa"}, {"a.py": "bbb"})
    F.check_pins({"a.py": "aaa"}, {"a.py": "aaa"})


def test_config_pins_are_sha256_hex_digests():
    import re
    assert F.CFG["pins"]
    assert all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in F.CFG["pins"].values())


def test_disk_stop_below_five_gb():
    gb = float(1024 ** 3)
    F.check_free_space(5.5 * gb, 5.0, "bunny")
    with pytest.raises(Incomplete, match="crytek_sponza"):
        F.check_free_space(4.9 * gb, 5.0, "crytek_sponza")


def test_recipe_is_the_plans():
    c = F.CFG
    assert (c["warmup"], c["repeats"], c["rays"], c["bucket"], c["bins"]) == (20, 50, 64, 4, 16)
    assert (c["ct"], c["ci"], c["cap_views"], c["aa_half_width_max"]) == (1.0, 1.2, 216, 0.005)
    assert c["arms"] == list(T.ARMS)
    assert F.BAR.CI_RESAMPLES == 10000 and F.BAR.CI_SEED == 20261109 and F.BAR.CI_LEVEL == 0.95
