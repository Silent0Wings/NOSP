"""
Idea 91: the pure rules, the gate and the fixed config. No binaries are run and no data is read.
Run: pytest playground/91_culled_buckets_wide_tree/tests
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

import culled_core as C  # noqa: E402
import run_flow as F  # noqa: E402
import gpu_core as G  # noqa: E402
from gate_spec import GateResult, phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_culled_buckets_wide_tree.md"


def _gate(ratio=0.9, ci=0.97):
    return {"ratio_vs_full8": ratio, "ci_upper_vs_full8": ci}


def _rows(passing, total=35, bad_ratio=1.2):
    """`passing` headline rows that pass, the rest fail on the ratio."""
    return [C.gate_row(f"m{i:02d}", _gate() if i < passing else _gate(ratio=bad_ratio)) for i in range(total)]


def _holes(total=35, value=0.05, over=()):
    return {f"m{i:02d}": (0.2 if f"m{i:02d}" in over else value) for i in range(total)}


# -- the gate and the spec ------------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_gate_spec_is_consistent_with_the_gate_and_at_least_31_of_35():
    s = F.GATE_SPEC
    assert s.quantifier == "at_least" and s.at_least == 31 and s.min_units == 35 and s.model_scored is True
    assert s.quantifier_phrase == "for at least 31 of idea 89's 35 gated meshes"
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "some"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_full8", "<", 1.0),
                                                                    ("ci_upper_vs_full8", "<", 1.0)]


def test_hole_spec_is_every_mesh_and_quotes_the_gate():
    h = F.HOLE_SPEC
    assert h.quantifier == "every" and h.unit == "mesh" and h.quantifier_phrase == "must hold on every mesh"
    assert spec_consistency_errors(h.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in h.criteria] == [("worst_view_hole_share", "<=", 0.10)]


def test_headline_passes_at_31_and_fails_at_30_of_35():
    assert F.GATE_SPEC.evaluate(_rows(31), expected=35).verdict == "PASS"
    assert F.GATE_SPEC.evaluate(_rows(30), expected=35).verdict == "FAIL"


def test_fewer_than_35_rows_is_a_fail_never_a_pass():
    result = F.GATE_SPEC.evaluate(_rows(35, total=34), expected=35)
    assert result.verdict == "FAIL" and "34/35" in result.detail


def test_gate_row_passes_only_below_one_on_both_criteria():
    assert F.GATE_SPEC.unit_passes(C.gate_row("bunny", _gate(0.9, 0.97)))
    assert not F.GATE_SPEC.unit_passes(C.gate_row("bunny", _gate(0.9, 1.0)))
    assert not F.GATE_SPEC.unit_passes(C.gate_row("bunny", _gate(float("nan"), 0.9)))


# -- the config and the parameters -----------------------------------------------------------------------------------

def test_config_values_are_the_plans():
    c = F.CFG
    assert c["order_seed"] == 20261121
    assert (c["rays"], c["bucket"], c["bins"], c["ct"], c["ci"]) == (64, 4, 16, 1.0, 1.2)
    assert (c["warmup"], c["repeats"], c["quick_repeats"]) == (20, 50, 5)
    assert (c["aa_half_width_max"], c["aa_ratio_max"]) == (0.005, 0.0025)
    assert (c["at_least"], c["expected_units"], c["hole_limit"]) == (31, 35, 0.10)
    assert c["seeds"] == [1337, 2024, 7] and c["quick_seeds"] == [1337]
    assert c["source_output"] == "playground/_output/89_view_culled_closed_meshes/full"
    assert c["allow_battery"] is False
    assert F.GATE_SPEC.at_least == c["at_least"] and F.GATE_SPEC.min_units == c["expected_units"]


def test_params_full_and_quick():
    full = F.PARAMS.resolve(False)
    quick = F.PARAMS.resolve(True)
    assert full["repeats"] == 50 and full["seeds"] == [1337, 2024, 7] and full["first_only"] is False
    assert full["expected_units"] == 35
    assert quick["repeats"] == 5 and quick["seeds"] == [1337] and quick["first_only"] is True
    assert quick["expected_units"] == 1


def test_pins_name_the_tool_idea_86_and_idea_87():
    pins = F.CFG["pins"]
    assert len(pins[F.CFG["tool"]]) == 64
    for rel in ("playground/86_wide_bvh_cpu/scripts/wide_core.py", "playground/86_wide_bvh_cpu/cpp/src/x86_tinybvh.cpp",
                "playground/86_wide_bvh_cpu/cpp/src/x86_tinybvh.hpp", "playground/87_gpu_draw_culled_buckets/scripts/gpu_core.py",
                "playground/87_gpu_draw_culled_buckets/scripts/run_flow.py"):
        assert len(pins[rel]) == 64


def test_no_random_draws_outside_the_bootstrap():
    for path in (IDEA / "scripts" / "culled_core.py",):
        assert "random" not in path.read_text(encoding="utf-8")


# -- the arms and the readers ----------------------------------------------------------------------------------------

def test_arm_names_are_the_fixed_arms_then_one_net_per_seed():
    assert C.arm_names([1337, 2024, 7]) == ["full8", "full8_b", "back8", "net8_seed1337", "net8_seed2024", "net8_seed7"]


def test_read_time_csv_skips_hash_lines_and_types_the_rows(tmp_path):
    path = tmp_path / "run_time.csv"
    path.write_text("# power_start=1 power_end=1\n# order_seed=20261121\n"
                    "view,entry,arm,kept_triangles,median_ns,min_ns,hits\n"
                    "5,-1,full8,4968,1000.5,990,4096\n5,3,back8,120,800,790,4000\n", encoding="utf-8")
    rows = C.read_time_csv(path)
    assert rows[0] == {"view": 5, "entry": -1, "arm": "full8", "kept_triangles": 4968, "median_ns": 1000.5,
                       "min_ns": 990.0, "hits": 4096}
    assert rows[1]["entry"] == 3 and rows[1]["hits"] == 4000


def test_readers_refuse_a_wrong_column_list(tmp_path):
    bad = tmp_path / "bad_time.csv"
    bad.write_text("view,arm,median_ns\n1,full8,5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        C.read_time_csv(bad)
    check = tmp_path / "check.csv"
    check.write_text("view,mismatches\n1,0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        C.read_check_csv(check)


def test_read_trees_csv_keeps_an_empty_build_time_as_none(tmp_path):
    path = tmp_path / "trees.csv"
    path.write_text("entry,arm,kept_triangles,bytes,build_ns\n-1,full8,4968,90000,\n3,back8,120,4000,250000.0\n",
                    encoding="utf-8")
    trees = C.read_trees_csv(path)
    assert trees[0]["build_ns"] is None and trees[1]["build_ns"] == 250000.0 and trees[1]["bytes"] == 4000


# -- worst seed and the CI rule ---------------------------------------------------------------------------------------

def test_worst_seed_takes_the_highest_ratio_and_the_highest_ci_upper_per_key():
    per_seed = [{"ratio_vs_full8": 0.80, "ci_upper_vs_full8": 0.99},
                {"ratio_vs_full8": 0.92, "ci_upper_vs_full8": 0.97},
                {"ratio_vs_full8": 0.85, "ci_upper_vs_full8": 1.02}]
    worst = G.worst_of_seeds(per_seed, F.ROW_KEYS)
    assert worst == {"ratio_vs_full8": 0.92, "ci_upper_vs_full8": 1.02}
    assert not F.GATE_SPEC.unit_passes(C.gate_row("m", worst))


def test_worst_seed_is_nan_when_a_seed_has_no_value():
    assert math.isnan(G.worst_of_seeds([{"ratio_vs_full8": 0.5}, {"ratio_vs_full8": float("nan")}],
                                       ["ratio_vs_full8"])["ratio_vs_full8"])


def test_a_pooled_ratio_on_identical_arms_is_one_with_zero_half_width():
    directions = np.array([0, 1, 2, 3])
    views = [0, 1, 2, 3]
    rows = []
    for v in views:
        rows += [{"view": v, "entry": -1, "arm": "full8", "kept_triangles": 100, "median_ns": 100.0 + v, "min_ns": 1.0,
                  "hits": 10},
                 {"view": v, "entry": -1, "arm": "full8_b", "kept_triangles": 100, "median_ns": 100.0 + v, "min_ns": 1.0,
                  "hits": 10},
                 {"view": v, "entry": 2, "arm": "back8", "kept_triangles": 50, "median_ns": 60.0 + v, "min_ns": 1.0,
                  "hits": 10},
                 {"view": v, "entry": 2, "arm": "net8_seed1337", "kept_triangles": 50, "median_ns": 50.0 + v,
                  "min_ns": 1.0, "hits": 10}]
    s = F.score_mesh("toy", rows, views, directions, [1337], 0.005, 0.0025)
    assert s["control_problems"] == [] and s["control"]["ratio"] == pytest.approx(1.0)
    assert s["control"]["half_width"] == pytest.approx(0.0)
    assert s["gate"]["ratio_vs_full8"] < 1.0 and s["full_served_views"] == 0


# -- hole shares and the strict hole limit -------------------------------------------------------------------------------

def test_hole_shares_read_idea_89s_per_seed_records():
    per_seed = [{"seed": 1337, "gate": {"worst_view_hole_share": 0.14}},
                {"seed": 2024, "gate": {"worst_view_hole_share": 0.09}},
                {"seed": 7, "gate": {"worst_view_hole_share": 0.02}}]
    shares = C.hole_shares(per_seed)
    assert shares == {"1337": 0.14, "2024": 0.09, "7": 0.02}


def test_worst_hole_share_is_the_largest_seed_and_nan_when_a_seed_is_missing():
    shares = {"1337": 0.04, "2024": 0.09, "7": 0.02}
    assert C.worst_hole_share(shares, [1337, 2024, 7]) == pytest.approx(0.09)
    assert math.isnan(C.worst_hole_share({"1337": 0.04}, [1337, 2024]))
    assert math.isnan(C.worst_hole_share({"1337": float("nan")}, [1337]))


def test_hole_violators_are_strictly_above_the_limit_and_unrecorded_shares_count():
    holes = {"a": 0.10, "b": 0.1000001, "c": 0.05, "d": float("nan")}
    assert C.hole_violators(holes, 0.10) == ["b", "d"]


def test_the_strict_rule_fails_a_passing_headline_when_one_mesh_breaks_the_hole_limit():
    headline = F.GATE_SPEC.evaluate(_rows(35), expected=35)
    assert headline.verdict == "PASS"
    holes = _holes(over=("m07",))
    hole = F.HOLE_SPEC.evaluate([{"unit": m, "worst_view_hole_share": v} for m, v in holes.items()], expected=35)
    violators = C.hole_violators(holes, 0.10)
    assert violators == ["m07"] and hole.verdict == "FAIL"
    final = C.combine_gate(headline, hole, violators, 0.10)
    assert final.verdict == "FAIL" and final.passed == 35 and final.total == 35
    assert "m07" in final.detail and "strict reading" in final.detail


def test_no_violator_keeps_the_headline_decision():
    headline = F.GATE_SPEC.evaluate(_rows(31), expected=35)
    hole = F.HOLE_SPEC.evaluate([{"unit": m, "worst_view_hole_share": v} for m, v in _holes().items()], expected=35)
    assert C.combine_gate(headline, hole, [], 0.10) is headline


def test_the_other_reading_counts_the_hole_limit_as_one_failing_unit():
    rows = _rows(31)
    holes = _holes(over=("m03",))
    other_rows = [{**r, "worst_view_hole_share": holes[r["unit"]]} for r in rows]
    other = F.OTHER_SPEC.evaluate(other_rows, expected=35)
    assert other.passed == 30 and other.verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(rows, expected=35).verdict == "PASS"


def test_a_row_without_a_ratio_fails_its_unit():
    rows = _rows(31)
    rows[0] = C.gate_row("m00", {"ratio_vs_full8": math.nan, "ci_upper_vs_full8": math.nan})
    result = F.GATE_SPEC.evaluate(rows, expected=35)
    assert result.passed == 30 and result.verdict == "FAIL"


def test_combine_gate_fails_on_a_hole_rule_that_itself_failed_with_no_named_mesh():
    headline = GateResult("PASS", 35, 35, "headline text")
    hole = GateResult("FAIL", 0, 34, "only 34/35 mesh rows measured")
    final = C.combine_gate(headline, hole, [], 0.10)
    assert final.verdict == "FAIL" and "none named" in final.detail


# -- correctness, header and tool arguments -----------------------------------------------------------------------------

def test_mismatch_rule_allows_one_ray_per_view_and_a_share_of_the_rays():
    views = list(range(10))  # 1e-4 of 10 views of 4096 rays allows 4.1 rays
    one = [{"view": v, "full8_mismatches": 1 if v == 4 else 0} for v in views]
    assert C.mismatch_problems(one, views, 64 * 64) == []
    two = [{"view": v, "full8_mismatches": 2 if v == 4 else 0} for v in views]
    assert any("view 4" in p for p in C.mismatch_problems(two, views, 64 * 64))
    five = [{"view": v, "full8_mismatches": 1 if v < 5 else 0} for v in views]
    assert any("full8 differs" in p for p in C.mismatch_problems(five, views, 64 * 64))


def test_mismatch_rule_refuses_a_check_file_for_other_views():
    assert any("exactly the timed views" in p for p in C.mismatch_problems(
        [{"view": 4, "full8_mismatches": 0}], [4, 9], 64 * 64))


def test_count_problems_name_warmup_and_repeats():
    assert C.count_problems({"warmup": "20", "repeats": "50"}, warmup=20, repeats=50) == []
    assert len(C.count_problems({"warmup": "20", "repeats": "5"}, warmup=20, repeats=50)) == 1
    assert len(C.count_problems({}, warmup=20, repeats=50)) == 2


def test_tool_arguments_are_in_the_plans_form_with_rays_and_no_window():
    args = C.tool_arguments(rig_centre=[1, 2, 3], distances=[2, 4, 8], directions=32, max_group=64, margin=0.01,
                            poses="p.csv", view_rows="rows.txt", out="out/run", rays=64, fovy=0.5, bucket=4,
                            bins=16, ct=1.0, ci=1.2, warmup=20, repeats=50, order_seed=20261121,
                            arms=["--arm", "back8=backface", "--arm", "net8_seed7=net:m.mask"])
    pairs = dict(zip(args[::2], args[1::2]))
    assert pairs["--target"] == "1,2,3" and pairs["--shell-distances"] == "2,4,8"
    assert pairs["--rays"] == "64" and pairs["--bucket"] == "4" and pairs["--bins"] == "16"
    assert pairs["--order-seed"] == "20261121" and pairs["--repeats"] == "50"
    assert "--width" not in args and "--height" not in args and "--allow-battery" not in args
    assert args[-4:] == ["--arm", "back8=backface", "--arm", "net8_seed7=net:m.mask"]


def test_tool_arguments_add_allow_battery_only_when_asked():
    base = dict(rig_centre=[0, 0, 0], distances=[1, 2, 3], directions=32, max_group=64, margin=0.01, poses="p",
                view_rows="r", out="o", rays=64, fovy=0.5, bucket=4, bins=16, ct=1.0, ci=1.2, warmup=20, repeats=5,
                order_seed=1, arms=[])
    assert C.tool_arguments(**base, allow_battery=True)[-1] == "--allow-battery"
    assert "--allow-battery" not in C.tool_arguments(**base)


def test_config_mismatches_against_idea_79_include_the_bucket_and_rays():
    theirs = {"directions": 32, "margin": 0.01, "rays": 64, "bucket": 4, "bins": 16, "ct": 1.0, "ci": 1.2,
              "far_shell_indices": [3, 4, 5], "seeds": [1337, 2024, 7], "max_group": 64}
    assert G.config_mismatches(dict(theirs), theirs, list(C.GEOMETRY_CHECK)) == []
    assert len(G.config_mismatches({**theirs, "bucket": 8}, theirs, list(C.GEOMETRY_CHECK))) == 1
    assert len(G.config_mismatches({**theirs, "rays": 32}, theirs, list(C.GEOMETRY_CHECK))) == 1
