"""
Integrity self-test fixture N6 (SEEDED DEFECT): a model is trained, but nothing
ever reads its outputs -- the verdict comes from elsewhere ("decorative training").
check_integrity must report no-fake-data BROKEN (decorative-training).
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_REPO = next(p for p in IDEA.parents if (p / "playground" / "_shared").is_dir())
sys.path.insert(0, str(_REPO / "playground" / "_shared"))

from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

GATE = "mean eta >= 0.85 on every seed x split"
GATE_SPEC = GateSpec(quantifier="every", unit="seed x split",
                     criteria=(Criterion("meanEta", ">=", 0.85),),
                     quantifier_phrase="on every seed x split", min_units=6)


def train_model(ctx):
    checkpoint = ctx.stage_dir / "model.pt"
    checkpoint.write_bytes(b"")
    return {"trained_checkpoint": str(checkpoint)}


def summary(ctx):
    return ctx.decide_gate(GATE_SPEC.evaluate(ctx.out["rows"]))


PIPE = Pipeline(IDEA, gate=GATE, gate_spec=GATE_SPEC, params=Params(full={}),
                stages=[Stage("train", train_model), Stage("summary", summary)])

if __name__ == "__main__":
    PIPE.main()
