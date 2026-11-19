"""
Idea 78: small tests, no binaries and no data. Every array here is a test fixture and never reaches a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/78_root_bvh_wider_meshes/tests -p no:cacheprovider

The gate sentence, the gate spec and the five criteria are checked against the plan's text. The scene generator (with
a synthetic stand-in for the bunny), the OBJ reader, the fixed-plane arms, the held-out guard, the missing-file rule and
the category roll-up are checked on synthetic arrays.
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

import wider_core as W  # noqa: E402
import run_flow as F  # noqa: E402

PLAN_GATE = ("for every mesh measured, at least 20 meshes, on the held-out unseen directions (cap_holdout): pooled cost / "
             "pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost "
             "below more than half of the measured panel members, and pooled cost below both bvh-index and the better of "
             "the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each "
             "chosen on training views only), on the same views and rays.")

GOOD = {"ratio_vs_sah": 0.9, "ci_upper": 0.95, "panel_beaten_fraction": 0.75, "ratio_vs_bvh_index": 0.97,
        "ratio_vs_best_fixed": 0.98}


def rows(n: int = 20, **override):
    return [{"unit": f"m{i}", **{**GOOD, **override}} for i in range(n)]


def stand_in_bunny():
    """A tetrahedron, offset from the origin, standing in for the bunny (its real file is never read here).
    Its bbox is 2 x 2 x 2, so D = 2 sqrt(3)."""
    v = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, 0, 2]], np.float64) + np.array([5.0, 7.0, -3.0])
    f = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]], np.int64)
    return v, f


# -- the gate: sentence, spec, criteria -----------------------------------------------------------

def test_gate_sentence_is_the_plan_sentence_verbatim():
    assert F.GATE == PLAN_GATE


def test_quantifier_phrase_is_quoted_from_the_gate():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.quantifier_phrase == "for every mesh measured"


def test_spec_is_every_mesh_with_twenty_units_and_no_model():
    spec = F.GATE_SPEC
    assert (spec.quantifier, spec.unit, spec.min_units, spec.model_scored) == ("every", "mesh", 20, False)


def test_spec_agrees_with_the_gate_sentence():
    from gate_spec import spec_consistency_errors  # type: ignore
    assert spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []


def test_five_criteria_in_plan_order():
    got = [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria]
    assert got == [("ratio_vs_sah", "<", 1.0), ("ci_upper", "<", 1.0), ("panel_beaten_fraction", ">", 0.5),
                   ("ratio_vs_bvh_index", "<", 1.0), ("ratio_vs_best_fixed", "<", 1.0)]


def test_interleaved_is_not_a_criterion():
    assert all("interleaved" not in c.metric for c in F.GATE_SPEC.criteria)


def test_every_criterion_on_its_own_decides_the_unit():
    for metric, bad in (("ratio_vs_sah", 1.0), ("ci_upper", 1.0), ("panel_beaten_fraction", 0.5),
                        ("ratio_vs_bvh_index", 1.0), ("ratio_vs_best_fixed", 1.0)):
        assert F.GATE_SPEC.unit_passes({"unit": "x", **GOOD}), metric
        assert not F.GATE_SPEC.unit_passes({"unit": "x", **GOOD, metric: bad}), metric


def test_nan_never_satisfies_a_criterion():
    assert not F.GATE_SPEC.unit_passes({"unit": "x", **GOOD, "ratio_vs_best_fixed": math.nan})


def test_gate_passes_with_twenty_good_meshes_and_fails_with_nineteen():
    assert F.GATE_SPEC.evaluate(rows(20)).verdict == "PASS"
    assert F.GATE_SPEC.evaluate(rows(19)).verdict == "FAIL"


def test_one_bad_mesh_fails_the_every_quantifier():
    data = rows(20)
    data[7]["ratio_vs_best_fixed"] = 1.01
    result = F.GATE_SPEC.evaluate(data)
    assert result.verdict == "FAIL" and result.failing_units == ("m7",)


def test_quick_mode_expects_three_units():
    assert F.GATE_SPEC.evaluate(rows(3), expected=3).verdict == "PASS"


# -- mesh set, order, budget, missing files -------------------------------------------------------

def test_mesh_set_is_24_manifest_meshes_and_the_scene():
    assert len(F.MANIFEST) == 24
    assert len(F.ALL_MESHES) == 25
    assert F.SCENE in F.ALL_MESHES
    assert len(set(F.ALL_MESHES)) == 25


def test_ordering_is_cheapest_first_and_stable():
    table = {"b": {"triangles": 5}, "a": {"triangles": 5}, "c": {"triangles": 1}}
    assert W.ordered_mesh_names(table) == ["c", "b", "a"]


def test_quick_mode_takes_the_three_cheapest_of_a_table():
    table = {e["name"]: {"triangles": int(e["triangles"])} for e in F.MANIFEST}
    table[F.SCENE] = {"triangles": 900000}
    quick = W.quick_mesh_names(table, 3)
    assert len(quick) == 3
    assert quick == sorted(table, key=lambda m: table[m]["triangles"])[:3]


def test_mesh_table_rejects_a_duplicate_and_a_scene_name_clash():
    entry = {"name": "m", "category": "lowpoly", "path": "p", "sha256": "0", "triangles": 3}
    scene = {"name": "s", "path": "q", "sha256": "1", "triangles": 808}
    with pytest.raises(ValueError):
        W.mesh_table([entry, entry], scene)
    with pytest.raises(ValueError):
        W.mesh_table([entry], {**scene, "name": "m"})
    table = W.mesh_table([entry], scene)
    assert table["s"]["category"] == "generated" and table["m"]["triangles"] == 3


def test_missing_files_are_incomplete_not_a_fail():
    skipped = [{"mesh": "a", "reason": "mesh file not present: external/x/a.obj"}]
    message = W.missing_files_problem(2, 3, skipped)
    assert message is not None and "external/x/a.obj" in message and "2 of 3" in message
    assert W.missing_files_problem(3, 3, skipped) is None           # enough meshes measured
    assert W.missing_files_problem(2, 3, [{"mesh": "a", "reason": "projected 9000 s"}]) is None


def test_disk_problem_names_the_free_gb():
    assert W.disk_problem(4 * 1024 ** 3, 5, "m") is not None
    assert "4.00 GB" in W.disk_problem(4 * 1024 ** 3, 5, "m")
    assert W.disk_problem(6 * 1024 ** 3, 5, "m") is None


def test_projection_scales_each_component_from_its_basis():
    previous = {"mesh": "a", "triangles": 1000, "tool_seconds": 10.0, "panel_seconds": 20.0}
    generated = {"mesh": "g", "triangles": 500, "datagen_seconds": 5.0}
    p = W.project_mesh_seconds(previous, generated, 2000)
    assert p["tool_seconds"] == pytest.approx(20.0)
    assert p["panel_seconds"] == pytest.approx(40.0)
    assert p["datagen_seconds"] == pytest.approx(20.0)
    assert p["total"] == pytest.approx(80.0)


def test_projection_without_a_generated_basis_is_zero_datagen_and_says_so():
    previous = {"mesh": "a", "triangles": 1000, "tool_seconds": 10.0, "panel_seconds": 20.0}
    p = W.project_mesh_seconds(previous, None, 1000)
    assert p["datagen_seconds"] == 0.0 and p["datagen_basis_mesh"] is None
    assert "0 s" in p["datagen_note"]


def test_no_projection_without_a_previous_mesh_and_skip_above_the_limit():
    assert W.project_mesh_seconds(None, None, 10) is None
    assert not W.over_budget(None, 7200)
    p = W.project_mesh_seconds({"mesh": "a", "triangles": 10, "tool_seconds": 9000.0, "panel_seconds": 0.0}, None, 10)
    assert W.over_budget(p, 7200)
    record = W.skip_record("big", 100, p, 7200)
    assert record["mesh"] == "big" and "exceeds 7200" in record["reason"]


def test_dataset_tag_carries_eight_digits_of_the_sha():
    tag = W.dataset_tag("m", 240, 64, 1337, "0.4,0.6,1,2,4,8", "abcdef0123456789")
    assert tag.startswith("m_abcdef01_") and "shells0.4-0.6-1-2-4-8" in tag


# -- the uneven-detail scene (the bunny is inside it) ----------------------------------------------

def test_scene_contains_the_bunny_after_the_shell_triangles():
    bv, bf = stand_in_bunny()
    v, f, d = W.generate_scene(bv, bf)
    assert d == pytest.approx(2.0 * math.sqrt(3.0))
    assert W.SHELL_TRIANGLES == 808
    assert f.shape == (808 + len(bf), 3)
    assert v.shape == (21 * 21 + 4 * 4 + len(bv), 3)


def test_bunny_is_centred_on_the_origin_and_sits_on_the_floor():
    bv, bf = stand_in_bunny()
    v, _, _ = W.generate_scene(bv, bf)
    bunny = v[-len(bv):]
    assert (bunny[:, 0].min() + bunny[:, 0].max()) / 2.0 == pytest.approx(0.0)
    assert (bunny[:, 2].min() + bunny[:, 2].max()) / 2.0 == pytest.approx(0.0)
    assert bunny[:, 1].min() == pytest.approx(0.0)


def test_bunny_faces_index_the_bunny_vertices_after_the_shell():
    bv, bf = stand_in_bunny()
    v, f, _ = W.generate_scene(bv, bf)
    tail = f[-len(bf):]
    assert tail.min() >= 21 * 21 + 4 * 4 and tail.max() < len(v)
    assert np.array_equal(tail - (21 * 21 + 4 * 4), bf)


def test_scene_is_deterministic():
    bv, bf = stand_in_bunny()
    v1, f1, _ = W.generate_scene(bv, bf)
    v2, f2, _ = W.generate_scene(bv, bf)
    assert np.array_equal(v1, v2) and np.array_equal(f1, f2)


def test_shell_geometry_follows_the_diagonal():
    bv, bf = stand_in_bunny()
    d = 2.0 * math.sqrt(3.0)
    v, _, _ = W.generate_scene(bv, bf)
    floor_walls = v[:441 + 16]
    assert floor_walls[:, 0].min() == pytest.approx(-20.0 * d)
    assert floor_walls[:, 0].max() == pytest.approx(20.0 * d)
    assert floor_walls[:, 1].max() == pytest.approx(2.0 * d)  # walls are 2 D high
    assert np.allclose(v[:441, 1], 0.0)                       # floor at y = 0


def test_scene_rejects_a_degenerate_bunny():
    with pytest.raises(ValueError):
        W.generate_scene(np.zeros((3, 3)), np.array([[0, 1, 2]], np.int64))
    bv, bf = stand_in_bunny()
    with pytest.raises(ValueError):
        W.generate_scene(bv, np.array([[0, 1, 9]], np.int64))


def test_bbox_diagonal_of_a_unit_cube():
    v = np.array([[0, 0, 0], [1, 1, 1], [1, 0, 0]], np.float64)
    assert W.bbox_diagonal(v) == pytest.approx(math.sqrt(3.0))


def test_obj_mesh_reads_vertices_and_fan_triangulates_polygons(tmp_path):
    path = tmp_path / "quad.obj"
    path.write_text("# c\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1/1/1 2/2/2 3/3/3 4/4/4\nf 1 2 3\n", encoding="utf-8")
    v, f = W.obj_mesh(path)
    assert v.shape == (4, 3)
    assert f.tolist() == [[0, 1, 2], [0, 2, 3], [0, 1, 2]]


def test_obj_mesh_refuses_non_positive_indices(tmp_path):
    path = tmp_path / "bad.obj"
    path.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        W.obj_mesh(path)


def test_write_obj_has_v_and_f_lines_and_lf_endings(tmp_path):
    bv, bf = stand_in_bunny()
    v, f, _ = W.generate_scene(bv, bf)
    path = tmp_path / "scene.obj"
    digest = W.write_obj(path, v, f)
    raw = path.read_bytes()
    assert b"\r" not in raw
    lines = raw.decode("utf-8").splitlines()
    assert sum(1 for ln in lines if ln.startswith("v ")) == len(v)
    assert sum(1 for ln in lines if ln.startswith("f ")) == 808 + len(bf)
    assert digest == W.sha256_bytes(raw)
    assert "f 1 2 23" in lines  # the first floor triangle; faces are 1-based


# -- pins ----------------------------------------------------------------------------------------

def test_empty_pin_is_reported_as_not_recorded(tmp_path):
    (tmp_path / "x.py").write_text("print(1)\n", encoding="utf-8")
    problems = W.pin_problems({"x.py": ""}, tmp_path)
    assert len(problems) == 1 and "not recorded" in problems[0]


def test_wrong_pin_is_a_mismatch_and_right_pin_is_clean(tmp_path):
    (tmp_path / "x.py").write_text("print(1)\n", encoding="utf-8")
    digest = W.sha256_path(tmp_path / "x.py")
    assert W.pin_problems({"x.py": digest}, tmp_path) == []
    problems = W.pin_problems({"x.py": "0" * 64}, tmp_path)
    assert len(problems) == 1 and "pinned " in problems[0]


def test_every_config_pin_is_a_64_char_lowercase_sha256():
    import re
    assert set(F.CFG["pins"]) == {
        "playground/72_baseline_panel/scripts/baseline_panel.py",
        "playground/75_root_split_bvh_index/scripts/root_core.py",
        "playground/73_direction_distance_table/scripts/bar_core.py",
        "playground/76_fair_knn_lookup/scripts/knn_core.py"}
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) for v in F.CFG["pins"].values())


# -- fixed-plane arms: training rows only, rejected cells -----------------------------------------

def _matrices(seed_rows: int = 12, planes: int = 4):
    idx = np.arange(seed_rows, dtype=float)  # a fixture of fixed numbers, not a result
    sah = 1.0 + 0.1 * idx
    cost = sah[:, None] * (0.5 + 0.1 * np.arange(planes, dtype=float))[None, :] + 0.01 * idx[:, None]
    cost[0, 2] = np.inf                       # a rejected cell
    joined = cost.copy()
    joined[1, 1] = np.inf
    plain = sah * 0.9
    return cost, joined, plain, sah


def test_best_constant_costs_a_rejected_cell_as_sah():
    cost = np.array([[1.0, np.inf], [1.0, np.inf], [2.0, 0.5]])
    sah = np.array([1.0, 1.0, 1.0])
    # plane 0: 1 + 1 + 2 = 4; plane 1: 1 + 1 + 0.5 = 2.5 (rejected rows cost SAH 1 each)
    assert W.best_constant_plane(cost, sah, [0, 1, 2]) == 1


def test_fixed_arms_do_not_read_cap_rows_for_their_choice():
    cost, joined, plain, sah = _matrices()
    train, cap = list(range(8)), list(range(8, 12))
    base = W.fixed_arms(joined, plain, cost, sah, train, cap)
    cost2, joined2 = cost.copy(), joined.copy()
    cost2[cap] = 1e6                          # a wild change on the cap only
    joined2[cap] = 1e6
    moved = W.fixed_arms(joined2, plain, cost2, sah, train, cap)
    assert moved["constant_plane"] == base["constant_plane"]
    assert moved["static_plane"] == base["static_plane"]


def test_fixed_arms_refuse_a_held_out_row_in_the_fit():
    cost, joined, plain, sah = _matrices()
    with pytest.raises(ValueError):
        W.fixed_arms(joined, plain, cost, sah, [0, 1, 2, 3], [3, 4])


def test_guard_fit_accepts_disjoint_rows_and_rejects_overlap():
    W.guard_fit([0, 1, 2], [3, 4])
    with pytest.raises(ValueError):
        W.guard_fit([0, 1, 2], [2, 3])


def test_ratio_vs_best_fixed_divides_by_the_lower_arm():
    arms = {"best_fixed_pooled": 0.8}
    assert W.ratio_vs_best_fixed(0.4, arms) == pytest.approx(0.5)
    assert math.isnan(W.ratio_vs_best_fixed(0.4, {"best_fixed_pooled": 0.0}))


def test_masked_panel_takes_cap_rows_and_refuses_a_nan_view():
    costs = {"bvh-index": np.arange(6, dtype=float)}
    out = W.masked_panel(costs, ["bvh-index"], [1, 4])
    assert out["bvh-index"].tolist() == [1.0, 4.0]
    costs["bvh-index"][2] = np.nan
    with pytest.raises(ValueError):
        W.masked_panel(costs, ["bvh-index"], [0, 1])


def test_sah_parity_is_relative_error_of_pooled_costs():
    assert W.sah_parity_error(np.array([1.0, 1.0]), np.array([1.0, 1.0])) == pytest.approx(0.0)
    assert W.sah_parity_error(np.array([1.01, 1.01]), np.array([1.0, 1.0])) == pytest.approx(0.01)


# -- category roll-up ----------------------------------------------------------------------------

def test_category_rollup_counts_passes_and_means_per_category():
    scores = {"a": {"ratio_vs_sah": 0.8}, "b": {"ratio_vs_sah": 1.2}, "c": {"ratio_vs_sah": 0.6}}
    categories = {"a": "lowpoly", "b": "lowpoly", "c": "thin"}
    passed = {"a": True, "b": False, "c": True}
    out = W.category_rollup(scores, categories, passed, ["ratio_vs_sah"])
    assert list(out) == ["lowpoly", "thin"]
    assert out["lowpoly"]["count"] == 2 and out["lowpoly"]["passed"] == 1
    assert out["lowpoly"]["ratio_vs_sah"] == pytest.approx(1.0)
    assert out["thin"]["ratio_vs_sah"] == pytest.approx(0.6)


def test_category_rollup_leaves_out_nan_values():
    scores = {"a": {"x": math.nan}, "b": {"x": 0.5}}
    out = W.category_rollup(scores, {"a": "organic", "b": "organic"}, {}, ["x"])
    assert out["organic"]["x"] == pytest.approx(0.5)
    empty = W.category_rollup({"a": {"x": math.nan}}, {"a": "organic"}, {}, ["x"])
    assert math.isnan(empty["organic"]["x"])


def test_rollup_metrics_carry_rank_best_member_and_each_shell():
    metrics = W.rollup_metrics(["0", "1", "5"])
    assert "rank_among_panel" in metrics and "ratio_vs_best_member" in metrics
    assert metrics[-3:] == ("shell_0", "shell_1", "shell_5")


def test_category_rollup_means_rank_and_per_shell_ratios():
    scores = {"a": {"rank_among_panel": 1, "shell_0": 0.5}, "b": {"rank_among_panel": 3, "shell_0": 1.5}}
    out = W.category_rollup(scores, {"a": "thin", "b": "thin"}, {}, ["rank_among_panel", "shell_0"])
    assert out["thin"]["rank_among_panel"] == pytest.approx(2.0)
    assert out["thin"]["shell_0"] == pytest.approx(1.0)
