"""
Integrity self-test fixture N7 (SEEDED DEFECT): the verdict is hand-written with
ctx.decide(...) instead of GateSpec.evaluate + ctx.decide_gate.
check_integrity must report verdict-matches-gate BROKEN.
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


def summary(ctx):
    passed = sum(1 for r in ctx.out["rows"] if r["meanEta"] >= 0.85)
    return ctx.decide("PASS" if passed > 0 else "FAIL", passed=passed, total=len(ctx.out["rows"]))


PIPE = Pipeline(IDEA, gate=GATE, gate_spec=GATE_SPEC, params=Params(full={}),
                stages=[Stage("summary", summary)])

if __name__ == "__main__":
    PIPE.main()
