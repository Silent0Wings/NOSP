"""Idea 178: every stage function of the flow, in order, on a 320-triangle ellipsoid in a temporary folder.

This is not the quick run: nothing is written under playground/_output, the meshes are synthetic and tiny, and the
timings are thrown away. It proves that the stages hand each other the right files (build -> measure -> label with
pinned loads -> gate1 -> dump -> decision report). About 20 seconds. Skipped when the tools are not built.
"""
import json

import pytest

import conftest  # noqa: F401
from conftest import BIN
import flow_common as fc
import recheck_math as rm
import run_flow
from pipeline import Context, Incomplete
from test_tool_integration import icosphere_obj

pytestmark = pytest.mark.skipif(not ((BIN / run_flow.SWAP_EXE).is_file() and (BIN / run_flow.COST_EXE).is_file()),
                                reason="the tools are not built")


class StubContext:
    """What a stage function uses of pipeline.Context, pointed at a temporary folder."""
    decide_gate = staticmethod(Context.decide_gate)

    def __init__(self, root, params, mode):
        self.root, self.p, self.mode = root, params, mode
        self.out, self.metrics, self.fingerprint, self.stage_dir = {}, {}, "wiring-test", root


@pytest.fixture(scope="module")
def flow(tmp_path_factory):
    root = tmp_path_factory.mktemp("x178_flow")
    meshes = {}
    for name in ("ball_a", "ball_b"):
        obj = root / f"{name}.obj"
        icosphere_obj(obj)
        meshes[name] = {"name": name, "spec": str(obj), "obj": str(obj)}
    p = run_flow.PARAMS.resolve(True)
    p.update(control_mesh=meshes["ball_a"], main_mesh=meshes["ball_b"], fallback_mesh=None, frames=48, segments=8,
             rays=16, k=3, heldout=3, reps=2, paths=["great_circle", "skim"], sweep_segments=[16], sweep_alpha=[1.0],
             stall_s=60, heartbeat_s=600, run_timeout_s=600, first_build_max_s=120,
             limits={**p["limits"], "early_close_free_gain_below_pct": -1000.0})
    ctx = StubContext(root / "out", p, "quick")
    ended = None
    for index, stage in enumerate(run_flow.PIPE.stages, start=1):
        ctx.stage_dir = ctx.root / f"{index:02d}_{stage.name}"
        ctx.stage_dir.mkdir(parents=True, exist_ok=True)
        fc.CURRENT_STAGE = stage.name
        try:
            ctx.out.update(stage.fn(ctx) or {})
        except Incomplete as exc:
            ended = (stage.name, str(exc))
            break
    fc.CURRENT_STAGE = None
    return ctx, ended


def test_the_stages_run_to_the_decision_and_a_quick_run_never_decides(flow):
    ctx, ended = flow
    assert ended is not None and ended[0] == "decision" and "never a result" in ended[1]
    assert "_decision" not in ctx.out


def test_the_cells_and_the_sweeps_are_the_planned_ones(flow):
    ctx, _ = flow
    assert [c["id"] for c in ctx.out["path_cells"]] == ["ball_b_great_circle_n8_a0.75", "ball_b_skim_n8_a0.75"]
    assert ctx.out["control_cell"]["id"] == "ball_a_great_circle_n8_a0.75"
    assert ctx.out["fallback_used"] is False and ctx.out["mesh_in_use"]["name"] == "ball_b"
    plan = [tuple(c) for c in ctx.out["sweep_plan"]]
    assert ("great_circle", 16, 0.75) in plan and len(plan) == len(ctx.out["sweep_cells"]) >= 2
    assert all(p[1] == 16 or p[2] == 1.0 for p in plan)
    for cell in ctx.out["path_cells"] + ctx.out["sweep_cells"]:
        assert len(cell["tree_bytes"]) == 4 and cell["id"] in ctx.out["measured"]


def test_ray_work_is_measured_once_per_mesh_and_loads_for_every_bucket(flow):
    ctx, _ = flow
    assert set(ctx.out["rates"]) == {"ball_a", "ball_b"}
    for name, rate in ctx.out["rates"].items():
        assert rate["cost_units_per_ms"] > 0 and rate["gl_renderer"]
        assert ctx.metrics[f"cost_units_per_ms_{name}"] > 0
    with_rays = [k for k, m in ctx.out["measured"].items() if "ray_work" in m]
    assert sorted(with_rays) == ["ball_a_great_circle_n8_a0.75", "ball_b_great_circle_n8_a0.75"]
    for m in ctx.out["measured"].values():
        assert m["loads"].endswith("load_times_warm.csv")


