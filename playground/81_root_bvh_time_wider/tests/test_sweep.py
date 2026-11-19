"""
Idea 81: the sweep's pure rules, its gate and its fixed mesh set. No binaries are run.
Run: pytest playground/81_root_bvh_time_wider/tests
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as F  # noqa: E402
import sweep_core as S  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402
from pipeline import Incomplete  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_timing_sweep.md"
GOOD = {"aa_ci_lower": 0.999, "aa_ci_upper": 1.001, "aa_ratio": 1.0}


def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 26 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0)]


def test_the_set_is_26_meshes_and_excludes_idea_80s_four():
    assert len(F.CFG["meshes"]) == len(F.UNITS) == 26
    assert not {"bunny", "dragon_res4", "dragon_res3", "crytek_sponza"} & set(F.CFG["meshes"])


def test_the_set_is_exactly_the_recorded_ratios_below_the_cut():
    assert all(m["recorded_counted_ratio"] < 0.98 for m in F.CFG["meshes"].values())
    assert all(r >= 0.98 for r in F.CFG["left_out"].values())
    assert not set(F.CFG["left_out"]) & set(F.CFG["meshes"])


def test_every_unit_uses_the_recorded_rays_and_seed():
    assert all(u["rays"] == 64 and u["seed"] == 20261110 and u["mesh"] in F.CFG["meshes"] for u in F.CFG["units"].values())


def test_recipe_is_idea_80s():
    c = F.CFG
    assert (c["warmup"], c["repeats"], c["bucket"], c["bins"], c["cap_views"]) == (20, 50, 4, 16, 216)
    assert (c["aa_half_width_max"], c["aa_ratio_max"]) == (0.005, 0.0025)


def test_pins_are_filled_and_match():
    assert F.CFG["pins"]
    S.check_pins(F.CFG["pins"])


def test_an_empty_pin_is_incomplete():
    rel = next(iter(F.CFG["pins"]))
    with pytest.raises(Incomplete):
        S.check_pins({rel: ""})


def test_a_wrong_pin_fails():
    rel = next(iter(F.CFG["pins"]))
    with pytest.raises(S.fc.StepFailed):
        S.check_pins({rel: "0" * 64})


def test_aa_problems_name_every_failing_unit():
    scores = {"a": GOOD, "b": {**GOOD, "aa_ratio": 0.99}, "c": {**GOOD, "aa_ci_lower": 0.98, "aa_ci_upper": 1.02}}
    found = S.aa_problems(scores, 0.005, 0.0025)
    assert len(found) == 2 and "b:" in found[0] and "c:" in found[1]


def test_aa_problems_empty_when_clean():
    assert S.aa_problems({"a": GOOD}, 0.005, 0.0025) == []


def test_ray_columns_scale_only_away_from_the_recorded_density():
    score = {"sah_ns_per_ray": 100.0, "plain_ns_per_ray": 90.0, "pick_ns_per_ray": 80.0,
             "break_even_rays_vs_sah": 1000.0, "break_even_rays_vs_plain": math.inf}
    assert S.scale_ray_columns(score, 64) is score
    at_32 = S.scale_ray_columns(score, 32)
    assert at_32["pick_ns_per_ray"] == 320.0 and at_32["break_even_rays_vs_sah"] == 250.0
    assert at_32["break_even_rays_vs_plain"] == math.inf
    assert S.scale_ray_columns(score, 128)["sah_ns_per_ray"] == 25.0


def test_unit_name():
    assert S.unit_name("bunny", None) == "bunny" and S.unit_name("bunny", "seed1") == "bunny__seed1"


def test_a_mesh_without_a_path_is_the_tools_bunny():
    assert S.mesh_args({"path": None}) == []


def test_a_mesh_with_the_wrong_digest_fails():
    entry = next(m for m in F.CFG["meshes"].values() if m["source"] == "75")
    with pytest.raises(S.fc.StepFailed):
        S.mesh_args({**entry, "sha256": "0" * 64})


def test_a_nan_recomputed_ratio_never_matches():
    assert not S.T.picks_match(math.nan, 0.97, 1e-9)


def test_the_pins_cover_everything_that_computes_a_gated_number():
    for name in ("knn_core", "bar_core", "classifier_core", "wider_core", "root_core", "timing_core", "retime_core"):
        assert any(name in rel for rel in F.CFG["pins"]), name


def test_parity_tolerances_are_idea_80s():
    assert (F.CFG["parity_float32_tolerance"], F.CFG["parity_same_code_tolerance"]) == (1e-6, 1e-9)


def test_quick_covers_both_sources():
    assert {F.CFG["meshes"][m]["source"] for m in F.CFG["quick_units"]} == {"75", "78"}


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError):
        S.recorded("bunny", "99")
