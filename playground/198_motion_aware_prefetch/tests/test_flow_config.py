"""
Idea 198: config and text checks. No flow run, no GPU, no network, no random numbers. Run from the repository root:
    python -m pytest playground/198_motion_aware_prefetch/tests/test_flow_config.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

import motion_core as MC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "motion_prefetch.json").read_text(encoding="utf-8"))
WORD = "a" + "gent"  # the forbidden word, built so that this file never contains it


def used():
    return MC.used_seed_set(CFG["seeds_already_used"])


def test_config_keys_present():
    for key in ("base_side", "mips", "height", "first_scored_view", "budget_share", "score_path_seed_base", "score_views",
                "count_seeds", "speeds", "gate_threshold_deg", "count_rule", "deciding_metric", "gate_status", "pins",
                "meshes", "tiers", "quick_meshes", "data_template", "core_113", "config_113", "core_187", "core_195",
                "core_206", "times_196", "seeds_already_used", "stage_limits", "guess_method", "motion_kinds",
                "abrupt_kinds", "kind_seed_bases", "abrupt", "abrupt_window_frames"):
        assert key in CFG, key
    for stage in ("source", "labels", "count", "summary"):
        assert int(CFG["stage_limits"][stage]["timeout_s"]) >= 2 * int(CFG["stage_limits"][stage]["estimate_s"]), stage


def test_count_rule_values_are_the_decided_ones():
    rule = CFG["count_rule"]
    assert float(rule["gap_share_min"]) == 0.02
    assert float(rule["upload_ratio_max"]) == 1.0
    assert rule["go"] == "GO to step 2" and rule["no"] == "NO second step"
    assert CFG["gate_status"] == "COUNT RULE decided by a stand-in reader in the owner's absence, 2026-11-27"
    assert "stall" in CFG["deciding_metric"] and "1.0 times" in CFG["deciding_metric"]


def test_speeds_are_the_subdivisions_of_the_brief():
    assert [int(k) for k in CFG["speeds"]] == [1, 2, 4, 8, 16]


def test_first_scored_view_is_at_least_two_and_count_limits_are_set():
    assert int(CFG["first_scored_view"]) >= 2
    assert int(CFG["stage_limits"]["count"]["estimate_s"]) == 600
    assert int(CFG["stage_limits"]["count"]["timeout_s"]) == 1800


def test_meshes_and_tiers_match_idea_206():
    cfg206 = json.loads((REPO / "playground/206_mip_residency_on_demand/configs/on_demand.json").read_text(encoding="utf-8"))
    assert list(CFG["meshes"]) == list(cfg206["meshes"])
    assert list(CFG["tiers"]) == list(cfg206["tiers"])
    assert all(m in CFG["meshes"] for m in CFG["quick_meshes"])  # quick uses a mesh of this idea's list (T100k_2 since round 2)
    for m in CFG["meshes"]:
        assert m.split("_")[0] in CFG["tiers"]


def test_pins_are_repository_relative_and_cover_the_read_files():
    keys = list(CFG["pins"].keys())
    assert all(not k.startswith("/") and "\\" not in k for k in keys)
    for rel in (CFG["core_113"], CFG["config_113"], CFG["core_187"], CFG["core_195"], CFG["core_206"], CFG["times_196"]):
        assert rel in keys, rel
    assert sum(1 for k in keys if k.endswith("data.npz")) == len(CFG["meshes"])


def test_new_seeds_do_not_overlap_seeds_already_used():
    path, tex = MC.new_seed_list(CFG["score_path_seed_base"], CFG["count_seeds"], len(CFG["meshes"]))
    assert len(path) == len(CFG["meshes"]) and len(tex) == len(CFG["count_seeds"]) * len(CFG["meshes"])
    kinds_path = [base + i for base in CFG["kind_seed_bases"].values() for i in range(len(CFG["meshes"]))]
    assert MC.seeds_in_used(path + tex + kinds_path, used()) == []


def test_motion_kinds_and_their_seed_bases_are_consistent():
    assert list(CFG["motion_kinds"]) == ["smooth", "sudden_turns", "stop_and_go", "reversals"]
    assert list(CFG["abrupt_kinds"]) == list(MC.ABRUPT_KINDS)
    assert int(CFG["kind_seed_bases"]["smooth"]) == int(CFG["score_path_seed_base"])
    assert set(CFG["kind_seed_bases"]) == set(CFG["motion_kinds"])
    bases = sorted(int(v) for v in CFG["kind_seed_bases"].values())
    assert all(b2 - b1 >= 2 * len(CFG["meshes"]) for b1, b2 in zip(bases, bases[1:]))  # the ranges do not touch


def test_abrupt_parameters_are_sane():
    a = CFG["abrupt"]
    lo, hi = (float(x) for x in a["turn_deg"])
    assert 0.0 < lo <= hi <= 180.0
    assert int(a["turns_per_walk"]) >= 1 and int(a["turn_min_gap"]) >= 2
    s_lo, s_hi = (int(x) for x in a["stop_frames"])
    assert 1 <= s_lo <= s_hi and int(a["stops_per_walk"]) >= 1
    assert 0.0 <= float(a["restart_turn_prob"]) <= 1.0
    assert int(a["reversals_per_walk"]) >= 1 and int(a["reversal_min_gap"]) >= 2
    law = a["step_law"]
    assert float(law["mean_rad"]) == 0.24 and float(law["sd_rad"]) == 0.06  # 113's smooth step law
    assert 0.0 < float(law["floor_rad"]) < float(law["mean_rad"])
    assert 0.0 < float(law["shell_switch_per_coarse_view"]) <= 0.1
    assert int(CFG["abrupt_window_frames"]) >= 1
    assert int(CFG["score_views"]) >= 2 * (s_hi + 2) + 2 * int(a["turn_min_gap"])  # room for the schedules


def test_the_overlap_check_detects_seeds_used_before():
    u = used()
    assert MC.seeds_in_used([20280100, 20280308, 20280500, 20280605], u) == [20280100, 20280308, 20280500, 20280605]
    assert MC.seeds_in_used([20261313, 20270508, 20261109], u) == [20261109, 20261313, 20270508]
    assert MC.seeds_in_used([20280700, 20280708, 20280800], u) == []


def test_the_seed_inventory_names_every_idea_read():
    for idea in ("113", "187", "192", "195", "196", "206"):
        assert idea in CFG["seeds_already_used"], idea
    assert all(int(v["mesh_index_max"]) >= len(CFG["meshes"]) - 1 for k, v in CFG["seeds_already_used"].items()
               if not k.startswith("_"))


def test_no_forbidden_word_in_any_file():
    for path in IDEA.rglob("*"):
        if path.is_file() and path.suffix.lower() in (".py", ".md", ".json", ".bat"):
            text = path.read_text(encoding="utf-8").lower()
            if path.name == "README.md" and "<!-- idea-card:start" in text and "<!-- idea-card:end -->" in text:
                # the generated card is written from doc/ideas/catalog.json, not in this folder
                text = text.split("<!-- idea-card:start")[0] + text.split("<!-- idea-card:end -->", 1)[1]
            assert WORD not in text, str(path)
