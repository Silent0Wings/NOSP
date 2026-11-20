"""The table arms' reporting: the gated arm, the conditional wording, the reported-arms file.

The wording rules (owner, 2026-11-19): the conditional table decides nothing, names where an arm beats both baselines and
where it does not, and never says "only on" when it wins everywhere.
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
import reported_arms as RA  # type: ignore  # noqa: E402


def _cond(size: str, name: str, arm: str, beats: bool) -> dict:
    return {"size": size, "set": name, "arm": arm, "median_vs_draw_all": 0.8 if beats else 1.1,
            "median_vs_obj_frustum": 0.9 if beats else 1.05, "beats_both": beats, "pairs": 4,
            "camera_turn_deg_per_frame": 0.2}


# -- the gated arm ------------------------------------------------------------------------------------------------

def test_gated_arm_is_the_fastest_passing_table_arm():
    assert F.gated_arm(["t145", "t147"], {"t145": 0.95, "t147": 0.90}, "t145") == "t147"


def test_gated_arm_falls_back_to_t145_when_no_arm_passes():
    assert F.gated_arm([], {"t145": 1.2, "t147": 1.1}, "t145") == "t145"


def test_gated_arm_ignores_arms_that_do_not_pass():
    assert F.gated_arm(["t145"], {"t145": 0.97, "t147": 0.50}, "t145") == "t145"


# -- the conditional wording --------------------------------------------------------------------------------------

def test_wins_everywhere_is_worded_as_every_never_only():
    rows = [_cond("S10", "walk_through", "t147", True), _cond("S40", "slow", "t147", True)]
    text = F.conditional_summary(rows)
    assert "every path set and size" in text
    assert "only" not in text.lower()


def test_partial_wins_name_the_count_and_never_say_only():
    rows = [_cond("S10", "walk_through", "t145", True), _cond("S160", "walk_through", "t145", False)]
    text = F.conditional_summary(rows)
    assert "1 of 2" in text
    assert "only" not in text.lower()


def test_no_wins_says_none():
    assert "none of the 1" in F.conditional_summary([_cond("S10", "fast", "t147", False)])


def test_each_cell_says_where_it_beats_and_where_it_does_not():
    assert F.cell_wording(_cond("S10", "slow", "t145", True)).startswith("beats both baselines on the slow path set at S10")
    assert F.cell_wording(_cond("S40", "fast", "t145", False)).startswith("does not beat both baselines")


# -- the reported arms ----------------------------------------------------------------------------------------------

def _rows(gated: str = "t145"):
    arms = ["draw_all", "obj_frustum", "obj_frustum_b", "t145", "t147"]
    ratio = {"draw_all": {"S10": 1.3, "S40": 1.2}, "obj_frustum": {"S10": 1.1, "S40": 1.05},
             "obj_frustum_b": {"S10": 1.001, "S40": 0.999}, "t145": {"S10": 0.9, "S40": 0.92},
             "t147": {"S10": 0.8, "S40": 0.85}}
    real = {"draw_all": True, "obj_frustum": True, "obj_frustum_b": False, "t145": True, "t147": True}
    winners = {"t145": "145_table_vs_live_occlusion", "t147": "147_one_mesh_table_normal_bins"}
    notes = {"obj_frustum_b": "A/A twin: not a method"}
    return F.reported_rows(gated, arms, ratio, real, winners, notes)


def test_reported_rows_give_the_gated_arm_ratio_one_and_others_against_it():
    rows = {r["name"]: r for r in _rows("t145")}
    assert rows["t145"]["ratio_vs_gated"] == {"S10": 1.0, "S40": 1.0}
    assert rows["t147"]["ratio_vs_gated"] == {"S10": 0.8, "S40": 0.85}
    assert rows["obj_frustum_b"]["real_method"] is False
    assert rows["draw_all"]["real_method"] is True and rows["draw_all"]["winner"] is None


def test_the_other_table_arm_is_marked_with_its_graduated_winner(tmp_path: Path):
    """The file names t147's winner (147, graduated). It is a sibling, not a blocker, when t147 is faster."""
    repo = tmp_path / "repo"
    (repo / "winning_ideas" / "147_one_mesh_table_normal_bins").mkdir(parents=True)
    RA.write_reported_arms(tmp_path / "run", gated="t145", arms=_rows("t145"), written_by="flow", evidence="test")
    obj = RA.read_reported_arms(tmp_path / "run")
    clean, reason = RA.decide(obj, repo)
    assert clean is True
    assert "147_one_mesh_table_normal_bins" in reason or "does not block" in reason


def test_a_faster_real_arm_without_a_graduated_winner_blocks(tmp_path: Path):
    arms = _rows("t145")
    for r in arms:
        if r["name"] == "t147":
            r["winner"] = None
    RA.write_reported_arms(tmp_path / "run", gated="t145", arms=arms, written_by="flow", evidence="test")
    clean, reason = RA.decide(RA.read_reported_arms(tmp_path / "run"), tmp_path)
    assert clean is False and "t147" in reason
