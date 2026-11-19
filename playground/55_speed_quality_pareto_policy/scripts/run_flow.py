"""
Idea 55 - speed quality pareto policy, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_speed_quality_pareto_policy.md

Keeps a (build time, trace time) Pareto front per view and picks from it by a runtime build budget. A
Pareto set cannot be a verdict (rules 2-4): it is the method and the report, and the gate is one
decision over a sweep of budgets.

  01_poses       nosp_datagen --dump-poses, idea 14's orbit: 1000 directions x 6 shells
  02_select      nosp_structsel: every pose through every entrant -> .nospstruct sidecar
  03_prepare     the entrants, the weights and the folds
  04_train       a pose -> per-entrant trace cost model per seed x split, on the training views
  05_predict     the deployed graphs' predicted costs on the held-out views
  06_cost_report the trace-only cost of those predictions, against SAH and the global best; decides nothing
  07_timing      spp_build_timer, refused unless the hardware preflight passes
  08_precheck    does the front have one point on more than 95 % of views?
  09_score       every budget x residency x seed x split on the held-out views
  10_summary     gate_summary.md + PASS/FAIL (GateSpec)

    frame time = trace_ms + build_ms / residency_frames        fits when build_ms / residency_frames <= budget_ms

What the plan assumes, checked against the repository:
  - nosp_structsel records neither build time nor memory. Build time comes from spp_build_timer. Memory
    is not measured, and it is no part of a frame time.
  - The entrants the policy chooses among are view-independent: each is built once from the whole mesh
    (StructureSelector::BuildViewIndependent), so build_ms is one number per entrant and a front differs
    between views only through the trace axis. nosp-oracle, the only per-view build, is a reference that
    can never be a winner or be cached. It is not an entrant here.
  - The pre-check's "at every residency" adds nothing: dividing one axis by the residency keeps every
    dominance relation, so the front is the same at every residency. The flow still checks each, as written.
  - bruteforce is an entrant of the sidecar, so it is an entrant here (plan Stage 3 Item 2). It has the
    cheapest build and the worst trace, so it is likely to be on every front, and the pre-check can hardly
    trip. The share without it is reported beside the gated one, and decides nothing.
  - The plan's pick() has no free parameter, so "tune the pick on training views" has nothing to tune. What
    is fit on the training views is the model behind the front's trace axis; no held-out view is read.
  - The plan's single time per test is the median over the entrants of each one's wall time per composite
    unit. A pooled sum would be bruteforce's alone, whose composite is about 100 times anyone else's. Each
    entrant's own factor is reported, and the sweep is scored again with those; that decides nothing.

Readings of a gate the plan leaves open, each stated here and in the report:
  - The gate's only unit is the budget. A budget's row is its worst ratio over residency x split x seed, each
    ratio pooled over that cell's held-out views.
  - The best single structure that fits is chosen on the held-out views themselves: the hardest baseline.
  - A cell where fewer than two structures fit has nothing to choose, so it is reported and not scored. A
    budget with no scored cell fails. Whether such a cell should fail its budget is the owner's to confirm.
  - An orbit view is not a path: a pick's cost on a view stands for the frames it stays resident.

Every cost is measured (rule 9): a prediction only chooses, and what it chose is charged the sidecar's
composite and the timer's build. Every arm reads the same sidecar: one tool, the same views and rays, Ct 1.0,
Ci 1.2. The timer must reproduce the sidecar's composites on the views it timed, or the flow ends ERROR.

The timing needs a quiet machine. The timing stage runs the hardware preflight itself; if it fails, or load
appears during the timing, the flow ends INCOMPLETE and keeps no number. That stage resumes on its own: the
next run re-does only the timing and what follows it.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
  set NOSP_MEASURED_ENFORCE=1 and run_measured.bat 55_speed_quality_pareto_policy --from timing    the recorded timing
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_idea_46 = _playground / "46_per_view_selection_regret_loss" / "scripts"
if str(_idea_46) not in sys.path:
    sys.path.append(str(_idea_46))

import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import pareto_policy as P  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import quiet_timing as Q  # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import trace_model as TM  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from nosp_struct_schema import ENTRANT_NAMES, STATUS_OK, read_nospstruct  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "budgets.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
SPLITS = tuple(CFG["splits"])
MULTIPLIERS = tuple(CFG["budget_multipliers"])
RESIDENCIES = tuple(CFG["residency_frames"])
SAH = CFG["sah_entrant"]
BRUTE = CFG["brute_force_entrant"]

GATE = "for every budget: pooled policy time / pooled time of the best single structure within that budget on the held-out views <= 0.985"

GATE_SPEC = GateSpec(
    quantifier="every", unit="budget",
    criteria=(Criterion("ratio_vs_best_single", "<=", CFG["gate_max_ratio_vs_best_single"]),),
    quantifier_phrase="for every budget:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # every structure that fits is one the policy can pick on every view
    baseline="the single structure that fits each budget with the lowest measured time on the same held-out views",
    notes="a budget's row is its worst ratio over residency x split x seed, each pooled over that cell's held-out views; a cell where "
          "fewer than two structures fit is not scored; thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
READING_NOTE = ("gate reading (implementer's, the plan leaves it open): a budget's row is its worst scored residency x split x seed cell, "
                "and a cell where fewer than two structures fit is reported, not scored")
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 5: the repository's frozen cost weights
WEIGHT_TOL = 1e-6                    # the sidecar stores them as f32
THREADS = max(1, os.cpu_count() or 1)  # the sidecar is thread-invariant, so this only changes wall time
BUCKET, DEPTH, BINS = 8, 12, 16      # idea 14's nosp_structsel flags
TIMER = "spp_build_timer.exe"
MIN_RAYS = 16                        # below this GenerateRayGrid traces 16 x 16 and nosp_structsel's header goes on saying otherwise


# -- helpers --------------------------------------------------------------------------

def unit_key(seed: object, split: str) -> str:
    return f"{split}/{seed}"


def trace_entrants(sidecar: Path) -> Tuple[str, ...]:
    """The sidecar's Ok entrants except its per-view reference, in entrant-id order."""
    ds = read_nospstruct(sidecar)
    ok = ds["views"]["costs"]["status"] == STATUS_OK
    names = tuple(n for e, n in enumerate(ENTRANT_NAMES) if n != CFG["reference_entrant"] and ok[:, e].all())
    if SAH not in names:
        raise ValueError(f"{sidecar}: {SAH} has no measured cost on every view; the report compares against it")
    return names


