"""
Idea 91 - idea 89's culled buckets over tinybvh's BVH8_CPU: the CPU traversal time of the kept mesh of idea 89's network
arm against one BVH8_CPU over the full mesh, on idea 89's held-out far cap views, with the exact back-face kept mesh and
the A/A control reported. Plan: .ignore/implementation/plan_culled_buckets_wide_tree.md.

Every mesh comes from idea 89's full run (its state.json, verdict.json, 09_score/scores.json and masks), read the way
idea 87 reads it. The tool is idea 87's tool with the drawing replaced by CPU traversal (cpp/, built by cpp/build_tool.bat).

    pins       sha256 of idea 79's compiled files, the imported files of other ideas and the tool (checked after the
               build); an empty pin ends the run INCOMPLETE naming the file
    build      cpp/build_tool.bat (exit 2 = toolchain missing, INCOMPLETE), the tool's pin, then --self-check
    inputs     idea 89's full verdict, state and scores; the gated meshes (35 in full; a demoted one is a row that fails);
               per timed mesh the rig, fovy, the three seeds' masks, the far cap rows, direction ids and hole shares
    time       per timed mesh, cheapest first: the tool; header, rows and the full8 correctness check (round 33)
    score      per timed mesh: net8 / full8 per seed with the whole-direction CI; worst seed; A/A full8_b / full8;
               back8 / full8 reported
    summary    the hole limit first (every mesh, strict reading), then the headline GateSpec (at least 31 of 35),
               gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import functools
import hashlib
import json
import math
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
# Appended, not inserted: these folders hold other ideas' run_flow.py files, and this idea's own modules must win.
# gpu_core (idea 87) and wide_core (idea 86) are pure rules, imported by name.
for _p in (_playground / "81_root_bvh_time_wider" / "scripts", _playground / "87_gpu_draw_culled_buckets" / "scripts",
           _playground / "86_wide_bvh_cpu" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import culled_core as C  # noqa: E402  (this idea's pure rules)
import gpu_core as G  # noqa: E402  (idea 87's pure rules, pinned: config_mismatches, pins, disk, far rows, series)
import wide_core as W  # noqa: E402  (idea 86's pure rules, pinned: read_header, rays_problem, view_rows_text)
import sweep_core as S  # noqa: E402  (idea 81, pinned; loads idea 80's and idea 78's flows by path; gives idea 73's bar_core)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

T, R, K, BAR = S.T, S.R, S.K, S.BAR

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "culled.json").read_text(encoding="utf-8"))
TOOL_REL = CFG["tool"]
TOOL = fc.REPO / TOOL_REL
BUILD_BAT = IDEA / "cpp" / "build_tool.bat"
# Idea 89's full run (owner round 37): its meshes, prepare outputs, masks and hole shares.
IDEA89_ROOT = fc.REPO / CFG["source_output"]
IDEA79_CONFIG = fc.REPO / "playground" / "79_view_culled_imposter_buckets" / "configs" / "buckets.json"
# Idea 89's mesh adapter (idea 73 bar_core's interface over idea 72's and the Objaverse meshes), loaded by path, pinned.
MS = S.load_by_path("idea89_closed_source", fc.REPO / CFG["mesh_adapter"])
_TABLE = json.loads((fc.REPO / CFG["mesh_table"]).read_text(encoding="utf-8"))["meshes"]
PANEL = json.loads((fc.REPO / CFG["mesh_config"]).read_text(encoding="utf-8"))
PANEL["meshes"].update({n: {"path": e["path"], "sha256": e["sha256"]} for n, e in _TABLE.items()})

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan).
GATE = ("for at least 31 of idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance "
        "shells 2, 4 and 8), taking the worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea "
        "89's network-arm kept triangles of each view's entry / pooled median traversal time of a tinybvh BVH8_CPU over "
        "the full mesh < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced "
        "from its own tree object and two arms of one tree never timed back to back; idea 89's 10 % hole limit (the "
        "worst-view hole share of the network arm, recorded by idea 89) must hold on every mesh. An A/A control of two "
        "separately built full-mesh BVH8_CPU trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % "
        "of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.")
DECLARED = ("Gate declared by the owner (round 41, 2026-11-11) before any code or run "
            "(plan_culled_buckets_wide_tree.md section 2)")
HOLE_LIMIT = float(CFG["hole_limit"])
SEEDS_ALL = [int(s) for s in CFG["seeds"]]

ROW_KEYS = ("ratio_vs_full8", "ci_upper_vs_full8")
# The headline. Its quantifier phrase is the plan's words through "gated meshes", verbatim (gate_spec checks this).
# The unit is "meshes", not "mesh": gate_spec's consistency check needs the unit word to appear in the quoted phrase.
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=int(CFG["at_least"]), unit="meshes",
    criteria=(Criterion("ratio_vs_full8", "<", 1.0), Criterion("ci_upper_vs_full8", "<", 1.0)),
    quantifier_phrase="for at least 31 of idea 89's 35 gated meshes",
    min_units=int(CFG["expected_units"]), model_scored=True,
    baseline="one BVH8_CPU over the full mesh (ratio_vs_full8), traversed in the same rounds on the same cap views, "
             "the worst of 3 seeds, with the network arm's tree and the full mesh's never timed back to back",
    notes="median traversal time per view from the tool's own timer on one thread; pooled ratio over whole-direction "
          "bootstrap CI; each criterion is the worst of the 3 seeds; idea 89's network masks, with provenance; the A/A "
          "control (two full-mesh trees) must be narrow and unbiased on every mesh; the hole limit is checked on every "
          "mesh first (summary stage, HOLE_SPEC); back8 and the per-seed figures are reported, never gated")
# The hole limit, read strictly: every mesh (owner round 40). Decided alone, then combined with the headline.
HOLE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("worst_view_hole_share", "<=", HOLE_LIMIT),),
    quantifier_phrase="must hold on every mesh", min_units=int(CFG["expected_units"]), model_scored=True,
    notes="idea 89's recorded worst-view hole share of the network arm, worst of the seeds; recorded, not remeasured")
# The other reading (reported only): a mesh over the hole limit is one failing unit of the 35.
OTHER_SPEC = GateSpec(
    quantifier="at_least", at_least=int(CFG["at_least"]), unit="meshes",
    criteria=(Criterion("ratio_vs_full8", "<", 1.0), Criterion("ci_upper_vs_full8", "<", 1.0),
              Criterion("worst_view_hole_share", "<=", HOLE_LIMIT)),
    quantifier_phrase="for at least 31 of idea 89's 35 gated meshes", min_units=int(CFG["expected_units"]),
    model_scored=True, notes="reported beside the strict decision: a mesh over the hole limit fails its own unit")


# -- helpers --------------------------------------------------------------------------------------------------------

def guarded(fn):
    """A ValueError from a pure rule (culled_core, gpu_core, the CSV readers) ends the stage as StepFailed."""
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
    return f"{v:.4f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


def mesh_args(mesh: str) -> List[Any]:
    """[] for the bunny (the tool's own SHA-checked default); else ["--mesh", path] after the sha256 check."""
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


def ci(num: np.ndarray, den: np.ndarray, directions: np.ndarray) -> Dict[str, float]:
    """Pooled ratio sum(num) / sum(den) and its percentile CI over whole directions (idea 56's bootstrap, idea 72's CI
    settings: 10000 resamples, seed 20261109, level 0.95)."""
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)
    point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
    return {"ratio": float(point), "ci_lower": float(lower), "ci_upper": float(upper),
            "half_width": T.half_width(float(lower), float(upper))}


