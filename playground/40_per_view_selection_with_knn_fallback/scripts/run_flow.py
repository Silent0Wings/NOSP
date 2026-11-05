"""
Idea 40 - a per-view selector that falls back to same-mesh kNN or the global best, declared on the
shared pipeline engine. Plan: .ignore/implementation/plan_per_view_selection_with_knn_fallback.md

  01_poses         nosp_datagen --dump-poses, idea 14's orbit: 1000 directions x 6 shells
  02_select        nosp_structsel: every pose through every entrant -> .nospstruct sidecar
  03_train         idea 46's selector per seed x split, on the training fold only -> ONNX
  04_calibrate     the three signals on the calibration fold; fit_gate.py fits each tier's thresholds
  05_score         the policy on held-out views, looked up in the sidecar; the rate of each source
  06_other_meshes  reported, not gated: the bunny's selector and thresholds on other meshes
  07_summary       gate_summary.md + PASS/FAIL (GateSpec)

Every cost is measured (rule 9): this flow generates its sidecar and traces nothing itself. The
policy, the selector and the baselines read the same sidecar, so one tool, the same views and rays,
the same Ct and Ci. It builds no tree, so it has none of its own to check against BruteForceIndex.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation. The
plan has no pre-check. Idea 29's signal is not calibrated: its gate failed with no feasible
threshold on plane bins. This flow fits its own on entrant costs and reports whether one exists.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import fallback_policy as P  # noqa: E402  (first: it puts idea 46's and idea 29's scripts on sys.path)
import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_selector as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "fallback.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
SPLITS = tuple(CFG["splits"])
ARM = CFG["selector_arm"]
FIT = CFG["calibration_fit"]
K = int(CFG["knn"]["k"])
BUNNY = "bunny"

GATE = ("for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, "
        "and pooled policy cost / pooled selector-only cost <= 1.0")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("ratio_vs_global_best", "<=", CFG["gate_max_ratio_vs_global_best"]),
              Criterion("ratio_vs_selector", "<=", CFG["gate_max_ratio_vs_selector"]),),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the global best is one of the entrants the policy can choose on every view
    baseline="global best entrant (uniform-grid on the bunny): idea 14's definition, Ok on every view with the "
             "lowest mean composite over the whole sidecar",
    notes="pooled measured sidecar cost of the policy's choices over the held-out views; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
IDEA_29_NOTE = ("idea 29's gate FAILED on 2026-11-03, so its signal is not calibrated; the thresholds here are fitted "
                "on entrant costs by this flow")
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
WEIGHT_TOL = 1e-6                    # the sidecar stores them as f32
THREADS = max(1, os.cpu_count() or 1)  # the sidecar is thread-invariant, so this only changes wall time
BUCKET, DEPTH, BINS = 8, 12, 16      # idea 14's nosp_structsel flags


# -- helpers --------------------------------------------------------------------------

def _dump_poses(ctx: Context, out: Path, mesh: Optional[Path] = None) -> Path:
    exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
    p = ctx.p
    poses = out / "poses.csv"
    fc.run([exe, "--dump-poses", poses, "--views", str(p["views"]), "--radius-scales", p["shells"],
            "--seed", str(p["datagen_seed"]), *([] if mesh is None else ["--mesh", mesh])], log=out / "dump_poses.log")
    if not poses.is_file():
        raise fc.StepFailed(f"nosp_datagen wrote no pose list at {poses}")
    count, want = len(C.read_poses(poses).view_ids), int(p["views"]) * len(p["shells"].split(","))
    if count != want:
        raise fc.StepFailed(f"pose list has {count} poses, expected {want}")
    return poses


def _measure_sidecar(ctx: Context, poses: Path, out: Path, mesh: Optional[Path] = None) -> Path:
    """Generated here, not read from idea 14 or idea 46: another idea's outputs can go stale."""
    exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
    fc.run([exe, "--poses", poses, "--out", out, "--rays", str(ctx.p["rays"]), "--threads", str(THREADS), "--bucket", str(BUCKET),
            "--depth", str(DEPTH), "--bins", str(BINS), "--ct", str(EXPECTED_CT), "--ci", str(EXPECTED_CI),
            *([] if mesh is None else ["--mesh", mesh])], log=out / "structsel.log")
    sidecar = out / "structures.nospstruct"
    if not sidecar.is_file():
        raise fc.StepFailed(f"nosp_structsel wrote no sidecar at {sidecar}")
    return sidecar


