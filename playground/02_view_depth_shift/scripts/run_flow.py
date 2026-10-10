"""
Idea 02 - View-depth shift model, declared on the shared pipeline engine.

VOID (fake data, PLAYGROUND_RULES.md rule 9). The previous audit / train / eval
stages invented their numbers (random costs, oracle-plus-noise, constant offsets)
and have been removed. Until each stage is rebuilt on measured predictions
(.ignore/implementation/plan_fake_data_idea_02.md), this flow runs its real
stage `deps` (unbuilt dependencies, named with their owner entries) and otherwise
runs its real dataset stage, then ends INCOMPLETE (exit 3). It never reports PASS or FAIL.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import subprocess
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import stages as S  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

SPLIT_FAMILY_HEADER = REPO / "include" / "nosp" / "spatial" / "SplitFamily.hpp"
DENSE_DATAGEN_FLAG = "--view-depth-steps"


def missing_dependencies() -> list[str]:
    """Each unbuilt dependency, named with its owner entry in todo.md."""
    missing = []
    if not SPLIT_FAMILY_HEADER.exists():
        missing.append("split-family-registry: include/nosp/spatial/SplitFamily.hpp does not exist")
    datagen = fc.BIN / "nosp_datagen.exe"
    help_text = ""
    if datagen.exists():
        proc = subprocess.run([str(datagen), "--help"], capture_output=True, text=True)
        help_text = proc.stdout + proc.stderr
    if DENSE_DATAGEN_FLAG not in help_text:
        missing.append("view-depth-camera-to-object-slide: nosp_datagen has no "
                       f"{DENSE_DATAGEN_FLAG} (64-station camera-to-far family)")
    if not (fc.BIN / "nosp_pred_eval.exe").exists():
        missing.append("measured-prediction-evaluator: build/bin/nosp_pred_eval.exe is not built")
    return missing


def deps(ctx):
    """Stops before any dataset is generated while a dependency is unbuilt."""
    missing = missing_dependencies()
    if missing:
        raise Incomplete("blocked by unbuilt dependencies: " + " | ".join(missing))
    return {"dependencies": "ok"}


PIPE = Pipeline(
    IDEA,
    gate=("wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift model beating SAH and the best constant shift on 3 seeds (finalized in stage 'eval')"),
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=20),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=3),
    ),
    stages=[
        Stage("deps", deps, "unbuilt dependencies stop the flow with INCOMPLETE before datagen"),
        S.datagen(),
        S.not_implemented("audit", "wide-band headroom audit; rebuild: plan_fake_data_idea_02.md"),
        S.not_implemented("reaudit", "go/no-go on wide-band headroom; rebuild: plan_fake_data_idea_02.md"),
        S.not_implemented("train", "train depth-shift model, 3 seeds x 2 splits; rebuild: plan_fake_data_idea_02.md"),
        S.not_implemented("eval", "rescore view-depth shift efficiency ratio; rebuild: plan_fake_data_idea_02.md"),
        S.not_implemented("summary", "m2_gate_summary.md + PASS/FAIL decision; rebuild: plan_fake_data_idea_02.md"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
