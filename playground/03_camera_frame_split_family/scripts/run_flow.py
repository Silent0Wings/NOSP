"""
Idea 03 - Camera-frame split family, declared on the shared pipeline engine.

VOID (fake data, PLAYGROUND_RULES.md rule 9). The previous audit / train / eval
stages invented their numbers (random costs, oracle-plus-noise, constant offsets)
and have been removed. Until each stage is rebuilt on measured predictions
(.ignore/implementation/plan_fake_data_idea_03.md), this flow runs its real
dataset stage and then ends INCOMPLETE (exit 3). It never reports PASS or FAIL.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import stages as S  # type: ignore # noqa: E402
from pipeline import Params, Pipeline  # type: ignore # noqa: E402

PIPE = Pipeline(
    IDEA,
    gate=("camera-frame headroom >= 1 % over SAH (audit), then a trained camera-frame predictor clearing mean eta >= 0.85 on 3 seeds x 2 splits (finalized in stage 'eval')"),
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=20),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=3),
    ),
    stages=[
        S.datagen(),
        S.not_implemented("audit", "camera-frame orientation headroom audit; rebuild: plan_fake_data_idea_03.md"),
        S.not_implemented("reaudit", "go/no-go on camera-frame headroom; rebuild: plan_fake_data_idea_03.md"),
        S.not_implemented("train", "train camera-frame orientation predictor, 3 seeds x 2 splits; rebuild: plan_fake_data_idea_03.md"),
        S.not_implemented("eval", "rescore camera-frame split efficiency ratio; rebuild: plan_fake_data_idea_03.md"),
        S.not_implemented("summary", "m2_gate_summary.md + PASS/FAIL decision; rebuild: plan_fake_data_idea_03.md"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
