"""
Idea 87 - does idea 79's culling also make the GPU draw faster? The kept mesh of idea 79's network arm against the kept
mesh of its exact back-face arm, drawn on the RTX 3080 on idea 79's held-out far cap views. Plan:
.ignore/implementation/plan_gpu_draw_culled_buckets.md.

Every mesh comes from idea 89's full run (owner round 37; idea 89 runs idea 79's recipe and tool on closed meshes) (its state.json and verdict.json, its masks). Nothing is recomputed on the GPU
side except the kept meshes, which the tool builds from idea 79's own geometry.

    pins       sha256 of idea 79's compiled files, idea 79's bucket_core and config, and the imported files of other
               ideas (configs/gpu.json); an empty pin ends the run INCOMPLETE naming the file
    build      cpp/build_tool.bat (exit 2 = toolchain missing, INCOMPLETE), then the tool's --self-check
    inputs     idea 89's full verdict and state; gated meshes minus demoted ones (fewer than 5: INCOMPLETE); per mesh the
               rig, fovy, the three seeds' masks, the far cap view rows and their direction ids
    draw       per gated mesh, cheapest first: the tool on the RTX 3080; the header must name it (else INCOMPLETE)
    draw_igpu  the same with --no-discrete on the Radeon iGPU; reported only, a failure never blocks the verdict
    score      per mesh and seed: net/back-face ratio and whole-direction CI; worst of the seeds; the A/A control
               full_b/full on every gated mesh (INCOMPLETE listing failures); reported ratios
    summary    the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: idea 81's folder holds a run_flow.py too, and this idea's must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import gpu_core as G  # noqa: E402  (this idea's pure rules, numpy only)
import sweep_core as S  # noqa: E402  (idea 81, pinned; loads idea 80's and idea 78's flows by path; gives idea 73's bar_core)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

T, R, K, BAR = S.T, S.R, S.K, S.BAR

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "gpu.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
BUILD_BAT = IDEA / "cpp" / "build_tool.bat"
# Owner round 37: the meshes and masks come from idea 89, which runs idea 79's recipe and tool on closed meshes.
IDEA79_ROOT = fc.REPO / CFG["source_output"]
IDEA79_CONFIG = fc.REPO / "playground" / "79_view_culled_imposter_buckets" / "configs" / "buckets.json"
# Idea 89's mesh adapter (idea 73 bar_core's interface over idea 72's and the Objaverse meshes), loaded by path, pinned.
MS = S.load_by_path("idea89_closed_source", fc.REPO / CFG["mesh_adapter"])
_TABLE = json.loads((fc.REPO / CFG["mesh_table"]).read_text(encoding="utf-8"))["meshes"]
PANEL = json.loads((fc.REPO / CFG["mesh_config"]).read_text(encoding="utf-8"))
PANEL["meshes"].update({n: {"path": e["path"], "sha256": e["sha256"]} for n, e in _TABLE.items()})

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan).
GATE = ("for every gated mesh of idea 89's full run, at least 5 meshes, taking the worst of 3 seeds: on idea 89's "
        "held-out far cap views (cap_holdout at distance shells 2, 4 and 8), pooled median GPU draw time on the RTX 3080 "
        "of the kept mesh of idea 89's network arm / pooled median GPU draw time of the kept mesh of its exact back-face "
        "arm < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two draws of one mesh never "
        "timed back to back. An A/A control of two separate uploads of the full mesh must have a CI half-width of at most "
        "0.5 % and a ratio within 0.25 % of 1 on every gated mesh; if it does not, or if the renderer is not the RTX 3080, "
        "the verdict is INCOMPLETE, recorded BLOCKED.")
DECLARED = "Gate declared before any code or run and amended before any run by owner round 37 (plan_gpu_draw_culled_buckets.md section 2)"

ROW_KEYS = ("ratio_vs_backface", "ci_upper_vs_backface")
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every gated mesh of idea 89's full run",
    min_units=int(CFG["min_meshes"]),
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry (ratio_vs_backface), drawn in the same rounds on the same "
             "cap views, with the two draws of one mesh never back to back",
    notes="median GPU draw time per view from the tool's GL_TIME_ELAPSED query on the RTX 3080 (renderer checked in the "
          "header); pooled ratio over whole-direction bootstrap CI; each criterion is the worst of the 3 seeds; gated "
          "views are the cap directions at shells 2, 4 and 8; masks are idea 89's trained network's (idea 79's recipe), with provenance; the "
          "A/A control (two uploads of the full mesh) must be narrow and unbiased on every gated mesh; the iGPU and the "
          "kept-triangle, upload and full-mesh figures are reported, never gated")


# -- helpers --------------------------------------------------------------------------------------------------------

def guarded(fn):
    """A ValueError from a pure rule (gpu_core, the CSV readers) ends the stage as StepFailed, so the run writes a
    verdict instead of a traceback."""
    import functools

    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def mesh_args(mesh: str) -> List[Any]:
    """[] for the bunny (the tool's own SHA-checked default); else ["--mesh", path] after the sha256 check (idea 79's rule)."""
    entry = PANEL["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def ci(num: np.ndarray, den: np.ndarray, directions: np.ndarray) -> Dict[str, float]:
    """Pooled ratio sum(num) / sum(den) and its percentile CI over whole directions (idea 56's bootstrap, idea 72's
    CI settings)."""
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)
    point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
    return {"ratio": float(point), "ci_lower": float(lower), "ci_upper": float(upper),
            "half_width": T.half_width(float(lower), float(upper))}


def draw_mesh(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path, *, no_discrete: bool) -> Dict[str, Any]:
    """One run of the tool on one mesh: the header and the rows are checked here, the rows against the asked views."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    prefix = folder / "run"
    arms: List[str] = ["--arm", "backface=backface"]
    for s in ctx.p["seeds"]:
        arms += ["--arm", f"net_seed{int(s)}=net:{info['masks'][str(s)]}"]
    args = [TOOL, *info["mesh_args"],
            *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                              directions=CFG["directions"], max_group=CFG["max_group"], margin=CFG["margin"],
                              poses=info["poses"], view_rows=rows_file, out=prefix, width=CFG["width"],
                              height=CFG["height"], fovy=info["fovy"], warmup=ctx.p["warmup"],
                              repeats=ctx.p["repeats"], order_seed=CFG["order_seed"], arms=arms)]
    if no_discrete:
        args.append("--no-discrete")
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    draw_path, upload_path = Path(f"{prefix}_draw.csv"), Path(f"{prefix}_upload.csv")
    if not (draw_path.is_file() and upload_path.is_file()):
        raise fc.StepFailed(f"{mesh}: the tool wrote no {draw_path.name} or no {upload_path.name} (exit code {proc.returncode})")
    header, rows = G.read_draw_csv(draw_path)
    _, uploads = G.read_upload_csv(upload_path)
    if not no_discrete:
        problem = G.renderer_problem(header, CFG["renderer_required"])
        if problem:
            raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    else:
        problem = G.igpu_problem(header, CFG["renderer_required"])
        if problem:
            raise fc.StepFailed(f"{mesh}: --no-discrete run {problem}")
    problems = G.header_problems(header, order_seed=CFG["order_seed"], warmup=ctx.p["warmup"],
                                 repeats=ctx.p["repeats"], allow_battery=CFG["allow_battery"])
    if problems:
        raise fc.StepFailed(f"{mesh}: draw.csv header: " + "; ".join(problems))
    views = info["cap_far_rows"]
    G.check_rows(rows, views, G.arm_names(ctx.p["seeds"]))
    entries = G.view_entries(rows, views)
    return {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "upload": _rel(ctx, upload_path),
            "header": dict(header), "views": len(entries),
            "full_views": sum(1 for e in entries.values() if e == -1), "upload_rows": len(uploads)}