def score_mesh(mesh: str, rows: List[Dict[str, Any]], views: List[int], directions: np.ndarray, seeds: List[int],
               half_max: float, ratio_max: float) -> Dict[str, Any]:
    full8 = G.series(rows, "full8", views)
    full8_b = G.series(rows, "full8_b", views)
    back8 = G.series(rows, "back8", views)
    per_seed: List[Dict[str, Any]] = []
    for s in seeds:
        net = G.series(rows, C.net_arm(s), views)
        vs_full = ci(net, full8, directions)
        vs_back = ci(net, back8, directions)
        per_seed.append({"seed": s, "ratio_vs_full8": vs_full["ratio"], "ci_lower_vs_full8": vs_full["ci_lower"],
                         "ci_upper_vs_full8": vs_full["ci_upper"], "ratio_vs_back8": vs_back["ratio"],
                         "ci_upper_vs_back8": vs_back["ci_upper"]})
    gate = G.worst_of_seeds(per_seed, ROW_KEYS)          # worst seed: the highest ratio and the highest CI upper
    control = ci(full8_b, full8, directions)
    label = f"{mesh} (full copies)"
    control_problems = [p for p in (T.aa_problem(label, control["ci_lower"], control["ci_upper"], half_max),
                                    R.aa_ratio_problem(label, control["ratio"], ratio_max)) if p]
    kept = {arm: float(np.mean([r["kept_triangles"] for r in rows if r["arm"] == arm])) for arm in C.arm_names(seeds)}
    hits = {arm: int(sum(r["hits"] for r in rows if r["arm"] == arm)) for arm in C.arm_names(seeds)}
    entries = G.view_entries(rows, views)
    return {"mesh": mesh, "gate": gate, "per_seed": per_seed, "back8_vs_full8": ci(back8, full8, directions),
            "control": control, "control_problems": control_problems, "kept_triangles": kept, "hits": hits,
            "views": len(views), "full_served_views": sum(1 for e in entries.values() if e == -1)}


