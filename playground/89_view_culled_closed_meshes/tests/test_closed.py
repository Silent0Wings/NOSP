"""
Idea 89: small tests of the pool, the mesh source and the wiring to idea 79's flow. These tests need no binaries and no
data: importing run_flow loads idea 79's file by path and reads configs only, and the mesh source reads no dataset at import.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/89_view_culled_closed_meshes/tests -p no:cacheprovider
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import run_flow as RF  # noqa: E402
import closed_source as CS  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

M79 = RF.M79
BAR = CS.BAR
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_view_culled_closed_meshes.md"
PANEL_METRIC = "panel_beaten_fraction"
SIX_CRITERIA = {"ratio_vs_sah", "ci_upper", "ratio_vs_bvh_index", "ratio_vs_best_fixed", "ratio_vs_backface",
                "worst_view_hole_share"}
NEW_79_PINS = ["playground/79_view_culled_imposter_buckets/scripts/run_flow.py",
               "playground/79_view_culled_imposter_buckets/scripts/bucket_core.py",
               "playground/79_view_culled_imposter_buckets/scripts/train_masks.py",
               "playground/79_view_culled_imposter_buckets/configs/buckets.json",
               "build-variants/x79/bin/nosp_x79_buckets.exe"]


def plan_gate_paragraph():
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        if line.startswith("for every gated mesh among"):
            return line
    return None


def test_gate_text_is_the_plan_section_2_paragraph():
    if not PLAN.is_file():
        pytest.skip("the plan is not in this checkout")
    assert plan_gate_paragraph() == RF.GATE


def test_gate_spec_has_the_six_criteria_and_no_panel_criterion():
    metrics = [c.metric for c in RF.GATE_SPEC.criteria]
    assert len(metrics) == 6
    assert set(metrics) == SIX_CRITERIA
    assert PANEL_METRIC not in metrics


def test_gate_spec_phrase_and_units():
    assert RF.GATE_SPEC.quantifier_phrase == ("for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes "
                                              "of ideas 78 and 85")
    assert RF.GATE_SPEC.quantifier_phrase in RF.GATE
    assert "at least" not in RF.GATE_SPEC.quantifier_phrase
    assert RF.GATE_SPEC.min_units == int(RF.CFG["min_meshes"]) == 5


def test_gate_spec_is_consistent_with_the_gate_text():
    assert spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE) == []


def test_rebinding_points_idea_79_at_this_idea():
    assert M79.GATE is RF.GATE
    assert M79.GATE_SPEC is RF.GATE_SPEC
    assert M79.DECLARED == RF.DECLARED
    assert M79.BAR is CS
    assert M79.PANEL is RF.PANEL
    assert M79.CFG is RF.CFG
    assert M79.IDEA == IDEA


def test_panel_dir_routes_idea72_and_objaverse_meshes(monkeypatch):
    assert CS.PANEL_DIR / "bunny" / "poses.csv" == BAR.PANEL_DIR / "bunny" / "poses.csv"
    monkeypatch.setitem(CS.CLOSED["meshes"], "fake_obj", {"path": "x.obj", "sha256": "", "triangles": 1, "source": "78"})
    expected = CS.REPO / CS.CLOSED["pool"]["objaverse_sources"]["78"] / "03_measure" / "fake_obj"
    assert CS.PANEL_DIR / "fake_obj" / "poses.csv" == expected / "poses.csv"


def test_unknown_objaverse_mesh_is_rejected():
    with pytest.raises(ValueError):
        CS.objaverse_entry("no_such_mesh")


def test_idea72_names_are_bar_core_nine_and_uneven_detail_is_left_out():
    assert len(CS.IDEA72) == 9
    assert set(CS.IDEA72) == set(BAR.MESHES)
    assert "uneven_detail_scene" in CS.CLOSED["pool"]["left_out"]
    assert "uneven_detail_scene" not in CS.MESHES


def test_pool_names_lists_idea72_then_sorted_objaverse():
    cfg = {"pool": {"idea72": ["a", "b"], "left_out": ["u"]}, "meshes": {"z": {}, "c": {}}}
    assert CS.pool_names(cfg) == ["a", "b", "c", "z"]


def test_pool_names_rejects_overlap_and_left_out_meshes():
    with pytest.raises(ValueError):
        CS.pool_names({"pool": {"idea72": ["a"], "left_out": []}, "meshes": {"a": {}}})
    with pytest.raises(ValueError):
        CS.pool_names({"pool": {"idea72": ["a"], "left_out": ["u"]}, "meshes": {"u": {}}})


def test_quick_names_is_curved_torus_plus_the_extra_mesh_when_set():
    assert CS.quick_names({"quick_extra": ""}) == ["curved_torus"]
    assert CS.quick_names({"quick_extra": "tiny_obj"}) == ["curved_torus", "tiny_obj"]


def test_missing_source_pins_reports_absent_and_empty_digests():
    assert CS.missing_source_pins({"curved_torus": {"costs_sha256": "abc"}}, ["curved_torus"]) == []
    assert CS.missing_source_pins({}, ["curved_torus"]) == ["curved_torus: no entry in closed.json sources"]
    got = CS.missing_source_pins({"fake": {"costs_sha256": "a", "dataset_sha256": ""}}, ["fake"])
    assert got == ["fake: dataset_sha256, poses_sha256 not pinned"]


def test_config_joined_root_is_the_sources_dir():
    assert RF.CFG["joined_root"] == CS.CLOSED["sources_dir"]


def test_merged_config_keeps_idea_79_settings():
    assert RF.CFG["far_shell_indices"] == [3, 4, 5]
    assert RF.CFG["min_closed_share"] == 0.5
    assert RF.CFG["tool"] == M79.CFG["tool"]


def test_new_idea_79_files_have_pins_entries():
    for rel in NEW_79_PINS:
        assert rel in RF.CFG["pins"]
    assert "playground/73_direction_distance_table/scripts/bar_core.py" in RF.CFG["pins"]
    assert "playground/78_root_bvh_wider_meshes/scripts/wider_core.py" in RF.CFG["pins"]
