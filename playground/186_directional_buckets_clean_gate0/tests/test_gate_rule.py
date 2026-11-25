"""Idea 186 gate-rule tests: GateSpec and the pure report helpers on synthetic rows. No binaries.
Run: tools/training/.venv/Scripts/python.exe -m pytest playground/186_directional_buckets_clean_gate0/tests -q"""
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
sys.path.insert(0, str(IDEA.parents[0] / "_shared"))
sys.path.insert(0, str(SCRIPTS))

import report as R  # noqa: E402
from gate_spec import GateSpec  # noqa: E402


def _spec():
    import run_flow as F  # noqa: E402  (declarations only; main is guarded)
    return F.GATE_SPEC


def test_boundary_4_99_fails_and_5_00_passes():
    spec = _spec()
    assert isinstance(spec, GateSpec)
    fail = spec.evaluate([{"unit": "run", "pooled_improvement": 0.0499}], expected=1)
    passed = spec.evaluate([{"unit": "run", "pooled_improvement": 0.05}], expected=1)
    assert fail.verdict != "PASS"
    assert passed.verdict == "PASS"


def test_nan_never_passes():
    spec = _spec()
    res = spec.evaluate([{"unit": "run", "pooled_improvement": float("nan")}], expected=1)
    assert res.verdict != "PASS"


def _row(static, arm):
    base = {"scene": "S01", "face": 0, "winner": 0, "ties": 1}
    for k in R.NUMERIC:
        base[k] = 1.0
    base["static_pe_ray"], base["arm_pe_ray"] = static, arm
    return base


def test_pooled_is_ratio_of_sums():
    rows = [_row(10.0, 9.0), _row(30.0, 20.0)]
    # 1 - (9 + 20) / (10 + 30) = 0.275
    assert math.isclose(R.pooled(rows), 0.275)


def test_pooled_empty_is_nan():
    assert math.isnan(R.pooled([]))


def test_review_only_on_pass_under_one_point():
    assert R.review_note(0.052, {"C_LEAF": 0.051, "C_ALL": 0.02}, passed=True).startswith("REVIEW")
    assert R.review_note(0.09, {"C_LEAF": 0.02, "C_ALL": 0.03}, passed=True) == ""
    assert R.review_note(0.052, {"C_LEAF": 0.051}, passed=False) == ""


def test_overfit_keys():
    rows = [_row(10.0, 9.0)]
    assert set(R.overfit(rows)) == {"P_B", "P_S", "P_E"}
