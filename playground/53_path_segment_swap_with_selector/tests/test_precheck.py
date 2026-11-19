"""
Unit tests for idea 53's pre-check: a pass needs the headline lambda, a missing or stale record is
INCOMPLETE and never a FAIL, and the unbuilt stages stay declared. Records here are small fixtures in
a scratch folder and their numbers never leave the tests; one test reads idea 26's real record,
read-only. No C++ binary.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import recorded_gate1 as R  # noqa: E402
import run_flow as flow  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402
from pipeline import GateFailed, Incomplete, Pipeline  # noqa: E402

OK = SimpleNamespace(status="OK", reason="")


def cell(regime, lam, best=0.05, whole=-0.02, passed=False):
    return {"regime": regime, "lambda_multiplier": lam, "gain_vs_best_single": best, "gain_vs_whole_path": whole,
            "pass": passed}


def write_record(root: Path, cells, passing, mode="full", tool_verdict="PASS", stages=("gate1_great_circle",)):
    doc = {"cells": cells, "passing_lambdas": passing, "threshold": 0.01, "verdict": tool_verdict}
    gate1 = root / "04_gate1_great_circle" / "great_circle" / "gate1.json"
    gate1.parent.mkdir(parents=True, exist_ok=True)
    gate1.write_text(json.dumps(doc), encoding="utf-8")
    metrics = {f"gate1_great_circle_{k}": v for k, v in R.gate1_metrics(doc, flow.REGIMES).items()}
    verdict = {"verdict": "FAIL", "mode": mode, "key_metrics": metrics, "finished_utc": "fixture",
               "provenance": {"stages": [{"name": s} for s in stages], "binaries": []}}
    (root / "verdict.json").write_text(json.dumps(verdict), encoding="utf-8")
    return gate1


def lambda_zero_only():
    return [cell("R1HalfFrameTest", 0.0, 0.16, 0.017, True), cell("R2Test", 0.0, 0.15, 0.009),
            cell("R1HalfFrameTest", 1.0), cell("R2Test", 1.0)]


@pytest.fixture
def run_stage(tmp_path, monkeypatch):
    """The real stage, on a scratch source record. Its check of idea 26's verdict is stubbed OK unless
    a test swaps it, so these tests depend on no real output."""
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(flow, "source_root", lambda: source)
    monkeypatch.setattr(flow, "_source_legitimacy", lambda: OK)
    monkeypatch.setattr(fc, "BINARY_LEDGER", [])
    ctx = SimpleNamespace(stage_dir=tmp_path, metrics={}, mode="full")
    def go():
        return flow.precheck_stage().fn(ctx)
    go.source, go.ctx = source, ctx
    return go


def test_lambda_zero_pass_is_nothing_to_learn_despite_the_tools_pass(run_stage):
    write_record(run_stage.source, lambda_zero_only(), [0.0], tool_verdict="PASS")
    with pytest.raises(GateFailed) as failed:
        run_stage()
    assert "nothing to learn" in failed.value.detail and "PROVISIONAL" in failed.value.detail
    assert run_stage.ctx.metrics["idea26_gate1_r2_lam1_gain_vs_whole_path_pct"] == -2.0
    evidence = json.loads((run_stage.ctx.stage_dir / "precheck.json").read_text(encoding="utf-8"))
    assert evidence["gate1_tool_verdict"] == "PASS" and evidence["headline_passes"] is False


def test_a_pass_in_one_regime_at_the_headline_lambda_clears_it(run_stage):
    cells = [cell("R1HalfFrameTest", 1.0), cell("R2Test", 1.0, 0.05, 0.02, True)]
    write_record(run_stage.source, cells, [1.0])
    assert run_stage()["idea26_gate1"]["headline_passes"] is True


def test_missing_verdict_is_incomplete(run_stage):
    with pytest.raises(Incomplete, match="does not exist"):
        run_stage()


def test_missing_gate1_is_incomplete(run_stage):
    write_record(run_stage.source, lambda_zero_only(), [0.0]).unlink()
    with pytest.raises(Incomplete, match="found 0"):
        run_stage()


@pytest.mark.parametrize("name", ["verdict.json", "04_gate1_great_circle/great_circle/gate1.json"])
def test_unreadable_files_are_incomplete(run_stage, name):
    write_record(run_stage.source, lambda_zero_only(), [0.0])
    (run_stage.source / name).write_text("{not json", encoding="utf-8")
    with pytest.raises(Incomplete, match="cannot read"):
        run_stage()


def test_a_quick_record_is_not_a_result(run_stage):
    write_record(run_stage.source, lambda_zero_only(), [0.0], mode="quick")
    with pytest.raises(Incomplete, match="rule 5"):
        run_stage()


@pytest.mark.parametrize("status", ["BROKEN", "N/A"])
def test_a_stale_or_undecided_record_is_incomplete(run_stage, monkeypatch, status):
    write_record(run_stage.source, lambda_zero_only(), [0.0])
    monkeypatch.setattr(flow, "_source_legitimacy", lambda: SimpleNamespace(status=status, reason="fixture reason"))
    with pytest.raises(Incomplete, match="fixture reason"):
        run_stage()


def test_a_review_record_is_used_and_says_so(run_stage, monkeypatch):
    write_record(run_stage.source, lambda_zero_only(), [0.0])
    monkeypatch.setattr(flow, "_source_legitimacy", lambda: SimpleNamespace(status="REVIEW", reason="note"))
    with pytest.raises(GateFailed):
        run_stage()
    evidence = json.loads((run_stage.ctx.stage_dir / "precheck.json").read_text(encoding="utf-8"))
    assert evidence["source_integrity"] == "REVIEW"


def test_gate1_from_another_run_is_stale(run_stage):
    gate1 = write_record(run_stage.source, lambda_zero_only(), [0.0])
    doc = json.loads(gate1.read_text(encoding="utf-8"))
    doc["cells"][2]["gain_vs_whole_path"] = 0.5
    gate1.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(Incomplete, match="not from the same run"):
        run_stage()


def test_gate1_contradicting_itself_is_incomplete(run_stage):
    write_record(run_stage.source, lambda_zero_only(), [0.0, 1.0])
    with pytest.raises(Incomplete, match="contradicts itself"):
        run_stage()


def test_no_cell_at_the_headline_lambda_is_not_a_fail(run_stage):
    write_record(run_stage.source, [cell("R1HalfFrameTest", 0.0), cell("R2Test", 0.0), cell("R1HalfFrameTest", 1.0)], [])
    with pytest.raises(Incomplete, match="no cell"):
        run_stage()


def test_a_crashing_legitimacy_check_fails_closed(monkeypatch):
    def boom(_idea):
        raise KeyError("provenance")
    monkeypatch.setattr(flow.integrity, "check_verdict_is_legitimate", boom)
    assert flow._source_legitimacy().status == "BROKEN"


def test_gate1_without_a_threshold_is_incomplete(run_stage):
    gate1 = write_record(run_stage.source, lambda_zero_only(), [0.0])
    doc = json.loads(gate1.read_text(encoding="utf-8"))
    del doc["threshold"]
    gate1.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(Incomplete, match="no usable pass record"):
        run_stage()


def test_verdict_that_never_reached_gate1_is_incomplete(run_stage):
    write_record(run_stage.source, lambda_zero_only(), [0.0], stages=("write_paths",))
    with pytest.raises(Incomplete, match="never reached"):
        run_stage()


def test_two_gate1_files_are_incomplete(run_stage):
    gate1 = write_record(run_stage.source, lambda_zero_only(), [0.0])
    other = run_stage.source / "09_gate1_great_circle" / "great_circle" / "gate1.json"
    other.parent.mkdir(parents=True)
    other.write_bytes(gate1.read_bytes())
    with pytest.raises(Incomplete, match="found 2"):
        run_stage()


def test_a_rewritten_source_record_shows_as_stale(run_stage):
    gate1 = write_record(run_stage.source, lambda_zero_only(), [0.0])
    with pytest.raises(GateFailed):
        run_stage()
    assert fc.BINARY_LEDGER and not fc.stale_binaries(fc.BINARY_LEDGER)
    gate1.write_text(gate1.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert fc.stale_binaries(fc.BINARY_LEDGER) == [flow._repo_rel(gate1)]


@pytest.mark.parametrize("case, expected", [("missing", 3), ("fail", 4)])
def test_exit_codes_through_the_engine(tmp_path, monkeypatch, case, expected):
    """Missing source is exit 3 and a failed pre-check is exit 4, with the verdict integrity accepts."""
    source = tmp_path / "source"
    source.mkdir()
    if case == "fail":
        write_record(source, lambda_zero_only(), [0.0])
    monkeypatch.setattr(flow, "source_root", lambda: source)
    monkeypatch.setattr(flow, "_source_legitimacy", lambda: OK)
    monkeypatch.setattr(fc, "OUTPUT", tmp_path / "out")
    pipe = Pipeline(IDEA, gate=flow.GATE, params=flow.PARAMS, stages=flow.declared_stages(), gate_spec=flow.GATE_SPEC)
    args = argparse.Namespace(quick=True, dataset=None, from_stage=None, only=None, force=False, list=False)
    assert pipe.run(args) == expected
    verdict = json.loads((tmp_path / "out" / IDEA.name / "quick" / "verdict.json").read_text(encoding="utf-8"))
    assert verdict["mode"] == "quick"
    assert verdict["verdict"] == {3: "INCOMPLETE", 4: "FAIL"}[expected]
    if expected == 4:
        assert verdict["detail"].startswith("stopped early: nothing to learn")


def test_real_record_parses_when_it_is_usable():
    """Idea 26's real record, read-only: the fixtures above must have its real shape. No outcome is
    asserted, because idea 26 may be re-run; the quick run shows what the record says today."""
    try:
        record = R.load_record(flow.source_root(), flow.HEADLINE, flow.REGIMES, flow._source_legitimacy)
    except Incomplete as why:
        pytest.skip(f"idea 26 has no usable record here: {why}")
    assert {"r1", "r2"} == set(R.headline_cells(record, flow.HEADLINE_LAMBDA, flow.REGIMES))
    assert R.passes_at(record, flow.HEADLINE_LAMBDA) == (1.0 in record.gate1["passing_lambdas"])


def test_gate_declaration_matches_the_plan():
    spec = flow.GATE_SPEC
    assert not spec_consistency_errors(spec.to_dict(), flow.GATE)
    assert spec.quantifier == "every" and spec.min_units == 6 and spec.model_scored
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [("ratio_vs_model5", "<=", 0.99)]


def test_unbuilt_stages_are_declared_and_end_incomplete():
    stages = flow.declared_stages()
    assert stages[0].name == "precheck_idea26_gate1" and stages[-1].name == "summary"
    for stage in stages[1:]:
        with pytest.raises(Incomplete, match="not implemented"):
            stage.fn(SimpleNamespace())


def test_no_stage_decides_outside_the_gate():
    """integrity.py reads any call named `decide` as a direct gate decision."""
    for script in (IDEA / "scripts").glob("*.py"):
        assert ".decide(" not in script.read_text(encoding="utf-8")
