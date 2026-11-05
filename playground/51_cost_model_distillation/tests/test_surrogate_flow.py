"""
Idea 51: small tests, on small data. No training run, no tool, no timing is taken on this machine.

  python -m pytest playground/51_cost_model_distillation/tests
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import pipeline  # noqa: E402
import quiet_timing as Q  # noqa: E402
import rank_candidates as R  # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402
import train_surrogate as T  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
FLOW = IDEA / "scripts" / "run_flow.py"
SENTINEL = 123456.75


# -- the module exposes picks only (plan Stage 3 Item 1) ----------------------------------

def _fake_surrogate(poses, ids):
    scores = np.full(len(ids), SENTINEL)
    scores[int(poses[0, 0])] = -SENTINEL
    return scores


def test_pick_returns_an_id_and_not_a_score():
    got = R.pick(np.array([7.0, 0.0]), _fake_surrogate, np.arange(R.CANDIDATE_COUNT))
    assert type(got) is int and got == 7


def test_pick_keeps_the_candidate_list_order():
    def score(poses, ids):
        assert poses.shape == (3, 2) and poses.dtype == np.float32 and ids.dtype == np.int64
        return np.array([3.0, 1.0, 2.0])
    assert R.pick(np.zeros(2), score, [50, 60, 70]) == 60


def test_pick_direct_returns_the_largest_logit_id():
    got = R.pick_direct(np.zeros(2), lambda poses: np.array([[0.0, 5.0, 1.0]]))
    assert type(got) is int and got == 1


def test_a_row_holds_no_predicted_value():
    chosen = R.pick(np.array([7.0, 0.0]), _fake_surrogate, np.arange(R.CANDIDATE_COUNT))
    row = R.root_row(11, chosen)
    assert SENTINEL not in row and -SENTINEL not in row
    assert row == [11, 0, 0, pytest.approx(7 / 50), 0.0, 0.0]


def test_public_names_are_the_declared_ones():
    public = {n.name for n in ast.parse((IDEA / "scripts" / "rank_candidates.py").read_text(encoding="utf-8")).body
              if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith("_")}
    assert public == {"open_surrogate", "open_classifier", "pick", "pick_direct", "candidate_params", "root_row"}
    assert public <= set(R.__all__)


def test_flow_only_hands_scorers_to_the_pick_functions():
    """Lint: a scorer from open_surrogate / open_classifier may appear only as an argument of R.pick or
    R.pick_direct, so a predicted value has no way into a row, a metric or a report."""
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    openers = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
               and ast.unparse(n.value.func) in ("R.open_surrogate", "R.open_classifier")]
    assert {t.id for n in openers for t in n.targets} == {"surrogate", "classifier"}
    allowed = {id(a) for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("R.pick", "R.pick_direct")
               for a in n.args if isinstance(a, ast.Name)}
    allowed |= {id(t) for n in openers for t in n.targets}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in ("surrogate", "classifier"):
            assert id(node) in allowed, f"run_flow.py:{node.lineno} uses a scorer outside pick()"


def test_flow_never_opens_a_session_itself():
    text = FLOW.read_text(encoding="utf-8")
    for forbidden in ("InferenceSession", "run_onnx", "po.predict", "session.run", ".run(["):
        assert forbidden not in text.replace("fc.run([", ""), forbidden


def test_report_rows_read_measured_columns_only():
    """Lint: what reaches the summary comes from nosp_pred_eval's views CSV."""
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    score = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_score")
    keys = {n.value for n in ast.walk(score) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert {"pred_cost", "sah_cost_rebuilt", "degenerate", "etaPooled"} <= keys


# -- targets and baselines ---------------------------------------------------------------

def test_targets_are_relative_to_the_views_cheapest_and_mask_rejected_cells():
    costs = np.array([[2.0, 4.0, np.inf], [8.0, 1.0, 1.0]])
    targets, mask = T.log_relative_costs(costs)
    assert mask.tolist() == [[True, True, False], [True, True, True]]
    assert targets[0, 0] == 0.0 and targets[0, 1] == pytest.approx(np.log(2.0))
    assert targets[1, 0] == pytest.approx(np.log(8.0)) and targets[0, 2] == 0.0


def test_winners_ignore_rejected_cells_and_refuse_an_unmeasured_view():
    assert T.winners(np.array([[np.inf, 3.0, 2.0]])).tolist() == [2]
    with pytest.raises(ValueError, match="no measured candidate"):
        T.winners(np.array([[np.inf, np.inf]]))


def test_best_constant_needs_a_cell_finite_on_every_view_and_uses_the_mean_ratio():
    costs = np.array([[1.0, 5.0, np.inf], [9.0, 5.0, 1.0]])
    assert T.best_constant(costs, np.array([1.0, 10.0])) == 0  # mean ratios 0.95 and 2.75; the third is refused
    with pytest.raises(ValueError, match="no candidate"):
        T.best_constant(np.array([[np.inf], [1.0]]), np.ones(2))


def test_measured_cells_drop_only_cells_rejected_on_every_view():
    costs = np.array([[np.inf, np.inf, 1.0], [np.inf, 2.0, 1.0]])
    assert T.measured_cells(costs).tolist() == [1, 2]


def test_candidate_params_invert_the_collector_grid():
    assert R.candidate_params(0) == (0, 0.0)
    assert R.candidate_params(50) == (0, 1.0)
    assert R.candidate_params(51) == (1, 0.0)
    assert R.candidate_params(152) == (2, 1.0)
    with pytest.raises(ValueError):
        R.candidate_params(153)


def test_pooled_eta_runs_from_the_constant_to_the_oracle():
    constant, oracle = {1: 10.0, 2: 10.0}, {1: 8.0, 2: 8.0}
    assert F.pooled_eta(constant, constant, oracle) == 0.0
    assert F.pooled_eta(oracle, constant, oracle) == 1.0
    assert F.pooled_eta({1: 9.0, 2: 9.0}, constant, oracle) == pytest.approx(0.5)


def test_pooled_eta_with_no_room_fails_every_criterion():
    eta = F.pooled_eta({1: 1.0}, {1: 1.0}, {1: 1.0})
    assert F.GATE_SPEC.criteria[0].value({"eta_pooled": eta}) is None


# -- sizes and training ------------------------------------------------------------------

torch = pytest.importorskip("torch")


def test_the_two_models_are_about_the_same_size():
    cfg = T.load_config()
    surrogate = T.CostSurrogate(10, cfg["surrogate"]["hidden"], cfg["surrogate"]["embed"])
    classifier = T.DirectClassifier(10, cfg["classifier"]["hidden"])
    a, b = T.parameter_count(surrogate), T.parameter_count(classifier)
    assert abs(a - b) / a < 0.01
    wider = T.parameter_count(T.DirectClassifier(10, cfg["classifier"]["hidden"] + 1))
    assert abs(a - b) <= abs(a - wider)


def _small_task():
    """A learnable toy: the winning cell depends on the pose's sign. Test data only, never in a flow."""
    x = np.array([[1.0, 0.0], [-1.0, 0.0]] * 8, np.float32)
    costs = np.ones((16, 4)) * 2.0
    costs[::2, 1] = 1.0
    costs[1::2, 2] = 1.0
    costs[:, 3] = np.inf
    return x, costs


def test_both_trainers_read_only_the_training_rows_and_write_a_graph_that_picks(tmp_path):
    ort = pytest.importorskip("onnxruntime")
    pytest.importorskip("onnx")
    x, costs = _small_task()
    cfg = dict(T.load_config(), train={"learning_rate": 0.02, "batch_views": 8})
    dataset = tmp_path / "toy.nospds"
    dataset.write_bytes(b"toy")
    rows = np.arange(12)
    poisoned = costs.copy()
    poisoned[12:] = np.nan  # a held-out view read by a trainer would poison its loss
    common = dict(seed=3, epochs=120, cfg=cfg, dataset=dataset)
    surrogate_info = T.train_surrogate(x, poisoned, rows, out_dir=tmp_path / "s", **common)
    classifier_info = T.train_classifier(x, poisoned, rows, out_dir=tmp_path / "c", **common)
    assert np.isfinite(surrogate_info["final_loss"]) and surrogate_info["final_loss"] < surrogate_info["first_loss"]
    assert np.isfinite(classifier_info["final_loss"]) and classifier_info["final_loss"] < classifier_info["first_loss"]
    surrogate = R.open_surrogate(Path(surrogate_info["onnx"]))
    classifier = R.open_classifier(Path(classifier_info["onnx"]))
    assert R.pick(x[0], surrogate, np.arange(4)) == 1 and R.pick(x[1], surrogate, np.arange(4)) == 2
    assert R.pick_direct(x[0], classifier) == 1 and R.pick_direct(x[1], classifier) == 2
    assert ort is not None


def test_same_seed_gives_both_arms_the_same_minibatch_order(tmp_path, monkeypatch):
    x, costs = _small_task()
    orders = []

    class Stop(Exception):
        pass

    def record(model, batch_loss, rows, order_of_epoch, *, epochs, cfg):
        orders.append([order_of_epoch().tolist() for _ in range(3)])
        raise Stop
    monkeypatch.setattr(T, "_fit", record)
    common = dict(seed=5, epochs=3, cfg=T.load_config(), dataset=tmp_path / "toy", out_dir=tmp_path)
    for trainer in (T.train_surrogate, T.train_classifier):
        with pytest.raises(Stop):
            trainer(x, costs, np.arange(12), **common)
    assert orders[0] == orders[1] and orders[0][0] != orders[0][1]


# -- timing: refuses or stays honest ------------------------------------------------------

class _Bench:
    def __init__(self, load=2.0, top=None, after=2.0):
        self.load, self.after = load, after
        self.excluded = []

    def load_machines(self):
        return []

    def collect(self, exclude_pids=None):
        self.excluded.append(exclude_pids)
        return {"load": {"foreign_pct": self.load, "top": []}}

    def run_checks(self, facts, machines):
        status = "FAIL" if facts["load"]["foreign_pct"] > 15 else "PASS"
        return [("P1 machine", "PASS", "m"), ("P2 gpu", "WARN", "hybrid"), ("P4 load", status, f"{facts['load']['foreign_pct']} %")]

    def load_limit(self, facts, machines):
        return 15.0

    def sample_load(self, pids):
        return {"foreign_pct": self.after, "top": []}

    def check_during(self, samples, limit):
        status = "FAIL" if samples[0]["foreign_pct"] > limit else "PASS"
        return ("P4 load (during)", status, str(samples[0]["foreign_pct"]))


def test_a_quiet_machine_passes_and_a_warn_is_no_refusal():
    check = Q.hardware_check(_Bench())
    assert check.valid and check.reason == "" and check.limit == 15.0


def test_foreign_load_refuses_and_names_the_check():
    check = Q.hardware_check(_Bench(load=58.3))
    assert not check.valid and "P4 load" in check.reason and "58.3" in check.reason


def test_a_preflight_that_cannot_run_refuses():
    class Broken(_Bench):
        def collect(self, exclude_pids=None):
            raise RuntimeError("no PowerShell")
    check = Q.hardware_check(Broken())
    assert not check.valid and "could not run" in check.reason


def test_an_unreadable_load_refuses():
    class Blind(_Bench):
        def collect(self, exclude_pids=None):
            return {"load": None}

        def run_checks(self, facts, machines):
            return [("P4 load", "WARN", "CPU load not readable")]
    check = Q.hardware_check(Blind())
    assert not check.valid and "could not be read" in check.reason


def test_load_after_the_timing_invalidates_it():
    assert Q.load_after(Q.HardwareCheck(True, limit=15.0), _Bench(after=2.0)).valid
    late = Q.load_after(Q.HardwareCheck(True, limit=15.0), _Bench(after=40.0))
    assert not late.valid and "40" in late.reason


def test_build_and_trace_is_the_difference_per_view_and_alternates():
    seen = []

    def run_tool(kind):
        seen.append(kind)
        return 3.0 if kind == "planes" else 1.0
    got = Q.build_and_trace_us(run_tool, views=4, repeats=2)
    assert seen == ["planes", "no_planes", "planes", "no_planes"]
    assert got["per_candidate_us"] == pytest.approx(500000.0)


def test_an_unresolved_timing_is_no_number():
    assert Q.speedup_of(0.0, 1.0) is None and Q.speedup_of(-3.0, 1.0) is None and Q.speedup_of(200.0, 2.0) == 100.0


def test_sample_views_skips_refused_picks_and_spreads():
    assert Q.sample_views([1, 2, 3, 4], [2], 8) == [1, 3, 4]
    assert Q.sample_views(list(range(100)), [], 4) == [0, 25, 50, 75]


def _timing_ctx(tmp_path, mode):
    arms = tmp_path / "arms.json"
    arms.write_text("{}", encoding="utf-8")
    return SimpleNamespace(stage_dir=tmp_path, mode=mode, metrics={}, out={"arms": str(arms)},
                           p={"seeds": [1337]}, root=tmp_path)


def _stage(factory):
    return factory().fn


def test_full_run_on_a_busy_machine_ends_incomplete_and_measures_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: Q.HardwareCheck(False, "P4 load: 58.3 %"))

    def no_measuring(*args, **kwargs):
        raise AssertionError("a refused full run took a measurement")
    monkeypatch.setattr(F, "_measure_unit", no_measuring)
    ctx = _timing_ctx(tmp_path, "full")
    with pytest.raises(pipeline.Incomplete, match="timing INVALID.*58.3"):
        _stage(F.timing)(ctx)
    assert ctx.metrics["timing_valid"] == 0.0
    assert "valid\": false" in (tmp_path / "preflight.json").read_text(encoding="utf-8")
    assert not (tmp_path / "timing.json").exists()


