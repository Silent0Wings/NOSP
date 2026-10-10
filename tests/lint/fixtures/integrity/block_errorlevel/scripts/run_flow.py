"""
Integrity self-test fixture (block_errorlevel): flow code identical to G1 (GateSpec decision, measured
rows read from a C++ tool's JSON, canonical launcher). Never run as a real flow;
check_integrity reads it statically and through --describe-gate.
"""
import json
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_REPO = next(p for p in IDEA.parents if (p / "playground" / "_shared").is_dir())
sys.path.insert(0, str(_REPO / "playground" / "_shared"))

import flow_common as fc  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

GATE = "M2: mean eta >= 0.85 (measured by the C++ evaluator) on every seed x split"
GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("meanEta", ">=", 0.85),),
    quantifier_phrase="on every seed x split",
    min_units=6, baseline="SAH (eta = 0) and the per-view oracle (eta = 1)")


def evaluate(ctx):
    out = ctx.stage_dir / "eval.json"
    fc.run([fc.BIN / "nosp_eval.exe", "--out", out], log=ctx.stage_dir / "eval.log")
    return {"rows": json.loads(out.read_text(encoding="utf-8"))["rows"]}


def summary(ctx):
    return ctx.decide_gate(GATE_SPEC.evaluate(ctx.out["rows"]))


PIPE = Pipeline(IDEA, gate=GATE, gate_spec=GATE_SPEC, params=Params(full=dict(views=1000, seeds=[1, 2, 3])),
                stages=[Stage("eval", evaluate), Stage("summary", summary)])

if __name__ == "__main__":
    PIPE.main()
