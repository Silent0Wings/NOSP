"""reported_arms.py: schema round trip, the blocking rule, sibling winners, tiers, the CLI, and its use by
graduate_if_clean's arms check (temporary repo folders only)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import graduate_if_clean as G
import reported_arms as R

IDEA = "900_x"
SIBLING = "125_occlusion_live_cache_rebuilt"


def arm(name, ratio, real=True, winner=None, note=None):
    a = {"name": name, "ratio_vs_gated": ratio, "real_method": real, "winner": winner}
    if note is not None:
        a["note"] = note
    return a


def obj(arms, gated="gated_arm"):
    return {"schema": 1, "gated": gated, "written_by": "flow", "evidence": "test", "arms": arms}


def make_repo(root: Path, winners=()) -> Path:
    for w in winners:
        (root / "winning_ideas" / w).mkdir(parents=True)
    return root


VERDICT_OK = {"idea": IDEA, "verdict": "PASS", "exit_code": 0, "mode": "full", "passed": 3, "total": 3,
              "gate": "for every tier ...", "detail": "3/3 pass", "unearned": [], "key_metrics": {},
              "finished_utc": "2026-11-19T00:00:00+00:00"}


# ------------------------------------------------------------------------------------------------ schema

def test_schema_round_trip(tmp_path):
    arms = [arm("whole", {"T100k": 1.7, "T250k": 1.6}), arm("oracle", 0.8, real=False, note="label source"),
            arm("sibling", 0.9, winner=SIBLING)]
    path = R.write_reported_arms(tmp_path, "gated_arm", arms, "flow", "playground/x/run.py")
    assert path == tmp_path / "reported_arms.json"
    back = R.read_reported_arms(tmp_path)
    assert back == {**obj(arms), "written_by": "flow", "evidence": "playground/x/run.py"}
    assert R.validate(back) == []
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == 1


def test_read_missing_file_is_none(tmp_path):
    assert R.read_reported_arms(tmp_path) is None


def test_write_refuses_invalid_content(tmp_path):
    with pytest.raises(ValueError):
        R.write_reported_arms(tmp_path, "gated_arm", [arm("bad", 0)], "flow", "e")
    assert not (tmp_path / "reported_arms.json").exists()


@pytest.mark.parametrize("change, text", [
    ({"schema": 2}, "schema is 2"),
    ({"written_by": "me"}, "written_by"),
    ({"gated": ""}, "gated"),
    ({"evidence": None}, "evidence"),
    ({"extra": 1}, "unknown key 'extra'"),
    ({"arms": "x"}, "arms must be a list"),
])
def test_validate_top_level_problems(change, text):
    o = copy.deepcopy(obj([arm("a", 1.5)]))
    o.update(change)
    assert any(text in p for p in R.validate(o)), R.validate(o)


@pytest.mark.parametrize("bad, text", [
    (arm("a", -1), "ratio_vs_gated"),
    (arm("a", True), "ratio_vs_gated"),
    (arm("a", {}), "map is empty"),
    (arm("a", {"T100k": "x"}), "tier 'T100k'"),
    (arm("a", 1.0, real="yes"), "real_method"),
    (arm("a", 1.0, winner="../evil"), "winner"),
    (arm("a", 1.0, note=3), "note"),
    ({"name": "a", "ratio_vs_gated": 1.0, "real_method": True}, "missing key 'winner'"),
])
def test_validate_arm_problems(bad, text):
    assert any(text in p for p in R.validate(obj([bad]))), R.validate(obj([bad]))


def test_validate_duplicate_arm_names():
    assert any("duplicate" in p for p in R.validate(obj([arm("a", 1.5), arm("a", 1.2)])))


def test_validate_not_an_object():
    assert R.validate([1, 2]) == ["not a JSON object"]


# ------------------------------------------------------------------------------------------------ the rule

def test_faster_real_arm_blocks(tmp_path):
    clean, reason = R.decide(obj([arm("table_fast", 0.9)]), make_repo(tmp_path))
    assert not clean and "table_fast is faster than gated_arm (pooled 0.900)" in reason


def test_faster_oracle_does_not_block(tmp_path):
    clean, reason = R.decide(obj([arm("oracle", 0.5, real=False)]), make_repo(tmp_path))
    assert clean and "no real arm reported faster" in reason


def test_equal_ratio_does_not_block(tmp_path):
    assert R.decide(obj([arm("same", 1.0)]), make_repo(tmp_path))[0]


def test_faster_sibling_winner_does_not_block_and_is_named(tmp_path):
    repo = make_repo(tmp_path, winners=[SIBLING])
    o = obj([arm("fixed_mask", 0.5, winner=SIBLING), arm("whole", 2.0)])
    clean, reason = R.decide(o, repo)
    assert clean and SIBLING in reason and "does not block" in reason
    assert R.sibling_notes(o, repo) == [f"fixed_mask is faster (pooled 0.500); its winner {SIBLING} is graduated, "
                                        "so it does not block"]


def test_faster_winner_without_folder_blocks(tmp_path):
    clean, reason = R.decide(obj([arm("fixed_mask", 0.5, winner=SIBLING)]), make_repo(tmp_path))
    assert not clean and f"winner {SIBLING} is not graduated" in reason


def test_per_tier_one_tier_below_one_blocks(tmp_path):
    clean, reason = R.decide(obj([arm("v2", {"T100k": 1.4, "T250k": 0.97, "T500k": 1.1})]), make_repo(tmp_path))
    assert not clean and "(T250k 0.970)" in reason


def test_per_tier_all_at_or_above_one_is_clean(tmp_path):
    assert R.decide(obj([arm("v2", {"T100k": 1.4, "T250k": 1.0})]), make_repo(tmp_path))[0]


def test_invalid_object_is_not_clean(tmp_path):
    clean, reason = R.decide(obj([arm("a", 0)]), make_repo(tmp_path))
    assert not clean and reason.startswith("invalid reported_arms.json")


# ------------------------------------------------------------------------------------------------ command line

def test_cli_clean_blocked_missing_invalid(tmp_path, capsys):
    run = tmp_path / "run"
    assert R.main(["--check", str(run), "--repo", str(tmp_path)]) == 1
    R.write_reported_arms(run, "gated_arm", [arm("a", 1.5)], "flow", "e")
    capsys.readouterr()
    assert R.main(["--check", str(run), "--repo", str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("CLEAN:")
    R.write_reported_arms(run, "gated_arm", [arm("a", 0.5)], "main-session audit", "by hand")
    assert R.main(["--check", str(run), "--repo", str(tmp_path)]) == 4
    (run / "reported_arms.json").write_text("{not json", encoding="utf-8")
    assert R.main(["--check", str(run), "--repo", str(tmp_path)]) == 2
    (run / "reported_arms.json").write_text(json.dumps({"schema": 1}), encoding="utf-8")
    assert R.main(["--check", str(run), "--repo", str(tmp_path)]) == 2
    assert "missing key 'gated'" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ graduate_if_clean

def make_idea(root: Path, verdict=VERDICT_OK) -> Path:
    pg = root / "playground" / IDEA
    (pg / "configs").mkdir(parents=True)
    (pg / "configs" / "c.json").write_text(json.dumps({"gate": {"declared": True}}), encoding="utf-8")
    run = root / "playground" / "_output" / IDEA / "full"
    run.mkdir(parents=True)
    if verdict is not None:
        (run / "verdict.json").write_text(json.dumps(verdict), encoding="utf-8")
    (run / "hardware_run.json").write_text(json.dumps({"status": "VALID"}), encoding="utf-8")
    (root / "doc" / "ideas").mkdir(parents=True)
    (root / "doc" / "ideas" / "catalog.json").write_text(json.dumps({"ideas": [{"id": IDEA}]}), encoding="utf-8")
    return run


def arms_check(root: Path):
    res = G.evaluate(root, IDEA, integrity=lambda repo, idea: "OK")
    return next(c for c in res if c.name == "arms")


def test_graduate_uses_file_when_clean(tmp_path):
    run = make_idea(tmp_path)
    R.write_reported_arms(run, "gated_arm", [arm("whole", 1.8), arm("oracle", 0.7, real=False)], "flow", "e")
    c = arms_check(tmp_path)
    assert c.ok and not c.note


def test_graduate_file_blocks_even_when_verdict_says_clean(tmp_path):
    run = make_idea(tmp_path)
    R.write_reported_arms(run, "gated_arm", [arm("table_fast", 0.9)], "flow", "e")
    c = arms_check(tmp_path)
    assert not c.ok and "table_fast is faster" in c.evidence


def test_graduate_faster_sibling_is_a_note(tmp_path, capsys):
    run = make_idea(tmp_path)
    (tmp_path / "winning_ideas" / SIBLING).mkdir(parents=True)
    R.write_reported_arms(run, "gated_arm", [arm("fixed_mask", 0.5, winner=SIBLING)], "flow", "e")
    c = arms_check(tmp_path)
    assert c.ok and c.note and SIBLING in c.evidence
    assert G.main([IDEA], repo=tmp_path, integrity=lambda r, i: "OK",
                  graduate=lambda *a: 0) == 0
    out = capsys.readouterr().out
    assert "NOTE arms: no real arm blocks; fixed_mask is faster" in out and "CLEAN (not applied" in out


def test_graduate_invalid_file_is_fail_naming_problems(tmp_path):
    run = make_idea(tmp_path)
    (run / "reported_arms.json").write_text(json.dumps(obj([arm("a", 1.5, winner="../x")])), encoding="utf-8")
    c = arms_check(tmp_path)
    assert not c.ok and "invalid reported_arms.json" in c.evidence and "winner" in c.evidence


def test_graduate_unparseable_file_is_fail(tmp_path):
    run = make_idea(tmp_path)
    (run / "reported_arms.json").write_text("{", encoding="utf-8")
    c = arms_check(tmp_path)
    assert not c.ok and "invalid reported_arms.json" in c.evidence


def test_graduate_falls_back_to_unearned_without_file(tmp_path):
    make_idea(tmp_path)
    c = arms_check(tmp_path)
    assert c.ok and "no arm reported" in c.evidence
    other = tmp_path / "other"
    make_idea(other, verdict={**VERDICT_OK, "unearned": ["arm 'x' 0.9 < gated"]})
    c2 = arms_check(other)
    assert not c2.ok and "reported unearned" in c2.evidence


def test_graduate_neither_file_nor_unearned_is_cannot_tell(tmp_path):
    make_idea(tmp_path, verdict={k: v for k, v in VERDICT_OK.items() if k != "unearned"})
    c = arms_check(tmp_path)
    assert not c.ok
    assert c.evidence == ("cannot tell: no reported_arms.json and no 'unearned' field: "
                          "write one with tools/runq/reported_arms.py")