def _load(ctx: Context):
    try:
        poses = C.read_poses(Path(ctx.out["poses"]))
        table = C.read_cost_table(Path(ctx.out["sidecar"]), trace_entrants(Path(ctx.out["sidecar"])))
        C.pair_checked(poses, table)
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc
    return poses, table


def _split(poses: C.Poses, name: str):
    try:
        return C.split_views(poses, name, **CFG["splits"][name])
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(value, digits)


def _write_predictions(path: Path, table: C.CostTable, rows: np.ndarray, predicted: np.ndarray, *, onnx: Path,
                       model_sha: str, sidecar_sha: str) -> po.PredictionProvenance:
    """The model's predicted composite per view and entrant, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_trace_costs v1", "# mode=structure_trace_cost", f"# train_dataset_sha256={sidecar_sha}",
             f"# eval_dataset_sha256={sidecar_sha}", f"# model_sha256={model_sha}", "viewId," + ",".join(table.entrants)]
    for view, row in zip(rows, predicted):
        lines.append(f"{int(view)}," + ",".join(f"{float(v):.17g}" for v in row))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_trace_cost", rows=len(rows),
                                   model_sha256=model_sha, train_dataset_sha256=sidecar_sha, eval_dataset_sha256=sidecar_sha)


def read_predictions(path: Path, entrants: Sequence[str], rows: np.ndarray) -> np.ndarray:
    """The CSV back, refused unless it holds exactly these views and entrants."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
    if lines[0].split(",")[1:] != list(entrants):
        raise fc.StepFailed(f"{path} does not hold the sidecar's entrants")
    values = np.array([[float(x) for x in ln.split(",")] for ln in lines[1:]], np.float64)
    if not np.array_equal(values[:, 0].astype(np.int64), rows):
        raise fc.StepFailed(f"{path} does not hold exactly its held-out views")
    return values[:, 1:]


