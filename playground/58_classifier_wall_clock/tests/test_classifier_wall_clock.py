"""
Idea 58: small tests, on small data. No full run. Times here are test fixtures and never reach a flow; the
only measured files read are idea 56's recorded outputs, read-only, and skipped where absent. The tool test
times 2 views with 3 passes and runs only where cwc_arm_timer is built (build/bin, or NOSP_CWC_TIMER).

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/58_classifier_wall_clock/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import json
import os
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
import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import pipeline  # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402
import wallclock_core as W  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
REPO = IDEA.parents[1]
OUT56 = F.OUT56
DIRECTIONS = 1080


def _need(*paths):
    for p in paths:
        if not Path(p).is_file():
            pytest.skip(f"{p} is not on this machine")


# -- views and arms ------------------------------------------------------------------------

def test_spread_keeps_order_and_takes_all_when_asked_for_more():
    views = list(range(100, 140))
    assert W.spread(views, 100) == views
    got = W.spread(views, 8)
    assert len(got) == 8 and got == sorted(got) and set(got) <= set(views) and got[0] == 100
    with pytest.raises(ValueError):
        W.spread(views, 0)


def test_the_arm_order_rotates_so_each_arm_is_timed_at_each_position_equally_often():
    orders = [W.arm_order(p) for p in range(9)]
    assert orders[0] == ["classifier", "sah", "constant"] and orders[1] == ["sah", "constant", "classifier"]
    for arm in W.ARMS:
        assert [o.index(arm) for o in orders].count(0) == 3


def test_arms_rows_name_the_pick_the_sah_tree_and_the_constant_cell():
    rows = W.arms_rows([917, 919, 920], [133, 73, 40], 73)
    assert len(rows) == 9
    by = {(v, a): c for v, a, c in rows}
    assert by[(917, "classifier")] == 133 and by[(919, "classifier")] == 73
    assert all(by[(v, "sah")] == W.SAH_CANDIDATE and by[(v, "constant")] == 73 for v in (917, 919, 920))
    assert [a for v, a, _ in rows if v == 919] == ["sah", "constant", "classifier"]
    with pytest.raises(ValueError):
        W.arms_rows([1, 2], [3], 73)


def test_the_arms_file_is_what_the_tool_reads(tmp_path):
    path = tmp_path / "arms.csv"
    W.write_arms_csv(path, W.arms_rows([5, 6], [1, 2], 3))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "view,arm,candidate" and lines[1] == "5,classifier,1" and lines[4] == "6,sah,-1"


# -- the timer file and its checks ---------------------------------------------------------

def _timer_text(rows, *, warmup=20, repeats=50, schedule="blocks", power=(1, 1)):
    head = ["# cwc_arm_timer v1", "# dataset=x.nospds", "# kernel=TraverseRay<false> uncounted single-thread steady_clock",
            f"# rays=64 aspect=1 warmup={warmup} repeats={repeats} schedule={schedule} ct=1 ci=1.2",
            f"# power_start={power[0]} power_end={power[1]} allow_battery=0", "# seconds=1.000", ",".join(W.TIMER_COLUMNS)]
    body = [f"{r['view']},{r['arm']},{r['candidate']},{r['order']},{r.get('degenerate', 0)},100,20,{r['proxy']!r},"
            f"{r['proxy']:.9g},{r.get('stored', 1)},{r.get('scorer', 1)},{r['ns']!r},{r['ns'] * 0.98!r},{r['ns'] * 1.02!r}"
            for r in rows]
    return "\n".join(head + body) + "\n"


def _fixture(views, ns_of, proxy_of=lambda v, a: 1000.0, picks=None, constant=73):
    """Timer rows for `views` in the flow's order; ns_of(view, arm) is the fixture's time."""
    picks = picks or [10] * len(views)
    asked = W.arms_rows(views, picks, constant)
    rows, seen = [], {}
    for v, a, c in asked:
        ns = ns_of(v, a)
        rows.append({"view": v, "arm": a, "candidate": c, "order": seen.get(v, 0), "degenerate": 0, "proxy": proxy_of(v, a),
                     "ns": ns, "median_ns": ns})
        seen[v] = seen.get(v, 0) + 1
    return asked, rows


def test_a_timer_file_reads_back_with_its_header(tmp_path):
    asked, rows = _fixture([917, 919], lambda v, a: 1.0e6)
    path = tmp_path / "t.csv"
    path.write_text(_timer_text(rows), encoding="utf-8")
    header, got = W.read_timer_csv(path)
    assert header["warmup"] == "20" and header["schedule"] == "blocks" and header["power_end"] == "1"
    assert [(r["view"], r["arm"], r["candidate"]) for r in got] == asked and got[0]["median_ns"] == 1.0e6
    assert W.timer_problems(header, got, asked, warmup=20, repeats=50, schedule="blocks", need_ac=True) == []
    path.write_text("view,arm\n1,x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        W.read_timer_csv(path)


@pytest.mark.parametrize("change, expect", [
    (dict(power=(1, 0)), "not on AC"),
    (dict(repeats=49), "repeats"),
    (dict(schedule="rounds"), "schedule"),
])
def test_a_timing_other_than_the_one_asked_for_is_refused(tmp_path, change, expect):
    asked, rows = _fixture([917, 919], lambda v, a: 1.0e6)
    path = tmp_path / "t.csv"
    path.write_text(_timer_text(rows, **change), encoding="utf-8")
    header, got = W.read_timer_csv(path)
    problems = W.timer_problems(header, got, asked, warmup=20, repeats=50, schedule="blocks", need_ac=True)
    assert any(expect in p for p in problems)


def test_missing_rows_or_trees_that_are_not_the_labelers_are_refused(tmp_path):
    asked, rows = _fixture([917, 919], lambda v, a: 1.0e6)
    path = tmp_path / "t.csv"
    path.write_text(_timer_text(rows[:-1]), encoding="utf-8")
    header, got = W.read_timer_csv(path)
    assert W.timer_problems(header, got, asked, warmup=20, repeats=50, schedule="blocks", need_ac=True)
    rows[2]["stored"] = 0
    rows[4]["scorer"] = 0
    path.write_text(_timer_text(rows), encoding="utf-8")
    header, got = W.read_timer_csv(path)
    problems = W.timer_problems(header, got, asked, warmup=20, repeats=50, schedule="blocks", need_ac=True)
    assert sum("counts are not" in p for p in problems) == 2


def test_the_proxy_check_absorbs_print_rounding_but_not_one_box_test():
    reference = {(917, "classifier"): (152872.406, 0), (917, "sah"): (153821.594, 0), (917, "constant"): (153362.797, 0)}
    rows = [{"view": 917, "arm": "classifier", "degenerate": 0, "proxy": 152872.40110230446},
            {"view": 917, "arm": "sah", "degenerate": 0, "proxy": 153821.6010746956},
            {"view": 917, "arm": "constant", "degenerate": 0, "proxy": 153362.80106711388}]
    assert W.proxy_problems(rows, reference, 1e-6) == []
    rows[0]["proxy"] += 1.0  # one more box test
    rows[1]["degenerate"] = 1
    problems = W.proxy_problems(rows, reference, 1e-6)
    assert len(problems) == 2 and "rejected" in problems[1]


# -- the ratios and the gate ---------------------------------------------------------------

def _views(directions=24):
    """Two shells of `directions` directions each, as view = shell * 1080 + direction."""
    return [s * DIRECTIONS + d for s in (0, 1) for d in range(directions)]


def _times(base):
    """A deterministic fixture: SAH at 1 ms with a per-view wobble; arm = base[arm] times that."""
    return lambda v, a: 1.0e6 * (1.0 + 0.03 * ((v * 7919) % 13) / 13.0) * base[a]


def _measure(views, ns_of):
    _, rows = _fixture(views, ns_of)
    draws = W.bootstrap_draws(views, DIRECTIONS, 400, 20261105)
    return W.measure_seed(rows, views, DIRECTIONS, draws=draws, level=0.95)


def test_the_ratio_and_ci_are_idea_56s_on_the_timed_columns():
    views = _views()
    m = _measure(views, _times({"classifier": 0.99, "sah": 1.0, "constant": 1.0}))
    _, rows = _fixture(views, _times({"classifier": 0.99, "sah": 1.0, "constant": 1.0}))
    t = W.table(rows)
    order = sorted(views)
    direct = W.C56.ratio_ci(W.column(t, order, "classifier", "median_ns"), W.column(t, order, "sah", "median_ns"),
                            W.C56.direction_ids(np.array(order), DIRECTIONS), W.bootstrap_draws(views, DIRECTIONS, 400, 20261105), 0.95)
    assert m["vs_sah"] == direct
    assert abs(m["vs_sah"][0] - 0.99) < 1e-12 and m["vs_sah"][1] <= 0.99 <= m["vs_sah"][2]
    assert m["directions"] == 24 and m["shells"] == [0, 1] and len(m["vs_sah_by_position"]) == 3


def test_a_classifier_faster_than_both_baselines_passes():
    m = {str(s): _measure(_views(), _times({"classifier": 0.98, "sah": 1.0, "constant": 1.0})) for s in (1337, 7, 42)}
    result = F.GATE_SPEC.evaluate(W.gate_rows(m, [1337, 7, 42]), expected=3)
    assert result.verdict == "PASS" and result.passed == 3


def test_a_classifier_that_beats_sah_but_not_the_best_constant_tree_fails():
    m = {str(s): _measure(_views(), _times({"classifier": 0.99, "sah": 1.0, "constant": 0.985})) for s in (1337, 7, 42)}
    rows = W.gate_rows(m, [1337, 7, 42])
    assert all(r["ratio_vs_sah"] < 1.0 and r["ratio_vs_sah_ci_upper"] < 1.0 for r in rows)
    assert all(r["ratio_vs_constant_ci_upper"] > 1.0 for r in rows)
    result = F.GATE_SPEC.evaluate(rows, expected=3)
    assert result.verdict == "FAIL" and result.passed == 0


def test_one_slow_seed_or_a_missing_seed_fails_the_gate():
    good = _measure(_views(), _times({"classifier": 0.98, "sah": 1.0, "constant": 1.0}))
    slow = _measure(_views(), _times({"classifier": 1.01, "sah": 1.0, "constant": 1.0}))
    assert F.GATE_SPEC.evaluate(W.gate_rows({"1337": good, "7": good, "42": slow}, [1337, 7, 42]), expected=3).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(W.gate_rows({"1337": good, "7": good}, [1337, 7, 42]), expected=3).verdict == "FAIL"


def test_the_inference_clock_times_every_item_after_its_warm_up():
    calls = []
    ticks = iter(range(0, 10_000, 5))
    medians = W.median_call_ns(calls.append, 3, warmup=4, repeats=5, clock=lambda: next(ticks))
    assert calls == [0] * 4 + [0] * 5 + [1] * 5 + [2] * 5 and medians == [5.0, 5.0, 5.0]
    with pytest.raises(ValueError):
        W.median_call_ns(calls.append, 0, warmup=1, repeats=1)


# -- the declared gate -----------------------------------------------------------------------

def test_the_gate_is_the_owners_sentence_verbatim():
    decisions = REPO / ".ignore" / "owner_decisions.md"
    _need(decisions)
    assert F.GATE.rstrip(".") in decisions.read_text(encoding="utf-8")
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert F.GATE in readme


def test_the_gate_spec_matches_the_sentence_and_the_config():
    spec = F.GATE_SPEC.to_dict()
    assert gate_spec.spec_consistency_errors(spec, F.GATE) == []
    assert spec["quantifier"] == "every" and spec["unit"] == "seed" and spec["min_units"] == 3 and spec["model_scored"]
    assert [(c["metric"], c["op"], c["threshold"]) for c in spec["criteria"]] == [
        ("ratio_vs_sah", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0), ("ratio_vs_constant_ci_upper", "<", 1.0)]
    assert F.CFG["timing"] == {"warmup": 20, "repeats": 50, "schedule": "blocks"} and F.CFG["ci_level"] == 0.95


def test_the_full_run_times_every_gate_view_with_the_owners_passes():
    full = F.PIPE.params.resolve(False)
    assert full["views"] == 972 and full["timing"]["warmup"] == 20 and full["timing"]["repeats"] == 50
    assert full["bootstrap_resamples"] == 10000 and full["seeds"] == [1337, 7, 42]
    assert [s.name for s in F.PIPE.stages] == ["inputs", "inference", "timing", "summary"]


def test_the_pins_match_the_files_this_flow_runs():
    assert F.pin_problems() == []


def test_the_ci_settings_are_idea_56s():
    cfg56 = json.loads((F.IDEA56 / "configs" / "classifier.json").read_text(encoding="utf-8"))
    assert F.idea56_problems({"verdict": "PASS", "mode": "full"}, cfg56) == []
    assert F.idea56_problems({"verdict": "FAIL", "mode": "full"}, cfg56)
    assert F.idea56_problems({"verdict": "PASS", "mode": "full"}, {**cfg56, "bootstrap_seed": 1})


# -- static checks ----------------------------------------------------------------------------

def test_no_rule_9_pattern_and_no_direct_decision():
    assert r9.check_files(SCRIPTS) == []
    for path in SCRIPTS:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert name != "decide", f"{path.name}:{node.lineno} decides directly"


def test_the_static_integrity_checks_pass():
    for check in (integrity.check_no_fake_data, integrity.check_launcher, integrity.check_verdict_matches_gate):
        result = check(IDEA)
        assert result.status in ("OK", "REVIEW"), result


# -- the timing stage refuses ------------------------------------------------------------------

def _timing_ctx(tmp_path, mode="full"):
    return SimpleNamespace(mode=mode, stage_dir=tmp_path, metrics={}, p=F.PIPE.params.resolve(mode == "quick"),
                           out={"views": [917, 919], "picks": {str(s): [133, 73] for s in F.CFG["seeds"]}, "constant": 73,
                                "dataset": "x.nospds", "arms56": str(tmp_path / "arms56.json")})


def test_a_refused_preflight_ends_incomplete_without_timing(monkeypatch, tmp_path):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: F.Q.HardwareCheck(False, "P3 power: on battery"))
    monkeypatch.setattr(F, "_time_seed", lambda *a, **k: pytest.fail("timed on a refused machine"))
    ctx = _timing_ctx(tmp_path)
    with pytest.raises(pipeline.Incomplete, match="preflight refused"):
        F.timing().fn(ctx)
    assert ctx.metrics["timing_valid"] == 0.0 and json.loads((tmp_path / "preflight.json").read_text())["valid"] is False


def test_the_tool_refusing_battery_power_ends_incomplete(monkeypatch, tmp_path):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: F.Q.HardwareCheck(True))
    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: tmp_path / name)
    monkeypatch.setattr(F.fc, "run", lambda cmd, **k: SimpleNamespace(returncode=3, stdout="", stderr=""))
    with pytest.raises(pipeline.Incomplete, match="off AC"):
        F.timing().fn(_timing_ctx(tmp_path))


def test_a_full_run_never_passes_allow_battery(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: tmp_path / name)
    ctx = _timing_ctx(tmp_path)
    seen.append(F._timer_command(ctx, tmp_path / "a.csv", tmp_path / "o.csv", allow_battery=False))
    assert "--allow-battery" not in [str(x) for x in seen[0]]
    assert [str(x) for x in seen[0]][-6:] == ["--warmup", "20", "--repeats", "50", "--schedule", "blocks"]


def test_load_during_the_timing_keeps_no_number(monkeypatch, tmp_path):
    made = []

    def fake_time(ctx, seed, **k):
        path = tmp_path / f"timer_seed{seed}.csv"
        path.write_text("x", encoding="utf-8")
        made.append(path)
        return path
    monkeypatch.setattr(F.Q, "hardware_check", lambda: F.Q.HardwareCheck(True))
    monkeypatch.setattr(F.Q, "load_after", lambda check: F.Q.HardwareCheck(False, "P4: busy"))
    monkeypatch.setattr(F, "_time_seed", fake_time)
    monkeypatch.setattr(F, "_time_inference", lambda ctx: {})
    with pytest.raises(pipeline.Incomplete, match="load appeared"):
        F.timing().fn(_timing_ctx(tmp_path))
    assert len(made) == 3 and not any(p.exists() for p in made)


# -- the summary stage decides through the gate -------------------------------------------------

def _summary_ctx(monkeypatch, tmp_path, base):
    monkeypatch.setattr(fc, "OUTPUT", tmp_path)
    views = _views(12)
    ctx = pipeline.Context(F.IDEA, "quick", F.PIPE.params.resolve(True), None)
    ctx.enter_stage(4, "summary")
    timers = {}
    for seed in F.CFG["seeds"]:
        _, rows = _fixture(views, _times(base))
        path = tmp_path / f"timer_seed{seed}.csv"
        path.write_text(_timer_text(rows), encoding="utf-8")
        timers[str(seed)] = str(path)
    (tmp_path / "inference_ns.json").write_text(json.dumps({str(s): [30000.0] * len(views) for s in F.CFG["seeds"]}))
    ctx.out = {"views": views, "directions": DIRECTIONS, "dataset": "x.nospds", "constant": 73, "timers": timers,
               "inference_ns": str(tmp_path / "inference_ns.json"), "proxy56": {"1337": 0.99459, "7": 0.99641, "42": 0.99773}}
    return ctx


def test_the_summary_decides_fail_when_the_constant_tree_is_as_fast(monkeypatch, tmp_path):
    ctx = _summary_ctx(monkeypatch, tmp_path, {"classifier": 0.99, "sah": 1.0, "constant": 0.985})
    decision = F.summary().fn(ctx)["_decision"]
    assert decision["verdict"] == "FAIL" and decision["total"] == 3 and "closes" in decision["detail"]
    text = (ctx.stage_dir / "gate_summary.md").read_text(encoding="utf-8")
    assert "**Verdict: FAIL - 0/3 seeds pass**" in text and "Inference (reported, not gated)" in text


def test_the_summary_decides_pass_when_the_classifier_beats_both(monkeypatch, tmp_path):
    ctx = _summary_ctx(monkeypatch, tmp_path, {"classifier": 0.98, "sah": 1.0, "constant": 1.0})
    decision = F.summary().fn(ctx)["_decision"]
    assert decision["verdict"] == "PASS" and decision["passed"] == 3 and "inside the runtime path" in decision["detail"]
    assert ctx.metrics["wall_vs_sah_seed7"] == pytest.approx(0.98, abs=1e-9)


# -- idea 56's recorded run, read-only --------------------------------------------------------------

def _need_idea56():
    _need(OUT56 / "state.json", OUT56 / "verdict.json", OUT56 / "04_picks" / "picks.json", OUT56 / "05_score" / "arms.json")


def _need_idea56_dataset():
    # The run's outputs are committed, its dataset (playground/_cache) is not: CI has the one and not the other.
    _need_idea56()
    _need(json.loads((OUT56 / "state.json").read_text(encoding="utf-8"))["stages"]["dataset"]["outputs"]["dataset"])


def test_idea_56s_run_gives_every_seed_a_pick_and_a_cost_on_every_gate_view():
    _need_idea56()
    state = json.loads((OUT56 / "state.json").read_text(encoding="utf-8"))
    heldout = state["stages"]["prepare"]["outputs"]["splits"][F.SPLIT]["heldout"]
    picks = json.loads((OUT56 / "04_picks" / "picks.json").read_text(encoding="utf-8"))
    arms56 = json.loads((OUT56 / "05_score" / "arms.json").read_text(encoding="utf-8"))
    assert len(heldout) == F.CFG["expected_gate_views"]
    for seed in F.CFG["seeds"]:
        assert len(picks[F.unit_name(seed)]) == len(heldout)
        assert len(W.reference_costs(arms56, F.SPLIT, seed, heldout)) == 3 * len(heldout)


def test_the_inputs_and_inference_stages_on_idea_56s_run(monkeypatch, tmp_path):
    """Quick mode: 12 gate views. The graphs are run again and must pick what idea 56 picked."""
    _need_idea56_dataset()
    pytest.importorskip("onnxruntime")
    monkeypatch.setattr(fc, "OUTPUT", tmp_path)
    ctx = pipeline.Context(F.IDEA, "quick", F.PIPE.params.resolve(True), None)
    ctx.enter_stage(1, "inputs")
    ctx.out.update(F.inputs().fn(ctx))
    assert len(ctx.out["views"]) == 12 and ctx.out["constant"] == 73 and ctx.out["directions"] == DIRECTIONS
    ctx.enter_stage(2, "inference")
    got = F.inference().fn(ctx)
    assert got["picks"] == ctx.out["picks56"] and len(got["prediction_provenance"]) == 3
    assert all(p["model_sha256"] and p["rows"] == 12 for p in got["prediction_provenance"])


def _timer_exe():
    path = Path(os.environ.get("NOSP_CWC_TIMER", fc.BIN / F.TIMER))
    if not path.is_file():
        pytest.skip(f"{path} is not built")
    return path


def test_the_tool_times_idea_56s_trees_and_reproduces_their_proxy(tmp_path):
    """Two gate views, three passes, power not required: a wiring check, never a measurement."""
    exe = _timer_exe()
    _need_idea56_dataset()
    state = json.loads((OUT56 / "state.json").read_text(encoding="utf-8"))
    split = state["stages"]["prepare"]["outputs"]["splits"][F.SPLIT]
    picks = json.loads((OUT56 / "04_picks" / "picks.json").read_text(encoding="utf-8"))
    arms56 = json.loads((OUT56 / "05_score" / "arms.json").read_text(encoding="utf-8"))
    views = W.spread(split["heldout"], 2)
    position = {v: i for i, v in enumerate(split["heldout"])}
    seed = F.CFG["seeds"][0]
    asked = W.arms_rows(views, [picks[F.unit_name(seed)][position[v]] for v in views], split["constant"])
    arms, out = tmp_path / "arms.csv", tmp_path / "timer.csv"
    W.write_arms_csv(arms, asked)
    dataset = state["stages"]["dataset"]["outputs"]["dataset"]
    for schedule in ("blocks", "rounds"):
        proc = subprocess.run([str(exe), "--dataset", dataset, "--arms", str(arms), "--out", str(out), "--warmup", "1",
                               "--repeats", "3", "--schedule", schedule, "--allow-battery"], cwd=str(REPO),
                              capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stderr
        header, got = W.read_timer_csv(out)
        assert W.timer_problems(header, got, asked, warmup=1, repeats=3, schedule=schedule, need_ac=False) == []
        assert W.proxy_problems(got, W.reference_costs(arms56, F.SPLIT, seed, views), F.CFG["proxy_parity_max_rel_error"]) == []


def test_the_tool_refuses_a_malformed_arms_file(tmp_path):
    exe = _timer_exe()
    _need_idea56_dataset()  # a missing dataset also exits 2, which would pass this test for the wrong reason
    dataset = json.loads((OUT56 / "state.json").read_text(encoding="utf-8"))["stages"]["dataset"]["outputs"]["dataset"]
    arms = tmp_path / "arms.csv"
    for body in ("view,arm,candidate\n917,sah,-1\n919,sah,-1\n917,constant,73\n",  # view 917 not consecutive
                 "view,arm,candidate\n917,sah,153\n",                             # no such cell
                 "view,arm,candidate\n917,sah,-1\n917,sah,73\n"):                 # one arm twice
        arms.write_text(body, encoding="utf-8")
        proc = subprocess.run([str(exe), "--dataset", dataset, "--arms", str(arms), "--out", str(tmp_path / "o.csv"),
                               "--allow-battery"], cwd=str(REPO), capture_output=True, text=True, timeout=120)
        assert proc.returncode == 2, (body, proc.stdout, proc.stderr)
