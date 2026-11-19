"""
Idea 55: the front, the budgeted pick, the gate's rows, the timer against the sidecar, and the flow's wiring.

The tool tests run the real nosp_structsel and spp_build_timer on a few views. The wiring test runs the quick
flow in a scratch folder with the preflight stubbed, so that the stages behind the timing run on a loaded
machine too. Its numbers are never kept: they exist only under tmp_path.
"""
from __future__ import annotations

import ast
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import run_flow as flow  # noqa: E402
import flow_common as fc  # type: ignore  # noqa: E402
import pareto_policy as P  # noqa: E402
import quiet_timing as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore  # noqa: E402
from pareto_policy import Point  # noqa: E402

EPS = 1e-12


def _random_points(gen, count=7):
    return [Point(e, float(gen.uniform(0.1, 100.0)), float(gen.uniform(0.1, 100.0))) for e in range(count)]


# -- pareto ---------------------------------------------------------------------------

def test_a_dominated_point_never_enters_the_front():
    gen = np.random.default_rng(1)
    for _ in range(300):
        points = _random_points(gen)
        front = P.pareto(points)
        for kept in front:
            assert not any(p.build_ms <= kept.build_ms and p.trace_ms <= kept.trace_ms and p != kept for p in points)
        for left in set(points) - set(front):
            assert any(p.build_ms <= left.build_ms and p.trace_ms <= left.trace_ms for p in front)


def test_the_front_ascends_in_build_and_descends_in_trace():
    front = P.pareto([Point(0, 5, 1), Point(1, 1, 9), Point(2, 3, 4), Point(3, 4, 5)])
    assert [p.entrant for p in front] == [1, 2, 0]


def test_an_exact_duplicate_keeps_the_lowest_entrant():
    assert P.pareto([Point(3, 1, 1), Point(2, 1, 1)]) == [Point(2, 1, 1)]


def test_equal_builds_keep_only_the_faster_trace():
    assert P.pareto([Point(0, 1, 5), Point(1, 1, 3)]) == [Point(1, 1, 3)]


# -- pick -----------------------------------------------------------------------------

def test_a_tighter_budget_never_picks_a_slower_build():
    gen = np.random.default_rng(2)
    for _ in range(300):
        front = P.pareto(_random_points(gen))
        residency = int(gen.choice([1, 7, 200]))
        budgets = sorted(gen.uniform(0.01, 110.0, 12), reverse=True)
        last_build = math.inf
        for budget in budgets:
            try:
                got = P.pick(front, float(budget), residency)
            except P.NothingFits:
                break
            assert got.build_ms <= last_build
            last_build = got.build_ms


def test_pick_on_the_front_equals_pick_on_all_the_points():
    gen = np.random.default_rng(3)
    for _ in range(300):
        points = _random_points(gen)
        budget, residency = float(gen.uniform(1.0, 110.0)), int(gen.choice([1, 7, 200]))
        fits = [p for p in points if p.build_ms / residency <= budget]
        if not fits:
            continue
        best = min(p.trace_ms + p.build_ms / residency for p in fits)
        got = P.pick(P.pareto(points), budget, residency)
        assert got.trace_ms + got.build_ms / residency == pytest.approx(best, abs=EPS)


def test_pick_stays_within_the_budget_and_minimizes_frame_time():
    front = [Point(0, 1.0, 100.0), Point(1, 10.0, 50.0), Point(2, 100.0, 1.0)]
    assert P.pick(front, 100.0, 1).entrant == 1     # 60 beats 101 and the last one's 101
    assert P.pick(front, 5.0, 1).entrant == 0       # only the first fits
    assert P.pick(front, 100.0, 1000).entrant == 2  # the build is amortized away


def test_nothing_fits_is_refused_rather_than_exceeded():
    with pytest.raises(P.NothingFits):
        P.pick([Point(0, 10.0, 1.0)], 5.0, 1)


@pytest.mark.parametrize("budget,residency", [(0.0, 1), (-1.0, 1), (float("nan"), 1), (1.0, 0)])
def test_a_senseless_budget_or_residency_is_refused(budget, residency):
    with pytest.raises(ValueError):
        P.pick([Point(0, 1.0, 1.0)], budget, residency)


def test_the_front_is_the_same_at_every_residency():
    gen = np.random.default_rng(4)
    for _ in range(200):
        points = _random_points(gen)
        base = [p.entrant for p in P.pareto(points)]
        for residency in (2, 200, 3600):
            scaled = [Point(p.entrant, p.build_ms / residency, p.trace_ms) for p in points]
            assert [p.entrant for p in P.pareto(scaled)] == base


