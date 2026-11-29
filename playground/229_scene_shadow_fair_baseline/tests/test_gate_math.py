"""Gate arithmetic of idea 229 (flow_math.py): the per-size gate cell against the fair baseline grp_frustum_tuned_md and
against shadow_all, the worst of the three seeded suns, the A/A control at its 1.5 % limit, and the old baseline
grp_frustum_tuned, which is reported beside the gate and never changes a verdict.

The numbers are MADE UP on purpose: they test the arithmetic, not any measurement. The gate's rule (plan section 3) is
written out here as _passes(). run_flow.py is not imported; test_config.py checks that the flow's GateSpec names the
same four criteria.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import flow_math as F  # noqa: E402

RESAMPLES = 200  # small on purpose: the made-up rows are constant or three values
BOOT_SEED = 20261109
ALL = "shadow_all"
MD = "grp_frustum_tuned_md"
OLD = "grp_frustum_tuned"
CRITERIA = ("med_shadow_all", "hi_shadow_all", "med_grp_frustum_tuned_md", "hi_grp_frustum_tuned_md")
SPREAD = [0.5, 0.9, 1.5]  # median 0.9, 95 % upper end 1.5 (checked in test_precondition_three_values_have_a_high_upper_end)


def _passes(row):
    """The gate's rule for one scene size (plan section 3): all four criteria below 1."""
    return all(row[c] < 1.0 for c in CRITERIA)


def _cell(per_sun, base):
    """seed_cells of one base: per_sun maps each sun seed to its list of round ratios."""
    return F.seed_cells({s: list(v) for s, v in per_sun.items()}, RESAMPLES, BOOT_SEED, f"test|S10|{base}")


def _const(value, n=6):
    return [value] * n


def _row(all_per_sun, md_per_sun):
    """One size's gate row from the two gate bases, one dict of sun -> ratios each."""
    return F.size_row("S10", {ALL: _cell(all_per_sun, ALL), MD: _cell(md_per_sun, MD)})


def test_precondition_three_values_have_a_high_upper_end():
    mid, _lo, hi = F.median_with_range(SPREAD, RESAMPLES, BOOT_SEED, "pre")
    assert mid == pytest.approx(0.9)
    assert hi == pytest.approx(1.5)


def test_a_size_that_passes_both_baselines_passes():
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: _const(0.9), 2024: _const(0.91), 7: _const(0.88)})
    assert row["med_shadow_all"] == pytest.approx(0.8)
    assert row["hi_shadow_all"] == pytest.approx(0.8)
    assert row["med_grp_frustum_tuned_md"] == pytest.approx(0.91)
    assert row["hi_grp_frustum_tuned_md"] == pytest.approx(0.91)
    assert _passes(row)


def test_a_size_can_fail_on_the_fair_baseline_only():
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: _const(1.05), 2024: _const(1.05), 7: _const(1.05)})
    assert row["med_shadow_all"] < 1.0 and row["hi_shadow_all"] < 1.0
    assert row["med_grp_frustum_tuned_md"] > 1.0 and row["hi_grp_frustum_tuned_md"] > 1.0
    assert not _passes(row)


def test_a_size_can_fail_on_the_upper_end_only_against_the_fair_baseline():
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: SPREAD, 2024: _const(0.95), 7: _const(0.95)})
    assert row["med_grp_frustum_tuned_md"] < 1.0
    assert row["hi_grp_frustum_tuned_md"] == pytest.approx(1.5)
    assert not _passes(row)


def test_a_size_can_fail_on_the_upper_end_only_against_shadow_all():
    row = _row({1337: SPREAD, 2024: _const(0.8), 7: _const(0.8)},
               {1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)})
    assert row["med_shadow_all"] < 1.0
    assert row["hi_shadow_all"] == pytest.approx(1.5)
    assert not _passes(row)


def test_an_upper_end_just_below_one_still_passes():
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: [0.5, 0.9, 0.99], 2024: _const(0.9), 7: _const(0.9)})
    assert row["hi_grp_frustum_tuned_md"] == pytest.approx(0.99)
    assert _passes(row)


def test_the_worst_sun_decides_not_the_mean_of_the_suns():
    # The mean of the three medians is 0.933 (below 1), but the slowest sun is 1.1: the size fails.
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: _const(0.8), 2024: _const(1.1), 7: _const(0.9)})
    assert row["med_grp_frustum_tuned_md"] == pytest.approx(1.1)
    assert not _passes(row)


def test_the_worst_sun_by_upper_end_decides():
    row = _row({1337: _const(0.8), 2024: _const(0.8), 7: _const(0.8)},
               {1337: _const(0.95), 2024: SPREAD, 7: _const(0.9)})
    assert row["med_grp_frustum_tuned_md"] < 1.0
    assert row["hi_grp_frustum_tuned_md"] == pytest.approx(1.5)
    assert not _passes(row)


