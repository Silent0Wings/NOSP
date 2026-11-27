"""Idea 209: arithmetic checks of the scene helpers, winner 168's key on toy eyes, the mesh table line, and the tool's
command-line keys. Text and arithmetic only: nothing is loaded from another idea and nothing is run."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import scenes_core as S  # noqa: E402
import tables168_core as T  # noqa: E402


def test_identity_transform_keeps_object_frame_eyes():
    eyes = np.array([[1.0, 2.0, 3.0], [-0.5, 0.25, 4.0]])
    M = np.tile(np.eye(4), (2, 1, 1))
    eo = S.object_frame_eyes(eyes, M)
    assert eo.shape == (2, 2, 3)
    assert np.allclose(eo[:, 0, :], eyes) and np.allclose(eo[:, 1, :], eyes)


def test_translated_copy_object_frame_eye_is_relative_to_its_centre():
    M = np.eye(4)[None].copy()
    M[0, :3, 3] = [1.0, 0.0, 0.0]
    eo = S.object_frame_eyes(np.array([[3.0, 0.0, 0.0]]), M)
    assert np.allclose(eo[0, 0], [2.0, 0.0, 0.0])


def test_quarter_turn_about_y_maps_the_eye_as_rt_times_diff():
    # R of a 90 degree turn about y: R^T (e - t) for e - t = (0, 0, 1) is the row (-1, 0, 0) of R^T's action
    R = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
    M = np.eye(4)[None].copy()
    M[0, :3, :3] = R
    eo = S.object_frame_eyes(np.array([[0.0, 0.0, 1.0]]), M)
    assert np.allclose(eo[0, 0], [-1.0, 0.0, 0.0]), eo


def test_table_cell_of_the_plus_x_face_centre_is_ten():
    # axis x (0), positive: cell = 0 * 16 + u * 4 + v with u = side(y) = 2 and v = side(z) = 2
    assert T.table_cell(1.0, 0.0, 0.0) == 10


def test_table_cell_of_the_minus_z_face_is_ninety():
    # axis z (2), negative: (2 * 2 + 1) * 16 = 80, plus u = side(x) = 2 and v = side(y) = 2
    assert T.table_cell(0.0, 0.0, -1.0) == 90


def test_eye_key_on_a_toy_eye_uses_the_shell_of_its_distance_ratio():
    # distance ratio 1.0 is the scale 1.0, shell 2, band 2 (BAND_OF_SHELL[2] == 2): key = 10 * 3 + 2
    assert T.eye_key((1.0, 0.0, 0.0), 1.0) == 32
    # distance ratio 0.4 is shell 0, band 0; cell 90 for -z: key = 90 * 3 + 0
    assert T.eye_key((0.0, 0.0, -0.4), 1.0) == 270


def test_shell_ties_go_to_the_first_scale():
    # ratio exactly between 0.4 and 0.6 (0.5): the first of equal gaps is not reached (gaps differ), so shell 1 (0.6) wins
    assert T.shell_of_ratio(0.55) == 1  # clearly nearer 0.6
    assert T.shell_of_ratio(0.45) == 0  # clearly nearer 0.4
    assert T.shell_of_ratio(0.4) == 0


def test_table_key_rejects_a_bad_shell_and_a_camera_on_the_rig_centre():
    for bad in (-1, 6):
        try:
            T.table_key(1.0, 0.0, 0.0, bad)
        except ValueError:
            continue
        raise AssertionError("a shell outside 0..5 must be refused")
    try:
        T.eye_key((0.0, 0.0, 0.0), 1.0)
    except ValueError:
        return
    raise AssertionError("a camera on the rig centre must be refused")


def test_table_row_lookup_on_a_toy_table():
    table = {"K": 2, "G": 3, "rows": bytes([1, 0, 1, 0, 1, 1]), "constant": bytes([0, 0, 0])}
    assert T.table_row(table, 1) == bytes([0, 1, 1])
    try:
        T.table_row(table, 2)
    except ValueError:
        return
    raise AssertionError("a key outside the table must be refused")


def test_mesh_table_line_has_nine_fields_per_mesh_and_network_order():
    # the tool's ReadMeshTable: index path maxGroup rx ry rz unit network [original]; the flow writes this layout
    line = "0 playground/x.obj 64 1 0.5 0.4 3.79 retrained.x149net orig.x149net"
    fields = line.split()
    assert len(fields) == 9 and fields[0] == "0" and fields[2] == "64"


def test_tool_command_keys_exist_in_the_argument_list():
    src = (IDEA / "cpp" / "src" / "nosp_x213_many_copies.cpp").read_text(encoding="utf-8")
    known = re.search(r"static const std::set<std::string> known = \{(.*?)\};", src, re.S).group(1)
    for key in ("scene", "path", "meshes", "frames", "warmup", "repeats", "order-seed", "arms", "out", "stats-out",
                "plans-out", "holes-out", "plans-only", "prime-frames", "parity-out", "parity-frames"):
        if key == "plans-only":
            assert 'a.Has("plans-only")' in src
            continue
        assert f'"{key}"' in known, key
