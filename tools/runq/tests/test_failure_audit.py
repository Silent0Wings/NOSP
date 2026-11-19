"""failure_audit.py on synthetic run records: the flags, the time split, needs_agent_audit."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import failure_audit as FA


def write_run(repo: Path, idea: str, verdict: str, km: dict, detail: str = "", stages: dict = None) -> Path:
    run = repo / "playground" / "_output" / idea / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps({"verdict": verdict, "passed": 1, "total": 2, "detail": detail,
                                                  "key_metrics": km}), encoding="utf-8")
    st = {k: {"seconds": v} for k, v in (stages or {"train": 30.0, "draw": 60.0, "summary": 0.0}).items()}
    (run / "state.json").write_text(json.dumps({"stages": st}), encoding="utf-8")
    return run


def kinds(res):
    return sorted(f["kind"] for f in res["flags"])


def test_idea_142_bug_shape_is_flagged_once_per_signal(tmp_path):
    km = {f"share_network_interleaved_seed{s}": 0.0 for s in (1, 2, 3)}
    km.update({f"share_local_single_interleaved_seed{s}": 1.0 for s in (1, 2, 3)})
    km["abstain_threshold_deg"] = 0.0
    write_run(tmp_path, "142_x", "PASS", km)
    res = FA.write_audit("142_x", repo=tmp_path)
    assert kinds(res) == ["path_share", "path_share", "zero_threshold"]
    assert res["needs_agent_audit"] and res["cause_first_guess"][0] == "harness_bug"
    assert all(f["count"] in ("1", "3") for f in res["flags"])
    assert (tmp_path / "playground/_output/142_x/full/failure_audit.md").is_file()


def test_fallback_at_zero_is_not_a_flag(tmp_path):
    write_run(tmp_path, "1_x", "PASS", {"share_best_single_seed1": 0.0, "share_network_seed1": 0.7})
    res = FA.audit("1_x", repo=tmp_path)
    assert res["flags"] == [] and not res["needs_agent_audit"]


def test_decision_cost_loss_vs_walk_loss(tmp_path):
    write_run(tmp_path, "a_x", "FAIL", {"counted_ratio_network_seed1": 1.2, "counted_ratio_table_seed1": 0.98})
    assert kinds(FA.audit("a_x", repo=tmp_path)) == ["counted_loss"]
    write_run(tmp_path, "b_x", "FAIL", {"counted_ratio_network_seed1": 1.2, "counted_ratio_baked_table_seed1": 1.17})
    res = FA.audit("b_x", repo=tmp_path)
    assert kinds(res) == ["count_vs_time"] and res["cause_first_guess"] == ["gate_baseline"]


def test_degenerate_low_headroom_and_time_split(tmp_path):
    write_run(tmp_path, "c_x", "INCOMPLETE", {"oracle_gain_pct": 1.5},
              detail="BLOCKED: degenerate (before timing): the same removal on every view",
              stages={"labels": 10.0, "train": 30.0, "timing": 60.0})
    res = FA.audit("c_x", repo=tmp_path)
    assert kinds(res) == ["degenerate", "low_headroom"]
    cats = res["seconds_by_category"]
    assert cats["training"] == 30.0 and cats["data / inputs"] == 10.0 and res["seconds_total"] == 100.0


def test_plain_fail_needs_the_agent_audit(tmp_path):
    write_run(tmp_path, "d_x", "FAIL", {"ratio": 1.01})
    res = FA.audit("d_x", repo=tmp_path)
    assert res["needs_agent_audit"] and res["cause_first_guess"] == ["other"]


def test_error_needs_the_agent_audit(tmp_path):
    write_run(tmp_path, "e_x", "ERROR", {}, detail="ValueError: the tool reports no AC power")
    assert FA.audit("e_x", repo=tmp_path)["needs_agent_audit"]  # 132's ERROR of 2026-11-17 did not pause


@pytest.mark.parametrize("gain,flagged", [(1.99, True), (2.0, False), (2.5, False), (2.99, False)])
def test_no_headroom_threshold_is_two_percent(tmp_path, gain, flagged):
    # PLAYGROUND_RULES.md section 14: under about 2 % the idea is not queued; the constant is the one rule
    assert FA.NO_HEADROOM_PCT == 2.0
    write_run(tmp_path, "h_x", "FAIL", {"oracle_gain_pct": gain})
    assert ("low_headroom" in kinds(FA.audit("h_x", repo=tmp_path))) is flagged