def test_one_point_share_counts_views_whose_cheapest_build_also_traces_fastest():
    build = np.array([1.0, 2.0])
    trace = np.array([[1.0, 2.0], [2.0, 1.0], [3.0, 3.0], [5.0, 4.0]])
    assert P.one_point_share(build, trace, 1) == 0.5
    assert P.one_point_share(build, trace, 200) == 0.5


def test_a_budget_is_a_multiple_of_the_best_mean_trace_on_the_training_views():
    assert P.budget_ms_of(10.0, np.array([[1.0, 4.0], [3.0, 8.0]])) == 20.0


# -- score_cell -----------------------------------------------------------------------

def _cell(measured, predicted, build, budget, residency):
    measured, predicted, build = map(lambda a: np.asarray(a, np.float64), (measured, predicted, build))
    return P.score_cell(measured, P.fronts_of(build, predicted), P.fronts_of(build, measured), build, budget, residency, measured)


def test_a_pick_is_charged_what_was_measured_not_what_was_predicted():
    measured = [[10.0, 20.0], [20.0, 10.0]]
    predicted = [[1.0, 2.0], [1.0, 2.0]]  # always says entrant 0, which is wrong on view 1
    cell = _cell(measured, predicted, [2.0, 4.0], 100.0, 2)
    assert cell["choices"] == [0, 0]
    assert cell["policy_ms"] == pytest.approx((11.0 + 21.0) / 2)
    assert cell["best_single_ms"] == pytest.approx(16.0)  # entrant 0: (11 + 21) / 2; entrant 1: (22 + 12) / 2 = 17
    assert cell["best_single"] == 0
    assert cell["ratio_vs_best_single"] == pytest.approx(1.0)


def test_a_right_prediction_beats_the_best_single_and_matches_the_measured_front():
    measured = [[10.0, 20.0], [20.0, 10.0]]
    cell = _cell(measured, measured, [2.0, 4.0], 100.0, 2)
    assert cell["choices"] == [0, 1]
    assert cell["policy_ms"] == pytest.approx((11.0 + 12.0) / 2)
    assert cell["ratio_vs_best_single"] == pytest.approx(11.5 / 16.0)
    assert cell["front_oracle_ms"] == pytest.approx(11.5)


def test_the_baseline_only_uses_structures_that_fit():
    measured = [[100.0, 1.0, 50.0]] * 2
    cell = _cell(measured, measured, [1.0, 1000.0, 2.0], 10.0, 1)  # entrant 1 traces fastest and does not fit
    assert cell["fits"] == [0, 2]
    assert cell["best_single"] == 2
    assert cell["choices"] == [2, 2]


@pytest.mark.parametrize("budget", [1.0, 0.1])
def test_a_cell_with_fewer_than_two_fits_is_not_scored(budget):
    cell = _cell([[1.0, 1.0]], [[1.0, 1.0]], [1.0, 2.0], budget, 1)
    assert cell["scored"] is False
    assert "ratio_vs_best_single" not in cell


def test_choice_shares_sum_to_one():
    measured = [[10.0, 20.0], [20.0, 10.0], [20.0, 10.0], [20.0, 10.0]]
    assert sum(_cell(measured, measured, [1.0, 1.0], 9.0, 1)["choice_share"]) == pytest.approx(1.0)


# -- the gate -------------------------------------------------------------------------

def _row(multiplier, ratio):
    return {"multiplier": multiplier, "scored": True, "ratio_vs_best_single": ratio}


def test_a_budget_row_is_its_worst_scored_cell():
    rows = P.gate_rows([_row(1.0, 0.9), _row(1.0, 0.99), {"multiplier": 1.0, "scored": False}, _row(2.0, 0.5)], [1.0, 2.0])
    assert rows[0]["ratio_vs_best_single"] == 0.99
    assert (rows[0]["scored_cells"], rows[0]["unscored_cells"]) == (2, 1)
    assert rows[1]["ratio_vs_best_single"] == 0.5


def test_one_bad_cell_fails_its_budget_and_a_budget_with_no_cell_fails_too():
    rows = P.gate_rows([_row(0.1, 0.9), _row(0.1, 0.986), _row(1.0, 0.9), {"multiplier": 10.0, "scored": False}], [0.1, 1.0, 10.0])
    result = flow.GATE_SPEC.evaluate(rows, expected=3)
    assert result.verdict == "FAIL"
    assert result.failing_units == (P.unit_name(0.1), P.unit_name(10.0))