# -- stages ---------------------------------------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        unrecorded, wrong, digests = G.pin_problems(CFG["pins"], fc.REPO)
        if wrong:
            raise fc.StepFailed("configs/gpu.json pins: files do not match their pins: " + "; ".join(wrong))
        if unrecorded:
            raise Incomplete("configs/gpu.json pins: not recorded yet, fill them in: " + "; ".join(unrecorded))
        return {"pin_digests": digests}
    return Stage("pins", fn, "sha256 of idea 79's compiled files and the imported files of other ideas")


def build_stage() -> Stage:
    def fn(ctx: Context):
        log = ctx.stage_dir / "build_tool.log"
        proc = fc.run([BUILD_BAT], log=log, ok_codes=(0, 2))
        if proc.returncode == 2:
            tail = log.read_text(encoding="utf-8").strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat; the flow cannot run without it")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, ctx.stage_dir / "self_check.log")}
    return Stage("build", guarded(fn), "cpp/build_tool.bat (toolchain missing = INCOMPLETE), then the tool's --self-check")


def inputs_stage() -> Stage:
    def fn(ctx: Context):
        state_path, verdict_path = IDEA79_ROOT / "state.json", IDEA79_ROOT / "verdict.json"
        if not (state_path.is_file() and verdict_path.is_file()):
            raise Incomplete(f"idea 89's full run is not on disk ({CFG['source_output']} lacks state.json or verdict.json); "
                             "this flow needs its gated meshes and masks. Run idea 89 first.")
        verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
        if verdict.get("mode") != "full" or verdict.get("verdict") not in ("PASS", "FAIL"):
            raise Incomplete(f"idea 89's verdict is {verdict.get('verdict')!r} in mode {verdict.get('mode')!r}; a full "
                             "PASS or FAIL is needed (its masks are what this flow reads)")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("prepare", "train", "measure") if s not in stages]
        if missing:
            raise Incomplete(f"idea 89's state.json lacks the stages {missing}")
        prep = stages["prepare"]["outputs"]
        trained = stages["train"]["outputs"]["trained"]
        demoted = stages["measure"]["outputs"]["demoted"]
        cfg79 = json.loads(IDEA79_CONFIG.read_text(encoding="utf-8"))
        mismatch = G.config_mismatches(CFG, cfg79, G.GEOMETRY_KEYS)
        if mismatch:
            raise fc.StepFailed("configs/gpu.json does not match idea 79's buckets.json: " + "; ".join(mismatch))
        open_meshes = [m for m in prep["gated"] if m not in demoted]
        if ctx.mode == "full" and len(open_meshes) < int(CFG["min_meshes"]):
            raise Incomplete(f"{len(open_meshes)} gated meshes of idea 89 are not demoted, fewer than min_meshes "
                             f"{CFG['min_meshes']}; the run is INCOMPLETE")
        order = sorted(open_meshes, key=lambda m: (int(prep["meshes"][m]["triangles"]), m))
        if ctx.p["first_only"]:
            order = order[:1]
        if not order:
            raise Incomplete("idea 89 has no gated mesh that is not demoted")
        meshes: Dict[str, Any] = {}
        used_masks: set = set()
        for mesh in order:
            info = prep["meshes"][mesh]
            masks: Dict[str, str] = {}
            for s in ctx.p["seeds"]:
                rec = trained.get(mesh, {}).get(str(s))
                if rec is None:
                    raise Incomplete(f"{mesh}: idea 89 has no mask for seed {s}")
                path = IDEA79_ROOT / rec["mask"]
                if not path.is_file():
                    raise Incomplete(f"{mesh}: idea 89's mask {path} is missing")
                masks[str(s)] = str(path)
                used_masks.add(rec["mask"])
            data = MS.load_mesh(mesh)
            cap_far = G.far_rows(data.cap_rows, data.shell_id, CFG["far_shell_indices"])
            if cap_far.size == 0:
                raise Incomplete(f"{mesh}: no cap view lies at the far shells")
            meshes[mesh] = {"triangles": int(info["triangles"]), "fovy": float(info["fovy"]),
                            "rig_centre": [float(v) for v in info["rig_centre"]],
                            "distances": [float(v) for v in info["distances"]],
                            "mesh_args": [str(a) for a in mesh_args(mesh)], "masks": masks,
                            "poses": str(MS.PANEL_DIR / mesh / "poses.csv"),
                            "cap_far_rows": [int(v) for v in cap_far],
                            "direction_id": [int(v) for v in np.asarray(data.direction_id)[cap_far]],
                            "closed_share": float(info["closed_share"])}
            print(f"  {mesh}: {info['triangles']} triangles, {len(cap_far)} far cap views, seeds {sorted(masks)}")
        ctx.metrics["meshes_selected"] = len(order)
        # The masks are idea 89's network outputs: their provenance (mask, ONNX and dataset hashes) travels into this
        # verdict, because the gate is model-scored.
        provenance = [p for p in stages["train"]["outputs"].get("prediction_provenance", [])
                      if p.get("csv") in used_masks]
        if not provenance:
            raise Incomplete("idea 89's state.json records no prediction provenance for the masks used here")
        return {"meshes": meshes, "order": order, "gated": list(prep["gated"]), "demoted": demoted,
                "prediction_provenance": provenance,
                "source": {"verdict": verdict["verdict"], "root": CFG["source_output"]}}
    return Stage("inputs", guarded(fn), "idea 89's full verdict, state and masks; gated meshes minus demoted; far cap views")


