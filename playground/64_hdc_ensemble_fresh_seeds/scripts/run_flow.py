"""
Idea 64 -- CONFIRMATION of idea 24 on 8 FRESH ensembles (passing-ideas review 2026-11-07,
owner round 7; gate in .ignore/owner_decisions.md "Round 7 confirmation-idea gates" item 6,
declared before any code or run). Idea 24 passed 4/4 on this machine, but the same declared
run failed 3/4 on the other machine (E4 cap 0.390). The ONLY changes vs idea 24: 32 fresh
seeds 2001..2032 (disjoint from every earlier idea), so 8 ensembles E1 = 2001-2004 ...
E8 = 2029-2032, and the unit minimums that follow (8 ensembles, 32 seeds). Same K, combining
rule, dataset, configs, stages and gate. Idea 24 and its outputs are untouched.

Idea 24 -- seed ENSEMBLES of the 3-band axis-split Model 1 on high_depth_complexity
(owner decision 2026-10-18, entry model1-hdc-next-step).

Ideas 21 (re-run) and 23 trained the 3-band config on 16 seeds after the seeding fix:
interleaved passed 16/16, cap_holdout pooled eta > 0.514 on 15/16 (seed 303: 0.446).
Only the initialization differs between those seeds, so the remaining failure is
seed-to-seed variance. An ensemble averages that variance away at inference time.

DECLARED BEFORE THE FIRST RUN:
  * config: idea 21's 3-band configs, unchanged (same dataset, same training).
  * 16 fresh seeds 1001..1016, disjoint from every earlier idea's seeds.
  * K = 4 members per ensemble, grouped in seed order:
      E1 = 1001-1004, E2 = 1005-1008, E3 = 1009-1012, E4 = 1013-1016.
  * combination (tools/training/export_predictions.py, comma-separated runs):
      axis   = argmax of the MEAN over members of softmax(axis_logits)
      offset = MEAN over members of split_offset
  * GATE: for EVERY ensemble, the interleaved run passes nosp_eval's M2 gate (mean eta
    >= 0.85) AND the cap_holdout pooled eta is > 0.514 -- idea 21's criteria, applied to
    ensembles instead of single seeds.

Diagnostics after the decision (never change it): every one of the 16 members is also
exported and scored on its own, so the ensemble can be compared with its members on
the same seeds; plus idea 21's kNN baseline. Ideas 18-23 and their outputs are untouched.
"""
import hashlib
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

SPLITS = {"interleaved": "configs/model1_generalizer.yaml", "cap_holdout": "configs/model1_cost_aware.yaml"}
REQUIRED_ETA = 0.85
CAP_ETA_MIN = 0.514  # idea 18's cap_holdout pooled eta, mean over seeds (0.6454 / 0.4404 / 0.4565)
ENSEMBLE_SIZE = 4
FILES = {"interleaved": "m2_predictions_interleaved.csv", "cap_holdout": "m2_predictions_cap_holdout.csv"}

GATE_SPEC = GateSpec(
    quantifier="every", unit="ensemble",
    criteria=(Criterion("interleaved_pass", ">=", 1), Criterion("cap_holdout_eta_pooled", ">", CAP_ETA_MIN)),
    quantifier_phrase="for every ensemble:",
    min_units=8, model_scored=True, min_seeds_full=32,
    baseline=("single 3-band models (ideas 21 re-run + 23): interleaved 16/16, "
              "cap_holdout pooled eta > 0.514 on 15/16"))


