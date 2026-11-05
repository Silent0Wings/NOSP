"""
Idea 44 - the selector's top structures, reranked by a small real trace whose cost is charged,
declared on the shared pipeline engine. Plan: .ignore/implementation/plan_per_view_selection_top_k_rerank.md

  01_poses      nosp_datagen --dump-poses, idea 14's orbit: 1000 directions x 6 shells
  02_select     nosp_structsel: every pose through every entrant -> the full-ray .nospstruct sidecar
  03_estimate   nosp_structsel --rays 16 on the same poses -> the low-ray sidecar reranking traces
  04_train      idea 46's selector per seed x split, on the training fold only -> ONNX
  05_calibrate  tune k, margin threshold and every_n on the calibration fold, estimate charged
  06_precheck   can any arm reach 0.985 of the global best with a perfect choice, estimate charged?
  07_score      the tuned arm on held-out views, looked up in the sidecars; every arm is reported
  08_summary    gate_summary.md + PASS/FAIL (GateSpec)

Every cost is measured (rule 9): this flow generates its sidecars and traces nothing itself. The
arms, the selector and the baselines read one full-ray sidecar, so one tool, the same views and rays,
the same Ct and Ci, and the charge comes from the low-ray sidecar at the same Ct and Ci. It builds no
tree, so it has none of its own to check against BruteForceIndex.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

The plan's 8 x 8 estimate does not exist. nosp_structsel accepts --rays 8 and writes 64 rays per view
in its header, but GenerateRayGrid clamps to 16, so it traces 256 rays and writes the same composites
as --rays 16. This flow asks for the 16 x 16 it gets, so the header is true and so is the charge.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import rerank_policy as P  # noqa: E402  (first: it puts idea 46's scripts on sys.path)
import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_selector as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from nosp_struct_schema import read_nospstruct  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "rerank.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
SPLITS = tuple(CFG["splits"])
ARM = CFG["selector_arm"]

GATE = ("for every seed x split: pooled net rerank cost (estimate rays charged) / pooled global-best cost on the held-out views <= 0.985, "
        "and pooled net rerank cost / pooled top-1 selector cost <= 1.0")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("net_ratio_vs_global_best", "<=", CFG["gate_max_net_ratio_vs_global_best"]),
              Criterion("net_ratio_vs_top1", "<=", CFG["gate_max_net_ratio_vs_top1"]),),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the top-1 selector is what any arm does on a view it does not fire on
    baseline="global best entrant (uniform-grid on the bunny, idea 14's definition) and the top-1 selector trained by this flow",
    notes="pooled measured sidecar cost of the tuned arm's choices over the held-out views, plus the measured low-ray "
          "composites of every candidate it traced; thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
NO_RERANK_NOTE = ("a unit that reranked no held-out view has measured no rerank, so its net_ratio_vs_top1 is NaN and it fails, "
                  "rather than passing at exactly 1.0")
ESTIMATE_NOTE = ("the estimate is 16 x 16 rays, not the plan's 8 x 8: GenerateRayGrid clamps to 16, so nosp_structsel --rays 8 traces 256 rays "
                 "and its header's 64 is wrong")
PRECHECK_NOTE = ("pre-check reading (implementer's choice): the best declared arm, each charged only on the views it fires on; "
                 "charging every view would rule out the margin-gated arms the plan exists to try, so that figure is reported, not used")
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
WEIGHT_TOL = 1e-6                    # the sidecar stores them as f32
THREADS = max(1, os.cpu_count() or 1)  # the sidecar is thread-invariant, so this only changes wall time
BUCKET, DEPTH, BINS = 8, 12, 16      # idea 14's nosp_structsel flags


# -- helpers --------------------------------------------------------------------------

def _measure_sidecar(ctx: Context, rays: int) -> Path:
    """Generated here, not read from idea 14 or idea 46: another idea's outputs can go stale."""
    exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
    out = ctx.stage_dir
    fc.run([exe, "--poses", ctx.out["poses"], "--out", out, "--rays", str(rays), "--threads", str(THREADS), "--bucket", str(BUCKET),
            "--depth", str(DEPTH), "--bins", str(BINS), "--ct", str(EXPECTED_CT), "--ci", str(EXPECTED_CI)], log=out / "structsel.log")
    sidecar = out / "structures.nospstruct"
    if not sidecar.is_file():
        raise fc.StepFailed(f"nosp_structsel wrote no sidecar at {sidecar}")
    return sidecar