# -- stages ---------------------------------------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        # The tool's own pin is checked after the build (it does not exist before it): see build_stage.
        pins = {k: v for k, v in CFG["pins"].items() if k != TOOL_REL}
        unrecorded, wrong, digests = G.pin_problems(pins, fc.REPO)
        if wrong:
            raise fc.StepFailed("configs/culled.json pins: files do not match their pins: " + "; ".join(wrong))
        if unrecorded:
            raise Incomplete("configs/culled.json pins: not recorded yet, fill them in: " + "; ".join(unrecorded))
        return {"pin_digests": digests}
    return Stage("pins", fn, "sha256 of idea 79's compiled files, idea 86's and idea 87's imported files, idea 89's adapter")


def build_stage() -> Stage:
    def fn(ctx: Context):
        log = ctx.stage_dir / "build_tool.log"
        proc = fc.run([BUILD_BAT], log=log, ok_codes=(0, 2))
        if proc.returncode == 2:
            tail = log.read_text(encoding="utf-8").strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat; the flow cannot run without it")
        unrecorded, wrong, digests = G.pin_problems({TOOL_REL: CFG["pins"].get(TOOL_REL, "")}, fc.REPO)
        if wrong:
            raise fc.StepFailed("the tool does not match its pin: " + "; ".join(wrong))
        if unrecorded:
            raise Incomplete("the tool's pin is not recorded yet, fill it in: " + "; ".join(unrecorded))
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        return {"tool": TOOL_REL, "tool_sha256": digests[TOOL_REL],
                "self_check_log": _rel(ctx, ctx.stage_dir / "self_check.log")}
    return Stage("build", guarded(fn), "cpp/build_tool.bat (toolchain missing = INCOMPLETE), the tool's pin, then --self-check")


GEOMETRY_CHECK = C.GEOMETRY_CHECK


