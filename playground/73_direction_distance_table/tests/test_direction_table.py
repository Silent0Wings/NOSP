"""
Idea 73 tests: pure rules only. No binary, no dataset, no panel file: every array is a small fixture built here.

    python -m pytest playground/73_direction_distance_table/tests   (run by the orchestrator, not by a worker)
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", IDEA / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bar_core as B  # noqa: E402
import table_core as T  # noqa: E402
from gate_spec import GateResult  # noqa: E402  (imported for the type; evaluate is exercised below)

PLAN_GATE = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
             "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its "
             "95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the "
             "measured panel members on that mesh, on the same views and rays.")


def _row(unit: str, ratio: float = 0.9, upper: float = 0.95, fraction: float = 0.75) -> dict:
    return {"unit": unit, "ratio_vs_sah": ratio, "ci_upper": upper, "panel_beaten_fraction": fraction}


# -- gate ----------------------------------------------------------------------------------------

def test_gate_sentence_is_the_plan_sentence_verbatim():
    assert B.GATE == PLAN_GATE


def test_quantifier_phrase_is_quoted_from_the_gate_and_matches_the_quantifier():
    from gate_spec import spec_consistency_errors

    spec = B.make_gate_spec()
    assert spec.quantifier_phrase in B.GATE
    assert spec_consistency_errors(spec.to_dict(), B.GATE) == []


def test_spec_fields():
    spec = B.make_gate_spec()
    assert spec.quantifier == "every"
    assert spec.unit == "mesh"
    assert spec.min_units == 8
    assert spec.model_scored is False
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [
        ("ratio_vs_sah", "<", 1.0), ("ci_upper", "<", 1.0), ("panel_beaten_fraction", ">", 0.5)]
    assert spec.min_seeds_full == 1


def test_model_scored_is_a_parameter_for_idea_74():
    assert B.make_gate_spec(model_scored=True).model_scored is True


def _passing_rows(n: int = 9) -> list:
    return [_row(f"mesh{i}") for i in range(n)]


def test_gate_passes_when_every_mesh_passes_every_criterion():
    spec = B.make_gate_spec()
    result = spec.evaluate(_passing_rows(9), expected=9)
    assert isinstance(result, GateResult) and result.verdict == "PASS"


@pytest.mark.parametrize("override", [
    {"ratio": 1.0},          # ratio_vs_sah < 1 is strict
    {"upper": 1.0},          # ci_upper < 1 is strict
    {"fraction": 0.5},       # panel_beaten_fraction > 0.5 is strict
    {"ratio": float("nan")},  # a NaN never satisfies a criterion
])
def test_one_failing_criterion_fails_the_gate(override):
    spec = B.make_gate_spec()
    rows = _passing_rows(9)
    rows[4] = _row("mesh4", **override)
    result = spec.evaluate(rows, expected=9)
    assert result.verdict == "FAIL"
    assert result.failing_units == ("mesh4",)


def test_fewer_than_eight_meshes_cannot_pass():
    spec = B.make_gate_spec()
    result = spec.evaluate(_passing_rows(7), expected=8)
    assert result.verdict == "FAIL"


def test_every_mesh_is_needed_not_any():
    spec = B.make_gate_spec()
    rows = _passing_rows(8)
    rows[0] = _row("mesh0", ratio=2.0)
    assert spec.evaluate(rows, expected=8).verdict == "FAIL"


# -- cube cell, band and key ---------------------------------------------------------------------

def test_cube_cell_of_axis_directions():
    # Face index is axis * 2 + sign, cells per face 4 x 4 (idea 65's cell_index): +X centre-ish is 10, -X is 26.
    cells = T.cube_cell(np.array([[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]]))
    assert cells.tolist() == [10, 26]
    assert T.CELLS == 96


def test_band_of_shell():
    assert T.BAND_OF_SHELL.tolist() == [0, 1, 2, 2, 2, 2]


def test_key_follows_mode():
    d = np.array([[1.0, 0.0, 0.0]] * 6)
    shells = np.arange(6)
    cell = int(T.cube_cell(d[:1])[0])
    assert T.key_of(d, shells, "cell_band").tolist() == [cell * 3 + b for b in (0, 1, 2, 2, 2, 2)]
    assert T.key_of(d, shells, "cell").tolist() == [cell] * 6
    assert T.key_of(d, shells, "cell_shell").tolist() == [cell * 6 + s for s in range(6)]
    assert T.key_count("cell_band") == 288 and T.key_count("cell") == 96 and T.key_count("cell_shell") == 576


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        T.key_of(np.eye(3), np.zeros(3, int), "cell_three")


# -- fit, fill and the fallback selection ----------------------------------------------------------

def test_fit_takes_the_lowest_pooled_cost_per_key_and_masks_rejected_planes():
    cost = np.array([[1.0, 5.0, np.inf],
                     [1.0, 5.0, 0.0],
                     [9.0, 1.0, 1.0]])
    keys = np.array([10, 10, 26])
    sah = np.full(3, 100.0)
    table = T.fit_table(cost, sah, keys, np.array([0, 1, 2]), "cell", "constant")
    assert table.entry[10] == 0          # cand 2 costs SAH (100) on row 0 and 0 on row 1: pooled 100, not picked
    assert table.entry[26] == 1          # key 26 has one row: cand 1 costs 1 (cand 0 costs 9)
    assert table.filled.sum() == 94      # 94 of the 96 cell keys had no fit row and took the constant


def test_rejected_cell_costs_sah_in_the_pooled_sum_instead_of_masking():
    # cand 0 is rejected on row 0 (SAH 3 there) and costs 1 on row 1: pooled 4. cand 1 pooled 8.
    cost = np.array([[np.inf, 4.0], [1.0, 4.0]])
    sah = np.array([3.0, 3.0])
    table = T.fit_table(cost, sah, np.array([10, 10]), np.array([0, 1]), "cell", "constant")
    assert table.entry[10] == 0


def test_candidate_rejected_on_every_row_is_left_out():
    cost = np.array([[np.inf, 2.0], [np.inf, 5.0]])
    sah = np.array([1.0, 1.0])
    assert T.best_constant(cost, np.array([0, 1]), sah) == 1
    table = T.fit_table(cost, sah, np.array([10, 10]), np.array([0, 1]), "cell", "constant")
    assert table.entry[10] == 1


def test_ties_keep_the_lower_candidate():
    cost = np.array([[2.0, 2.0, 2.0]])
    table = T.fit_table(cost, np.full(1, 9.0), np.array([10]), np.array([0]), "cell", "constant")
    assert table.entry[10] == 0


def test_empty_key_nearest_fill_copies_the_nearest_filled_cell_of_its_band():
    cost = np.array([[0.0, 5.0, 5.0], [9.0, 1.0, 9.0]])
    keys = np.array([10, 26])  # both filled; cell 11 is empty and nearest to cell 10
    table = T.fit_table(cost, np.full(2, 9.0), keys, np.array([0, 1]), "cell", "nearest")
    assert table.entry[11] == table.entry[10] == 0
    assert table.entry[26] == 1


def test_no_cap_view_is_read_when_fitting():
    cost = np.array([[0.0, 5.0, 5.0], [9.0, 1.0, 9.0], [2.0, 2.0, 2.0], [3.0, 3.0, 3.0]])
    sah = np.full(4, 9.0)
    keys = np.array([10, 26, 11, 10])
    train = np.array([0, 1])
    cap = np.array([2, 3])
    poisoned = cost.copy()
    poisoned[cap] = np.nan  # a cap view with garbage must not change the fit
    base = T.fit_table(cost, sah, keys, train, "cell", "nearest").entry
    other = T.fit_table(poisoned, sah, keys, train, "cell", "nearest").entry
    assert np.array_equal(base, other)
    assert not np.isnan(other).any()
    with pytest.raises(ValueError):
        T.assert_no_cap(train, np.array([1]))


def test_fallback_selection_prefers_the_constant_when_it_is_cheaper_on_the_inner_cap():
    cost = np.array([[0.0, 5.0, 5.0]] + [[9.0, 1.0, 9.0]] * 10 + [[9.0, 1.0, 9.0]])
    keys = np.array([10] + [26] * 10 + [11])   # row 11 is the inner-cap row, in the empty cell 11
    fit_rows = np.arange(11)
    inner = np.array([11])
    sah = np.full(len(cost), 100.0)
    rule, pooled = T.choose_fill(cost, sah, keys, fit_rows, inner, "cell")
    assert rule == "constant"
    assert pooled == {"nearest": 9.0, "constant": 1.0}


def test_fallback_tie_keeps_nearest():
    cost = np.array([[1.0, 1.0], [1.0, 1.0], [1.0, 1.0]])
    keys = np.array([10, 26, 11])
    rule, pooled = T.choose_fill(cost, np.ones(3), keys, np.array([0, 1]), np.array([2]), "cell")
    assert pooled["nearest"] == pooled["constant"]
    assert rule == "nearest"


def test_rejected_pick_scores_as_sah():
    cost = np.array([[np.inf, 3.0]])
    assert T.row_costs(cost, np.array([7.0]), np.array([0]), np.array([0])).tolist() == [7.0]
    assert T.row_costs(cost, np.array([7.0]), np.array([0]), np.array([1])).tolist() == [3.0]


def test_best_constant_costs_sah_on_rejected_cells():
    cost = np.array([[np.inf, 2.0], [np.inf, 2.0], [1.0, 9.0]])
    sah = np.full(3, 5.0)
    # cand 0 pooled 5 + 5 + 1 = 11 (SAH on the two rejected rows); cand 1 pooled 2 + 2 + 9 = 13
    assert T.best_constant(cost, np.array([0, 1, 2]), sah) == 0


def test_best_constant_is_none_only_when_every_candidate_is_rejected_on_every_row():
    assert T.best_constant(np.full((2, 2), np.inf), np.array([0, 1]), np.ones(2)) is None


def _records(n: int):
    """A synthetic records array (positions only) on the unit sphere, for the split tests. No cost is read."""
    ids = np.arange(n)
    direction = ids % B.DIRECTIONS
    theta = 2.0 * np.pi * direction / B.DIRECTIONS
    phi = np.pi * (direction % 7 + 0.5) / 7.0
    eye = np.stack([np.sin(phi) * np.cos(theta), np.cos(phi), np.sin(phi) * np.sin(theta)], axis=1)
    records = np.zeros(n, dtype=[("pose", [("posX", "f8"), ("posY", "f8"), ("posZ", "f8")])])
    records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"] = eye[:, 0], eye[:, 1], eye[:, 2]
    return records, direction


def test_interleaved_split_is_direction_disjoint_and_covers_every_view():
    n = B.DIRECTIONS * B.SHELLS
    records, direction = _records(n)
    train, held = B.interleaved_rows(SimpleNamespace(records=records))
    assert len(held) == n // 10 and len(train) == n - n // 10
    assert not set(train.tolist()) & set(held.tolist())
    assert set(train.tolist()) | set(held.tolist()) == set(range(n))
    assert not set(direction[train].tolist()) & set(direction[held].tolist())


# -- bar: the row, the panel and the strict comparison --------------------------------------------

def _data(sah: np.ndarray, dirs: np.ndarray) -> SimpleNamespace:
    return SimpleNamespace(sah=sah, direction_id=dirs)


def test_panel_beaten_is_a_strict_comparison():
    sah = np.array([10.0, 10.0, 10.0, 10.0])
    dirs = np.array([0, 1, 2, 3])
    cost = np.array([2.0, 2.0, 2.0, 2.0])   # pooled 8
    # pooled: default-sah 40, tinybvh 32, bvh-index 36, lbvh 8 (equal to the method: not beaten)
    panel = {"default-sah": np.full(4, 10.0), "tinybvh": np.full(4, 8.0), "bvh-index": np.full(4, 9.0),
             "lbvh": np.full(4, 2.0)}
    row = B.bar_row("mesh", cost, _data(sah, dirs), np.arange(4), panel)
    assert row["panel_members"] == 4
    assert row["panel_beaten"] == 3
    assert set(row["panel_beaten_names"]) == {"default-sah", "tinybvh", "bvh-index"}
    assert row["panel_beaten_fraction"] == pytest.approx(0.75)
    assert row["rank_among_panel"] == 1                   # no member is strictly below 8


def test_panel_beaten_fraction_and_best_member():
    sah = np.full(4, 10.0)
    dirs = np.arange(4)
    cost = np.full(4, 5.0)                  # pooled 20
    # pooled: default-sah 40, tinybvh 24, bvh-index 20 (equal: not beaten), rtree 120
    panel = {"default-sah": np.full(4, 10.0), "tinybvh": np.full(4, 6.0), "bvh-index": np.full(4, 5.0),
             "rtree": np.full(4, 30.0)}
    row = B.bar_row("mesh", cost, _data(sah, dirs), np.arange(4), panel)
    assert row["panel_beaten"] == 3
    assert row["panel_beaten_fraction"] == pytest.approx(0.75)
    assert row["best_member"] == "bvh-index"
    assert row["ratio_vs_best_member"] == pytest.approx(1.0)
    assert row["ratio_vs_sah"] == pytest.approx(0.5)
    assert row["rank_among_panel"] == 1


def test_bar_row_ci_upper_is_above_the_point_ratio():
    sah = np.array([10.0, 10.0, 10.0, 10.0, 10.0, 10.0])
    dirs = np.array([0, 0, 1, 1, 2, 2])
    cost = np.array([4.0, 4.0, 9.0, 9.0, 3.0, 3.0])
    row = B.bar_row("mesh", cost, _data(sah, dirs), np.arange(6), {"default-sah": np.full(6, 10.0)})
    assert row["ratio_vs_sah"] == pytest.approx(32.0 / 60.0)  # pooled 4+4+9+9+3+3 over 6 x 10
    assert row["ci_upper"] >= row["ratio_vs_sah"]


def test_bar_row_rejects_an_empty_panel():
    with pytest.raises(ValueError):
        B.bar_row("mesh", np.array([1.0]), _data(np.array([1.0]), np.array([0])), np.array([0]), {})


# -- inner cap: direction-disjoint and training rows only ------------------------------------------

def test_inner_cap_rows_are_direction_disjoint_and_inside_training():
    n = B.DIRECTIONS * B.SHELLS
    ids = np.arange(n)
    records, direction = _records(n)
    train = np.setdiff1d(ids, np.arange(0, n, 5))
    data = SimpleNamespace(records=records, train_rows=train, direction_id=direction)
    fit, inner = B.inner_cap_rows(data, 0.15)
    assert len(inner) > 0 and len(fit) > 0
    assert set(inner.tolist()) <= set(train.tolist()) and set(fit.tolist()) <= set(train.tolist())
    assert not set(direction[fit].tolist()) & set(direction[inner].tolist())
    assert len(set(direction[inner].tolist())) == max(1, round(0.15 * len(np.unique(direction[train]))))


def test_mesh_names_and_gate_units_match_idea_72():
    assert len(B.MESHES) == 9 and len(set(B.MESHES)) == 9
    assert B.MESHES[0] == "high_depth_complexity" and B.MESHES[-1] == "crytek_sponza"
    assert len(B.MEMBERS) == 8 and "default-sah" in B.MEMBERS
