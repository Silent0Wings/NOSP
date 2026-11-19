"""breakdown.json (failure-breakdown standard): schema round trip, rejections, Markdown, CLI, and failure_audit use."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import breakdown as BD
import failure_audit as FA

BUDGET = {"decision_inference": 120.0, "feature_building": 30.0, "search": 0.0, "traversal": None,
          "draw": 850.0, "fallback": 0.0, "scoring": None}
ORACLE = {"method_us": 1000.0, "oracle_us": 800.0, "baseline_us": 1100.0}
SHARES = {"cache_hit": 0.7, "cache_miss": 0.2, "fallback": 0.1}


def make(out: Path, **kw):
    args = dict(budget_us=BUDGET, oracle_gap=ORACLE, path_shares=SHARES, notes="synthetic")
    args.update(kw)
    return BD.write_breakdown(out, **args)


def test_schema_round_trip(tmp_path):
    obj = make(tmp_path)
    back = BD.read_breakdown(tmp_path)
    assert back == obj
    assert back["schema"] == BD.SCHEMA == 1 and back["unit"] == "per_frame"
    assert BD.validate(back) == []
    assert set(back["budget_us"]) == set(BD.CATEGORIES)
    assert back["budget_total_us"] == pytest.approx(1000.0)
    assert back["budget_share"]["draw"] == pytest.approx(0.85)
    assert back["budget_share"]["search"] == 0.0 and back["budget_share"]["traversal"] is None
    g = back["oracle_gap"]
    assert g["method_vs_oracle"] == pytest.approx(1.25)
    assert g["method_vs_baseline"] == pytest.approx(1000 / 1100)
    assert g["realised_share_pct"] == pytest.approx(100 * 100 / 300)
    assert (tmp_path / BD.FILE_NAME).is_file()


def test_unknown_category_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown budget category"):
        make(tmp_path, budget_us={**BUDGET, "rendering": 5.0})
    assert not (tmp_path / BD.FILE_NAME).exists()
    obj = BD.build(BUDGET, ORACLE, SHARES)
    obj["budget_us"]["rendering"] = 5.0
    assert any("unknown category 'rendering'" in p for p in BD.validate(obj))


def test_shares_not_summing_to_one_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="sum to 1"):
        make(tmp_path, path_shares={"cache_hit": 0.7, "fallback": 0.2})
    obj = BD.build(BUDGET, ORACLE, SHARES)
    obj["path_shares"]["fallback"] = 0.2
    assert any("sum to 1" in p for p in BD.validate(obj))
    # within the 1e-6 tolerance is still valid
    assert BD.build(BUDGET, ORACLE, {"a": 0.5, "b": 0.5 + 5e-7})["path_shares"]["b"] == 0.5 + 5e-7


def test_missing_categories_are_null_and_listed(tmp_path):
    obj = make(tmp_path)
    assert obj["not_measured"] == ["traversal", "scoring"]
    assert obj["budget_us"]["traversal"] is None and obj["budget_share"]["traversal"] is None
    md = BD.render_markdown(obj)
    assert "| traversal | not measured | - |" in md


def test_tampered_share_and_null_rules_are_reported():
    obj = BD.build(BUDGET, ORACLE, SHARES)
    bad = copy.deepcopy(obj)
    bad["budget_share"]["draw"] = 0.5
    bad["not_measured"] = []
    bad["oracle_gap"]["method_vs_oracle"] = 9.0
    problems = BD.validate(bad)
    assert any("budget_share['draw']" in p for p in problems)
    assert any("not_measured" in p for p in problems)
    assert any("method_vs_oracle" in p for p in problems)
    assert BD.validate([1, 2]) == ["not a JSON object"]


def test_oracle_gap_is_optional_and_inputs_must_be_positive():
    obj = BD.build(BUDGET, None, SHARES)
    assert obj["oracle_gap"] is None and BD.validate(obj) == []
    assert "Oracle gap: not measured." in BD.render_markdown(obj)
    with pytest.raises(ValueError, match="oracle_gap"):
        BD.build(BUDGET, {"method_us": 1.0, "oracle_us": 0.0, "baseline_us": 2.0}, SHARES)


def test_markdown_renders_table_oracle_and_paths(tmp_path):
    md = BD.render_markdown(make(tmp_path))
    assert md.startswith("| category | time (per frame, us) | share |")
    assert "| draw | 850.0 | 85.0 % |" in md
    assert "Oracle gap: method 1000.0 us" in md and "realised 33.3 % of it" in md
    assert "| cache_hit | 70.0 % |" in md and "Notes: synthetic" in md


def test_cli_exit_codes(tmp_path, capsys):
    missing = tmp_path / "empty"
    missing.mkdir()
    assert BD.main(["--check", str(missing)]) == 1
    make(tmp_path / "ok")
    assert BD.main(["--check", str(tmp_path / "ok")]) == 0
    assert BD.main(["--show", str(tmp_path / "ok")]) == 0
    assert "| draw |" in capsys.readouterr().out
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / BD.FILE_NAME).write_text("{not json", encoding="utf-8")
    assert BD.main(["--check", str(bad_dir)]) == 2
    obj = json.loads((tmp_path / "ok" / BD.FILE_NAME).read_text(encoding="utf-8"))
    obj["budget_us"]["rendering"] = 1.0
    (bad_dir / BD.FILE_NAME).write_text(json.dumps(obj), encoding="utf-8")
    assert BD.main(["--check", str(bad_dir)]) == 2


# failure_audit on a temporary run folder shaped like a real one (verdict.json with key_metrics, state.json with
# stages carrying "seconds"; see playground/_output/124_occlusion_visible_part_lod/quick)
def run_folder(repo: Path, idea: str, verdict: str, km: dict) -> Path:
    run = repo / "playground" / "_output" / idea / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps({"idea": idea, "verdict": verdict, "passed": 0, "total": 3,
                                                  "detail": "1/3 pass", "key_metrics": km}), encoding="utf-8")
    (run / "state.json").write_text(json.dumps({"fingerprint": "x", "stages": {
        "source": {"seconds": 0.2}, "train": {"seconds": 300.0}, "draw": {"seconds": 600.0}}}), encoding="utf-8")
    return run


def test_audit_without_breakdown_prints_one_line(tmp_path):
    run_folder(tmp_path, "701_x", "FAIL", {"ratio": 1.01})
    res = FA.audit("701_x", repo=tmp_path)
    assert "breakdown" not in res and "breakdown_problems" not in res
    md = FA.render(res)
    assert "no breakdown.json (required for new ideas: tools/runq/breakdown.py)" in md
    assert "## Breakdown" not in md
    assert md.index("no breakdown.json") < md.index("## Where the run's time went")


def test_audit_with_breakdown_shows_table_first_and_first_guess(tmp_path):
    run = run_folder(tmp_path, "702_x", "FAIL", {"ratio": 1.01})
    BD.write_breakdown(run, budget_us={"draw": 900.0, "decision_inference": 100.0, "search": 0.0},
                       oracle_gap=ORACLE, path_shares={"cache_hit": 1.0})
    res = FA.audit("702_x", repo=tmp_path)
    assert res["breakdown_first_guess"] == "draw"
    assert res["cause_first_guess"] == ["other"]  # 33 % realised: headroom, so no change to the causes
    md = FA.render(res)
    assert md.index("## Breakdown (breakdown.json)") < md.index("## Where the run's time went")
    assert "First guess from the breakdown: largest category `draw`." in md
    assert "no breakdown.json" not in md


def test_no_headroom_reads_from_the_possible_gain(tmp_path):
    run = run_folder(tmp_path, "703_x", "FAIL", {"ratio": 1.01})
    # possible gain (1100 - 1085) / 1100 = 1.4 % of the baseline: under the 2 % room rule (PLAYGROUND_RULES section 14)
    BD.write_breakdown(run, budget_us={"draw": 1095.0}, oracle_gap={"method_us": 1095.0, "oracle_us": 1085.0,
                                                                    "baseline_us": 1100.0},
                       path_shares={"cache_hit": 1.0})
    res = FA.audit("703_x", repo=tmp_path)
    assert res["cause_first_guess"][0] == "no_headroom"
    assert "no headroom" in FA.render(res)


def test_a_large_possible_gain_poorly_realised_is_not_no_headroom(tmp_path):
    run = run_folder(tmp_path, "704_x", "FAIL", {"ratio": 1.01})
    # possible gain 27 % of the baseline, only 1.7 % of it realised: there IS room; the method failed to use it
    BD.write_breakdown(run, budget_us={"draw": 1095.0}, oracle_gap={"method_us": 1095.0, "oracle_us": 800.0,
                                                                    "baseline_us": 1100.0},
                       path_shares={"cache_hit": 1.0})
    res = FA.audit("704_x", repo=tmp_path)
    assert res["cause_first_guess"][0] != "no_headroom"

def test_a_broken_breakdown_file_is_named_and_the_audit_goes_on(tmp_path):
    run = run_folder(tmp_path, "705_x", "FAIL", {"ratio": 1.01})
    (run / "breakdown.json").write_text("{not json", encoding="utf-8")
    md = FA.render(FA.audit("705_x", repo=tmp_path))
    assert "INVALID" in md and "## Where the run's time went" in md


def test_out_option_writes_beside_the_run_folder_not_into_it(tmp_path):
    run = run_folder(tmp_path, "706_x", "FAIL", {"ratio": 1.01})
    before = sorted(p.name for p in run.iterdir())
    out = tmp_path / "elsewhere"
    assert FA.main(["706_x", "--repo", str(tmp_path), "--out", str(out)]) == 0
    assert sorted(p.name for p in run.iterdir()) == before
    assert (out / "failure_audit.md").exists() and (out / "failure_audit.json").exists()
