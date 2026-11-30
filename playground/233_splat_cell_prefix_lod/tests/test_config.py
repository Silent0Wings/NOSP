"""Idea 233 -- config sanity tests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "knobs.json").read_text(encoding="utf-8"))
W232 = json.loads((REPO / "winning_ideas" / "232_splat_frustum_cells_view_stop" / "configs"
                   / "frustum_view_stop.json").read_text(encoding="utf-8"))


def test_knob_and_arms():
    assert CFG["idea"] == 233 and CFG["knob"] == "prefix" and CFG["idea_arm"] == "cell_prefix"
    names = [a["name"] for a in CFG["arms"]]
    assert names[:5] == ["full", "const_best", "const_twin", "frustum_level", "oracle_uniform"]
    assert names[5] == CFG["idea_arm"] and len(set(names)) == len(names)
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert spec["oracle_uniform"] == "knobs:0" and spec[CFG["idea_arm"]] == "knobs:1"
    assert spec["const_best"] == spec["const_twin"] == "const" and spec["frustum_level"] == "both"
    assert CFG["cell_order"] == "contribution"


def test_scenes_ladder_and_constants_are_winner_232s():
    assert [s["name"] for s in CFG["scenes"]] == ["bonsai", "truck", "garden", "stump"]
    theirs = {s["name"]: s for s in W232["scenes"]}
    for s in CFG["scenes"]:
        for key in ("file", "sha256", "splats", "up", "position", "look_at"):
            assert s[key] == theirs[s["name"]][key], (s["name"], key)
    assert CFG["ladder"] == W232["ladder"] and CFG["res"] == W232["res"] and CFG["cells_depth"] == W232["cells_depth"]
    want = {"bonsai": 0.065, "truck": 0.05, "garden": 0.08, "stump": 0.1}
    for name, level in want.items():
        assert abs(CFG["parent_record"][name]["const_level"] - level) < 1e-12


def test_ladders_and_floor():
    for key in ("cap_ladder", "prefix_ladder"):
        vals = CFG[key]
        assert 1 <= len(vals) <= 7 and vals == sorted(vals) and len(set(vals)) == len(vals)
        assert all(0.0 < v < 1.0 for v in vals)
    assert CFG["quality"]["level_db"] == 30.0 and 0.0 < CFG["quality"]["oracle_slack_db"] <= 0.25
    assert CFG["headroom_ratio_max"] == 0.985 and CFG["headroom_min_scenes"] == 3 and CFG["twin_tolerance"] == 0.015
    assert 1 <= CFG["region_tiles"] <= 64


def test_gate_text():
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]
    assert "ceiling" in CFG["gate_text"] and "never graduated" in CFG["gate_text"]
    assert CFG["idea_arm"] in CFG["gate_text"] and "oracle_uniform" in CFG["gate_text"]


def test_pins_match_disk_when_the_files_exist():
    root = REPO / CFG["parent_output"]["full"]
    patterns = {"policy": "*_policy_*/{s}/policy.bin", "quality_csv": "*_quality_*/{s}/quality.csv",
                "judged_csv": "*_views/{s}/judged.csv", "timed_csv": "*_views/{s}/timed.csv",
                "timing_csv": "*_time_*/timing_{s}.csv"}
    for scene, pins in CFG["parent_output_pins"].items():
        assert set(pins) == set(patterns)
        for key, pat in patterns.items():
            hits = sorted(root.glob(pat.format(s=scene)))
            if len(hits) == 1:
                assert hashlib.sha256(hits[0].read_bytes()).hexdigest() == pins[key], (scene, key)


def test_stage_limits_and_names():
    names = list(CFG["stages"])
    assert names[0] == "source" and names[-1] == "summary" and len(names) == 18
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name