def _timer_command(ctx: Context, out: Path, views: int, build_repeats: int, trace_repeats: int) -> List[Any]:
    exe = S.require_binary(TIMER, "speed-quality-pareto-policy-build")
    return [exe, "--poses", ctx.out["poses"], "--out", out, "--rays", str(ctx.p["rays"]), "--views", str(views),
            "--build-repeats", str(build_repeats), "--trace-repeats", str(trace_repeats), "--bucket", str(BUCKET),
            "--depth", str(DEPTH), "--bins", str(BINS), "--ct", str(EXPECTED_CT), "--ci", str(EXPECTED_CI)]


def _read_timer(ctx: Context, path: Path, table: C.CostTable) -> P.TimedEntrants:
    try:
        return P.read_timer(path, table.entrants, table.costs, rays_per_view=int(ctx.p["rays"]) ** 2,
                            max_rel_error=float(CFG["composite_parity_max_rel_error"]))
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


# -- stages -----------------------------------------------------------------------------

def poses_stage() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
        p = ctx.p
        out = ctx.stage_dir / "poses.csv"
        fc.run([exe, "--dump-poses", out, "--views", str(p["views"]), "--radius-scales", p["shells"],
                "--seed", str(p["datagen_seed"])], log=ctx.stage_dir / "dump_poses.log")
        if not out.is_file():
            raise fc.StepFailed(f"nosp_datagen wrote no pose list at {out}")
        count = len(C.read_poses(out).view_ids)
        want = int(p["views"]) * len(p["shells"].split(","))
        if count != want:
            raise fc.StepFailed(f"pose list has {count} poses, expected {want}")
        ctx.metrics["poses"] = count
        return {"poses": str(out)}
    return Stage("poses", fn, "nosp_datagen --dump-poses, idea 14's orbit (1000 x 6 shells full)")


def select_stage() -> Stage:
    """The sidecar is generated here, not read from idea 14: another idea's outputs can go stale."""
    def fn(ctx: Context):
        if int(ctx.p["rays"]) < MIN_RAYS:
            raise fc.StepFailed(f"--rays {ctx.p['rays']} would trace {MIN_RAYS} x {MIN_RAYS} and record something else")
        exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
        out = ctx.stage_dir
        fc.run([exe, "--poses", ctx.out["poses"], "--out", out, "--rays", str(ctx.p["rays"]), "--threads", str(THREADS),
                "--bucket", str(BUCKET), "--depth", str(DEPTH), "--bins", str(BINS), "--ct", str(EXPECTED_CT),
                "--ci", str(EXPECTED_CI)], log=out / "structsel.log")
        side = out / "structures.nospstruct"
        if not side.is_file():
            raise fc.StepFailed(f"nosp_structsel wrote no sidecar at {side}")
        return {"sidecar": str(side)}
    return Stage("select", fn, "nosp_structsel: every entrant per pose -> .nospstruct sidecar")


