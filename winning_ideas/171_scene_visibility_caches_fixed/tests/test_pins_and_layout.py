"""Idea 171: the pins of the flow (sha256 of every input, the tool and its sources), the 27 networks and 9 meshes, the
sibling winners, the projection triangle counts (idea 166's layouts) and the estimate limits. No GPU, no tool run.
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
IDEA = HERE.parents[1]
REPO = HERE.parents[3]
sys.path.insert(0, str(IDEA / "scripts"))

import flow_math as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "scene_visibility_caches_fixed.json").read_text(encoding="utf-8"))
SCENE_BUILD = REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_every_pinned_input_matches_its_file():
    for rel, want in CFG["pins"].items():
        assert len(want) == 64, rel
        assert (REPO / rel).is_file(), f"{rel} is missing"
        assert sha(REPO / rel) == want, f"{rel} changed"


def test_networks_and_meshes_are_the_27_and_9_of_idea_149():
    pins = CFG["pins"]
    nets = [k for k in pins if k.endswith(".x149net")]
    meshes = [k for k in pins if k.endswith(".obj")]
    assert len(nets) == 27 and len(meshes) == 9
    for n in CFG["meshes_pool"]:
        for s in CFG["seeds"]:
            assert f"playground/_output/149_gpu_resident_visibility/full/05_export/{n}/seed{s}_all.x149net" in pins


def test_scene_files_are_pinned():
    for name in ("scene_manifest.json", "S10.json", "S40.json", "S160.json", "paths_S10.json", "paths_S40.json",
                 "paths_S160.json"):
        assert f"playground/_output/166_real_scene_harness/scene_build/{name}" in CFG["pins"], name


def test_tool_source_and_shaders_match_their_pins():
    src = REPO / CFG["tool_source"]
    assert sha(src) == CFG["tool_source_sha256"] == CFG["tool_source_pin"][1]
    assert CFG["tool_source_pin"][0] == CFG["tool_source"]
    for rel, want in CFG["tool_shader_pins"].items():
        assert sha(REPO / rel) == want, rel


def test_tool_binary_matches_its_pin_when_built():
    tool = REPO / CFG["tool"]
    if tool.is_file():
        assert sha(tool) == CFG["tool_sha256"]
    assert CFG["tool"].endswith("nosp_x171_scene_visibility_caches_fixed.exe")
    assert len(CFG["tool_sha256"]) == 64


def test_projection_triangles_are_idea_166_layout_counts():
    for size, n in CFG["projection_triangles"].items():
        layout = json.loads((SCENE_BUILD / f"{size}.json").read_text(encoding="utf-8"))
        assert int(layout["triangles_total"]) == int(n), size
    assert CFG["projection_triangles"] == {"S10": 2258561, "S40": 9174383, "S160": 38146919}


def test_sibling_winners_are_graduated_folders():
    for arm, folder in CFG["sibling_winners"].items():
        assert (REPO / "winning_ideas" / folder).is_dir(), (arm, folder)
    assert set(CFG["sibling_winners"]) == {"v3", "v2", "onion4"}
    assert CFG["gated_default"] == "v3"


def test_estimate_limits_are_the_owner_limits():
    assert CFG["estimate_limit_minutes"] == 180 and CFG["estimate_target_minutes"] == 150
    assert F.limit_status(CFG["estimate_target_minutes"], CFG["estimate_target_minutes"], CFG["estimate_limit_minutes"]) == "ok"


def test_gate_arms_and_frames_as_declared():
    assert CFG["arms"] == ["draw_all", "obj_frustum", "obj_frustum_b", "v3", "v2", "onion4"]
    assert CFG["cache_arms"] == ["v3", "v2", "onion4"]
    assert CFG["sizes"] == ["S10", "S40", "S160"]
    assert CFG["seeds"] == [1337, 2024, 7]
    assert CFG["frames_per_sample"] == {"S10": 128, "S40": 32, "S160": 8}
    assert CFG["check_frames"] == 128 and CFG["check_min_frames"] == 32
