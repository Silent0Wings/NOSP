"""Idea 211 (the tables_168 arm of idea 209): winner 168's stored-table lookup, ported to Python for the flow's checks (the tables_168 key on a toy eye, and
the table's group count against this tool's). Ported from winning_ideas/168_scene_stored_tables/cpp/src/
nosp_x168_scene_stored_tables.cpp: TableCell (~1078), TableShellOfRatio (~1094), TableKey (~1109), EyeKey (~1215).

Table file (168's format): int32 magic, int32 K (288 keys), int32 G (groups), uint8 rows[K * G], uint8 constant[G].
A key is cell * 3 + band: 96 cells (6 axis faces x 4 x 4), 3 bands (kBandOfShell over 6 shells).

The timed tables_168 arm is built in the tool (cpp/src/nosp_x211_many_copies.cpp, T168* functions, the same key). This module
is the Python port used by the text and arithmetic checks in tests/test_tables168.py; the flow does not draw with it.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Optional, Sequence

MAGIC = 943075668
CELLS_PER_SIDE = 4
BANDS = 3
BAND_OF_SHELL = (0, 1, 2, 2, 2, 2)
SHELL_SCALE = (0.4, 0.6, 1.0, 2.0, 4.0, 8.0)


def table_cell(x: float, y: float, z: float) -> int:
    c = (x, y, z)
    axis = 0
    for i in (1, 2):  # the first of equal maxima
        if abs(c[i]) > abs(c[axis]):
            axis = i
    negative = 1 if c[axis] < 0.0 else 0
    dominant = abs(c[axis])

    def side(k: int) -> int:
        v = math.floor((c[k] / dominant + 1.0) * 0.5 * CELLS_PER_SIDE)
        return min(max(v, 0), CELLS_PER_SIDE - 1)

    u = side((axis + 1) % 3)
    v = side((axis + 2) % 3)
    return (axis * 2 + negative) * CELLS_PER_SIDE * CELLS_PER_SIDE + u * CELLS_PER_SIDE + v


def shell_of_ratio(ratio: float) -> int:
    """Nearest scale on the linear scale; the first of equal gaps (numpy argmin)."""
    best, best_gap = 0, abs(ratio - SHELL_SCALE[0])
    for s in range(1, len(SHELL_SCALE)):
        gap = abs(ratio - SHELL_SCALE[s])
        if gap < best_gap:
            best, best_gap = s, gap
    return best


def table_key(x: float, y: float, z: float, shell: int) -> int:
    if not 0 <= shell < len(SHELL_SCALE):
        raise ValueError("shell must be 0..5")
    return table_cell(x, y, z) * BANDS + BAND_OF_SHELL[shell]


def eye_key(rel: Sequence[float], unit: float) -> int:
    """The key of an eye given relative to the rig centre, in the mesh frame (168's EyeKey)."""
    dist = math.sqrt(rel[0] * rel[0] + rel[1] * rel[1] + rel[2] * rel[2])
    if dist == 0.0:
        raise ValueError("a camera cannot sit on the rig centre")
    return table_key(rel[0], rel[1], rel[2], shell_of_ratio(dist / unit))


def read_table(path: Path) -> dict:
    """The table of one mesh and seed: {'K', 'G', 'rows' (bytes K*G), 'constant' (bytes G)}; a bad magic is an error."""
    blob = path.read_bytes()
    magic, k, g = struct.unpack_from("<iii", blob, 0)
    if magic != MAGIC:
        raise ValueError(f"not a stored table (bad magic): {path}")
    rows = blob[12:12 + k * g]
    constant = blob[12 + k * g:12 + k * g + g]
    if len(constant) != g or len(blob) != 12 + k * g + g:
        raise ValueError(f"table size does not match K x G + G: {path}")
    return {"K": k, "G": g, "rows": rows, "constant": constant}


def table_row(table: dict, key: int) -> bytes:
    if not 0 <= key < table["K"]:
        raise ValueError("table key outside the table")
    g = table["G"]
    return table["rows"][key * g:(key + 1) * g]


def groups_match(table: dict, parts_count: Optional[int]) -> bool:
    """True when the table has one column per part of this tool's scene (the flow's group-layout check)."""
    return parts_count is not None and int(table["G"]) == int(parts_count)
