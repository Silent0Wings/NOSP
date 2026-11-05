"""
Idea 45 - idea 46's selector along camera paths, with hysteresis against structure switches and an
offline dynamic-programming bound, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_per_view_selection_temporal_coherence.md

  01_paths        nosp_swap_scheduler write-path: three nominal paths -> pose CSVs; perturbed runs of each
  02_orbit_poses  nosp_datagen --dump-poses, idea 14's orbit: 1000 directions x 6 shells
  03_orbit_select nosp_structsel on the orbit -> the sidecar the selector trains on
  04_train        idea 46's selector per seed, on every orbit view -> ONNX
  05_path_select  nosp_structsel on every nominal path and every held-out set -> the sidecars schedules read
  06_tune         the hysteresis margin per seed, on the nominal paths only
  07_precheck     does the raw selector switch on at least 5 % of the held-out frames?
  08_score        raw, hysteresis and Viterbi schedules on held-out runs, looked up in the sidecars
  09_summary      gate_summary.md + PASS/FAIL (GateSpec)

Every cost is measured (rule 9): this flow writes poses and traces nothing itself. All schedules read
one sidecar per path, so one tool, the same views and rays, the same Ct and Ci. It builds no tree, so
it has none of its own to check against BruteForceIndex.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import coherence_policy as P  # noqa: E402  (first: it puts idea 46's scripts on sys.path)
import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import path_poses as PP  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_selector as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from nosp_struct_schema import read_nospstruct  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "paths.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
PATHS = tuple(CFG["paths"])
ARM = CFG["selector_arm"]
MARGINS = tuple(CFG["hysteresis_margins_logits"])
PENALTIES = tuple(CFG["penalty_multipliers"])

GATE = ("for every path: hysteresis switch count / raw selector switch count <= 0.5, "
        "and pooled hysteresis trace cost / pooled raw selector trace cost <= 1.005")

GATE_SPEC = GateSpec(
    quantifier="every", unit="path",
    criteria=(Criterion("switch_ratio", "<=", CFG["gate_max_switch_ratio"]),
              Criterion("cost_ratio", "<=", CFG["gate_max_cost_ratio"]),),
    quantifier_phrase="for every path:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # hysteresis at margin 0 is the raw selector
    baseline="the same selector with no penalty, trained by this flow, on the same held-out runs",
    notes="a path's row pools its held-out runs and every seed; thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
POOLING_NOTE = ("a path's two ratios pool its held-out runs and all seeds (implementer's reading: the gate names paths as its only unit); "
                "a path with no raw switch has nothing to remove, so its switch_ratio is NaN and it fails")
PRECHECK_NOTE = ("pre-check reading (implementer's choice): switches / frames over the held-out perturbed runs, pooled over paths and seeds, "
                 "because the gate's raw switch counts are measured there; a rate depends on the frames per path, here idea 26's")
PERTURB_NOTE = ("perturbed runs move and tilt the camera off the orbit's centred views: the selector only sees eye minus target, so the lateral "
                "offset is invisible to it and the look jitter reads as a change of direction")
PENALTY_NOTE = ("switch penalties are declared multipliers, not measured prices: nosp_structsel keeps all structures resident and records no swap "
                "or rebuild time, so they reach this table and never the gate")
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
WEIGHT_TOL = 1e-6                    # the sidecar stores them as f32
THREADS = max(1, os.cpu_count() or 1)  # the sidecar is thread-invariant, so this only changes wall time
BUCKET, DEPTH, BINS = 8, 12, 16      # idea 14's nosp_structsel flags


# -- helpers --------------------------------------------------------------------------

def _measure_sidecar(ctx: Context, poses: Any, out: Path) -> Path:
    """Generated here, not read from another idea: its outputs can go stale. --no-nosp-oracle skips
    the per-pose tree of an entrant that is never counted; the four entrants' composites and every
    winner came out identical with and without it on the 720-frame great circle (2026-11-04)."""
    exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
    out.mkdir(parents=True, exist_ok=True)
    fc.run([exe, "--poses", poses, "--out", out, "--rays", str(ctx.p["rays"]), "--threads", str(THREADS), "--bucket", str(BUCKET),
            "--depth", str(DEPTH), "--bins", str(BINS), "--ct", str(EXPECTED_CT), "--ci", str(EXPECTED_CI), "--no-nosp-oracle"],
           log=out / "structsel.log")
    sidecar = out / "structures.nospstruct"
    if not sidecar.is_file():
        raise fc.StepFailed(f"nosp_structsel wrote no sidecar at {sidecar}")
    return sidecar


def _load_pair(poses_path: str, sidecar_path: str) -> Tuple[C.Poses, C.CostTable]:
    """A pose list and its sidecar, refused unless they cover the same views at the frozen weights."""
    try:
        poses = C.read_poses(Path(poses_path))
        table = C.read_cost_table(Path(sidecar_path))
        C.pair_checked(poses, table)
    except ValueError as exc:
        raise fc.StepFailed(f"{sidecar_path}: {exc}") from exc
    if abs(table.traversal_cost - EXPECTED_CT) > WEIGHT_TOL or abs(table.intersection_cost - EXPECTED_CI) > WEIGHT_TOL:
        raise fc.StepFailed(f"{sidecar_path} measured with Ct {table.traversal_cost}, Ci {table.intersection_cost}; "
                            f"every schedule must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
    return poses, table


def _require_onnxruntime() -> None:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                         "cannot be run (rule 9: no stand-in predictions)")


def _selector(ctx: Context, seed: Any) -> C.OnnxSelector:
    """The graph that runs is the exported file, and it must name this flow's orbit sidecar."""
    onnx = Path(ctx.out["models"][str(seed)])
    if po.train_dataset_sha(onnx) != po.sha256_file(Path(ctx.out["orbit_sidecar"])):
        raise fc.StepFailed(f"{onnx} was not trained on {ctx.out['orbit_sidecar']}")
    return C.OnnxSelector(onnx)


