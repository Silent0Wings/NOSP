"""
Idea 143: small tests, on small fixtures. No full run, no tool, no GPU, no training. Costs here are test fixtures and
never reach a flow.

  python -m pytest -q playground/143_structure_table_more_meshes/tests
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(PLAYGROUND / "_shared"))

import table_sizing_core as T  # noqa: E402
import run_flow as F  # noqa: E402

D = T.D
CFG = json.loads((IDEA / "configs" / "table.json").read_text(encoding="utf-8"))
SHELLS = np.log([0.4, 0.6, 1.0, 2.0, 4.0, 8.0])


def sphere(count: int) -> np.ndarray:
    """`count` unit directions spread over the sphere (a Fibonacci lattice: no random draw)."""
    i = np.arange(count) + 0.5
    y = 1.0 - 2.0 * i / count
    r = np.sqrt(1.0 - y * y)
    phi = i * np.pi * (3.0 - np.sqrt(5.0))
    return np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)


def views(count: int):
    """`count` directions x 6 shells, view i = shell * count + direction (idea 72's layout)."""
    d = sphere(count)
    return np.tile(d, (len(SHELLS), 1)), np.repeat(SHELLS, count)


def two_sided(n_each: int = 12):
    """Views along +x and along -x at one radius. Column 0 (default SAH) costs 2 everywhere, column 1 costs 1 on +x
    and 3 on -x, column 2 the reverse. The last view of each side is held out."""
    plus = np.array([[1.0, 0.01 * i, 0.0] for i in range(n_each)])
    minus = np.array([[-1.0, 0.01 * i, 0.0] for i in range(n_each)])
    directions = np.concatenate([plus, minus])
    directions /= np.linalg.norm(directions, axis=1, keepdims=True)
    costs = np.array([[2.0, 1.0, 3.0]] * n_each + [[2.0, 3.0, 1.0]] * n_each)
    held = np.array([n_each - 1, 2 * n_each - 1])
    train = np.setdiff1d(np.arange(2 * n_each), held)
    return directions, np.zeros(2 * n_each), costs, train, held


# -- costs ------------------------------------------------------------------------------------

def test_clean_costs_charges_unmeasured_entries_the_default_sah():
    raw = np.array([[5.0, np.inf, 2.0], [7.0, 3.0, np.nan], [4.0, 0.0, -1.0]])
    costs, charged = T.clean_costs(raw)
    assert charged == 4
    assert costs.tolist() == [[5.0, 5.0, 2.0], [7.0, 3.0, 7.0], [4.0, 4.0, 4.0]]
    assert np.isinf(raw[0, 1])  # the input is not changed


def test_clean_costs_refuses_a_bad_default_sah_or_shape():
    with pytest.raises(ValueError):
        T.clean_costs(np.array([[np.nan, 1.0]]))
    with pytest.raises(ValueError):
        T.clean_costs(np.array([[1.0], [2.0]]))


def test_best_single_tie_keeps_the_lower_column():
    costs = np.array([[1.0, 1.0, 2.0], [3.0, 3.0, 5.0]])
    assert T.best_single(costs, np.array([0, 1])) == 0
    assert T.best_single(np.array([[3.0, 3.0, 1.0]]), np.array([0])) == 2


def test_pooled_ratio_is_nan_on_a_non_finite_cost():
    assert T.pooled_ratio([1.0, 3.0], [2.0, 2.0]) == pytest.approx(1.0)
    assert np.isnan(T.pooled_ratio([1.0, np.inf], [2.0, 2.0]))


# -- headroom ---------------------------------------------------------------------------------

def test_headroom_marks_a_mesh_with_nothing_to_win():
    _, _, costs, train, held = two_sided()
    room = T.headroom(costs, train, held, 0.03)
    assert room["best_single"] == 0 and room["ceiling_train"] == pytest.approx(0.5) and not room["no_headroom"]
    flat = np.tile(np.array([[2.0, 2.01, 2.02]]), (len(costs), 1))
    room = T.headroom(flat, train, held, 0.03)
    assert room["ceiling_train"] == pytest.approx(1.0) and room["no_headroom"]


def test_headroom_mark_reads_training_views_only():
    _, _, costs, train, held = two_sided()
    changed = costs.copy()
    changed[held] = 1e9
    a, b = T.headroom(costs, train, held, 0.03), T.headroom(changed, train, held, 0.03)
    assert a["no_headroom"] == b["no_headroom"] and a["ceiling_train"] == b["ceiling_train"]


# -- sizing -----------------------------------------------------------------------------------

def size_of(count: int, **kw):
    directions, log_radii = views(count)
    train = np.arange(len(directions))
    args = dict(min_views_per_key=12, max_empty_share=0.25)
    args.update(kw)
    return T.choose_size(directions, log_radii, train, SHELLS, [1, 2, 3, 4, 6, 8], [1, 2, 3, 6], **args)


def test_denser_data_gets_a_bigger_table():
    sparse, dense = size_of(40), size_of(1000)
    assert sparse["rule_met"] and dense["rule_met"]
    assert dense["density"]["keys"] > sparse["density"]["keys"]
    assert dense["density"]["views_per_key_p10"] >= 12 and sparse["density"]["views_per_key_p10"] >= 12


def test_chosen_size_is_the_largest_passing_candidate():
    chosen = size_of(240)
    passing = [c for c in chosen["candidates"] if c["passes"]]
    assert chosen["density"]["keys"] == max(c["keys"] for c in passing)
    assert len(chosen["candidates"]) == 24
    assert len(chosen["edges"]) == chosen["bands"] - 1


def test_tie_on_key_count_keeps_fewer_bands():
    directions, log_radii = views(1000)
    chosen = T.choose_size(directions, log_radii, np.arange(len(directions)), SHELLS, [1, 2], [1, 4],
                           min_views_per_key=1, max_empty_share=1.0)
    # candidates: 6, 24 (1 band) and 24, 96 (4 bands): the largest is 96; drop it and 24 ties between the two.
    assert chosen["density"]["keys"] == 96
    tied = T.choose_size(directions, log_radii, np.arange(len(directions)), SHELLS, [1, 2], [1, 4],
                         min_views_per_key=200, max_empty_share=1.0)
    assert tied["density"]["keys"] == 24 and tied["bands"] == 1 and tied["per_side"] == 2


def test_empty_share_limit_shrinks_the_table():
    directions, log_radii = views(1000)
    cap_out = np.nonzero(directions[:, 1] <= 0.7)[0]  # no training view in the cap, as cap_holdout
    loose = T.choose_size(directions, log_radii, cap_out, SHELLS, [1, 2, 4, 8], [1], min_views_per_key=1, max_empty_share=0.5)
    strict = T.choose_size(directions, log_radii, cap_out, SHELLS, [1, 2, 4, 8], [1], min_views_per_key=1, max_empty_share=0.0)
    assert loose["density"]["empty_keys"] > 0
    assert strict["density"]["empty_keys"] == 0 and strict["density"]["keys"] < loose["density"]["keys"]


def test_no_passing_candidate_takes_the_smallest_and_says_so():
    chosen = size_of(2, min_views_per_key=1000)
    assert not chosen["rule_met"] and chosen["per_side"] == 1 and chosen["bands"] == 1


def test_sizing_reads_no_cost_and_only_training_rows():
    directions, log_radii = views(240)
    train = np.arange(0, len(directions), 2)
    a = T.choose_size(directions, log_radii, train, SHELLS, [1, 2, 4], [1, 3], min_views_per_key=12, max_empty_share=0.25)
    moved = directions.copy()
    moved[1::2] = np.array([0.0, 1.0, 0.0])  # the other rows change; the choice must not
    b = T.choose_size(moved, log_radii, train, SHELLS, [1, 2, 4], [1, 3], min_views_per_key=12, max_empty_share=0.25)
    assert (a["per_side"], a["bands"]) == (b["per_side"], b["bands"]) and a["density"] == b["density"]


def test_bands_above_the_shell_count_are_skipped():
    directions, log_radii = views(100)
    chosen = T.choose_size(directions, log_radii, np.arange(len(directions)), SHELLS, [1], [1, 9],
                           min_views_per_key=1, max_empty_share=1.0)
    assert [c["bands"] for c in chosen["candidates"]] == [1]


# -- the table --------------------------------------------------------------------------------

def test_key_answers_and_the_best_single_fallback():
    directions, log_radii, costs, train, held = two_sided()
    keys = D.grid_keys(directions, log_radii, 1, D.band_edges([0.0], 1))
    entries = T.fit_entries(costs, keys, train, 6, 5)
    assert entries[keys[0]] == 1 and entries[keys[-1]] == 2
    assert int((entries == T.NO_ANSWER).sum()) == 4  # the four faces with no training view
    cost, picks, hit = T.apply_entries(entries, keys, costs, held, 0)
    assert picks.tolist() == [1, 2] and cost.tolist() == [1.0, 1.0] and hit.all()
    assert T.path_shares(hit) == {"table": 1.0, "best_single": 0.0}


def test_a_thin_key_has_no_answer_and_takes_the_best_single():
    directions, log_radii, costs, train, held = two_sided()
    keys = D.grid_keys(directions, log_radii, 1, D.band_edges([0.0], 1))
    entries = T.fit_entries(costs, keys, train, 6, 12)  # 11 training views per side: below the limit
    assert np.all(entries == T.NO_ANSWER)
    cost, picks, hit = T.apply_entries(entries, keys, costs, held, 0)
    assert picks.tolist() == [0, 0] and cost.tolist() == [2.0, 2.0] and not hit.any()
    assert T.path_shares(hit) == {"table": 0.0, "best_single": 1.0}


def test_key_tie_keeps_the_lower_column():
    keys = np.zeros(4, np.int64)
    costs = np.array([[3.0, 1.0, 1.0]] * 4)
    assert T.fit_entries(costs, keys, np.arange(4), 6, 1)[0] == 1


def test_fit_reads_training_rows_only():
    directions, log_radii, costs, train, held = two_sided()
    keys = D.grid_keys(directions, log_radii, 1, D.band_edges([0.0], 1))
    changed = costs.copy()
    changed[held] = [[9.0, 9.0, 0.001], [9.0, 0.001, 9.0]]
    assert np.array_equal(T.fit_entries(costs, keys, train, 6, 1), T.fit_entries(changed, keys, train, 6, 1))


def test_fit_refuses_a_key_outside_the_table():
    with pytest.raises(ValueError):
        T.fit_entries(np.ones((2, 2)), np.array([0, 6]), np.array([0, 1]), 6, 1)


def test_nearest_fill_is_per_band():
    per_side, bands = 1, 2
    entries = np.full(12, T.NO_ANSWER, np.int32)
    entries[0 * bands + 0] = 3   # +x face, band 0
    entries[1 * bands + 0] = 4   # -x face, band 0
    filled = T.fill_nearest(entries, per_side, bands)
    assert np.all(filled.reshape(6, 2)[:, 1] == T.NO_ANSWER)  # band 1 has no answer anywhere: it stays empty
    assert np.all(filled.reshape(6, 2)[:, 0] >= 0)
    assert filled[0] == 3 and filled[2] == 4
    assert entries[4] == T.NO_ANSWER  # a new array


def test_nearest_fill_takes_the_nearest_answered_cell():
    per_side = 2
    entries = np.full(24, T.NO_ANSWER, np.int32)
    centres = D.cell_centers(per_side)
    entries[0], entries[23] = 1, 2
    filled = T.fill_nearest(entries, per_side, 1)
    for cell in range(24):
        want = 1 if centres[cell] @ centres[0] >= centres[cell] @ centres[23] else 2
        assert filled[cell] == want


# -- one unit ---------------------------------------------------------------------------------

def unit(min_views: int = 5, **kw):
    directions, log_radii, costs, train, held = two_sided()
    args = dict(per_sides=[1], band_counts=[1], min_views_per_key=min_views, max_empty_share=1.0, fixed_per_side=1,
                min_headroom=0.03)
    args.update(kw)
    return T.evaluate_unit(costs, directions, log_radii, train, held, [0.0], **args)


def test_unit_table_beats_the_best_single_on_seen_cells():
    res = unit()
    assert res["best_single"] == 0
    assert res["sized"]["ratio_vs_best_single"] == pytest.approx(0.5)
    assert res["sized"]["shares"] == {"table": 1.0, "best_single": 0.0}
    assert res["table_vs_default_sah"] == pytest.approx(0.5) and res["single_vs_default_sah"] == pytest.approx(1.0)
    assert res["sized"]["picks_by_column"] == [0, 1, 1]


def test_unit_with_thin_keys_equals_the_best_single_exactly():
    res = unit(min_views=12)
    assert res["sized"]["ratio_vs_best_single"] == 1.0  # the fallback: exactly the baseline, never worse
    assert res["sized"]["shares"]["best_single"] == 1.0
    assert res["nearest"]["ratio_vs_best_single"] == pytest.approx(0.5)  # the reported arm still answers
    assert res["fixed"]["ratio_vs_best_single"] == pytest.approx(0.5)


def test_unit_refuses_overlapping_folds_and_dirty_costs():
    directions, log_radii, costs, train, held = two_sided()
    kw = dict(per_sides=[1], band_counts=[1], min_views_per_key=1, max_empty_share=1.0, fixed_per_side=1, min_headroom=0.03)
    with pytest.raises(ValueError):
        T.evaluate_unit(costs, directions, log_radii, train, train[:2], [0.0], **kw)
    dirty = costs.copy()
    dirty[0, 1] = np.inf
    with pytest.raises(ValueError):
        T.evaluate_unit(dirty, directions, log_radii, train, held, [0.0], **kw)


def test_unit_table_round_trips_through_the_tool_file(tmp_path):
    res = unit()
    path = tmp_path / "unit.table"
    D.write_grid_table(path, D.GridTable(res["size"]["per_side"], res["edges"], res["entries"]))
    back = D.read_grid_table(path)
    directions, log_radii, costs, _, held = two_sided()
    poses = tmp_path / "poses.f32"
    assert D.write_poses_f32(poses, directions[held], log_radii[held]) == 2
    answers, hit = D.lookup(back, *D.poses_from_f32(poses), res["best_single"])
    assert answers.tolist() == res["sized"]["rows"]["picks"].tolist() and hit.all()


def test_unit_size_is_json_ready():
    res = unit()
    json.dumps({"size": res["size"], "headroom": res["headroom"], "shares": res["sized"]["shares"]})


# -- the gate and the proposal ----------------------------------------------------------------

def cells_fixture():
    def cell(ratio, no_headroom):
        return {"ratio_vs_best_single": ratio, "headroom": {"no_headroom": no_headroom}}
    return {"a": {"interleaved": cell(0.95, False), "cap_holdout": cell(1.0, False)},
            "b": {"interleaved": cell(0.999, True), "cap_holdout": cell(1.0, True)},
            "c": {"interleaved": cell(0.98, False), "cap_holdout": cell(1.02, False)}}


def test_gate_rows_and_declared_decision():
    rows = F.gate_rows(cells_fixture(), ["a", "b", "c"])
    assert [r["unit"] for r in rows][:2] == ["a/interleaved", "a/cap_holdout"]
    result = F.GATE_SPEC.evaluate(rows, expected=6)
    assert result.verdict == "FAIL" and result.passed == 1  # a fallback's exact 1.0 fails the declared gate


def test_proposed_reading_kinds_and_bounds():
    units = F.proposal_units(cells_fixture(), ["a", "b", "c"])
    reading = T.proposed_reading(units, gain_max_ratio=0.97, harm_max_ratio=1.0, do_no_harm_splits=["cap_holdout"])
    by = {r["unit"]: r for r in reading["rows"]}
    assert by["a/interleaved"]["kind"] == "gain" and by["a/interleaved"]["passes"]
    assert by["a/cap_holdout"]["kind"] == "do_no_harm" and by["a/cap_holdout"]["passes"]
    assert by["b/interleaved"]["kind"] == "do_no_harm" and by["b/interleaved"]["passes"]  # no headroom, no harm
    assert by["c/interleaved"]["kind"] == "gain" and not by["c/interleaved"]["passes"]    # headroom, not reached
    assert not by["c/cap_holdout"]["passes"]                                              # harm
    assert reading["passed"] == 4 and reading["total"] == 6 and reading["reading"] == "FAIL"


def test_proposed_reading_never_passes_nan_or_nothing():
    reading = T.proposed_reading([{"unit": "x", "split": "interleaved", "ratio_vs_best_single": float("nan"),
                                   "no_headroom": True}], gain_max_ratio=0.97, harm_max_ratio=1.0, do_no_harm_splits=[])
    assert reading["reading"] == "FAIL"
    assert T.proposed_reading([], gain_max_ratio=0.97, harm_max_ratio=1.0, do_no_harm_splits=[])["reading"] == "FAIL"


def test_gate_spec_matches_the_config_and_the_text():
    assert F.GATE == CFG["gate"]
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.criteria[0].threshold == CFG["gate_max_ratio"] == 0.97
    assert F.GATE_SPEC.min_units == 18 and len(F.MESHES) == 9 and "rungholt" not in F.MESHES
    assert "rungholt" in CFG["not_measured"]
    assert CFG["gate_proposal"]["gain_max_ratio"] == 0.97 and CFG["gate_proposal"]["harm_max_ratio"] == 1.0


def test_meshes_are_idea_72s_in_its_order():
    panel = json.loads((PLAYGROUND / "72_baseline_panel" / "configs" / "panel.json").read_text(encoding="utf-8"))
    measured = [m for m in panel["meshes"] if m != "rungholt"]
    assert list(F.MESHES) == measured
    assert {m: CFG["meshes"][m] for m in measured} == {m: panel["meshes"][m] for m in measured}
    assert list(F.MEMBERS) == panel["table_members"] and F.MEMBERS[0] == "default-sah"


# -- the counted ratio and the tool command ---------------------------------------------------

def test_priced_inputs_renumber_used_columns():
    price, compact, single = T.priced_inputs(np.array([3, 1, 3]), 1, [None, 2.0, None, 5.0])
    assert price.tolist() == [2.0, 5.0] and compact.tolist() == [1, 0, 1] and single == 0


def test_priced_inputs_none_when_a_used_column_has_no_price():
    assert T.priced_inputs(np.array([0, 1]), 1, [None, 2.0]) is None       # a pick without a price
    assert T.priced_inputs(np.array([1, 1]), 0, [None, 2.0]) is None       # the baseline without a price
    assert T.priced_inputs(np.array([1]), 1, [None, float("nan")]) is None


def test_counted_ratio_adds_the_lookup_to_the_walk():
    price, compact, single = T.priced_inputs(np.array([1, 2]), 0, [1e-5, 1e-5, 2e-5])
    out = D.counted_ratio(np.array([100.0, 100.0]), compact, np.array([200.0, 200.0]), single, price, 50.0, 0.0)
    # walk: 100 * 1e-5 ms + 100 * 2e-5 ms = 3000 ns; baseline 400 * 1e-5 ms = 4000 ns; lookup 2 x 50 ns
    assert out["walk_ratio"] == pytest.approx(0.75)
    assert out["counted_ratio"] == pytest.approx(3100.0 / 4000.0)
    assert out["decision_share"] == pytest.approx(100.0 / 3100.0)


def test_lookup_command_names_both_arms_and_the_fallback(tmp_path):
    cmd = F.lookup_command(Path("tool.exe"), tmp_path / "p.f32", 216, tmp_path / "t.table", 3, tmp_path / "out")
    assert cmd[0] == "tool.exe" and cmd[cmd.index("--rows") + 1] == "216"
    assert [cmd[i + 1] for i, c in enumerate(cmd) if c == "--arm"] == ["table=table", "single=single"]
    assert cmd[cmd.index("--fallback") + 1] == "3" and "--dump-answers" in cmd
    assert cmd[cmd.index("--repeats") + 1] == str(CFG["timing"]["repeats"])
    assert "--onnx" not in cmd  # no network anywhere on this idea's path


def test_member_matrix_refuses_missing_or_short_columns():
    arrays = {name: np.ones(4) for name in F.MEMBERS}
    assert F.member_matrix(arrays, F.MEMBERS, 4).shape == (4, 8)
    with pytest.raises(ValueError):
        F.member_matrix({k: v for k, v in arrays.items() if k != "lbvh"}, F.MEMBERS, 4)
    with pytest.raises(ValueError):
        F.member_matrix(arrays, F.MEMBERS, 5)


# -- config and flow shape --------------------------------------------------------------------

def test_pins_are_empty_or_sha256():
    assert set(CFG["pins"]) == {"panel_scores_sha256", "decision_timing_sha256", "tool_sha256"}
    for value in CFG["pins"].values():
        assert re.match(r"^(|[0-9a-f]{64})$", value)


def test_config_sizing_and_alias():
    assert CFG["sizing"]["per_sides"] == [1, 2, 3, 4, 6, 8] and CFG["sizing"]["band_counts"] == [1, 2, 3, 6]
    assert CFG["timing"]["prices"]["alias"] == {"default-sah": "flatbvh-sah"}
    assert CFG["directions_per_shell"] % 5 == 0  # interleaved keeps a direction in one fold
    assert 0.0 < CFG["min_headroom"] < 1.0


def test_flow_stages_and_modes():
    assert [s.name for s in F.PIPE.stages] == ["inputs", "headroom", "score", "timing", "summary"]
    full, quick = F.PIPE.params.resolve(False), F.PIPE.params.resolve(True)
    assert len(full["meshes"]) == 9 and len(quick["meshes"]) == CFG["quick_meshes"]
    assert quick["resamples"] < full["resamples"]


def test_no_random_draw_in_this_ideas_scripts():
    for script in (IDEA / "scripts").glob("*.py"):
        text = script.read_text(encoding="utf-8")
        assert "np.random" not in text and "import random" not in text, script.name


def test_tool_path_is_idea_141s():
    assert D.tool_path(Path("R")).as_posix() == "R/build-variants/x141/bin/nosp_x141_decision_timing.exe"
    assert T.DECISION_TIMING.is_file()