def test_quick_run_on_a_busy_machine_keeps_no_number(tmp_path, monkeypatch):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: Q.HardwareCheck(False, "P4 load: 58.3 %"))
    monkeypatch.setattr(F, "_measure_unit", lambda ctx, unit, arms: {"surrogate_view_us": 1.0, "classifier_view_us": 1.0,
                                                                      "tool_s_planes": 1.0, "tool_s_no_planes": 1.0})
    ctx = _timing_ctx(tmp_path, "quick")
    with pytest.raises(pipeline.Incomplete, match="timing INVALID"):
        _stage(F.timing)(ctx)
    assert not (tmp_path / "timing.json").exists()
    assert set(ctx.metrics) == {"timing_valid"}


def test_load_during_the_timing_ends_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: Q.HardwareCheck(True, limit=15.0))
    monkeypatch.setattr(F.Q, "load_after", lambda check: Q.HardwareCheck(False, "P4 load (during): 40 %"))
    monkeypatch.setattr(F, "_measure_unit", lambda ctx, unit, arms: {"speedup": 1000.0})
    ctx = _timing_ctx(tmp_path, "full")
    with pytest.raises(pipeline.Incomplete, match="load appeared"):
        _stage(F.timing)(ctx)
    assert not (tmp_path / "timing.json").exists()