def _check_weights(ct: float, ci: float, what: str) -> None:
    if abs(ct - EXPECTED_CT) > WEIGHT_TOL or abs(ci - EXPECTED_CI) > WEIGHT_TOL:
        raise ValueError(f"{what} measured with Ct {ct}, Ci {ci}; every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")


def load_inputs(poses_path: str, sidecar_path: str, estimate_path: Optional[str], estimate_rays: int) -> Tuple[C.Poses, C.CostTable, Optional[P.Estimates]]:
    """The poses and both sidecars, refused unless they cover the same views of the same mesh."""
    poses = C.read_poses(Path(poses_path))
    table = C.read_cost_table(Path(sidecar_path))
    C.pair_checked(poses, table)
    _check_weights(table.traversal_cost, table.intersection_cost, "full-ray sidecar")
    if estimate_path is None:
        return poses, table, None
    estimates = P.read_estimates(Path(estimate_path))
    _check_weights(estimates.traversal_cost, estimates.intersection_cost, "low-ray sidecar")
    if len(estimates.costs) != len(table.costs):
        raise ValueError(f"{len(estimates.costs)} low-ray views but {len(table.costs)} full-ray views")
    if estimates.mesh_fingerprint != int(read_nospstruct(Path(sidecar_path))["header"]["mesh_fingerprint"]):
        raise ValueError("the low-ray and full-ray sidecars measured different meshes")
    if estimates.rays_per_view != estimate_rays * estimate_rays:
        raise ValueError(f"low-ray sidecar holds {estimates.rays_per_view} rays per view, expected {estimate_rays} x {estimate_rays}")
    return poses, table, estimates


def _load(ctx: Context) -> Tuple[C.Poses, C.CostTable, Optional[P.Estimates]]:
    try:
        return load_inputs(ctx.out["poses"], ctx.out["sidecar"], ctx.out.get("estimate_sidecar"), int(ctx.p["estimate_rays"]))
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def _folds(poses: C.Poses, split: str) -> P.Folds:
    try:
        return P.three_folds(poses, split, CFG)
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def _require_onnxruntime() -> None:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                         "cannot be run (rule 9: no stand-in predictions)")


def _selector(ctx: Context, split: str, seed: Any) -> C.OnnxSelector:
    """The graph that runs is the exported file, and it must name this flow's sidecar."""
    onnx = Path(ctx.out["models"][split][str(seed)])
    if po.train_dataset_sha(onnx) != po.sha256_file(Path(ctx.out["sidecar"])):
        raise fc.StepFailed(f"{onnx} was not trained on {ctx.out['sidecar']}")
    return C.OnnxSelector(onnx)


