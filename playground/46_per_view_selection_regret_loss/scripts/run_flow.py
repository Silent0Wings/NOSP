"""
Idea 46 - per-view selection trained on regret, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_per_view_selection_regret_loss.md

Builds the selector idea 14 only motivated: pose -> the cheapest structure. Two arms per
seed x split, the same model and minibatches, different loss:

    ce       cross-entropy on the measured winner: a near-tie is a full error
    regret   expected extra cost versus the view's best structure: a near-tie costs little

  01_poses     nosp_datagen --dump-poses, idea 14's orbit: 1000 directions x 6 shells
  02_select    nosp_structsel: every pose through every entrant -> .nospstruct sidecar
  03_precheck  idea 14's threshold: below a view-dependence index of 0.05 no selector is opened
  04_train     every arm, seed and split -> ONNX bound to the sidecar
  05_score     the deployed graphs' choices on held-out views, looked up in the sidecar
  06_summary   gate_summary.md + PASS/FAIL (GateSpec)

Every cost is measured (rule 9): this flow generates its sidecar and traces nothing itself. Every
arm and baseline reads the same sidecar, so one tool, the same views and rays, the same Ct and Ci.
It builds no tree, so it has none of its own to check against BruteForceIndex.

The gate is PROVISIONAL: its thresholds are the plan's proposal and await owner confirmation.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import selector_core as C  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_selector as TR  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "selector.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
SPLITS = tuple(CFG["splits"])
ARMS = tuple(CFG["arms"])

GATE = ("for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views <= 0.985, "
        "and pooled regret-arm cost / pooled CE-arm cost <= 1.0")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("ratio_vs_global_best", "<=", CFG["gate_max_ratio_vs_global_best"]),
              Criterion("ratio_vs_ce", "<=", CFG["gate_max_ratio_vs_ce"]),),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the global best is one of the entrants a selector can choose on every view
    baseline="global best entrant (uniform-grid on the bunny): idea 14's definition, Ok on every view with the "
             "lowest mean composite over the whole sidecar",
    notes="pooled measured sidecar cost of the deployed graph's choices over the held-out views; "
          "thresholds proposed by the plan, awaiting owner confirmation")

PROVISIONAL = "PROVISIONAL: the gate's thresholds await owner confirmation"
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # plan Stage 3 Item 4: the repository's frozen cost weights
WEIGHT_TOL = 1e-6                    # the sidecar stores them as f32
THREADS = max(1, os.cpu_count() or 1)  # the sidecar is thread-invariant, so this only changes wall time
BUCKET, DEPTH, BINS = 8, 12, 16      # idea 14's nosp_structsel flags


# -- helpers --------------------------------------------------------------------------

def _load(ctx: Context):
    try:
        poses = C.read_poses(Path(ctx.out["poses"]))
        table = C.read_cost_table(Path(ctx.out["sidecar"]))
        C.pair_checked(poses, table)
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc
    return poses, table


def _split(poses: C.Poses, name: str):
    try:
        return C.split_views(poses, name, **CFG["splits"][name])
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def fold_baselines(table: C.CostTable, train_rows: np.ndarray, heldout_rows: np.ndarray) -> Dict[str, Any]:
    """What constant choices measure on a fold. Reported, never gated: the gate's baseline is the
    table's global best. train_best is what a flow could know without the held-out views."""
    train_means = table.costs[train_rows].mean(axis=0)
    return {"train_views": int(len(train_rows)), "heldout_views": int(len(heldout_rows)),
            "train_best": table.entrants[int(np.argmin(train_means))],
            "heldout_constants": {e: float(table.costs[heldout_rows, i].mean()) for i, e in enumerate(table.entrants)},
            "heldout_oracle": float(table.costs[heldout_rows].min(axis=1).mean()),
            "heldout_global_best": float(table.global_best_costs[heldout_rows].mean())}


def gate_rows(results: Mapping[str, Mapping[str, Mapping[str, Mapping[str, float]]]],
              splits: Sequence[str], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed x split, from pooled measured costs. A NaN fails its criterion."""
    rows = []
    for split in splits:
        for seed in seeds:
            arms = results[split][str(seed)]
            regret, ce = arms["regret"], arms["ce"]
            rows.append({"unit": f"{split}/{seed}", "ratio_vs_global_best": regret["ratio_vs_global_best"],
                         "ratio_vs_ce": regret["pooled_cost"] / ce["pooled_cost"]})
    return rows


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(value, digits)


def _write_choices(path: Path, table: C.CostTable, rows: np.ndarray, scored: Mapping[str, Any], *, onnx: Path,
                   model_sha: str, train_sha: str, eval_sha: str) -> po.PredictionProvenance:
    """The model's choice per view, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_choices v1", "# mode=structure_choice", f"# train_dataset_sha256={train_sha}",
             f"# eval_dataset_sha256={eval_sha}", f"# model_sha256={model_sha}", "viewId,entrant,measuredCost"]
    for view, choice, cost in zip(rows, scored["choices"], scored["chosen_costs"]):
        lines.append(f"{int(view)},{table.entrants[int(choice)]},{float(cost):.17g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_choice", rows=len(rows),
                                   model_sha256=model_sha, train_dataset_sha256=train_sha, eval_dataset_sha256=eval_sha)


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


