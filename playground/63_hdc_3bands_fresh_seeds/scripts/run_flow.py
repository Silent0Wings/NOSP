"""
Idea 63 -- CONFIRMATION of idea 23 on 8 more FRESH seeds (passing-ideas review 2026-11-07,
owner round 7; gate in .ignore/owner_decisions.md "Round 7 confirmation-idea gates" item 5,
declared before any code or run). Idea 23 passed 8/8 on this machine, but the same declared
run failed 7/8 on the other machine (seed 303, cap 0.446): per-seed cap results swing with
floating-point rounding, so 8/8 was about a 1-in-3 draw. The ONLY change vs idea 23 is the
seed list: 1101, 1202, 1303, 1404, 1505, 1606, 1707, 1808 (disjoint from ideas 18-24).
Same dataset, configs, stages and gate. Idea 23 and its outputs are untouched.

Idea 23 -- CONFIRMATION of idea 21 (3 Fourier bands) on 8 FRESH seeds (owner decision
2026-10-18, entry model1-3bands-confirmation). Idea 21 passed 8/8 only on its re-run after
the seeding fix (model1-first-seed-nondeterminism), and changing the init alone moved
per-seed numbers by up to 0.3. The ONLY change vs idea 21 is the seed list, declared here
before the first run: 101, 202, 303, 404, 505, 606, 808, 909 (disjoint from idea 21's).
Same dataset, config, stages and gate. Idea 21 and its outputs are untouched.

Idea 21 -- the 3-band variant (idea 19) re-run with 8 SEEDS (owner decision 2026-10-18):
ideas 18-20 showed a per-seed spread (cap_holdout 0.49-0.80 within one setting) as large as the
band effect, so 3 seeds could not separate the settings. Same stages, same 3 bands, same
both-splits gate on EVERY one of the 8 seeds (declared before the run).
Idea 19 -- idea 18 (idea 01's axis-split Model 1 on high_depth_complexity) with ONE
change aimed at unseen view regions: the pose's Fourier encoding uses 3 bands
instead of 6 (both split configs; owner decision 2026-10-17). High-frequency bands
fit seen views and extrapolate poorly -- idea 18's symptom (interleaved pooled eta
0.887 / 0.881 / 0.887, cap_holdout 0.645 / 0.440 / 0.457).

GATE (declared before the first run, owner decision): for EVERY seed, the
interleaved run passes nosp_eval's own M2 gate (mean eta >= 0.85, exactly idea 18's
criterion) AND the cap_holdout pooled eta is > 0.514 (idea 18's mean across seeds).
A variant that buys cap_holdout with the interleaved result is a FAIL, never progress.
Idea 18 and its outputs are untouched.
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

REQUIRED_ETA = 0.85
SPLITS = {"interleaved": "configs/model1_generalizer.yaml",
          "cap_holdout": "configs/model1_cost_aware.yaml"}


CAP_ETA_MIN = 0.514  # idea 18's cap_holdout pooled eta, mean over seeds (0.6454 / 0.4404 / 0.4565)

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("interleaved_pass", ">=", 1), Criterion("cap_holdout_eta_pooled", ">", CAP_ETA_MIN)),
    quantifier_phrase="for every seed:",
    min_units=8, model_scored=True, min_seeds_full=8,
    baseline="idea 18 (6 Fourier bands): interleaved passes, cap_holdout pooled eta 0.514")


def both_splits_summary(name: str = "summary") -> Stage:
    """Idea-local decision (the owner's both-splits gate), from the shared nosp_eval rows."""
    def fn(ctx):
        rows = ctx.out["eval_results"]
        units, lines = [], []
        for seed in ctx.p["seeds"]:
            inter = [r for r in rows if r["seed"] == seed and r["split"] == "interleaved"]
            cap = [r for r in rows if r["seed"] == seed and r["split"] == "cap_holdout"]
            if len(inter) != 1 or len(cap) != 1:
                raise fc.StepFailed(f"seed {seed}: expected one interleaved and one cap_holdout eval row")
            unit = {"unit": f"seed {seed}", "interleaved_pass": 1 if inter[0]["passed"] else 0,
                    "cap_holdout_eta_pooled": float(cap[0]["eta_pooled"])}
            units.append(unit)
            ctx.metrics[f"interleaved_eta_pooled_seed{seed}"] = round(float(inter[0]["eta_pooled"]), 4)
            ctx.metrics[f"cap_holdout_eta_pooled_seed{seed}"] = round(unit["cap_holdout_eta_pooled"], 4)
            lines.append(f"| {seed} | {float(inter[0]['eta_pooled']):.4f} | {'yes' if inter[0]['passed'] else 'no'} | "
                         f"{unit['cap_holdout_eta_pooled']:.4f} | > {CAP_ETA_MIN} |")
        result = GATE_SPEC.evaluate(units)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join([
            f"# {ctx.idea.name} -- both-splits gate ({ctx.mode} run)", "",
            f"**Verdict: {result.verdict}** -- every seed: interleaved passes nosp_eval (eta >= {REQUIRED_ETA}) AND "
            f"cap_holdout pooled eta > {CAP_ETA_MIN}", "",
            "| seed | interleaved pooled eta | interleaved passes | cap_holdout pooled eta | needed |",
            "|---:|---:|---|---:|---|", *lines, ""]) + "\n", encoding="utf-8")
        return ctx.decide_gate(result, report="gate_summary.md",
                               note="; ".join(f"{u['unit']}: interleaved pass {u['interleaved_pass']}, cap eta "
                                              f"{u['cap_holdout_eta_pooled']:.4f}" for u in units))
    return Stage(name, fn, "both-splits gate: interleaved keeps passing AND cap_holdout improves")


