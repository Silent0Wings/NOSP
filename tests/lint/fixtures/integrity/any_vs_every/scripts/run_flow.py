"""
Integrity self-test fixture N3 (SEEDED DEFECT): the declared gate says "every
pair", the spec decides on "any" pair -- idea 11 before 2026-10-10.
check_integrity must report verdict-matches-gate BROKEN.
"""
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_REPO = next(p for p in IDEA.parents if (p / "playground" / "_shared").is_dir())
sys.path.insert(0, str(_REPO / "playground" / "_shared"))

from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

GATE = "Gate 1: for every pair, net gain >= 1 % on at least one depth level"
GATE_SPEC = GateSpec(quantifier="any", unit="pair",
                     criteria=(Criterion("netGainPct", ">=", 1.0),),
                     quantifier_phrase="for every pair", min_units=6)


def summary(ctx):
    return ctx.decide_gate(GATE_SPEC.evaluate(ctx.out["rows"]))


PIPE = Pipeline(IDEA, gate=GATE, gate_spec=GATE_SPEC, params=Params(full={}),
                stages=[Stage("summary", summary)])

if __name__ == "__main__":
    PIPE.main()