def _load_pair(poses_path: str, sidecar_path: str):
    poses = C.read_poses(Path(poses_path))
    table = C.read_cost_table(Path(sidecar_path))
    C.pair_checked(poses, table)
    if abs(table.traversal_cost - EXPECTED_CT) > WEIGHT_TOL or abs(table.intersection_cost - EXPECTED_CI) > WEIGHT_TOL:
        raise ValueError(f"sidecar measured with Ct {table.traversal_cost}, Ci {table.intersection_cost}; "
                         f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
    return poses, table


def _load(ctx: Context):
    try:
        return _load_pair(ctx.out["poses"], ctx.out["sidecar"])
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


def _saved_thresholds(entry: Mapping[str, Any]) -> P.Thresholds:
    return P.Thresholds(int(entry["k"]), P.thresholds_of(entry["selector"]), P.thresholds_of(entry["knn"]), int(entry["default_entrant"]))


def fold_baselines(table: C.CostTable, folds: P.Folds, default: int) -> Dict[str, Any]:
    """What constant choices measure on the held-out views. Reported, never gated."""
    return {"train_views": int(len(folds.train)), "calibration_views": int(len(folds.calibration)), "heldout_views": int(len(folds.test)),
            "default_entrant": table.entrants[default],
            "heldout_constants": {e: float(table.costs[folds.test, i].mean()) for i, e in enumerate(table.entrants)},
            "heldout_oracle": float(table.costs[folds.test].min(axis=1).mean()),
            "heldout_global_best": float(table.global_best_costs[folds.test].mean())}


def gate_rows(results: Mapping[str, Mapping[str, Mapping[str, Any]]], splits: Sequence[str], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed x split, from pooled measured costs. A NaN fails its criterion."""
    rows = []
    for split in splits:
        for seed in seeds:
            unit = results[split][str(seed)]
            rows.append({"unit": f"{split}/{seed}", "ratio_vs_global_best": unit["ratio_vs_global_best"],
                         "ratio_vs_selector": unit["ratio_vs_selector"]})
    return rows


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(value, digits)


def _fmt(value: float, digits: int = 5) -> str:
    return "n/a" if value is None or not math.isfinite(value) else f"{value:.{digits}f}"


def _write_choices(path: Path, table: C.CostTable, rows: np.ndarray, scored: Mapping[str, Any], *, onnx: Path, model_sha: str,
                   train_sha: str, eval_sha: str) -> po.PredictionProvenance:
    """The policy's choice per view, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_choices v1", "# mode=structure_choice", f"# train_dataset_sha256={train_sha}",
             f"# eval_dataset_sha256={eval_sha}", f"# model_sha256={model_sha}", "viewId,entrant,source,measuredCost"]
    for view, entrant, source, cost in zip(rows, scored["entrants"], scored["sources"], scored["chosen_costs"]):
        lines.append(f"{int(view)},{table.entrants[int(entrant)]},{source},{float(cost):.17g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_choice", rows=len(rows),
                                   model_sha256=model_sha, train_dataset_sha256=train_sha, eval_dataset_sha256=eval_sha)


def _public(scored: Mapping[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in scored.items() if k not in ("entrants", "sources", "chosen_costs")}


# -- stages -----------------------------------------------------------------------------

def poses_stage() -> Stage:
    def fn(ctx: Context):
        poses = _dump_poses(ctx, ctx.stage_dir)
        ctx.metrics["poses"] = len(C.read_poses(poses).view_ids)
        return {"poses": str(poses)}
    return Stage("poses", fn, "nosp_datagen --dump-poses, idea 14's orbit (1000 x 6 shells full)")


def select_stage() -> Stage:
    def fn(ctx: Context):
        side = _measure_sidecar(ctx, Path(ctx.out["poses"]), ctx.stage_dir)
        try:
            _, table = _load_pair(ctx.out["poses"], str(side))
        except ValueError as exc:
            raise fc.StepFailed(str(exc)) from exc
        ctx.metrics["view_dependence_index"] = round(table.view_dependence_index, 4)
        _finite_metric(ctx, "oracle_gain_pct", table.oracle_gain_pct, 3)
        return {"sidecar": str(side), "global_best": table.global_best}
    return Stage("select", fn, "nosp_structsel: every entrant per pose -> .nospstruct sidecar")


def train_models() -> Stage:
    def fn(ctx: Context):
        if C.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        poses, table = _load(ctx)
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
    """Reads the calibration fold's costs and no held-out view."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table = _load(ctx)
        fitted: Dict[str, Any] = {}
        for split in SPLITS:
            folds = _folds(poses, split)
            default = P.default_entrant(table, np.concatenate([folds.train, folds.calibration]))
            index = P.build_index(BUNNY, poses, table, folds.train, default, FIT)
            for seed in ctx.p["seeds"]:
                selector = _selector(ctx, split, seed)
                entry: Dict[str, Any] = {"k": K, "default_entrant": default, "default_entrant_name": table.entrants[default]}
                for tier, source in (("selector", selector), ("knn", None)):
                    signal_table = P.calibration_table(BUNNY, poses, table, folds.calibration, index, K, default, FIT, source)
                    entry[tier] = P.fit_tier(signal_table, K, FIT)
                    entry[tier]["calibration_nonflat"] = int((~signal_table["flat"]).sum())
                    print(f"{split} seed {seed} {tier}: feasible {entry[tier]['feasible']}, coverage "
                          f"{entry[tier]['calib_coverage_nonflat']}, CP lower {entry[tier]['calib_cp_lower']}", flush=True)
                fitted.setdefault(split, {})[str(seed)] = entry
        path = ctx.stage_dir / "thresholds.json"
        path.write_text(json.dumps(fitted, indent=2), encoding="utf-8")
        return {"thresholds": str(path)}
    return Stage("calibrate", fn, "the three signals on the calibration fold; idea 29's fit_gate.py fits each tier")


def score_stage() -> Stage:
    """Fairness (plan Stage 3 Item 4): policy, selector and baselines read the same sidecar on the
    same held-out views. Thresholds and index come from the earlier folds."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table = _load(ctx)
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        results: Dict[str, Any] = {}
        folds_report: Dict[str, Any] = {}
        provenance = []
        for split in SPLITS:
            folds = _folds(poses, split)
            for seed in ctx.p["seeds"]:
                thresholds = _saved_thresholds(fitted[split][str(seed)])
                folds_report[split] = fold_baselines(table, folds, thresholds.default_entrant)
                index = P.build_index(BUNNY, poses, table, folds.train, thresholds.default_entrant, FIT)
                selector = _selector(ctx, split, seed)
                only = C.evaluate(selector, poses, table, folds.test)
                choices = P.choose_rows(BUNNY, poses, folds.test, selector, index, thresholds)
                scored = P.score(choices, poses, table, folds.test, only["chosen_costs"], thresholds.default_entrant, FIT)
                prov = _write_choices(ctx.stage_dir / f"{split}_seed{seed}.csv", table, folds.test, scored, onnx=selector.path,
                                      model_sha=selector.sha256, train_sha=sidecar_sha, eval_sha=sidecar_sha)
                provenance.append(prov.__dict__)
                keep = _public(scored)
                keep["selector_ratio_vs_global_best"] = only["ratio_vs_global_best"]
                keep["selector_unmeasured_choices"] = only["unmeasured_choices"]
                results.setdefault(split, {})[str(seed)] = keep
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"folds": folds_report, "results": results}, indent=2), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "the policy on held-out views -> measured sidecar cost and the rate of each source")


