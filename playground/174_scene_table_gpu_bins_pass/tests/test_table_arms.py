"""The table arms' reporting: the worth-it sentences, the conditional wording, and the reported-arms rows.

The wording rules (owner, 2026-11-19): the conditional table decides nothing, names where an arm beats both baselines and
where it does not, and never says "only on" when it wins everywhere. The worth-it sentence says faster or slower than the
stored table alone, in percent of the frame, and says why when the pass costs more than the bins save.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
ROOT = IDEA.parents[1]
for p in (IDEA / "scripts", ROOT / "tools" / "runq", ROOT / "playground" / "_shared"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import flow_math as F  # noqa: E402


def _cond(size: str, name: str, arm: str, beats: bool) -> dict:
    return {"size": size, "set": name, "arm": arm, "median_vs_draw_all": 0.8 if beats else 1.1,
            "median_vs_obj_frustum": 0.9 if beats else 1.05, "beats_both": beats, "pairs": 4,
            "camera_turn_deg_per_frame": 0.2}


# -- the worth-it sentences (made-up medians) -----------------------------------------------------------------------

def test_a_faster_size_says_faster_than_the_table_alone_by_x_percent():
    assert F.worth_sentence("S10", 0.965) == "S10: faster than the table alone by 3.5 %."


def test_a_slower_size_says_the_pass_costs_more_than_the_bins_save():
    assert F.worth_sentence("S160", 1.042) == ("S160: slower than the table alone by 4.2 %: "
                                              "the pass costs more than the bins save.")


def test_a_worth_sentence_needs_a_positive_ratio():
    with pytest.raises(ValueError):
        F.worth_sentence("S10", 0.0)


def test_each_worth_sentence_is_one_line_and_names_its_size():
    for med, size in ((0.9, "S40"), (1.1, "S10")):
        text = F.worth_sentence(size, med)
        assert text.startswith(size + ":") and "\n" not in text


# -- the conditional wording ----------------------------------------------------------------------------------------

def test_wins_everywhere_is_worded_as_every_never_only():
    rows = [_cond("S10", "walk_through", "t147_gpu", True), _cond("S40", "slow", "t147_gpu", True)]
    text = F.conditional_summary(rows)
    assert "every path set and size" in text
    assert "only" not in text.lower()


def test_partial_wins_name_the_count_and_never_say_only():
    rows = [_cond("S10", "walk_through", "t147_gpu", True), _cond("S160", "slow", "t147_gpu", False)]
    text = F.conditional_summary(rows)
    assert "1 of 2" in text
    assert "only" not in text.lower()


def test_no_wins_says_none():
    assert "none of the 1" in F.conditional_summary([_cond("S10", "slow", "t147_gpu", False)])


def test_each_cell_says_where_it_beats_and_where_it_does_not():
    assert F.cell_wording(_cond("S10", "slow", "t147_gpu", True)).startswith(
        "beats both baselines on the slow path set at S10")
    assert F.cell_wording(_cond("S40", "walk_through", "t147_gpu", False)).startswith("does not beat both baselines")


# -- the reported arms ----------------------------------------------------------------------------------------------

def test_reported_rows_give_the_gated_arm_ratio_one_and_others_against_it():
    arms = ["draw_all", "obj_frustum", "obj_frustum_b", "t145", "t147", "t147_oracle", "t147_gpu"]
    ratio = {"draw_all": {"S10": 1.3}, "obj_frustum": {"S10": 1.1}, "obj_frustum_b": {"S10": 1.001},
             "t145": {"S10": 0.9}, "t147": {"S10": 1.4}, "t147_oracle": {"S10": 0.85}, "t147_gpu": {"S10": 0.8}}
    real = {"draw_all": True, "obj_frustum": True, "obj_frustum_b": False, "t145": True, "t147": True,
            "t147_oracle": False, "t147_gpu": True}
    winners = {"t145": "168_scene_stored_tables", "t147": "147_one_mesh_table_normal_bins", "t147_gpu": None}
    rows = {r["name"]: r for r in F.reported_rows("t147_gpu", arms, ratio, real, winners, {})}
    assert rows["t147_gpu"]["ratio_vs_gated"] == {"S10": 1.0}
    assert rows["t145"]["ratio_vs_gated"] == {"S10": 0.9}  # the caller passes each arm's ratio against the gated arm
    assert rows["t147_oracle"]["real_method"] is False
    assert rows["t145"]["winner"] == "168_scene_stored_tables"
