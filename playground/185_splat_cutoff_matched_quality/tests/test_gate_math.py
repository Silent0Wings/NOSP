"""Pure tests of gate A (gate_spec from _shared; no run, no torch)."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import gate_math as GM  # noqa: E402

# Idea 33's eval_summary.json (363 views), recorded keys.
RAW_TELEPORT_KEYS = 23661057
ORACLE_KEYS = 23814561
MATCHED_TELEPORT_KEYS = 33742075


def _row(name, frac, minp, red, beats_teleport, beats_const=0, beats_table=0):
    # 33 did not record its keys against the constant or the table, so those beats are set to 0 here.
    return {"unit": name, "frac_views_at_40db": frac, "min_psnr_db": minp, "key_reduction_vs_b0": red,
            "beats_base_const": beats_const, "beats_base_teleport": beats_teleport,
            "beats_base_table": beats_table, "mean_eta": 0.5}


def test_raw_teleport_comparison_recorded_in_33_is_not_beaten():
    # The oracle uses more keys than the raw teleport: 23,814,561 > 0.95 * 23,661,057.
    assert GM.beats(ORACLE_KEYS, RAW_TELEPORT_KEYS) == 0


def test_matched_teleport_comparison_is_beaten_by_the_oracle():
    assert GM.beats(ORACLE_KEYS, 0.99 * MATCHED_TELEPORT_KEYS) == 1


def test_thirty_three_heads_fail_gate_a():
    # 33's recorded head numbers (plan section 2): scalar 0.9862 at 40 dB, grid 0.9614.
    teleport_beat = GM.beats(ORACLE_KEYS, RAW_TELEPORT_KEYS)
    rows = [_row("model_scalar", 0.9862, 37.71, 0.1718, teleport_beat),
            _row("model_grid", 0.9614, 34.97, 0.1538, teleport_beat)]
    result = GM.evaluate_gate(rows)
    assert result.verdict == "FAIL"
    assert result.passed == 0


def test_one_arm_that_meets_every_test_passes():
    rows = [_row("model_scalar", 0.995, 36.0, 0.2, 1, 1, 1), _row("model_grid", 0.5, 20.0, 0.0, 0)]
    assert GM.evaluate_gate(rows).verdict == "PASS"


def test_quality_alone_is_not_enough():
    rows = [_row("model_scalar", 0.995, 36.0, 0.2, 0), _row("model_grid", 0.995, 36.0, 0.2, 0)]
    assert GM.evaluate_gate(rows).verdict == "FAIL"


def test_beats_needs_five_percent_fewer_keys():
    assert GM.beats(94.0, 100.0) == 1
    assert GM.beats(96.0, 100.0) == 0


def test_eta_skips_views_where_oracle_removes_nothing():
    b0 = [10.0, 10.0]
    orc = [8.0, 10.0]
    arm = [9.0, 9.0]
    assert abs(GM.eta_mean(b0, orc, arm) - 0.5) < 1e-12


def test_gate_spec_quantifier_text():
    assert GM.GATE_SPEC.quantifier_phrase == "at least one network arm"
    assert GM.GATE_SPEC.min_units == 2