def test_each_cell_was_labelled_free_and_priced_at_the_measured_rate(flow):
    ctx, _ = flow
    results = {**ctx.out["path_results"], **ctx.out["sweep_results"]}
    assert set(results) == {c["id"] for c in ctx.out["path_cells"] + ctx.out["sweep_cells"]}
    rate = ctx.out["rates"]["ball_b"]["cost_units_per_ms"]
    for cid, res in results.items():
        assert res["measured_dataset"], cid                      # the test's line is far below zero: always priced
        assert res["lambda_multiplier"] * res["lambda_unit_cost_per_ms"] == pytest.approx(rate)
        gate1 = json.loads(open(res["gate1"], encoding="utf-8").read())
        lambdas = sorted({c["lambda"] for c in gate1["cells"]})
        assert lambdas[0] == 0.0 and lambdas[1] == pytest.approx(rate, rel=1e-6)
        summary = json.loads(open(res["free_dataset"].rsplit("schedule_lambda", 1)[0] + "label_summary.json",
                                  encoding="utf-8").read())
        assert summary["load_timing"] == "pinned" and summary["built_runs"]["R2Test"] == 3
        assert summary["built_runs"]["R2Train"] == 0 and summary["built_runs"]["R2Val"] == 0


def test_the_decision_files_hold_one_row_per_cell(flow):
    ctx, _ = flow
    folder = ctx.root / "11_decision"
    doc = json.loads((folder / "decision.json").read_text(encoding="utf-8"))
    rows = doc["rows"]
    assert [r["unit"] for r in rows] == [c["id"] for c in ctx.out["path_cells"] + ctx.out["sweep_cells"]]
    assert doc["decision"]["decision"] in rm.DECISION_CODE and doc["mode"] == "quick"
    for r in rows:
        assert r["held_out_runs"] == 3 and r["rule_applies"] == 1 and r["measured_run"] is True
        assert r["measured_gain_vs_whole_pct"] <= r["free_gain_vs_whole_pct"] + 1e-9
        assert r["swap_ms_per_path"] >= 0.0 and r["warm_load_median_ms"] > 0.0
        assert r["ms_saved_minus_swap_ms"] == pytest.approx(r["ms_saved_per_path"] - r["swap_ms_per_path"])
    text = (folder / "decision.md").read_text(encoding="utf-8")
    assert "Quick run: wiring only" in text and text.count("| ball_b_") == len(rows)
    assert ctx.metrics["cells"] == len(rows) and ctx.metrics["decision_code"] in (0.0, 1.0, 2.0)


def test_a_finished_cell_is_reused_and_a_changed_fingerprint_is_not(flow):
    ctx, _ = flow
    cell = ctx.out["path_cells"][0]
    ctx.stage_dir = ctx.root / "07_oracle_paths"
    key = {"cell": cell["id"], "loads": fc.sha256_file(__import__("pathlib").Path(ctx.out["measured"][cell["id"]]["loads"])),
           "rate": ctx.out["rates"]["ball_b"]["cost_units_per_ms"], "heldout": ctx.p["heldout"]}
    folder = ctx.stage_dir / cell["id"]
    assert run_flow.reuse(ctx, folder, key) == ctx.out["path_results"][cell["id"]]
    ctx.fingerprint = "other-code"
    try:
        assert run_flow.reuse(ctx, folder, key) is None
    finally:
        ctx.fingerprint = "wiring-test"


def test_the_control_check_stops_a_run_that_does_not_match_the_record(flow):
    ctx, _ = flow
    ctx.stage_dir = ctx.root / "06_control"
    ctx.p["check_control"] = True       # the tiny ball is not the bunny: its gains cannot be idea 26's
    try:
        with pytest.raises(fc.StepFailed, match="does not reproduce idea 26's record"):
            run_flow.control_stage().fn(ctx)
    finally:
        ctx.p["check_control"] = False