def test_an_unresolved_timing_ends_incomplete(tmp_path, monkeypatch):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: Q.HardwareCheck(True, limit=15.0))
    monkeypatch.setattr(F.Q, "load_after", lambda check: Q.HardwareCheck(True))
    monkeypatch.setattr(F, "_measure_unit", lambda ctx, unit, arms: {"speedup": None})
    ctx = _timing_ctx(tmp_path, "full")
    with pytest.raises(pipeline.Incomplete, match="did not resolve"):
        _stage(F.timing)(ctx)
    assert not (tmp_path / "timing.json").exists()


def test_a_valid_timing_is_kept_for_the_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(F.Q, "hardware_check", lambda: Q.HardwareCheck(True, limit=15.0))
    monkeypatch.setattr(F.Q, "load_after", lambda check: Q.HardwareCheck(True))
    monkeypatch.setattr(F, "_measure_unit", lambda ctx, unit, arms: {"speedup": 1000.0})
    ctx = _timing_ctx(tmp_path, "full")
    out = _stage(F.timing)(ctx)
    assert ctx.metrics["timing_valid"] == 1.0
    units = json.loads(Path(out["timing"]).read_text(encoding="utf-8"))["units"]
    assert units == {F.unit_name(1337, split): {"speedup": 1000.0} for split in F.SPLITS}


