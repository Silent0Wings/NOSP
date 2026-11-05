"""
Unit tests for idea 13's Gate D. Hand tables pin the plan's rule, the boundary rule and the cull bound; one
smoke-sized run of the real binary pins the recomputation against the C++ audit and walks the stage down each
of its three exits. Fixture numbers never leave these tests.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import gate_d as D  # noqa: E402
import run_flow as flow  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402
from pipeline import GateFailed, Incomplete, Pipeline  # noqa: E402

# Two entrants: a brute force without rungs (slot 0) and a tree with rungs 0, 1 (slots 1, 2; rung 1 the default).
SLOTS = D.Slots(entrant=(0, 3, 3), rung=(0, 0, 1), requested=(0, 4, 8), default=(True, False, True))


def table(*rows):
    return np.array([c for _, c in rows], dtype=np.float64), np.array([lv for lv, _ in rows])


def row_of(result, level):
    return next(r for r in result["rows"] if r["level"] == level)


# -- audit: rows (a) to (e) and the plan's rule ------------------------------------------------

def test_rows_by_hand():
    # Rung totals: rung 0 = 300, rung 1 = 280, so the tree's fixed rung is rung 1.
    costs, levels = table((0, (1000, 100, 120)), (0, (1000, 150, 110)), (1, (1000, 50, 50)))
    r = D.audit(costs, levels, SLOTS, sah_slot=2)
    level0 = row_of(r, 0)
    assert (level0["cost_a"], level0["cost_b"], level0["cost_c"], level0["cost_d"]) == (210, 230, 230, 230)
    assert level0["gain_depth_pct"] == pytest.approx(100 * (1 - 210 / 230))
    assert level0["spread"][3] == pytest.approx(0.5)  # the first cell has a strictly better rung
    assert r["best_fixed_slot"] == {0: 0, 3: 2} and r["best_pair_slot"] == 2 and r["default_slot"] == {0: 0, 3: 2}
    pooled = row_of(r, D.POOLED)
    assert pooled["cells"] == 3 and pooled["cost_a"] == 260
    assert pooled["reaches"] is False  # pooled never counts as a level, whatever its gain


def test_ties_go_to_the_lower_slot_and_a_tie_is_no_spread():
    costs, levels = table((0, (10, 5, 5)), (0, (10, 5, 5)))
    r = D.audit(costs, levels, SLOTS, sah_slot=2)
    assert r["best_fixed_slot"][3] == 1 and r["best_pair_slot"] == 1
    assert row_of(r, 0)["spread"][3] == 0.0


def rule_table(gain_a, gain_b):
    """Two levels whose 1 - A/B are the given percentages, through a third slot only the oracle uses."""
    slots = D.Slots(entrant=(0, 3, 3), rung=(0, 0, 1), requested=(0, 4, 8), default=(True, True, False))
    # Slot 1 is the tree's fixed rung by total; slot 2 wins one cell per level by the stated gain.
    rows = []
    for level, gain in ((0, gain_a), (1, gain_b)):
        rows.append((level, (1e9, 1000.0, 1000.0 * (1 - gain / 100.0))))
        rows.append((level, (1e9, 0.0, 1e6)))
    return (*table(*rows), slots)


def test_rule_needs_two_levels_at_exactly_one_percent():
    costs, levels, slots = rule_table(1.0, 1.0)
    r = D.audit(costs, levels, slots, sah_slot=1)
    assert r["levels_reaching"] == 2 and r["depth_worth_learning"] is True


def test_rule_rejects_just_below_one_percent_and_a_single_level():
    costs, levels, slots = rule_table(0.99, 5.0)
    r = D.audit(costs, levels, slots, sah_slot=1)
    assert r["levels_reaching"] == 1 and r["depth_worth_learning"] is False


def test_arm_versus_sah_is_reported_with_positive_meaning_cheaper():
    costs, levels = table((0, (50, 100, 200)))
    r = row_of(D.audit(costs, levels, SLOTS, sah_slot=2), 0)
    assert r["cost_sah"] == 200 and r["a_vs_sah_pct"] == pytest.approx(75.0)


def test_audit_refuses_a_non_finite_cost_and_a_bad_sah_slot():
    costs, levels = table((0, (1, float("inf"), 3)))
    with pytest.raises(ValueError, match="finite"):
        D.audit(costs, levels, SLOTS, sah_slot=2)
    costs, levels = table((0, (1, 2, 3)))
    with pytest.raises(ValueError, match="SAH slot"):
        D.audit(costs, levels, SLOTS, sah_slot=9)


# -- cross-check against the C++ JSON ----------------------------------------------------------

def cpp_doc(result, slots):
    rows = [{"level": r["level"], "cells": r["cells"], "cost_a": r["cost_a"], "cost_b": r["cost_b"],
             "cost_c": r["cost_c"], "cost_d": r["cost_d"], "gain_depth_pct": r["gain_depth_pct"],
             "gain_phase1_pct": r["gain_phase1_pct"], "spread": list(r["spread"].values())} for r in result["rows"]]
    return {"valid": True, "depth_worth_learning": result["depth_worth_learning"],
            "levels_reaching_threshold": result["levels_reaching"], "best_fixed_pair_slot": result["best_pair_slot"],
            "entrants": [{"id": e, "best_fixed_rung": slots.rung[s]} for e, s in result["best_fixed_slot"].items()],
            "rows": rows}


def test_cross_check_agrees_and_names_each_disagreement():
    costs, levels = table((0, (1000, 100, 120)), (1, (1000, 150, 110)))
    r = D.audit(costs, levels, SLOTS, sah_slot=2)
    doc = cpp_doc(r, SLOTS)
    assert D.cross_check(doc, r, SLOTS) == []
    doc["rows"][0]["cost_a"] += 1.0
    doc["depth_worth_learning"] = not r["depth_worth_learning"]
    problems = D.cross_check(doc, r, SLOTS)
    assert any("cost_a" in p for p in problems) and any("verdict" in p for p in problems)
    assert D.cross_check({**cpp_doc(r, SLOTS), "valid": False}, r, SLOTS)


# -- boundary rule -----------------------------------------------------------------------------

LADDER = D.Slots(entrant=(0, 3, 3, 3), rung=(0, 0, 1, 2), requested=(0, 4, 6, 8), default=(True, False, False, True))


def edge(rungs, count=9, slots=LADDER, entrant=3):
    best = np.array(rungs, dtype=np.uint8)[:, None]
    return D.boundary(best, (entrant,), (count,), slots)[0]


def test_low_end_fires_above_five_percent_and_not_at_it():
    assert edge([0] * 6 + [1] * 94)["low_triggered"] is True
    assert edge([0] * 5 + [1] * 95)["low_triggered"] is False


def test_low_end_at_depth_one_cannot_extend():
    slots = D.Slots(entrant=(3, 3), rung=(0, 1), requested=(1, 2), default=(True, False))
    assert edge([0] * 50 + [1] * 50, count=2, slots=slots)["low_triggered"] is False


def test_saturated_top_never_fires():
    # Ladder of 9 with slots only up to rung 2: rungs 3 to 8 collapsed, so the tree stopped growing.
    result = edge([2] * 100)
    assert result["top_saturated"] is True and result["high_triggered"] is False


def test_unsaturated_top_fires():
    result = edge([2] * 100, count=3)
    assert result["top_saturated"] is False and result["high_triggered"] is True


def test_entrant_without_a_knob_is_skipped():
    assert D.boundary(np.zeros((4, 1), dtype=np.uint8), (0,), (1,), LADDER) == []


# -- the W_cull upper bound --------------------------------------------------------------------

def test_cull_bound_by_hand():
    # Level 0: 2 of 10 objects visible on both poses, floor 3 per pose, BruteForce 11. Level 1: all visible.
    costs = np.array([[11.0, 5.0], [11.0, 5.0], [11.0, 13.0], [11.0, 13.0]])
    bounds = D.cull_gain_upper_bounds(costs, np.array([0, 0, 1, 1]), np.array([2, 2, 10, 10]), 0, 1.0, 1.0)
    assert bounds[0] == pytest.approx(100 * (1 - 6 / 22))
    assert bounds[1] == pytest.approx(0.0)


def test_cull_bound_refuses_a_cost_below_its_premise():
    with pytest.raises(ValueError, match="below"):
        D.cull_gain_upper_bounds(np.array([[11.0, 2.0]]), np.array([0]), np.array([2]), 0, 1.0, 1.0)


# -- the pre-check's outcome -------------------------------------------------------------------

FIRED = [{"entrant": 3}]


def test_status_worth_wins_whatever_the_boundary_says():
    status = D.precheck_status({"W_ray": {"worth": True, "triggered": FIRED, "upper_bounds": None},
                                "W_cull": {"worth": False, "triggered": [], "upper_bounds": None}})
    assert status["status"] == "worth" and status["workloads"] == ["W_ray"]


def test_status_suffices_when_nothing_fired():
    status = D.precheck_status({"W_ray": {"worth": False, "triggered": [], "upper_bounds": None}})
    assert status["status"] == "suffices"


def test_status_suffices_when_the_bound_rules_out_a_second_level():
    status = D.precheck_status({"W_cull": {"worth": False, "triggered": FIRED, "upper_bounds": {0: 26.0, 1: 0.46, 2: 0.0}}})
    assert status["status"] == "suffices"


def test_status_undetermined_when_the_bound_leaves_two_levels_or_there_is_no_bound():
    status = D.precheck_status({"W_cull": {"worth": False, "triggered": FIRED, "upper_bounds": {0: 26.0, 1: 1.0}}})
    assert status["status"] == "undetermined" and status["unresolved"] == ["W_cull"]
    status = D.precheck_status({"W_ray": {"worth": False, "triggered": FIRED, "upper_bounds": None}})
    assert status["status"] == "undetermined"


# -- plan rule 2: default rungs against Phase 1 --------------------------------------------------

def records(labels, values):
    return SimpleNamespace(mesh_hash=1, pose_count=1, rays=8, cell_count=1, radius_scales=np.array([1.0]),
                           poses=np.array([0]), slot_labels=labels, counts=np.array([[values]]))


def test_phase1_parity_match_mismatch_and_not_comparable():
    pair = records(("sah-d12",), [7])
    mapping = {"sah-d12": "sah-leaf8"}
    assert D.phase1_parity(pair, records(("sah-leaf4", "sah-leaf8"), [1, 7]), mapping)["status"] == "match"
    assert D.phase1_parity(pair, records(("sah-leaf4", "sah-leaf8"), [7, 8]), mapping)["status"] == "mismatch"
    other = records(("sah-leaf8",), [7])
    other.rays = 16
    assert D.phase1_parity(pair, other, mapping)["status"] == "not_comparable"


# -- declaration -------------------------------------------------------------------------------

def test_gate_spec_matches_the_declared_sentence():
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    assert flow.GATE_SPEC.min_units == 9 and flow.GATE_SPEC.model_scored is True


def test_gate_keeps_the_plans_numbers():
    assert (D.WORTH_LEARNING_PCT, D.MIN_LEVELS, D.BOUNDARY_SHARE, flow.GAIN_MIN_PCT) == (1.0, 2, 0.05, 0.5)


def test_flow_has_its_full_shape_and_stops_at_the_first_unbuilt_stage():
    assert isinstance(flow.PIPE, Pipeline)
    names = [s.name for s in flow.PIPE.stages]
    assert names[:2] == ["collect_pairs", "gate_d_depth_audit"] and names[-1] == "summary"
    third = flow.PIPE.stages[2]
    with pytest.raises(Incomplete, match="prune_pairs"):
        third.fn(SimpleNamespace())


def test_params_match_idea_10s_pose_set():
    source = (flow.PHASE1_IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'radius_scales="0.4,0.6,1,2,4,8", directions=1024, rays=64' in source
    assert flow.PARAMS.full == dict(radius_scales="0.4,0.6,1,2,4,8", directions=1024, rays=64)
    assert flow.PARAMS.quick == dict(radius_scales="0.4,8", directions=16, rays=16)


def test_no_helper_reads_as_a_direct_gate_decision():
    for path in (IDEA / "scripts").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef):
                assert node.name != "decide", path
            if isinstance(node, ast.Call):
                fn = node.func
                assert (fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")) != "decide", path


def test_launcher_forwards_only_quick_and_returns_the_flows_code():
    lines = [line.strip() for line in (IDEA / "run_all.bat").read_text(encoding="utf-8").splitlines()]
    assert not any("check_integrity.bat" in line and "%*" in line for line in lines)
    flow_line = next(i for i, line in enumerate(lines) if "run_flow.py" in line and line.startswith('"%NOSP_PY%"'))
    assert lines[flow_line + 1] == "exit /b %errorlevel%"


# -- the real binary, smoke sized --------------------------------------------------------------

@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    if not flow.EXE.is_file():
        pytest.skip(f"{flow.EXE} is not built")
    directory = tmp_path_factory.mktemp("pairs") / flow.VARIANT
    done = subprocess.run([str(flow.EXE), "--pairs", "--smoke", "--variant", "whole-view", "--workload", "both", "--out",
                           str(directory), "--threads", "0"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return directory


@pytest.fixture
def stage(smoke, tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "BINARY_LEDGER", [])
    ctx = SimpleNamespace(stage_dir=tmp_path, root=tmp_path, out={"dataset": str(smoke)}, mode="quick", metrics={}, p={})
    return ctx, flow.gate_d_stage()


def test_recomputation_agrees_with_the_cpp_audit_on_a_real_run(stage, monkeypatch):
    ctx, gate = stage
    monkeypatch.setattr(flow.D, "precheck_status", lambda _facts: {"status": "worth", "workloads": ["W_cull"], "unresolved": []})
    out = gate.fn(ctx)  # raises StepFailed on any disagreement between the two routes
    assert out["gate_d_workloads"] == ["W_cull"]
    for workload in ("W_ray", "W_cull"):
        assert (ctx.stage_dir / f"depth_audit_{workload}.json").is_file()
        assert f"pair_oracle_vs_sah_pct_{workload}" in ctx.metrics
    assert "SAH" in (ctx.stage_dir / "gate_d_summary.md").read_text(encoding="utf-8")


def test_suffices_ends_fail_and_the_detail_carries_sah_and_the_context(stage, monkeypatch):
    ctx, gate = stage
    monkeypatch.setattr(flow.D, "precheck_status", lambda _facts: {"status": "suffices", "workloads": [], "unresolved": []})
    with pytest.raises(GateFailed) as failed:
        gate.fn(ctx)
    text = failed.value.detail
    assert "best rungs suffice" in text and "against SAH pooled" in text
    assert "idea 39" in text and "idea 52" in text and "PROVISIONAL" in text


def test_undetermined_ends_incomplete_never_fail(stage, monkeypatch):
    ctx, gate = stage
    monkeypatch.setattr(flow.D, "precheck_status", lambda _facts: {"status": "undetermined", "workloads": [], "unresolved": ["W_ray"]})
    with pytest.raises(Incomplete, match="undetermined"):
        gate.fn(ctx)


def test_a_broken_cpp_report_stops_the_flow(stage, monkeypatch):
    ctx, gate = stage
    real = flow.D.cross_check
    monkeypatch.setattr(flow.D, "cross_check", lambda cpp, mine, slots: ["forced"] + real(cpp, mine, slots))
    with pytest.raises(fc.StepFailed, match="disagree"):
        gate.fn(ctx)


def test_real_cull_costs_respect_the_bounds_premise(smoke):
    ds = flow.G.read_gradient_records(smoke)
    slots = flow.slot_table(ds)
    visible = flow.read_full_visible(smoke, ds)
    bounds = D.cull_gain_upper_bounds(ds.costs("W_cull")[:, 0, :], ds.poses["depthLevel"], visible,
                                      flow.find_slot(ds, slots, flow.BRUTE_LABEL), ds.weights["cn"], ds.weights["co"])
    assert set(bounds) == {int(v) for v in ds.poses["depthLevel"]}
    assert json.dumps(bounds)
