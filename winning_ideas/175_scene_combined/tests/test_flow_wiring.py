"""Idea 175: the flow passes the right arms and the renderer check, and the tool's printed lines parse. Text checks on the
flow source and on made-up tool output; no GPU, no tool run."""
import json

import conftest  # noqa: F401
import pytest

import flow_math as F
import run_flow as R
from conftest import IDEA, REPO

SRC = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")


def test_the_eight_arms_are_the_tool_default_arms():
    assert R.ARMS == ["plain", "plain_b", "all_all", "comb_a", "comb_b", "only_171", "only_168", "only_169"]
    assert R.COMB == ["comb_a", "comb_b"]
    assert R.SINGLE == ["only_171", "only_168", "only_169"]


def test_the_timed_call_is_the_frame_mode_with_the_three_tables_and_one_sun():
    assert '"--mode", "frame"' in SRC
    for flag in ('"--tables168"', '"--tables169"', '"--sun"', '"--order-seed"', '"--out"', '"--stats-out"'):
        assert flag in SRC


def test_the_renderer_is_checked_and_required():
    assert R.RENDERER == "RTX 3080"
    assert "RENDERER" in SRC and "renderer" in SRC


def test_the_timer_line_is_frame_ms_not_scene_ms():
    assert "parse_frame_ms" in SRC
    text = "FRAME_MS setup=1.0 rounds=2.0 stats=3.0\n"
    assert F.parse_frame_ms(text)["rounds_ms"] == 2.0
    with pytest.raises(ValueError):
        F.parse_frame_ms("nothing here")


def test_frame_mixed_needs_every_arm_once():
    text = ("FRAME_MIXED arm=plain camera_differing=0 casters_differing=0 object_frames=320\n"
            "FRAME_MIXED arm=comb_a camera_differing=188 casters_differing=0 object_frames=320\n")
    got = F.parse_frame_mixed(text, ["plain", "comb_a"])
    assert got["comb_a"]["camera_differing"] == 188
    with pytest.raises(ValueError):
        F.parse_frame_mixed(text, ["plain", "comb_a", "comb_b"])


def test_frame_checks_parse_the_four_numbers():
    text = ("FRAME_CHECK arm=plain sun_texels_differing_pct=0.0000 image_differing_pct=0.0000 hidden_parts_pct=0.0000 "
            "hidden_pixels_pct=0.0000\n"
            "FRAME_CHECK arm=comb_b sun_texels_differing_pct=0.0000 image_differing_pct=0.1755 hidden_parts_pct=2.5315 "
            "hidden_pixels_pct=5.2068\n")
    got = F.parse_frame_checks(text, ["plain", "comb_b"])
    assert got["comb_b"]["hidden_pixels_pct"] == pytest.approx(5.2068)


def test_independence_and_shading_lines_parse():
    ind = F.parse_independence("INDEPENDENCE_CHECK differing=0 offscreen_casters_drawn=1356 offscreen_casters_missing=0 "
                               "sun_map_differing_texels=0 frames=32\n")
    assert ind["offscreen_casters_drawn"] == 1356 and ind["differing"] == 0
    sh = F.parse_shading("[x149] SHADING_CHECK frustum_vs_all_differing_pixels=0 shadow_live_pixels=638212 "
                         "sunmap_differing_texels=0\n")
    assert sh["shadow_live_pixels"] == 638212


def test_the_scene_mixed_line_of_the_171_family_parses():
    line = "MIXED_CHECK differing=0 object_frames=2163 objects=6 arms=v3,v2,onion4 frames=128 min_frames=32\n"
    assert F.parse_mixed_check(line) == {"differing": 0, "object_frames": 2163, "objects": 6}


def test_the_bias_lines_are_reported_by_value():
    rows = F.parse_bias("BIAS_CHECK set=all bias=0.0010 acne_pct=24.3800 peter_pct=46.8300\n")
    assert rows[0]["bias"] == pytest.approx(0.001) and rows[0]["peter_pct"] == pytest.approx(46.83)


def test_the_check_lines_of_the_plan_are_all_in_the_flow():
    for needle in ("sun_shadow_selfcheck", "sun_shadow_pixels_selfcheck", "sun_mixed_selfcheck", "tab_selfcheck",
                   "tab_table_selfcheck", "tab_rows_selfcheck", "tab_bins_selfcheck", "tab_part_selfcheck",
                   "tab_mixed_selfcheck", "tab_drawn_pixels_selfcheck", "scene_mixed_selfcheck", "frame_mixed_selfcheck",
                   "frame_pixels_selfcheck", "independence_selfcheck", "shading_selfcheck", "bias_selfcheck"):
        assert needle in SRC, needle


def test_the_flow_compares_the_suns_with_idea_169():
    assert "SUN_169" in SRC
    assert R.SUN_169 == R.CFG["sun_seed_dirs"]


def test_quick_and_full_sets_match_the_plan():
    assert R._sets("quick") == {"walk_through": R.CFG["sets"]["walk_through"], "slow": R.CFG["sets"]["slow"]}
    assert R._sizes("quick") == ["S10"]
    assert R._seeds("quick") == [1337]
    assert R._seeds("full") == [1337, 2024, 7]


def test_the_quick_projection_is_built_from_the_config_not_from_the_built_sizes():
    # The quick run builds S10 only; the projection uses the layout counts of every size (no crash on the others).
    tri = {k: int(v) for k, v in R.CFG["projection_triangles"].items()}
    tri.update({"S10": 2258561})
    plan = R._plan("full", tri, R.CFG["frames_per_sample"], 0.1)
    assert set(plan["sizes"]) == {"S10", "S40", "S160"}
    json.dumps(plan["sizes"])
