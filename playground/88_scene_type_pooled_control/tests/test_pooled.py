"""
Idea 88: the pooled A/A control per type, the gate text and the fixed config. No binaries are run.
Run: pytest playground/88_scene_type_pooled_control/tests
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pooled_core as P  # noqa: E402
import run_flow as F  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_scene_type_pooled_control.md"


def draws(n, r=500, seed=3):
    return np.random.default_rng(seed).integers(0, n, size=(r, n))   # a test's own resampling positions, not a cost


def same_draws(n, r=500):
    return np.tile(np.arange(n), (r, 1))   # every resample is the whole type: the CI collapses to the median


def score(scene_type, aa):
    return {"category": scene_type, "aa_ratio": aa}


def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    lines = [ln for ln in PLAN.read_text(encoding="utf-8").splitlines() if ln.startswith("for every category")]
    assert lines == [F.GATE]


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "category" and s.min_units == 3 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("median_ratio_vs_singles", "<", 1.0), ("ci_upper_vs_singles", "<", 1.0)]


def test_config_is_the_declared_recipe():
    c = F.BASE
    assert (c["warmup"], c["repeats"], c["quick_repeats"], c["bucket"], c["bins"], c["cap_views"], c["rays"]) == (20, 50, 5, 4, 16, 216, 64)
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["per_category"]) == (0.005, 0.0025, 8)
    assert (c["control_resamples"], c["control_seed_offset"]) == (10000, 10)
    assert F.SCENES == ["architecture", "clutter", "interior"] and F.SINGLES == ["organic", "thin", "lowpoly"]
    assert F.ALL_TYPES == ["architecture", "clutter", "interior", "organic", "thin", "lowpoly"]


def test_order_seed_is_this_ideas_and_not_idea_85s():
    assert F.BASE["order_seed"] == 20261119
    assert F.F85.BASE["order_seed"] == 20261116
    assert F.CFG["units"] and all(u["seed"] == 20261119 for u in F.CFG["units"].values())


def test_pins_hold_idea_85s_files_and_the_new_ones():
    pins = F.BASE["pins"]
    for rel in ("playground/85_root_bvh_scene_type/scripts/run_flow.py", "playground/85_root_bvh_scene_type/scripts/scene_core.py",
                "playground/85_root_bvh_scene_type/configs/scene.json", "playground/81_root_bvh_time_wider/scripts/sweep_core.py"):
        assert len(pins[rel]) == 64
    assert all(len(v) == 64 for v in pins.values())


def test_every_mesh_of_idea_85_has_pinned_picks_and_poses():
    recorded = F.BASE["recorded"]
    assert sorted(recorded) == sorted(F.TABLE)
    assert all(len(r["picks_sha256"]) == 64 and len(r["poses_sha256"]) == 64 for r in recorded.values())


def test_type_control_on_a_clean_type_passes():
    row = P.type_control([0.9999, 1.0, 1.0001, 1.0002, 0.9998, 1.0, 1.0001, 1.0], draws(8), 0.95, 0.0025, 0.005)
    assert row["meshes"] == 8 and row["fails"] is False
    assert row["ci_lower"] <= row["ci_upper"]
    assert row["half_width"] == pytest.approx((row["ci_upper"] - row["ci_lower"]) / 2.0)


def test_type_control_median_and_half_width_on_known_values():
    row = P.type_control([0.99, 1.0, 1.02], same_draws(3), 0.95, 0.0025, 0.005)
    assert row["median"] == pytest.approx(1.0)
    assert (row["ci_lower"], row["ci_upper"], row["half_width"]) == (pytest.approx(1.0), pytest.approx(1.0), 0.0)
    assert row["fails"] is False


def test_a_biased_type_fails_even_with_a_tight_ci():
    row = P.type_control([1.01] * 8, same_draws(8), 0.95, 0.0025, 0.005)
    assert row["half_width"] == 0.0 and row["fails"] is True


def test_a_noisy_type_fails_on_half_width_alone():
    row = P.type_control([0.9, 1.1] * 4, draws(8), 0.95, 0.0025, 0.005)
    assert row["median"] == pytest.approx(1.0) and row["half_width"] > 0.005 and row["fails"] is True


def test_an_empty_type_fails_with_nan():
    row = P.type_control([], np.zeros((5, 0), int), 0.95, 0.0025, 0.005)
    assert row["fails"] is True and row["meshes"] == 0 and np.isnan(row["median"]) and np.isnan(row["half_width"])


def test_a_non_finite_value_fails_with_nan():
    row = P.type_control([1.0, float("nan")], draws(2), 0.95, 0.0025, 0.005)
    assert row["fails"] is True and np.isnan(row["ci_upper"])


def test_draws_must_cover_every_mesh():
    with pytest.raises(ValueError):
        P.type_control([1.0, 1.0], draws(3), 0.95, 0.0025, 0.005)
    with pytest.raises(ValueError):
        P.type_control([1.0, 1.0], np.zeros(2, int), 0.95, 0.0025, 0.005)


def test_type_controls_skip_types_with_no_mesh_and_keep_order():
    scores = {f"t{i}": score("thin", 1.0 + 1e-5 * i) for i in range(3)}
    rows = P.type_controls(scores, ["architecture", "clutter", "thin"], lambda i, n: draws(n), 0.95, 0.0025, 0.005)
    assert [r["type"] for r in rows] == ["thin"] and rows[0]["meshes"] == 3


def test_type_controls_pass_each_type_its_own_index():
    seen = []
    scores = {"a": score("architecture", 1.0), "b": score("interior", 1.0), "c": score("interior", 1.0)}

    def draws_for(i, n):
        seen.append((i, n))
        return draws(n)

    P.type_controls(scores, ["architecture", "clutter", "interior"], draws_for, 0.95, 0.0025, 0.005)
    assert seen == [(0, 1), (2, 2)]


def test_failing_types_names_only_the_failing_rows():
    rows = [{"type": "architecture", "fails": False}, {"type": "clutter", "fails": True}, {"type": "thin", "fails": True}]
    assert P.failing_types(rows) == ["clutter", "thin"]
    assert P.failing_types([]) == []


def test_type_controls_on_scores_flag_a_biased_type_only():
    scores = {f"a{i}": score("architecture", 1.0) for i in range(4)}
    scores.update({f"o{i}": score("organic", 1.01) for i in range(4)})
    rows = P.type_controls(scores, F.ALL_TYPES, lambda i, n: same_draws(n), 0.95, 0.0025, 0.005)
    assert P.failing_types(rows) == ["organic"]
