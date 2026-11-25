"""
Idea 178 -- path swap re-check with a measured swap cost (re-check of idea 26; stage 1, no network).

Plan:    .ignore/implementation/plan_178_path_swap_recheck.md
Backlog: idea-178-build (build), idea-178-run (the owner's runs)
Status:  BUILT, NOT RUN (2026-11-24). Stage 2 (the predictor) is not built.

Stage 1 has no model: nothing is trained and nothing is inferred. The flow drives two tools and does arithmetic on
their files (scripts/recheck_math.py):
  build/bin/nosp_swap_scheduler.exe   idea 26's tool, called as it is (write-path, build, label --lambda, gate1)
  build/bin/nosp_x178_swap_cost.exe   this idea's tool: ray work in ms, a swap in ms, the oracle's per-run numbers

Flow (PLAYGROUND_RULES.md rule 8: a Pipeline declaration):

    paths            pose files: the tool's great_circle / revisit / helix, this idea's skim / two_sides
    build_control    bunny great circle: 5 trees + the whole-path tree (the control cell)
    build_first      the first main-mesh cell (great circle), with the 45-minute limit; over it -> the fallback mesh
    build_paths      the other paths' cells on the mesh in use
    measure          TIMED. Ray work in ms and swap ms (warm, cold, GPU upload) per mesh; swap ms for every bucket
    control          bunny: free-swap gain against idea 26's record; a mismatch stops the run (ERROR)
    oracle_paths     per cell: the oracle at lambda 0 and, where it can matter, at the measured swap cost
    build_sweeps     the sweep cells (segments 32 / 128, alpha 0.5 / 1.0), chosen from oracle_paths
    measure_sweeps   TIMED. Swap ms for the sweep cells' buckets
    oracle_sweeps    as oracle_paths, for the sweep cells
    decision         the ONE deciding stage: the owner's rule (configs/gate.yaml) through GATE_SPEC

Exit codes: 0 PASS (open stage 2), 4 FAIL (close for good, or at rest), 3 INCOMPLETE, 1 ERROR, 2 environment.
Every tool command runs through scripts/timed_run.py: a timeout, a stall check and a heartbeat line.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))  # _shared

import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402  (require_binary: INCOMPLETE while a tool is not built)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

import make_paths  # noqa: E402
import recheck_math as rm  # noqa: E402
import timed_run  # noqa: E402

BACKLOG = "idea-178-build"
CONFIG = json.loads((IDEA / "configs" / "recheck.json").read_text(encoding="utf-8"))
SWAP_EXE = CONFIG["tools"]["swap_scheduler"]
COST_EXE = CONFIG["tools"]["swap_cost"]
RULE = CONFIG["common"]["decision_rule"]
TIMED_STAGES = ["measure", "measure_sweeps"]   # the only stages that time something; they need a quiet machine
START = time.time()

GATE = ("Stage 1 decision rule (owner, 2026-11-24, option 1): CLOSE for good if the free-swap gain (lambda 0, the "
        "upper limit) is under 2 % on every dragon_res1 cell. OPEN stage 2 (PASS) only if, at the measured swap "
        "cost, some dragon_res1 cell gains at least 5 % over both the whole-path tree and the best single tree, "
        "with the low end of its 95 % range at least 2 %, and the ms saved above the total swap ms. Anything "
        "between is at rest and goes back to the owner (FAIL, with the reason). Gain = pooled cost of the oracle "
        "schedule against the baseline on the perturbed held-out runs; the bunny is a control only.")

GATE_SPEC = GateSpec(
    quantifier="any", unit="dragon_res1 cell",
    criteria=(Criterion("measured_gain_vs_whole_pct", ">=", RULE["open_gain_at_least_pct"]),
              Criterion("measured_gain_vs_best_single_pct", ">=", RULE["open_gain_at_least_pct"]),
              Criterion("measured_gain_low95_pct", ">=", RULE["open_low95_at_least_pct"]),
              Criterion("ms_saved_minus_swap_ms", ">", 0.0),
              Criterion("rule_applies", ">=", 1)),
    quantifier_phrase="some dragon_res1 cell",
    min_units=5, model_scored=False, min_seeds_full=1,
    baseline="the one whole-path tree and the best single bucket tree, same held-out runs, same cost counter",
    notes="No model in stage 1. PASS opens stage 2; FAIL is close-for-good or at-rest (see decision.json). "
          "rule_applies is 0 when the run used the fallback mesh or the cost units do not stand for ms.")


# -- helpers ----------------------------------------------------------------------

def tool(name: str) -> Path:
    return S.require_binary(name, BACKLOG)


def seconds_left(ctx: Context) -> float:
    return float(ctx.p["run_timeout_s"]) - (time.time() - START)


def run_tool(ctx: Context, cmd: List[Any], *, log: Path, kind: str, what: str, scale: float = 1.0,
             ok_codes=(0,), timeout_s: Optional[float] = None) -> int:
    """One tool command with its timeout (never past the whole run's limit) and the stall check."""
    limit = float(timeout_s) if timeout_s is not None else float(ctx.p["timeouts_s"][kind]) * scale
    return timed_run.run(cmd, log=log, timeout_s=min(limit, seconds_left(ctx)), stall_s=float(ctx.p["stall_s"]),
                         what=what, ok_codes=ok_codes, cwd=fc.REPO, heartbeat_s=float(ctx.p["heartbeat_s"]))


def mesh_arg(mesh: Dict[str, str]) -> str:
    return mesh["spec"] if mesh["spec"] == "bunny" else str(fc.REPO / mesh["spec"])


def need_file(path: Path, what: str) -> str:
    if not Path(path).is_file():
        raise fc.StepFailed(f"{what} was not written: {path}")
    return str(path)


def read_json(path: Any) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cell_id(mesh: str, path: str, segments: int, alpha: float) -> str:
    return f"{mesh}_{path}_n{int(segments)}_a{float(alpha):g}"


def reuse(ctx: Context, folder: Path, key: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A finished item of this stage from an interrupted earlier run: same parameters, same code, same tools."""
    marker = folder / "done.json"
    if not marker.is_file():
        return None
    doc = read_json(marker)
    return doc["outputs"] if doc.get("key") == _key(ctx, key) else None


def mark(ctx: Context, folder: Path, key: Dict[str, Any], outputs: Dict[str, Any]) -> Dict[str, Any]:
    (folder / "done.json").write_text(json.dumps({"key": _key(ctx, key), "outputs": outputs}, indent=2),
                                      encoding="utf-8")
    return outputs


def _key(ctx: Context, key: Dict[str, Any]) -> Dict[str, Any]:
    tools = {n: fc.sha256_file(tool(n)) for n in (SWAP_EXE, COST_EXE)}
    return {"fingerprint": ctx.fingerprint, "tools": tools, **key}


# -- one cell = one mesh x path x segment count x alpha ------------------------------------------

def build_cell(ctx: Context, mesh: Dict[str, str], path: str, segments: int, alpha: float, *,
               timeout_s: Optional[float] = None) -> Dict[str, Any]:
    cid = cell_id(mesh["name"], path, segments, alpha)
    folder = ctx.stage_dir / cid
    folder.mkdir(parents=True, exist_ok=True)
    key = {"cell": cid, "rays": ctx.p["rays"], "k": ctx.p["k"]}
    done = reuse(ctx, folder, key)
    if done is not None:
        print(f"  {cid}: built earlier, reused", flush=True)
        return done
    poses = ctx.out["poses"][mesh["name"]][path]
    t0 = time.time()
    run_tool(ctx, [tool(SWAP_EXE), "build", "--poses", poses, "--mesh", mesh_arg(mesh), "--out", folder,
                   "--segments", segments, "--alpha", alpha, "--rays", ctx.p["rays"], "--k", ctx.p["k"]],
             log=folder / "build.log", kind="build", what=f"build {cid}", scale=max(1.0, segments / 64.0),
             timeout_s=timeout_s)
    prov = read_json(need_file(folder / "provenance.json", "build provenance"))
    return mark(ctx, folder, key, {
        "id": cid, "mesh": mesh, "path": path, "segments": int(segments), "alpha": float(alpha), "poses": poses,
        "bucket": need_file(folder / "bucket.nospswb", "bucket"), "build_wall_s": round(time.time() - t0, 1),
        "build_tool_s": float(prov["timings_s"]["total"]),
        "tree_bytes": [int(e["bytes"]) for e in prov["entries"]]})


def measure_cell(ctx: Context, cell: Dict[str, Any], *, ray_work: bool) -> Dict[str, Any]:
    folder = ctx.stage_dir / cell["id"]
    folder.mkdir(parents=True, exist_ok=True)
    cmd = [tool(COST_EXE), "measure", "--bucket", cell["bucket"], "--out", folder, "--reps", ctx.p["reps"],
           "--ray-work", 1 if ray_work else 0, "--gpu", 1]
    if ray_work:
        cmd += ["--poses", cell["poses"], "--mesh", mesh_arg(cell["mesh"])]
    run_tool(ctx, cmd, log=folder / "measure.log", kind="measure_ray_work" if ray_work else "measure_loads",
             what=f"measure {cell['id']}")
    out = {"dir": str(folder), "json": need_file(folder / "measure.json", "measure.json"),
           "swap_cost": need_file(folder / "swap_cost.csv", "swap_cost.csv"),
           "loads": need_file(folder / f"load_times_{ctx.p['swap_cost_column']}.csv", "the pinned load times")}
    if ray_work:
        out["ray_work"] = need_file(folder / "ray_work.csv", "ray_work.csv")
        out["ray_work_reps"] = need_file(folder / "ray_work_reps.csv", "ray_work_reps.csv")
    return out


def label(ctx: Context, cell: Dict[str, Any], loads: str, lam: float, folder: Path) -> Dict[str, Any]:
    """`nosp_swap_scheduler label --lambda` on the held-out runs only, with the measured load times pinned."""
    folder.mkdir(parents=True, exist_ok=True)
    run_tool(ctx, [tool(SWAP_EXE), "label", "--bucket", cell["bucket"], "--poses", cell["poses"], "--mesh",
                   mesh_arg(cell["mesh"]), "--out", folder, "--runs", 0, "--val", 0, "--heldout", ctx.p["heldout"],
                   "--lambda", repr(float(lam)), "--store", "disk", "--load-ms", loads],
             log=folder / "label.log", kind="label", what=f"label {cell['id']} lambda x{lam:g}")
    datasets = sorted(folder.glob("schedule_lambda*.nospsws"))
    if len(datasets) != 1:
        raise fc.StepFailed(f"label wrote {len(datasets)} datasets into {folder}, expected 1")
    summary = read_json(need_file(folder / "label_summary.json", "label_summary.json"))
    dump = folder / "runs.csv"
    run_tool(ctx, [tool(COST_EXE), "dump", "--dataset", datasets[0], "--out", dump],
             log=folder / "dump.log", kind="dump", what=f"dump {cell['id']} lambda x{lam:g}")
    return {"dataset": str(datasets[0]), "summary": summary, "dump": need_file(dump, "the per-run dump")}


def oracle_cell(ctx: Context, cell: Dict[str, Any]) -> Dict[str, Any]:
    """The oracle at lambda 0 (the upper limit), then at the measured swap cost when the free-swap gain reaches
    the close line (a priced gain can only be smaller, so below the line it cannot change the decision)."""
    cid = cell["id"]
    folder = ctx.stage_dir / cid
    folder.mkdir(parents=True, exist_ok=True)
    meas = ctx.out["measured"][cid]
    rate = ctx.out["rates"][cell["mesh"]["name"]]
    key = {"cell": cid, "loads": fc.sha256_file(Path(meas["loads"])), "rate": rate["cost_units_per_ms"],
           "heldout": ctx.p["heldout"]}
    done = reuse(ctx, folder, key)
    if done is not None:
        print(f"  {cid}: oracle run earlier, reused", flush=True)
        return done

    free = label(ctx, cell, meas["loads"], 0.0, folder / "free")
    free_runs = rm.held_out(rm.read_csv(Path(free["dump"])), Path(free["dataset"]).name)
    free_gain = rm.pooled_gain_pct(free_runs, "whole")
    out: Dict[str, Any] = {"id": cid, "free_dataset": free["dataset"], "free_dump": free["dump"],
                           "free_gain_vs_whole_pct": free_gain, "measured_dataset": None, "measured_dump": None}

    datasets = [free["dataset"]]
    unit = float(free["summary"]["lambda_unit_cost_per_ms"])
    out["lambda_unit_cost_per_ms"] = unit
    if math.isfinite(free_gain) and free_gain >= float(ctx.p["measured_when_free_gain_at_least_pct"]):
        multiplier = rm.lambda_multiplier(rate["cost_units_per_ms"], unit)
        priced = label(ctx, cell, meas["loads"], multiplier, folder / "measured")
        if abs(float(priced["summary"]["lambda_unit_cost_per_ms"]) - unit) > 1e-9 * unit:
            raise fc.StepFailed(f"{cid}: the tool's lambda unit changed between the two label calls")
        out.update(measured_dataset=priced["dataset"], measured_dump=priced["dump"], lambda_multiplier=multiplier)
        datasets.append(priced["dataset"])

    code = run_tool(ctx, [tool(SWAP_EXE), "gate1", "--dataset", *datasets, "--out", folder],
                    log=folder / "gate1.log", kind="gate1", what=f"gate1 {cid}", ok_codes=(0, 4))
    gate1 = read_json(need_file(folder / "gate1.json", "gate1.json"))
    out["gate1"] = str(folder / "gate1.json")
    out["gate1_exit"] = code
    # The pooled gain from this idea's dump must be the tool's own gate1 number.
    for c in gate1["cells"]:
        if c["regime"] == rm.HELD_OUT and Path(c["dataset"]).name == Path(free["dataset"]).name:
            if abs(100.0 * float(c["gain_vs_whole_path"]) - free_gain) > 1e-6:
                raise fc.StepFailed(f"{cid}: the dump's pooled gain differs from gate1.json")
            break
    else:
        raise fc.StepFailed(f"{cid}: gate1.json has no held-out cell for the lambda 0 dataset")
    if out["measured_dataset"]:
        priced_lambda = [float(c["lambda"]) for c in gate1["cells"]
                         if Path(c["dataset"]).name == Path(out["measured_dataset"]).name]
        want = rate["cost_units_per_ms"]
        if not priced_lambda or abs(priced_lambda[0] - want) > 1e-6 * want:
            raise fc.StepFailed(f"{cid}: the priced dataset's lambda {priced_lambda} is not the measured "
                                f"{want} cost units per ms")
    return mark(ctx, folder, key, out)


def cell_decision_row(ctx: Context, cell: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    rate = ctx.out["rates"][cell["mesh"]["name"]]
    free_runs = rm.held_out(rm.read_csv(Path(result["free_dump"])), Path(result["free_dataset"]).name)
    priced_runs = None
    if result.get("measured_dataset"):
        priced_runs = rm.held_out(rm.read_csv(Path(result["measured_dump"])), Path(result["measured_dataset"]).name)
    row = rm.cell_row(cell["id"], free_runs=free_runs, measured_runs=priced_runs,
                      cost_units_per_ms=rate["cost_units_per_ms"], resamples=int(RULE["bootstrap_resamples"]),
                      seed=int(RULE["bootstrap_seed"]))
    swap = rm.read_csv(Path(ctx.out["measured"][cell["id"]]["swap_cost"]))
    for column in ("warm", "cold", "gpu_upload"):
        values = [rm.number(r[f"{column}_median_ms"]) for r in swap if r["role"] == "schedulable"]
        row[f"{column}_load_median_ms"] = rm.median(values)
    if priced_runs is not None:
        n = len(priced_runs)
        by_tree = sorted((r for r in swap if r["role"] == "schedulable"), key=lambda r: int(r["tree"]))
        cold = [rm.number(r["cold_median_ms"]) for r in by_tree]
        warm_gpu = [rm.number(r["warm_median_ms"]) + rm.number(r["gpu_upload_median_ms"]) for r in by_tree]
        row["swap_ms_per_path_cold"] = rm.swap_ms_with(priced_runs, cold) / n
        row["swap_ms_per_path_warm_gpu"] = rm.swap_ms_with(priced_runs, warm_gpu) / n
    row.update(path=cell["path"], segments=cell["segments"], alpha=cell["alpha"], mesh=cell["mesh"]["name"],
               build_wall_s=cell["build_wall_s"])
    return row


# -- stages -----------------------------------------------------------------------

def paths_stage() -> Stage:
    def fn(ctx: Context):
        poses: Dict[str, Dict[str, str]] = {}
        meshes = [(ctx.p["control_mesh"], [ctx.p["anchor_path"]]), (ctx.p["main_mesh"], ctx.p["paths"])]
        if ctx.p["fallback_mesh"]:
            meshes.append((ctx.p["fallback_mesh"], ctx.p["paths"]))
        for mesh, kinds in meshes:
            per: Dict[str, str] = {}
            for kind in kinds:
                out = ctx.stage_dir / mesh["name"] / f"{kind}.csv"
                if kind in ctx.p["tool_path_kinds"]:
                    run_tool(ctx, [tool(SWAP_EXE), "write-path", "--kind", kind, "--mesh", mesh_arg(mesh),
                                   "--frames", ctx.p["frames"], "--out", out],
                             log=ctx.stage_dir / mesh["name"] / f"write_{kind}.log", kind="write_path",
                             what=f"write-path {mesh['name']} {kind}")
                elif kind in ctx.p["made_path_kinds"]:
                    make_paths.main(["--kind", kind, "--obj", str(fc.REPO / mesh["obj"]),
                                     "--frames", str(ctx.p["frames"]), "--out", str(out)])
                else:
                    raise fc.StepFailed(f"unknown path kind {kind!r}")
                per[kind] = need_file(out, f"pose file {mesh['name']} {kind}")
            poses[mesh["name"]] = per
        return {"poses": poses}
    return Stage("paths", fn, "pose files: the tool's paths and this idea's skim / two_sides")


def build_control_stage() -> Stage:
    def fn(ctx: Context):
        return {"control_cell": build_cell(ctx, ctx.p["control_mesh"], ctx.p["anchor_path"], ctx.p["segments"],
                                           ctx.p["alpha"])}
    return Stage("build_control", fn, "nosp_swap_scheduler build: the bunny control cell")


def build_first_stage() -> Stage:
    def fn(ctx: Context):
        main, fallback = ctx.p["main_mesh"], ctx.p["fallback_mesh"]
        limit = float(ctx.p["first_build_max_s"])
        try:
            cell = build_cell(ctx, main, ctx.p["anchor_path"], ctx.p["segments"], ctx.p["alpha"], timeout_s=limit)
            return {"mesh_in_use": main, "fallback_used": False, "first_cell": cell}
        except timed_run.TimedOut as exc:
            if not fallback:
                raise
            print(f"  the first cell passed {limit / 60.0:.0f} minutes ({exc}); switching to {fallback['name']}",
                  flush=True)
        cell = build_cell(ctx, fallback, ctx.p["anchor_path"], ctx.p["segments"], ctx.p["alpha"])
        return {"mesh_in_use": fallback, "fallback_used": True, "first_cell": cell}
    return Stage("build_first", fn, "the first main-mesh cell, with the 45-minute limit and the fallback mesh")


def build_paths_stage() -> Stage:
    def fn(ctx: Context):
        mesh = ctx.out["mesh_in_use"]
        cells = [ctx.out["first_cell"]]
        for path in ctx.p["paths"]:
            if path != ctx.p["anchor_path"]:
                cells.append(build_cell(ctx, mesh, path, ctx.p["segments"], ctx.p["alpha"]))
        return {"path_cells": cells}
    return Stage("build_paths", fn, "nosp_swap_scheduler build: the other paths' cells")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        rates: Dict[str, Any] = {}
        ray_cells = [ctx.out["control_cell"], ctx.out["first_cell"]]
        for cell in ray_cells + [c for c in ctx.out["path_cells"] if c["id"] != ctx.out["first_cell"]["id"]]:
            with_rays = cell in ray_cells
            m = measure_cell(ctx, cell, ray_work=with_rays)
            measured[cell["id"]] = m
            if not with_rays:
                continue
            rows = rm.read_csv(Path(m["ray_work"]))
            rate = rm.fit_ms_per_cost_unit(rows)   # the one number that converts, and the rule's fit error
            rate.update(rm.fit_diagnostics(rows))  # reported only: a second fit and the cost-to-ms transfer check
            rate["repeat_spread_pct"] = rm.repeat_spread_pct(rm.read_csv(Path(m["ray_work_reps"])))
            rate["traced_free_swap_bound_pct"] = rm.traced_free_swap_bound_pct(rows)
            rate["measured_on"] = cell["id"]
            rate["gl_renderer"] = read_json(m["json"]).get("gl_renderer", "")
            rate["power_ac_line_status"] = read_json(m["json"]).get("power_ac_line_status", -1)
            rates[cell["mesh"]["name"]] = rate
            name = cell["mesh"]["name"]
            ctx.metrics[f"cost_units_per_ms_{name}"] = round(rate["cost_units_per_ms"], 3)
            ctx.metrics[f"fit_error_pct_{name}"] = round(rate["fit_error_pct"], 3)
            ctx.metrics[f"repeat_spread_pct_{name}"] = round(rate["repeat_spread_pct"], 3)
            for key in ("affine_fit_error_pct", "ms_saved_converted_over_traced"):  # reported only
                if math.isfinite(rate.get(key, math.nan)):
                    ctx.metrics[f"{key}_{name}"] = round(rate[key], 3)
            ctx.metrics[f"traced_free_swap_bound_pct_{name}"] = round(rate["traced_free_swap_bound_pct"], 3)
        (ctx.stage_dir / "rates.json").write_text(json.dumps(rates, indent=2), encoding="utf-8")
        limit = float(ctx.p["limits"]["repeat_spread_max_pct"])
        noisy = {n: r["repeat_spread_pct"] for n, r in rates.items() if r["repeat_spread_pct"] > limit}
        if noisy and ctx.mode == "full":
            raise Incomplete(f"the measurement repeats disagree by more than {limit:g} % ({noisy}): the machine "
                             f"was not quiet; re-measure later (run_all.bat --from measure). No decision from "
                             f"noisy numbers.")
        return {"measured": measured, "rates": rates}
    return Stage("measure", fn, "TIMED: ray work in ms and swap ms (warm, cold, GPU upload); needs a quiet machine")


def control_stage() -> Stage:
    def fn(ctx: Context):
        cell = ctx.out["control_cell"]
        result = oracle_cell(ctx, cell)
        gate1 = read_json(result["gate1"])
        got: Dict[str, float] = {}
        for c in gate1["cells"]:
            if Path(c["dataset"]).name == Path(result["free_dataset"]).name:
                got[c["regime"]] = 100.0 * float(c["gain_vs_whole_path"])
        ctx.metrics["control_free_gain_same_path_pct"] = round(got.get("R1HalfFrameTest", math.nan), 4)
        ctx.metrics["control_free_gain_perturbed_pct"] = round(got.get(rm.HELD_OUT, math.nan), 4)
        rec = ctx.p["record_26"]
        checks = {"R1HalfFrameTest": rec["free_gain_vs_whole_pct_same_path"],
                  rm.HELD_OUT: rec["free_gain_vs_whole_pct_perturbed"]}
        if ctx.p["check_control"]:
            bad = {k: (got.get(k, math.nan), want) for k, want in checks.items()
                   if not rm.control_matches(got.get(k, math.nan), want, float(rec["tolerance_pp"]))}
            if bad:
                raise fc.StepFailed(f"the bunny control does not reproduce idea 26's record (measured, recorded): "
                                    f"{bad}; the tool or the inputs changed. Stop and find out why.")
        return {"control_result": result, "control_checked": bool(ctx.p["check_control"])}
    return Stage("control", fn, "bunny great circle against idea 26's record; a mismatch stops the run")


def oracle_stage(name: str, cells_key: str, out_key: str, doc: str) -> Stage:
    def fn(ctx: Context):
        return {out_key: {cell["id"]: oracle_cell(ctx, cell) for cell in ctx.out[cells_key]}}
    return Stage(name, fn, doc)


def build_sweeps_stage() -> Stage:
    def fn(ctx: Context):
        gains = {c["path"]: ctx.out["path_results"][c["id"]]["free_gain_vs_whole_pct"] for c in ctx.out["path_cells"]}
        wanted = rm.sweep_cells(gains, base_segments=ctx.p["segments"], base_alpha=ctx.p["alpha"],
                                sweep_segments=ctx.p["sweep_segments"], sweep_alpha=ctx.p["sweep_alpha"],
                                anchor_path=ctx.p["anchor_path"],
                                early_close_below_pct=float(ctx.p["limits"]["early_close_free_gain_below_pct"]))
        print(f"  sweep cells: {wanted or 'none'}", flush=True)
        mesh = ctx.out["mesh_in_use"]
        return {"sweep_cells": [build_cell(ctx, mesh, p, n, a) for p, n, a in wanted],
                "sweep_plan": [list(w) for w in wanted]}
    return Stage("build_sweeps", fn, "the sweep cells (segments 32 / 128, alpha 0.5 / 1.0), chosen from the base cells")


def measure_sweeps_stage() -> Stage:
    def fn(ctx: Context):
        measured = dict(ctx.out["measured"])
        for cell in ctx.out["sweep_cells"]:
            measured[cell["id"]] = measure_cell(ctx, cell, ray_work=False)
        return {"measured": measured}
    return Stage("measure_sweeps", fn, "TIMED: swap ms for the sweep cells' buckets; needs a quiet machine")


def decision_stage() -> Stage:
    def fn(ctx: Context):
        cells = list(ctx.out["path_cells"]) + list(ctx.out["sweep_cells"])
        results = {**ctx.out["path_results"], **ctx.out["sweep_results"]}
        mesh = ctx.out["mesh_in_use"]["name"]
        rate = ctx.out["rates"][mesh]
        rest: List[str] = []
        if ctx.out["fallback_used"]:
            rest.append(f"measured on the fallback mesh {mesh}, not dragon_res1 (the first cell passed the time limit)")
        if rate["fit_error_pct"] > float(ctx.p["limits"]["fit_error_max_pct"]):
            rest.append(f"'ms per cost unit' is not one number on {mesh} (fit error {rate['fit_error_pct']:.1f} %), "
                        f"so gains in cost units do not stand for ms; traced-ms upper limit on the great circle: "
                        f"{rate['traced_free_swap_bound_pct']:.2f} %")
        rows = [cell_decision_row(ctx, c, results[c["id"]]) for c in cells]
        for r in rows:
            r["rule_applies"] = 0 if rest else 1
        decision = rm.apply_rule(rows, RULE, rest_reasons=rest)

        free = [r["free_gain_vs_whole_pct"] for r in rows]
        priced = [r["measured_gain_vs_whole_pct"] for r in rows if r.get("measured_run")]
        ctx.metrics.update({
            "decision_code": float(rm.DECISION_CODE[decision["decision"]]), "cells": float(len(rows)),
            "max_free_gain_vs_whole_pct": round(max(free), 4),
            "max_measured_gain_vs_whole_pct": round(max(priced), 4) if priced else math.nan,
            "open_cells": float(decision["open_cells"])})

        doc = {"idea": IDEA.name, "mode": ctx.mode, "decision": decision, "rule": RULE, "mesh": mesh,
               "fallback_used": ctx.out["fallback_used"], "rate": rate, "control": ctx.out.get("control_result"),
               "control_checked": ctx.out.get("control_checked"), "rows": rows,
               "sweep_plan": ctx.out.get("sweep_plan")}
        (ctx.stage_dir / "decision.json").write_text(json.dumps(doc, indent=2, default=str), encoding="utf-8")
        report = ctx.stage_dir / "decision.md"
        report.write_text(report_text(ctx, rows, decision, rate, mesh), encoding="utf-8")
        print(report.read_text(encoding="utf-8"), flush=True)

        if ctx.mode != "full":
            raise Incomplete("quick run: wiring only, never a result (the numbers above are not a decision)")
        result = GATE_SPEC.evaluate(rows)
        if (result.verdict == "PASS") != (decision["decision"] == rm.OPEN):
            raise fc.StepFailed(f"the gate spec ({result.verdict}) and the decision rule ({decision['decision']}) "
                                f"disagree; nothing is decided")
        return {"decision": decision, "decision_rows": rows,
                **ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                                  note=f"decision: {decision['decision']} -- {decision['reason']}")}
    return Stage("decision", fn, "the owner's rule: CLOSE / OPEN stage 2 / AT REST, and the ONE deciding verdict")


def _pct(v: Any) -> str:
    return f"{v:.2f}" if isinstance(v, (int, float)) and math.isfinite(v) else "not run"


def fit_note(rate: Dict[str, Any]) -> List[str]:
    """Reported only (recheck_math.fit_diagnostics): the second fit's error beside the one-term fit's, and whether
    a gain in cost units is the same gain in traced ms. Nothing here converts or decides."""
    if "affine_fit_error_pct" not in rate:
        return []
    lines = [f"Fit check (reported, not part of the rule): one number through zero, error {rate['fit_error_pct']:.1f} %; "
             f"with a constant per frame added, error {_pct(rate['affine_fit_error_pct'])} % (the constant is "
             f"{_pct(rate['affine_constant_share_of_ms_pct'])} % of the ms; a negative constant means expensive "
             f"segments cost more ms per cost unit, not a fixed cost per ray)."]
    if "whole_path_rate_gap_pct" in rate:
        lines.append(f"The whole-path tree runs {_pct(rate['whole_path_rate_gap_pct'])} % ms per cost unit against the "
                     f"schedulable trees.")
    if "nominal_free_gain_cost_units_pct" in rate:
        lines.append(f"Same free-swap schedule on the great circle: {_pct(rate['nominal_free_gain_cost_units_pct'])} % "
                     f"gain in cost units, {_pct(rate['nominal_free_gain_traced_ms_pct'])} % in traced ms; the "
                     f"converted ms saved are {_pct(rate['ms_saved_converted_over_traced'])} x the traced ms saved "
                     f"(1.00 = cost units stand for ms).")
    return [" ".join(lines), ""]


def report_text(ctx: Context, rows: List[Dict[str, Any]], decision: Dict[str, Any], rate: Dict[str, Any],
                mesh: str) -> str:
    lines = [f"# {IDEA.name} -- stage 1 decision ({ctx.mode} run)", "",
             f"**Rule (owner, 2026-11-24):** {GATE}", "",
             f"**Decision: {decision['decision']}** -- {decision['reason']}", "",
             f"Mesh: `{mesh}`. One ms of ray work = {rate['cost_units_per_ms']:.0f} cost units "
             f"(fit error {rate['fit_error_pct']:.1f} %, repeats differ by {rate['repeat_spread_pct']:.1f} %). "
             f"Upper limit in traced ms on the great circle: {rate['traced_free_swap_bound_pct']:.2f} %.", "",
             *fit_note(rate),
             "Gains are in % of the baseline's pooled cost on the held-out runs. \"priced\" = swaps charged at the "
             "measured warm load. \"not run\" = the free-swap gain is under the close line, so a priced gain can "
             "only be smaller.", "",
             "| cell | free vs whole-path % | free vs best single % | priced vs whole-path % | priced vs best single % "
             "| low end of 95 % range | ms saved per path | swap ms per path (warm) | (cold) | (warm + GPU upload) "
             "| swaps per path | warm load ms |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {_pct(r['free_gain_vs_whole_pct'])} | {_pct(r['free_gain_vs_best_single_pct'])} "
                     f"| {_pct(r.get('measured_gain_vs_whole_pct'))} | {_pct(r.get('measured_gain_vs_best_single_pct'))} "
                     f"| {_pct(r.get('measured_gain_low95_pct'))} | {_pct(r.get('ms_saved_per_path'))} "
                     f"| {_pct(r.get('swap_ms_per_path'))} | {_pct(r.get('swap_ms_per_path_cold'))} "
                     f"| {_pct(r.get('swap_ms_per_path_warm_gpu'))} "
                     f"| {_pct(r.get('measured_swaps_per_path', r.get('free_swaps_per_path')))} "
                     f"| {_pct(r.get('warm_load_median_ms'))} |")
    lines += ["", "Limits: at most 5 trees per bucket (the tool's limit); the oracle is an upper limit on its own "
              "segment grid, so a close is safe and an open is not yet a win; ray work is timed on one thread with "
              "the counted traversal."]
    if ctx.mode != "full":
        lines += ["", "**Quick run: wiring only. Nothing here is a result.**"]
    return "\n".join(lines) + "\n"


# -- pipeline ---------------------------------------------------------------------

PARAMS = Params(common=dict(CONFIG["common"]), full=dict(CONFIG["full"]), quick=dict(CONFIG["quick"]))

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=PARAMS,
    timed_stages=TIMED_STAGES,
    stages=[
        paths_stage(),
        build_control_stage(),
        build_first_stage(),
        build_paths_stage(),
        measure_stage(),
        control_stage(),
        oracle_stage("oracle_paths", "path_cells", "path_results",
                     "per cell: the oracle at lambda 0 and at the measured swap cost"),
        build_sweeps_stage(),
        measure_sweeps_stage(),
        oracle_stage("oracle_sweeps", "sweep_cells", "sweep_results", "the same for the sweep cells"),
        decision_stage(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