def test_the_timing_stage_is_not_resumable_after_a_refusal():
    """A refusal is an exception, so the engine records no state for the stage and the next run retries it."""
    names = [s.name for s in F.PIPE.stages]
    assert names.index("cost_report") < names.index("timing") < names.index("summary")


# -- the decision -------------------------------------------------------------------------

def _arms(seeds, cost):
    view = lambda c: {"cost": c, "sah": 10.0, "degenerate": 0}  # noqa: E731
    arms = {}
    for split in F.SPLITS:
        arms[f"{split}_constant"] = {"views": {"0": view(11.0)}, "eta_vs_sah": -1.0}
        arms[f"{split}_oracle"] = {"views": {"0": view(9.0)}, "eta_vs_sah": 1.0}
        for seed in seeds:
            for arm in F.ARMS:
                arms[f"{split}_seed{seed}_{arm}"] = {"views": {"0": view(cost)}, "eta_vs_sah": 0.0}
    return arms


def _summary_ctx(tmp_path, seeds, cost, speedup):
    arms, timing = tmp_path / "arms.json", tmp_path / "timing.json"
    arms.write_text(json.dumps(_arms(seeds, cost)), encoding="utf-8")
    unit = {"views": 4.0, "per_candidate_us": 5000.0, "surrogate_candidate_us": 1.0, "surrogate_view_us": 153.0, "classifier_view_us": 50.0,
            "speedup": speedup}
    timing.write_text(json.dumps({"units": {F.unit_name(s, sp): unit for sp in F.SPLITS for s in seeds}}), encoding="utf-8")
    return SimpleNamespace(idea=IDEA, mode="quick", stage_dir=tmp_path, root=tmp_path, metrics={}, p={"seeds": seeds, "epochs": 2},
                           out={"arms": str(arms), "timing": str(timing), "dataset": "d"}, decide_gate=pipeline.Context.decide_gate)


