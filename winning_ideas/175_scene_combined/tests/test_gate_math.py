"""Idea 175: the gate arithmetic on fixed numbers (per combined arm and size): medians, worst of three seeds, the 95 %
upper end, the A/A control, and the rule that hidden pixels and dropped casters never change the verdict.
No GPU, no tool run."""
import conftest  # noqa: F401
import pytest

import flow_math as F


def test_median_and_percentile_on_fixed_values():
    assert F.median([3, 1, 2]) == 2
    assert F.median([4, 1, 2, 3]) == 2.5
    assert F.percentile([1, 2, 3, 4, 5], 50) == 3
    assert F.percentile([1, 2, 3, 4, 5], 99) == 5


def test_seed_cells_takes_the_worst_seed():
    cells = F.seed_cells({1337: [0.9, 0.92, 0.95, 0.91], 2024: [1.02, 1.01, 1.03, 1.0], 7: [0.8, 0.85, 0.9, 0.82]},
                         resamples=200, seed=175, stream="t")
    assert cells["worst_median"] == pytest.approx(F.median([1.02, 1.01, 1.03, 1.0]))
    assert set(cells["per_seed"]) == {"1337", "2024", "7"}
    assert cells["worst_hi"] >= cells["worst_median"]


def test_seed_cells_refuses_an_empty_seed():
    with pytest.raises(ValueError):
        F.seed_cells({1337: []}, 10, 1, "t")
    with pytest.raises(ValueError):
        F.seed_cells({}, 10, 1, "t")


def test_arm_row_is_the_worst_size_against_each_baseline():
    by_size = {
        "S10": {"plain": {"worst_median": 0.80, "worst_hi": 0.85}, "all_all": {"worst_median": 0.70, "worst_hi": 0.72}},
        "S40": {"plain": {"worst_median": 0.90, "worst_hi": 0.93}, "all_all": {"worst_median": 0.60, "worst_hi": 0.65}},
        "S160": {"plain": {"worst_median": 0.85, "worst_hi": 0.88}, "all_all": {"worst_median": 0.75, "worst_hi": 0.79}},
    }
    row = F.arm_row("comb_a", by_size, ["plain", "all_all"])
    assert row["med_plain"] == 0.90 and row["hi_plain"] == 0.93
    assert row["med_all_all"] == 0.75 and row["hi_all_all"] == 0.79
    assert row["sizes_measured"] == 3


def test_arm_row_needs_every_baseline():
    with pytest.raises(ValueError):
        F.arm_row("comb_b", {"S10": {"plain": {"worst_median": 0.5, "worst_hi": 0.6}}}, ["plain", "all_all"])


def test_aa_check_error_and_half_width_limits():
    ok = F.aa_check({"S10": [1.0005, 0.9998, 1.0003, 1.0001]}, 200, 175, 0.0025, 0.005)
    assert ok["S10"]["ok"] is True
    bad = F.aa_check({"S40": [1.01, 1.012, 1.009, 1.011]}, 200, 175, 0.0025, 0.005)
    assert bad["S40"]["ok"] is False
    assert F.aa_status(bad, ["S40"]) is not None
    assert F.aa_status(ok, ["S10"]) is None
    assert F.aa_status(ok, ["S10", "S40"]) is not None  # a missing size is INCOMPLETE, not a pass


def test_the_gate_criteria_use_only_the_two_baselines():
    import run_flow  # the module-level declarations only; no stage runs at import
    names = [c.metric for c in run_flow.GATE_SPEC.criteria]
    assert names == ["med_plain", "hi_plain", "med_all_all", "hi_all_all"]
    assert all(c.threshold == 1.0 and c.op == "<" for c in run_flow.GATE_SPEC.criteria)
    assert run_flow.GATE_SPEC.model_scored is False


def test_hidden_pixels_and_dropped_casters_never_change_the_verdict():
    import run_flow
    row = {"unit": "comb_a", "med_plain": 0.9, "hi_plain": 0.95, "med_all_all": 0.8, "hi_all_all": 0.85,
           "wrongly_hidden_parts": 99.0, "hidden_pixels_pct": 50.0, "dropped_casters": 1234}
    assert all(c.holds(row) for c in run_flow.GATE_SPEC.criteria)
    row_bad_holes = dict(row, wrongly_hidden_parts=0.0, hidden_pixels_pct=0.0, dropped_casters=0)
    assert all(c.holds(row_bad_holes) for c in run_flow.GATE_SPEC.criteria)


def test_a_slower_upper_end_fails_the_arm():
    import run_flow
    row = {"unit": "comb_b", "med_plain": 0.9, "hi_plain": 1.02, "med_all_all": 0.8, "hi_all_all": 0.85}
    assert not all(c.holds(row) for c in run_flow.GATE_SPEC.criteria)


def test_pick_gated_takes_the_faster_passing_arm_or_the_default():
    rows = [{"unit": "comb_a", "med_plain": 0.9}, {"unit": "comb_b", "med_plain": 0.8}]
    always = lambda r: True  # noqa: E731
    assert F.pick_gated(rows, always, "comb_a") == "comb_b"
    assert F.pick_gated(rows, lambda r: r["unit"] == "comb_a", "comb_b") == "comb_a"
    assert F.pick_gated(rows, lambda r: False, "comb_a") == "comb_a"

