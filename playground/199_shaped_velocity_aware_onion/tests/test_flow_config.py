"""Idea 199 tests: the config and the flow's wiring, read as text (nothing is imported from the flow, nothing is run).

Run with: python -m pytest playground/199_shaped_velocity_aware_onion/tests (not run by this idea's build).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CONFIG = json.loads((IDEA / "configs" / "shaped_onion.json").read_text(encoding="utf-8"))
FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")


def test_config_keys_present():
    for key in ("tool", "tool_common", "tiers", "seeds", "anchors", "ladder", "dirs", "diagonal",
                "margins_pct_points", "go_margin_pct_points", "go_rule", "arms", "bands", "path_check", "replay",
                "quick", "gate_status", "stages", "pins", "frustum"):
        assert key in CONFIG, key


def test_gate_status_is_the_owner_stand_in_line():
    assert CONFIG["gate_status"] == "COUNT RULE decided by a stand-in reader in the owner's absence, 2026-11-27"


def test_gate_text_has_the_exact_quantifier_phrase():
    assert "for every run (one per mesh and seed)" in FLOW
    assert "for every run" in FLOW


def test_margins_and_go_rule_are_fixed_before_the_run():
    assert CONFIG["margins_pct_points"] == [0.5, 1.0, 2.0]
    assert CONFIG["go_margin_pct_points"] == 1.0
    assert CONFIG["go_rule"]["threshold"] == 2.0
    assert CONFIG["go_rule"]["every_tier"] is True


def test_ladder_sideways_is_geometric_and_radial_adds_two_steps():
    side = CONFIG["ladder"]["steps_sideways"]
    rad = CONFIG["ladder"]["steps_radial"]
    assert len(side) == 7 and len(rad) == 9
    assert rad[:7] == side
    assert rad[7:] == [0.64, 1.28]
    for a, b in zip(side, side[1:]):
        assert abs(b / a - 2.0) < 1e-12


def test_band_edges_sit_between_the_anchor_distances():
    assert CONFIG["bands"]["edges_units"] == [0.0, 2.83, 5.66, 1000000000.0]


def test_store_capacity_is_winner_165s_tuned_setting_and_lru():
    assert CONFIG["arms"]["store_capacity"] == 4
    assert "4 anchors" in CONFIG["arms"]["capacity_source"]
    assert CONFIG["arms"]["eviction"].startswith("lru")
    assert "onion_rule.py" in CONFIG["arms"]["eviction"]


def test_winner180_rule_is_described_as_its_own_configuration():
    assert "two_layer.json" in CONFIG["arms"]["winner180_rule"]
    assert "arc2" in CONFIG["arms"]["winner180_rule"]
    assert "second_candidate" in CONFIG["arms"]["winner180_rule"]
    assert "winning_ideas/165_configurable_onion_cache/GRADUATION.md" in CONFIG["pins"]


def test_arms_present_and_names_used_by_the_flow():
    for name in ("winner180_rule", "zone2deg_cap4", "shaped_momentum_lead1", "shaped_momentum_lead4",
                 "shaped_leave1.2"):
        assert name in FLOW, name
    assert "zone2deg_unbounded" not in FLOW
    assert "sphere_2deg_K1" not in FLOW
    assert "CAPACITY" in FLOW and "lru_slot" in FLOW


def test_even_grid_is_the_finer_grid_and_has_no_duplicate_two_degree_arm():
    assert CONFIG["arms"]["even_zone_grid_deg"] == [2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0]
    assert "if float(z) != SPHERE_ZONE" in FLOW


def test_tiers_have_three_meshes_each_and_nine_in_all():
    tiers = CONFIG["tiers"]
    assert sorted(tiers) == ["T100k", "T250k", "T500k"]
    assert all(len(v) == 3 for v in tiers.values())


def test_every_stage_in_config_is_a_stage_in_the_flow():
    names = set(re.findall(r'_stage\("(\w+)"', FLOW))
    assert names == set(CONFIG["stages"].keys())


def test_timeouts_are_twice_the_estimates():
    for name, rec in CONFIG["stages"].items():
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name


def test_tool_calls_are_killed_by_pid_tree_on_timeout():
    assert "taskkill" in FLOW and '"/T", "/F"' in FLOW
    assert "timeout=float(timeout_s)" in FLOW


def test_pins_cover_every_mesh_input_and_the_obj_files():
    pins = CONFIG["pins"]
    for tier in CONFIG["tiers"].values():
        for mesh in tier:
            assert f"playground/_output/149_gpu_resident_visibility/full/03_labels/{mesh}/held_rows.txt" in pins
            assert f"playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/{mesh}/poses.csv" in pins
            assert f"playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/{mesh}.obj" in pins
            for seed in CONFIG["seeds"]:
                assert (f"playground/_output/149_gpu_resident_visibility/full/05_export/{mesh}/"
                        f"seed{seed}_all.x149net") in pins
            for fname in CONFIG["replay"]["speeds_deg_per_frame"].values():
                assert f"winning_ideas/_output/180_two_layer_prefetch_onion/full/05_paths/{mesh}/{fname}" in pins


def test_only_loaded_rule_files_are_pinned():
    pins = CONFIG["pins"]
    assert "winning_ideas/180_two_layer_prefetch_onion/scripts/two_layer_rule.py" in pins
    assert "winning_ideas/180_two_layer_prefetch_onion/scripts/predict_rule.py" in pins
    assert "winning_ideas/180_two_layer_prefetch_onion/configs/two_layer.json" in pins
    assert "winning_ideas/180_two_layer_prefetch_onion/scripts/paths.py" not in pins
    assert "winning_ideas/165_configurable_onion_cache/scripts/onion_rule.py" not in pins


def test_quick_mode_is_one_mesh_per_tier_and_one_seed():
    q = CONFIG["quick"]
    assert len(q["meshes"]) == 3
    assert {m.split("_")[0] for m in q["meshes"]} == {"T100k", "T250k", "T500k"}
    assert q["seeds"] == [1337]
    assert q["anchors"] == 4


def test_flow_uses_the_shared_pipeline_and_the_gate_spec_as_200_does():
    assert "from pipeline import" in FLOW
    assert "import flow_common as fc" in FLOW
    assert "GATE_SPEC.evaluate(" in FLOW
    assert "ctx.decide_gate(" in FLOW
    assert 'expected = len(ctx.p["meshes"]) * len(ctx.p["seeds"])' in FLOW