def precheck_stage() -> Stage:
    """Rule 4: is there any view dependence to learn? Idea 14's own threshold. A quick run reports
    the index and continues, since it has to prove the wiring of the stages after this one."""
    def fn(ctx: Context):
        poses, table = _load(ctx)
        if abs(table.traversal_cost - EXPECTED_CT) > WEIGHT_TOL or abs(table.intersection_cost - EXPECTED_CI) > WEIGHT_TOL:
            raise fc.StepFailed(f"sidecar measured with Ct {table.traversal_cost}, Ci {table.intersection_cost}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        vdi = table.view_dependence_index
        threshold = CFG["precheck_min_view_dependence"]
        ctx.metrics["view_dependence_index"] = round(vdi, 4)
        _finite_metric(ctx, "oracle_gain_pct", table.oracle_gain_pct, 3)
        ctx.metrics["views_won_outside_entrants"] = float(table.wins_outside_entrants)
        lines = [f"# {ctx.idea.name} - pre-check ({ctx.mode} run)", "", f"views: {len(poses.view_ids)}  ",
                 f"global best: `{table.global_best}`  ", f"view-dependence index: {vdi:.4f} (required >= {threshold})  ",
                 f"oracle gain over the global best: {table.oracle_gain_pct:.3f} %  ",
                 f"views won outside {list(table.entrants)}: {table.wins_outside_entrants}", ""]
        (ctx.stage_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        if vdi < threshold and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: view-dependence index {vdi:.4f} < {threshold}, "
                             f"so no selector is opened; {PROVISIONAL}", {"view_dependence_index": round(vdi, 4)})
        return {"global_best": table.global_best}
    return Stage("precheck", fn, f"view-dependence index >= {CFG['precheck_min_view_dependence']} (rule 4)")


def train_models() -> Stage:
    def fn(ctx: Context):
        if C.torch is None:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        poses, table = _load(ctx)
        encoded = C.encode_poses(poses)
        sidecar = Path(ctx.out["sidecar"])
        models: Dict[str, Dict[str, Dict[str, str]]] = {}
        for split in SPLITS:
            train_rows, _ = _split(poses, split)
            for seed in ctx.p["seeds"]:
                for arm in ARMS:
                    info = TR.train_arm(arm, encoded, table, train_rows, seed=seed, epochs=ctx.p["epochs"], cfg=CFG,
                                        out_dir=ctx.stage_dir / split / f"seed{seed}" / arm, sidecar=sidecar)
                    print(f"{split} seed {seed} {arm}: loss {info['first_train_loss']:.4f} -> "
                          f"{info['final_train_loss']:.4f} on {info['train_views']} views", flush=True)
                    models.setdefault(split, {}).setdefault(str(seed), {})[arm] = info["onnx"]
        return {"models": models}
    return Stage("train", fn, "every arm x seed x split, same init and minibatches -> ONNX bound to the sidecar")


def score_stage() -> Stage:
    """Fairness (plan Stage 3 Item 4): every arm and baseline reads the same sidecar on the same
    held-out views. The graph that runs is the exported file, and it must name this sidecar."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model "
                             "cannot be run (rule 9: no stand-in predictions)")
        poses, table = _load(ctx)
        encoded = C.encode_poses(poses)
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        results: Dict[str, Any] = {}
        folds: Dict[str, Any] = {}
        provenance = []
        for split in SPLITS:
            train_rows, heldout = _split(poses, split)
            folds[split] = fold_baselines(table, train_rows, heldout)
            for seed in ctx.p["seeds"]:
                for arm in ARMS:
                    onnx = Path(ctx.out["models"][split][str(seed)][arm])
                    train_sha = po.train_dataset_sha(onnx)
                    if train_sha != sidecar_sha:
                        raise fc.StepFailed(f"{onnx} was not trained on {ctx.out['sidecar']}")
                    selector = C.OnnxSelector(onnx)
                    scored = C.evaluate(selector, poses, table, heldout)
                    prov = _write_choices(ctx.stage_dir / f"{split}_seed{seed}_{arm}.csv", table, heldout, scored, onnx=onnx,
                                          model_sha=selector.sha256, train_sha=train_sha, eval_sha=sidecar_sha)
                    provenance.append(prov.__dict__)
                    keep = {k: v for k, v in scored.items() if k not in ("choices", "chosen_costs")}
                    keep["latency_us"] = C.single_pose_latency_us(selector, encoded[heldout], repeats=CFG["latency_repeats"])
                    keep["onnx_bytes"] = onnx.stat().st_size
                    results.setdefault(split, {}).setdefault(str(seed), {})[arm] = keep
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"folds": folds, "results": results}, indent=2), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "the deployed graphs' choices on held-out views -> measured sidecar cost")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results, folds = data["results"], data["folds"]
        seeds = list(ctx.p["seeds"])
        rows = gate_rows(results, SPLITS, seeds)
        result = GATE_SPEC.evaluate(rows, expected=len(SPLITS) * len(seeds))

        table, shells, latency, sizes = [], [], [], []
        by_unit = {r["unit"]: r for r in rows}
        for split in SPLITS:
            for seed in seeds:
                arms = results[split][str(seed)]
                regret, ce = arms["regret"], arms["ce"]
                unit = by_unit[f"{split}/{seed}"]
                ctx.metrics[f"unmeasured_choices_{split}_seed{seed}"] = float(regret["unmeasured_choices"] + ce["unmeasured_choices"])
                _finite_metric(ctx, f"ratio_vs_global_best_{split}_seed{seed}", unit["ratio_vs_global_best"])
                _finite_metric(ctx, f"ratio_vs_ce_{split}_seed{seed}", unit["ratio_vs_ce"])
                oracle_ratio = regret["pooled_oracle"] / regret["pooled_global_best"]
                table.append(f"| {split} | {seed} | {unit['ratio_vs_global_best']:.5f} | {unit['ratio_vs_ce']:.5f} | "
                             f"{ce['ratio_vs_global_best']:.5f} | {oracle_ratio:.5f} | {regret['winner_accuracy']:.3f} / "
                             f"{ce['winner_accuracy']:.3f} | {regret['mean_relative_regret']:.4f} / "
                             f"{ce['mean_relative_regret']:.4f} | {regret['unmeasured_choices']} / {ce['unmeasured_choices']} |")
                for shell, reg in regret["per_shell"].items():
                    other = ce["per_shell"][shell]
                    shells.append(f"| {split} | {seed} | {reg['radius']:.4f} | {reg['views']} | {reg['ratio_vs_global_best']:.5f} | "
                                  f"{other['ratio_vs_global_best']:.5f} | {reg['pooled_oracle'] / reg['pooled_global_best']:.5f} |")
                latency += [regret["latency_us"], ce["latency_us"]]
                sizes += [regret["onnx_bytes"], ce["onnx_bytes"]]
        ctx.metrics["inference_latency_us_median"] = round(float(np.median(latency)), 2)
        ctx.metrics["selector_onnx_bytes"] = float(max(sizes))

        fold_lines = []
        for split, fold in folds.items():
            constants = ", ".join(f"`{e}` {v:.1f}" for e, v in fold["heldout_constants"].items())
            fold_lines.append(f"| {split} | {fold['train_views']} | {fold['heldout_views']} | `{fold['train_best']}` | "
                              f"{fold['heldout_global_best']:.1f} | {fold['heldout_oracle']:.1f} | {constants} |")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"sidecar: `{ctx.out['sidecar']}`  ", f"seeds: {seeds}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}  ",
                 f"global best (idea 14's definition, whole sidecar): `{ctx.out['global_best']}`  ",
                 f"gate: {GATE}  ", f"{PROVISIONAL}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**", "",
                 "| split | seed | regret / global best | regret / CE | CE / global best | oracle / global best | "
                 "winner accuracy regret / CE | mean relative regret regret / CE | unmeasured choices regret / CE |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|", *table, "",
                 "Only the first two ratios decide. A choice with no measured cost makes its pooled cost NaN, and that unit fails.", "",
                 "## Folds", "",
                 "Pooled measured cost of constant choices on the held-out views. Reported, not gated.", "",
                 "| split | train views | held-out views | best on training views | global best | per-view oracle | each entrant |",
                 "|---|---:|---:|---|---:|---:|---|", *fold_lines, "",
                 "## Per shell", "",
                 "Means are heavy-tailed across shells, so the pooled gate is mostly the near shells.", "",
                 "| split | seed | radius | held-out views | regret / global best | CE / global best | oracle / global best |",
                 "|---|---:|---:|---:|---:|---:|---:|", *shells, "",
                 "## What a selector costs", "",
                 f"- Inference: median {float(np.median(latency)):.1f} us for one pose on the CPU, ONNX Runtime, over every graph.",
                 f"- Selector size: {max(sizes)} bytes of ONNX.",
                 "- Memory and build time of keeping the entrants resident: **not measured**. nosp_structsel records neither, "
                 "and no number stands in for them (rule 9). Neither is in the composite.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=PROVISIONAL)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42],
                    config=json.loads(CONFIG.read_text(encoding="utf-8"))),
        # Directions, shells and rays are the control's (idea 14). Quick keeps a multiple of the
        # interleave modulus, so a direction stays in one fold.
        full=dict(views=1000, rays=64, epochs=60, precheck_stops=True),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, precheck_stops=False),
    ),
    stages=[poses_stage(), select_stage(), precheck_stage(), train_models(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