def seeds_arg(ctx):
    return ",".join(str(s) for s in ctx.p["seeds"])


def prediction_provenance(name: str = "provenance") -> Stage:
    """Idea-local (idea01-prediction-provenance, 2026-10-17): record which trained model
    produced each prediction CSV that nosp_eval scores -- the seed's checkpoints/best.npz
    (what export_predictions.py loads) with its sha256 -- so the model-scored gate is
    traceable. Kept out of _shared so no other verdict goes stale."""
    files = {"interleaved": "m2_predictions_interleaved.csv", "cap_holdout": "m2_predictions_cap_holdout.csv"}

    def fn(ctx):
        provenance = []
        dataset_sha = fc.sha256_file(Path(ctx.out["dataset"]))
        for i, seed in enumerate(ctx.p["seeds"]):
            for split, csv_name in files.items():
                ckpt = Path(ctx.out["run_dirs"][split][i]) / "checkpoints" / "best.npz"
                csv_path = Path(ctx.out["predictions"][str(seed)]) / csv_name
                if not ckpt.is_file() or not csv_path.is_file():
                    raise fc.StepFailed(f"seed {seed} {split}: missing {ckpt if not ckpt.is_file() else csv_path}")
                provenance.append({"csv": str(csv_path), "onnx": "", "checkpoint": str(ckpt), "mode": "root",
                                   "rows": None, "model_sha256": fc.sha256_file(ckpt),
                                   "train_dataset_sha256": dataset_sha, "eval_dataset_sha256": dataset_sha})
        return {"prediction_provenance": provenance}

    return Stage(name, fn, "record model sha256 + prediction CSV per seed x split (integrity)")


PIPE = Pipeline(
    IDEA,
    gate=(f"for every seed: interleaved passes nosp_eval (mean eta >= {REQUIRED_ETA}) and cap_holdout pooled eta "
          f"> {CAP_ETA_MIN}"),
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=[1101, 1202, 1303, 1404, 1505, 1606, 1707, 1808], epochs=None),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=3),
    ),
    stages=[
        S.datagen(),
        S.headroom_audit(group_by_radius=True),
        S.train_model1(SPLITS),
        S.export_predictions("configs/model1_generalizer.yaml"),
        prediction_provenance(),
        S.nosp_eval(REQUIRED_ETA, list(SPLITS)),
        both_splits_summary(),
        # diagnostics: run after the decision, never change it
        S.run_script("knn_baseline", "scripts/knn_baseline.py",
                     lambda c: ["--dataset", c.out["dataset"], "--out", c.stage_dir / "knn_baseline.md"],
                     doc="kNN / constant learnability baseline"),
        S.run_script("direction_encoding", "scripts/experiment_direction_encoding.py",
                     lambda c: ["--dataset", c.out["dataset"], "--seeds", seeds_arg(c),
                                "--strategy", "interleaved"]
                     + (["--epochs", str(c.p["epochs"])] if c.p.get("epochs") else []),
                     report="direction_encoding.md", doc="direction+log-dist+rot6d encoding"),
    ],
)

HDC_DATASET = IDEA.parent / "_cache" / "datasets" / "hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds"

if __name__ == "__main__":
    # Full mode: the high_depth_complexity dataset is THE input (never a bunny
    # collection). Quick mode keeps idea 01's small bunny smoke dataset.
    if "--dataset" not in sys.argv and "--quick" not in sys.argv:
        sys.argv += ["--dataset", str(HDC_DATASET)]
    PIPE.main()