def ensembles(ctx):
    """[(name, [member index into ctx.p['seeds']])], consecutive groups of ENSEMBLE_SIZE."""
    seeds = ctx.p["seeds"]
    if len(seeds) % ENSEMBLE_SIZE:
        raise fc.StepFailed(f"{len(seeds)} seeds is not a multiple of the ensemble size {ENSEMBLE_SIZE}")
    return [(f"E{k + 1}", list(range(k * ENSEMBLE_SIZE, (k + 1) * ENSEMBLE_SIZE)))
            for k in range(len(seeds) // ENSEMBLE_SIZE)]


def ensemble_export(name: str = "export") -> Stage:
    def fn(ctx):
        preds = {}
        for ens, idx in ensembles(ctx):
            out = ctx.stage_dir / ens
            fc.run([fc.PY, fc.TRAINING / "export_predictions.py", "--dataset", ctx.out["dataset"],
                    "--run-interleaved", ",".join(ctx.out["run_dirs"]["interleaved"][i] for i in idx),
                    "--run-cap", ",".join(ctx.out["run_dirs"]["cap_holdout"][i] for i in idx),
                    "--config", ctx.idea / SPLITS["interleaved"], "--outdir", out],
                   cwd=fc.TRAINING, log=ctx.stage_dir / f"export_{ens}.log")
            preds[ens] = str(out)
        return {"ensemble_predictions": preds}
    return Stage(name, fn, f"export_predictions.py per ensemble of {ENSEMBLE_SIZE} (mean softmax / mean offset)")


def prediction_provenance(name: str = "provenance") -> Stage:
    """Which trained models produced each scored CSV: every member's best.npz with its sha256.
    model_sha256 of an ensemble = sha256 over its members' sha256s in member order."""
    def fn(ctx):
        provenance = []
        dataset_sha = fc.sha256_file(Path(ctx.out["dataset"]))
        for ens, idx in ensembles(ctx):
            for split, csv_name in FILES.items():
                ckpts = [Path(ctx.out["run_dirs"][split][i]) / "checkpoints" / "best.npz" for i in idx]
                csv_path = Path(ctx.out["ensemble_predictions"][ens]) / csv_name
                for p in ckpts + [csv_path]:
                    if not p.is_file():
                        raise fc.StepFailed(f"{ens} {split}: missing {p}")
                member_shas = [fc.sha256_file(p) for p in ckpts]
                provenance.append({
                    "csv": str(csv_path), "onnx": "", "checkpoint": ";".join(str(p) for p in ckpts),
                    "mode": "root", "rows": None,
                    "model_sha256": hashlib.sha256("".join(member_shas).encode("ascii")).hexdigest(),
                    "member_sha256": member_shas,
                    "member_seeds": [ctx.p["seeds"][i] for i in idx],
                    "train_dataset_sha256": dataset_sha, "eval_dataset_sha256": dataset_sha})
        return {"prediction_provenance": provenance}
    return Stage(name, fn, "record every member's sha256 + the CSV per ensemble x split (integrity)")


def ensemble_eval(name: str = "eval") -> Stage:
    def fn(ctx):
        rows = []
        for ens, idx in ensembles(ctx):
            for split, csv_name in FILES.items():
                report = ctx.stage_dir / f"{ens}_{split}.md"
                report.parent.mkdir(parents=True, exist_ok=True)
                proc = fc.run([fc.BIN / "nosp_eval.exe", "--dataset", ctx.out["dataset"],
                               "--predictions", Path(ctx.out["ensemble_predictions"][ens]) / csv_name,
                               "--out", report, "--split-name", f"{split} {ens}",
                               "--required-eta", str(REQUIRED_ETA)],
                              log=ctx.stage_dir / f"eval_{ens}_{split}.log", ok_codes=(0, 1))
                row = S.parse_eval_report(report)
                row.update(ensemble=ens, seeds=[ctx.p["seeds"][i] for i in idx], split=split,
                           passed=proc.returncode == 0)
                rows.append(row)
        return {"ensemble_eval_results": rows}
    return Stage(name, fn, f"nosp_eval per ensemble x split (mean eta >= {REQUIRED_ETA})")


def ensemble_summary(name: str = "summary") -> Stage:
    def fn(ctx):
        rows = ctx.out["ensemble_eval_results"]
        units, lines = [], []
        for ens, idx in ensembles(ctx):
            inter = [r for r in rows if r["ensemble"] == ens and r["split"] == "interleaved"]
            cap = [r for r in rows if r["ensemble"] == ens and r["split"] == "cap_holdout"]
            if len(inter) != 1 or len(cap) != 1:
                raise fc.StepFailed(f"{ens}: expected one interleaved and one cap_holdout eval row")
            unit = {"unit": ens, "interleaved_pass": 1 if inter[0]["passed"] else 0,
                    "cap_holdout_eta_pooled": float(cap[0]["eta_pooled"])}
            units.append(unit)
            ctx.metrics[f"interleaved_eta_pooled_{ens}"] = round(float(inter[0]["eta_pooled"]), 4)
            ctx.metrics[f"cap_holdout_eta_pooled_{ens}"] = round(unit["cap_holdout_eta_pooled"], 4)
            seeds = "/".join(str(ctx.p["seeds"][i]) for i in idx)
            lines.append(f"| {ens} | {seeds} | {float(inter[0]['eta_pooled']):.4f} | "
                         f"{'yes' if inter[0]['passed'] else 'no'} | {unit['cap_holdout_eta_pooled']:.4f} | > {CAP_ETA_MIN} |")
        result = GATE_SPEC.evaluate(units)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join([
            f"# {ctx.idea.name} -- ensemble gate ({ctx.mode} run)", "",
            f"**Verdict: {result.verdict}** -- every ensemble of {ENSEMBLE_SIZE}: interleaved passes nosp_eval "
            f"(eta >= {REQUIRED_ETA}) AND cap_holdout pooled eta > {CAP_ETA_MIN}", "",
            "| ensemble | member seeds | interleaved pooled eta | interleaved passes | cap_holdout pooled eta | needed |",
            "|---|---|---:|---|---:|---|", *lines, ""]) + "\n", encoding="utf-8")
        return ctx.decide_gate(result, report="gate_summary.md",
                               note="; ".join(f"{u['unit']}: interleaved pass {u['interleaved_pass']}, cap eta "
                                              f"{u['cap_holdout_eta_pooled']:.4f}" for u in units))
    return Stage(name, fn, "ensemble gate: every ensemble passes interleaved AND cap_holdout > 0.514")


def member_comparison(name: str = "member_comparison") -> Stage:
    """Diagnostic only (after the decision): each ensemble next to its own members."""
    def fn(ctx):
        members = ctx.out["eval_results"]
        ens_rows = ctx.out["ensemble_eval_results"]
        lines = ["# Ensemble vs its members (diagnostic; the verdict is decided by the summary stage)", "",
                 "| ensemble | split | ensemble pooled eta | member pooled eta (seed: eta) | members passing |",
                 "|---|---|---:|---|---:|"]
        for ens, idx in ensembles(ctx):
            for split in FILES:
                er = [r for r in ens_rows if r["ensemble"] == ens and r["split"] == split][0]
                ms = [r for s in (ctx.p["seeds"][i] for i in idx)
                      for r in members if r["seed"] == s and r["split"] == split]
                if split == "interleaved":
                    ok = sum(1 for r in ms if r["passed"])
                else:
                    ok = sum(1 for r in ms if float(r["eta_pooled"]) > CAP_ETA_MIN)
                lines.append(f"| {ens} | {split} | {float(er['eta_pooled']):.4f} | "
                             + ", ".join(f"{r['seed']}: {float(r['eta_pooled']):.4f}" for r in ms)
                             + f" | {ok}/{len(ms)} |")
        n_int = sum(1 for r in members if r["split"] == "interleaved" and r["passed"])
        n_cap = sum(1 for r in members if r["split"] == "cap_holdout" and float(r["eta_pooled"]) > CAP_ETA_MIN)
        n = len(ctx.p["seeds"])
        lines += ["", f"Single members: interleaved passes {n_int}/{n}, cap_holdout > {CAP_ETA_MIN} on {n_cap}/{n}."]
        (ctx.stage_dir / "member_comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"member_interleaved_passes": n_int, "member_cap_passes": n_cap}
    return Stage(name, fn, "diagnostic: ensemble vs its single members (member_comparison.md)")


PIPE = Pipeline(
    IDEA,
    gate=(f"for every ensemble: (of {ENSEMBLE_SIZE} models) interleaved passes nosp_eval (mean eta >= {REQUIRED_ETA}) and "
          f"cap_holdout pooled eta > {CAP_ETA_MIN}"),
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=list(range(2001, 2033)), epochs=None),
        quick=dict(views=40, rays=16, seeds=[2001, 2002, 2003, 2004], epochs=3),
    ),
    stages=[
        S.datagen(),
        S.headroom_audit(group_by_radius=True),
        S.train_model1(SPLITS),
        ensemble_export(),
        prediction_provenance(),
        ensemble_eval(),
        ensemble_summary(),
        # diagnostics: run after the decision, never change it
        S.export_predictions(SPLITS["interleaved"], name="member_export"),
        S.nosp_eval(REQUIRED_ETA, list(SPLITS), name="member_eval"),
        member_comparison(),
        S.run_script("knn_baseline", "scripts/knn_baseline.py",
                     lambda c: ["--dataset", c.out["dataset"], "--out", c.stage_dir / "knn_baseline.md"],
                     doc="kNN / constant learnability baseline"),
    ],
)

HDC_DATASET = IDEA.parent / "_cache" / "datasets" / "hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds"

if __name__ == "__main__":
    # Full mode: the high_depth_complexity dataset is THE input. Quick mode uses the
    # small bunny smoke dataset (never a result).
    if "--dataset" not in sys.argv and "--quick" not in sys.argv:
        sys.argv += ["--dataset", str(HDC_DATASET)]
    PIPE.main()
