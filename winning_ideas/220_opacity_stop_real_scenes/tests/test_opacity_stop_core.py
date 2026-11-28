"""Idea 220 -- the helpers and the gate arithmetic on small made-up numbers. No GPU, no scene files, no tool."""
from __future__ import annotations

import math
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_SCRIPTS = IDEA / "scripts"
_SHARED = IDEA.parent / "_shared"
for _p in (_SHARED, _SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("run_flow_220", str(_SCRIPTS / "run_flow.py"))
FLOW = _ilu.module_from_spec(_spec)
sys.modules["run_flow_220"] = FLOW
_spec.loader.exec_module(FLOW)  # noqa: E402  (reads the config; the gate spec is the real one)
from gate_spec import spec_consistency_errors  # noqa: E402


def test_stop_floor_values():
    assert STOP.stop_floor_db("stop:0.03") == 30.45  # rounded down: the guarantee is 30.457 dB
    assert STOP.stop_floor_db("stop:0.01") == 40.0
    assert STOP.stop_floor_db("stop:0.1") == 20.0


def test_stop_level_rejects_bad_specs():
    for bad in ("none", "cut:0.5", "stop:0", "stop:1.0", "stop:abc"):
        try:
            STOP.stop_level(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad!r}")


def test_all_at_level():
    assert STOP.all_at_level([35.0, 36.2, 50.0], 35.0)
    assert not STOP.all_at_level([35.0, 34.99], 35.0)
    assert not STOP.all_at_level([], 35.0)
    assert not STOP.all_at_level([float("nan"), 40.0], 35.0)


def test_gate_row_three_legs():
    ok = STOP.gate_row("bonsai", 0.9, 0.99, [36.0] * 96, 35.0)
    assert ok == {"unit": "bonsai", "median_ratio_below_1": 1.0, "ci_upper_below_1": 1.0,
                  "all_views_at_level": 1.0}
    upper_over = STOP.gate_row("bonsai", 0.9, 1.01, [36.0] * 96, 35.0)
    assert upper_over["ci_upper_below_1"] == 0.0
    one_low = STOP.gate_row("bonsai", 0.9, 0.99, [36.0] * 95 + [34.9], 35.0)
    assert one_low["all_views_at_level"] == 0.0
    slower = STOP.gate_row("bonsai", 1.0, 0.99, [36.0] * 96, 35.0)
    assert slower["median_ratio_below_1"] == 0.0  # equal is not faster


def test_gate_decides_every_scene_on_toy_rows():
    passing = [STOP.gate_row(n, 0.8, 0.9, [36.0] * 96, 35.0) for n in ("bonsai", "truck", "garden", "stump")]
    res = FLOW.GATE_SPEC.evaluate(passing)
    assert res.verdict == "PASS", (res, passing[0])
    one_fails = passing[:3] + [STOP.gate_row("stump", 0.8, 0.9, [36.0] * 95 + [30.0], 35.0)]
    assert FLOW.GATE_SPEC.evaluate(one_fails).verdict == "FAIL"


def test_gate_spec_quantifier_phrase_is_in_the_gate_text():
    assert spec_consistency_errors(FLOW.GATE_SPEC.to_dict(), FLOW.GATE) == []


def test_bootstrap_is_seeded_and_repeatable():
    vals = [0.8, 0.9, 1.0, 0.85, 0.95, 0.88, 0.91]
    a = STOP.split_bootstrap_ci(vals, resamples=300, seed=22004)
    b = STOP.split_bootstrap_ci(vals, resamples=300, seed=22004)
    assert a == b
    lo, hi = a
    assert min(vals) <= lo <= hi <= max(vals)


def _row(x, y, z):
    return {"pos_x": x, "pos_y": y, "pos_z": z, "tgt_x": 0.0, "tgt_y": 0.0, "tgt_z": 0.0}


def test_separation_floor_two_degrees():
    ref_dirs = STOP.directions([_row(0.0, 0.0, 1.0)])
    one_deg = math.sin(math.radians(1.0))
    close = STOP.directions([_row(one_deg, 0.0, math.cos(math.radians(1.0)))])
    far = STOP.directions([_row(math.sin(math.radians(3.0)), 0.0, math.cos(math.radians(3.0)))])
    assert STOP.separation_problems(close, ref_dirs, 2.0) != []
    assert STOP.separation_problems(far, ref_dirs, 2.0) == []
    assert STOP.separation_problems([], ref_dirs, 2.0) != []


def test_check_twin():
    assert STOP.check_twin(1.01, 0.015)
    assert not STOP.check_twin(1.02, 0.015)
    assert not STOP.check_twin(float("nan"), 0.015)


def test_lost_part_summary():
    s = STOP.lost_part_summary([0.0, 0.01, 0.2], 0.005)
    assert s["views"] == 3
    assert s["over_threshold"] == 2
    assert s["max_share"] == 0.2
    assert STOP.lost_part_summary([], 0.005)["views"] == 0


def test_arm_specs_rules():
    good = [{"name": "full", "spec": "none"}, {"name": "stop_t03", "spec": "stop:0.03"}]
    assert STOP.arm_specs(good) is None
    assert STOP.arm_specs([{"name": "stop_t03", "spec": "stop:0.03"}]) is not None
    assert STOP.arm_specs([{"name": "full", "spec": "none"}, {"name": "x", "spec": "cut:0.5"}]) is not None
    assert STOP.arm_specs([{"name": "full", "spec": "none"}, {"name": "full", "spec": "none"}]) is not None
