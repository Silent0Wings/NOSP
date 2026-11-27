"""Idea 214 - the config keys, the pins' form, the frame bins, the gate declaration text and the folder's wording.
Reads files only; no tool is run and nothing is written."""
import json
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CFG = json.loads((IDEA / "configs" / "longer_motion.json").read_text(encoding="utf-8"))
STAGES = ("source", "motion", "timing", "score", "summary")


def test_config_has_the_keys_the_flow_reads():
    for key in ("tool", "tool_sha256", "idea184_flow", "meshes", "frames", "paths", "motion_seed", "motion_kinds", "motion",
                "frame_bins", "tau", "quality_limit", "max_root_depth", "interval_frames", "arms", "warmup", "repeats",
                "order_seed", "block_min_ns", "aa_ratio_max", "aa_half_width_max", "allow_battery", "ci_level",
                "ci_resamples", "ci_seed", "quick", "stage_limits", "pins", "gate_status", "estimate_total_min"):
        assert key in CFG, key
    for stage in STAGES:
        assert "timeout_s" in CFG["stage_limits"][stage], stage


def test_design_numbers_are_the_decided_ones():
    assert CFG["frames"] == 400
    assert CFG["paths"] == 8
    assert CFG["tau"] == 2.5
    assert CFG["quality_limit"] == 1.05
    assert CFG["motion_kinds"] == ["drift", "growing"]
    assert CFG["motion"]["growing"]["amplitude_last"] == 3.0
    assert CFG["motion"]["drift"]["reference_frames"] == 32
    assert CFG["motion"]["growing"]["cycle_frames"] == 32
    assert "cycles" not in CFG["motion"]["growing"]
    assert CFG["path_id_offset"] == 96  # ids 0 to 95 belong to idea 205's generator
    assert len(CFG["meshes"]) == 12
    assert all(name.startswith("F") for name in CFG["meshes"])
    assert CFG["quick"] == {"frames": 64, "paths": 2, "meshes": 2, "repeats": 3}


def test_frame_bins_cover_every_frame_once():
    bins = CFG["frame_bins"]
    assert bins == [[1, 32], [33, 100], [101, 200], [201, 400]]
    assert bins[0][0] == 1 and bins[-1][1] == CFG["frames"]
    for (lo1, hi1), (lo2, _) in zip(bins, bins[1:]):
        assert lo2 == hi1 + 1


def test_gate_status_and_arms_are_declared():
    assert CFG["gate_status"] == "MEASUREMENT ONLY (decided by a stand-in reader in the owner's absence, 2026-11-27)"
    assert set(CFG["arms"]) == {"baseline", "baseline_b", "growth", "always_refit", "interval_8"}
    assert CFG["interval_frames"] == 8


def test_pins_and_hashes_have_the_right_form():
    sha = re.compile(r"^[0-9a-f]{64}$")
    assert sha.match(CFG["tool_sha256"])
    for rel, want in CFG["pins"].items():
        assert sha.match(want), rel
    for name, mesh in CFG["meshes"].items():
        assert sha.match(mesh["tree_sha256"]), name
        assert sha.match(mesh["groups_sha256"]), name
        assert mesh["tree"].endswith("tree.bin") and mesh["groups"].endswith("groups.csv"), name


def test_run_flow_declares_the_gate_phrase_it_quantifies():
    text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "on every mesh and motion kind of the run" in text
    assert 'unit="run"' in text


def test_the_folder_avoids_the_banned_word():
    banned = re.compile(r"\b" + "ag" + "ent", re.IGNORECASE)
    for path in IDEA.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix in (".py", ".json", ".md", ".bat"):
            assert not banned.search(path.read_text(encoding="utf-8")), str(path)
