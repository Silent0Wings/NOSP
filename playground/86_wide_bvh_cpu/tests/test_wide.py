"""
Idea 86: the wide-BVH flow's pure rules, its gate and its fixed config. No binaries are run.
Run: pytest playground/86_wide_bvh_cpu/tests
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
import wide_core as W  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_wide_bvh_cpu.md"
TWINS = IDEA.parents[1] / "playground" / "84_root_bvh_low_ray_twins" / "configs" / "twins.json"
NINE = ("bunny", "dragon_res4", "dragon_res3", "high_depth_complexity", "ellipsoid_cluster", "suzane_lvl_1",
        "curved_torus", "elongated_diagonal", "crytek_sponza")
VIEWS = [10, 11]


# -- the gate and the config ---------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_nine_meshes():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 9 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0)]
    assert F.QUANTIFIER_PHRASE == ("for every mesh (bunny, dragon_res4, dragon_res3, high_depth_complexity, "
                                   "ellipsoid_cluster, suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza)")


def test_config_recipe_values_are_the_planned_ones():
    c = F.CFG
    assert (c["cap_views"], c["rays"], c["bucket"], c["bins"]) == (216, 64, 4, 16)
    assert (c["ct"], c["ci"], c["warmup"], c["repeats"], c["quick_repeats"]) == (1.0, 1.2, 20, 50, 5)
    assert c["order_seed"] == 20261117
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["min_free_gb"]) == (0.005, 0.0025, 5)
    assert c["quick_meshes"] == ["bunny"]


def test_meshes_are_the_nine_with_pinned_paths_and_counts():
    assert tuple(F.CFG["meshes"]) == NINE
    assert F.CFG["meshes"]["bunny"]["path"] is None and F.CFG["meshes"]["bunny"]["sha256"] is None
    for name, entry in F.CFG["meshes"].items():
        assert isinstance(entry["triangles"], int) and entry["triangles"] > 0, name
        if name != "bunny":
            assert len(entry["sha256"]) == 64 and entry["path"], name


def test_pins_are_idea_84s_without_idea_80s_tool():
    # idea 80's tool is not run here, so its pin was dropped after the audit (2026-11-10)
    twins = dict(json.loads(TWINS.read_text(encoding="utf-8"))["pins"])
    twins.pop("build-variants/x80/bin/nosp_x80_timer.exe")
    assert F.CFG["pins"] == twins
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


# -- the arms, the view rows and their reading --------------------------------------------------------------------

def test_arms_and_reported_pairs_are_the_planned_ones():
    assert W.ARMS == ("sah", "sah_b", "plain", "tb_bvh", "tb_bvh8")
    assert W.GATED_PAIR == ("tb_bvh8", "sah") and W.AA_PAIR == ("sah_b", "sah")
    assert W.REPORTED_PAIRS == (("tb_bvh8", "tb_bvh"), ("tb_bvh", "sah"), ("tb_bvh8", "plain"), ("plain", "sah"))


def test_view_rows_text_refuses_empty_repeated_and_negative_rows():
    assert W.view_rows_text([3, 1]) == "3\n1\n"
    with pytest.raises(ValueError):
        W.view_rows_text([])
    with pytest.raises(ValueError):
        W.view_rows_text([2, 2])
    with pytest.raises(ValueError):
        W.view_rows_text([-1])


def _timing_rows(views):
    rows = []
    offset = {"sah": 0.0, "sah_b": 1.0, "plain": 2.0, "tb_bvh": 3.0, "tb_bvh8": 4.0}
    for v in views:
        for arm in W.ARMS:
            rows.append({"view": v, "arm": arm, "median_ns": 100.0 * v + offset[arm], "min_ns": 1.0,
                         "hits": 5, "mismatches": 0})
    return rows


def test_by_arm_gives_one_array_per_arm_in_view_order():
    s = W.by_arm(_timing_rows(VIEWS), VIEWS, "median_ns")
    assert set(s) == set(W.ARMS)
    assert s["sah"].tolist() == [1000.0, 1100.0]
    assert s["tb_bvh8"].tolist() == [1004.0, 1104.0]
    assert W.by_arm(_timing_rows(VIEWS), [11, 10], "median_ns")["sah"].tolist() == [1100.0, 1000.0]


def test_by_arm_refuses_missing_extra_repeated_or_unknown_rows():
    rows = _timing_rows(VIEWS)
    with pytest.raises(ValueError):
        W.by_arm(rows[:-1], VIEWS, "median_ns")
    with pytest.raises(ValueError):
        W.by_arm(rows + [dict(rows[0])], VIEWS, "median_ns")
    with pytest.raises(ValueError):
        W.by_arm(rows + [dict(rows[0], view=99)], VIEWS, "median_ns")
    with pytest.raises(ValueError):
        W.by_arm([dict(r, arm="tb_bvh4") if r["arm"] == "plain" else r for r in rows], VIEWS, "median_ns")
    with pytest.raises(ValueError):
        W.by_arm(rows, [10, 10], "median_ns")


def test_read_timing_checks_the_columns(tmp_path):
    good = tmp_path / "timing.csv"
    good.write_text("# nosp_x86_wide_timer v1\n# rays=64\nview,arm,median_ns,min_ns,hits,mismatches\n"
                    "10,sah,100.5,99.0,5,0\n", encoding="utf-8")
    rows = W.read_timing(good)
    assert rows == [{"view": 10, "arm": "sah", "median_ns": 100.5, "min_ns": 99.0, "hits": 5, "mismatches": 0}]
    bad = tmp_path / "bad.csv"
    bad.write_text("view,arm,median_ns,min_ns,hits\n10,sah,1,1,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        W.read_timing(bad)


def test_read_trees_and_its_problems(tmp_path):
    path = tmp_path / "timing_trees.csv"
    path.write_text("arm,bytes,build_ns\nsah,100,2000.0\nsah_b,100,2000.0\nplain,90,1500.0\n"
                    "tb_bvh,80,900.0\ntb_bvh8,120,1200.0\n", encoding="utf-8")
    trees = W.read_trees(path)
    assert [t["arm"] for t in trees] == ["sah", "sah_b", "plain", "tb_bvh", "tb_bvh8"]
    assert W.trees_problems(trees) == []
    assert W.build_ms(trees)["sah_b"] == pytest.approx(0.002)
    broken = [dict(t, build_ns=None) if t["arm"] == "tb_bvh" else t for t in trees]
    assert any("tb_bvh" in p for p in W.trees_problems(broken))
    assert W.trees_problems(trees[:4]) != []  # a missing arm


# -- the header, the correctness rule and the A/A control ----------------------------------------------------------

def test_header_of_a_good_run_passes_idea_80s_checks(tmp_path):
    path = tmp_path / "timing.csv"
    path.write_text("# nosp_x86_wide_timer v1\n"
                    "# order=shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, "
                    "across rounds too\n"
                    "# rays=64 warmup=20 repeats=50 bucket=4 bins=16 ct=1.0 ci=1.2 order_seed=20261117\n"
                    "# power_start=1 power_end=1 allow_battery=0\n"
                    "# adjacent_same_tree=0\n# seconds=12.5\n", encoding="utf-8")
    header = W.read_header(path)
    assert F.R.header_problems(header, 20261117) == []
    assert W.rays_problem(header, 64) is None
    assert W.rays_problem(header, 32) is not None
    bad = dict(header, adjacent_same_tree="3")
    assert any("adjacent" in p for p in F.R.header_problems(bad, 20261117))


def test_mismatch_rule_allows_rare_single_rays_only():
    clean = [{"view": v, "arm": a, "mismatches": 0} for v in range(216) for a in W.ARMS]
    assert W.mismatch_problems(clean, 4096) == [] and W.sah_is_clean(clean) == []
    one = [dict(r, mismatches=1) if (r["view"] == 5 and r["arm"] == "tb_bvh8") else dict(r) for r in clean]
    assert W.mismatch_problems(one, 4096) == [] and W.mismatch_counts(one)["tb_bvh8"] == 1
    two_in_a_view = [dict(r, mismatches=2) if (r["view"] == 5 and r["arm"] == "tb_bvh8") else dict(r) for r in clean]
    assert len(W.mismatch_problems(two_in_a_view, 4096)) == 1
    many = [dict(r, mismatches=1) if r["arm"] == "tb_bvh8" and r["view"] < 100 else dict(r) for r in clean]
    assert any("arm tb_bvh8" in p for p in W.mismatch_problems(many, 4096))   # 100 > 1e-4 x 216 x 4096 = 88.5
    broken_ref = [dict(r) for r in clean]
    broken_ref[0]["mismatches"] = 1
    assert len(W.sah_is_clean(broken_ref)) == 1


def _control(ratio=1.0, lower=0.999, upper=1.001):
    return {"ratio": ratio, "ci_lower": lower, "ci_upper": upper, "half_width": 0.5 * (upper - lower)}


def test_the_aa_control_must_be_narrow_and_unbiased():
    good = {"controls": {"sah_b": _control()}}
    assert F.control_problems("u", good, 0.005, 0.0025) == []
    wide = {"controls": {"sah_b": _control(lower=0.99, upper=1.01)}}
    assert len(F.control_problems("u", wide, 0.005, 0.0025)) == 1
    biased = {"controls": {"sah_b": _control(ratio=1.003, lower=1.0025, upper=1.0035)}}
    assert len(F.control_problems("u", biased, 0.005, 0.0025)) == 1


def test_gate_row_is_the_wide_tree_against_the_sah_only():
    row = F.gate_row("bunny", {"ratio_vs_sah": 0.9, "ci_upper_vs_sah": 0.95, "ratio_vs_plain": 1.2})
    assert row == {"unit": "bunny", "ratio_vs_sah": 0.9, "ci_upper_vs_sah": 0.95}
    assert F.GATE_SPEC.unit_passes(row)
    assert not F.GATE_SPEC.unit_passes({**row, "ci_upper_vs_sah": 1.0})
    assert not F.GATE_SPEC.unit_passes({**row, "ratio_vs_sah": 1.0})


def test_every_pinned_file_has_a_full_digest():
    for rel, digest in F.CFG["pins"].items():
        assert len(digest) == 64, rel