def _ranked(selector: Any, poses: C.Poses, rows: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    try:
        return P.rank_entrants(selector(C.encode_poses(poses)[rows]))
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def _saved_arms(entry: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [{"label": a["label"], "config": P.config_from_json(a["config"])} for a in entry["arms"]]


def gate_rows(results: Mapping[str, Mapping[str, Mapping[str, Any]]], splits: Sequence[str], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed x split, from pooled measured costs. A NaN fails its criterion. An arm that
    fired on no held-out view costs exactly what top-1 costs, which says nothing about reranking."""
    rows = []
    for split in splits:
        for seed in seeds:
            unit = results[split][str(seed)]
            rows.append({"unit": f"{split}/{seed}", "net_ratio_vs_global_best": unit["net_ratio_vs_global_best"],
                         "net_ratio_vs_top1": unit["net_ratio_vs_top1"] if unit["reranked_views"] > 0 else math.nan})
    return rows


def precheck_rows(bound: Mapping[str, Mapping[str, Mapping[str, Any]]], splits: Sequence[str], seeds: Sequence[Any], limit: float) -> List[str]:
    """Units whose best arm misses `limit` with a perfect choice. The gate covers every unit, so one
    such unit is enough to know it cannot pass. A NaN counts as missing."""
    return [f"{split}/{seed}" for split in splits for seed in seeds if not bound[split][str(seed)]["best_ratio"] <= limit]


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(value, digits)


def _fmt(value: Optional[float], digits: int = 5) -> str:
    return "n/a" if value is None or not math.isfinite(value) else f"{value:.{digits}f}"


def _write_choices(path: Path, table: C.CostTable, rows: np.ndarray, scored: Mapping[str, Any], *, onnx: Path, model_sha: str,
                   train_sha: str, eval_sha: str) -> po.PredictionProvenance:
    """The arm's choice per view, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_choices v1", "# mode=structure_choice", f"# train_dataset_sha256={train_sha}",
             f"# eval_dataset_sha256={eval_sha}", f"# model_sha256={model_sha}", "viewId,entrant,top1Entrant,reranked,measuredCost,charge"]
    for view, entrant, top1, fired, cost, charge in zip(rows, scored["choices"], scored["top1_choices"], scored["fired"],
                                                        scored["chosen_costs"], scored["charges"]):
        lines.append(f"{int(view)},{table.entrants[int(entrant)]},{table.entrants[int(top1)]},{int(fired)},{float(cost):.17g},{float(charge):.17g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_choice", rows=len(rows),
                                   model_sha256=model_sha, train_dataset_sha256=train_sha, eval_dataset_sha256=eval_sha)


def _public(scored: Mapping[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in scored.items() if k not in ("choices", "top1_choices", "fired", "charges", "chosen_costs")}


# -- stages -----------------------------------------------------------------------------

def poses_stage() -> Stage:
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
        ctx.metrics["poses"] = count
        return {"poses": str(poses)}
    return Stage("poses", fn, "nosp_datagen --dump-poses, idea 14's orbit (1000 x 6 shells full)")


def select_stage() -> Stage:
    def fn(ctx: Context):
        side = _measure_sidecar(ctx, int(ctx.p["rays"]))
        try:
            _, table, _ = load_inputs(ctx.out["poses"], str(side), None, int(ctx.p["estimate_rays"]))
        except ValueError as exc:
            raise fc.StepFailed(str(exc)) from exc
        ctx.metrics["view_dependence_index"] = round(table.view_dependence_index, 4)
        _finite_metric(ctx, "oracle_gain_pct", table.oracle_gain_pct, 3)
        return {"sidecar": str(side), "global_best": table.global_best}
    return Stage("select", fn, "nosp_structsel: every entrant per pose -> the full-ray sidecar")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        side = _measure_sidecar(ctx, int(ctx.p["estimate_rays"]))
        try:
            load_inputs(ctx.out["poses"], ctx.out["sidecar"], str(side), int(ctx.p["estimate_rays"]))
        except ValueError as exc:
            raise fc.StepFailed(str(exc)) from exc
        return {"estimate_sidecar": str(side)}
    return Stage("estimate", fn, "nosp_structsel at its real floor of 16 x 16 rays on the same poses -> the low-ray sidecar (plan Stage 2, Item 1)")


def train_models() -> Stage:
    def fn(ctx: Context):
        if C.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        poses, table, _ = _load(ctx)
        encoded = C.encode_poses(poses)
        models: Dict[str, Dict[str, str]] = {}
        for split in SPLITS:
            folds = _folds(poses, split)
            for seed in ctx.p["seeds"]:
                info = TR.train_arm(ARM, encoded, table, folds.train, seed=seed, epochs=ctx.p["epochs"], cfg=CFG,
                                    out_dir=ctx.stage_dir / split / f"seed{seed}", sidecar=Path(ctx.out["sidecar"]))
                print(f"{split} seed {seed} {ARM}: loss {info['first_train_loss']:.4f} -> {info['final_train_loss']:.4f} "
                      f"on {info['train_views']} views", flush=True)
                models.setdefault(split, {})[str(seed)] = info["onnx"]
        return {"models": models}
    return Stage("train", fn, f"idea 46's {ARM} selector per seed x split, on the training fold only -> ONNX bound to the sidecar")


def calibrate_stage() -> Stage:
    """Reads the calibration fold's costs and no held-out view (plan Stage 2, Item 2)."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table, estimates = _load(ctx)
        fitted: Dict[str, Any] = {}
        for split in SPLITS:
            rows = _folds(poses, split).calibration
            for seed in ctx.p["seeds"]:
                order, margins = _ranked(_selector(ctx, split, seed), poses, rows)
                arms = P.candidate_arms(CFG["arms"], margins)
                try:
                    best, costs = P.tune(arms, order, margins, table.costs[rows], estimates.costs[rows])
                except ValueError as exc:
                    raise fc.StepFailed(f"{split} seed {seed}: {exc}") from exc
                top1 = P.pooled(table.costs[rows][np.arange(len(rows)), order[:, 0]])
                print(f"{split} seed {seed}: tuned {arms[best]['label']}, calibration net / top-1 "
                      f"{_fmt(P.ratio(costs[best], top1))}", flush=True)
                fitted.setdefault(split, {})[str(seed)] = {
                    "best": best, "calibration_views": int(len(rows)), "calibration_top1": top1,
                    "arms": [{"label": a["label"], "config": P.config_to_json(a["config"]), "calibration_net": c} for a, c in zip(arms, costs)]}
        path = ctx.stage_dir / "thresholds.json"
        path.write_text(json.dumps(fitted, indent=2), encoding="utf-8")
        return {"thresholds": str(path)}
    return Stage("calibrate", fn, "tune k, margin threshold and every_n on the calibration fold, estimate charged")


def precheck_stage() -> Stage:
    """Rule 4: can this idea reach the gate's first criterion at all? It may read held-out costs
    because it can only end the flow; no choice or threshold depends on it. A quick run reports the
    bound and continues, since it has to prove the wiring of the stages after this one."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table, estimates = _load(ctx)
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        limit = float(CFG["gate_max_net_ratio_vs_global_best"])
        seeds = list(ctx.p["seeds"])
        bound: Dict[str, Any] = {}
        lines = ["| split | seed | best arm | its charged oracle / global best | every view reranked, k=2 | every view reranked, k=3 | top-1 / global best | oracle / global best |",
                 "|---|---:|---|---:|---:|---:|---:|---:|"]
        for split in SPLITS:
            rows = _folds(poses, split).test
            full, low = table.costs[rows], estimates.costs[rows]
            baseline = P.pooled(table.global_best_costs[rows])
            for seed in seeds:
                arms = _saved_arms(fitted[split][str(seed)])
                order, margins = _ranked(_selector(ctx, split, seed), poses, rows)
                ratios = [P.ratio(P.pooled(P.charged_oracle(a["config"], order, margins, full, low)), baseline) for a in arms]
                finite = [i for i, r in enumerate(ratios) if math.isfinite(r)]
                best = min(finite, key=lambda i: ratios[i]) if finite else None
                every = {k: P.ratio(P.pooled(P.charged_oracle(P.RerankConfig(k, math.inf, 1), order, margins, full, low)), baseline) for k in (2, 3)}
                bound.setdefault(split, {})[str(seed)] = {"best_ratio": ratios[best] if best is not None else math.nan,
                                                          "best_arm": arms[best]["label"] if best is not None else None, "every_view": {str(k): v for k, v in every.items()}}
                tag = f"{split}_seed{seed}"
                _finite_metric(ctx, f"charged_oracle_best_{tag}", bound[split][str(seed)]["best_ratio"])
                _finite_metric(ctx, f"charged_oracle_every_view_k2_{tag}", every[2])
                lines.append(f"| {split} | {seed} | {bound[split][str(seed)]['best_arm']} | {_fmt(bound[split][str(seed)]['best_ratio'])} | {_fmt(every[2])} | {_fmt(every[3])} | "
                             f"{_fmt(P.ratio(P.pooled(full[np.arange(len(rows)), order[:, 0]]), baseline))} | {_fmt(P.ratio(P.pooled(full.min(axis=1)), baseline))} |")
        missed = precheck_rows(bound, SPLITS, seeds, limit)
        path = ctx.stage_dir / "precheck.md"
        path.write_text("\n".join([f"# Pre-check ({ctx.mode} run)", "", f"Limit: {limit} of the global best on held-out views. Units that miss it: {missed or 'none'}.",
                                   f"{PRECHECK_NOTE}.", "", *lines, ""]), encoding="utf-8")
        if missed:
            print(f"precheck: {missed} cannot reach {limit} with a perfect choice", flush=True)
            if ctx.mode == "full":
                raise GateFailed(f"pre-check: on {missed}, no arm reaches {limit} of the global best even with a perfect choice and the "
                                 f"estimate charged; {ESTIMATE_NOTE}; {PRECHECK_NOTE}; {PROVISIONAL}", dict(ctx.metrics))
        return {"precheck": str(path)}
    return Stage("precheck", fn, "the best arm's charged oracle on held-out views must reach the gate's first criterion")


def score_stage() -> Stage:
    """Fairness (plan Stage 3 Item 4): every arm, the selector and the baselines read the same
    sidecars on the same held-out views. The tuned arm comes from the calibration fold."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table, estimates = _load(ctx)
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        results: Dict[str, Any] = {}
        all_arms: Dict[str, Any] = {}
        folds_report: Dict[str, Any] = {}
        provenance = []
        for split in SPLITS:
            folds = _folds(poses, split)
            rows = folds.test
            folds_report[split] = {"train_views": int(len(folds.train)), "calibration_views": int(len(folds.calibration)), "heldout_views": int(len(rows)),
                                   "heldout_constants": {e: float(table.costs[rows, i].mean()) for i, e in enumerate(table.entrants)},
                                   "heldout_oracle": float(table.costs[rows].min(axis=1).mean()),
                                   "heldout_global_best": float(table.global_best_costs[rows].mean())}
            for seed in ctx.p["seeds"]:
                entry = fitted[split][str(seed)]
                arms = _saved_arms(entry)
                selector = _selector(ctx, split, seed)
                order, margins = _ranked(selector, poses, rows)
                tuned = arms[entry["best"]]
                scored = P.score(tuned["config"], order, margins, poses, table, rows, estimates.costs)
                only = C.evaluate(selector, poses, table, rows)
                if not np.array_equal(only["choices"], scored["top1_choices"]):
                    raise fc.StepFailed(f"{split} seed {seed}: the ranking's first choice is not idea 46's top-1 choice")
                prov = _write_choices(ctx.stage_dir / f"{split}_seed{seed}.csv", table, rows, scored, onnx=selector.path,
                                      model_sha=selector.sha256, train_sha=sidecar_sha, eval_sha=sidecar_sha)
                provenance.append(prov.__dict__)
                keep = _public(scored)
                keep["tuned_arm"] = tuned["label"]
                keep["winner_accuracy_top1"] = only["winner_accuracy"]
                results.setdefault(split, {})[str(seed)] = keep
                for arm in arms:  # reported, not gated: nothing below this line reaches the choice above
                    one = P.score(arm["config"], order, margins, poses, table, rows, estimates.costs)
                    all_arms.setdefault(split, {}).setdefault(arm["label"], {})[str(seed)] = {
                        "net_ratio_vs_global_best": one["net_ratio_vs_global_best"], "net_ratio_vs_top1": one["net_ratio_vs_top1"],
                        "gross_ratio_vs_top1": one["gross_ratio_vs_top1"], "rerank_rate": one["rerank_rate"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"folds": folds_report, "results": results, "arms": all_arms}, indent=2), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "the tuned arm on held-out views -> measured sidecar cost plus the charged estimate; every arm reported")


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else math.nan


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results, folds, arms = data["results"], data["folds"], data["arms"]
        seeds = list(ctx.p["seeds"])
        rows = gate_rows(results, SPLITS, seeds)
        result = GATE_SPEC.evaluate(rows, expected=len(SPLITS) * len(seeds))

        table, shells = [], []
        no_rerank = []
        for split in SPLITS:
            for seed in seeds:
                unit = results[split][str(seed)]
                tag = f"{split}_seed{seed}"
                _finite_metric(ctx, f"net_ratio_vs_global_best_{tag}", unit["net_ratio_vs_global_best"])
                _finite_metric(ctx, f"net_ratio_vs_top1_{tag}", unit["net_ratio_vs_top1"])
                _finite_metric(ctx, f"top1_ratio_vs_global_best_{tag}", unit["top1_ratio_vs_global_best"])
                ctx.metrics[f"rerank_rate_{tag}"] = round(unit["rerank_rate"], 4)
                ctx.metrics[f"unmeasured_{tag}"] = float(unit["unmeasured_choices"] + unit["unmeasured_charges"])
                if unit["reranked_views"] == 0:
                    no_rerank.append(f"{split}/{seed}")
                reranked = unit["reranked_views"]
                table.append(f"| {split} | {seed} | {unit['tuned_arm']} | {_fmt(unit['net_ratio_vs_global_best'])} | {_fmt(unit['net_ratio_vs_top1'])} | "
                             f"{_fmt(unit['gross_ratio_vs_top1'])} | {_fmt(unit['top1_ratio_vs_global_best'])} | {_fmt(unit['oracle_ratio_vs_global_best'])} | "
                             f"{_fmt(unit['charged_oracle_ratio_vs_global_best'])} | {unit['rerank_rate']:.3f} | {_fmt(P.ratio(unit['pooled_charge'], unit['pooled_top1']), 4)} | "
                             f"{unit['changed_choices']} | {unit['estimate_picked_best']}/{reranked} | {unit['unmeasured_choices']} / {unit['unmeasured_charges']} |")
                for shell in unit["per_shell"].values():
                    shells.append(f"| {split} | {seed} | {shell['radius']:.4f} | {shell['views']} | {shell['reranked_views']} | {_fmt(shell['net_ratio_vs_global_best'])} | "
                                  f"{_fmt(shell['net_ratio_vs_top1'])} | {_fmt(shell['top1_ratio_vs_global_best'])} | {_fmt(shell['oracle_ratio_vs_global_best'])} |")
        ctx.metrics["units_with_no_rerank"] = float(len(no_rerank))

        arm_lines = []
        for split, by_label in arms.items():
            for label, by_seed in by_label.items():
                values = list(by_seed.values())
                arm_lines.append(f"| {split} | {label} | {_fmt(_mean([v['net_ratio_vs_global_best'] for v in values]))} | "
                                 f"{_fmt(_mean([v['net_ratio_vs_top1'] for v in values]))} | {_fmt(_mean([v['gross_ratio_vs_top1'] for v in values]))} | "
                                 f"{_mean([v['rerank_rate'] for v in values]):.3f} |")

        fold_lines = []
        for split, fold in folds.items():
            constants = ", ".join(f"`{e}` {v:.1f}" for e, v in fold["heldout_constants"].items())
            fold_lines.append(f"| {split} | {fold['train_views']} | {fold['calibration_views']} | {fold['heldout_views']} | "
                              f"{fold['heldout_global_best']:.1f} | {fold['heldout_oracle']:.1f} | {constants} |")

        pins = [f"- `{rel}`: `{sha}`" for rel, sha in ctx.p["pinned_sha256"].items()]
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"full-ray sidecar: `{ctx.out['sidecar']}` ({ctx.p['rays']} x {ctx.p['rays']} rays)  ",
                 f"low-ray sidecar: `{ctx.out['estimate_sidecar']}` ({ctx.p['estimate_rays']} x {ctx.p['estimate_rays']} rays)  ",
                 f"seeds: {seeds}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}  ",
                 f"selector: idea 46's `{ARM}` arm, trained here on the training fold  ",
                 f"global best (idea 14's definition, whole sidecar): `{ctx.out['global_best']}`  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.  ", f"Estimate: {ESTIMATE_NOTE}.  ", f"Pre-check: {PRECHECK_NOTE}. See `{ctx.out['precheck']}`.  ",
                 f"No-rerank units: {NO_RERANK_NOTE}. This run: {no_rerank or 'none'}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**", "",
                 "| split | seed | tuned arm | net / global best | net / top-1 | before the charge / top-1 | top-1 / global best | oracle / global best | "
                 "charged oracle / global best | rerank rate | charge / top-1 | choices changed | estimate picked the cheapest candidate | unmeasured choices / charges |",
                 "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only the first two ratios decide. A view with no measured cost or charge makes its pooled cost NaN, and that unit fails.", "",
                 "## Every arm on the held-out views, mean over seeds (reported, not gated)", "",
                 "Tuning read the calibration fold only, so this table cannot change the tuned arm. A fraction was turned into a threshold on the "
                 "calibration fold, so the held-out rate differs from it. `1 view in N` thins the charge and the gain alike: the orbit has no "
                 "frame order, and a rerank carries over to no other view.", "",
                 "| split | arm | net / global best | net / top-1 | before the charge / top-1 | rerank rate |",
                 "|---|---|---:|---:|---:|---:|", *arm_lines, "",
                 "## Folds", "",
                 "Pooled measured cost of constant choices on the held-out views. Reported, not gated.", "",
                 "| split | train views | calibration views | held-out views | global best | per-view oracle | each entrant |",
                 "|---|---:|---:|---:|---:|---:|---|", *fold_lines, "",
                 "## Per shell", "",
                 "Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.", "",
                 "| split | seed | radius | held-out views | reranked | net / global best | net / top-1 | top-1 / global best | oracle / global best |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|", *shells, "",
                 "## Not measured", "",
                 "Memory and build time of keeping the candidates resident: nosp_structsel records neither, and no number stands in for them (rule 9). "
                 "Neither is in the net cost, and neither is the selector's inference time.", "",
                 "## Pinned imports", "", *pins, ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=f"{PROVISIONAL}; {ESTIMATE_NOTE}; {PRECHECK_NOTE}; {NO_RERANK_NOTE}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned hashes are parameters so that a change to either re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], estimate_rays=16,
                    config=json.loads(CONFIG.read_text(encoding="utf-8")), pinned_sha256=P.pinned_sha256()),
        # Directions, shells and rays are the control's (idea 14). Quick keeps a multiple of the
        # interleave modulus, so a direction stays in one fold, and more rays than the estimate.
        full=dict(views=1000, rays=64, epochs=60),
        quick=dict(views=30, rays=32, seeds=[1337, 7], epochs=2),
    ),
    stages=[poses_stage(), select_stage(), estimate_stage(), train_models(), calibrate_stage(), precheck_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
