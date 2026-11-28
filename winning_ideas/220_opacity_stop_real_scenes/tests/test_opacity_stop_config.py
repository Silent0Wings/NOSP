"""Idea 220 -- config sanity. No GPU, no scene files, no tool: reads the config and idea 219's and idea 215's configs
(text only) and checks the fixed settings of plan_220 (owner's picks, decision 358)."""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
CFG = json.loads((IDEA / "configs" / "opacity_stop.json").read_text(encoding="utf-8"))
REF219 = json.loads((PLAYGROUND / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json").read_text(encoding="utf-8"))


def _seeds_in(path: Path) -> set:
    """Every integer value of a key that names a seed (text scan of the JSON, no code run)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    found = set()

    def walk(node, key=""):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, int) and not isinstance(node, bool) and "seed" in key:
            found.add(node)

    walk(data)
    return found


def test_arms_are_the_plan_arms():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "full_twin", "stop_t01", "stop_t02", "stop_t03", "stop_t05", "stop_t10"]
    assert len(set(names)) == len(names)
    assert CFG["arms"][0]["spec"] == "none"
    specs = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert specs["full_twin"] == "none"
    assert specs["stop_t01"] == "stop:0.01"
    assert specs["stop_t02"] == "stop:0.02"
    assert specs["stop_t03"] == "stop:0.03"
    assert specs["stop_t05"] == "stop:0.05"
    assert specs["stop_t10"] == "stop:0.1"


def test_gated_arm_is_stop_t03_and_only_it():
    assert CFG["gated_arm"] == "stop_t03"
    gated = [a["name"] for a in CFG["arms"] if "GATED" in a["role"]]
    assert gated == ["stop_t03"]


def test_scenes_and_pins_equal_idea_219():
    ours = {s["name"]: s for s in CFG["scenes"]}
    theirs = {s["name"]: s for s in REF219["scenes"]}
    assert list(ours) == list(theirs) == ["bonsai", "truck", "garden", "stump"]
    for name in ours:
        for key in ("file", "sha256", "splats", "up", "position", "look_at"):
            assert ours[name][key] == theirs[name][key], (name, key)
    assert CFG["quick_scene"] == REF219["quick_scene"]
    assert CFG["tool_sha256"] == REF219["tool_sha256"]
    assert CFG["tool"] == REF219["tool"]
    assert CFG["decode_confirmed"] == REF219["decode_confirmed"]


def test_image_size_and_view_counts():
    assert CFG["res"] == 512
    assert CFG["views"]["timed"]["count"] == 32
    assert CFG["views"]["quality_only"]["count"] == 64
    assert CFG["views"]["min_angle_deg"] == 2.0


def test_seeds_are_new():
    mine = {CFG["views"]["timed"]["seed"], CFG["views"]["quality_only"]["seed"],
            CFG["timing"]["order_seed"], CFG["timing"]["bootstrap_seed"]}
    assert len(mine) == 4
    old = set()
    for path in [PLAYGROUND / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json"]:
        old |= _seeds_in(path)
    for path in glob.glob(str(PLAYGROUND / "215_*" / "configs" / "*.json")):
        old |= _seeds_in(Path(path))
    assert mine.isdisjoint(old), f"seeds reused from idea 219 or 215: {mine & old}"


def test_view_ids_do_not_overlap_idea_219():
    ids_219 = set()
    for key in ("tuning", "timed", "quality_only"):
        ids_219.add(REF219["views"][key]["id_base"])
    assert CFG["views"]["timed"]["id_base"] not in ids_219
    assert CFG["views"]["quality_only"]["id_base"] not in ids_219


def test_stage_limits_are_twice_the_estimates():
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name


def test_stages_match_the_scene_names():
    names = set(CFG["stages"])
    for s in CFG["scenes"]:
        assert f"quality_{s['name']}" in names
        assert f"time_{s['name']}" in names
    assert {"source", "views", "summary"} <= names


def test_gate_text_has_the_quantifier_phrase_word_for_word():
    phrase = CFG["gate_quantifier_phrase"]
    assert phrase == "in every scene"
    assert phrase in CFG["gate_text"]
    assert "35 dB" in CFG["gate_text"]


def test_quality_level_and_guard_rule():
    assert CFG["quality"]["level_db"] == 35.0
    assert CFG["stop_arms"] == ["stop_t01", "stop_t02", "stop_t03", "stop_t05", "stop_t10"]
    assert "stop_guard_rule" in CFG
