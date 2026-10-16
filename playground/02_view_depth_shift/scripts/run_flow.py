"""
Idea 02 - view-depth shift model, declared on the shared pipeline engine
(rebuild: .ignore/implementation/plan_fake_data_idea_02.md).

Every number is measured: the camera-to-far view-depth slide (family 1, dense
CameraToFar mode, 64 stations) is collected by nosp_datagen into PATH.nospfam;
the model's own ONNX predictions and the best constant shift are scored by
nosp_pred_eval (rebuild + trace).

G2 (declared text wins, rule 4): on every seed x split the model's measured
per-view mean C/C_SAH is < 1 AND < the best constant shift's on the same views.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import csv
import json
import sys
from pathlib import Path
from statistics import mean, pstdev

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import family_root as F  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import model as M  # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

FAM = M.VIEW_DEPTH
DATAGEN_ARGS = ["--view-depth-range", "camera_to_far", "--view-depth-steps", "64"]
CONST_GRID = 41   # candidate constant ratios between the 5th and 95th label percentiles

GATE = ("wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift model "
        "beating SAH and the best constant shift on all 3 seeds x 2 splits (finalized in stage 'summary')")

SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("meanRatio", "<", 1.0), Criterion("beatsConstant", ">=", 1)),
    quantifier_phrase="on all 3 seeds x 2 splits",
    min_units=3 * len(F.SPLITS), model_scored=True,
    baseline="SAH (mean C/C_SAH = 1) and the best constant shift r chosen on train views",
    min_seeds_full=3,
    notes="meanRatio = per-view mean of measured C_pred / C_SAH (nosp_pred_eval views CSV); "
          "beatsConstant = meanRatio < the best constant's meanRatio on the same held-out views")


def _labels(ctx: Context) -> "F.Labels":
    try:
        return F.load_labels(Path(ctx.out["dataset"]), FAM)
    except F.LabelError as exc:
        raise Incomplete(f"no family-1 labels: {exc}")


def _prov(ctx: Context) -> dict:
    return json.loads(Path(ctx.out["dataset"] + ".provenance.json").read_text(encoding="utf-8"))


def precheck() -> Stage:
    """The narrow-band (frozen 19-step) view-depth headroom stored in the .nospds, for reference."""
    def fn(ctx: Context):
        lab = _labels(ctx)
        tok = _prov(ctx).get("split_families", "")
        if "view_depth:camera_to_far:" not in tok:
            raise Incomplete(f"dataset was not collected in the camera_to_far mode (split_families={tok!r})")
        vd = lab.records["viewDepthHeadroomPct"].astype(np.float64)
        ctx.metrics["narrow_band_mean_headroom_pct"] = round(float(vd.mean()), 4)
        print(f"narrow band (19 steps, stored label): mean view-depth headroom {vd.mean():.3f} % over "
              f"{len(vd)} views; split_families={tok}")
        return {"narrow_band_mean_headroom_pct": float(vd.mean())}
    return Stage("precheck", fn, "narrow-band view-depth headroom (stored label), and the dense mode is present")


def degenerate_lines(ctx, lab, prov):
    deg = ~np.isfinite(lab.costs)
    return [f"camera_to_far stations: {lab.costs.shape[1]} per view; {100 * deg.mean():.1f} % degenerate "
            f"(one-sided, kept as +inf; never the oracle)  "]


def train() -> Stage:
    def fn(ctx: Context):
        try:
            import torch  # noqa: F401
        except ImportError:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        lab = _labels(ctx)
        ratio = M.best_distance(lab) / M.centre_distances(lab, _prov(ctx))
        split_file = ctx.stage_dir / "split_indices.json"
        splits = {s: F.splits_for(lab, s) for s in F.SPLITS}
        split_file.write_text(json.dumps(splits), encoding="utf-8")
        exports = {}
        for split in F.SPLITS:
            for seed in ctx.p["seeds"]:
                info = M.train_one(lab, ratio, splits[split], seed=seed, epochs=ctx.p["epochs"],
                                   out_dir=ctx.stage_dir / split / f"seed{seed}", dataset=Path(ctx.out["dataset"]))
                print(f"{split} seed {seed}: train {info['train_views']} views, "
                      f"val ratio MAE {info.get('val_ratio_mae', float('nan')):.4f}")
                exports.setdefault(split, []).append(info)
        return {"onnx_exports": exports, "split_indices": str(split_file)}
    return Stage("train", fn, "MLP pose -> r = bestDistance / |camera - centre| per seed x split; ONNX")


def _split_indices(ctx: Context):
    return json.loads(Path(ctx.out["split_indices"]).read_text(encoding="utf-8"))


_CENTRE: dict = {}


def _encode(ctx: Context, split: str, export: dict):
    lab = _labels(ctx)
    _CENTRE["d"] = M.centre_distances(lab, _prov(ctx))
    test = _split_indices(ctx)[split]["test"]
    return M.encode(lab, test, Path(export["stats"])), test


def _decode(outputs, view_ids):
    return M.decoder(_CENTRE["d"])(outputs, view_ids)


def _views_mean_ratio(path: str) -> float:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return float(np.mean([float(r["pred_cost"]) / float(r["sah_cost_dataset"]) for r in rows]))


def baselines() -> Stage:
    """Best constant shift r: CONST_GRID candidate ratios between the 5th and 95th
    percentile of the train labels, each scored on the TRAIN views by nosp_pred_eval
    (exact, no proxy); the best one is then scored on the held-out views."""
    def fn(ctx: Context):
        import predict_onnx as po
        exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        lab = _labels(ctx)
        cd = M.centre_distances(lab, _prov(ctx))
        ratio = M.best_distance(lab) / cd
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        rows = []
        for split, sets in _split_indices(ctx).items():
            tr = np.asarray(sets["train"], np.int64)
            lo, hi = np.percentile(ratio[tr], [5, 95])
            cands = np.linspace(lo, hi, CONST_GRID)
            scores = []
            for k, r in enumerate(cands):
                pred = ctx.stage_dir / f"cand_{split}_{k:02d}.csv"
                po.write_predictions_csv(pred, "root", [[int(v), FAM.id, float(r * cd[v]), 0.0, 0.0, 0.0] for v in tr],
                                         onnx=Path("none"), model_sha256=f"constant-ratio:{r:.9g}",
                                         train_sha256=sha, eval_sha256=sha)
                prefix = ctx.stage_dir / f"cand_{split}_{k:02d}"
                proc = fc.run([exe, "--labels", ctx.out["dataset"], "--predictions", pred, "--out", prefix],
                              log=ctx.stage_dir / f"cand_{split}.log", ok_codes=(0, 1, 3))
                if proc.returncode == 3:
                    raise Incomplete(f"nosp_pred_eval could not score constant {r:.4f} on {split} train views")
                scores.append(_views_mean_ratio(str(prefix) + "_views.csv"))
            best = int(np.argmin(scores))
            r = float(cands[best])
            csv_path = ctx.stage_dir / f"const_{split}.csv"
            po.write_predictions_csv(csv_path, "root", [[int(v), FAM.id, float(r * cd[v]), 0.0, 0.0, 0.0]
                                                        for v in sets["test"]],
                                     onnx=Path("none"), model_sha256=f"best-constant-ratio:{r:.9g}",
                                     train_sha256=sha, eval_sha256=sha)
            prefix = ctx.stage_dir / f"const_{split}"
            proc = fc.run([exe, "--labels", ctx.out["dataset"], "--predictions", csv_path, "--out", prefix,
                           "--split-name", f"{split} best constant"],
                          log=ctx.stage_dir / f"const_{split}.log", ok_codes=(0, 1, 3))
            if proc.returncode == 3:
                raise Incomplete(f"nosp_pred_eval could not score the {split} constant")
            data = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
            rows.append({**data, "split": split, "ratio": r, "train_meanRatio": scores[best],
                         "meanRatio": _views_mean_ratio(str(prefix) + "_views.csv")})
        return {"baseline_results": rows}
    return Stage("baselines", fn, f"best constant shift r ({CONST_GRID} candidates, chosen on train views by "
                                  f"nosp_pred_eval), scored on held-out views")


def summary() -> Stage:
    def fn(ctx: Context):
        base = {b["split"]: b for b in ctx.out["baseline_results"]}
        units = []
        for r in ctx.out["eval_results"]:
            mr = _views_mean_ratio(r["views_csv"])
            units.append({**r, "meanRatio": mr, "beatsConstant": mr < base[r["split"]]["meanRatio"]})
        result = SPEC.evaluate([{"unit": u["unit"], "meanRatio": u["meanRatio"],
                                 "beatsConstant": u["beatsConstant"]} for u in units],
                               expected=len(ctx.p["seeds"]) * len(F.SPLITS))
        lines = [f"# {ctx.idea.name} — gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"gate: {SPEC.describe()}; G1 (audit): mean wide-band headroom "
                 f"{ctx.out['g1_mean_headroom_pct']:.3f} % (required >= {F.G1_MIN_HEADROOM_PCT} %)", "",
                 f"**Verdict: {result.verdict} — {result.passed}/{result.total} runs pass**", "",
                 "| split | seed | meanRatio C/C_SAH (GATE) | beats const | costRatio | meanEta | etaPooled | "
                 "regressions | degenerate |", "|---|---|---:|---|---:|---:|---:|---:|---:|"]
        for u in units:
            lines.append(f"| {u['split']} | {u['seed']} | {u['meanRatio']:.5f} | {'yes' if u['beatsConstant'] else 'no'} | "
                         f"{u['costRatio']:.5f} | {u['meanEta']:.4f} | {u['etaPooled']:.4f} | "
                         f"{u['regressionCount']} | {u['degenerateCount']} |")
        for s, b in base.items():
            lines.append(f"| {s} | const r={b['ratio']:.4f} | {b['meanRatio']:.5f} | — | {b['costRatio']:.5f} | "
                         f"{b['meanEta']:.4f} | {b['etaPooled']:.4f} | {b['regressionCount']} | {b['degenerateCount']} |")
        lines.append("")
        for split in F.SPLITS:
            su = [u for u in units if u["split"] == split]
            if not su:
                continue
            gap = [u["meanRatio"] - base[split]["meanRatio"] for u in su]
            lines.append(f"- **{split}**: meanRatio {mean([u['meanRatio'] for u in su]):.5f} ± "
                         f"{pstdev([u['meanRatio'] for u in su]):.5f}; model - best constant "
                         f"{mean(gap):+.5f} ± {pstdev(gap):.5f} (negative = model cheaper)")
            ctx.metrics[f"meanRatio_{split}"] = round(mean([u["meanRatio"] for u in su]), 5)
            ctx.metrics[f"meanRatio_const_{split}"] = round(base[split]["meanRatio"], 5)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(**F.PARAMS),
    stages=[
        S.datagen(families="view_depth", datagen_args=DATAGEN_ARGS),
        precheck(),
        F.audit(FAM, degenerate_lines),
        F.reaudit(FAM),
        train(),
        S.onnx_predictions("root", F.SPLITS, _encode, _decode),
        S.measured_eval(F.REQUIRED_ETA, label_key="dataset"),
        baselines(),
        summary(),
    ],
    gate_spec=SPEC,
)

if __name__ == "__main__":
    PIPE.main()
