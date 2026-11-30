"""Idea 236 config checks (no GPU, no tool, seconds). Run: python -B test_config.py

The declaration is the config: the arms, roles and pairs agree, the reused winner 231 inputs equal its config, the pins
have the right form, the seeds are new, every limit is twice its estimate, and the gate is the reported one of the
In force paragraph of the plan.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
CFG_PATH = HERE / "configs" / "onion_in_frame.json"
CFG = json.loads(CFG_PATH.read_text(encoding="utf-8"))
REF231 = json.loads((REPO / "playground" / "231_splat_single_onion_cache" / "configs" / "splat_onion.json")
                    .read_text(encoding="utf-8"))

ARM_NAMES = ["full", "base_t03", "base_twin", "const_best", "const_twin", "onion",
             "miss_trees", "read_trees", "miss_net", "read_net"]
PARENT_FILES = (["playground/231_splat_single_onion_cache/scripts/onion_core.py",
                 "playground/230_splat_cells_view_stop/scripts/cells_core.py"]
                + [f"playground/231_splat_single_onion_cache/cpp/src/x231_{n}.{ext}"
                   for n in ("cells", "ksplat", "net", "onion", "policy", "raster") for ext in ("cpp", "hpp")])
STAGE_NAMES = ["source", "miss_files", "quality_bonsai", "quality_truck", "quality_garden", "quality_stump",
               "time_bonsai", "time_truck", "time_garden", "time_stump", "summary"]
SCENE_NAMES = ["bonsai", "truck", "garden", "stump"]
# The reported gate sentences of the In force paragraph of plan 236, word for word.
GATE_TAIL = ("the GATE is option 'reported only': the run is a measurement and is VALID when the twin controls and the "
             "picture checks hold; no arm passes or fails a speed criterion; the verdict is PASS when every validity line "
             "holds on all four scenes, and the summary still prints, per scene, whether miss_trees is at or below 1.015 "
             "against const_best, as a reported line with no criterion. The idea is a check, never graduates, and nothing "
             "of winner 231 is edited.")


def _all_ints(obj, out):
    """Every integer anywhere in a parsed JSON value."""
    if isinstance(obj, bool):
        return out
    if isinstance(obj, int):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _all_ints(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _all_ints(v, out)
    return out


def test_arms_names_specs_and_roles():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ARM_NAMES and len(set(names)) == len(names)
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert spec["full"] == "none" and spec["base_t03"] == "stop:0.03" and spec["base_twin"] == "stop:0.03"
    assert spec["const_best"] == "const_best" and spec["const_twin"] == "const_best"
    assert spec["onion"] == "onion"
    for a in CFG["arms"]:
        assert a["role"].strip(), a["name"]


def test_pairs_and_roles_agree_with_arms():
    names = [a["name"] for a in CFG["arms"]]
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert CFG["pairs"] == [{"name": "trees", "miss": "miss_trees", "read": "read_trees"},
                            {"name": "net", "miss": "miss_net", "read": "read_net"}]
    for p in CFG["pairs"]:
        assert names.index(p["miss"]) < names.index(p["read"]), p["name"]
        assert spec[p["miss"]] == p["miss"] and spec[p["read"]] == p["read"], p["name"]
    for role in ("full_arm", "baseline_arm", "twin_arm", "const_arm", "const_twin_arm", "warm_arm", "deciding_arm"):
        assert CFG[role] in names, role
    assert CFG["full_arm"] == "full" and CFG["baseline_arm"] == "base_t03" and CFG["twin_arm"] == "base_twin"
    assert CFG["const_arm"] == "const_best" and CFG["const_twin_arm"] == "const_twin"
    assert CFG["warm_arm"] == "onion" and CFG["deciding_arm"] == "miss_trees"
    for name in CFG["screenshot_arms"]:
        assert name in names, name
    assert CFG["screenshot_arms"] == ["onion", "miss_trees", "miss_net"]


def test_gate_is_reported_only_and_word_for_word():
    assert CFG["gate_option"] == "A"
    assert GATE_TAIL in CFG["gate_text"]
    assert CFG["gate_text"].startswith("Idea 236 gate")
    assert CFG["gate_quantifier_phrase"] == "on all four scenes"
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]
    assert CFG["gate_max_ratio"] == 1.015
    assert abs((1.0 + CFG["twin_tolerance"]) - CFG["gate_max_ratio"]) < 1e-12


def test_gate_text_is_in_the_readme():
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    assert GATE_TAIL in readme


def test_pins_have_the_right_form():
    assert sorted(CFG["parent_pins"]) == sorted(PARENT_FILES)
    assert len(CFG["parent_pins"]) == 14
    values = list(CFG["parent_pins"].values())
    for scene in SCENE_NAMES:
        values += list(CFG["parent_output_pins"][scene].values())
    for v in values:
        assert v == "" or re.fullmatch(r"[0-9a-f]{64}", v), v
    assert re.fullmatch(r"[0-9a-f]{64}|", CFG["tool_sha256"]) is not None
    assert CFG["parent_scripts"] == "playground/231_splat_single_onion_cache/scripts"
    assert CFG["parent_manifest"] == "winning_ideas/231_splat_single_onion_cache/MANIFEST.sha256"


def test_output_pins_cover_each_scene_and_key():
    assert sorted(CFG["parent_output_pins"]) == sorted(SCENE_NAMES)
    keys = {"timed_views", "onion", "model", "net", "quality_csv", "truth_csv", "cells_json"}
    for scene in SCENE_NAMES:
        assert set(CFG["parent_output_pins"][scene]) == keys, scene
    assert set(CFG["parent_output"]) == {"full", "quick"}


def test_scenes_and_inputs_equal_winner_231():
    assert CFG["scenes"] == REF231["scenes"]
    assert CFG["quick_scene"] == REF231["quick_scene"]
    assert CFG["decode_confirmed"] == REF231["decode_confirmed"]
    assert CFG["res"] == REF231["res"] and CFG["cells_depth"] == REF231["cells_depth"]
    assert CFG["ladder"] == REF231["ladder"]
    assert CFG["max_tile_keys"] == REF231["max_tile_keys"]
    assert [s["name"] for s in CFG["scenes"]] == SCENE_NAMES
    assert CFG["quick"]["scene"] == REF231["quick_scene"]["name"]


def test_parent_record_matches_the_ladder():
    assert sorted(CFG["parent_record"]) == sorted(SCENE_NAMES)
    for scene in SCENE_NAMES:
        rec = CFG["parent_record"][scene]
        rung = rec["const_rung"]
        assert CFG["ladder"][rung] == rec["const_level"], scene
        assert rec["const_level"] in CFG["ladder"]
        for key in ("onion_ratio_vs_const", "onion_cold_ratio_vs_const"):
            assert 0.5 < rec[key] < 1.5, (scene, key)
    assert CFG["parent_record"]["garden"]["onion_ratio_vs_const"] == 1.0027
    assert CFG["parent_record"]["truck"]["onion_cold_ratio_vs_const"] == 0.9848


def test_seeds_are_new():
    mine = {CFG["timing"]["order_seed"], CFG["timing"]["bootstrap_seed"]}
    assert mine == {23605, 23606}
    for path in sorted((REPO / "playground").glob("*/configs/*.json")):
        if path.resolve() == CFG_PATH.resolve():
            continue
        other = json.loads(path.read_text(encoding="utf-8"))
        hits = set(_all_ints(other, [])) & mine
        assert not hits, (path.name, sorted(hits))


def test_stages_and_limits():
    dicts = {k: v for k, v in CFG["stages"].items() if isinstance(v, dict)}
    assert set(dicts) == set(STAGE_NAMES)
    for name, rec in dicts.items():
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name
        assert rec["device"].strip(), name
    total = sum(rec["estimate_seconds"] for rec in dicts.values())
    assert total == 4220
    timed = sum(dicts[k]["estimate_seconds"] for k in STAGE_NAMES if k.startswith("time_"))
    assert timed == 3150


def test_timing_and_quality_values():
    t = CFG["timing"]
    assert t["repeats"] == 4 and t["warm_repeats"] == 1
    assert t["bootstrap_resamples"] == 2000 and t["bootstrap_alpha"] == 0.05
    assert CFG["quality"]["level_db"] == 30.0 and CFG["quality"]["bad_level"] == 0.1
    assert CFG["quality"]["replay_tolerance_db"] == 1e-6
    assert CFG["twin_tolerance"] == 0.015
    assert CFG["quick"] == {"scene": "bonsai_trimmed", "res": 256, "cells_depth": 8, "repeats": 2}


def test_no_em_dash_and_no_forbidden_word_in_config():
    text = CFG_PATH.read_text(encoding="utf-8")
    assert chr(8212) not in text
    assert ("ag" + "ent") not in text.lower()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