def test_worst_by_residency_reads_one_residency_and_is_nan_without_a_scored_cell():
    cells = [dict(_row(1.0, 0.9), residency_frames=1), dict(_row(1.0, 0.8), residency_frames=1), dict(_row(1.0, 0.7), residency_frames=2),
             {"multiplier": 1.0, "residency_frames": 3, "scored": False}]
    assert P.worst_by_residency(cells, 1.0, 1) == 0.9
    assert P.worst_by_residency(cells, 1.0, 2) == 0.7
    assert math.isnan(P.worst_by_residency(cells, 1.0, 3))


def test_a_nan_cell_cannot_pass():
    rows = P.gate_rows([_row(1.0, 0.5), _row(1.0, math.nan)], [1.0])
    assert math.isnan(rows[0]["ratio_vs_best_single"])
    assert flow.GATE_SPEC.evaluate(rows, expected=1).verdict == "FAIL"


def test_the_gate_passes_at_its_threshold_on_every_budget():
    rows = P.gate_rows([_row(m, 0.985) for m in (0.1, 1.0, 10.0)], [0.1, 1.0, 10.0])
    assert flow.GATE_SPEC.evaluate(rows, expected=3).verdict == "PASS"


def test_the_gate_is_the_plans_and_matches_its_spec():
    plan = (fc.REPO / ".ignore" / "implementation" / "plan_speed_quality_pareto_policy.md")
    if plan.is_file():  # .ignore is local
        assert flow.GATE in plan.read_text(encoding="utf-8")
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    assert flow.GATE_SPEC.min_units == 3
    assert flow.GATE_SPEC.criteria[0].threshold == 0.985
    assert flow.CFG["precheck_max_one_point_share"] == 0.95


def test_no_helper_is_named_like_a_direct_decision():
    for path in (IDEA / "scripts").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert node.name != "decide", path
            if isinstance(node, ast.Attribute):
                assert node.attr != "decide", path


# -- the timer's record ---------------------------------------------------------------

def _record(tmp_path, *, names=("a", "b"), composite=((1.0, 2.0), (3.0, 4.0)), build=(1.0, 2.0), trace=(3.0, 14.0), rays=256):
    entrants = [{"name": n, "build_ms_median": build[i], "build_ms": [build[i] * 0.5, build[i], build[i] * 2.0], "trace_ms_median": trace[i],
                 "trace_ms": [trace[i]], "composite_per_view": list(composite[i])} for i, n in enumerate(names)]
    path = tmp_path / "timer.json"
    path.write_text(json.dumps({"rays_per_view": rays, "views": [0, 2], "entrants": entrants}), encoding="utf-8")
    return path


_COSTS = np.array([[1.0, 3.0], [9.0, 9.0], [2.0, 4.0]])


def test_the_timer_record_is_read_in_the_tables_order_with_a_median_factor(tmp_path):
    got = P.read_timer(_record(tmp_path, names=("b", "a"), composite=((3.0, 4.0), (1.0, 2.0)), build=(2.0, 1.0), trace=(14.0, 3.0)), ("a", "b"), _COSTS,
                       rays_per_view=256, max_rel_error=1e-9)
    assert got.build_ms.tolist() == [1.0, 2.0]
    assert got.build_min_ms.tolist() == [0.5, 1.0]
    assert got.build_max_ms.tolist() == [2.0, 4.0]
    assert got.ms_per_unit.tolist() == [1.0, 2.0]
    assert got.ms_per_unit_gate == 1.5


def test_a_brute_force_scale_composite_does_not_set_the_gates_time(tmp_path):
    costs = np.array([[1e6, 1.0, 1.0], [0.0, 0.0, 0.0], [1e6, 1.0, 1.0]])
    path = _record(tmp_path, names=("brute", "b", "c"), composite=((1e6, 1e6), (1.0, 1.0), (1.0, 1.0)), build=(1.0, 1.0, 1.0), trace=(2000.0, 8.0, 12.0))
    got = P.read_timer(path, ("brute", "b", "c"), costs, rays_per_view=256, max_rel_error=1e-9)
    assert got.ms_per_unit.tolist() == [0.001, 4.0, 6.0]
    assert got.ms_per_unit_gate == 4.0  # a pooled sum would give about 0.001, the brute force's own