def draw_stage() -> Stage:
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            drawn[mesh] = draw_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.stage_dir / mesh, no_discrete=False)
            print(f"  {mesh}: drawn on the discrete GPU, {drawn[mesh]['views']} views, "
                  f"{drawn[mesh]['full_views']} served by the full mesh")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per gated mesh, cheapest first: the tool on the RTX 3080, header and rows checked")


def draw_igpu_stage() -> Stage:
    def fn(ctx: Context):
        done: Dict[str, Any] = {}
        failed: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            try:
                done[mesh] = draw_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.stage_dir / mesh, no_discrete=True)
            except (fc.StepFailed, ValueError) as exc:  # reported only: never blocks the verdict
                failed[mesh] = str(exc)
                print(f"  {mesh}: iGPU draw NOT MEASURED: {exc}")
                # The one build compiles the discrete-GPU exports in, so --no-discrete draws on the RTX 3080 again: one
                # such refusal holds for every mesh, and drawing the rest would only double the run (audit, round 37).
                if "--no-discrete run" in str(exc):
                    for rest in ctx.out["order"][ctx.out["order"].index(mesh) + 1:]:
                        failed[rest] = f"not drawn: {exc}"
                    break
        return {"igpu": done, "igpu_failed": failed}
    return Stage("draw_igpu", fn, "the same with --no-discrete (Radeon iGPU): reported only, a failure is flagged")


