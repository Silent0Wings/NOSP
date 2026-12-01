"""Idea 238 -- config sanity tests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
CFG = json.loads((IDEA / "configs" / "frustum_view_stop.json").read_text(encoding="utf-8"))
REF220 = json.loads((PLAYGROUND / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json").read_text(encoding="utf-8"))
REF219 = json.loads((PLAYGROUND / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json").read_text(encoding="utf-8"))


def test_arms_and_roles():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "base_t03", "base_twin", "const_best", "const_twin", "frustum_t03",
                     "level", "frustum_level", "frustum_level_model", "oracle_frustum_level",
                     "fixed_t05", "fixed_t065", "fixed_t08", "fixed_t10"]
    assert len(set(names)) == len(names)
    assert CFG["judged_arms"] == ["level", "frustum_level"]
    assert CFG["deciding_arm"] == "frustum_level"
    assert CFG["gate_baseline_arm"] == "const_best"
    assert CFG["reported_baseline_arm"] == "base_t03"
    assert CFG["gate_ratio_max"] == 1.015


def test_gate_quantifier_phrase_in_text():
    assert CFG["gate_quantifier_phrase"] == "on all four real scenes"
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]
    assert "frustum_level" in CFG["gate_text"]
    assert "1.015" in CFG["gate_text"]


def test_scenes_and_pins_match_220_and_219():
    ours = {s["name"]: s for s in CFG["scenes"]}
    theirs = {s["name"]: s for s in REF220["scenes"]}
    assert list(ours) == list(theirs) == ["bonsai", "truck", "garden", "stump"]
    for name in ours:
        for key in ("file", "sha256", "splats", "up", "position", "look_at"):
            assert ours[name][key] == theirs[name][key], (name, key)
    assert CFG["quick_scene"] == REF220["quick_scene"]
    assert CFG["decode_confirmed"] == REF220["decode_confirmed"]
    for k, v in CFG["decode_confirmed"].items():
        if k in REF219["decode_confirmed"]:
            assert REF219["decode_confirmed"][k] == v, k


def test_parent_pins_match_disk():
    assert CFG["parent_pins"]
    for rel, sha in CFG["parent_pins"].items():
        p = REPO / rel
        assert p.is_file(), rel
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        assert got == sha, rel


def test_seeds_and_id_bases_are_new():
    mine = {CFG["views"][s]["seed"] for s in ("train", "calib", "timed", "quality_only")}
    mine |= {CFG["timing"]["order_seed"], CFG["timing"]["bootstrap_seed"], CFG["fit_seed"]}
    assert len(mine) == 7
    old_seeds = {21901, 21902, 21903, 21905, 22001, 22002, 22003, 22004,
                 23001, 23002, 23003, 23004, 23005, 23006, 23007,
                 23101, 23102, 23103, 23104, 23105, 23106, 23107}
    assert mine.isdisjoint(old_seeds)

    my_ids = {CFG["views"][s]["id_base"] for s in ("train", "calib", "timed", "quality_only")}
    assert len(my_ids) == 4
    old_ids = {0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 10000, 20000, 30000, 40000}
    assert my_ids.isdisjoint(old_ids)


def test_guard_and_stage_limits():
    assert CFG["views"]["guard"]["max_boxes"] == 3
    assert CFG["quick"]["guard"]["max_boxes"] == 3
    for name, rec in CFG["stages"].items():
        if isinstance(rec, dict):
            assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name


def test_floor_is_28_and_the_30_db_references_are_fixed_arms():
    assert CFG["quality"]["level_db"] == 28.0
    assert CFG["quality"]["calib_level_db"] == 28.5
    assert 28.0 in CFG["quality"]["db_levels"] and 30.0 in CFG["quality"]["db_levels"]
    assert "28 dB or more" in CFG["gate_text"] and "28.5 dB" in CFG["gate_text"]
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    want = {"bonsai": 0.065, "truck": 0.05, "garden": 0.08, "stump": 0.10}
    for scene, level in want.items():
        arm = CFG["ref30_arm"][scene]
        assert arm in CFG["reported_arms"] and arm in CFG["stop_arms"]
        assert abs(float(spec[arm].split(":")[1]) - level) < 1e-9


def test_views_are_the_views_of_winner_232():
    w = REPO / "winning_ideas" / "232_splat_frustum_cells_view_stop" / "configs" / "frustum_view_stop.json"
    theirs = json.loads(w.read_text(encoding="utf-8"))
    assert CFG["views"]["train"] == theirs["views"]["train"]
    assert CFG["views"]["calib"] == theirs["views"]["calib"]
    assert CFG["views"]["timed"] == theirs["views"]["timed"]
    assert CFG["views"]["quality_only"] == theirs["views"]["quality_only"]
    assert CFG["ladder"] == theirs["ladder"]