def prepare_stage() -> Stage:
    def fn(ctx: Context):
        poses, table = _load(ctx)
        if abs(table.traversal_cost - EXPECTED_CT) > WEIGHT_TOL or abs(table.intersection_cost - EXPECTED_CI) > WEIGHT_TOL:
            raise fc.StepFailed(f"sidecar measured with Ct {table.traversal_cost}, Ci {table.intersection_cost}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        if not np.isfinite(table.costs).all():
            raise fc.StepFailed("an entrant has no measured cost on some view")
        for split in SPLITS:
            train_rows, heldout = _split(poses, split)
            ctx.metrics[f"train_views_{split}"] = float(len(train_rows))
            ctx.metrics[f"heldout_views_{split}"] = float(len(heldout))
        ctx.metrics["entrants"] = float(len(table.entrants))
        print(f"entrants: {list(table.entrants)}", flush=True)
        return {"entrants": list(table.entrants)}
    return Stage("prepare", fn, "the sidecar's entrants, its weights and the folds")


def train_stage() -> Stage:
    """Plan Stage 2 Item 3: what is fit on the training views. No held-out view is read."""
    def fn(ctx: Context):
        if C.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        poses, table = _load(ctx)
        encoded = C.encode_poses(poses)
        models: Dict[str, str] = {}
        for split in SPLITS:
            train_rows, _ = _split(poses, split)
            for seed in ctx.p["seeds"]:
                info = TM.train_model(encoded, table.costs, train_rows, seed=int(seed), epochs=int(ctx.p["epochs"]), cfg=CFG,
                                      out_dir=ctx.stage_dir / split / f"seed{seed}", sidecar=Path(ctx.out["sidecar"]))
                print(f"{split} seed {seed}: loss {info['first_train_loss']:.4f} -> {info['final_train_loss']:.4f} "
                      f"on {info['train_views']} views", flush=True)
                models[unit_key(seed, split)] = info["onnx"]
        return {"models": models}
    return Stage("train", fn, "the trace cost model per seed x split, on the training views")


def predict_stage() -> Stage:
    """The deployed graphs on the held-out views, refused unless a graph is tied to this sidecar."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        poses, table = _load(ctx)
        encoded = C.encode_poses(poses)
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        files: Dict[str, str] = {}
        provenance = []
        for split in SPLITS:
            _, heldout = _split(poses, split)
            for seed in ctx.p["seeds"]:
                key = unit_key(seed, split)
                onnx = Path(ctx.out["models"][key])
                if po.train_dataset_sha(onnx) != sidecar_sha:
                    raise fc.StepFailed(f"{onnx} was not trained on {ctx.out['sidecar']}")
                graph = C.OnnxSelector(onnx)
                predicted = np.exp(np.asarray(graph(encoded[heldout]), np.float64))
                if predicted.shape != (len(heldout), len(table.entrants)) or not np.isfinite(predicted).all():
                    raise fc.StepFailed(f"{onnx} returned predictions of shape {predicted.shape}, or non-finite ones")
                path = ctx.stage_dir / f"{split}_seed{seed}.csv"
                provenance.append(_write_predictions(path, table, heldout, predicted, onnx=onnx, model_sha=graph.sha256,
                                                     sidecar_sha=sidecar_sha).__dict__)
                files[key] = str(path)
        return {"predictions": files, "prediction_provenance": provenance}
    return Stage("predict", fn, "the deployed graphs' predicted costs on the held-out views")


def trace_rows(table: C.CostTable, heldout: np.ndarray, predicted: np.ndarray) -> Dict[str, float]:
    """Trace-only, no build: the cheapest predicted entrant per view, charged what the sidecar measured."""
    costs = table.costs[heldout]
    chosen = costs[np.arange(len(heldout)), np.argmin(predicted, axis=1)]
    sah = costs[:, table.entrants.index(SAH)]
    return {"vs_global_best": float(chosen.mean() / table.global_best_costs[heldout].mean()), "vs_sah": float(chosen.mean() / sah.mean()),
            "oracle_vs_global_best": float(costs.min(axis=1).mean() / table.global_best_costs[heldout].mean()),
            "oracle_vs_sah": float(costs.min(axis=1).mean() / sah.mean())}


def cost_report_stage() -> Stage:
    """Everything measured so far, written before the timing stage can stop the flow, so an INCOMPLETE
    run still shows its counters. It has no time in it and decides nothing."""
    def fn(ctx: Context):
        poses, table = _load(ctx)
        lines = [f"# {ctx.idea.name} - trace-only cost ({ctx.mode} run)", "",
                 "The model's cheapest predicted entrant per view, charged the sidecar's composite. No build, no budget, no time. Decides nothing.", "",
                 f"global best: `{table.global_best}`  ", f"view-dependence index: {table.view_dependence_index:.4f}", "",
                 "| split | seed | model / global best | model / SAH | oracle / global best | oracle / SAH |", "|---|---:|---:|---:|---:|---:|"]
        for split in SPLITS:
            _, heldout = _split(poses, split)
            for seed in ctx.p["seeds"]:
                got = trace_rows(table, heldout, read_predictions(Path(ctx.out["predictions"][unit_key(seed, split)]), table.entrants, heldout))
                lines.append(f"| {split} | {seed} | {got['vs_global_best']:.5f} | {got['vs_sah']:.5f} | {got['oracle_vs_global_best']:.5f} | {got['oracle_vs_sah']:.5f} |")
                ctx.metrics[f"trace_only_vs_sah_{split}_seed{seed}"] = round(got["vs_sah"], 5)
        ctx.metrics["view_dependence_index"] = round(table.view_dependence_index, 4)
        report = ctx.stage_dir / "cost_report.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"cost_report": str(report)}
    return Stage("cost_report", fn, "the predictions' trace-only cost, against SAH and the global best; decides nothing")


def timing_stage() -> Stage:
    """Plan Stage 2 Items 1 and 2. On a machine the preflight refuses, or where load appears during it, this
    stage ends the flow INCOMPLETE with no number kept. A quick run on such a machine still drives the tool
    once, so the wiring is proved; that output is checked and deleted."""
    def fn(ctx: Context):
        check = Q.hardware_check()
        (ctx.stage_dir / "preflight.json").write_text(json.dumps({"valid": check.valid, "reason": check.reason, **check.record}, indent=2, default=str),
                                                      encoding="utf-8")
        _, table = _load(ctx)
        if not check.valid:
            ctx.metrics["timing_valid"] = 0.0
            if ctx.mode == "quick":
                _wiring_only(ctx, table)
            raise Incomplete(f"{Q.INVALID}: the hardware preflight refused it ({check.reason}). Build times and the time per composite unit "
                             f"decide the gate, so no verdict exists yet. Re-run on a quiet machine: only the timing and what follows it run again. {PROVISIONAL}")
        raw = ctx.stage_dir / "timer.json"
        fc.run(_timer_command(ctx, raw, int(ctx.p["timing_views"]), int(ctx.p["build_repeats"]), int(ctx.p["trace_repeats"])),
               log=ctx.stage_dir / "timer.log")
        after = Q.load_after(check)
        if not after.valid:
            ctx.metrics["timing_valid"] = 0.0
            raw.unlink(missing_ok=True)
            raise Incomplete(f"{Q.INVALID}: load appeared during the timing ({after.reason}). Re-run on a quiet machine: only the timing "
                             f"and what follows it run again. {PROVISIONAL}")
        timed = _read_timer(ctx, raw, table)
        ctx.metrics["timing_valid"] = 1.0
        ctx.metrics["ms_per_composite_unit_gate"] = round(timed.ms_per_unit_gate, 9)
        for e, name in enumerate(table.entrants):
            ctx.metrics[f"build_ms_{name}"] = round(float(timed.build_ms[e]), 4)
            ctx.metrics[f"ms_per_composite_unit_{name}"] = round(float(timed.ms_per_unit[e]), 9)
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps({"preflight": check.record, "load_after": after.record, "timer": str(raw)}, indent=2, default=str), encoding="utf-8")
        return {"timer": str(raw), "timing": str(path)}
    return Stage("timing", fn, "build times and the time per composite unit, refused unless the hardware preflight passes")


def _wiring_only(ctx: Context, table: C.CostTable) -> None:
    """The refused quick run's check that the tool works and agrees with the sidecar. Its output is dropped."""
    raw = ctx.stage_dir / "wiring_not_kept.json"
    try:
        fc.run(_timer_command(ctx, raw, 1, 1, 1), log=ctx.stage_dir / "wiring_not_kept.log")
        _read_timer(ctx, raw, table)
    finally:
        raw.unlink(missing_ok=True)
    print("timer wiring works; its numbers were taken under load and are not kept", flush=True)


def precheck_stage() -> Stage:
    """Rule 4, the plan's pre-check. A quick run reports the shares and continues, since it has to prove the
    wiring of the stages after this one."""
    def fn(ctx: Context):
        _, table = _load(ctx)
        timed = _read_timer(ctx, Path(ctx.out["timer"]), table)
        trace_ms = table.costs * timed.ms_per_unit_gate
        limit = float(CFG["precheck_max_one_point_share"])
        shares = {r: P.one_point_share(timed.build_ms, trace_ms, r) for r in RESIDENCIES}
        keep = [e for e, name in enumerate(table.entrants) if name != BRUTE]
        without = {r: P.one_point_share(timed.build_ms[keep], trace_ms[:, keep], r) for r in RESIDENCIES}
        sizes = np.array([len(front) for front in P.fronts_of(timed.build_ms, trace_ms)])
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "",
                 f"views: {len(table.costs)}  ", f"mean points on a view's front: {sizes.mean():.2f}  ",
                 f"pre-check: the flow ends FAIL if the share of one-point fronts is above {limit} at every residency  ", "",
                 "| residency frames | one-point share (GATED) | without bruteforce (reported) |", "|---:|---:|---:|"]
        lines += [f"| {r} | {shares[r]:.4f} | {without[r]:.4f} |" for r in RESIDENCIES]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        for r in RESIDENCIES:
            ctx.metrics[f"one_point_share_residency{r}"] = round(shares[r], 4)
            ctx.metrics[f"one_point_share_without_bruteforce_residency{r}"] = round(without[r], 4)
        if all(share > limit for share in shares.values()) and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: the front has one point on more than {limit:.0%} of views at every residency; {PROVISIONAL}",
                             {f"one_point_share_residency{r}": round(s, 4) for r, s in shares.items()})
        return {}
    return Stage("precheck", fn, "one-point fronts on at most 95 % of views at some residency (rule 4)")