def score_mesh(mesh: str, rows: List[Dict[str, Any]], uploads: List[Dict[str, Any]], views: List[int],
               directions: np.ndarray, seeds: List[int], half_max: float, ratio_max: float) -> Dict[str, Any]:
    full = G.series(rows, "full", views)
    full_b = G.series(rows, "full_b", views)
    backface = G.series(rows, "backface", views)
    per_seed: List[Dict[str, Any]] = []
    for s in seeds:
        net = G.series(rows, G.net_arm(s), views)
        vs_back = ci(net, backface, directions)
        vs_full = ci(net, full, directions)
        per_seed.append({"seed": s, "ratio_vs_backface": vs_back["ratio"], "ci_lower_vs_backface": vs_back["ci_lower"],
                         "ci_upper_vs_backface": vs_back["ci_upper"], "ratio_vs_full": vs_full["ratio"],
                         "ci_upper_vs_full": vs_full["ci_upper"]})
    gate = G.worst_of_seeds(per_seed, ROW_KEYS)
    control = ci(full_b, full, directions)
    label = f"{mesh} (full copies)"
    control_problems = [p for p in (T.aa_problem(label, control["ci_lower"], control["ci_upper"], half_max),
                                    R.aa_ratio_problem(label, control["ratio"], ratio_max)) if p]
    kept = {arm: float(np.mean([r["kept_triangles"] for r in rows if r["arm"] == arm]))
            for arm in G.arm_names(seeds)}
    upload = {}
    for arm in G.arm_names(seeds):
        own = [u for u in uploads if u["arm"] == arm]
        upload[arm] = {"entries": len(own), "mean_upload_ns": float(np.mean([u["upload_ns"] for u in own])) if own else None}
    entries = G.view_entries(rows, views)
    return {"mesh": mesh, "gate": gate, "per_seed": per_seed,
            "backface_vs_full": ci(backface, full, directions),
            "control": control, "control_problems": control_problems,
            "kept_triangles": kept, "upload": upload, "views": len(views),
            "full_served_views": sum(1 for e in entries.values() if e == -1)}


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        scores: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info, draw = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh]
            _, rows = G.read_draw_csv(ctx.root / draw["draw"])
            _, uploads = G.read_upload_csv(ctx.root / draw["upload"])
            directions = np.asarray(info["direction_id"], np.int64)
            s = score_mesh(mesh, rows, uploads, info["cap_far_rows"], directions, seeds, half, limit)
            igpu_rows = None
            if mesh in ctx.out["igpu"]:
                _, igpu_rows = G.read_draw_csv(ctx.root / ctx.out["igpu"][mesh]["draw"])
            if igpu_rows is not None:
                try:
                    reported = score_mesh(mesh, igpu_rows, [], info["cap_far_rows"], directions, seeds, half, limit)
                    s["igpu"] = {"gate": reported["gate"], "per_seed": reported["per_seed"],
                                 "backface_vs_full": reported["backface_vs_full"], "control": reported["control"],
                                 "error": ""}
                except (ValueError, fc.StepFailed) as exc:
                    s["igpu"] = {"error": str(exc)}
            else:
                s["igpu"] = {"error": ctx.out["igpu_failed"].get(mesh, "not drawn")}
            scores[mesh] = s
            for key in ROW_KEYS:
                ctx.metrics[f"{key}_{mesh}"] = round(float(s["gate"][key]), 9)
            ctx.metrics[f"aa_full_ratio_{mesh}"] = round(float(s["control"]["ratio"]), 9)
            ctx.metrics[f"aa_full_half_width_{mesh}"] = round(float(s["control"]["half_width"]), 9)
            print(f"  {mesh}: worst-seed ratio vs back-face {_f(s['gate']['ratio_vs_backface'])}, "
                  f"CI upper {_f(s['gate']['ci_upper_vs_backface'])}, A/A {_f(s['control']['ratio'])}")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; an A/A control that fails says nothing about the arms and blocks.
        problems = [p for s in scores.values() for p in s["control_problems"]]
        if problems:
            raise Incomplete("A/A control failed (BLOCKED): " + "; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", guarded(fn), "net/back-face ratios and CIs, worst of the seeds, the A/A control, reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        order = list(ctx.out["order"])
        rows = [G.gate_row(m, scores[m]["gate"]) for m in order]
        expected = max(len(order), int(CFG["min_meshes"])) if ctx.mode == "full" else int(ctx.p["expected_units"])
        result = GATE_SPEC.evaluate(rows, expected=expected)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} meshes pass ({result.detail}).", "",
                 "Ratios are kept mesh / back-face kept mesh on the same cap views; below 1 is better. Each criterion "
                 "is the worst of the seeds.", "",
                 "| mesh | triangles | net/back-face (worst seed) | CI upper | A/A full copies ratio | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---|"]
        for m in order:
            s = scores[m]
            status = "pass" if GATE_SPEC.unit_passes(G.gate_row(m, s["gate"])) else "fail"
            lines.append(f"| {m} | {ctx.out['meshes'][m]['triangles']} | {_f(s['gate']['ratio_vs_backface'])} | "
                         f"{_f(s['gate']['ci_upper_vs_backface'])} | {_f(s['control']['ratio'])} | "
                         f"{100.0 * s['control']['half_width']:.3f} % | {status} |")
        lines += ["", "## Per seed, reported with the gate", "",
                  "| mesh | seed | net/back-face | CI upper | net/full | CI upper | back-face/full |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for m in order:
            s = scores[m]
            for x in s["per_seed"]:
                lines.append(f"| {m} | {x['seed']} | {_f(x['ratio_vs_backface'])} | {_f(x['ci_upper_vs_backface'])} | "
                             f"{_f(x['ratio_vs_full'])} | {_f(x['ci_upper_vs_full'])} | "
                             f"{_f(s['backface_vs_full']['ratio'])} |")
        lines += ["", "## Kept triangles, upload and views (reported, not gated)", "",
                  "| mesh | arm | mean kept triangles per view | entries uploaded | mean upload ns | views served by the full mesh |",
                  "|---|---|---:|---:|---:|---:|"]
        for m in order:
            s = scores[m]
            for arm, kept in s["kept_triangles"].items():
                up = s["upload"][arm]
                lines.append(f"| {m} | {arm} | {kept:.1f} | {up['entries']} | {_f(up['mean_upload_ns'])} | "
                             f"{s['full_served_views']} of {s['views']} |")
        lines += ["", "## Radeon iGPU (reported, not gated; --no-discrete)", "",
                  "| mesh | net/back-face (worst seed) | CI upper | A/A full copies ratio | note |", "|---|---:|---:|---:|---|"]
        for m in order:
            ig = scores[m]["igpu"]
            if ig.get("error"):
                lines.append(f"| {m} | n/a | n/a | n/a | not measured: {ig['error']} |")
            else:
                renderer = ctx.out["igpu"].get(m, {}).get("header", {}).get("renderer", "unknown")
                lines.append(f"| {m} | {_f(ig['gate']['ratio_vs_backface'])} | {_f(ig['gate']['ci_upper_vs_backface'])} | "
                             f"{_f(ig['control']['ratio'])} | measured on {renderer} |")
        lines += ["", "## What this does not say", "",
                  "- Vertex and triangle load with the default material and a fixed 1024 x 1024 target, on one laptop and "
                  "one GPU model. The shader and the fill rate are not measured.",
                  "- The masks are idea 89's trained network's (idea 79's recipe); their own gate is idea 89's verdict, and this flow reads it "
                  "but does not decide it.",
                  "- Cap views at shells 2, 4 and 8 only; the near shells served by the fallback are not drawn here.",
                  "- Quick runs measure the cheapest gated mesh with one seed and 5 timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), first_only=False),
    # Full: every gated mesh of idea 89 that is not demoted, all three seeds, 50 timed rounds.
    full=dict(repeats=int(CFG["repeats"]), seeds=list(CFG["seeds"]), expected_units=None),
    # Quick: the cheapest gated mesh, one seed, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(repeats=int(CFG["quick_repeats"]), seeds=list(CFG["quick_seeds"]), first_only=True, expected_units=1),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[pins_stage(), build_stage(), inputs_stage(), draw_stage(), draw_igpu_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
