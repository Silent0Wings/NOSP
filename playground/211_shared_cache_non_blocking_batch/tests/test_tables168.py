"""Idea 209: the tables_168 arm. Text checks of the tool and the flow, and arithmetic of the Python port of the key
(scripts/tables168_core.py). Nothing here builds or runs the tool, the flow or the GPU."""
from __future__ import annotations

import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import tables168_core as T  # noqa: E402

TOOL = IDEA / "cpp" / "src" / "nosp_x211_many_copies.cpp"
FLOW = IDEA / "scripts" / "run_flow.py"


def test_tool_has_the_ported_key_and_the_arm():
    src = TOOL.read_text(encoding="utf-8")
    assert "T168TableKey" in src
    assert '"tables_168"' in src
    assert "copies_without_table" in src


def test_flow_writes_the_eleventh_token_and_lists_the_arm():
    text = FLOW.read_text(encoding="utf-8")
    assert "def _table168(" in text
    assert "tables_168" in text.split("ARM_OF_TOOL", 1)[1][:300]


def test_table_magic_is_the_one_of_idea_168():
    assert T.MAGIC == 0x38363154  # "T168" as a little-endian int32


def test_shells_and_bands():
    assert T.shell_of_ratio(0.4) == 0
    assert T.shell_of_ratio(1.1) == 2
    assert T.shell_of_ratio(9.0) == 5
    assert T.BAND_OF_SHELL[5] == 2


def test_key_of_a_view_on_the_x_axis_at_one_r():
    # +x face, u = 2 and v = 2 (y = z = 0): cell 10; shell 2 (1 R) has band 2, so key 10 * 3 + 2 = 32.
    assert T.table_cell(1.0, 0.0, 0.0) == 10
    assert T.eye_key((1.0, 0.0, 0.0), 1.0) == 32


def test_key_of_a_view_on_the_minus_z_axis_at_two_r():
    # -z face: axis 2, negative 1, so (2 * 2 + 1) * 16 = 80, then u = v = 2: cell 90; shell 3 (2 R), band 2: key 272.
    assert T.eye_key((0.0, 0.0, -2.0), 1.0) == 272