def score_folds(table: C.CostTable, timed: P.TimedEntrants, ms_per_unit: np.ndarray, poses: C.Poses, predictions: Mapping[str, str],
                seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """Every budget x residency x split x seed, with these per-entrant times per composite unit."""
    cells: List[Dict[str, Any]] = []
    sah = table.entrants.index(SAH)
    for split in SPLITS:
        train_rows, heldout = _split(poses, split)
        train_ms = table.costs[train_rows] * ms_per_unit
        measured = table.costs[heldout] * ms_per_unit
        measured_fronts = P.fronts_of(timed.build_ms, measured)
        for seed in seeds:
            predicted = read_predictions(Path(predictions[unit_key(seed, split)]), table.entrants, heldout) * ms_per_unit
            predicted_fronts = P.fronts_of(timed.build_ms, predicted)
            for multiplier in MULTIPLIERS:
                budget_ms = P.budget_ms_of(multiplier, train_ms)
                for residency in RESIDENCIES:
                    cell = P.score_cell(measured, predicted_fronts, measured_fronts, timed.build_ms, budget_ms, residency, train_ms)
                    cell.update(multiplier=multiplier, split=split, seed=seed)
                    if cell["scored"]:
                        sah_frame = float((measured[:, sah] + timed.build_ms[sah] / residency).mean())
                        cell["policy_vs_sah_time"] = cell["policy_ms"] / sah_frame
                        cell["policy_vs_sah_trace"] = cell["policy_trace_ms"] / float(measured[:, sah].mean())
                    cells.append(cell)
    return cells


def score_stage() -> Stage:
    """Plan Stage 2 Items 3 and 4, and Stage 3 Item 5: every arm reads the same sidecar and the same timer record."""
    def fn(ctx: Context):
        poses, table = _load(ctx)
        timed = _read_timer(ctx, Path(ctx.out["timer"]), table)
        gated = np.full(len(table.entrants), timed.ms_per_unit_gate)
        cells = score_folds(table, timed, gated, poses, ctx.out["predictions"], ctx.p["seeds"])
        own_factor = score_folds(table, timed, timed.ms_per_unit, poses, ctx.out["predictions"], ctx.p["seeds"])
        for cell in cells + own_factor:  # the picks per view stay out of the summary; their shares are in it
            cell.pop("choices", None)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"entrants": list(table.entrants), "cells": cells, "own_factor_cells": own_factor}, indent=2), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "every budget x residency x seed x split on the held-out views")


