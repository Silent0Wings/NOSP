"""Idea 165: the config's settings load into the rule, the read-only inputs match their pins, and the tuning draw
cannot reach a held-out view. Run with the other tests in this folder."""
import hashlib
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
IDEA = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.path.abspath(os.path.join(IDEA, "..", ".."))
sys.path.insert(0, os.path.join(IDEA, "scripts"))

import onion_rule as R  # noqa: E402

CFG = os.path.join(IDEA, "configs", "configurable_onion_cache.json")
TOOL_149_SHA = "97aff2287767b6e3cdeaeebb37418b5d21a40a45abb4bc8af21a62dae67c3c6c"


def load():
    with open(CFG, encoding="utf-8") as f:
        return json.load(f)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_settings_load_into_the_rule():
    cfg = load()
    R.OnionConfig.from_dict(cfg["v2_setting"])
    R.OnionConfig.from_dict(cfg["reported_arms"]["two_layer"])
    for q in cfg["tuning"]["quick_grid"]:
        R.OnionConfig(K=q["K"], zone_deg=q["zone_deg"], search=q["search"], protocol=q["protocol"])
    grid = cfg["tuning"]["grid"]
    assert grid["K"] == [1, 4, 16, 64] and grid["zone_deg"] == [1.0, 2.0, 4.0]


def test_v2_setting_is_149_v2():
    v2 = R.OnionConfig.from_dict(load()["v2_setting"])
    assert (v2.K, v2.zone_deg, v2.search, v2.protocol, v2.layered) == (1, 2.0, "linear", "per_view", False)


def test_tool_pins():
    """This idea's tool is pinned; idea 149's pinned reference tool (the same-as-149 check) is pinned to its own hash."""
    cfg = load()
    assert cfg["tool"] == "build-variants/x165/bin/nosp_x165_configurable_onion.exe"
    assert cfg["reference_tool"] == "build-variants/x149/bin/nosp_x149_gpu_visibility.exe"
    assert cfg["reference_tool_sha256"] == TOOL_149_SHA
    assert len(cfg["tool_sha256"]) == 64
    path = os.path.join(REPO, cfg["tool"])
    if os.path.isfile(path):
        assert sha(path) == cfg["tool_sha256"]
    ref = os.path.join(REPO, cfg["reference_tool"])
    if os.path.isfile(ref):
        assert sha(ref) == TOOL_149_SHA


def test_all_pins_match_their_files():
    cfg = load()
    checked = 0
    for block in (cfg["weights"], cfg["held_rows"]):
        for name, entry in block.items():
            path = os.path.join(REPO, entry["path"])
            assert os.path.isfile(path), name
            assert sha(path) == entry["sha256"], name
            checked += 1
    assert checked == 54 + 9


def test_source_pins_match_their_files():
    """Idea 101's state, the meshes and the poses that the flow reads (pinned in the config)."""
    cfg = load()
    entries = [cfg["source_state"]] + list(cfg["mesh_obj"].values()) + list(cfg["poses"].values())
    for entry in entries:
        path = os.path.join(REPO, entry["path"])
        assert os.path.isfile(path), entry["path"]
        assert sha(path) == entry["sha256"], entry["path"]


def test_held_lists_have_108_views_each():
    cfg = load()
    for name, entry in cfg["held_rows"].items():
        with open(os.path.join(REPO, entry["path"]), encoding="utf-8") as f:
            ids = [int(x) for x in f.read().split()]
        assert len(ids) == 108, name


def test_tuning_guard_blocks_held_views_of_a_real_list():
    cfg = load()
    with open(os.path.join(REPO, cfg["held_rows"]["T100k_1"]["path"]), encoding="utf-8") as f:
        held = [int(x) for x in f.read().split()]
    g = R.HeldOutGuard(held)
    with pytest.raises(PermissionError):
        g.tuning_view(held[0])
