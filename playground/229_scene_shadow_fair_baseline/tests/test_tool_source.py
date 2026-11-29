"""Text checks of idea 229's tool source (cpp/src/nosp_x229_scene_shadow_fair.cpp). The source is read as text only: nothing
is compiled or run. The checks name the two new arms, the one glMultiDrawElements call of the fair arm, and the
MD_FLAGS_CHECK line the flow reads.
"""
from __future__ import annotations

import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SRC = IDEA / "cpp" / "src" / "nosp_x229_scene_shadow_fair.cpp"
TEXT = SRC.read_text(encoding="utf-8", errors="replace")


def test_the_tool_source_is_there():
    assert SRC.is_file()


def test_the_tool_names_the_fair_baseline_arm():
    assert re.search(r'"grp_frustum_tuned_md"(?!_)', TEXT)


def test_the_tool_names_the_aa_twin_of_the_fair_baseline():
    assert '"grp_frustum_tuned_md_b"' in TEXT


def test_the_tool_names_the_table_arm():
    assert '"t_sun"' in TEXT


def test_the_known_arm_set_holds_the_five_timed_arms_and_the_twin():
    # The tool has more than one set named `known` (its options, its arms): the arms' set is the one holding "t_sun".
    blocks = [m.group(1) for m in re.finditer(r"known\s*=\s*\{([^}]*)\}", TEXT) if '"t_sun"' in m.group(1)]
    assert blocks, "no known-arms set"
    for name in ("shadow_all", "grp_frustum_tuned", "grp_frustum_tuned_md", "grp_frustum_tuned_md_b", "t_sun"):
        assert any(f'"{name}"' in blk for blk in blocks), name


def test_the_tool_calls_glMultiDrawElements_for_the_fair_arm():
    # The non-indirect call (gl.MultiDrawElements); the indirect-count calls do not count.
    assert re.search(r"\bMultiDrawElements\s*\(", TEXT)
    assert "MultiDrawElementsIndirectCount" in TEXT  # idea 169's table arm, still in this tool


def test_the_tool_prints_the_md_flags_check_line():
    assert "MD_FLAGS_CHECK" in TEXT
    assert re.search(r'printf\(\s*"[^"]*MD_FLAGS_CHECK', TEXT)
    assert "differing_flags" in TEXT


def test_the_tool_has_the_shadow_pixels_mode_the_flow_calls():
    assert '"shadow_pixels_selfcheck"' in TEXT
    assert '"scene"' in TEXT