def _sah_note(cells: Sequence[Mapping[str, Any]]) -> str:
    """Per budget, the range over its scored cells of the policy against flatbvh-sah."""
    parts = []
    for multiplier in MULTIPLIERS:
        scored = [c for c in cells if c["multiplier"] == multiplier and c["scored"]]
        if not scored:
            parts.append(f"{P.unit_name(multiplier)}: no scored cell")
            continue
        times = [c["policy_vs_sah_time"] for c in scored]
        traces = [c["policy_vs_sah_trace"] for c in scored]
        parts.append(f"{P.unit_name(multiplier)}: time {min(times):.4f}-{max(times):.4f}, trace {min(traces):.4f}-{max(traces):.4f}")
    return f"policy / SAH (flatbvh-sah; reported, not gated): {'; '.join(parts)}"


def summary_stage() -> Stage:
    def fn(ctx: Context):
        _, table = _load(ctx)
        timed = _read_timer(ctx, Path(ctx.out["timer"]), table)
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        cells, own_factor = data["cells"], data["own_factor_cells"]
        rows = P.gate_rows(cells, MULTIPLIERS)
        result = GATE_SPEC.evaluate(rows, expected=len(MULTIPLIERS))
        own_rows = P.gate_rows(own_factor, MULTIPLIERS)
        names = table.entrants
        for row, other in zip(rows, own_rows):
            tag = f"{row['unit'].split()[1]}"
            _finite_metric(ctx, f"ratio_vs_best_single_budget_{tag}", row["ratio_vs_best_single"])
            _finite_metric(ctx, f"ratio_own_factors_budget_{tag}", other["ratio_vs_best_single"])
            ctx.metrics[f"scored_cells_budget_{tag}"] = float(row["scored_cells"])
            ctx.metrics[f"unscored_cells_budget_{tag}"] = float(row["unscored_cells"])

        gate_table = [f"| {r['unit']} | {r['ratio_vs_best_single']:.5f} | {r['scored_cells']} | {r['unscored_cells']} | {o['ratio_vs_best_single']:.5f} |"
                      for r, o in zip(rows, own_rows)]
        residency_table = [f"| {P.unit_name(m)} | " + " | ".join(f"{P.worst_by_residency(cells, m, r):.5f}" for r in RESIDENCIES) + " |" for m in MULTIPLIERS]
        cell_table = []
        for c in cells:
            where = f"| {P.unit_name(c['multiplier'])} | {c['budget_ms']:.5f} | {c['residency_frames']} | {c['split']} | {c['seed']} | "
            if not c["scored"]:
                only = ", ".join(f"`{names[e]}`" for e in c["fits"]) or "nothing"
                cell_table.append(where + f"not scored: {only} fits | | | | | | |")
                continue
            shares = ", ".join(f"`{names[e]}` {s:.2f}" for e, s in enumerate(c["choice_share"]) if s > 0.0)
            cell_table.append(where + f"{c['ratio_vs_best_single']:.5f} | `{names[c['best_single']]}` | {c['front_oracle_ms'] / c['best_single_ms']:.5f} | "
                              f"{c['train_best_ms'] / c['best_single_ms']:.5f} | {c['policy_vs_sah_time']:.5f} | {c['policy_vs_sah_trace']:.5f} | {shares} |")
        build_table = [f"| `{name}` | {timed.build_ms[e]:.4f} | {timed.build_min_ms[e]:.4f} - {timed.build_max_ms[e]:.4f} | {timed.ms_per_unit[e] * 1e6:.3f} |"
                       for e, name in enumerate(names)]
        sah_note = _sah_note(cells)
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"sidecar: `{ctx.out['sidecar']}`  ", f"seeds: {ctx.p['seeds']}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}  ",
                 f"budgets: {list(MULTIPLIERS)} x the fold's best mean frame trace on its training views; residencies: {list(RESIDENCIES)} frames  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.  ", f"{READING_NOTE}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} budgets pass**", "",
                 "| budget | worst ratio (GATE) | scored cells | unscored cells | worst ratio, own factors (reported) |", "|---|---:|---:|---:|---:|", *gate_table, "",
                 f"{sah_note}.", "",
                 "## Which residency set each row", "",
                 "The worst scored ratio at each residency; nan means no cell of it was scored. The rebuild-every-frame column charges a whole build to one frame. "
                 "Whether that column should decide a budget is part of the reading the owner has to confirm.", "",
                 "| budget | " + " | ".join(f"{r} frames" for r in RESIDENCIES) + " |", "|---|" + "---:|" * len(RESIDENCIES), *residency_table, "",
                 "## What each cell measured", "",
                 "Ratios of pooled frame times, trace plus amortized build. `oracle` picks on the measured front. `train best` is the single structure "
                 "the training views would have chosen. SAH is the `flatbvh-sah` entrant, and none of it decides anything.", "",
                 "| budget | budget ms | residency | split | seed | policy / best single (GATE) | best single | oracle / best single | train best / best single | "
                 "policy / SAH, time | policy / SAH, trace only | picks |", "|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|---|", *cell_table, "",
                 "## Measured on a machine that passed the preflight", "",
                 f"Time per composite unit used by the gate: {timed.ms_per_unit_gate * 1e6:.3f} ns (the median of the column below). One thread, the uncounted kernel. "
                 "A build holds the structure's own build and its translation to the counted form.", "",
                 "| entrant | build ms, median | build ms, spread | trace ns per composite unit |", "|---|---:|---:|---:|", *build_table, "",
                 "## What this does not say", "",
                 "- Memory of the structures: **not measured**. nosp_structsel records none, and no number stands in for it (rule 9). It is in no frame time.",
                 "- An orbit view is not a path. A cell charges a view's own trace for the whole residency; idea 45 is where a path is traced.",
                 "- A frame is one view's ray grid. More rays per frame scale the trace and not the build, so the same residency weighs a build less.",
                 "- A timed structure is traversed by the one common kernel, not by its library's own traversal.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=f"{sah_note}; {READING_NOTE}; {PROVISIONAL}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned hashes are parameters so that a change to either re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42],
                    config=json.loads(CONFIG.read_text(encoding="utf-8")), pinned_sha256=Q.pinned_sha256()),
        # Directions, shells and rays are the control's (idea 14), epochs are idea 46's. Quick keeps a multiple
        # of the interleave modulus, so a direction stays in one fold.
        full=dict(views=1000, rays=64, epochs=60, precheck_stops=True, timing_views=32, build_repeats=15, trace_repeats=5),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, precheck_stops=False, timing_views=4, build_repeats=3, trace_repeats=2),
    ),
    stages=[poses_stage(), select_stage(), prepare_stage(), train_stage(), predict_stage(), cost_report_stage(), timing_stage(),
            precheck_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
