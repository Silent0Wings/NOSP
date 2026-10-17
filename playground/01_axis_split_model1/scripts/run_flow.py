"""
Idea 01 — axis-split Model 1, declared on the shared pipeline engine.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]

Gate: M2 — mean eta >= 0.85 (nosp_eval) on every seed x split.
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

REQUIRED_ETA = 0.85
SPLITS = {"interleaved": "configs/model1_generalizer.yaml",
          "cap_holdout": "configs/model1_cost_aware.yaml"}


GATE_SPEC = S.m2_gate_spec(REQUIRED_ETA, list(SPLITS), full_seeds=3)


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
    gate=f"M2: mean eta >= {REQUIRED_ETA} (nosp_eval) on every seed x split",
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=None),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=3),
    ),
    stages=[
        S.datagen(),
        S.headroom_audit(group_by_radius=True),
        S.train_model1(SPLITS),
        S.export_predictions("configs/model1_generalizer.yaml"),
        prediction_provenance(),
        S.nosp_eval(REQUIRED_ETA, list(SPLITS)),
        S.m2_summary(REQUIRED_ETA, list(SPLITS), GATE_SPEC),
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

if __name__ == "__main__":
    PIPE.main()