def _score_other_mesh(ctx: Context, mesh: str, poses: C.Poses, table: C.CostTable, fitted: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The bunny's selector and thresholds; the index and the default are this mesh's own training
    views, because kNN is same-mesh only."""
    rows = []
    for split in SPLITS:
        folds = P.three_folds(poses, split, CFG)
        default = P.default_entrant(table, np.concatenate([folds.train, folds.calibration]))
        index = P.build_index(mesh, poses, table, folds.train, default, FIT)
        for seed in ctx.p["seeds"]:
            bunny = _saved_thresholds(fitted[split][str(seed)])
            thresholds = P.Thresholds(bunny.k, bunny.selector, bunny.knn, default)
            selector = _selector(ctx, split, seed)
            only = C.evaluate(selector, poses, table, folds.test)
            choices = P.choose_rows(mesh, poses, folds.test, selector, index, thresholds)
            scored = P.score(choices, poses, table, folds.test, only["chosen_costs"], default, FIT)
            rows.append({"mesh": mesh, "split": split, "seed": seed, "default_entrant": table.entrants[default],
                         "global_best": table.global_best, "selector_ratio_vs_global_best": only["ratio_vs_global_best"],
                         **_public(scored)})
    return rows


def other_meshes_stage() -> Stage:
    """Reported, never gated (plan Stage 2, Item 4). A mesh that cannot be measured is recorded with
    its reason: this arm cannot change the verdict, and it must not stop the run from reaching one."""
    def fn(ctx: Context):
        _require_onnxruntime()
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        measured: List[Dict[str, Any]] = []
        unmeasured: Dict[str, str] = {}
        for mesh in ctx.p["other_meshes"]:
            path = fc.REPO / CFG["other_meshes"][mesh]
            try:
                if not path.is_file():
                    raise ValueError(f"mesh file not found: {path}")
                out = ctx.stage_dir / mesh
                out.mkdir(parents=True, exist_ok=True)
                pose_list = _dump_poses(ctx, out, path)
                poses, table = _load_pair(str(pose_list), str(_measure_sidecar(ctx, pose_list, out, path)))
                measured += _score_other_mesh(ctx, mesh, poses, table, fitted)
            except (ValueError, fc.StepFailed) as exc:
                print(f"{mesh}: not measured: {exc}", flush=True)
                unmeasured[mesh] = str(exc)
        report = ctx.stage_dir / "other_meshes.json"
        report.write_text(json.dumps({"measured": measured, "unmeasured": unmeasured}, indent=2), encoding="utf-8")
        ctx.metrics["other_meshes_measured"] = float(len(ctx.p["other_meshes"]) - len(unmeasured))
        return {"other_meshes": str(report)}
    return Stage("other_meshes", fn, "reported, not gated: the bunny's selector and thresholds on other meshes' sidecars")


def _threshold_text(tier: Mapping[str, Any]) -> str:
    if not tier["feasible"]:
        return "infeasible"
    return f"agree >= {tier['agree_min']:.4f}, margin >= {tier['margin_min']:.2f}, dist <= {tier['dist_max']:.3f}"


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results, folds = data["results"], data["folds"]
        fitted = json.loads(Path(ctx.out["thresholds"]).read_text(encoding="utf-8"))
        other = json.loads(Path(ctx.out["other_meshes"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p["seeds"])
        rows = gate_rows(results, SPLITS, seeds)
        result = GATE_SPEC.evaluate(rows, expected=len(SPLITS) * len(seeds))

        table, tiers, shells = [], [], []
        feasible = {"selector": 0, "knn": 0}
        for split in SPLITS:
            for seed in seeds:
                unit = results[split][str(seed)]
                tag = f"{split}_seed{seed}"
                rate = {s: unit["tiers"][s]["rate"] for s in P.SOURCES}
                _finite_metric(ctx, f"ratio_vs_global_best_{tag}", unit["ratio_vs_global_best"])
                _finite_metric(ctx, f"ratio_vs_selector_{tag}", unit["ratio_vs_selector"])
                ctx.metrics[f"unmeasured_choices_{tag}"] = float(unit["unmeasured_choices"])
                ctx.metrics[f"rate_selector_{tag}"] = round(rate["selector"], 4)
                ctx.metrics[f"rate_knn_{tag}"] = round(rate["knn"], 4)
                ctx.metrics[f"rate_global_best_{tag}"] = round(rate["global_best"], 4)
                table.append(f"| {split} | {seed} | {_fmt(unit['ratio_vs_global_best'])} | {_fmt(unit['ratio_vs_selector'])} | "
                             f"{_fmt(unit['selector_ratio_vs_global_best'])} | "
                             f"{_fmt(unit['pooled_oracle'] / unit['pooled_global_best'])} | {rate['selector']:.3f} | {rate['knn']:.3f} | "
                             f"{rate['global_best']:.3f} | {unit['unmeasured_choices']} |")
                for source in P.SOURCES:
                    tier = unit["tiers"][source]
                    fit = fitted[split][str(seed)].get(source)
                    if fit is None:
                        fit_text, calib = "always, when no tier above accepts", "n/a"
                    else:
                        feasible[source] += int(fit["feasible"])
                        fit_text = _threshold_text(fit)
                        calib = (f"{_fmt(fit['calib_precision_nonflat'], 4)} / {_fmt(fit['calib_cp_lower'], 4)} / "
                                 f"{_fmt(fit['calib_coverage_nonflat'], 4)}" if fit["feasible"] else f"{fit['calibration_nonflat']} non-flat views")
                    passed = _fmt(tier["nonflat_passed"] / tier["nonflat_views"], 4) if tier["nonflat_views"] else "n/a"
                    passed_flat = _fmt(tier["flat_passed"] / tier["flat_views"], 4) if tier["flat_views"] else "n/a"
                    tiers.append(f"| {split} | {seed} | {source} | {fit_text} | {calib} | {tier['views']} | {tier['flat_views']} | {passed} | {passed_flat} | "
                                 f"{_fmt(tier['pooled_cost'], 1)} | {_fmt(tier['pooled_selector_only'], 1)} | {_fmt(tier['pooled_oracle'], 1)} |")
                for shell in unit["per_shell"].values():
                    shells.append(f"| {split} | {seed} | {shell['radius']:.4f} | {shell['views']} | {_fmt(shell['ratio_vs_global_best'])} | "
                                  f"{_fmt(shell['ratio_vs_selector'])} | {_fmt(shell['oracle_vs_global_best'])} |")
        units = len(SPLITS) * len(seeds)
        ctx.metrics["feasible_selector_tier_units"] = float(feasible["selector"])
        ctx.metrics["feasible_knn_tier_units"] = float(feasible["knn"])

        fold_lines = []
        for split, fold in folds.items():
            constants = ", ".join(f"`{e}` {v:.1f}" for e, v in fold["heldout_constants"].items())
            fold_lines.append(f"| {split} | {fold['train_views']} | {fold['calibration_views']} | {fold['heldout_views']} | "
                              f"`{fold['default_entrant']}` | {fold['heldout_global_best']:.1f} | {fold['heldout_oracle']:.1f} | {constants} |")

        other_lines = []
        for row in other["measured"]:
            rate = {s: row["tiers"][s]["rate"] for s in P.SOURCES}
            other_lines.append(f"| {row['mesh']} | {row['split']} | {row['seed']} | `{row['global_best']}` | `{row['default_entrant']}` | "
                               f"{rate['selector']:.3f} | {rate['knn']:.3f} | {rate['global_best']:.3f} | {_fmt(row['ratio_vs_global_best'])} | "
                               f"{_fmt(row['selector_ratio_vs_global_best'])} | {row['unmeasured_choices']} |")
        unmeasured = [f"- `{mesh}`: not measured: {why}" for mesh, why in other["unmeasured"].items()]

        pins = [f"- `{rel}`: `{sha}`" for rel, sha in ctx.p["pinned_sha256"].items()]
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"sidecar: `{ctx.out['sidecar']}`  ", f"seeds: {seeds}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}, k: {K}  ",
                 f"selector: idea 46's `{ARM}` arm, trained here on the training fold  ",
                 f"global best (idea 14's definition, whole sidecar): `{ctx.out['global_best']}`  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.  ", f"Idea 29: {IDEA_29_NOTE}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**", "",
                 f"Calibration found thresholds for the selector tier on {feasible['selector']}/{units} units and for the kNN tier on "
                 f"{feasible['knn']}/{units}. An infeasible tier never fires.", "",
                 "| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | "
                 "rate selector | rate kNN | rate global best | unmeasured choices |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.", "",
                 "## Tiers", "",
                 "Pass rate: held-out views in the tier whose choice keeps the retention target. The target is "
                 f"{FIT['retention']} on the default entrant's headroom, with a fit precision of {FIT['precision']} at confidence "
                 f"{FIT['confidence']}. A flat view is one where that headroom is under {FIT['epsilon_flat']}, which includes every view "
                 "the default entrant wins. The fit's precision bound counts only non-flat views, but the policy also runs on flat ones. "
                 "The kNN tier is fitted on all calibration views but runs only on those the selector tier rejects. Reported, not gated.", "",
                 "| split | seed | tier | thresholds | calibration precision / CP lower / coverage | held-out views | of which flat | "
                 "non-flat pass rate | flat pass rate | tier cost | selector-only on those views | oracle on those views |",
                 "|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|", *tiers, "",
                 "## Folds", "",
                 "Pooled measured cost of constant choices on the held-out views. The default entrant is the policy's last tier, picked "
                 "on the training and calibration views. Reported, not gated.", "",
                 "| split | train views | calibration views | held-out views | default entrant | global best | per-view oracle | each entrant |",
                 "|---|---:|---:|---:|---|---:|---:|---|", *fold_lines, "",
                 "## Per shell", "",
                 "Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.", "",
                 "| split | seed | radius | held-out views | policy / global best | policy / selector | oracle / global best |",
                 "|---|---:|---:|---:|---:|---:|---:|", *shells, "",
                 "## Other meshes (reported, not gated)", "",
                 "The bunny's selector and thresholds. The kNN index and the default entrant are that mesh's own training views. "
                 "The selector has seen no pose of these meshes, and its radius input is outside the range it trained on wherever a "
                 "mesh's scale differs from the bunny's.", "",
                 "| mesh | split | seed | global best | default entrant | rate selector | rate kNN | rate global best | policy / global best | "
                 "selector / global best | unmeasured choices |",
                 "|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|", *other_lines, "", *unmeasured, "",
                 "## Pinned imports", "", *pins, ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=f"{PROVISIONAL}; {IDEA_29_NOTE}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config and the pinned hashes are parameters so that a change to either re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42],
                    config=json.loads(CONFIG.read_text(encoding="utf-8")), pinned_sha256=P.pinned_sha256()),
        # Directions, shells and rays are the control's (idea 14). Quick keeps a multiple of the
        # interleave modulus, so a direction stays in one fold.
        full=dict(views=1000, rays=64, epochs=60, other_meshes=list(CFG["other_meshes"])),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, other_meshes=list(CFG["other_meshes"])[:1]),
    ),
    stages=[poses_stage(), select_stage(), train_models(), calibrate_stage(), score_stage(), other_meshes_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