def _logits(selector: Any, poses: C.Poses, table: C.CostTable) -> np.ndarray:
    logits = np.asarray(selector(C.encode_poses(poses)))
    if logits.shape != table.costs.shape or not np.all(np.isfinite(logits)):
        raise fc.StepFailed(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    return logits


def gate_rows(results: Mapping[str, Mapping[str, Any]], paths: Sequence[str]) -> List[Dict[str, Any]]:
    """One row per path, pooling its runs and seeds. A path with no raw switch has measured nothing
    this idea can remove, and a NaN fails its criterion."""
    rows = []
    for path in paths:
        by_seed = results[path]["seeds"].values()
        raw_switches = sum(u["raw_switches"] for u in by_seed)
        raw_cost = _mean([u["raw_cost"] for u in by_seed])
        rows.append({"unit": path,
                     "switch_ratio": P.ratio(float(sum(u["hysteresis_switches"] for u in by_seed)), float(raw_switches)),
                     "cost_ratio": P.ratio(_mean([u["hysteresis_cost"] for u in by_seed]), raw_cost)})
    return rows


def precheck_rate(rates: Mapping[str, Mapping[str, Any]], paths: Sequence[str]) -> float:
    """Raw switches over frames on the held-out runs, pooled over paths and seeds."""
    switched = sum(s for path in paths for s in rates[path]["switches"].values())
    frames = sum(rates[path]["frames"] * len(rates[path]["switches"]) for path in paths)
    return switched / frames if frames > 0 else math.nan


def _mean(values: Sequence[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else math.nan


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(value, digits)


def _fmt(value: Any, digits: int = 5) -> str:
    return "n/a" if value is None or not math.isfinite(value) else f"{value:.{digits}f}"


def _write_choices(path: Path, table: C.CostTable, offsets: Sequence[int], raw: np.ndarray, kept: np.ndarray, *, onnx: Path, model_sha: str,
                   train_sha: str, eval_sha: str) -> po.PredictionProvenance:
    """Both schedules per frame, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_schedule v1", "# mode=structure_schedule", f"# train_dataset_sha256={train_sha}",
             f"# eval_dataset_sha256={eval_sha}", f"# model_sha256={model_sha}", "viewId,run,rawEntrant,hysteresisEntrant,rawCost,hysteresisCost"]
    raw_costs, kept_costs = P.chosen_costs(table.costs, raw), P.chosen_costs(table.costs, kept)
    for run, (a, b) in enumerate(zip(offsets, offsets[1:])):
        for view in range(a, b):
            lines.append(f"{view},{run},{table.entrants[int(raw[view])]},{table.entrants[int(kept[view])]},{raw_costs[view]:.17g},{kept_costs[view]:.17g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_schedule", rows=len(raw),
                                   model_sha256=model_sha, train_dataset_sha256=train_sha, eval_dataset_sha256=eval_sha)


# -- stages -----------------------------------------------------------------------------

def paths_stage() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_swap_scheduler.exe", "nosp_swap_scheduler write-path (idea 26's path tool)")
        out = ctx.stage_dir
        nominal, heldout, offsets = {}, {}, {}
        for kind in PATHS:
            csv_path = out / f"nominal_{kind}.csv"
            fc.run([exe, "write-path", "--kind", kind, "--mesh", CFG["mesh"], "--frames", str(ctx.p["frames"]), "--out", csv_path],
                   log=out / f"write_{kind}.log")
            if not csv_path.is_file():
                raise fc.StepFailed(f"nosp_swap_scheduler wrote no pose list at {csv_path}")
            nominal[kind] = str(csv_path)
        base = int(CFG["heldout_seed_base"])
        seeds = [base + i for i in range(int(ctx.p["heldout_runs"]))]
        try:
            radius = PP.mesh_radius_from_nominal(PP.read_path_poses(Path(nominal[PATHS[0]])), CFG["orbit_fit_margin"])
            for kind in PATHS:
                path = PP.read_path_poses(Path(nominal[kind]))
                joined, offsets[kind] = PP.concat_runs([PP.perturb_path(path, radius, seed, CFG["perturbation"]) for seed in seeds])
                heldout[kind] = str(out / f"heldout_{kind}.csv")
                PP.write_poses_csv(Path(heldout[kind]), joined, f"perturbed runs of {kind}, seeds {seeds[0]}..{seeds[-1]}, mesh radius {radius:.9g}")
                ctx.metrics[f"heldout_frames_{kind}"] = len(joined)
        except ValueError as exc:
            raise fc.StepFailed(str(exc)) from exc
        return {"nominal_poses": nominal, "heldout_poses": heldout, "heldout_offsets": offsets, "mesh_radius": radius, "heldout_seeds": seeds}
    return Stage("paths", fn, "nosp_swap_scheduler write-path + perturbed runs, three paths as pose CSVs")


def orbit_poses_stage() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
        p = ctx.p
        poses = ctx.stage_dir / "poses.csv"
        fc.run([exe, "--dump-poses", poses, "--views", str(p["views"]), "--radius-scales", p["shells"],
                "--seed", str(p["datagen_seed"])], log=ctx.stage_dir / "dump_poses.log")
        if not poses.is_file():
            raise fc.StepFailed(f"nosp_datagen wrote no pose list at {poses}")
        count, want = len(C.read_poses(poses).view_ids), int(p["views"]) * len(p["shells"].split(","))
        if count != want:
            raise fc.StepFailed(f"pose list has {count} poses, expected {want}")
        ctx.metrics["orbit_poses"] = count
        return {"orbit_poses": str(poses)}
    return Stage("orbit_poses", fn, "nosp_datagen --dump-poses, idea 14's orbit (1000 x 6 shells full)")


def orbit_select_stage() -> Stage:
    def fn(ctx: Context):
        side = _measure_sidecar(ctx, ctx.out["orbit_poses"], ctx.stage_dir)
        _, table = _load_pair(ctx.out["orbit_poses"], str(side))
        ctx.metrics["orbit_view_dependence_index"] = round(table.view_dependence_index, 4)
        _finite_metric(ctx, "orbit_oracle_gain_pct", table.oracle_gain_pct, 3)
        return {"orbit_sidecar": str(side)}
    return Stage("orbit_select", fn, "nosp_structsel: every entrant per orbit pose -> the sidecar the selector trains on")


def train_models() -> Stage:
    def fn(ctx: Context):
        if C.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        poses, table = _load_pair(ctx.out["orbit_poses"], ctx.out["orbit_sidecar"])
        encoded = C.encode_poses(poses)
        rows = np.arange(len(poses.view_ids))
        models: Dict[str, str] = {}
        for seed in ctx.p["seeds"]:
            info = TR.train_arm(ARM, encoded, table, rows, seed=seed, epochs=ctx.p["epochs"], cfg=CFG,
                                out_dir=ctx.stage_dir / f"seed{seed}", sidecar=Path(ctx.out["orbit_sidecar"]))
            print(f"seed {seed} {ARM}: loss {info['first_train_loss']:.4f} -> {info['final_train_loss']:.4f} "
                  f"on {info['train_views']} views", flush=True)
            models[str(seed)] = info["onnx"]
        return {"models": models}
    return Stage("train", fn, f"idea 46's {ARM} selector per seed, on every orbit view -> ONNX bound to the orbit sidecar")


def path_select_stage() -> Stage:
    def fn(ctx: Context):
        fingerprint = int(read_nospstruct(Path(ctx.out["orbit_sidecar"]))["header"]["mesh_fingerprint"])
        sidecars: Dict[str, Dict[str, str]] = {"nominal": {}, "heldout": {}}
        for group, lists in (("nominal", ctx.out["nominal_poses"]), ("heldout", ctx.out["heldout_poses"])):
            for kind in PATHS:
                side = _measure_sidecar(ctx, lists[kind], ctx.stage_dir / group / kind)
                _load_pair(lists[kind], str(side))
                if int(read_nospstruct(side)["header"]["mesh_fingerprint"]) != fingerprint:
                    raise fc.StepFailed(f"{side} measured a different mesh than the orbit sidecar")
                sidecars[group][kind] = str(side)
        return {"path_sidecars": sidecars}
    return Stage("path_select", fn, "nosp_structsel on every nominal path and held-out set (plan Stage 2, Item 1)")


def tune_stage() -> Stage:
    """Reads the nominal paths' costs and no held-out run (plan Stage 2, Item 3)."""
    def fn(ctx: Context):
        _require_onnxruntime()
        tables = {}
        for kind in PATHS:
            tables[kind] = _load_pair(ctx.out["nominal_poses"][kind], ctx.out["path_sidecars"]["nominal"][kind])
        fitted: Dict[str, Any] = {}
        for seed in ctx.p["seeds"]:
            selector = _selector(ctx, seed)
            tuning = []
            for kind in PATHS:
                poses, table = tables[kind]
                tuning.append((_logits(selector, poses, table), table.costs, [0, len(table.costs)]))
            try:
                best, report = P.tune_margin(MARGINS, tuning, float(CFG["gate_max_cost_ratio"]))
            except ValueError as exc:
                raise fc.StepFailed(f"seed {seed}: {exc}") from exc
            print(f"seed {seed}: tuned margin {report[best]['margin']}, {report[best]['switches']} nominal switches "
                  f"against {report[0]['switches']} raw", flush=True)
            fitted[str(seed)] = {"best": best, "margin": report[best]["margin"], "grid": report}
        path = ctx.stage_dir / "thresholds.json"
        path.write_text(json.dumps(fitted, indent=2), encoding="utf-8")
        return {"thresholds": str(path)}
    return Stage("tune", fn, "the hysteresis margin per seed, on the nominal paths only")


def precheck_stage() -> Stage:
    """Rule 4: is there anything to learn? It may read held-out runs because it can only end the flow;
    no margin depends on it. A quick run reports the rate and continues, since it has to prove the
    wiring of the stages after this one, and a few frames say little about a rate."""
    def fn(ctx: Context):
        _require_onnxruntime()
        limit = float(CFG["precheck_min_switch_rate"])
        rates: Dict[str, Any] = {}
        lines = ["| path | frames per seed | raw switches, held-out, per seed | rate | raw switches, nominal, per seed | rate |", "|---|---:|---|---:|---|---:|"]
        selectors = {str(seed): _selector(ctx, seed) for seed in ctx.p["seeds"]}
        for kind in PATHS:
            poses, table = _load_pair(ctx.out["heldout_poses"][kind], ctx.out["path_sidecars"]["heldout"][kind])
            nom_poses, nom_table = _load_pair(ctx.out["nominal_poses"][kind], ctx.out["path_sidecars"]["nominal"][kind])
            offsets = ctx.out["heldout_offsets"][kind]
            frames = len(table.costs)
            held = {seed: P.run_switches(np.argmax(_logits(sel, poses, table), axis=1), offsets) for seed, sel in selectors.items()}
            nominal = {seed: P.switches(np.argmax(_logits(sel, nom_poses, nom_table), axis=1)) for seed, sel in selectors.items()}
            rates[kind] = {"frames": frames, "switches": held}
            rate = _mean(list(held.values())) / frames
            nom_rate = _mean(list(nominal.values())) / len(nom_table.costs)
            ctx.metrics[f"raw_switch_rate_{kind}"] = round(rate, 5)
            ctx.metrics[f"raw_switch_rate_nominal_{kind}"] = round(nom_rate, 5)
            lines.append(f"| {kind} | {frames} | {list(held.values())} | {rate:.4f} | {list(nominal.values())} | {nom_rate:.4f} |")
        overall = precheck_rate(rates, PATHS)
        ctx.metrics["raw_switch_rate"] = round(overall, 5)
        path = ctx.stage_dir / "precheck.md"
        path.write_text("\n".join([f"# Pre-check ({ctx.mode} run)", "", f"Limit: the raw selector switches on at least {limit} of the frames. Pooled rate: {overall:.5f}.",
                                   f"{PRECHECK_NOTE}.", "", *lines, ""]), encoding="utf-8")
        if not overall >= limit:
            print(f"precheck: raw switch rate {overall:.5f} is below {limit}", flush=True)
            if ctx.mode == "full":
                raise GateFailed(f"nothing to learn: the raw selector switches on {overall:.5f} of the held-out frames, below {limit}; "
                                 f"{PRECHECK_NOTE}; {PROVISIONAL}", dict(ctx.metrics))
        return {"precheck": str(path)}
    return Stage("precheck", fn, "the raw selector must switch on at least 5 % of the held-out frames, or the flow ends FAIL")


def score_stage() -> Stage:
    """Fairness (plan Stage 3 Item 4): raw, hysteresis, Viterbi and the constants read one sidecar on
    the same held-out runs. The tuned margin comes from the nominal paths. Viterbi reads costs, so it
    has no seed; the bound is checked against every seed's two schedules at every penalty."""
    def fn(ctx: Context):
        _require_onnxruntime()
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        train_sha = po.sha256_file(Path(ctx.out["orbit_sidecar"]))
        selectors = {str(seed): _selector(ctx, seed) for seed in ctx.p["seeds"]}
        results: Dict[str, Any] = {}
        provenance = []
        for kind in PATHS:
            side = ctx.out["path_sidecars"]["heldout"][kind]
            poses, table = _load_pair(ctx.out["heldout_poses"][kind], side)
            _, nominal_table = _load_pair(ctx.out["nominal_poses"][kind], ctx.out["path_sidecars"]["nominal"][kind])
            offsets = ctx.out["heldout_offsets"][kind]
            frames = len(table.costs)
            eval_sha = po.sha256_file(Path(side))
            unit = float(np.median(nominal_table.global_best_costs))
            sweep = [{"multiplier": float(x), "penalty": float(x) * unit} for x in PENALTIES]
            try:
                bounds = [P.viterbi_runs(table.costs, s["penalty"], offsets) for s in sweep]
            except ValueError as exc:
                raise fc.StepFailed(f"{kind}: {exc}") from exc
            for s, bound in zip(sweep, bounds):
                s["viterbi_switches"] = P.run_switches(bound, offsets)
                s["viterbi_cost"] = P.pooled(P.chosen_costs(table.costs, bound))
                s["viterbi_objective"] = P.per_frame_objective(s["viterbi_cost"], s["viterbi_switches"], frames, s["penalty"])
            by_seed: Dict[str, Any] = {}
            for seed, selector in selectors.items():
                logits = _logits(selector, poses, table)
                only = C.evaluate(selector, poses, table)
                raw = only["choices"]
                entry = fitted[seed]
                kept = P.hysteresis_runs(logits, entry["margin"], offsets)
                for s, bound in zip(sweep, bounds):
                    bad = P.bound_violations(table.costs, offsets, bound, raw, s["penalty"]) + P.bound_violations(table.costs, offsets, bound, kept, s["penalty"])
                    if bad:
                        raise fc.StepFailed(f"{kind} seed {seed} penalty {s['penalty']}: a schedule beat the Viterbi bound on runs {bad[:5]}")
                prov = _write_choices(ctx.stage_dir / f"{kind}_seed{seed}.csv", table, offsets, raw, kept, onnx=selector.path, model_sha=selector.sha256,
                                      train_sha=train_sha, eval_sha=eval_sha)
                provenance.append(prov.__dict__)
                by_margin = []
                for margin in MARGINS:  # reported, not gated: nothing below this line reaches the margin above
                    schedule = P.hysteresis_runs(logits, float(margin), offsets)
                    by_margin.append({"margin": float(margin), "switches": P.run_switches(schedule, offsets),
                                      "cost": P.pooled(P.chosen_costs(table.costs, schedule))})
                by_seed[seed] = {"margin": entry["margin"], "raw_switches": P.run_switches(raw, offsets), "hysteresis_switches": P.run_switches(kept, offsets),
                                 "raw_cost": only["pooled_cost"], "hysteresis_cost": P.pooled(P.chosen_costs(table.costs, kept)),
                                 "raw_unmeasured": only["unmeasured_choices"], "hysteresis_unmeasured": int((~np.isfinite(P.chosen_costs(table.costs, kept))).sum()),
                                 "raw_share": only["choice_share"], "winner_accuracy": only["winner_accuracy"], "by_margin": by_margin}
            results[kind] = {"frames": frames, "runs": len(offsets) - 1, "global_best": table.global_best, "global_best_cost": P.pooled(table.global_best_costs),
                             "oracle_cost": P.pooled(table.costs.min(axis=1)), "penalty_unit": unit, "sweep": sweep, "seeds": by_seed,
                             "wins_outside_entrants": table.wins_outside_entrants}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "raw, hysteresis and Viterbi schedules on held-out runs -> measured sidecar costs and switch counts")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        results = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))["results"]
        rows = gate_rows(results, PATHS)
        result = GATE_SPEC.evaluate(rows, expected=len(PATHS))

        table, seed_lines, margin_lines, sweep_lines = [], [], [], []
        for kind, row in zip(PATHS, rows):
            unit = results[kind]
            frames = unit["frames"]
            by_seed = unit["seeds"]
            raw_cost = _mean([u["raw_cost"] for u in by_seed.values()])
            kept_cost = _mean([u["hysteresis_cost"] for u in by_seed.values()])
            raw_switches = _mean([u["raw_switches"] for u in by_seed.values()])
            kept_switches = _mean([u["hysteresis_switches"] for u in by_seed.values()])
            removed = raw_switches - kept_switches
            added_per_removed = (kept_cost - raw_cost) * frames / removed if removed > 0 else math.nan
            _finite_metric(ctx, f"switch_ratio_{kind}", row["switch_ratio"])
            _finite_metric(ctx, f"cost_ratio_{kind}", row["cost_ratio"])
            _finite_metric(ctx, f"raw_ratio_vs_global_best_{kind}", P.ratio(raw_cost, unit["global_best_cost"]))
            _finite_metric(ctx, f"hysteresis_ratio_vs_global_best_{kind}", P.ratio(kept_cost, unit["global_best_cost"]))
            ctx.metrics[f"unmeasured_{kind}"] = float(sum(u["raw_unmeasured"] + u["hysteresis_unmeasured"] for u in by_seed.values()))
            ctx.metrics[f"views_won_outside_entrants_{kind}"] = float(unit["wins_outside_entrants"])
            table.append(f"| {kind} | {frames} | {unit['runs']} | {raw_switches:.1f} | {kept_switches:.1f} | {_fmt(row['switch_ratio'])} | {_fmt(row['cost_ratio'])} | "
                         f"{_fmt(P.ratio(raw_cost, unit['global_best_cost']))} | {_fmt(P.ratio(kept_cost, unit['global_best_cost']))} | "
                         f"{_fmt(P.ratio(unit['oracle_cost'], unit['global_best_cost']))} | `{unit['global_best']}` | {_fmt(added_per_removed, 1)} | {unit['wins_outside_entrants']} |")
            for seed, u in by_seed.items():
                seed_lines.append(f"| {kind} | {seed} | {u['margin']} | {u['raw_switches']} | {u['hysteresis_switches']} | {_fmt(P.ratio(float(u['hysteresis_switches']), float(u['raw_switches'])))} | "
                                  f"{_fmt(P.ratio(u['hysteresis_cost'], u['raw_cost']))} | {u['raw_unmeasured']} / {u['hysteresis_unmeasured']} | {u['winner_accuracy']:.3f} |")
            for i, margin in enumerate(MARGINS):
                mean_cost = _mean([u["by_margin"][i]["cost"] for u in by_seed.values()])
                mean_switches = _mean([u["by_margin"][i]["switches"] for u in by_seed.values()])
                margin_lines.append(f"| {kind} | {margin} | {mean_switches:.1f} | {_fmt(P.ratio(mean_switches, raw_switches))} | {_fmt(P.ratio(mean_cost, raw_cost))} |")
            for s in unit["sweep"]:
                penalty = s["penalty"]
                sweep_lines.append(f"| {kind} | {s['multiplier']} | {penalty:.1f} | {_fmt(P.per_frame_objective(raw_cost, raw_switches, frames, penalty), 1)} | "
                                   f"{_fmt(P.per_frame_objective(kept_cost, kept_switches, frames, penalty), 1)} | {_fmt(s['viterbi_objective'], 1)} | {_fmt(unit['global_best_cost'], 1)} | "
                                   f"{s['viterbi_switches']} | {_fmt(P.ratio(float(s['viterbi_switches']), raw_switches))} | {_fmt(P.ratio(s['viterbi_cost'], raw_cost))} |")

        pins = [f"- `{rel}`: `{sha}`" for rel, sha in ctx.p["pinned_sha256"].items()]
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"selector: idea 46's `{ARM}` arm, trained here on every orbit view  ",
                 f"seeds: {list(ctx.p['seeds'])}, frames per nominal path: {ctx.p['frames']}, held-out runs per path: {ctx.p['heldout_runs']} "
                 f"(seeds {ctx.out['heldout_seeds'][0]}..{ctx.out['heldout_seeds'][-1]}), rays: {ctx.p['rays']} x {ctx.p['rays']}, epochs: {ctx.p['epochs']}  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.  ", f"Pooling: {POOLING_NOTE}.  ", f"Pre-check: {PRECHECK_NOTE}. See `{ctx.out['precheck']}`.  ",
                 f"Perturbed runs: {PERTURB_NOTE}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} paths pass**", "",
                 "| path | held-out frames | runs | raw switches, mean over seeds | hysteresis switches | switch ratio | cost ratio | raw / global best | hysteresis / global best | "
                 "oracle / global best | global best | cost added per switch removed | views won outside the four entrants |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|", *table, "",
                 "Only the switch ratio and the cost ratio decide, both pooled over a path's runs and seeds. A frame with no measured cost makes its pooled cost NaN, and that path fails.", "",
                 "## Per seed (reported, not gated)", "",
                 "| path | seed | tuned margin | raw switches | hysteresis switches | switch ratio | cost ratio | unmeasured raw / hysteresis | raw picks the measured winner |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|", *seed_lines, "",
                 "## Every margin on the held-out runs, mean over seeds (reported, not gated)", "",
                 "Tuning read the nominal paths only, so this table cannot change the tuned margin.", "",
                 "| path | margin, logits | switches | switch ratio | cost ratio |",
                 "|---|---:|---:|---:|---:|", *margin_lines, "",
                 "## Penalty sweep: mean cost per frame + penalty x switches per frame (reported, not gated)", "",
                 f"{PENALTY_NOTE}. A multiplier's unit is the median per-frame cost of the path's global best on its nominal path. Viterbi reads every measured cost "
                 "of a run, so it is a bound no online policy reaches, and the flow stops if any schedule beats it. The constant column is the path's global best, which never switches.", "",
                 "| path | multiplier | penalty | raw | hysteresis | Viterbi bound | constant | Viterbi switches | Viterbi switch ratio | Viterbi cost ratio |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *sweep_lines, "",
                 "## Not measured", "",
                 "The real price of a switch: nosp_structsel records no swap, rebuild or memory cost, and no number stands in for it (rule 9). Flicker is not measured either; "
                 "the switch count is its only proxy (plan 1.2).", "",
                 "## Pinned imports", "", *pins, ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=f"{PROVISIONAL}; {POOLING_NOTE}; {PRECHECK_NOTE}; {PERTURB_NOTE}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned hashes are parameters so that a change to either re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42],
                    config=json.loads(CONFIG.read_text(encoding="utf-8")), pinned_sha256=P.pinned_sha256()),
        # The orbit is the control's (idea 14); frames and runs are idea 26's. Rays stay above the 16 x 16
        # floor of nosp_structsel, whose header misreports anything lower.
        full=dict(views=1000, rays=64, epochs=60, frames=720, heldout_runs=32),
        quick=dict(views=30, rays=32, seeds=[1337, 7], epochs=2, frames=48, heldout_runs=2),
    ),
    stages=[paths_stage(), orbit_poses_stage(), orbit_select_stage(), train_models(), path_select_stage(), tune_stage(), precheck_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
