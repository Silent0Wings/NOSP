"""Idea 179: the gate arithmetic (option A: at least 8 of the 12 large meshes), the A/A control, the early stops and the
full-run estimate. Pure Python."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_math as F  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402

SPEC = GateSpec(quantifier="at_least", at_least=8, unit="large-mesh unit",
                criteria=(Criterion("med_whole", "<", 1.0), Criterion("hi_whole", "<", 1.0)),
                quantifier_phrase="at least 8 of the 12 large-mesh units", min_units=12)


def _rows(passing: int, total: int = 12):
    return [{"unit": f"m{i}", "med_whole": 0.9 if i < passing else 1.05, "hi_whole": 0.95 if i < passing else 1.1}
            for i in range(total)]


def test_the_gate_passes_at_eight_of_twelve_and_fails_at_seven():
    assert SPEC.evaluate(_rows(8)).verdict == "PASS"
    assert SPEC.evaluate(_rows(12)).verdict == "PASS"
    assert SPEC.evaluate(_rows(7)).verdict == "FAIL"


def test_a_missing_large_mesh_can_never_pass():
    assert SPEC.evaluate(_rows(11, total=11)).verdict == "FAIL"


def test_a_mesh_needs_the_median_and_the_upper_end_below_one():
    rows = _rows(8)
    rows[0]["hi_whole"] = 1.0  # the upper end at 1 is not below 1
    assert SPEC.evaluate(rows).verdict == "FAIL"
    rows[0]["hi_whole"] = float("nan")
    assert SPEC.evaluate(rows).verdict == "FAIL"


def test_seed_cells_take_the_worst_seed_for_the_median_and_for_the_upper_end():
    cell = F.seed_cells({1337: [0.8, 0.82, 0.81], 2024: [0.9, 0.95, 0.93], 7: [0.7, 0.99, 0.71]}, 200, 1, "t")
    assert cell["worst_median"] == 0.93
    assert cell["worst_hi"] == max(r["hi"] for r in cell["per_seed"].values()) >= 0.95
    row = F.mesh_gate_row("dragon_res1", cell)
    assert row == {"unit": "dragon_res1", "med_whole": 0.93, "hi_whole": cell["worst_hi"]}
    with pytest.raises(ValueError):
        F.seed_cells({1337: []}, 10, 1, "t")
    with pytest.raises(ValueError):
        F.mesh_gate_row("T100k_1", None)


def test_the_bootstrap_is_the_same_on_every_run_and_the_range_holds_the_median():
    vals = [0.9 + 0.01 * i for i in range(20)]
    a = F.median_with_range(vals, 300, 5, "s")
    assert a == F.median_with_range(vals, 300, 5, "s") and a[1] <= a[0] <= a[2]
    assert F.median_with_range([1.5], 10, 1, "s") == (1.5, 1.5, 1.5)


def test_median_and_percentile():
    assert F.median([3, 1, 2]) == 2 and F.median([4, 1, 2, 3]) == 2.5
    assert F.percentile([1, 2, 3, 4], 50) == 2 and F.percentile([1, 2, 3, 4], 95) == 4
    with pytest.raises(ValueError):
        F.median([])


def test_the_frame_is_max_of_gpu_and_submit_plus_the_decision():
    assert F.frame_ns(100.0, 40.0, 5.0) == 105.0 and F.frame_ns(30.0, 40.0, 5.0) == 45.0


def test_the_aa_control_holds_within_its_limits_and_names_the_mesh_that_breaks_them():
    aa = F.aa_check({"a": [1.0005, 0.9995, 1.0, 1.001, 0.999], "b": [1.01, 1.012, 1.011]}, 300, 3, 0.0025, 0.005)
    assert aa["a"]["ok"] and not aa["b"]["ok"]
    assert F.aa_status(aa, ["a"]) is None
    assert "b" in F.aa_status(aa, ["a", "b"]) and "no A/A control" in F.aa_status(aa, ["a", "c"])


def test_the_table_sentence_says_which_is_faster_in_percent_of_its_own_frame():
    assert F.field_vs_table_sentence("T100k_1", 0.9) == "T100k_1: the field is faster than the table by 10.0 %."
    assert F.field_vs_table_sentence("T100k_1", 1.25) == "T100k_1: the table is faster than the field by 20.0 %."
    assert "no table arm" in F.field_vs_table_sentence("dragon_res1", None)


def test_reported_rows_list_the_gated_arm_at_one_and_every_other_arm_with_its_ratio():
    rows = F.reported_rows("field", ["whole", "field", "table145", "ghost"],
                           {"field": {"T100k_1": 1.0}, "whole": {"T100k_1": 1.2}, "table145": {"T100k_1": 0.9}},
                           {"whole": True, "field": True, "table145": True, "ghost": True},
                           {"table145": "145_table_vs_live_occlusion"}, {"whole": "baseline"})
    assert [r["name"] for r in rows] == ["whole", "field", "table145"]
    assert rows[1]["ratio_vs_gated"] == {"T100k_1": 1.0} and rows[2]["winner"] == "145_table_vs_live_occlusion"
    with pytest.raises(ValueError):
        F.reported_rows("field", ["field"], {}, {"field": True}, {}, {})


# -- the early stops ------------------------------------------------------------------------------------------

LARGE = [f"L{i}" for i in range(12)]


def _head(ok: int, mask: int = 0):
    return [{"mesh": m, "has_headroom": i < ok, "mask_matches_curved": i < mask} for i, m in enumerate(LARGE)]


def test_stop_1_needs_headroom_on_eight_of_the_twelve_large_meshes():
    assert F.stop_no_headroom(_head(8), LARGE, 8) is None
    assert "7 of 12" in F.stop_no_headroom(_head(7), LARGE, 8)
    with pytest.raises(ValueError):
        F.stop_no_headroom(_head(8)[:5], LARGE, 8)


def test_stop_2_fires_when_the_stored_mask_matches_the_curved_fit_on_most_large_meshes():
    assert F.stop_mask_does_the_job(_head(12, mask=6), LARGE) is None  # half is not most
    assert "7 of 12" in F.stop_mask_does_the_job(_head(12, mask=7), LARGE)


def test_the_cost_of_one_rescoring_comes_from_the_cached_and_the_uncached_arm():
    assert F.rescoring_ns(100.0, 30.0, 0.875) == 80.0          # 70 saved over 87.5 % of the frames
    assert F.rescoring_ns(100.0, 110.0, 0.5) == 0.0            # never negative
    assert F.rescoring_ns(100.0, 99.0, 0.0) == 100.0           # no hits: the whole uncached frame, an upper bound
    with pytest.raises(ValueError):
        F.rescoring_ns(1.0, 1.0, 1.5)


def test_stop_3_needs_both_a_costly_rescoring_on_most_meshes_and_a_low_hit_rate():
    costly = [{"mesh": m, "rescoring_ns": 200.0, "whole_ns": 100.0, "hit_rate": 0.3} for m in LARGE]
    assert "cannot win on time" in F.stop_cannot_win_on_time(costly, LARGE, 0.5)
    cached = [dict(r, hit_rate=0.875) for r in costly]
    assert F.stop_cannot_win_on_time(cached, LARGE, 0.5) is None  # the cache absorbs it
    cheap = [dict(r, rescoring_ns=50.0) for r in costly]
    assert F.stop_cannot_win_on_time(cheap, LARGE, 0.5) is None
    with pytest.raises(ValueError):
        F.stop_cannot_win_on_time([], LARGE, 0.5)


def test_stop_4_fires_only_when_every_quick_mesh_is_more_than_ten_percent_slower():
    assert F.stop_quick_slower({"dragon_res3": 1.2, "T100k_1": 1.11}, 0.10) is not None
    assert F.stop_quick_slower({"dragon_res3": 1.2, "T100k_1": 1.09}, 0.10) is None
    assert F.stop_quick_slower({"dragon_res3": 0.8, "T100k_1": 0.9}, 0.10) is None
    with pytest.raises(ValueError):
        F.stop_quick_slower({}, 0.10)


# -- the estimate ---------------------------------------------------------------------------------------------

RATES = {"label_s_per_view_mtri": 0.01, "atlas_step_s_fixed": 0.003, "atlas_step_s_per_view_kunit": 1e-6,
         "one_set_step_s_fixed": 0.006, "one_set_step_s_per_view_kunit": 2e-6, "hyper_step_s_fixed": 0.009,
         "hyper_step_s_per_view_kunit": 3e-6, "core_frame_ns_fixed": 30000.0, "core_frame_ns_per_mtri": 100000.0,
         "extra_frame_ns_fixed": 50000.0, "extra_frame_ns_per_mtri": 200000.0, "stats_s_per_view_arm": 0.01,
         "fixed_s_per_tool_run": 5.0}
PLAN = {"meshes": {"a": {"triangles": 1_000_000, "units": 16_000, "tier": True, "large": True},
                   "b": {"triangles": 500_000, "units": 8_000, "tier": False, "large": False}},
        "seeds": 3, "train_views": 2000, "held_views": 100, "frames": 64, "rounds": 25,
        "arms": {"core": 4, "core_tier": 1, "extra": 9, "extra_tier": 0}, "fits": {"sweep": 2, "one_set": 1, "hyper": 1},
        "steps": {"atlas": 300, "one_set": 300, "hyper": 600}}


def _mesh_minutes(mtri, kunit, tier, large):
    labels = 2100 * mtri * 0.01
    train = 300 * (0.003 + 1e-6 * 2000 * kunit) * (3 + 2) + 300 * (0.006 + 2e-6 * 2000 * kunit) \
        + 600 * (0.009 + 3e-6 * 2000 * kunit) + 300 * (0.003 + 1e-6 * 100 * kunit)
    core = 4 + (1 if tier else 0)
    timing = 100 * 25 * 64 * (3 * core * (30000.0 + 100000.0 * mtri) + 9 * (50000.0 + 200000.0 * mtri)) * 1e-9
    stats = 100 * (3 * core + 9) * 0.01
    tool = (4 + (1 if large else 0) + 3 + (3 + 2 + 1 + 1)) * 5.0
    return (labels + train + timing + stats + tool) / 60.0


def test_the_estimate_adds_labels_training_timing_stats_and_tool_runs_per_mesh():
    est = F.estimate_minutes(PLAN, RATES)
    assert est["per_mesh"]["a"] == pytest.approx(_mesh_minutes(1.0, 16.0, True, True))
    assert est["per_mesh"]["b"] == pytest.approx(_mesh_minutes(0.5, 8.0, False, False))
    assert est["minutes"] == pytest.approx(sum(est["per_mesh"].values())) == pytest.approx(sum(est["parts"].values()))
    # An arm on every seed costs three times an arm on the first seed only: moving reported arms to the first seed is
    # what keeps the run under its limit, and the gate's arms are never among them.
    more = dict(PLAN, arms=dict(PLAN["arms"], core=5, extra=8))
    assert F.estimate_minutes(more, RATES)["parts"]["timing"] > est["parts"]["timing"]


def test_the_estimate_refuses_a_missing_rate_and_a_run_over_the_limit():
    with pytest.raises(ValueError):
        F.estimate_minutes(PLAN, {k: v for k, v in RATES.items() if k != "core_frame_ns_per_mtri"})
    with pytest.raises(ValueError):
        F.estimate_minutes(PLAN, dict(RATES, label_s_per_view_mtri=0.0))
    with pytest.raises(ValueError):
        F.estimate_minutes(PLAN, dict(RATES, hyper_step_s_fixed=0.0, hyper_step_s_per_view_kunit=0.0))
    with pytest.raises(ValueError):
        F.estimate_minutes(PLAN, dict(RATES, core_frame_ns_fixed=0.0, core_frame_ns_per_mtri=0.0))
    F.estimate_minutes(PLAN, dict(RATES, core_frame_ns_fixed=0.0))   # a line through the origin is a line
    F.check_estimate(180.0, 180.0)
    with pytest.raises(ValueError):
        F.check_estimate(180.1, 180.0)
    with pytest.raises(ValueError):
        F.check_estimate(0.0, 180.0)


def test_the_frame_line_is_fitted_and_never_negative():
    a, b = F.fit_line([(0.05, 50.0), (0.10, 60.0)])
    assert a == pytest.approx(40.0) and b == pytest.approx(200.0)
    assert F.fit_line([(0.05, 50.0)]) == (0.0, pytest.approx(1000.0))            # one mesh: through the origin
    assert F.fit_line([(0.05, 60.0), (0.10, 50.0)]) == (pytest.approx(55.0), 0.0)  # a falling line: the flat mean
    a, b = F.fit_line([(0.05, 10.0), (0.10, 40.0)])                              # a negative intercept: through the origin
    assert a == 0.0 and b == pytest.approx(50.0 / 0.15)
    with pytest.raises(ValueError):
        F.fit_line([])


def test_a_runs_wall_time_is_shared_between_its_arms_by_their_known_cost():
    wall = F.arm_wall_ns(rounds_ms=64.0, passes=10, frames=64, arm_cost_ns={"whole": 10_000.0, "field": 30_000.0})
    assert wall["whole"] == pytest.approx(25_000.0) and wall["field"] == pytest.approx(75_000.0)
    with pytest.raises(ValueError):
        F.arm_wall_ns(1.0, 0, 64, {"whole": 1.0})
