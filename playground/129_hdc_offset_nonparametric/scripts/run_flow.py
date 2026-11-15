"""
Idea 129 -- idea 21's Model 1 offset on hdc, with a train-chosen constant and two non-parametric offset arms.

On the hdc mesh the axis head has nothing to learn; what fails is the offset on unseen cap views (seed 1337 cap eta
0.389 in ideas 19 and 21). A non-parametric learner does not extrapolate: it falls back to offsets it has seen.

Arms (each fitted on the training views of a split only; the axis is the train-chosen constant axis):
  const_train   the constant plane (HeadroomAudit's rule on training views). REPORTED ABLATION, not gated.
  knn_offset    k nearest training views in pose space, k from 1 to 16 chosen on the repo's validation fold (sp.val).
                Target: the best offset on the constant axis, per training view.
  gbdt_offset   the hand-written numpy booster on the pose features, same target (always numpy).
  resmlp        idea 21's ResMLP, REPORTED from idea 21's full outputs (never decides, never re-trained here).

GATE (declared by the owner 2026-11-15, plan section 2 as answered): the hdc Model 1 cap-holdout gate of ideas 18-23,
applied to each GATED arm (knn_offset, gbdt_offset): every seed's interleaved nosp_eval pass (mean eta >= 0.85) and
every seed's cap_holdout pooled eta > 0.514, decided per arm with the worst seed (GateSpec, every gated arm). A gated
arm that passes but whose worst-seed cap eta is at or below const_train's is recorded unearned (per arm); the verdict
is kept.

Measured numbers come from nosp_eval.exe on each arm's own predictions. The dataset, the splits and the cost vectors
come from the shared dataset_preprocessor (loaded in place). Nothing is copied from idea 21.
"""
import json
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
sys.path.insert(0, str(IDEA / "scripts"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
import hdc_offset_np_core as Q  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

CFG = Q.load_config(IDEA / "configs" / "hdc_offset_np.json")
IDEA21 = IDEA.parent / "21_axis_split_model1_hdc_3bands_8seeds"
HDC_DATASET = IDEA.parent / "_cache" / "datasets" / "hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds"
REPORTED_LABEL = "idea 21 ResMLP"


def check_pin(ctx, key: str, actual: str) -> None:
    """Full runs refuse a filled pin that does not match what actually ran. Empty pins stay allowed (the main session
    fills them later)."""
    pinned = CFG["pins"][key]
    if ctx.mode == "full" and pinned and pinned != actual:
        raise fc.StepFailed(f"pins.{key} is {pinned} but the sha256 of this run is {actual}")


def predict_arms(name: str = "predict") -> Stage:
    """Fit the arms per seed x split on the training views (k on the validation fold); write each arm's m2 CSV on the
    held-out test views. The fit is deterministic, so every seed gives the same numbers (the seed only names folders)."""
    def fn(ctx):
        import dataset_preprocessor as dp  # shared engine, loaded in place (flow_common put it on sys.path)
        dataset = Path(ctx.out["dataset"])
        try:
            prep = dp.prepare(dataset, distance_multiplier=1.0, tau=0.5, cap_threshold=Q.CAP_THRESHOLD)
        except Exception as exc:  # noqa: BLE001 -- any failure to read the dataset is an ERROR verdict, not a crash
            raise fc.StepFailed(f"dataset_preprocessor.prepare failed: {type(exc).__name__}: {exc}")
        records = prep.records
        feat = dp.normalize_poses(records, prep.stats).astype(np.float64)
        ratio = Q.cell_cost_ratio(records["costVector"], records["sahCost"])
        view_ids = np.asarray(records["pose"]["viewpointId"], dtype=np.int64)
        dataset_sha = fc.sha256_file(dataset)
        check_pin(ctx, "dataset_sha256", dataset_sha)

        predictions = {arm: {} for arm in Q.NEW_ARMS}
        provenance = []
        usage_rows = []
        for seed in ctx.p["seeds"]:
            seed_dir = ctx.stage_dir / f"seed{seed}"
            seed_dir.mkdir(parents=True, exist_ok=True)
            for split in Q.SPLITS:
                sp = prep.splits[split]
                train = np.asarray(sp.train, dtype=np.int64)
                val = np.asarray(sp.val, dtype=np.int64)
                query = np.asarray(sp.test, dtype=np.int64)
                try:
                    params, preds = Q.train_arms(feat, ratio, train, val, query, ctx.p["arms"])
                except Exception as exc:  # noqa: BLE001
                    raise fc.StepFailed(f"train_arms failed for {split} seed {seed}: {type(exc).__name__}: {exc}")
                fit_path = seed_dir / f"fit_{split}.json"
                fit_path.write_text(json.dumps({"split": split, "dataset_sha256": dataset_sha, **params},
                                               indent=2, sort_keys=True), encoding="utf-8")
                fit_sha = fc.sha256_file(fit_path)
                const_cell = params["constant"]["cell"]
                for arm in Q.NEW_ARMS:
                    usage = Q.cell_usage(preds[arm]["axis"], preds[arm]["offset"], const_cell)
                    usage_rows.append({"arm": arm, "seed": seed, "split": split, **usage})
                    csv_path = seed_dir / arm / f"m2_predictions_{split}.csv"
                    comments = [
                        "idea 129 hdc offset, non-parametric arms (scripts/hdc_offset_np_core.py)",
                        f"arm={arm} split={split} seed={seed} train_rows={params['train_rows']} "
                        f"validation_rows={params['val_rows']} test_rows={params['query_rows']}",
                        f"train_dataset_sha256={dataset_sha} eval_dataset_sha256={dataset_sha}",
                        f"fit={fit_path.relative_to(ctx.root).as_posix()} fit_sha256={fit_sha}",
                        "columns=viewId,axis,offset (HEADERLESS); cpp_lookup=axis*51+round(offset*50) clamped to [0,50]",
                    ]
                    n = Q.write_arm_csv(csv_path, view_ids[query], preds[arm]["axis"], preds[arm]["offset"], comments)
                    rel = csv_path.relative_to(ctx.root).as_posix()
                    predictions[arm].setdefault(str(seed), {})[split] = rel
                    provenance.append({"csv": rel, "onnx": "", "checkpoint": fit_path.relative_to(ctx.root).as_posix(),
                                       "mode": "root", "rows": n, "model_sha256": fit_sha,
                                       "train_dataset_sha256": dataset_sha, "eval_dataset_sha256": dataset_sha,
                                       "arm": arm})

        ctx.stage_dir.mkdir(parents=True, exist_ok=True)
        table = ["# cell usage per arm (reported only)", "",
                 "| arm | seed | split | distinct cells | share differing from constant cell |", "|---|---:|---|---:|---:|"]
        table += [f"| {u['arm']} | {u['seed']} | {u['split']} | {u['distinct_cells']} | "
                  f"{u['share_differing_from_constant']:.4f} |" for u in usage_rows]
        (ctx.stage_dir / "cell_usage.md").write_text("\n".join(table) + "\n", encoding="utf-8")
        return {"predictions": predictions, "prediction_provenance": provenance, "cell_usage": usage_rows}
    return Stage(name, fn, "const_train, knn_offset, gbdt_offset per seed x split (train views, k on sp.val)")


def eval_arms(name: str = "eval") -> Stage:
    """nosp_eval.exe on every arm's CSV: per arm x seed x split."""
    def fn(ctx):
        tool = fc.BIN / "nosp_eval.exe"
        check_pin(ctx, "tool_sha256", fc.sha256_file(tool))
        rows = []
        for arm in Q.NEW_ARMS:
            for seed in ctx.p["seeds"]:
                for split in Q.SPLITS:
                    csv_path = ctx.root / ctx.out["predictions"][arm][str(seed)][split]
                    report = ctx.stage_dir / arm / f"seed{seed}_{split}.md"
                    report.parent.mkdir(parents=True, exist_ok=True)
                    proc = fc.run([tool, "--dataset", ctx.out["dataset"],
                                   "--predictions", csv_path, "--out", report,
                                   "--split-name", f"{arm} {split} seed={seed}",
                                   "--required-eta", str(Q.REQUIRED_ETA)],
                                  log=ctx.stage_dir / f"eval_{arm}_seed{seed}_{split}.log", ok_codes=(0, 1))
                    row = S.parse_eval_report(report)
                    row.update(arm=arm, seed=seed, split=split, passed=proc.returncode == 0)
                    rows.append(row)
        return {"eval_results": rows}
    return Stage(name, fn, f"nosp_eval per arm x seed x split (pooled eta >= {Q.REQUIRED_ETA})")


def gate_decision(name: str = "gate") -> Stage:
    def fn(ctx):
        try:
            gated = Q.arm_gate_rows(ctx.out["eval_results"], ctx.p["seeds"], Q.GATED_ARMS)
            ablation = Q.arm_gate_rows(ctx.out["eval_results"], ctx.p["seeds"], (Q.ABLATION_ARM,))[0]
        except ValueError as exc:
            raise fc.StepFailed(str(exc))
        result = Q.GATE_SPEC.evaluate(gated)
        unearned = Q.per_arm_unearned(gated, ablation)
        note = "; ".join(f"{arm} {msg}" for arm, msg in unearned.items() if msg)
        for r in gated + [ablation]:
            ctx.metrics[f"{r['unit']}_cap_holdout_eta_min_seed"] = round(r["cap_holdout_eta_min_seed"], 4)
            ctx.metrics[f"{r['unit']}_interleaved_pass_all_seeds"] = r["interleaved_pass_all_seeds"]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text(Q.summary_markdown(ctx.mode, result, gated, ablation, unearned,
                                             ctx.out["cell_usage"]), encoding="utf-8")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage(name, fn, "gate: every gated arm, worst seed (idea 21's cap-holdout gate)")


def resmlp_reference(name: str = "resmlp_reference") -> Stage:
    """REPORTED only: idea 21's ResMLP pooled etas, read from idea 21's full-run nosp_eval reports if they exist.
    Nothing is re-trained or copied, and nothing here decides the verdict."""
    def fn(ctx):
        base = fc.output_root(IDEA21, "full")
        found = sorted(base.rglob("seed*_*.md")) if base.is_dir() else []
        report = ctx.stage_dir / "resmlp_reference.md"
        ctx.stage_dir.mkdir(parents=True, exist_ok=True)
        lines = [f"# {REPORTED_LABEL} (reported, not decided)", ""]
        values = {}
        if not found:
            lines.append(f"Not measured in this run: no idea 21 full nosp_eval reports under `{base}`. "
                         "No number is copied.")
        else:
            lines += ["| report | pooled eta |", "|---|---:|"]
            for path in found:
                eta = S.parse_eval_report(path)["eta_pooled"]
                values[path.name] = eta
                lines.append(f"| {path.relative_to(base).as_posix()} | {eta:.4f} |")
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"resmlp_reference": values, "resmlp_reference_report": report.relative_to(ctx.root).as_posix()}
    return Stage(name, fn, "idea 21 ResMLP reference (reported only)")


PIPE = Pipeline(
    IDEA,
    gate=Q.GATE + " " + Q.GATE_NOTE,
    gate_spec=Q.GATE_SPEC,
    params=Params(
        common=dict(shells=CFG["common"]["shells"], datagen_seed=CFG["common"]["datagen_seed"],
                    arms=CFG["arms"]),
        full=dict(views=CFG["full"]["views"], rays=CFG["full"]["rays"], seeds=CFG["full"]["seeds"]),
        quick=dict(views=CFG["quick"]["views"], rays=CFG["quick"]["rays"], seeds=CFG["quick"]["seeds"]),
    ),
    stages=[
        S.datagen(),
        predict_arms(),
        eval_arms(),
        gate_decision(),
        resmlp_reference(),
    ],
)

if __name__ == "__main__":
    # Full mode uses the high_depth_complexity dataset (never a bunny collection); quick keeps the small generated one.
    if "--dataset" not in sys.argv and "--quick" not in sys.argv:
        sys.argv += ["--dataset", str(HDC_DATASET)]
    PIPE.main()