@pytest.mark.parametrize("change,message", [
    (dict(names=("a", "c")), "not the sidecar's"),
    (dict(rays=64), "rays per view"),
    (dict(composite=((1.0, 2.0), (3.0, 4.5))), "did not time the structure"),
    (dict(build=(0.0, 2.0)), "did not resolve"),
    (dict(trace=(3.0, 0.0)), "did not resolve"),
])
def test_a_timer_that_disagrees_with_the_sidecar_is_refused(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        P.read_timer(_record(tmp_path, **change), ("a", "b"), _COSTS, rays_per_view=256, max_rel_error=1e-9)


# -- the preflight --------------------------------------------------------------------

def _bench(checks, load=True):
    return SimpleNamespace(load_machines=lambda: {}, collect=lambda exclude_pids: {"load": load}, run_checks=lambda facts, machines: checks,
                           load_limit=lambda facts, machines: 15.0)


def test_a_preflight_fail_refuses_and_a_warn_does_not():
    assert Q.hardware_check(_bench([("P2", "WARN", "hybrid")])).valid
    refused = Q.hardware_check(_bench([("P2", "WARN", "x"), ("P4", "FAIL", "busy")]))
    assert not refused.valid and "P4: busy" in refused.reason


def test_an_unreadable_load_refuses():
    assert not Q.hardware_check(_bench([], load=False)).valid


def test_a_preflight_that_cannot_run_refuses():
    def boom(exclude_pids):
        raise RuntimeError("no powershell")
    assert not Q.hardware_check(SimpleNamespace(load_machines=lambda: {}, collect=boom)).valid


def test_load_after_the_timing_refuses():
    bench = SimpleNamespace(sample_load=lambda pids: {}, check_during=lambda samples, limit: ("P5", "FAIL", "busy"))
    assert not Q.load_after(Q.HardwareCheck(True, limit=15.0), bench).valid


def test_the_pinned_files_are_hashed():
    pins = Q.pinned_sha256()
    assert "playground/46_per_view_selection_regret_loss/scripts/selector_core.py" in pins
    assert all(len(sha) == 64 for sha in pins.values())


# -- the real tools -------------------------------------------------------------------

def _tool(name):
    path = fc.BIN / name
    if not path.is_file():
        pytest.skip(f"{name} is not built")
    return path


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    """A few real poses and their real sidecar."""
    where = tmp_path_factory.mktemp("tiny")
    poses = where / "poses.csv"
    subprocess.run([_tool("nosp_datagen.exe"), "--dump-poses", poses, "--views", "4", "--radius-scales", "1,2", "--seed", "1337"], check=True, capture_output=True)
    subprocess.run([_tool("nosp_structsel.exe"), "--poses", poses, "--out", where, "--rays", "16", "--threads", "1"], check=True, capture_output=True)
    return where


def _timer(tiny, out, *extra, rays="16"):
    return subprocess.run([_tool(flow.TIMER), "--poses", tiny / "poses.csv", "--out", out, "--rays", rays, "--views", "3", "--build-repeats", "2",
                           "--trace-repeats", "2", *extra], capture_output=True, text=True)


def test_the_timers_entrants_and_composites_are_the_sidecars(tiny, tmp_path):
    """Plan Stage 3 Item 2, label spp. read_timer also proves the structures and rays are the sidecar's."""
    import selector_core as C

    assert _timer(tiny, tmp_path / "t.json").returncode == 0
    names = flow.trace_entrants(tiny / "structures.nospstruct")
    table = C.read_cost_table(tiny / "structures.nospstruct", names)
    timed = P.read_timer(tmp_path / "t.json", table.entrants, table.costs, rays_per_view=256, max_rel_error=1e-9)
    assert len(timed.build_ms) == len(names) and flow.SAH in names and "nosp-oracle" not in names
    record = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert record["views"] == [0, 2, 5]
    assert {row["name"] for row in record["not_timed"]} >= {"nosp-oracle"}
    assert all(len(row["build_ms"]) == 2 and len(row["trace_ms"]) == 2 for row in record["entrants"])


@pytest.mark.parametrize("rays", ["8", "15", "129"])
def test_the_timer_refuses_a_ray_count_the_generator_would_change(tiny, tmp_path, rays):
    assert _timer(tiny, tmp_path / "t.json", rays=rays).returncode == 3


def test_the_flow_refuses_a_ray_count_the_generator_would_change(tmp_path):
    ctx = SimpleNamespace(p={"rays": 8}, out={}, stage_dir=tmp_path)
    with pytest.raises(fc.StepFailed, match="would trace 16 x 16"):
        flow.select_stage().fn(ctx)


# -- the flow's wiring ----------------------------------------------------------------

def _run_quick(monkeypatch, tmp_path, check, after):
    """The real quick flow, writing under tmp_path, with the preflight's answers given."""
    monkeypatch.setattr(fc, "OUTPUT", tmp_path)
    monkeypatch.setattr(Q, "hardware_check", lambda: check)
    monkeypatch.setattr(Q, "load_after", lambda _: after)
    with pytest.raises(SystemExit) as stop:
        flow.PIPE.main(["--quick"])
    root = tmp_path / IDEA.name / "quick"
    return stop.value.code, root, json.loads((root / "verdict.json").read_text(encoding="utf-8"))


def test_a_refused_preflight_ends_incomplete_and_keeps_no_time(monkeypatch, tmp_path):
    _tool(flow.TIMER)
    code, root, verdict = _run_quick(monkeypatch, tmp_path, Q.HardwareCheck(False, "P4: busy"), Q.HardwareCheck(True))
    assert code == 3 and verdict["verdict"] == "INCOMPLETE" and Q.INVALID in verdict["detail"]
    assert not list(root.rglob("timer.json")) and not list(root.rglob("wiring_not_kept.json"))
    assert not [key for key in verdict["key_metrics"] if key.startswith(("build_ms", "ms_per"))]


def test_load_during_the_timing_ends_incomplete_and_keeps_no_time(monkeypatch, tmp_path):
    _tool(flow.TIMER)
    code, root, verdict = _run_quick(monkeypatch, tmp_path, Q.HardwareCheck(True), Q.HardwareCheck(False, "P5: busy"))
    assert code == 3 and "load appeared" in verdict["detail"]
    assert not list(root.rglob("timer.json"))


def test_a_refused_timing_resumes_from_the_timing_stage_without_redoing_the_rest(monkeypatch, tmp_path):
    """The launch the README gives for a machine that was busy."""
    _tool(flow.TIMER)
    first, _, _ = _run_quick(monkeypatch, tmp_path, Q.HardwareCheck(False, "P4: busy"), Q.HardwareCheck(True))
    assert first == 3
    monkeypatch.setattr(Q, "hardware_check", lambda: Q.HardwareCheck(True))
    with pytest.raises(SystemExit) as stop:
        flow.PIPE.main(["--quick", "--from", "timing"])
    assert stop.value.code in (0, 4)
    verdict = json.loads((tmp_path / IDEA.name / "quick" / "verdict.json").read_text(encoding="utf-8"))
    status = {s["name"]: s["status"] for s in verdict["provenance"]["stages"]}
    assert all(status[name] == "resumed" for name in ("poses", "select", "train", "predict"))
    assert all(status[name] == "ran" for name in ("timing", "precheck", "score", "summary"))
    assert verdict["provenance"]["predictions"]


def test_the_stages_behind_the_timing_reach_a_decision_through_the_gate(monkeypatch, tmp_path):
    _tool(flow.TIMER)
    code, root, verdict = _run_quick(monkeypatch, tmp_path, Q.HardwareCheck(True), Q.HardwareCheck(True))
    assert code in (0, 4) and verdict["verdict"] in ("PASS", "FAIL") and verdict["mode"] == "quick" and verdict["total"] == 3
    assert "PROVISIONAL" in verdict["detail"] and "policy / SAH" in verdict["detail"]
    assert verdict["provenance"]["predictions"] and all(p["model_sha256"] for p in verdict["provenance"]["predictions"])
    report = (root / "10_summary" / "gate_summary.md").read_text(encoding="utf-8")
    assert "policy / SAH" in report and "Memory of the structures: **not measured**" in report
    scores = json.loads((root / "09_score" / "scores.json").read_text(encoding="utf-8"))
    assert all("choices" not in cell for cell in scores["cells"])
    expected = len(flow.MULTIPLIERS) * len(flow.RESIDENCIES) * len(flow.SPLITS) * 2  # quick has two seeds
    assert len(scores["cells"]) == expected and len(scores["own_factor_cells"]) == expected
    for cell in scores["cells"]:
        if cell["scored"]:
            assert cell["front_oracle_ms"] <= cell["best_single_ms"] * (1.0 + 1e-12)
            assert cell["policy_ms"] >= cell["front_oracle_ms"] * (1.0 - 1e-12)
