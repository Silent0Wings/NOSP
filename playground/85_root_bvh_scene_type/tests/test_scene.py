"""
Idea 85: mesh selection, the statistic, the gate and the fixed config. No binaries are run.
Run: pytest playground/85_root_bvh_scene_type/tests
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

import run_flow as F  # noqa: E402
import scene_core as C  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_scene_type.md"


def entry(category, uid, triangles=100):
    return {"category": category, "uid": uid, "file": f"{category}_{uid}.obj", "obj_sha256": uid * 4, "triangles": triangles}


def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "category" and s.min_units == 3 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("median_ratio_vs_singles", "<", 1.0), ("ci_upper_vs_singles", "<", 1.0)]


def test_config_is_the_declared_recipe():
    c = F.BASE
    assert (c["warmup"], c["repeats"], c["bucket"], c["bins"], c["cap_views"], c["rays"]) == (20, 50, 4, 16, 216, 64)
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["per_category"], c["order_seed"]) == (0.005, 0.0025, 8, 20261116)
    assert F.SCENES == ["architecture", "clutter", "interior"] and F.SINGLES == ["organic", "thin", "lowpoly"]
    assert (c["directions"], c["shells"], c["datagen_seed"]) == (240, "0.4,0.6,1,2,4,8", 1337)


def test_selection_skips_used_meshes_sorts_by_uid_and_reports_a_shortfall():
    manifest = [entry("clutter", "c"), entry("clutter", "a"), entry("clutter", "b"), entry("thin", "z")]
    table, short = C.select_new_meshes(manifest, {"clutter_a"}, set(), ["clutter", "thin", "interior"], 2, "m")
    assert set(table) == {"clutter_b", "clutter_c", "thin_z"}
    assert short == {"thin": 1, "interior": 2}
    assert table["clutter_b"] == {"category": "clutter", "path": "m/clutter_b.obj", "sha256": "bbbb", "triangles": 100, "uid": "b", "source": "85"}


def test_selection_ignores_manifest_order_and_takes_only_per_category():
    manifest = [entry("thin", u) for u in "dacb"]
    assert set(C.select_new_meshes(manifest, set(), set(), ["thin"], 2, "m")[0]) == {"thin_a", "thin_b"}
    assert C.select_new_meshes(manifest[::-1], set(), set(), ["thin"], 2, "m")[0] == C.select_new_meshes(manifest, set(), set(), ["thin"], 2, "m")[0]


def test_an_old_object_filed_under_another_type_stays_old():
    table, short = C.select_new_meshes([entry("thin", "a"), entry("thin", "b")], {"organic_a"}, {"a"}, ["thin"], 2, "m")
    assert set(table) == {"thin_b"} and short == {"thin": 1}


def test_row_count_problem_needs_every_mesh():
    good = {"unit": "clutter", "meshes": 8, "single_meshes": 24}
    assert F.row_count_problem([good], 8, 3) == ""
    assert "clutter" in F.row_count_problem([dict(good, meshes=7)], 8, 3)
    assert "clutter" in F.row_count_problem([dict(good, single_meshes=23)], 8, 3)


def test_type_medians_cover_each_present_type():
    scores = {f"m{i}": {"category": "thin", "ratio_vs_sah": v, "ratio_vs_plain": 1.0, "delta_pearson_r": 0.9}
              for i, v in enumerate((0.8, 0.9, 1.0))}
    assert F.type_medians(scores) == [{"type": "thin", "meshes": 3, "ratio_vs_sah": 0.9, "ratio_vs_plain": 1.0, "delta_pearson_r": 0.9}]


def test_used_names_are_idea_78s_and_none_is_selected():
    used = {e["name"] for e in F.W.load_manifest(IDEA.parent / "78_root_bvh_wider_meshes" / "configs" / "meshes.json")}
    assert len(used) == 24 and not used & set(F.TABLE)


def test_cheapest_per_category():
    table = {"a": {"category": "x", "triangles": 9}, "b": {"category": "x", "triangles": 3}, "c": {"category": "y", "triangles": 5}}
    assert C.cheapest_per_category(table, ["x", "y", "z"]) == ["b", "c"]


def draws(n, r=500, seed=3):
    return np.random.default_rng(seed).integers(0, n, size=(r, n))   # a test's own resampling positions, not a cost


def test_statistic_is_a_ratio_of_medians():
    s = C.median_ratio_statistic([0.8, 0.9, 1.0], [0.9, 1.0, 1.1, 1.2], draws(3), draws(4), 0.95)
    assert s["median_category"] == 0.9 and s["median_singles"] == 1.05 and s["ratio"] == pytest.approx(0.9 / 1.05)
    assert s["ci_lower"] <= s["ratio"] <= s["ci_upper"]


def test_statistic_with_constant_values_has_a_degenerate_ci():
    s = C.median_ratio_statistic([0.5] * 4, [1.0] * 6, draws(4), draws(6), 0.95)
    assert (s["ratio"], s["ci_lower"], s["ci_upper"]) == (0.5, 0.5, 0.5)


def test_statistic_is_nan_on_missing_or_non_finite_values():
    assert math.isnan(C.median_ratio_statistic([], [1.0], np.zeros((5, 1), int), np.zeros((5, 1), int), 0.95)["ratio"])
    assert math.isnan(C.median_ratio_statistic([float("nan")], [1.0], np.zeros((5, 1), int), np.zeros((5, 1), int), 0.95)["ci_upper"])


def test_statistic_refuses_mismatched_draws():
    with pytest.raises(ValueError):
        C.median_ratio_statistic([1.0, 2.0], [1.0], draws(3), draws(1), 0.95)
    with pytest.raises(ValueError):
        C.median_ratio_statistic([1.0], [1.0], draws(1, r=5), draws(1, r=6), 0.95)


def test_category_rows_use_only_their_own_meshes():
    scores = {f"s{i}": {"category": c, "ratio_vs_sah": 1.0} for i, c in enumerate(["organic", "thin", "lowpoly"] * 2)}
    scores.update({f"a{i}": {"category": "architecture", "ratio_vs_sah": 0.8} for i in range(3)})
    scores.update({f"c{i}": {"category": "clutter", "ratio_vs_sah": 1.1} for i in range(3)})
    scores.update({f"n{i}": {"category": "interior", "ratio_vs_sah": 0.9} for i in range(3)})
    rows = {r["unit"]: r for r in F.category_rows(scores, "ratio_vs_sah", 200, 20261109, 0.95)}
    assert list(rows) == ["architecture", "clutter", "interior"] and rows["architecture"]["single_meshes"] == 6
    assert rows["architecture"]["median_ratio_vs_singles"] == 0.8 and F.GATE_SPEC.unit_passes(rows["architecture"])
    assert not F.GATE_SPEC.unit_passes(rows["clutter"]) and rows["interior"]["ci_upper_vs_singles"] == 0.9


def test_an_empty_category_cannot_pass():
    scores = {"s": {"category": "organic", "ratio_vs_sah": 1.0}}
    assert not any(F.GATE_SPEC.unit_passes(r) for r in F.category_rows(scores, "ratio_vs_sah", 50, 1, 0.95))


def test_manifest_problem_says_what_stops_the_flow():
    assert "no manifest_sha256" in F.manifest_problem("abc", "", {})
    assert "short by 2" in F.manifest_problem("abc", "abc", {"thin": 2})
    assert F.manifest_problem("abc", "abc", {}) == ""
    with pytest.raises(Exception):
        F.manifest_problem("abc", "def", {})


def test_every_imported_file_of_another_idea_is_pinned():
    pins = F.BASE["pins"]
    for rel in ("playground/81_root_bvh_time_wider/scripts/sweep_core.py", "playground/78_root_bvh_wider_meshes/configs/meshes.json",
                "playground/78_root_bvh_wider_meshes/scripts/wider_core.py", "build-variants/x80/bin/nosp_x80_timer.exe",
                "build-variants/x75/bin/nosp_x75_root_bvh.exe", "tools/training/nosp_schema.py",
                "tools/training/dataset_preprocessor.py", "tools/training/nosp_struct_schema.py"):
        assert len(pins[rel]) == 64