def inputs_stage() -> Stage:
    def fn(ctx: Context):
        state_path, verdict_path = IDEA89_ROOT / "state.json", IDEA89_ROOT / "verdict.json"
        scores_path = IDEA89_ROOT / "09_score" / "scores.json"
        if not (state_path.is_file() and verdict_path.is_file() and scores_path.is_file()):
            raise Incomplete(f"idea 89's full run is not on disk ({CFG['source_output']} lacks state.json, verdict.json "
                             "or 09_score/scores.json); this flow needs its gated meshes, masks and hole shares. Run idea 89 first.")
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
        demoted = list(stages["measure"]["outputs"]["demoted"])
        cfg79 = json.loads(IDEA79_CONFIG.read_text(encoding="utf-8"))
        mismatch = G.config_mismatches(CFG, cfg79, GEOMETRY_CHECK)
        if mismatch:
            raise fc.StepFailed("configs/culled.json does not match idea 79's buckets.json: " + "; ".join(mismatch))
        # The gate's 35 units are idea 89's gated meshes that are not demoted (idea 89's own verdict counts those 35;
        # its demoted meshes are treated as open and reported beside its gate). Audit S0.
        open_meshes = [m for m in prep["gated"] if m not in demoted]
        if ctx.mode == "full" and len(open_meshes) != int(CFG["expected_units"]):
            raise Incomplete(f"idea 89 has {len(open_meshes)} gated meshes that are not demoted; this gate counts "
                             f"{CFG['expected_units']}, so the run is INCOMPLETE")
        gated = list(open_meshes)
        recorded = json.loads(scores_path.read_text(encoding="utf-8"))["gated"]
        holes = {m: C.hole_shares(recorded.get(m, {}).get("per_seed", [])) for m in gated}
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
                path = IDEA89_ROOT / rec["mask"]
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
                            "holes": holes[mesh], "closed_share": float(info["closed_share"])}
            print(f"  {mesh}: {info['triangles']} triangles, {len(cap_far)} far cap views, seeds {sorted(masks)}")
        ctx.metrics["meshes_selected"] = len(order)
        # The masks are idea 89's network outputs: their provenance travels into this verdict (the gate is model-scored).
        provenance = [p for p in stages["train"]["outputs"].get("prediction_provenance", [])
                      if p.get("csv") in used_masks]
        if not provenance:
            raise Incomplete("idea 89's state.json records no prediction provenance for the masks used here")
        return {"meshes": meshes, "order": order, "gated": gated, "demoted": demoted, "holes": holes,
                "prediction_provenance": provenance,
                "source": {"verdict": verdict["verdict"], "root": CFG["source_output"]}}
    return Stage("inputs", guarded(fn), "idea 89's full verdict, state, scores and masks; gated meshes; far cap views")


