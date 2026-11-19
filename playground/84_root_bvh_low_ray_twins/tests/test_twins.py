"""
Idea 84: the symmetric design's pure rules, its gate and its fixed config. No binaries are run.
Run: pytest playground/84_root_bvh_low_ray_twins/tests
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as F  # noqa: E402
import twin_core as W  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_low_ray_twins.md"
VIEWS, PICKS, REJECTED = [10, 11, 12], [7, 3, 7], [False, True, False]


# -- the gate and the config ---------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 3 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0)]


def test_units_are_three_meshes_by_five_settings_and_only_sym32_is_gated():
    assert F.MESHES == ("bunny", "dragon_res4", "dragon_res3") and len(F.UNITS) == 15
    gated = [u for u in F.UNITS if F.is_gated(u)]
    assert gated == [W.unit_name(m, "sym", 32) for m in F.MESHES]
    for mesh in F.MESHES:
        settings = sorted((u["design"], u["rays"]) for u in F.CFG["units"].values() if u["mesh"] == mesh)
        assert settings == [("onetwin", 32), ("sym", 16), ("sym", 32), ("sym", 64), ("sym", 128)]
    assert all(u["seed"] == 20261115 for u in F.CFG["units"].values())
    assert F.PARAMS.full["expected_units"] == 3 and F.CFG["quick_units"] == ["bunny__sym32"]


def test_recipe_is_idea_80s():
    c = F.CFG
    assert (c["warmup"], c["repeats"], c["bucket"], c["bins"], c["cap_views"]) == (20, 50, 4, 16, 216)
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["gated_rays"], c["recorded_rays"]) == (0.005, 0.0025, 32, 64)


def test_units_run_cheapest_first():
    order = F.ordered_units(F.UNITS)
    assert order[0] == "bunny__sym16" and order[-1] == "dragon_res3__sym128"
    assert [F.CFG["units"][u]["mesh"] for u in order] == ["bunny"] * 5 + ["dragon_res4"] * 5 + ["dragon_res3"] * 5


# -- the arms file and its reading -------------------------------------------------------------------------------------

def test_every_tree_of_a_view_is_timed_as_two_copies():
    rows = W.twin_arm_rows(VIEWS, PICKS, REJECTED)
    by_view = {v: [(a, t) for w, a, t in rows if w == v] for v in VIEWS}
    four = [("sah", -2), ("sah_b", -2), ("plain", -1), ("plain_b", -1)]
    assert by_view[10] == four + [("pick", 7), ("pick_b", 7)]
    assert by_view[11] == four                                      # rejected: the pick is plain, already timed twice
    assert by_view[12] == four + [("pick", 7), ("pick_b", 7)]
    for v in VIEWS:                                                 # every tree exactly twice, so the tool can order them
        trees = [t for _, t in by_view[v]]
        assert all(trees.count(t) == 2 for t in set(trees))
    assert [v for v, a, _ in rows if a == "sah"] == [11, 10, 12]     # sorted by (pick plane, view)


def test_arm_rows_refuse_a_bad_pick_or_unequal_lengths():
    with pytest.raises(ValueError):
        W.twin_arm_rows([1], [153], [False])
    with pytest.raises(ValueError):
        W.twin_arm_rows([1, 2], [0], [False, False])


def _timed(rows):
    offset = {"sah": 0.0, "sah_b": 1.0, "plain": 2.0, "plain_b": 3.0, "pick": 4.0, "pick_b": 5.0}
    return [{"view": v, "arm": a, "tree": t, "median_ns": 100.0 * v + offset[a]} for v, a, t in rows]


def test_series_gives_a_rejected_pick_plains_two_times():
    s = W.twin_series(_timed(W.twin_arm_rows(VIEWS, PICKS, REJECTED)), VIEWS, PICKS, REJECTED, "median_ns")
    assert s["sah"].tolist() == [1000.0, 1100.0, 1200.0] and s["sah_b"].tolist() == [1001.0, 1101.0, 1201.0]
    assert s["pick"].tolist() == [1004.0, 1102.0, 1204.0]           # view 11 reads plain
    assert s["pick_b"].tolist() == [1005.0, 1103.0, 1205.0]         # and plain_b
    assert W.pair_sum(s, "pick").tolist() == [2009.0, 2205.0, 2409.0]
    assert W.pair_sum(s, "plain")[1] == W.pair_sum(s, "pick")[1]    # a rejected view reads exactly 1 against plain


def test_series_refuses_missing_extra_repeated_or_wrong_tree_rows():
    rows = _timed(W.twin_arm_rows(VIEWS, PICKS, REJECTED))
    with pytest.raises(ValueError):
        W.twin_series(rows[:-1], VIEWS, PICKS, REJECTED, "median_ns")
    with pytest.raises(ValueError):
        W.twin_series(rows + [{"view": 11, "arm": "pick", "tree": 3, "median_ns": 1.0}], VIEWS, PICKS, REJECTED, "median_ns")
    with pytest.raises(ValueError):
        W.twin_series(rows + [rows[0]], VIEWS, PICKS, REJECTED, "median_ns")
    wrong = [dict(r, tree=8) if r["arm"] == "pick_b" and r["view"] == 10 else r for r in rows]
    with pytest.raises(ValueError):
        W.twin_series(wrong, VIEWS, PICKS, REJECTED, "median_ns")


# -- the controls and the gate row -------------------------------------------------------------------------------------

def _control(ratio=1.0, lower=0.999, upper=1.001):
    return {"ratio": ratio, "ci_lower": lower, "ci_upper": upper, "half_width": 0.5 * (upper - lower)}


def test_every_control_must_be_narrow_and_unbiased():
    good = {"controls": {"sah": _control(), "plain": _control(), "pick": _control()}}
    assert F.control_problems("u", good, 0.005, 0.0025) == []
    wide = {"controls": {"sah": _control(), "plain": _control(lower=0.99, upper=1.01), "pick": _control()}}
    biased = {"controls": {"sah": _control(), "plain": _control(), "pick": _control(ratio=1.003, lower=1.0025, upper=1.0035)}}
    assert len(F.control_problems("u", wide, 0.005, 0.0025)) == 1 and "plain" in F.control_problems("u", wide, 0.005, 0.0025)[0]
    assert len(F.control_problems("u", biased, 0.005, 0.0025)) == 1 and "pick" in F.control_problems("u", biased, 0.005, 0.0025)[0]


def test_gate_row_is_the_pick_against_the_sah_only():
    row = F.gate_row("bunny", {"ratio_vs_sah": 0.98, "ci_upper_vs_sah": 0.99, "ratio_vs_plain": 1.2, "ci_upper_vs_plain": 1.3})
    assert row == {"unit": "bunny", "ratio_vs_sah": 0.98, "ci_upper_vs_sah": 0.99} and F.GATE_SPEC.unit_passes(row)
    assert not F.GATE_SPEC.unit_passes({**row, "ci_upper_vs_sah": 1.0})


def test_a_parity_failure_stops_the_verdict_even_on_a_reported_unit():
    import numpy as np
    from pipeline import Incomplete  # type: ignore
    same = np.array([10.0, 20.0])
    assert F.parity_or_stop("u", "sah", same, same, 1e-6) == 0.0
    with pytest.raises(Incomplete):
        F.parity_or_stop("u", "sah", same * 1.01, same, 1e-6)


def test_every_imported_file_of_another_idea_is_pinned():
    pins = F.CFG["pins"]
    for rel in ("playground/81_root_bvh_time_wider/scripts/sweep_core.py", "playground/80_root_bvh_retime/scripts/run_flow.py",
                "playground/80_root_bvh_retime/configs/timing.json", "playground/77_root_bvh_timing/scripts/timing_core.py",
                "playground/69_classifier_onion_cache/scripts/cache_core.py", "build-variants/x80/bin/nosp_x80_timer.exe"):
        assert len(pins[rel]) == 64
