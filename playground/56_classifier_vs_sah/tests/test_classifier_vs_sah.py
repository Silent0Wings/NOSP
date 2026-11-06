"""
Idea 56: small tests, on small data. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/56_classifier_vs_sah/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import classifier_core as C  # noqa: E402
import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import pipeline  # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
FLOW = IDEA / "scripts" / "run_flow.py"
IDEA51 = IDEA.parent / "51_cost_model_distillation"
IDEA51_OUTPUT = IDEA.parent / "_output" / "51_cost_model_distillation" / "full"


# -- the bootstrap ---------------------------------------------------------------------

def test_draws_are_reproducible_and_in_range():
    a = C.split_bootstrap_draws(7, 50, 3)
    assert a.shape == (50, 7) and a.min() >= 0 and a.max() < 7
    assert (a == C.split_bootstrap_draws(7, 50, 3)).all()
    assert not (a == C.split_bootstrap_draws(7, 50, 4)).all()
    with pytest.raises(ValueError):
        C.split_bootstrap_draws(0, 50, 3)


def test_the_ratio_is_of_sums_and_not_a_mean_of_ratios():
    cost, sah = np.array([1.0, 90.0]), np.array([2.0, 100.0])
    assert C.pooled_ratio(cost, sah) == pytest.approx(91.0 / 102.0)


def test_a_constant_ratio_has_no_width():
    sah = np.array([10.0, 20.0, 30.0, 40.0])
    got = C.ratio_ci(0.9 * sah, sah, np.array([0, 1, 2, 3]), C.split_bootstrap_draws(4, 200, 1), 0.95)
    assert got == pytest.approx((0.9, 0.9, 0.9))


def test_views_of_one_direction_move_together():
    """Two directions over two shells. A view-level resample could mix them; a direction-level one has
    only three outcomes, so every resample is one of them."""
    cost = np.array([9.0, 9.0, 11.0, 11.0])
    sah = np.full(4, 10.0)
    dirs = np.array([0, 0, 1, 1])
    draws = np.array([[0, 0], [1, 1], [0, 1]])
    point, low, high = C.ratio_ci(cost, sah, dirs, draws, 0.0)
    assert point == 1.0 and low == high == 1.0  # the 50th percentile of 0.9, 1.0, 1.1
    assert C.ratio_ci(cost, sah, dirs, draws, 1.0)[1:] == pytest.approx((0.9, 1.1))


def test_resampling_directions_is_wider_than_views_when_a_direction_repeats():
    gen = np.random.default_rng(5)  # test fixture
    per_direction = gen.normal(0.0, 0.05, 50)
    dirs = np.repeat(np.arange(50), 6)
    sah = np.full(300, 10.0)
    cost = sah * (1.0 + np.repeat(per_direction, 6))
    wide = C.ratio_ci(cost, sah, dirs, C.split_bootstrap_draws(50, 2000, 1), 0.95)
    narrow = C.ratio_ci(cost, sah, np.arange(300), C.split_bootstrap_draws(300, 2000, 1), 0.95)
    assert wide[2] - wide[1] > 1.5 * (narrow[2] - narrow[1])


def test_a_cost_that_is_not_finite_gives_nan_and_no_ci():
    got = C.ratio_ci(np.array([1.0, np.inf]), np.ones(2), np.array([0, 1]), C.split_bootstrap_draws(2, 5, 1), 0.95)
    assert all(np.isnan(x) for x in got)


def test_mismatched_inputs_are_refused():
    with pytest.raises(ValueError):
        C.ratio_ci(np.ones(2), np.ones(3), np.arange(2), C.split_bootstrap_draws(2, 5, 1), 0.95)
    with pytest.raises(ValueError):
        C.ratio_ci(np.ones(3), np.ones(3), np.arange(3), C.split_bootstrap_draws(2, 5, 1), 0.95)


# -- unseen directions ------------------------------------------------------------------

def test_a_view_is_a_shell_and_a_direction():
    views = np.array([0, 5, 1085, 6479])
    assert C.direction_ids(views, 1080).tolist() == [0, 5, 5, 1079]
    assert C.shell_ids(views, 1080).tolist() == [0, 0, 1, 5]


def test_a_direction_on_both_sides_is_found():
    assert C.shared_directions(np.array([1, 2, 12]), np.array([3, 22]), 10) == [2]
    assert C.shared_directions(np.array([1, 11]), np.array([2, 12]), 10) == []


def test_the_dump_gives_unit_directions_of_the_first_shell(tmp_path):
    path = tmp_path / "poses.csv"
    path.write_text("# poses=4 mesh_sha256=x\nindex,px,py,pz,tx,ty,tz\n0,2,1,1,1,1,1\n1,1,3,1,1,1,1\n2,9,9,9,1,1,1\n", encoding="utf-8")
    got = C.read_dump_directions(path, 2)
    assert got == pytest.approx(np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]))
    with pytest.raises(ValueError, match="poses"):
        C.read_dump_directions(path, 4)


def test_nearest_angle_is_to_the_closest_reference():
    got = C.nearest_angles_deg(np.array([[1.0, 0.0, 0.0]]), np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]]))
    assert got == pytest.approx([0.0], abs=1e-3)


def _lattice_ctx(tmp_path, mode, angle_deg):
    """A pose dump standing in for the tool, and records whose held-out direction is angle_deg from it."""
    rad = np.radians(angle_deg)
    records = np.zeros(2, dtype=[("pose", [("posX", "f8"), ("posY", "f8"), ("posZ", "f8")])])
    records["pose"]["posX"], records["pose"]["posY"] = [np.cos(rad), -np.cos(rad)], [np.sin(rad), -np.sin(rad)]
    return SimpleNamespace(mode=mode, stage_dir=tmp_path, metrics={}, p={"shells": "1", "datagen_seed": 1}), records


def _fake_dump(args, log=None, **kwargs):
    Path(args[2]).write_text("index,px,py,pz,tx,ty,tz\n" + "".join(f"{i},1,0,0,0,0,0\n" for i in range(1000)), encoding="utf-8")


def test_a_full_run_refuses_a_lattice_it_has_already_seen(tmp_path, monkeypatch):
    monkeypatch.setattr(F.fc, "run", _fake_dump)
    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: name)
    ctx, records = _lattice_ctx(tmp_path, "full", 0.01)
    with pytest.raises(F.fc.StepFailed, match="replay a known number"):
        F._check_lattice_is_new(ctx, records, np.array([0]))


def test_a_full_run_accepts_a_new_lattice_and_records_the_angle(tmp_path, monkeypatch):
    monkeypatch.setattr(F.fc, "run", _fake_dump)
    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: name)
    ctx, records = _lattice_ctx(tmp_path, "full", 3.0)
    F._check_lattice_is_new(ctx, records, np.array([0]))
    assert ctx.metrics["gate_direction_min_angle_to_idea51_deg"] == pytest.approx(3.0, abs=0.01)


def test_a_quick_run_only_reports_the_angle(tmp_path, monkeypatch):
    monkeypatch.setattr(F.fc, "run", _fake_dump)
    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: name)
    ctx, records = _lattice_ctx(tmp_path, "quick", 0.01)
    F._check_lattice_is_new(ctx, records, np.array([0]))
    assert "gate_direction_min_angle_to_idea51_deg" in ctx.metrics


# -- selection never reads a gate view --------------------------------------------------

def test_the_constant_cell_ignores_the_held_out_rows():
    costs = np.array([[1.0, 5.0], [9.0, 5.0], [np.nan, np.nan]])
    sah = np.array([1.0, 10.0, np.nan])
    assert F.fold_constant(costs, sah, np.array([0, 1])) == 0


def test_the_flow_reads_no_validation_rows():
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    assert not [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "val"]


def test_training_and_the_constant_read_only_training_rows():
    """Lint: what prepare and train hand on is indexed by training rows, the held-out list only by picks and score."""
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    trainer = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "T.train_classifier")
    assert ast.unparse(trainer.args[2]) == "rows"
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "train")
    assign = next(n for n in ast.walk(fn) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "rows")
    assert "'train'" in ast.unparse(assign.value)
    assert "heldout" not in ast.unparse(fn)


torch = pytest.importorskip("torch")


def test_a_held_out_view_cannot_reach_the_trainer(tmp_path):
    pytest.importorskip("onnx")
    x = np.array([[1.0, 0.0], [-1.0, 0.0]] * 8, np.float32)
    costs = np.ones((16, 4)) * 2.0
    costs[::2, 1], costs[1::2, 2], costs[:, 3] = 1.0, 1.0, np.inf
    costs[12:] = np.nan  # a held-out view read by the trainer would poison its loss
    dataset = tmp_path / "toy.nospds"
    dataset.write_bytes(b"toy")
    cfg = dict(F.CFG, train={"learning_rate": 0.02, "batch_views": 8})
    got = F.T.train_classifier(x, costs, np.arange(12), seed=3, epochs=30, cfg=cfg, out_dir=tmp_path / "c", dataset=dataset)
    assert np.isfinite(got["final_loss"]) and got["final_loss"] < got["first_loss"]


# -- this is idea 51's arm, unchanged ---------------------------------------------------

def test_the_pins_match_idea_51():
    assert F.pin_problems() == []


def test_a_changed_idea_51_file_is_named(tmp_path):
    for name in F.IDEA51_PINS:
        (tmp_path / name).write_bytes((IDEA51 / "scripts" / name).read_bytes())
    (tmp_path / "train_surrogate.py").write_bytes(b"changed")
    assert F.pin_problems(tmp_path) == ["train_surrogate.py"]


def test_the_arm_is_configured_as_idea_51s():
    theirs = json.loads((IDEA51 / "configs" / "surrogate.json").read_text(encoding="utf-8"))
    assert F.CFG["classifier"] == theirs["classifier"] and F.CFG["train"] == theirs["train"]
    assert F.CFG["label_parity_max_rel_error"] == theirs["label_parity_max_rel_error"]


def test_the_scorer_only_reaches_pick_direct():
    """Lint: a scorer may appear only as an argument of R.pick_direct, so no logit reaches a row or a report."""
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    allowed = {id(a) for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == "R.pick_direct"
               for a in n.args if isinstance(a, ast.Name)}
    openers = [n for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
               and ast.unparse(n.value.func) == "R.open_classifier"]
    allowed |= {id(t) for n in openers for t in n.targets}
    assert len(openers) == 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "classifier":
            assert id(node) in allowed, f"run_flow.py:{node.lineno}"


def test_costs_are_read_from_the_tools_measured_columns():
    tree = ast.parse(FLOW.read_text(encoding="utf-8"))
    score = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_score")
    keys = {n.value for n in ast.walk(score) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert {"pred_cost", "sah_cost_rebuilt", "degenerate"} <= keys


def _recorded(name):
    with open(IDEA51_OUTPUT / "05_score" / f"{name}_views.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return np.array([float(r["pred_cost"]) for r in rows]), np.array([float(r["sah_cost_rebuilt"]) for r in rows])


@pytest.mark.parametrize("split", ["cap_holdout", "interleaved"])
@pytest.mark.parametrize("seed", [1337, 7, 42])
def test_the_arithmetic_reproduces_idea_51s_recorded_ratios(split, seed):
    """Read-only, on measured rows another flow recorded. Skipped where they are absent."""
    verdict = IDEA51_OUTPUT / "verdict.json"
    if not verdict.is_file():
        pytest.skip("idea 51 has no full run here")
    recorded = json.loads(verdict.read_text(encoding="utf-8"))["key_metrics"][f"classifier_vs_sah_{split}_seed{seed}"]
    assert C.pooled_ratio(*_recorded(f"{split}_seed{seed}_classifier")) == pytest.approx(recorded, abs=6e-6)


# -- the decision ------------------------------------------------------------------------

def _view(cost, sah=10.0, degenerate=0):
    return {"cost": cost, "sah": sah, "degenerate": degenerate}


def _arms(seeds, classifier, *, interleaved=None, constant=10.5, directions=4, shells=2):
    """Views of two shells of `directions` directions; `classifier` maps a seed to a cost per direction."""
    arms = {}
    for split in F.SPLITS:
        views = range(directions * shells)
        arms[f"{split}_constant"] = {"views": {str(v): _view(constant) for v in views}}
        arms[f"{split}_oracle"] = {"views": {str(v): _view(9.0) for v in views}}
        for seed in seeds:
            costs = classifier(seed) if split == F.GATE_SPLIT or interleaved is None else interleaved
            arms[f"{split}_seed{seed}_classifier"] = {"views": {str(v): _view(costs[v % directions]) for v in views}}
    return arms


def _ctx(tmp_path, seeds, arms):
    path = tmp_path / "arms.json"
    path.write_text(json.dumps(arms), encoding="utf-8")
    return SimpleNamespace(idea=IDEA, mode="quick", stage_dir=tmp_path, root=tmp_path, metrics={},
                           p={"seeds": seeds, "epochs": 2, "views": 4, "bootstrap_resamples": 500},
                           out={"arms": str(path), "dataset": "d"}, decide_gate=pipeline.Context.decide_gate)


def _decide(tmp_path, seeds, arms):
    ctx = _ctx(tmp_path, seeds, arms)
    return F.summary().fn(ctx)["_decision"], ctx


SEEDS = [1, 2, 3]


def test_every_seed_below_sah_passes(tmp_path):
    decision, ctx = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [9.9, 9.9, 9.8, 9.9]))
    assert decision["verdict"] == "PASS" and decision["passed"] == 3 and decision["total"] == 3
    assert "confirmed by the owner" in decision["detail"]
    assert ctx.metrics[f"classifier_vs_sah_{F.GATE_SPLIT}_seed1"] == pytest.approx(0.9875)


def test_one_seed_at_or_above_sah_fails(tmp_path):
    decision, _ = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [10.1] * 4 if s == 2 else [9.9] * 4))
    assert decision["verdict"] == "FAIL" and decision["passed"] == 2


def test_a_ratio_below_one_with_a_ci_reaching_one_fails(tmp_path):
    """One direction loses badly: the point estimate is below 1, but a resample can land above it."""
    decision, ctx = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [8.0, 8.0, 8.0, 14.0]))
    assert ctx.metrics[f"classifier_vs_sah_{F.GATE_SPLIT}_seed1"] < 1.0
    assert ctx.metrics[f"classifier_vs_sah_ci_upper_{F.GATE_SPLIT}_seed1"] >= 1.0
    assert decision["verdict"] == "FAIL" and decision["passed"] == 0


def test_only_rejected_picks_score_exactly_sah_and_fail(tmp_path):
    """Every pick rejected is the SAH tree itself, so the nested baseline cannot pass a strict gate."""
    decision, _ = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [10.0] * 4))
    assert decision["verdict"] == "FAIL" and decision["passed"] == 0


def test_a_cost_that_is_not_finite_fails(tmp_path):
    decision, _ = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [float("inf"), 9.0, 9.0, 9.0]))
    assert decision["verdict"] == "FAIL"


def test_interleaved_is_reported_and_decides_nothing(tmp_path):
    bad = _arms(SEEDS, lambda s: [9.9] * 4, interleaved=[50.0] * 4)
    decision, ctx = _decide(tmp_path, SEEDS, bad)
    assert decision["verdict"] == "PASS"
    assert ctx.metrics["classifier_vs_sah_interleaved_seed1"] == pytest.approx(5.0)
    report = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "Reported, not gated: interleaved" in report


def test_the_gate_reads_the_cap():
    assert F.GATE_SPLIT == "cap_holdout" and F.REPORTED_SPLITS == ("interleaved",)


def test_a_missing_seed_cannot_pass():
    row = {"unit": "1", "ratio_vs_sah": 0.9, "ratio_vs_sah_ci_upper": 0.95, "ratio_vs_constant_ci_upper": 0.97}
    assert F.GATE_SPEC.evaluate([row]).verdict == "FAIL"


def test_a_fixed_plane_clearing_the_gate_is_said_out_loud(tmp_path):
    arms = _arms(SEEDS, lambda s: [9.9] * 4, constant=9.95)
    decision, _ = _decide(tmp_path, SEEDS, arms)
    assert decision["verdict"] == "PASS" and "A fixed plane clears the same test" in decision["detail"]
    assert "A fixed plane clears the same test" in (tmp_path / "gate_summary.md").read_text(encoding="utf-8")


def test_beating_sah_but_not_the_constant_fails(tmp_path):
    """The owner's criterion: a classifier no better than a fixed plane fails, even below SAH."""
    decision, ctx = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [9.9] * 4, constant=9.9))
    assert ctx.metrics[f"classifier_vs_sah_ci_upper_{F.GATE_SPLIT}_seed1"] < 1.0
    assert ctx.metrics[f"classifier_vs_constant_ci_upper_{F.GATE_SPLIT}_seed1"] >= 1.0
    assert decision["verdict"] == "FAIL" and decision["passed"] == 0