def test_seed_cells_refuse_an_empty_sun_and_no_sun_at_all():
    with pytest.raises(ValueError):
        F.seed_cells({1337: [0.9], 2024: []}, RESAMPLES, BOOT_SEED, "t")
    with pytest.raises(ValueError):
        F.seed_cells({}, RESAMPLES, BOOT_SEED, "t")


def test_size_row_refuses_a_missing_gate_baseline():
    with pytest.raises(ValueError):
        F.size_row("S10", {ALL: _cell({1337: _const(0.9)}, ALL)})
    with pytest.raises(ValueError):
        F.size_row("S10", {MD: _cell({1337: _const(0.9)}, MD)})


def test_size_row_carries_the_four_criteria_and_no_old_baseline_key():
    row = _row({1337: _const(0.9)}, {1337: _const(0.9)})
    assert set(CRITERIA) <= set(row)
    assert row["seeds"] == 1
    assert not any(k.endswith(OLD) for k in row)


def test_the_gate_bases_are_shadow_all_and_the_fair_baseline_only():
    assert tuple(F.GATE_BASES) == (ALL, MD)
    assert OLD not in F.GATE_BASES


def test_the_old_baseline_never_changes_the_verdict_when_it_is_fast():
    base = {ALL: _cell({1337: _const(0.9)}, ALL), MD: _cell({1337: _const(0.9)}, MD)}
    with_old = dict(base, **{OLD: _cell({1337: _const(3.0)}, OLD)})
    assert F.size_row("S10", with_old) == F.size_row("S10", base)
    assert _passes(F.size_row("S10", with_old))


def test_the_old_baseline_never_changes_the_verdict_when_it_is_slow():
    base = {ALL: _cell({1337: _const(0.9)}, ALL), MD: _cell({1337: _const(1.05)}, MD)}
    with_old = dict(base, **{OLD: _cell({1337: _const(0.5)}, OLD)})
    assert F.size_row("S10", with_old) == F.size_row("S10", base)
    assert not _passes(F.size_row("S10", with_old))


def test_reported_rows_show_the_old_baseline_beside_the_gated_arm():
    arms = ["t_sun", ALL, MD, OLD, "grp_frustum_tuned_md_b"]
    ratio = {"t_sun": {"S10": 0.8, "S40": 0.7}, ALL: {"S10": 1.5, "S40": 1.4}, MD: {"S10": 1.1, "S40": 1.05},
             OLD: {"S10": 1.2, "S40": 1.15}, "grp_frustum_tuned_md_b": {"S10": 1.0, "S40": 1.01}}
    real = {"t_sun": True, ALL: True, MD: True, OLD: True, "grp_frustum_tuned_md_b": False}
    rows = {r["name"]: r for r in F.reported_rows("t_sun", arms, ratio, real, {a: None for a in arms}, {})}
    assert rows["t_sun"]["ratio_vs_gated"] == {"S10": 1.0, "S40": 1.0}
    assert rows[OLD]["ratio_vs_gated"] == {"S10": 1.2, "S40": 1.15}
    assert rows[OLD]["real_method"] is True
    assert rows["grp_frustum_tuned_md_b"]["real_method"] is False


def test_aa_control_just_inside_the_limit_passes():
    out = F.aa_check({"S10": _const(1.0149, 8)}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["aa_abs_error"] == pytest.approx(0.0149)
    assert out["S10"]["ok"] is True
    assert F.aa_status(out, ["S10"]) is None


def test_aa_control_just_below_one_inside_the_limit_passes():
    out = F.aa_check({"S10": _const(0.9851, 8)}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["ok"] is True


def test_aa_control_just_outside_the_limit_fails_and_is_named():
    out = F.aa_check({"S10": _const(1.0151, 8)}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["ok"] is False
    assert "S10" in F.aa_status(out, ["S10"]) and "outside its limits" in F.aa_status(out, ["S10"])


def test_aa_control_just_below_one_outside_the_limit_fails():
    out = F.aa_check({"S10": _const(0.9849, 8)}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["ok"] is False


def test_aa_control_tight_values_pass_both_limits():
    tight = [1.001, 0.999, 1.0005, 0.9995] * 4
    out = F.aa_check({"S10": tight}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["aa_halfwidth"] <= 0.001
    assert out["S10"]["ok"] is True


def test_aa_control_spread_fails_on_the_half_width_even_with_mean_one():
    spread = [0.9, 1.1, 0.9, 1.1]
    out = F.aa_check({"S10": spread}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert out["S10"]["aa_abs_error"] == pytest.approx(0.0)
    assert out["S10"]["aa_halfwidth"] > 0.005
    assert out["S10"]["ok"] is False


def test_aa_control_missing_or_empty_size_is_a_reason_not_a_pass():
    out = F.aa_check({"S10": _const(1.0, 4)}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
    assert "no A/A control at" in F.aa_status(out, ["S10", "S40"])
    with pytest.raises(ValueError):
        F.aa_check({"S10": []}, RESAMPLES, BOOT_SEED, 0.015, 0.005)