def time_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            views = info["cap_far_rows"]
            rows_file = folder / "view_rows.txt"
            rows_file.write_text(W.view_rows_text(views), encoding="utf-8")
            prefix = folder / "run"
            arms: List[str] = ["--arm", "back8=backface"]
            for s in ctx.p["seeds"]:
                arms += ["--arm", f"{C.net_arm(s)}=net:{info['masks'][str(s)]}"]
            args = [TOOL, *info["mesh_args"],
                    *C.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                                      directions=CFG["directions"], max_group=CFG["max_group"], margin=CFG["margin"],
                                      poses=info["poses"], view_rows=rows_file, out=prefix, rays=CFG["rays"],
                                      fovy=info["fovy"], bucket=CFG["bucket"], bins=CFG["bins"], ct=CFG["ct"],
                                      ci=CFG["ci"], warmup=ctx.p["warmup"], repeats=ctx.p["repeats"],
                                      order_seed=CFG["order_seed"], arms=arms, allow_battery=CFG["allow_battery"])]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            time_csv, trees_csv, check_csv = (Path(f"{prefix}_time.csv"), Path(f"{prefix}_trees.csv"),
                                              Path(f"{prefix}_check.csv"))
            if not (time_csv.is_file() and trees_csv.is_file() and check_csv.is_file()):
                raise fc.StepFailed(f"{mesh}: the tool wrote no time, trees or check file (exit code {proc.returncode})")
            header = W.read_header(time_csv)
            problems = (R.header_problems(header, CFG["order_seed"]) + C.count_problems(
                header, warmup=ctx.p["warmup"], repeats=ctx.p["repeats"]))
            rays_problem = W.rays_problem(header, int(CFG["rays"]))
            if rays_problem:
                problems.append(rays_problem)
            if problems:
                raise fc.StepFailed(f"{mesh}: time.csv header: " + "; ".join(problems))
            rows = C.read_time_csv(time_csv)
            G.check_rows(rows, views, C.arm_names(ctx.p["seeds"]))
            check = C.read_check_csv(check_csv)
            problems = C.mismatch_problems(check, views, int(CFG["rays"]) ** 2)
            if problems:
                raise fc.StepFailed(f"{mesh}: correctness (round 33): " + "; ".join(problems))
            entries = G.view_entries(rows, views)
            measured[mesh] = {"dir": _rel(ctx, folder), "time": _rel(ctx, time_csv), "trees": _rel(ctx, trees_csv),
                              "check": _rel(ctx, check_csv), "views": len(views),
                              "full_served_views": sum(1 for e in entries.values() if e == -1),
                              "mismatches": sum(r["full8_mismatches"] for r in check), "rays": int(CFG["rays"])}
            print(f"  {mesh}: {len(views)} views timed, {measured[mesh]['full_served_views']} served by the full mesh")
        return {"measured": measured}
    return Stage("time", guarded(fn), "per mesh, cheapest first: the tool, header, rows and the full8 correctness check")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        scores: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info, m = ctx.out["meshes"][mesh], ctx.out["measured"][mesh]
            rows = C.read_time_csv(ctx.root / m["time"])
            directions = np.asarray(info["direction_id"], np.int64)
            s = score_mesh(mesh, rows, info["cap_far_rows"], directions, seeds, half, limit)
            scores[mesh] = s
            for key in ROW_KEYS:
                ctx.metrics[f"{key}_{mesh}"] = round(float(s["gate"][key]), 9)
            ctx.metrics[f"aa_full_ratio_{mesh}"] = round(float(s["control"]["ratio"]), 9)
            ctx.metrics[f"aa_full_half_width_{mesh}"] = round(float(s["control"]["half_width"]), 9)
            print(f"  {mesh}: worst-seed ratio vs full8 {_f(s['gate']['ratio_vs_full8'])}, CI upper "
                  f"{_f(s['gate']['ci_upper_vs_full8'])}, A/A {_f(s['control']['ratio'])}")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # Every figure is kept either way; an A/A control that fails says nothing about the arms and blocks.
        problems = [p for s in scores.values() for p in s["control_problems"]]
        if problems:
            raise Incomplete("A/A control failed (BLOCKED): " + "; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", guarded(fn), "net8 / full8 ratios and CIs, worst seed, the A/A control, reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gated = list(ctx.out["gated"])
        demoted = set(ctx.out["demoted"])
        head: List[Dict[str, Any]] = []
        hole_rows: List[Dict[str, Any]] = []
        other_rows: List[Dict[str, Any]] = []
        for m in gated:
            if m in scores:
                row = C.gate_row(m, scores[m]["gate"])
            else:  # a mesh with no score (not timed) has no ratio, so it fails its unit
                row = C.gate_row(m, {"ratio_vs_full8": math.nan, "ci_upper_vs_full8": math.nan})
            worst = C.worst_hole_share(ctx.out["holes"][m], SEEDS_ALL)
            head.append(row)
            hole_rows.append({"unit": m, "worst_view_hole_share": worst})
            other_rows.append({**row, "worst_view_hole_share": worst})
        expected = int(CFG["expected_units"])
        headline = GATE_SPEC.evaluate(head, expected=expected)
        hole = HOLE_SPEC.evaluate(hole_rows, expected=expected)
        violators = C.hole_violators({r["unit"]: r["worst_view_hole_share"] for r in hole_rows}, HOLE_LIMIT)
        final = C.combine_gate(headline, hole, violators, HOLE_LIMIT)
        other = OTHER_SPEC.evaluate(other_rows, expected=expected)
        ctx.metrics["hole_violators"] = float(len(violators))

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision (strict hole reading): {final.verdict}, {final.passed}/{final.total} meshes pass the "
                 f"headline ({final.detail}).", "",
                 f"Other reading, reported only (a mesh over the hole limit is one failing unit of {expected}): "
                 f"{other.verdict}, {other.passed} meshes pass the headline and the hole limit ({other.detail}).", "",
                 "## Hole limit first (every mesh)", "",
                 f"Meshes over the limit {HOLE_LIMIT:g} (worst seed), or not recorded: "
                 + (", ".join(violators) if violators else "none") + ".", "",
                 "| mesh | triangles | worst-seed hole share | seed 1337 | seed 2024 | seed 7 | limit | status |",
                 "|---|---:|---:|---:|---:|---:|---|---|"]
        for m in gated:
            h = ctx.out["holes"][m]
            status = "demoted" if m in demoted else ("over" if m in violators else "within")
            tri = ctx.out["meshes"][m]["triangles"] if m in ctx.out["meshes"] else "not timed"
            lines.append(f"| {m} | {tri} | {_f(C.worst_hole_share(h, SEEDS_ALL))} | {_f(h.get('1337', math.nan))} | "
                         f"{_f(h.get('2024', math.nan))} | {_f(h.get('7', math.nan))} | {HOLE_LIMIT:g} | {status} |")
        lines += ["", "## Headline (the GateSpec: at least 31 of 35 meshes)", "",
                  "Ratios are the net arm's tree over one tree of the full mesh, on the same cap views; below 1 is better. "
                  "Each criterion is the worst of the seeds.", "",
                  "| mesh | net8/full8 (worst seed) | CI upper | A/A full copies ratio | A/A half-width | back8/full8 | gate |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for m in gated:
            if m not in scores:
                lines.append(f"| {m} | n/a | n/a | n/a | n/a | n/a | fail (not timed) |")
                continue
            s = scores[m]
            status = "pass" if GATE_SPEC.unit_passes(C.gate_row(m, s["gate"])) and m not in violators else "fail"
            lines.append(f"| {m} | {_f(s['gate']['ratio_vs_full8'])} | {_f(s['gate']['ci_upper_vs_full8'])} | "
                         f"{_f(s['control']['ratio'])} | {100.0 * s['control']['half_width']:.3f} % | "
                         f"{_f(s['back8_vs_full8']['ratio'])} | {status} |")
        lines += ["", "## Per seed, reported with the gate", "",
                  "| mesh | seed | net8/full8 | CI upper | net8/back8 | CI upper | back8/full8 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for m in gated:
            if m not in scores:
                continue
            s = scores[m]
            for x in s["per_seed"]:
                lines.append(f"| {m} | {x['seed']} | {_f(x['ratio_vs_full8'])} | {_f(x['ci_upper_vs_full8'])} | "
                             f"{_f(x['ratio_vs_back8'])} | {_f(x['ci_upper_vs_back8'])} | "
                             f"{_f(s['back8_vs_full8']['ratio'])} |")
        lines += ["", "## Kept triangles, hits, trees and views (reported, not gated)", "",
                  "| mesh | arm | mean kept triangles per view | hits (all views) | trees built: count, bytes, build ms | "
                  "views served by the full mesh |", "|---|---|---:|---:|---|---:|"]
        for m in gated:
            if m not in scores:
                continue
            s = scores[m]
            trees = C.read_trees_csv(ctx.root / ctx.out["measured"][m]["trees"])
            built = [t for t in trees if t["build_ns"] is not None]
            tree_cell = (f"{len(trees)}, {sum(t['bytes'] for t in trees)} B, "
                         f"{sum(t['build_ns'] for t in built) / 1.0e6:.1f}" if built else f"{len(trees)}, n/a, n/a")
            for arm, kept in s["kept_triangles"].items():
                lines.append(f"| {m} | {arm} | {kept:.1f} | {s['hits'][arm]} | {tree_cell} | "
                             f"{s['full_served_views']} of {s['views']} |")
        lines += ["", "## What this does not say", "",
                  "- One laptop, one thread, traversal only. Trees are prebuilt; builds are outside every timed loop.",
                  "- A renderer would switch trees as the camera moves; the switching cost is not measured here.",
                  "- The hole shares are idea 89's record, not remeasured. The masks are idea 89's network's.",
                  "- Cap views at shells 2, 4 and 8 only.",
                  "- Quick runs measure the cheapest mesh with one seed and 5 timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if ctx.mode == "quick":
            raise Incomplete("quick run: wiring only, the gate is not decided (gate_summary.md written)")
        return ctx.decide_gate(final, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "hole limit (every mesh), the headline GateSpec, gate_summary.md, the decision")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), first_only=False),
    # Full: every gated mesh of idea 89 that is not demoted, all three seeds, 50 timed rounds.
    full=dict(repeats=int(CFG["repeats"]), seeds=list(CFG["seeds"]), expected_units=int(CFG["expected_units"])),
    # Quick: the cheapest gated mesh, one seed, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(repeats=int(CFG["quick_repeats"]), seeds=list(CFG["quick_seeds"]), first_only=True, expected_units=1),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[pins_stage(), build_stage(), inputs_stage(), time_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
