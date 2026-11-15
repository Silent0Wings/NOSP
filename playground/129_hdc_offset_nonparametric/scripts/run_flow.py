"""
Idea 129 -- idea 21's Model 1 offset on hdc, with a train-chosen constant and two non-parametric offset arms.

On the hdc mesh the axis head has nothing to learn; what fails is the offset on unseen cap views (seed 1337 cap eta
0.389 in ideas 19 and 21). A non-parametric learner does not extrapolate: it falls back to offsets it has seen.

Arms (each fitted on the training views of a split only, axis constant = the train-chosen plane):
  const_train   the best constant cell (axis, offset) over the training views' cost ratios
  knn_offset    k nearest training views in pose space (k from 1 to 16, chosen on an inner split of the training views)
  gbdt_offset   gradient-boosted trees on the pose features (sklearn if importable, else a numpy implementation)
  resmlp        idea 21's ResMLP, REPORTED from idea 21's full outputs (never decides, never re-trained here)

GATE (PROPOSED, plan section 2, verbatim in hdc_offset_np_core.GATE): the hdc Model 1 cap-holdout gate of ideas
18-23, applied to each new arm: every seed's interleaved nosp_eval pass (mean eta >= 0.85) and every seed's
cap_holdout pooled eta > 0.514. Decided per arm with the worst seed (GateSpec, every arm). A PASS where const_train
is at least as good is recorded unearned, with the verdict kept.

The dataset, the splits and the cost ratios come from the shared dataset_preprocessor (loaded in place); every
verdict number is measured by nosp_eval.exe on the arm's own predictions. Nothing is copied from idea 21.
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


def predict_arms(name: str = "predict") -> Stage:
    """Fit the three new arms per seed x split on the training views; write each arm's m2 CSV (test views only)."""
    def fn(ctx):
        import dataset_preprocessor as dp  # shared engine, loaded in place (flow_common put it on sys.path)
        dataset = Path(ctx.out["dataset"])
        prep = dp.prepare(dataset, distance_multiplier=1.0, tau=0.5, cap_threshold=Q.CAP_THRESHOLD)
        records = prep.records
        feat = dp.normalize_poses(records, prep.stats).astype(np.float64)
        t = np.asarray(records["bestT"], dtype=np.float64)
        ratio = Q.cell_cost_ratio(records["costVector"])
        view_ids = np.asarray(records["pose"]["viewpointId"], dtype=np.int64)
        dataset_sha = fc.sha256_file(dataset)

        predictions = {arm: {} for arm in Q.NEW_ARMS}
        provenance = []
        for seed in ctx.p["seeds"]:
            seed_dir = ctx.stage_dir / f"seed{seed}"
            seed_dir.mkdir(parents=True, exist_ok=True)
            for split in Q.SPLITS:
                sp = prep.splits[split]
                query = np.asarray(sp.test, dtype=np.int64)
                params, preds = Q.train_arms(feat, t, ratio, sp.train, query, seed, ctx.p["arms"])
                fit_path = seed_dir / f"fit_{split}.json"
                fit_path.write_text(json.dumps({"split": split, "dataset_sha256": dataset_sha, **params},
                                               indent=2, sort_keys=True), encoding="utf-8")
                fit_sha = fc.sha256_file(fit_path)
                for arm in Q.NEW_ARMS:
                    csv_path = seed_dir / arm / f"m2_predictions_{split}.csv"
                    comments = [
                        "idea 129 hdc offset, non-parametric arms (scripts/hdc_offset_np_core.py)",
                        f"arm={arm} split={split} seed={seed} train_rows={params['train_rows']} "
                        f"test_rows={params['query_rows']}",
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
        return {"predictions": predictions, "prediction_provenance": provenance}
    return Stage(name, fn, "const_train, knn_offset, gbdt_offset per seed x split (train views only)")


def eval_arms(name: str = "eval") -> Stage:
    """nosp_eval.exe on every arm's CSV: per arm x seed x split."""
    def fn(ctx):
        rows = []
        for arm in Q.NEW_ARMS:
            for seed in ctx.p["seeds"]:
                for split in Q.SPLITS:
                    csv_path = ctx.root / ctx.out["predictions"][arm][str(seed)][split]
                    report = ctx.stage_dir / arm / f"seed{seed}_{split}.md"
                    report.parent.mkdir(parents=True, exist_ok=True)
                    proc = fc.run([fc.BIN / "nosp_eval.exe", "--dataset", ctx.out["dataset"],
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
            rows = Q.arm_gate_rows(ctx.out["eval_results"], ctx.p["seeds"])
        except ValueError as exc:
            raise fc.StepFailed(str(exc))
        result = Q.GATE_SPEC.evaluate(rows)
        note = Q.unearned_note(rows) if result.verdict == "PASS" else ""
        for r in rows:
            ctx.metrics[f"{r['unit']}_cap_holdout_eta_min_seed"] = round(r["cap_holdout_eta_min_seed"], 4)
            ctx.metrics[f"{r['unit']}_interleaved_pass_all_seeds"] = r["interleaved_pass_all_seeds"]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text(Q.summary_markdown(ctx.mode, result, rows, note), encoding="utf-8")
        return ctx.decide_gate(result, report="gate_summary.md", note=note)
    return Stage(name, fn, "gate: every new arm, worst seed (idea 21's cap-holdout gate)")


def resmlp_reference(name: str = "resmlp_reference") -> Stage:
    """REPORTED only: idea 21's ResMLP pooled etas, read from idea 21's full-run nosp_eval reports if they exist.
    Nothing is re-trained or copied, and nothing here decides the verdict."""
    def fn(ctx):
        base = fc.output_root(IDEA21, "full")
        found = sorted(base.rglob("seed*_*.md")) if base.is_dir() else []
        report = ctx.stage_dir / "resmlp_reference.md"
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
