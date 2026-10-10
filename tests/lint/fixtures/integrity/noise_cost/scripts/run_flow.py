"""
Integrity self-test fixture N1 (SEEDED DEFECT): "model cost" simulated as the
oracle plus noise, the exact pattern of ideas 02-07 before 2026-10-10.
check_integrity must report no-fake-data BROKEN (oracle-plus-noise).
"""
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_REPO = next(p for p in IDEA.parents if (p / "playground" / "_shared").is_dir())
sys.path.insert(0, str(_REPO / "playground" / "_shared"))

from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402

GATE = "mean eta >= 0.85 on every seed x split"
GATE_SPEC = GateSpec(quantifier="every", unit="seed x split",
                     criteria=(Criterion("meanEta", ">=", 0.85),),
                     quantifier_phrase="on every seed x split", min_units=6)


def evaluate(ctx):
    sah, opt = np.asarray(ctx.out["sah"]), np.asarray(ctx.out["opt"])
    pred = opt + (sah - opt) * (0.1 + 0.05 * np.random.randn(len(sah)))
    eta = float(np.mean((sah - pred) / (sah - opt)))
    return {"rows": [{"unit": "s/1", "meanEta": eta}]}


def summary(ctx):
    return ctx.decide_gate(GATE_SPEC.evaluate(ctx.out["rows"]))


PIPE = Pipeline(IDEA, gate=GATE, gate_spec=GATE_SPEC, params=Params(full={}),
                stages=[Stage("eval", evaluate), Stage("summary", summary)])

if __name__ == "__main__":
    PIPE.main()
