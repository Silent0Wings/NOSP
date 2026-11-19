"""graduate_if_clean.py on fake idea trees: every failing check, the clean case, --apply (graduate_idea is faked)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import graduate_if_clean as G

IDEA = "900_x"

VERDICT_OK = {"idea": IDEA, "verdict": "PASS", "exit_code": 0, "mode": "full", "passed": 3, "total": 3,
              "gate": "for every tier ...", "detail": "every tier must satisfy a < 1: 3/3 pass",
              "unearned": [], "key_metrics": {"a_T100k": 0.9}, "finished_utc": "2026-11-17T00:20:00+00:00"}


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def make_tree(root: Path, verdict=VERDICT_OK, hardware="VALID", configs=None, catalog_graduated=False) -> Path:
    """A fake repo: playground/<idea>/configs, playground/_output/<idea>/full, doc/ideas/catalog.json."""
    pg = root / "playground" / IDEA
    (pg / "configs").mkdir(parents=True)
    (pg / "scripts").mkdir()
    cfgs = [{"gate": {"declared": True}}] if configs is None else configs
    for i, c in enumerate(cfgs):
        write_json(pg / "configs" / f"c{i}.json", c)
    run = root / "playground" / "_output" / IDEA / "full"
    run.mkdir(parents=True)
    if verdict is not None:
        write_json(run / "verdict.json", copy.deepcopy(verdict))
    if hardware is not None:
        write_json(run / "hardware_run.json", {"status": hardware, "started_utc": "2026-11-16T23:08:49+00:00"})
    entry = {"id": IDEA, "one_line": "x"}
    if catalog_graduated:
        entry["graduated"] = "winning_ideas/900_x/"
    write_json(root / "doc" / "ideas" / "catalog.json", {"families": [], "ideas": [entry]})
    return root


def checks_by_name(root: Path, integrity="OK"):
    res = G.evaluate(root, IDEA, integrity=lambda repo, idea: integrity)
    return {c.name: c for c in res}


def run_main(root: Path, *args, integrity="OK", graduate=None):
    calls = []

    def fake_graduate(repo, idea, evidence):
        calls.append((idea, evidence))
        return 0 if graduate is None else graduate

    rc = G.main([IDEA, *args], repo=root, integrity=lambda repo, idea: integrity, graduate=fake_graduate)
    return rc, calls


# ------------------------------------------------------------------------------------------------ the clean case

def test_clean_case_all_checks_pass(tmp_path, capsys):
    root = make_tree(tmp_path)
    res = checks_by_name(root)
    assert all(c.ok for c in res.values()), {n: c.evidence for n, c in res.items()}
    rc, calls = run_main(root)
    out = capsys.readouterr().out
    assert rc == 0 and "CLEAN (not applied" in out and calls == []
    assert "PASS verdict: PASS 3/3, mode full" in out and "PASS hardware: record VALID" in out
    assert not (root / "winning_ideas").exists()           # nothing written without --apply


def test_clean_apply_calls_graduate_with_the_verdict_line(tmp_path, capsys):
    root = make_tree(tmp_path)
    rc, calls = run_main(root, "--apply")
    assert rc == 0 and len(calls) == 1
    idea, evidence = calls[0]
    assert idea == IDEA and evidence.startswith("full run PASS 3/3: every tier must satisfy")
    assert "\n" not in evidence
    assert "CLEAN and GRADUATED" in capsys.readouterr().out


def test_apply_failure_of_graduate_idea_is_exit_2(tmp_path):
    root = make_tree(tmp_path)
    rc, calls = run_main(root, "--apply", graduate=3)
    assert rc == 2 and len(calls) == 1


def test_integrity_review_passes_with_a_note(tmp_path, capsys):
    root = make_tree(tmp_path)
    rc, _ = run_main(root, integrity="REVIEW: C6 verdict-is-not-trivial: the sample is small")
    out = capsys.readouterr().out
    assert rc == 0 and "NOTE integrity: REVIEW: C6" in out


# ------------------------------------------------------------------------------------------------ each failing check

def not_clean(root: Path, capsys, check: str, *args, integrity="OK"):
    rc, calls = run_main(root, *args, integrity=integrity)
    out = capsys.readouterr().out
    assert rc == 4, out
    assert calls == []                                       # NOT CLEAN never graduates, --apply or not
    assert "NOT CLEAN: park for the owner" in out
    assert f"FAIL {check}:" in out
    assert not list((root / "winning_ideas").glob("*/GRADUATION.md"))   # no record written
    return out


def test_verdict_not_pass(tmp_path, capsys):
    v = {**VERDICT_OK, "verdict": "FAIL", "passed": 1}
    not_clean(make_tree(tmp_path, verdict=v), capsys, "verdict")


def test_verdict_not_full_mode(tmp_path, capsys):
    v = {**VERDICT_OK, "mode": "quick"}
    not_clean(make_tree(tmp_path, verdict=v), capsys, "verdict", "--apply")


def test_no_verdict_file(tmp_path, capsys):
    out = not_clean(make_tree(tmp_path, verdict=None), capsys, "verdict")
    assert "no full/verdict.json" in out


def test_hardware_invalid(tmp_path, capsys):
    out = not_clean(make_tree(tmp_path, hardware="INVALID: measured under foreign load"), capsys, "hardware")
    assert "INVALID: measured under foreign load" in out


def test_hardware_preflight_ran_anyway_is_not_valid(tmp_path, capsys):
    not_clean(make_tree(tmp_path, hardware="PREFLIGHT FAIL (P4 load), ran anyway"), capsys, "hardware")


def test_no_hardware_record(tmp_path, capsys):
    out = not_clean(make_tree(tmp_path, hardware=None), capsys, "hardware")
    assert "no full/hardware_run.json" in out


def test_hardware_invalid_flag_blocks_even_with_valid_record(tmp_path, capsys):
    root = make_tree(tmp_path)
    flags = root / "tools" / "runq" / "state" / "flags"
    flags.mkdir(parents=True)
    (flags / f"{IDEA}__full.HARDWARE_INVALID").write_text("INVALID: measured under foreign load\n", encoding="utf-8")
    out = not_clean(root, capsys, "hardware")
    assert "flag" in out and "HARDWARE_INVALID" in out


@pytest.mark.parametrize("summary", ["BROKEN: C4 verdict-matches-gate: a direct ctx.decide",
                                     "UNKNOWN: integrity output unreadable (exit 1)"])
def test_integrity_broken_or_unknown(tmp_path, capsys, summary):
    not_clean(make_tree(tmp_path), capsys, "integrity", integrity=summary)


def test_arms_not_reported_cannot_tell(tmp_path, capsys):
    v = {k: val for k, val in VERDICT_OK.items() if k != "unearned"}
    out = not_clean(make_tree(tmp_path, verdict=v), capsys, "arms")
    assert "cannot tell" in out


def test_arm_reported_faster_is_not_clean(tmp_path, capsys):
    v = {**VERDICT_OK, "unearned": ["arm 'table' 0.97 < gated 1.02"]}
    out = not_clean(make_tree(tmp_path, verdict=v), capsys, "arms")
    assert "reported unearned" in out


def test_gate_proposed(tmp_path, capsys):
    root = make_tree(tmp_path, configs=[{"gate": {"declared": False}, "gate_status": "PROPOSED [need revision]"}])
    not_clean(root, capsys, "gate")


def test_gate_declared_false(tmp_path, capsys):
    not_clean(make_tree(tmp_path, configs=[{"gate": {"declared": False}}]), capsys, "gate")


def test_gate_no_declaration_at_all(tmp_path, capsys):
    not_clean(make_tree(tmp_path, configs=[{"gate_status": "owner proposal accepted"}]), capsys, "gate")


@pytest.mark.parametrize("configs", [
    [{"gate_status": "DECLARED by the owner 2026-11-13"}],
    [{"gate_status": "declared 2026-11-13"}],
    [{"gate": {"declared": True}}],
])
def test_gate_declared_forms(tmp_path, configs):
    res = checks_by_name(make_tree(tmp_path / "t", configs=configs))
    assert res["gate"].ok


def test_already_graduated_by_folder(tmp_path, capsys):
    root = make_tree(tmp_path)
    (root / "winning_ideas" / IDEA).mkdir(parents=True)
    not_clean(root, capsys, "graduated")


def test_already_graduated_by_catalog(tmp_path, capsys):
    not_clean(make_tree(tmp_path, catalog_graduated=True), capsys, "graduated")


def test_missing_idea_folder_is_exit_2(tmp_path, capsys):
    rc, calls = run_main(tmp_path)
    assert rc == 2 and calls == []
    assert "no such playground folder" in capsys.readouterr().out


def test_every_failing_check_is_listed(tmp_path, capsys):
    root = make_tree(tmp_path, hardware="INVALID: load", verdict={**VERDICT_OK, "unearned": ["x"]})
    rc, _ = run_main(root, integrity="BROKEN: C1 no-fake-data: a hit")
    out = capsys.readouterr().out
    assert rc == 4
    for name in ("hardware", "integrity", "arms"):
        assert f"FAIL {name}:" in out
    assert "FAIL verdict" not in out

def test_a_top_level_declared_flag_counts_as_a_declared_gate():
    import graduate_if_clean as G
    assert G.gate_declared([{"declared": True, "declared_note": "DECLARED by the owner"}], None).ok
    assert not G.gate_declared([{"declared": False}], None).ok
