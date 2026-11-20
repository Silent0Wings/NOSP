"""Idea 175: the reported-arms file (tools/runq/reported_arms.py) built by the flow's own list builder, read by the
graduation check's arm test on made-up numbers. Only sibling winners faster than the gated arm may stay clean."""
import json

import conftest  # noqa: F401
import pytest

import flow_math as F
import reported_arms as RA
from graduate_if_clean import check_arms

import run_flow  # noqa: F401  (declarations only)

SIBLING = {"only_171": "171_scene_visibility_caches_fixed", "only_168": "168_scene_stored_tables",
           "only_169": "169_scene_shadow_tables"}
WINNERS = {"plain": None, "plain_b": None, "all_all": None, "comb_a": None, "comb_b": None, **SIBLING}


def _per_run(values):
    """values: arm -> frame ns for one walk-through run at S10 (seed 1337)."""
    return {"S10_walk_through_mix_1_seed1337": {a: {"frame_ns": v} for a, v in values.items()}}


def _arms(values, gated="comb_a"):
    per = _per_run(values)
    walk = ["S10_walk_through_mix_1_seed1337"]
    size_of = {"S10_walk_through_mix_1_seed1337": "S10"}
    return F.reported_arm_list(per, walk, list(values), gated, ["S10"], size_of, WINNERS, "plain_b",
                               ["plain", "all_all"])


def _write(tmp_path, arms, gated="comb_a"):
    RA.write_reported_arms(tmp_path, gated=gated, arms=arms, written_by="flow", evidence="made-up numbers (test)")
    return RA.read_reported_arms(tmp_path)


def test_only_sibling_winners_faster_reads_clean(tmp_path):
    values = {"comb_a": 900.0, "plain": 1000.0, "plain_b": 1001.0, "all_all": 1100.0,
              "comb_b": 950.0, "only_171": 920.0, "only_168": 1000.0, "only_169": 1200.0}
    # Only the single winner 171 is faster than comb_a, and it is a graduated sibling.
    values["only_171"] = 880.0
    obj = _write(tmp_path, _arms(values))
    clean, reason = RA.decide(obj, tmp_path)  # repo-less: winning folders are looked up under tmp_path
    assert clean is False  # tmp_path has no winning_ideas folders: the sibling is not graduated here
    repo = tmp_path / "repo"
    (repo / "winning_ideas" / SIBLING["only_171"]).mkdir(parents=True)
    clean, reason = RA.decide(obj, repo)
    assert clean is True, reason
    assert "graduated" in reason


def test_a_faster_combined_arm_blocks_the_file(tmp_path):
    values = {"comb_a": 900.0, "plain": 1000.0, "plain_b": 1001.0, "all_all": 1100.0,
              "comb_b": 850.0, "only_171": 1000.0, "only_168": 1000.0, "only_169": 1000.0}
    obj = _write(tmp_path, _arms(values))
    clean, reason = RA.decide(obj, tmp_path)
    assert clean is False
    assert "comb_b" in reason


def test_a_faster_baseline_blocks_the_file(tmp_path):
    values = {"comb_a": 900.0, "plain": 800.0, "plain_b": 801.0, "all_all": 1100.0,
              "comb_b": 1000.0, "only_171": 1000.0, "only_168": 1000.0, "only_169": 1000.0}
    obj = _write(tmp_path, _arms(values))
    clean, _ = RA.decide(obj, tmp_path)
    assert clean is False


def test_the_twin_is_never_a_method(tmp_path):
    values = {"comb_a": 900.0, "plain": 1000.0, "plain_b": 700.0, "all_all": 1100.0,
              "comb_b": 1000.0, "only_171": 1000.0, "only_168": 1000.0, "only_169": 1000.0}
    arms = _arms(values)
    twin = [a for a in arms if a["name"] == "plain_b"][0]
    assert twin["real_method"] is False and twin["winner"] is None
    obj = _write(tmp_path, arms)
    clean, _ = RA.decide(obj, tmp_path)
    assert clean is True  # a faster twin does not block


def test_graduation_check_reads_the_same_file(tmp_path):
    values = {"comb_a": 900.0, "plain": 1000.0, "plain_b": 1001.0, "all_all": 1100.0,
              "comb_b": 1000.0, "only_171": 880.0, "only_168": 1000.0, "only_169": 1000.0}
    _write(tmp_path, _arms(values))
    chk = check_arms(tmp_path, tmp_path, None)  # the graduation check's arm test
    assert chk.ok is False  # 171 is not a graduated folder under this made-up repo
    repo = tmp_path / "repo"
    (repo / "winning_ideas" / SIBLING["only_171"]).mkdir(parents=True)
    chk = check_arms(tmp_path, repo, None)
    assert chk.ok is True


def test_the_file_is_valid_by_the_standard_schema(tmp_path):
    values = {"comb_a": 900.0, "plain": 1000.0, "plain_b": 1001.0, "all_all": 1100.0,
              "comb_b": 1000.0, "only_171": 1000.0, "only_168": 1000.0, "only_169": 1000.0}
    obj = _write(tmp_path, _arms(values))
    assert RA.validate(obj) == []
    raw = json.loads((tmp_path / "reported_arms.json").read_text(encoding="utf-8"))
    assert raw["gated"] == "comb_a" and raw["schema"] == 1
    assert {a["name"] for a in raw["arms"]} == {"plain", "plain_b", "all_all", "comb_b", "only_171", "only_168", "only_169"}
