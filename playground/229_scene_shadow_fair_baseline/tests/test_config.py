"""Configuration of idea 229 (configs/scene_shadow_fair.json): every key the flow reads exists, the five timed arms, the
roles of the arms, the gate's wording, the stage limits, and the pins' KEYS (never their values: the main session fills
them in). Keys that start with an underscore are never read here.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import flow_math as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "scene_shadow_fair.json").read_text(encoding="utf-8"))
RUN_FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
PINS = CFG["pins"]

# The top-level keys run_flow.py reads from CFG (checked against the flow's text by hand when this list was written).
FLOW_READS = [
    "tool", "scene_dir", "tables_dir", "idea169_out", "meshes_pool", "arms", "sizes", "seeds", "renderer_required",
    "estimate_limit_minutes", "estimate_target_minutes", "gate_quantifier_phrase", "pins", "tool_source", "quick",
    "sun_sets", "frames_per_sample", "rounds_total", "warmup", "texel_scenes", "shadow_check_suns", "triangles_recorded",
    "meshes_table", "sun_seed_dirs", "tool_sha256", "check", "shadow_check_arms", "fill_check", "bootstrap_resamples",
    "bootstrap_seed", "aa_ratio_max", "aa_half_width_max", "conditional_sets", "gate",
]
TIMED_ARMS = ["shadow_all", "grp_frustum_tuned", "grp_frustum_tuned_md", "grp_frustum_tuned_md_b", "t_sun"]
MESHES = ["T100k_1", "T100k_2", "T100k_3", "T250k_1", "T250k_2", "T250k_3", "T500k_1", "T500k_2", "T500k_3"]
SIZES = ["S10", "S40", "S160"]


def test_every_key_the_flow_reads_exists():
    missing = [k for k in FLOW_READS if k not in CFG]
    assert missing == []


def test_the_flow_reads_its_sub_keys():
    assert {"size", "path", "seed", "frames"} <= set(CFG["check"])
    assert {"sizes", "sets", "seeds"} <= set(CFG["quick"])
    assert {"directions", "seed"} <= set(CFG["fill_check"])
    for name, spec in CFG["sun_sets"].items():
        assert {"motion_deg_per_frame", "path"} <= set(spec), name
    assert set(SIZES) <= set(CFG["triangles_recorded"]) and set(SIZES) <= set(CFG["frames_per_sample"])


def test_the_flow_never_reads_an_underscore_key_of_the_config():
    assert re.search(r"CFG\[\s*[\"']_", RUN_FLOW) is None


def test_the_five_timed_arms_are_exactly_the_planned_five():
    assert len(CFG["arms"]) == 5
    assert sorted(CFG["arms"]) == sorted(TIMED_ARMS)


def test_the_arm_roles_match_the_plan():
    assert CFG["reported_baseline"] == "grp_frustum_tuned"
    assert CFG["aa_arm"] == "grp_frustum_tuned_md_b"
    assert CFG["aa_base"] == "grp_frustum_tuned_md"
    assert CFG["table_arms"] == ["t_sun"]
    assert sorted(CFG["gate_baselines"]) == ["grp_frustum_tuned_md", "shadow_all"]
    assert "grp_frustum_tuned" not in CFG["gate_baselines"]


def test_the_arm_names_in_the_flow_match_the_config():
    constants = {
        "BASE_ALL": "shadow_all", "BASE_MD": "grp_frustum_tuned_md", "BASE_OLD": "grp_frustum_tuned",
        "AA_ARM": "grp_frustum_tuned_md_b", "TABLE_ARM": "t_sun",
    }
    for name, value in constants.items():
        assert re.search(rf"^{name}\s*=\s*\"{re.escape(value)}\"", RUN_FLOW, re.M), name
    assert CFG["aa_arm"] == constants["AA_ARM"] and CFG["aa_base"] == constants["BASE_MD"]
    assert CFG["reported_baseline"] == constants["BASE_OLD"]


def test_the_gate_quantifier_phrase_is_short_names_the_scene_size_and_has_no_one_of():
    phrase = CFG["gate_quantifier_phrase"]
    assert len(phrase.split()) <= 6
    assert "scene size" in phrase
    assert "one of" not in phrase.lower()
    assert CFG["gate_quantifier_units"] == "scene size"


def test_the_gate_text_names_the_fair_baseline_and_shadow_all():
    # The gate names the fair baseline by its arm name; the word "fair" is not in the gate text itself.
    gate = CFG["gate"]
    assert "grp_frustum_tuned_md" in gate
    assert "shadow_all" in gate
    assert "at every scene size" in gate


def test_the_gate_text_keeps_the_old_baseline_reported_and_never_gated():
    assert "grp_frustum_tuned" in CFG["gate"]
    assert "never gated" in CFG["gate"].lower()


def test_the_flows_gate_criteria_use_the_fair_baseline_and_not_the_old_one():
    start = RUN_FLOW.index("GATE_SPEC = GateSpec(")
    block = RUN_FLOW[start:RUN_FLOW.index("quantifier_phrase=", start)]
    for crit in ("med_shadow_all", "hi_shadow_all", "med_grp_frustum_tuned_md", "hi_grp_frustum_tuned_md"):
        assert f'Criterion("{crit}"' in block, crit
    assert re.search(r"grp_frustum_tuned(?!_md)", block) is None


def test_the_stage_limits_are_present():
    limits = CFG["stage_limits"]
    for stage in ("timing", "tool"):
        assert stage in limits, stage
        assert isinstance(limits[stage]["estimate_min"], (int, float)) and limits[stage]["estimate_min"] > 0
        assert isinstance(limits[stage]["timeout_s"], (int, float)) and limits[stage]["timeout_s"] > 0


def test_the_sizes_seeds_and_suns_are_as_planned():
    assert CFG["sizes"] == SIZES
    assert CFG["seeds"] == [1337, 2024, 7]
    assert set(CFG["sun_seed_dirs"]) == {str(s) for s in CFG["seeds"]}
    for seed, text in CFG["sun_seed_dirs"].items():
        az, el = F.parse_sun(text)
        assert 0.0 <= az < 360.0 and 30.0 <= el < 70.0, seed


def test_the_sun_sets_are_the_planned_three_with_one_gated():
    assert CFG["sun_sets"]["fixed"]["motion_deg_per_frame"] == 0.0
    assert CFG["sun_sets"]["moving_0p1"]["motion_deg_per_frame"] == 0.1
    assert CFG["sun_sets"]["moving_1p0"]["motion_deg_per_frame"] == 1.0
    assert CFG["gated_set"] == "fixed"
    assert sorted(CFG["conditional_sets"]) == ["moving_0p1", "moving_1p0"]


def test_the_acceptance_limits_are_the_planned_values():
    assert CFG["aa_ratio_max"] == 0.015
    assert CFG["aa_half_width_max"] == 0.005
    assert CFG["bootstrap_resamples"] == 10000
    assert CFG["bootstrap_seed"] == 20261109


def test_the_renderer_and_the_model_flag():
    assert "RTX 3080" in CFG["renderer_required"]
    assert CFG["model_scored"] is False


def test_the_tool_names_this_idea():
    assert CFG["tool"].endswith("nosp_x229_scene_shadow_fair.exe")
    assert CFG["tool_source"] == "playground/229_scene_shadow_fair_baseline/cpp/src/nosp_x229_scene_shadow_fair.cpp"
    assert CFG["tool_source"] in PINS


def test_the_pin_keys_include_the_tool_source_and_the_meshes_table():
    assert isinstance(PINS, dict)
    assert CFG["tool_source"] in PINS
    assert CFG["meshes_table"] in PINS
    assert (REPO / CFG["meshes_table"]).is_file()


def test_the_pin_keys_include_each_pool_mesh_and_its_sun_table():
    for m in CFG["meshes_pool"]:
        assert f"playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/{m}.obj" in PINS, m
        assert f"{CFG['tables_dir']}/{m}.sun.bin" in PINS, m


def test_the_meshes_pool_is_the_nine_planned_meshes():
    assert CFG["meshes_pool"] == MESHES


def test_the_pin_keys_include_idea_169s_texts_and_this_ideas_mesh_table():
    for s in SIZES:
        assert f"{CFG['idea169_out']}/{s}.scene.txt" in PINS, s
        assert f"{CFG['idea169_out']}/{s}.mix_1.path.txt" in PINS, s
    assert f"{CFG['idea169_out']}/meshes_sun_tables.txt" in PINS


def test_the_pin_keys_include_idea_166s_scene_build_files():
    for s in SIZES:
        assert f"{CFG['scene_dir']}/{s}.json" in PINS, s
        assert f"{CFG['scene_dir']}/{s}.scene.txt" in PINS, s
        assert f"{CFG['scene_dir']}/paths_{s}.json" in PINS, s
    assert f"{CFG['scene_dir']}/scene_manifest.json" in PINS


def test_the_texel_scenes_are_pinned_and_are_the_three_scene_texts():
    assert len(CFG["texel_scenes"]) == 3
    for p in CFG["texel_scenes"]:
        assert p in PINS, p
