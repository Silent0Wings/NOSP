"""
Idea 03 - camera-frame split family (family 2), declared on the shared pipeline
engine (rebuild: .ignore/implementation/plan_fake_data_idea_03.md).

The stages are the shared root-split flow (_shared/family_root.py): measured
family-2 labels (subFamily in {right, up, forward}, t) from PATH.nospfam, an MLP
exported to ONNX, nosp_pred_eval on its own predictions (the camera basis is
rebuilt from each view's pose) and on the best constant (subFamily, t).

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import family_root as F  # type: ignore # noqa: E402
from pipeline import Params, Pipeline  # type: ignore # noqa: E402

PIPE = Pipeline(
    IDEA,
    gate=F.gate_text(F.CAMERA_FRAME),
    params=Params(**F.PARAMS),
    stages=F.stages(F.CAMERA_FRAME),
    gate_spec=F.gate_spec(F.CAMERA_FRAME),
)

if __name__ == "__main__":
    PIPE.main()