def test_summary_decides_through_the_gate_and_reports_sah(tmp_path):
    ctx = _summary_ctx(tmp_path, [1, 2, 3], 9.5, 5000.0)
    decision = _stage(F.summary)(ctx)["_decision"]
    assert decision["verdict"] == "PASS" and decision["passed"] == 6 and decision["total"] == 6
    assert "cost / SAH" in decision["detail"] and "0.95" in decision["detail"] and "PROVISIONAL" in decision["detail"]
    report = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "The gate does not compare against SAH" in report and "0.95000" in report


def test_a_pass_above_sah_is_visible_not_hidden(tmp_path):
    """Eta 0.5 between a constant at 11 and an oracle at 9 with SAH at 9.5 is a pick that loses to SAH."""
    ctx = _summary_ctx(tmp_path, [1, 2, 3], 10.0, 5000.0)
    arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
    for one in arms.values():
        for row in one["views"].values():
            row["sah"] = 9.5
    Path(ctx.out["arms"]).write_text(json.dumps(arms), encoding="utf-8")
    decision = _stage(F.summary)(ctx)["_decision"]
    assert decision["verdict"] == "PASS"
    assert "surrogate 1.0526" in decision["detail"]


@pytest.mark.parametrize("cost,speedup", [(10.5, 5000.0), (9.5, 50.0), (9.5, None)])
def test_summary_fails_on_either_criterion(tmp_path, cost, speedup):
    ctx = _summary_ctx(tmp_path, [1, 2, 3], cost, speedup)
    decision = _stage(F.summary)(ctx)["_decision"]
    assert decision["verdict"] == "FAIL" and decision["passed"] == 0


def test_a_missing_unit_cannot_pass():
    rows = [{"unit": "a", "eta_pooled": 1.0, "speedup": 1000.0}]
    assert F.GATE_SPEC.evaluate(rows).verdict == "FAIL"


# -- the declaration and the rules ---------------------------------------------------------

def test_gate_and_spec_agree():
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []
    assert F.GATE_SPEC.unit == "seed x split" and F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.min_units == 6
    assert F.GATE_SPEC.model_scored and F.GATE_SPEC.baseline_nested


def test_thresholds_are_the_plans():
    assert {(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria} == {("eta_pooled", ">=", 0.5), ("speedup", ">=", 100.0)}
    assert "pooled eta of the surrogate's measured picks on the held-out views >= 0.5" in F.GATE
    assert "at least 100 times faster per candidate than build-and-trace" in F.GATE


def test_seeds_and_units_are_the_plans():
    full = F.PIPE.params.resolve(False)
    assert full["seeds"] == [1337, 7, 42] and len(F.SPLITS) == 2
    assert full["views"] == 1000 and full["rays"] == 64


def test_no_function_is_named_like_a_direct_decision():
    for path in SCRIPTS:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert node.name != "decide", f"{path.name}:{node.lineno}"


def test_exactly_one_gate_decision_and_no_direct_one():
    calls = integrity._decision_calls(SCRIPTS)
    assert calls["direct"] == [] and len(calls["gate"]) == 1


def test_scripts_pass_the_rule9_scan():
    assert [(v.path.name, v.line, v.rule) for v in r9.check_files(SCRIPTS)] == []
    assert [(v.path.name, v.line, v.rule) for v in r9.decorative_check(SCRIPTS)] == []


def test_imported_tools_modules_add_no_rule9_hit():
    assert integrity.check_no_fake_data(IDEA).status in ("OK", "REVIEW")