def test_a_constant_above_sah_is_stated_as_such(tmp_path):
    decision, _ = _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [9.9] * 4, constant=10.5))
    assert "does not clear the same test" in decision["detail"]


def test_the_report_has_shell_shares_and_its_limits(tmp_path):
    _decide(tmp_path, SEEDS, _arms(SEEDS, lambda s: [9.9] * 4))
    report = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "share of pooled SAH cost" in report and "What this does not show" in report and "classifier / constant" in report


# -- the declaration and the rules ---------------------------------------------------------

def test_gate_and_spec_agree():
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []
    assert F.GATE_SPEC.unit == "seed" and F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.min_units == 3
    assert F.GATE_SPEC.model_scored and F.GATE_SPEC.baseline_nested


def test_thresholds_are_the_baseline_itself():
    assert {(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria} == {
        ("ratio_vs_sah", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0), ("ratio_vs_constant_ci_upper", "<", 1.0)}
    assert F.CFG["ci_level"] == 0.95


def test_the_full_run_is_idea_51s_on_a_new_lattice():
    full = F.PIPE.params.resolve(False)
    assert full["views"] != F.CFG["idea51_views"] and full["views"] % 10 == 0  # % 10: a direction stays in one interleaved fold
    assert full["seeds"] == [1337, 7, 42] and full["rays"] == 64 and full["epochs"] == 60
    assert full["shells"] == "0.4,0.6,1,2,4,8" and full["bootstrap_resamples"] == 10000


def test_exactly_one_gate_decision_and_no_direct_one():
    calls = integrity._decision_calls(SCRIPTS)
    assert calls["direct"] == [] and len(calls["gate"]) == 1


def test_scripts_pass_the_rule9_scan():
    assert [(v.path.name, v.line, v.rule) for v in r9.check_files(SCRIPTS)] == []
    assert [(v.path.name, v.line, v.rule) for v in r9.decorative_check(SCRIPTS)] == []


def test_imported_tools_modules_add_no_rule9_hit():
    assert integrity.check_no_fake_data(IDEA).status in ("OK", "REVIEW")


def test_the_launcher_is_accepted():
    assert integrity.check_launcher(IDEA).status == "OK"
    assert (IDEA / "run_all.bat").read_bytes().count(b"\r\n") == (IDEA / "run_all.bat").read_bytes().count(b"\n")
