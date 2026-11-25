"""
Idea 177: the stage wiring, without running the flow. The tools are replaced by small stand-ins that write the
files the real ones write; datasets, costs and timings here are test fixtures and reach no flow and no report.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import knn_lookup as K  # noqa: E402
import near_view_split as N  # noqa: E402
import near_view_stages as V  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import run_flow as F  # noqa: E402
import watched_run as W  # noqa: E402

DIRECTIONS, SHELLS = 240, 6
RADII = (0.4, 0.6, 1.0, 2.0, 4.0, 8.0)


def lattice(count: int) -> np.ndarray:
    i = np.arange(count) + 0.5
    polar = np.arccos(1.0 - 2.0 * i / count)
    turn = np.pi * (1.0 + 5.0 ** 0.5) * i
    return np.stack([np.sin(polar) * np.cos(turn), np.cos(polar), np.sin(polar) * np.sin(turn)], axis=1)


def positions() -> np.ndarray:
    dirs = lattice(DIRECTIONS)
    return np.concatenate([dirs * r for r in RADII])


def fake_records(best_cost=None) -> np.ndarray:
    pos = positions().astype(np.float32)
    pose = np.dtype([("posX", "<f4"), ("posY", "<f4"), ("posZ", "<f4"), ("viewpointId", "<u4")])
    rec = np.zeros(len(pos), dtype=[("pose", pose), ("bestCost", "<f4")])
    rec["pose"]["posX"], rec["pose"]["posY"], rec["pose"]["posZ"] = pos[:, 0], pos[:, 1], pos[:, 2]
    rec["pose"]["viewpointId"] = np.arange(len(pos))
    rec["bestCost"] = 90.0 if best_cost is None else best_cost
    return rec


def make_ctx(tmp_path: Path, mode: str = "quick", **out) -> SimpleNamespace:
    stage = tmp_path / "stage"
    stage.mkdir(parents=True, exist_ok=True)
    p = F.PIPE.params.resolve(mode == "quick")
    return SimpleNamespace(idea=IDEA, mode=mode, p=p, out=dict(out), metrics={}, stage_dir=stage, root=tmp_path,
                           dataset_override=None)


def write_dump(path: Path, pos: np.ndarray) -> None:
    lines = [f"# poses={len(pos)}", "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
    lines += [f"{i},{p[0]:.9g},{p[1]:.9g},{p[2]:.9g},0,0,0,0,1,0,45,0,0,1" for i, p in enumerate(pos)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# -- split ---------------------------------------------------------------------------------------------------

def _split_ctx(tmp_path, monkeypatch, records, dump_positions=None, ci=1.2):
    dataset = tmp_path / "toy.nospds"
    dataset.write_bytes(b"test fixture")
    Path(str(dataset) + ".provenance.json").write_text(json.dumps({"ct": 1.0, "ci": ci, "orbit_view_count": DIRECTIONS}),
                                                       encoding="utf-8")
    ctx = make_ctx(tmp_path, dataset=str(dataset), mesh="mesh")
    calls = []

    def fake_tool(cmd, *, log, limits, **kw):
        cmd = [str(c) for c in cmd]
        calls.append((cmd, limits))
        write_dump(Path(cmd[cmd.index("--dump-poses") + 1]), positions() if dump_positions is None else dump_positions)
        return W.Result(0, "", 0.01)

    monkeypatch.setattr(V.S, "require_binary", lambda name, owner: Path(name))
    monkeypatch.setattr(V, "run_tool", fake_tool)
    monkeypatch.setattr(V, "load_records", lambda c: (None, records))
    return ctx, calls


def test_split_stage_writes_a_leak_free_split_and_uses_the_dump_limits(tmp_path, monkeypatch):
    ctx, calls = _split_ctx(tmp_path, monkeypatch, fake_records())
    out = V.stage_split(ctx)
    split = json.loads(Path(out["split"]).read_text(encoding="utf-8"))
    assert split["directions"] == DIRECTIONS and split["shells"] == SHELLS
    train, val = set(split["train_directions"]), set(split["val_directions"])
    scored = {d for ids in split["scored_directions"].values() for d in ids}
    assert train and val and scored and not train & val and not scored & train and not scored & val
    assert len(split["train_views"]) == len(train) * SHELLS
    assert np.load(out["unit_directions"]).shape == (DIRECTIONS, 3)
    assert calls[0][1] == tuple(float(x) for x in V.CFG["limits_s"]["quick"]["dump_poses"])
    assert ctx.metrics["train_directions"] == len(train)
    assert "Near views (the gate)" in (ctx.stage_dir / "split_report.md").read_text(encoding="utf-8")


def test_split_stage_refuses_a_dataset_of_other_poses(tmp_path, monkeypatch):
    other = positions()[::-1].copy()
    ctx, _ = _split_ctx(tmp_path, monkeypatch, fake_records(), dump_positions=other)
    with pytest.raises(V.fc.StepFailed, match="dumped poses"):
        V.stage_split(ctx)


def test_split_stage_refuses_other_cost_weights(tmp_path, monkeypatch):
    ctx, _ = _split_ctx(tmp_path, monkeypatch, fake_records(), ci=2.0)
    with pytest.raises(V.fc.StepFailed, match="Ci"):
        V.stage_split(ctx)


def test_split_stage_refuses_thin_gate_data(tmp_path, monkeypatch):
    ctx, _ = _split_ctx(tmp_path, monkeypatch, fake_records())
    monkeypatch.setitem(V.CFG["split"]["quick"], "min_near_directions", 10 ** 6)
    with pytest.raises(V.fc.StepFailed, match="thin data"):
        V.stage_split(ctx)
    assert "REFUSED" in (ctx.stage_dir / "split_report.md").read_text(encoding="utf-8")


# -- train: the refusals -------------------------------------------------------------------------------------

def test_train_stage_ends_in_error_when_the_cpu_switch_is_set(tmp_path, monkeypatch):
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    monkeypatch.setattr(V, "run_tool", lambda *a, **k: pytest.fail("the trainer must not start"))
    with pytest.raises(V.fc.StepFailed, match="training refused"):
        V.stage_train(make_ctx(tmp_path, dataset="d", split="s"))


def test_train_stage_ends_in_error_when_the_trainer_reports_no_cuda(tmp_path, monkeypatch):
    monkeypatch.delenv("NOSP_ALLOW_CPU_TRAIN", raising=False)
    monkeypatch.delenv("NOSP_TRAIN_DEVICE", raising=False)
    seen = {}

    def refused(cmd, *, log, limits, ok_codes=(0,), **kw):
        seen["cmd"], seen["limits"], seen["ok"] = [str(c) for c in cmd], limits, ok_codes
        return W.Result(V.T.EXIT_CPU_REFUSED, "[train] REFUSED: CUDA is not available\n", 0.1)

    monkeypatch.setattr(V, "run_tool", refused)
    with pytest.raises(V.fc.StepFailed, match="not CUDA"):
        V.stage_train(make_ctx(tmp_path, dataset="d", split="s"))
    assert "--max-epochs" in seen["cmd"] and seen["cmd"][seen["cmd"].index("--max-epochs") + 1] == "3"  # quick rule
    assert seen["limits"] == tuple(float(x) for x in V.CFG["limits_s"]["quick"]["train"])


def test_train_stage_refuses_a_summary_that_names_another_device(tmp_path, monkeypatch):
    monkeypatch.delenv("NOSP_ALLOW_CPU_TRAIN", raising=False)
    monkeypatch.delenv("NOSP_TRAIN_DEVICE", raising=False)
    ctx = make_ctx(tmp_path, dataset="d", split="s")

    def wrote_cpu(cmd, *, log, limits, **kw):
        runs = ctx.stage_dir / "runs"
        runs.mkdir(parents=True, exist_ok=True)
        (runs / "train_summary.json").write_text(json.dumps({"device": {"device": "cpu", "cpu_fallback": True},
                                                             "runs": [], "norm_stats": "x"}), encoding="utf-8")
        return W.Result(0, "", 0.1)

    monkeypatch.setattr(V, "run_tool", wrote_cpu)
    with pytest.raises(V.fc.StepFailed, match="not trained on CUDA"):
        V.stage_train(ctx)


# -- score ---------------------------------------------------------------------------------------------------

VIEWS = list(range(10)) + [DIRECTIONS + v for v in range(10)]


def _score_ctx(tmp_path, monkeypatch, cost_of, sah_of=lambda arm, view: 100.0, chunk=7):
    dataset = tmp_path / "toy.nospds"
    dataset.write_bytes(b"test fixture")
    sha = po.sha256_file(dataset)
    predictions = {}
    for arm in ("early_seed1337", "constant", "lookup", "oracle_check"):
        views = VIEWS[:6] if arm == "oracle_check" else VIEWS
        out = tmp_path / f"pred_{arm}.csv"
        po.write_predictions_csv(out, "root", [K.root_row(v, 1, 0.5) for v in views], onnx=Path("none"),
                                 model_sha256=f"baseline:{arm}", train_sha256=sha, eval_sha256=sha)
        predictions[arm] = str(out)
    ctx = make_ctx(tmp_path, dataset=str(dataset), mesh="mesh", predictions=predictions)
    calls = []

    def fake_eval(cmd, *, log, limits, ok_codes=(0,), **kw):
        cmd = [str(c) for c in cmd]
        part, prefix = Path(cmd[cmd.index("--predictions") + 1]), cmd[cmd.index("--out") + 1]
        arm = part.parent.name
        rows = [l for l in part.read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
        calls.append((arm, len(rows), limits))
        lines = ["view_id,family_id,sah_cost_dataset,sah_cost_rebuilt,opt_cost,pred_cost,eta,degenerate,order_mismatch_frac"]
        for r in rows:
            v = int(r.split(",")[0])
            lines.append(f"{v},0,100,{sah_of(arm, v)},90,{cost_of(arm, v)},0,0,0")
        Path(prefix + "_views.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return W.Result(0, "", 0.01)

    monkeypatch.setattr(V.S, "require_binary", lambda name, owner: Path(name))
    monkeypatch.setattr(V, "run_tool", fake_eval)
    monkeypatch.setattr(V, "load_records", lambda c: (None, fake_records()))
    monkeypatch.setitem(V.CFG["score"], "chunk_views", chunk)
    return ctx, calls


COSTS = {"early_seed1337": 92.0, "constant": 96.0, "lookup": 93.0, "oracle_check": 90.0}


def test_score_stage_scores_every_arm_in_chunks_with_a_limit_each(tmp_path, monkeypatch):
    ctx, calls = _score_ctx(tmp_path, monkeypatch, lambda arm, v: COSTS[arm])
    out = V.stage_score(ctx)
    arms = json.loads(Path(out["arms"]).read_text(encoding="utf-8"))
    assert set(arms) == set(COSTS) and set(arms["constant"]) == {str(v) for v in VIEWS}
    assert arms["early_seed1337"]["3"] == {"cost": 92.0, "sah": 100.0, "opt": 90.0, "degenerate": 0}
    assert [n for arm, n, _ in calls if arm == "constant"] == [7, 7, 6]  # 20 views in chunks of 7
    per_call = V.CFG["limits_s"]["quick"]["score_chunk"]
    assert all(0 < limits[0] <= per_call[0] and limits[1] <= limits[0] for _, _, limits in calls)
    assert out["score_rate"]["view_scores"] == 3 * 20 + 6
    assert ctx.metrics["oracle_trace_vs_label_max_rel_error"] == 0.0


def test_score_stage_refuses_arms_that_traced_different_rays(tmp_path, monkeypatch):
    ctx, _ = _score_ctx(tmp_path, monkeypatch, lambda arm, v: COSTS[arm],
                        sah_of=lambda arm, v: 101.0 if (arm == "lookup" and v == 4) else 100.0)
    with pytest.raises(V.fc.StepFailed, match="same rays"):
        V.stage_score(ctx)


def test_score_stage_refuses_when_the_best_cell_does_not_trace_to_its_label(tmp_path, monkeypatch):
    ctx, _ = _score_ctx(tmp_path, monkeypatch, lambda arm, v: 91.0 if arm == "oracle_check" else COSTS[arm])
    with pytest.raises(V.fc.StepFailed, match="best cell"):
        V.stage_score(ctx)


def test_score_stage_stops_at_its_stage_limit(tmp_path, monkeypatch):
    ctx, calls = _score_ctx(tmp_path, monkeypatch, lambda arm, v: COSTS[arm])
    monkeypatch.setitem(V.CFG["limits_s"]["quick"], "score_stage", 0)
    with pytest.raises(V.fc.StepFailed, match="stage limit"):
        V.stage_score(ctx)
    assert calls == []


# -- report --------------------------------------------------------------------------------------------------

def _report_ctx(tmp_path, model_cost):
    """A whole fixture run folder: split, scored views, arms, training and timing summaries."""
    sc = V.CFG["split"]["quick"]
    dirs = lattice(DIRECTIONS)
    split = N.split_near_view(dirs, train_target=sc["train_target"], hole_count=sc["hole_count"],
                              hole_radius_deg=sc["hole_radius_deg"], hole_min_separation_deg=sc["hole_min_separation_deg"],
                              band_edges_deg=sc["band_edges_deg"], val_fraction=sc["val_fraction"],
                              val_max_deg=sc["val_max_deg"], seed=sc["seed"])
    scored = N.split_scored_directions(split, sc["max_scored_per_band"], 178)
    data = N.to_json(split, scored, directions=DIRECTIONS, shells=SHELLS)
    files = tmp_path / "files"
    files.mkdir()
    (files / "split.json").write_text(json.dumps(data), encoding="utf-8")
    np.save(files / "directions.npy", dirs)
    ctx = make_ctx(tmp_path, dataset="toy.nospds", split=str(files / "split.json"),
                   unit_directions=str(files / "directions.npy"), collect_seconds=2.0,
                   score_rate={"seconds_per_view": 0.001})
    per_band = V.scored_views(data)
    names = data["band_names"]
    near = [v for b in names[:2] for v in per_band[b].tolist()]
    every = sorted(v for b in names for v in per_band[b].tolist())
    (files / "scored_views.json").write_text(json.dumps({"bands": {b: v.tolist() for b, v in per_band.items()},
                                                         "near": sorted(near), "all": every}), encoding="utf-8")
    seeds = ctx.p["seeds"]
    band_of_view = {int(v): b for b in names for v in per_band[b].tolist()}

    def rows(cost_fn, views):
        return {str(v): {"cost": float(cost_fn(v)), "sah": 100.0, "opt": 90.0, "degenerate": 0} for v in views}

    arms = {"constant": rows(lambda v: 96.0, every), "lookup": rows(lambda v: 94.0, every)}
    for s in seeds:
        arms[f"early_seed{s}"] = rows(lambda v: model_cost(s, band_of_view[v]), every)
        arms[f"fixed_seed{s}"] = rows(lambda v: 91.5, near)
    (files / "arms.json").write_text(json.dumps(arms), encoding="utf-8")
    run = lambda s: {"seed": s, "stop": {"best_epoch": 3, "stop_epoch": 3}, "epochs_run": 3, "seconds": 1.5,
                     "parameters": 141321, "train_views": len(data["train_views"])}
    (files / "train_summary.json").write_text(json.dumps({
        "device": {"device": "cuda", "device_name": "test GPU", "torch_build": "torch test"},
        "rule": {"min_epochs": 2, "window": 2, "patience": 2, "max_epochs": 3}, "runs": [run(s) for s in seeds]}),
        encoding="utf-8")
    (files / "inference.json").write_text(json.dumps({"calls": 500, "median_ms": 0.03, "p99_ms_worst_seed": 0.06}),
                                          encoding="utf-8")
    (files / "headroom.json").write_text(json.dumps({"near": {"views": 10, "oracle_gain_vs_fixed_plane_pct": 6.25,
                                                             "oracle_gain_vs_sah_pct": 10.0}}), encoding="utf-8")
    ctx.out.update(arms=str(files / "arms.json"), scored_views=str(files / "scored_views.json"),
                   train_summary=str(files / "train_summary.json"), inference=str(files / "inference.json"),
                   headroom=str(files / "headroom.json"))
    return ctx, names


def test_report_gives_gate_rows_that_pass_when_every_seed_is_good_near(tmp_path):
    ctx, names = _report_ctx(tmp_path, lambda seed, band: 91.0 if band in ("0-14", "14-22") else 99.5)
    assert names[:2] == ["0-14", "14-22"]
    report = V.build_report(ctx)
    rows = report["rows"]
    assert [r["unit"] for r in rows] == [f"seed {s}" for s in ctx.p["seeds"]]
    assert all(r["eta"] == pytest.approx(0.9) and r["ratio_vs_sah_ci_upper"] == pytest.approx(0.91) for r in rows)
    assert all(r["ratio_vs_constant_ci_upper"] == pytest.approx(91 / 96) for r in rows)
    result = F.GATE_SPEC.evaluate(rows, expected=len(rows))
    assert result.verdict == "PASS"
    assert report["works"]["limit_deg"] == 22.0  # the far bands (99.5: eta 0.05) do not work
    text = "\n".join(report["lines"])
    assert "VERDICT_LINE" in text and "works up to 22 degrees" in text and "Full-run estimate" in text
    assert "## Reported, not gated: every band" in text and "fixed epochs with no selection" in text
    assert "test GPU" in text and "median 0.0300 ms" in text
    assert ctx.metrics[f"near_eta_seed{ctx.p['seeds'][0]}"] == 0.9


def test_report_fails_the_gate_when_one_seed_is_bad_near(tmp_path):
    bad = F.SEEDS_FULL[1]
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: 97.0 if seed == bad else 91.0)
    report = V.build_report(ctx)
    result = F.GATE_SPEC.evaluate(report["rows"], expected=len(report["rows"]))
    assert result.verdict == "FAIL" and result.failing_units == (f"seed {bad}",)
    assert report["works"]["limit_deg"] is None


def test_reported_arms_file_is_valid_for_the_run_queue(tmp_path):
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: 91.0)
    report = V.build_report(ctx)
    path = V.write_reported_arms(ctx, report, "08_summary/gate_summary.md")
    spec = importlib.util.spec_from_file_location("reported_arms", REPO / "tools" / "runq" / "reported_arms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    obj = json.loads(path.read_text(encoding="utf-8"))
    assert module.validate(obj) == []
    by_name = {a["name"]: a for a in obj["arms"]}
    seed = f"seed {ctx.p['seeds'][0]}"
    assert by_name["best fixed plane"]["ratio_vs_gated"][seed] == pytest.approx(96 / 91)
    assert by_name["nearest-trained-view lookup"]["ratio_vs_gated"][seed] == pytest.approx(94 / 91)
    assert by_name["oracle (measured best cell per view)"]["real_method"] is False


def _decide(result, report=None, note=""):
    return {"_decision": {"verdict": result.verdict, "passed": result.passed, "total": result.total, "report": report}}


def test_the_full_summary_stage_writes_the_verdict_line_and_decides_through_the_gate_spec(tmp_path, monkeypatch):
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: 91.0)
    ctx.mode = "full"  # the fixture's split is the small one, so the full mode reads the same split settings
    monkeypatch.setattr(V, "split_cfg", lambda _ctx: V.CFG["split"]["quick"])
    ctx.decide_gate = _decide
    summary = next(s for s in F.PIPE.stages if s.name == "summary")
    out = summary.fn(ctx)
    assert out["_decision"]["verdict"] == "PASS" and out["_decision"]["passed"] == 2
    text = (ctx.stage_dir / "gate_summary.md").read_text(encoding="utf-8")
    assert "VERDICT_LINE" not in text and "**Verdict: PASS - 2/2 seeds pass**" in text
    assert "confirmed by the owner on 2026-11-24" in text and "wiring only" not in text
    assert "Full-run estimate" not in text
    assert (tmp_path / "reported_arms.json").is_file()


@pytest.mark.parametrize("model_cost, would_pass", [(91.0, 2), (99.5, 0)])
def test_a_quick_run_never_decides_it_prints_the_gate_table_and_ends_incomplete(tmp_path, model_cost, would_pass):
    """Good rows or bad rows: a quick run is wiring only. No PASS, no FAIL, no decision, no reported_arms.json."""
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: model_cost)
    decided = []
    ctx.decide_gate = lambda *a, **k: decided.append(a) or _decide(*a, **k)
    summary = next(s for s in F.PIPE.stages if s.name == "summary")
    with pytest.raises(V.Incomplete, match="wiring only, never a result"):
        summary.fn(ctx)
    assert decided == [] and not (tmp_path / "reported_arms.json").exists()
    text = (ctx.stage_dir / "gate_summary.md").read_text(encoding="utf-8")
    assert "**Verdict: none - quick run: wiring only, never a result" in text
    assert "Verdict: PASS" not in text and "Verdict: FAIL" not in text
    assert f"{would_pass}/2 seeds would pass" in text
    assert "## Gated: the near views" in text and "| seed | eta (>= 0.85)" in text  # the gate table is still there
    assert "Full-run estimate" in text


def test_incomplete_is_the_pipelines_exit_3_path_and_a_full_verdict_line_has_no_wiring_note():
    import pipeline  # type: ignore

    assert V.Incomplete is pipeline.Incomplete
    result = F.GATE_SPEC.evaluate([{"unit": "seed 1", "eta": 0.9, "ratio_vs_constant_ci_upper": 0.9,
                                    "ratio_vs_sah_ci_upper": 0.9}], expected=1)
    assert "wiring" not in F.verdict_line("full", result) and "**Verdict: PASS - 1/1 seeds pass**" in F.verdict_line("full", result)
    quick = F.verdict_line("quick", result)
    assert "Verdict: none" in quick and "PASS" not in quick and "1/1 seeds would pass" in quick
    text = (REPO / "playground" / "_shared" / "pipeline.py").read_text(encoding="utf-8")
    assert "except Incomplete as exc:" in text and '"INCOMPLETE"' in text


# -- the full-run estimate -------------------------------------------------------------------------------------

def _quick_run(seconds, epoch_seconds=None, views=270):
    run = {"seed": 1, "epochs_run": 3, "seconds": seconds, "train_views": views}
    if epoch_seconds is not None:
        run.update(epoch_seconds=epoch_seconds, steps_per_epoch=5, batch_size=64)
    return run


def test_the_training_estimate_uses_the_warm_step_time_and_not_the_start_up():
    """The quick run of 2026-11-25: 0.73 s for the first seed's 3 epochs of 5 steps, most of it start-up. The old
    formula (seconds per view and epoch of the first seed x 200 x 4920 x 8) gave 118 min."""
    runs = [_quick_run(0.73, [0.67, 0.03, 0.03]), _quick_run(0.34, [0.28, 0.03, 0.03])]
    got = V.train_estimate(runs, batch_size=64, full_train_views=4920, epochs=200, seeds=8)
    assert got["basis"] == "steady" and got["steps"] == 77 * 200 * 8
    assert got["step_ms"] == pytest.approx(6.0)
    assert got["startup_s"] == pytest.approx(0.73 - 15 * 0.006)
    assert got["seconds"] == pytest.approx(77 * 200 * 8 * 0.006 + 0.64)
    assert got["seconds"] / 60.0 < 15  # the plan's figure; the old formula's was 118
    old = 0.73 / (3 * 270) * 200 * 4920 * 8
    assert old / 60.0 == pytest.approx(118.2, abs=0.1)


def test_the_training_estimate_scales_with_steps_epochs_and_seeds():
    runs = [_quick_run(0.2, [0.1, 0.05, 0.05])]
    base = V.train_estimate(runs, batch_size=64, full_train_views=6400, epochs=100, seeds=1)
    assert base["steps"] == 100 * 100 and base["step_ms"] == pytest.approx(10.0)
    more = V.train_estimate(runs, batch_size=64, full_train_views=6400, epochs=200, seeds=4)
    assert more["steps"] == 8 * base["steps"]
    assert more["seconds"] - more["startup_s"] == pytest.approx(8 * (base["seconds"] - base["startup_s"]))
    assert V.train_estimate(runs, batch_size=64, full_train_views=6401, epochs=1, seeds=1)["steps"] == 101  # a last short batch


def test_a_record_without_epoch_times_gives_an_upper_figure_from_the_fastest_seed():
    runs = [_quick_run(0.73), _quick_run(0.34)]
    got = V.train_estimate(runs, batch_size=64, full_train_views=4920, epochs=200, seeds=8)
    assert got["basis"] == "whole_run_upper" and got["startup_s"] == 0.0
    assert got["step_ms"] == pytest.approx(0.34 / 15 * 1000)
    assert got["seconds"] / 60.0 == pytest.approx(46.5, abs=0.1)


def test_the_estimate_in_the_report_names_its_basis_and_flags_training_over_its_limit(tmp_path):
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: 91.0)
    got = V.full_run_estimate(ctx)
    assert got["train_basis"] == "whole_run_upper" and got["train_steps"] == 77 * 200 * 8
    assert got["total_min"] == pytest.approx(got["collect_min"] + got["train_min"] + got["score_min"])
    assert got["train_over_its_limit"] == (got["train_min"] * 60 > V.CFG["limits_s"]["full"]["train"][0])
    text = "\n".join(V.build_report(ctx)["lines"])
    assert "an upper figure" in text and "ms a step" in text
    ctx.mode = "full"
    assert V.full_run_estimate(ctx) is None


def test_the_summary_stage_refuses_a_mesh_the_gate_is_not_declared_on(tmp_path):
    ctx, _ = _report_ctx(tmp_path, lambda seed, band: 91.0)
    ctx.p = {**ctx.p, "mesh": "bunny"}
    summary = next(s for s in F.PIPE.stages if s.name == "summary")
    with pytest.raises(V.fc.StepFailed, match="declared on"):
        summary.fn(ctx)
