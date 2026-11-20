"""Idea 171: the reported-arms file of the flow (gated = the fastest passing cache arm) and the graduation check of
tools/runq on it. Made-up numbers only; no GPU, no tool run.

Two things are tested: the rule of tools/runq/reported_arms.py on the arms the flow writes, and the flow's own list
builder (flow_math.reported_arm_list), whose ratios must be the run's own ratios. The check itself reads the numbers it
is given: a file of made-up numbers with the gated arm fastest reads CLEAN (test_made_up_numbers...). Only the flow's
measured source stops that, which is what the builder test pins.
"""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
IDEA = HERE.parents[1]
REPO = HERE.parents[3]
for p in (IDEA / "scripts", REPO / "playground" / "_shared", REPO / "tools" / "runq"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import flow_math as F  # noqa: E402
import reported_arms as RA  # noqa: E402
from graduate_if_clean import check_arms  # noqa: E402

CFG = json.loads((IDEA / "configs" / "scene_visibility_caches_fixed.json").read_text(encoding="utf-8"))
ARMS = ["draw_all", "obj_frustum", "obj_frustum_b", "v3", "v2", "onion4"]
CACHE = ["v3", "v2", "onion4"]
SIZES = ["S10", "S160"]
WALK = ["mix_1", "mix_2"]


def runs(frame_ns_by_arm):
    """Per size and walk-through path, one seed: the frame times given per arm (made up)."""
    per_run, size_of, set_of = {}, {}, {}
    for s in SIZES:
        for path in WALK:
            key = f"{s}_walk_through_{path}_seed1337"
            per_run[key] = {a: {"frame_ns": v} for a, v in frame_ns_by_arm.items()}
            size_of[key], set_of[key] = s, "walk_through"
    return per_run, size_of, set_of


def gate_row(arm, med_obj, med_draw=None):
    med_draw = med_obj if med_draw is None else med_draw
    return {"unit": arm, "med_draw_all": med_draw, "hi_draw_all": med_draw, "med_obj_frustum": med_obj,
            "hi_obj_frustum": med_obj}


def passes(r):
    return r["med_draw_all"] < 1 and r["hi_draw_all"] < 1 and r["med_obj_frustum"] < 1 and r["hi_obj_frustum"] < 1


def file_of(gated, arms):
    obj = {"schema": 1, "gated": gated, "written_by": "flow", "evidence": "test", "arms": arms}
    assert RA.validate(obj) == []
    return obj


def flow_file(frame_ns_by_arm):
    """The flow's own steps on made-up frame times: the gate rows, the gated arm, then the arm list."""
    per_run, size_of, set_of = runs(frame_ns_by_arm)
    walk_keys = [k for k in per_run if set_of[k] == "walk_through"]
    rows = []
    for arm in CACHE:
        # worst size of arm / obj_frustum and of arm / draw_all (the reported ratios are base / arm, so invert)
        worst_fr = 1.0 / min(F.reported_ratios(per_run, walk_keys, "obj_frustum", arm, SIZES, size_of).values())
        worst_dr = 1.0 / min(F.reported_ratios(per_run, walk_keys, "draw_all", arm, SIZES, size_of).values())
        rows.append(gate_row(arm, worst_fr, med_draw=worst_dr))
    gated = F.pick_gated(rows, passes, CFG["gated_default"])
    arms = F.reported_arm_list(per_run, walk_keys, ARMS, gated, SIZES, size_of, CACHE, CFG["sibling_winners"],
                               CFG["aa_arm"])
    return gated, arms, per_run, walk_keys, size_of


def test_gated_arm_is_the_fastest_passing_cache_arm_and_the_file_is_clean():
    gated, arms, _, _, _ = flow_file({"draw_all": 130.0, "obj_frustum": 100.0, "obj_frustum_b": 100.5,
                                      "v3": 80.0, "v2": 70.0, "onion4": 110.0})
    assert gated == "v2"
    names = {a["name"] for a in arms}
    assert "v2" not in names and {"draw_all", "obj_frustum", "obj_frustum_b", "v3", "onion4"} <= names
    clean, reason = RA.decide(file_of(gated, arms), REPO)
    assert clean, reason


def test_twin_is_not_a_method_and_baselines_have_no_winner():
    _, arms, _, _, _ = flow_file({"draw_all": 130.0, "obj_frustum": 100.0, "obj_frustum_b": 90.0,
                                  "v3": 80.0, "v2": 70.0, "onion4": 110.0})
    by = {a["name"]: a for a in arms}
    assert by["obj_frustum_b"]["real_method"] is False
    assert by["obj_frustum"]["winner"] is None and by["draw_all"]["real_method"] is True
    assert by["v3"]["winner"] == CFG["sibling_winners"]["v3"]


def test_faster_real_baseline_still_blocks():
    gated, arms, _, _, _ = flow_file({"draw_all": 60.0, "obj_frustum": 100.0, "obj_frustum_b": 100.0,
                                      "v3": 80.0, "v2": 70.0, "onion4": 110.0})
    clean, reason = RA.decide(file_of(gated, arms), REPO)
    assert not clean and "draw_all" in reason


def test_faster_cache_arm_with_a_graduated_winner_is_a_note_not_a_block():
    obj = file_of("v2", [
        {"name": "onion4", "ratio_vs_gated": {"S10": 0.9, "S160": 1.1}, "real_method": True,
         "winner": CFG["sibling_winners"]["onion4"], "note": "t"},
        {"name": "obj_frustum", "ratio_vs_gated": {"S10": 1.4, "S160": 1.4}, "real_method": True, "winner": None,
         "note": "t"}])
    clean, reason = RA.decide(obj, REPO)
    assert clean, reason
    assert "graduated" in reason


def test_faster_cache_arm_without_a_graduated_winner_blocks():
    obj = file_of("v2", [
        {"name": "onion4", "ratio_vs_gated": {"S10": 0.9}, "real_method": True, "winner": "999_not_graduated", "note": "t"},
        {"name": "obj_frustum", "ratio_vs_gated": {"S10": 1.4}, "real_method": True, "winner": None, "note": "t"}])
    clean, reason = RA.decide(obj, REPO)
    assert not clean and "999_not_graduated" in reason


def test_the_format_of_idea_167_would_have_blocked_a_clean_pass():
    """Idea 167 named obj_frustum as the gated arm and listed the cache arms, which beat it, with no winner: NOT CLEAN.
    That is why the gated arm is the fastest passing cache arm now."""
    old = file_of("obj_frustum", [
        {"name": "v2", "ratio_vs_gated": {"S10": 0.7, "S160": 0.7}, "real_method": True, "winner": None, "note": "t"},
        {"name": "draw_all", "ratio_vs_gated": {"S10": 1.3, "S160": 1.3}, "real_method": True, "winner": None, "note": "t"}])
    clean, reason = RA.decide(old, REPO)
    assert not clean and "v2 is faster" in reason


def test_made_up_numbers_read_as_clean_when_the_gated_arm_is_fastest():
    """The check reads the numbers in the file. With the gated arm fastest, made-up ratios (every other arm slower, the
    twin slower too) read CLEAN. The protection is the source of the numbers: see the builder test below."""
    made_up = file_of("v3", [
        {"name": "v2", "ratio_vs_gated": {"S10": 1.2, "S160": 1.3}, "real_method": True, "winner": None, "note": "made up"},
        {"name": "onion4", "ratio_vs_gated": {"S10": 1.5, "S160": 1.6}, "real_method": True, "winner": None, "note": "made up"},
        {"name": "obj_frustum", "ratio_vs_gated": {"S10": 1.4, "S160": 1.4}, "real_method": True, "winner": None, "note": "m"}])
    clean, _ = RA.decide(made_up, REPO)
    assert clean  # the documented limit of the check


def test_reported_arm_list_takes_its_ratios_from_the_runs_own_frame_times():
    _, arms, _, _, _ = flow_file({"draw_all": 130.0, "obj_frustum": 100.0, "obj_frustum_b": 101.0,
                                  "v3": 80.0, "v2": 70.0, "onion4": 110.0})
    by = {a["name"]: a for a in arms}
    assert by["obj_frustum"]["ratio_vs_gated"]["S10"] == pytest.approx(100.0 / 70.0)
    assert by["draw_all"]["ratio_vs_gated"]["S160"] == pytest.approx(130.0 / 70.0)
    assert by["onion4"]["ratio_vs_gated"]["S10"] == pytest.approx(110.0 / 70.0)


def test_check_arms_reads_the_written_file_through_the_graduation_check(tmp_path):
    gated, arms, _, _, _ = flow_file({"draw_all": 130.0, "obj_frustum": 100.0, "obj_frustum_b": 100.0,
                                      "v3": 80.0, "v2": 70.0, "onion4": 110.0})
    RA.write_reported_arms(tmp_path, gated=gated, arms=arms, written_by="flow", evidence="test")
    check = check_arms(tmp_path, REPO, None)
    assert check.ok, check.evidence


def test_a_missing_file_with_no_unearned_field_is_not_clean(tmp_path):
    assert not check_arms(tmp_path, REPO, None).ok
