"""fail_section_check: read-only check of FAIL / BLOCKED / INCOMPLETE runs (made-up folders in a temp directory)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import breakdown as BD  # noqa: E402
import fail_section_check as FSC  # noqa: E402

BUDGET = {"decision_inference": 120.0, "feature_building": 30.0, "search": 0.0, "traversal": None,
          "draw": 850.0, "fallback": 0.0, "scoring": None}
ORACLE = {"method_us": 1000.0, "oracle_us": 800.0, "baseline_us": 1100.0}
SHARES = {"cache_hit": 0.7, "cache_miss": 0.2, "fallback": 0.1}


def verdict(name: str, v: str, day: str = "2026-11-18") -> dict:
    return {"idea": name, "verdict": v, "finished_utc": f"{day}T10:00:00+00:00"}


def make_run(root: Path, name: str, v: str = "FAIL", day: str = "2026-11-18", breakdown: bool = True,
             cls: str | None = "model", audit: bool = True, guard: bool = True, oracle=ORACLE,
             budget=BUDGET, notes: str | None = "synthetic") -> Path:
    """A run folder root/playground/_output/<name>/full with the chosen pieces."""
    run = root / "playground" / "_output" / name / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps(verdict(name, v, day)), encoding="utf-8")
    if breakdown:
        obj = BD.build(budget, oracle, SHARES, notes)
        if cls is not None:
            obj["class"] = cls
        (run / BD.FILE_NAME).write_text(json.dumps(obj), encoding="utf-8")
    if audit:
        (run / "failure_audit.md").write_text("# audit\n", encoding="utf-8")
    if guard:
        (run / "08_guard").mkdir()
        (run / "08_guard" / "guard_report.json").write_text("{}", encoding="utf-8")
    return run


def test_complete_run_has_no_missing_piece(tmp_path):
    run = make_run(tmp_path, "900_complete")
    row = FSC.check_run(run, verdict("900_complete", "FAIL"))
    assert row["breakdown"] and row["audit"] and row["guard_report"]
    assert row["class"] == "model"
    assert row["missing"] == []
    assert FSC.fmt(row) == (f"900_complete FAIL breakdown=yes audit=yes guard_report=yes class=model missing=none")


def test_missing_breakdown_is_reported(tmp_path):
    run = make_run(tmp_path, "901_nobreak", v="INCOMPLETE", breakdown=False)
    row = FSC.check_run(run, verdict("901_nobreak", "INCOMPLETE"))
    assert not row["breakdown"]
    assert row["class"] == "missing"
    assert "breakdown" in row["missing"]
    assert "class" not in row["missing"]  # no breakdown means the class is simply missing, listed once below
    assert row["class"] == "missing"
    assert "breakdown=no" in FSC.fmt(row)


def test_missing_class_is_reported(tmp_path):
    run = make_run(tmp_path, "902_noclass", cls=None)
    row = FSC.check_run(run, verdict("902_noclass", "FAIL"))
    assert row["breakdown"] is True
    assert row["class"] == "missing"
    assert "class" in row["missing"]
    assert "class=missing" in FSC.fmt(row)


def test_missing_audit_and_guard_are_reported(tmp_path):
    run = make_run(tmp_path, "903_bare", audit=False, guard=False)
    row = FSC.check_run(run, verdict("903_bare", "BLOCKED"))
    assert row["missing"] == ["audit", "guard_report"]
    assert "audit=no guard_report=no" in FSC.fmt(row)


def test_breakdown_without_headroom_or_split_reports_both(tmp_path):
    run = make_run(tmp_path, "904_thin", oracle=None, budget={c: None for c in BD.CATEGORIES}, notes=None)
    row = FSC.check_run(run, verdict("904_thin", "FAIL"))
    assert row["breakdown"] is True
    assert "phase_split" in row["missing"]
    assert "headroom" in row["missing"]


def test_stated_reason_replaces_phase_split(tmp_path):
    run = make_run(tmp_path, "905_reason", budget={c: None for c in BD.CATEGORIES}, notes="no phase split: one timer")
    row = FSC.check_run(run, verdict("905_reason", "FAIL"))
    assert "phase_split" not in row["missing"]


def test_invalid_breakdown_counts_as_missing(tmp_path):
    run = make_run(tmp_path, "906_bad")
    path = run / BD.FILE_NAME
    obj = json.loads(path.read_text(encoding="utf-8"))
    obj["schema"] = 99
    path.write_text(json.dumps(obj), encoding="utf-8")
    row = FSC.check_run(run, verdict("906_bad", "FAIL"))
    assert row["breakdown"] is False and "breakdown" in row["missing"]


def test_pass_run_is_skipped_in_collect(tmp_path):
    make_run(tmp_path, "907_pass", v="PASS", breakdown=False, audit=False, guard=False)
    make_run(tmp_path, "908_fail", v="FAIL")
    folders = sorted((tmp_path / "playground" / "_output").glob("*/full"))
    rows = FSC.collect(folders)
    assert [r["idea"] for r in rows] == ["908_fail"]


def test_strict_exit_code(tmp_path, capsys):
    # A complete run from 2026-11-18 and a bare run from 2026-11-19: strict fails on the newer one only.
    make_run(tmp_path, "910_old_bare", day="2026-11-18", breakdown=False, audit=False, guard=False)
    folder = tmp_path / "playground" / "_output" / "910_old_bare" / "full"
    assert FSC.main([str(folder), "--strict"]) == 0
    make_run(tmp_path, "911_new_bare", day="2026-11-19", breakdown=False, audit=False, guard=False)
    newer = tmp_path / "playground" / "_output" / "911_new_bare" / "full"
    assert FSC.main([str(newer)]) == 0
    assert FSC.main([str(newer), "--strict"]) == 1


def test_strict_passes_when_complete(tmp_path):
    run = make_run(tmp_path, "912_complete", day="2026-11-20")
    assert FSC.main([str(run), "--strict"]) == 0


def test_all_and_tsv_write_outside_run_folders(tmp_path, capsys):
    make_run(tmp_path, "913_a", v="FAIL", day="2026-11-20")
    make_run(tmp_path, "914_b", v="INCOMPLETE", breakdown=False)
    (tmp_path / "winning_ideas" / "_output" / "915_w" / "full").mkdir(parents=True)
    (tmp_path / "winning_ideas" / "_output" / "915_w" / "full" / "verdict.json").write_text(
        json.dumps(verdict("915_w", "PASS")), encoding="utf-8")
    out = tmp_path / "report" / "table.tsv"
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert FSC.main(["--all", "--repo", str(tmp_path), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8").splitlines()
    assert text[0].split("\t")[0] == "idea"
    assert len(text) == 3  # header plus two checked runs (the PASS is skipped)
    after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert [p for p in after if p not in before] == ["report", "report/table.tsv"]
    printed = capsys.readouterr().out
    assert "checked 2 FAIL/BLOCKED/INCOMPLETE runs; with a missing piece: 1" in printed


def test_needs_one_target(tmp_path):
    with pytest.raises(SystemExit):
        FSC.main([])
    with pytest.raises(SystemExit):
        FSC.main([str(tmp_path), "--all"])
