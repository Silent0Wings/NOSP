"""
Idea 01 — axis-split Model 1, declared on the shared pipeline engine.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]

Gate: M2 — mean eta >= 0.85 (nosp_eval) on every seed x split.
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import stages as S  # noqa: E402
from pipeline import Params, Pipeline  # noqa: E402

REQUIRED_ETA = 0.85
SPLITS = {"interleaved": "configs/model1_generalizer.yaml",
          "cap_holdout": "configs/model1_cost_aware.yaml"}


GATE_SPEC = S.m2_gate_spec(REQUIRED_ETA, list(SPLITS), full_seeds=3)


def seeds_arg(ctx):
    return ",".join(str(s) for s in ctx.p["seeds"])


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
