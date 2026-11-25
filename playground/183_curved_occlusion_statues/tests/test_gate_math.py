"""Idea 183 step 2: the gate's arithmetic on synthetic numbers (pure; no GPU, no tool, no run)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import gate_math as GM  # noqa: E402


def _views(values):
    return {str(i): float(v) for i, v in enumerate(values)}


def test_ratios_are_per_view_and_ordered():
    num = _views([50.0, 80.0, 30.0])
    den = _views([100.0, 100.0, 100.0])
    assert GM.ratios(num, den) == [0.5, 0.8, 0.3]


def test_ratios_reject_a_non_positive_denominator():
    with pytest.raises(ValueError):
        GM.ratios({"0": 1.0}, {"0": 0.0})


def test_bootstrap_is_deterministic_for_the_same_inputs():
    vals = [0.60 + 0.01 * i + (0.013 if i % 7 == 0 else 0.0) for i in range(40)]  # 40 distinct values
    a = GM.bootstrap_median(vals, 500, 20261830, "gate|m")
    b = GM.bootstrap_median(vals, 500, 20261830, "gate|m")
    assert a == b


def test_draw_index_depends_on_the_seed_and_stays_in_range():
    assert any(GM.draw_index(1337, "gate|m", r, i, 40) != GM.draw_index(2024, "gate|m", r, i, 40)
               for r in range(5) for i in range(5))
    assert all(0 <= GM.draw_index(1337, "s", r, i, 40) < 40 for r in range(3) for i in range(40))


def test_clear_win_passes_the_mesh():
    cell = GM.seed_cell({"1337": [0.5] * 20, "2024": [0.52] * 20, "7": [0.51] * 20}, 300, 20261830, "gate|x", 3)
    assert cell["worst_seed"] == "2024"
    assert cell["worst_median"] == 0.52
    assert cell["worst_hi"] < 1.0
    assert GM.mesh_passes(cell) is True


def test_worst_seed_decides_not_the_best():
    cell = GM.seed_cell({"1337": [0.5] * 20, "2024": [1.2] * 20, "7": [0.4] * 20}, 300, 20261830, "gate|x", 3)
    assert cell["worst_seed"] == "2024"
    assert GM.mesh_passes(cell) is False


def test_median_below_one_but_upper_end_above_one_fails():
    vals = [0.9, 1.1, 0.95, 1.2, 0.99, 1.3, 0.98]  # median 0.99; many resampled medians land above 1
    cell = GM.seed_cell({"1337": vals}, 2000, 20261830, "gate|y")
    assert cell["worst_median"] < 1.0
    assert cell["worst_hi"] >= 1.0
    assert GM.mesh_passes(cell) is False


def test_a_seed_with_a_lower_median_but_upper_end_above_one_fails_the_mesh():
    # seed 1337 has the LOWER median (0.99) but an upper end at or above 1; seed 2024 has the higher median (0.995) with
    # a tight range below 1. The worst-median seed alone would pass the mesh; the largest upper end over seeds fails it.
    per_seed = {"1337": [0.9, 1.1, 0.95, 1.2, 0.99, 1.3, 0.98], "2024": [0.995] * 20}
    cell = GM.seed_cell(per_seed, 2000, 20261830, "gate|z", 2)
    assert cell["worst_seed"] == "2024"
    assert cell["worst_median"] == pytest.approx(0.995)
    assert cell["worst_hi"] >= 1.0
    assert GM.mesh_passes(cell) is False


def test_seed_count_must_be_the_gates_three_in_full_mode():
    with pytest.raises(ValueError):
        GM.seed_cell({"1337": [0.5] * 5, "2024": [0.5] * 5}, 100, 1, "gate|w", expected_seeds=3)
    # quick mode passes None: one seed is allowed there
    assert GM.seed_cell({"1337": [0.5] * 5}, 100, 1, "gate|w", expected_seeds=None)["worst_seed"] == "1337"


def test_missing_mesh_cell_cannot_pass():
    assert GM.mesh_passes(None) is None


def test_gate_pass_four_of_five():
    res = {"armadillo": True, "happy_buddha": True, "lucy_2m5": True, "thai_statue_2m5": True, "dragon_res1": False}
    g = GM.gate_pass(res, 4, 5, list(res))
    assert g["gate_pass"] is True and g["passed"] == 4 and g["failed_meshes"] == ["dragon_res1"]


def test_gate_fails_three_of_five():
    res = {"armadillo": True, "happy_buddha": True, "lucy_2m5": True, "thai_statue_2m5": False, "dragon_res1": False}
    g = GM.gate_pass(res, 4, 5, list(res))
    assert g["gate_pass"] is False and g["passed"] == 3


def test_gate_rejects_a_mesh_count_that_does_not_match_of():
    with pytest.raises(ValueError):
        GM.gate_pass({}, 4, 5, ["a", "b"])


def test_aa_violation_gives_incomplete_not_fail():
    g = GM.gate_pass({"a": True, "b": True, "c": True, "d": True, "e": False}, 4, 5, list("abcde"))
    v, reason = GM.verdict(errors=[], incomplete=["A/A control outside its limits at a"], quick=False, gate=g)
    assert v == "INCOMPLETE" and "A/A" in reason


def test_verdict_mapping():
    g_pass = {"gate_pass": True, "passed": 4, "total": 5, "at_least": 4}
    g_fail = {"gate_pass": False, "passed": 3, "total": 5, "at_least": 4}
    assert GM.verdict(errors=[], incomplete=[], quick=False, gate=g_pass)[0] == "PASS"
    assert GM.verdict(errors=[], incomplete=[], quick=False, gate=g_fail)[0] == "FAIL"
    assert GM.verdict(errors=[], incomplete=[], quick=True, gate=g_pass)[0] == "INCOMPLETE"
    assert GM.verdict(errors=["no timing for dragon_res1"], incomplete=[], quick=False, gate=None)[0] == "ERROR"
    assert GM.verdict(errors=[], incomplete=["renderer is not the RTX 3080"], quick=False, gate=g_pass)[0] == "INCOMPLETE"
    assert GM.EXIT == {"PASS": 0, "FAIL": 4, "INCOMPLETE": 3, "ERROR": 1}


def test_quick_run_is_incomplete_even_when_the_gate_would_pass():
    v, reason = GM.verdict(errors=[], incomplete=[], quick=True,
                           gate={"gate_pass": True, "passed": 5, "total": 5, "at_least": 4})
    assert v == "INCOMPLETE" and "never a result" in reason


def test_disclaimer_is_read_from_gate_yaml():
    gate = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
    text = GM.disclaimer(gate)
    assert "Lucy" in text and "Thai" in text and "3.0 %" in text
    with pytest.raises(ValueError):
        GM.disclaimer({"limitation_disclaimer": "   "})


def test_refusal_keeps_a_decided_verdict_and_writes_over_an_incomplete_one():
    assert GM.refusal_action({"verdict": "PASS"}) == "keep"
    assert GM.refusal_action({"verdict": "FAIL"}) == "keep"
    assert GM.refusal_action({"verdict": "INCOMPLETE"}) == "write"
    assert GM.refusal_action({"verdict": "ERROR"}) == "write"
    assert GM.refusal_action(None) == "write"
    assert GM.is_decided({"verdict": "PASS"}) and not GM.is_decided({})


def test_arm_stats_divides_triangles_by_the_sampled_frames_not_all_frames():
    # 64 frames, of which 8 were sampled: 800 triangles over the 8 sampled frames is 100 per frame
    row = {"frames": 64.0, "sampled_frames": 8.0, "triangles_drawn": 800.0, "covered_px": 1000.0, "wrong_px": 10.0}
    out = GM.arm_stats_row(row, 400)
    assert out["triangles_drawn"] == pytest.approx(100.0)
    assert out["skipped_share"] == pytest.approx(0.75)
    assert out["wrong_px_share"] == pytest.approx(0.01)
    # the same row read through run_flow's helper (the flow uses it)
    import run_flow as RFL  # the flow module: its module-level code only reads configs and imports numpy/yaml
    assert RFL._arm_stats({"field": row}, 400)["field"]["triangles_drawn"] == pytest.approx(100.0)


def test_parse_profile_lines():
    lines = ["PROFILE name=upload gpu_us=21.0 gpu_minus_draw_us=21.0", "other line", "PROFILE name=pass gpu_us=36.5"]
    rows = GM.parse_profile(lines)
    assert [r["name"] for r in rows] == ["upload", "pass"]
    assert rows[1]["gpu_us"] == 36.5
