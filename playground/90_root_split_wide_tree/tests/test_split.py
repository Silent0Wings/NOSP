"""
Idea 90: the root-split-over-BVH8 flow's pure rules, its gate and its fixed config. No binaries are run.
Run: pytest playground/90_root_split_wide_tree/tests
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as F  # noqa: E402
import split_core as SP  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_split_wide_tree.md"
WIDE = IDEA.parent / "86_wide_bvh_cpu" / "configs" / "wide.json"
NINE = ("bunny", "dragon_res4", "dragon_res3", "high_depth_complexity", "ellipsoid_cluster", "suzane_lvl_1",
        "curved_torus", "elongated_diagonal", "crytek_sponza")


# -- the gate and the config ---------------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()
    assert F.GATE.startswith(F.QUANTIFIER_PHRASE)


def test_spec_is_consistent_and_says_at_least_eight_of_nine():
    s = F.GATE_SPEC
    assert s.quantifier == "at_least" and s.at_least == 8 and s.unit == "meshes"
    assert s.min_units == 9 and s.model_scored is False
    assert phrase_quantifier_class(s.quantifier_phrase) == "some"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert F.QUANTIFIER_PHRASE == ("for at least 8 of idea 72's 9 meshes (bunny, dragon_res4, dragon_res3, "
                                   "high_depth_complexity, ellipsoid_cluster, suzane_lvl_1, curved_torus, "
                                   "elongated_diagonal, crytek_sponza)")


def test_criteria_are_the_two_planned_ones():
    assert [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria] == [
        ("ratio_vs_plain8", "<", 1.0), ("ci_upper_vs_plain8", "<", 1.0)]


def test_gate_row_and_unit_decision_use_the_gated_pair_only():
    row = F.gate_row("bunny", {"ratio_vs_plain8": 0.9, "ci_upper_vs_plain8": 0.95, "ratio_vs_sah": 1.2})
    assert row == {"unit": "bunny", "ratio_vs_plain8": 0.9, "ci_upper_vs_plain8": 0.95}
    assert F.GATE_SPEC.unit_passes(row)
    assert not F.GATE_SPEC.unit_passes({**row, "ci_upper_vs_plain8": 1.0})
    assert not F.GATE_SPEC.unit_passes({**row, "ratio_vs_plain8": 1.0})


def _rows(passing: int):
    good = [{"unit": m, "ratio_vs_plain8": 0.9, "ci_upper_vs_plain8": 0.95} for m in NINE[:passing]]
    bad = [{"unit": m, "ratio_vs_plain8": 1.1, "ci_upper_vs_plain8": 1.2} for m in NINE[passing:]]
    return good + bad


def test_at_least_eight_of_nine_passes_and_seven_fails():
    assert F.GATE_SPEC.evaluate(_rows(8), expected=9).verdict == "PASS"
    assert F.GATE_SPEC.evaluate(_rows(9), expected=9).verdict == "PASS"
    assert F.GATE_SPEC.evaluate(_rows(7), expected=9).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(_rows(8)[:8], expected=9).verdict == "FAIL"  # an incomplete gate never passes


def test_config_recipe_values_are_the_planned_ones():
    c = F.CFG
    assert (c["cap_views"], c["rays"], c["bucket"], c["bins"]) == (216, 64, 4, 16)
    assert (c["ct"], c["ci"], c["warmup"], c["repeats"], c["quick_repeats"]) == (1.0, 1.2, 20, 50, 5)
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["min_free_gb"]) == (0.005, 0.0025, 5)
    assert (c["fit_predict_repeats"], c["picks_match_tolerance"]) == (3, 1e-9)
    assert c["quick_meshes"] == ["bunny"]


def test_order_seed_is_the_planned_one_and_not_idea_86s():
    assert F.CFG["order_seed"] == 20261120
    assert json.loads(WIDE.read_text(encoding="utf-8"))["order_seed"] == 20261117
    assert {u["seed"] for u in F.CFG["units"].values()} == {20261120}


def test_meshes_are_the_nine_from_idea_75_with_pinned_paths_and_counts():
    assert tuple(F.CFG["meshes"]) == NINE
    assert tuple(F.CFG["units"]) == NINE and all(u["mesh"] == m and u["rays"] == 64 for m, u in F.CFG["units"].items())
    assert F.CFG["meshes"]["bunny"]["path"] is None and F.CFG["meshes"]["bunny"]["sha256"] is None
    for name, entry in F.CFG["meshes"].items():
        assert isinstance(entry["triangles"], int) and entry["triangles"] > 0, name
        assert entry["source"] == "75", name
        if name != "bunny":
            assert len(entry["sha256"]) == 64 and entry["path"], name


def test_pins_keep_idea_86s_and_pin_the_tool_and_wide_core():
    kept = json.loads(WIDE.read_text(encoding="utf-8"))["pins"]
    assert set(kept) <= set(F.CFG["pins"])
    assert "playground/86_wide_bvh_cpu/scripts/wide_core.py" in F.CFG["pins"]
    assert "build-variants/x90/bin/nosp_x90_split_timer.exe" in F.CFG["pins"]
    for rel, digest in F.CFG["pins"].items():
        assert len(digest) == 64, rel


def test_meshes_run_cheapest_first():
    order = F.ordered_meshes(NINE)
    assert order[0] == "high_depth_complexity" and order[-1] == "crytek_sponza"
    assert F.ordered_meshes(["crytek_sponza", "bunny"]) == ["bunny", "crytek_sponza"]


def test_units_and_expected_counts():
    assert F.PARAMS.full["expected_units"] == 9 and len(F.PARAMS.full["units"]) == 9
    assert F.PARAMS.quick["expected_units"] == 1 and F.PARAMS.quick["units"] == ["bunny"]
    assert F.PARAMS.full["repeats"] == 50 and F.PARAMS.quick["repeats"] == 5


def test_the_flow_decides_only_through_the_gate():
    source = Path(F.__file__).read_text(encoding="utf-8")
    assert "ctx.decide(" not in source
    assert "ctx.decide_gate(" in source


# -- the arms, the views file and the trees ------------------------------------------------------------------------------

def test_arms_and_pairs_are_the_planned_ones():
    assert SP.ARMS == ("sah", "plain8", "plain8_b", "split8")
    assert SP.GATED_PAIR == ("split8", "plain8") and SP.AA_PAIR == ("plain8_b", "plain8")
    assert SP.REPORTED_PAIRS == (("split8", "sah"), ("plain8", "sah"))
    assert SP.CANDIDATES == 153


def test_views_text_writes_minus_one_where_the_pick_is_rejected():
    text = SP.views_text([10, 11, 12], [5, 7, 9], [False, True, False])
    assert text == "view,plane\n10,5\n11,-1\n12,9\n"
    assert SP.views_text([3], [152], [False]) == "view,plane\n3,152\n"
    with pytest.raises(ValueError):
        SP.views_text([3], [153], [False])                 # a plane outside 0..152
    with pytest.raises(ValueError):
        SP.views_text([3, 4], [1], [False, False])        # lengths differ
    with pytest.raises(ValueError):
        SP.views_text([3, 3], [1, 2], [False, False])     # a view repeats
    with pytest.raises(ValueError):
        SP.views_text([-1], [1], [False])
    with pytest.raises(ValueError):
        SP.views_text([], [], [])


def _timing_rows(views):
    rows = []
    offset = {"sah": 0.0, "plain8": 1.0, "plain8_b": 2.0, "split8": 3.0}
    for v in views:
        for arm in SP.ARMS:
            rows.append({"view": v, "arm": arm, "median_ns": 100.0 * v + offset[arm], "min_ns": 1.0,
                         "hits": 5, "mismatches": 0})
    return rows


def test_by_arm_gives_one_array_per_arm_in_view_order():
    views = [10, 11]
    s = SP.by_arm(_timing_rows(views), views, "median_ns")
    assert set(s) == set(SP.ARMS)
    assert s["sah"].tolist() == [1000.0, 1100.0]
    assert s["split8"].tolist() == [1003.0, 1103.0]
    assert SP.by_arm(_timing_rows(views), [11, 10], "median_ns")["sah"].tolist() == [1100.0, 1000.0]


def test_by_arm_refuses_missing_extra_repeated_or_unknown_rows():
    views = [10, 11]
    rows = _timing_rows(views)
    with pytest.raises(ValueError):
        SP.by_arm(rows[:-1], views, "median_ns")                                   # a missing arm
    with pytest.raises(ValueError):
        SP.by_arm(rows + [dict(rows[0])], views, "median_ns")                      # a repeated row
    with pytest.raises(ValueError):
        SP.by_arm(rows + [dict(rows[0], view=99)], views, "median_ns")             # a row not asked for
    with pytest.raises(ValueError):
        SP.by_arm([dict(r, arm="plain") if r["arm"] == "plain8" else r for r in rows], views, "median_ns")
    with pytest.raises(ValueError):
        SP.by_arm(rows, [10, 10], "median_ns")


def test_by_arm_takes_its_arm_list_and_refuses_idea_86s_arms():
    rows = [{"view": 1, "arm": "tb_bvh8", "median_ns": 5.0}, {"view": 1, "arm": "sah", "median_ns": 4.0}]
    with pytest.raises(ValueError):
        SP.by_arm(rows, [1], "median_ns")
    out = SP.by_arm(rows, [1], "median_ns", arms=("sah", "tb_bvh8"))
    assert out["tb_bvh8"].tolist() == [5.0]


def test_expected_trees_and_trees_problems():
    assert SP.expected_trees([]) == ["sah", "plain8", "plain8_b", "plain8_c"]
    assert SP.expected_trees([7, 3, 7]) == ["sah", "plain8", "plain8_b", "plain8_c",
                                            "plane3_low", "plane3_high", "plane7_low", "plane7_high"]
    trees = [{"tree": t, "bytes": 100, "build_ns": 2000.0} for t in SP.expected_trees([7])]
    assert SP.trees_problems(trees, [7]) == []
    assert SP.trees_problems(trees[:-1], [7]) != []                                # a missing tree
    assert SP.trees_problems(trees, [7, 3]) != []                                  # a plane the tool did not build
    broken = [dict(t, build_ns=None) if t["tree"] == "plane7_low" else t for t in trees]
    assert any("plane7_low" in p for p in SP.trees_problems(broken, [7]))
    empty = [dict(t, bytes=0) if t["tree"] == "sah" else t for t in trees]
    assert any("sah" in p for p in SP.trees_problems(empty, [7]))


def test_views_problems_checks_the_tool_against_the_record():
    cap = [10, 11, 12]
    picks = [5, 7, 9]
    rejected = [False, True, False]

    def row(v, plane, rej, near=0, low=3, high=4):
        return {"view": v, "plane": plane, "rejected": rej, "near_high": near, "low_triangles": low, "high_triangles": high}

    good = [row(10, 5, 0), row(11, -1, 1, 0, 0, 0), row(12, 9, 0)]
    assert SP.views_problems(good, cap, picks, rejected) == []
    flag = [row(10, 5, 0), row(11, -1, 0, 0, 0, 0), row(12, 9, 0)]
    assert any("rejected" in p for p in SP.views_problems(flag, cap, picks, rejected))
    plane = [row(10, 5, 0), row(11, -1, 1, 0, 0, 0), row(12, 8, 0)]
    assert any("plane" in p for p in SP.views_problems(plane, cap, picks, rejected))
    counted = [row(10, 5, 0), row(11, -1, 1, 0, 2, 0), row(12, 9, 0)]
    assert any("counts" in p for p in SP.views_problems(counted, cap, picks, rejected))
    order = [row(11, -1, 1, 0, 0, 0), row(10, 5, 0), row(12, 9, 0)]
    assert SP.views_problems(order, cap, picks, rejected) != []


def test_distinct_planes_and_rejected_share():
    picks = [5, 5, 7, 9, 9]
    rejected = [False, True, False, False, True]
    assert SP.distinct_planes(picks, rejected) == 3          # 5, 7, 9 are not rejected at some view
    assert SP.rejected_share(rejected) == pytest.approx(0.4)


def test_read_trees_and_views_check_their_columns(tmp_path):
    trees = tmp_path / "timing_trees.csv"
    trees.write_text("tree,bytes,build_ns\nsah,100,2000.0\nplain8,90,\n", encoding="utf-8")
    rows = SP.read_trees(trees)
    assert rows == [{"tree": "sah", "bytes": 100, "build_ns": 2000.0}, {"tree": "plain8", "bytes": 90, "build_ns": None}]
    assert SP.build_ms(rows)["sah"] == pytest.approx(0.002)
    bad = tmp_path / "bad_trees.csv"
    bad.write_text("arm,bytes,build_ns\nsah,100,2000.0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        SP.read_trees(bad)
    views = tmp_path / "timing_views.csv"
    views.write_text("view,plane,rejected,near_high,low_triangles,high_triangles\n10,5,0,1,2,3\n", encoding="utf-8")
    assert SP.read_views(views) == [{"view": 10, "plane": 5, "rejected": 0, "near_high": 1, "low_triangles": 2,
                                     "high_triangles": 3}]
    views.write_text("view,plane\n10,5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        SP.read_views(views)


# -- the A/A control and the header ----------------------------------------------------------------------------------------

def _control(ratio=1.0, lower=0.999, upper=1.001):
    return {"ratio": ratio, "ci_lower": lower, "ci_upper": upper, "half_width": 0.5 * (upper - lower)}


def test_the_aa_control_is_plain8_b_over_plain8_and_must_be_narrow_and_unbiased():
    good = {"controls": {"plain8_b": _control()}}
    assert F.control_problems("u", good, 0.005, 0.0025) == []
    wide = {"controls": {"plain8_b": _control(lower=0.99, upper=1.01)}}
    assert len(F.control_problems("u", wide, 0.005, 0.0025)) == 1
    biased = {"controls": {"plain8_b": _control(ratio=1.003, lower=1.0025, upper=1.0035)}}
    assert len(F.control_problems("u", biased, 0.005, 0.0025)) == 1


def test_header_of_a_good_run_passes_the_shared_checks():
    header = {"order": "shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, "
                       "across rounds too", "rays": "64", "warmup": "20", "repeats": "50", "bucket": "4", "bins": "16",
              "ct": "1.0", "ci": "1.2", "order_seed": "20261120", "power_start": "1", "power_end": "1",
              "allow_battery": "0", "adjacent_same_tree": "0"}
    assert F.R.header_problems(header, 20261120) == []
    assert F.W.rays_problem(header, 64) is None
    assert F.R.header_problems(dict(header, adjacent_same_tree="3"), 20261120) != []
    assert F.R.header_problems(header, 20261117) != []     # idea 86's seed is not this run's
