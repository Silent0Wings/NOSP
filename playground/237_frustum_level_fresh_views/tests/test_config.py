"""Idea 237 -- config sanity tests. The declaration is the config (plan section 5)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
CFG_TEXT = (IDEA / "configs" / "fresh_views.json").read_text(encoding="utf-8")
CFG = json.loads(CFG_TEXT)
C232 = json.loads((PLAYGROUND / "232_splat_frustum_cells_view_stop" / "configs" / "frustum_view_stop.json")
                  .read_text(encoding="utf-8"))
SCENES = ["bonsai", "truck", "garden", "stump"]
HEX64 = re.compile(r"^[0-9a-f]{64}$")
FORBIDDEN_WORD = "ag" + "ent"
EM_DASH = chr(0x2014)


def _collect_numbers(obj, out):
    """Collect every int and float (not bool) found anywhere in a parsed JSON value."""
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, dict):
        for value in obj.values():
            _collect_numbers(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _collect_numbers(value, out)
    return out


def test_arms_and_roles():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "const_best", "frustum_level"]
    specs = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert specs == {"full": "none", "const_best": "const", "frustum_level": "both"}
    roles = {a["name"]: a["role"] for a in CFG["arms"]}
    assert "JUDGED" in roles["frustum_level"]
    assert CFG["full_arm"] == "full"
    assert CFG["const_arm"] == "const_best"
    assert CFG["judged_arm"] == "frustum_level"


def test_gate_text_is_in_the_readme_word_for_word():
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert CFG["gate_text"] in readme
    assert CFG["gate_quantifier_phrase"] == "on all four real scenes"
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]
    assert "frustum_level" in CFG["gate_text"]
    assert "30 dB" in CFG["gate_text"]
    assert CFG["gate_option"] == "A"
    assert CFG["gate_min_share"] == 1.0


def test_gate_text_has_no_forbidden_characters():
    assert EM_DASH not in CFG_TEXT
    assert FORBIDDEN_WORD not in CFG_TEXT.lower()


def test_tool_pin_is_232s_or_empty():
    assert CFG["tool"] == C232["tool"]
    assert CFG["tool_sha256"] in ("", C232["tool_sha256"])


def test_all_pins_are_empty_or_64_hex():
    values = [CFG["tool_sha256"]]
    values += list(CFG["parent_pins"].values())
    for scene_map in CFG["parent_output_pins"].values():
        values += list(scene_map.values())
    for scene in SCENES:
        values.append(CFG["decode_confirmed"][scene])
    for value in values:
        assert value == "" or HEX64.match(value), value


def test_scenes_bands_guard_equal_232():
    assert CFG["scenes"] == C232["scenes"]
    assert [s["name"] for s in CFG["scenes"]] == SCENES
    assert CFG["quick_scene"] == C232["quick_scene"]
    assert CFG["decode_confirmed"] == C232["decode_confirmed"]
    assert CFG["res"] == C232["res"]
    assert CFG["cells_depth"] == C232["cells_depth"]
    assert CFG["ladder"] == C232["ladder"]
    assert CFG["max_tile_keys"] == C232["max_tile_keys"]
    assert CFG["sanity"] == C232["sanity"]
    assert CFG["views"]["bands"] == C232["views"]["bands"]
    assert CFG["views"]["elev_band_deg"] == C232["views"]["elev_band_deg"]
    assert CFG["views"]["elev_min_deg"] == C232["views"]["elev_min_deg"]
    assert CFG["views"]["min_angle_deg"] == C232["views"]["min_angle_deg"]
    assert CFG["views"]["guard"] == C232["views"]["guard"]
    assert CFG["quick"]["guard"] == C232["quick"]["guard"]
    assert CFG["quick"]["scene"] == C232["quick"]["scene"]
    assert CFG["quick"]["reference_scene"] == C232["quick"]["reference_scene"]


def test_fresh_views_declared():
    fresh = CFG["views"]["fresh"]
    assert fresh["count"] == 192
    assert fresh["count"] == 3 * 64
    assert fresh["seeds"] == [23701, 23702, 23703]
    assert fresh["id_base"] == 70000
    assert fresh["set"] == "fresh"
    assert CFG["views"]["min_angle_deg"] == 2.0


def test_seeds_and_id_base_appear_in_no_other_idea_config():
    mine = {23701, 23702, 23703, 70000}
    for idea in ("219_", "220_", "230_", "231_", "232_"):
        for path in PLAYGROUND.glob(idea + "*/configs/*.json"):
            found = _collect_numbers(json.loads(path.read_text(encoding="utf-8")), set())
            assert not (found & {float(v) for v in mine}), path


def test_avoid_lists_hold_the_declared_sets():
    def sets_of(entries, idea):
        """View sets listed for one idea (empty when the idea is missing)."""
        for entry in entries:
            if entry["idea"] == idea:
                return set(entry["view_sets"])
        return set()

    avoid = CFG["views"]["avoid"]
    assert sets_of(avoid, "232") == {"train", "calib", "timed", "quality_only"}
    assert sets_of(avoid, "219") == {"tuning", "timed", "quality_only"}
    assert sets_of(avoid, "220") == {"timed", "quality_only"}
    assert sets_of(avoid, "230") == {"timed", "quality_only"}
    assert sets_of(avoid, "231") == {"timed", "quality_only"}
    measure = CFG["views"]["measure_only"]
    assert sets_of(measure, "230") == {"train", "calib"}
    assert sets_of(measure, "231") == {"train", "calib"}
    for entry in avoid + measure:
        assert entry["views_root"].startswith("playground/_output/"), entry["views_root"]


def test_parent_pins_are_declared_and_232_outputs_named():
    assert CFG["parent_scripts"] == "playground/230_splat_cells_view_stop/scripts"
    assert "playground/230_splat_cells_view_stop/scripts/cells_core.py" in CFG["parent_pins"]
    assert CFG["parent_output"]["full"] == "playground/_output/232_splat_frustum_cells_view_stop/full"
    assert set(CFG["parent_output_pins"]) == set(SCENES)
    for scene in SCENES:
        assert set(CFG["parent_output_pins"][scene]) == {
            "policy", "cells_json", "quality_csv", "judged_csv", "timed_csv", "decode_report"}


def test_parent_record_matches_232_summary_when_present():
    summary_path = (PLAYGROUND / "_output" / "232_splat_frustum_cells_view_stop" / "full" / "reports"
                    / "summary.json")
    if not summary_path.is_file():
        pytest.skip("winner 232 summary.json not on disk")
    numbers = _collect_numbers(json.loads(summary_path.read_text(encoding="utf-8")), set())
    for scene in SCENES:
        rec = CFG["parent_record"][scene]
        for key in ("const_level", "const_rung", "worst_db", "median_db", "hit_share", "judged_views"):
            assert float(rec[key]) in numbers, (scene, key)
    assert all(CFG["parent_record"][scene]["judged_views"] == 96 for scene in SCENES)


def test_limits_are_twice_the_estimates():
    expected = {"source", "views", "quality_bonsai", "quality_truck", "quality_garden", "quality_stump", "summary"}
    assert set(CFG["stages"]) == expected
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name
        assert rec["device"], name


def test_quality_and_replay_values():
    assert CFG["quality"]["level_db"] == 30.0
    assert CFG["quality"]["bad_level"] == 0.1
    assert CFG["quality"]["max_failed_pictures"] == 12
    assert CFG["replay"] == {"worst_views": 4, "first_timed_views": 4, "tolerance_db": 1e-6}
