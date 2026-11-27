"""Idea 197, step 1: the pure rules of scripts/cutoff_core.py on small hand-made values. Deterministic, no tool run,
no field file read. The rules are checked by these tests when the main session runs pytest."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import cutoff_core as C  # noqa: E402

EYE = (0.0, 0.0, 0.0)
TARGET = (0.0, 0.0, -1.0)
UP = (0.0, 1.0, 0.0)


def _three_spheres():
    """Three cells: A on the axis at depth 10, B far to the side, C on the axis at depth 30 (radius 1 each)."""
    cent = np.array([[0.0, 0.0, -10.0], [100.0, 0.0, -10.0], [0.0, 0.0, -30.0]])
    radii = np.array([1.0, 1.0, 1.0])
    return cent, radii


def test_fov_is_doubled_and_capped_at_120():
    assert C.fov_deg(45.0, 1.0) == 45.0
    assert C.fov_deg(45.0, 2.0) == 90.0
    assert C.fov_deg(80.0, 2.0) == 120.0


def test_tile_rects_cover_the_square_with_row_zero_at_the_top():
    r = C.tile_rects(2, 4)
    assert r["x0"][0, 0] == -1.0 and r["x1"][0, 0] == 0.0
    assert r["x0"][0, 1] == 0.0 and r["x1"][0, 1] == 1.0
    assert r["yhi"][0, 0] == 1.0 and r["ylo"][0, 0] == 0.0      # top tile row
    assert r["yhi"][1, 0] == 0.0 and r["ylo"][1, 0] == -1.0     # bottom tile row


def test_limit_is_the_straight_distance_plus_the_radius_for_an_axis_cell_touching_every_tile():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    only_a = C.tile_limits(proj, np.array([True, False, False]), 0.0, 2, 4)
    # Cell A: |centroid - eye| = 10, r = 1, margin 0: every tile gets 10 + 1 = 11 exactly (no cosine division).
    assert np.allclose(only_a, 11.0, atol=1e-5)


def test_a_kept_cell_whose_sphere_touches_no_tile_gives_limit_zero():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    only_b = C.tile_limits(proj, np.array([False, True, False]), 0.0, 2, 4)
    assert np.all(only_b == 0.0)


def test_a_far_cell_on_the_axis_raises_every_tile_it_touches():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    a_only = C.tile_limits(proj, np.array([True, False, False]), 0.0, 2, 4)
    a_and_c = C.tile_limits(proj, np.array([True, False, True]), 0.0, 2, 4)
    assert np.all(a_and_c >= a_only - 1e-6)
    assert np.allclose(a_and_c, 31.0, atol=1e-5), "cell C: 30 + 1 = 31 on every tile"


def test_margin_only_raises_the_limit_and_one_radius_adds_one_radius_of_distance():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    kept = np.array([True, False, True])
    m0 = C.tile_limits(proj, kept, 0.0, 2, 4)
    m1 = C.tile_limits(proj, kept, 1.0, 2, 4)
    m2 = C.tile_limits(proj, kept, 2.0, 2, 4)
    assert np.all(m1 >= m0 - 1e-6) and np.all(m2 >= m1 - 1e-6)
    assert np.allclose(m1, 32.0, atol=1e-5), "margin 1: 30 + 1 + 1 = 32"


def test_the_touch_mask_is_reused_for_every_margin_with_the_same_result():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    kept = np.array([True, True, True])
    touch = C.touch_mask(proj, kept, 2, 4)
    for m in (0.5, 1.0, 2.0):
        assert np.array_equal(C.tile_limits_from(touch, proj, m, 2), C.tile_limits(proj, kept, m, 2, 4))


def test_a_cell_wholly_behind_the_eye_touches_no_tile_and_a_cell_around_the_eye_touches_all():
    behind = np.array([[0.0, 0.0, 5.0]])     # z = -5, r = 1: the whole sphere is behind the eye plane
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, behind, np.array([1.0]))
    assert bool(proj["behind"][0])
    assert np.all(C.tile_limits(proj, np.array([True]), 0.0, 2, 4) == 0.0)
    around = np.array([[0.0, 0.0, -0.5]])    # the eye (origin) lies inside the sphere of radius 1
    proj2 = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, around, np.array([1.0]))
    assert bool(proj2["near"][0]) and not bool(proj2["behind"][0])
    lim = C.tile_limits(proj2, np.array([True]), 0.0, 2, 4)
    assert np.allclose(lim, 0.5 + 1.0, atol=1e-5), "distance 0.5 + radius 1"


def test_no_kept_cell_gives_zero_everywhere():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    assert np.all(C.tile_limits(proj, np.zeros(3, bool), 1.0, 2, 4) == 0.0)


def test_kept_mask_is_f_at_least_tau_and_outside_shells_keep_everything():
    f = np.array([[0.2, -1.0, 3.0], [-5.0, -5.0, -5.0]])
    assert C.kept_mask(f, 0.0).tolist() == [[True, False, True], [False, False, False]]
    keep = C.kept_mask(f, 0.0, np.array([False, True]))
    assert keep[1].tolist() == [True, True, True]


def test_hidden_triangle_share_is_the_share_of_triangles_of_hidden_cells():
    kept = np.array([[True, False, True, False]])
    tri = np.array([10.0, 30.0, 10.0, 50.0])
    assert abs(C.hidden_tri_share(kept, tri)[0] - 0.8) < 1e-12


def test_oracle_limit_is_the_farthest_hit_of_the_tile_plus_epsilon_and_empty_tiles_get_zero():
    d = -np.ones((4, 4))
    d[0, 0] = 3.0   # tile (0, 0) of a 2 x 2 tiling (2 x 2 pixels per tile) holds this hit
    d[0, 1] = 4.5   # the same tile: the farthest hit of the tile wins
    d[0, 2] = 5.0   # tile (0, 1)
    d[2, 2] = 7.0   # tile (1, 1)
    orc = C.oracle_limits(d, 2)
    assert abs(orc[0, 0] - (4.5 + C.ORACLE_EPS)) < 1e-6
    assert abs(orc[0, 1] - (5.0 + C.ORACLE_EPS)) < 1e-6
    assert abs(orc[1, 1] - (7.0 + C.ORACLE_EPS)) < 1e-6
    assert orc[1, 0] == 0.0, "a tile with no hit gets 0"


def test_a_wrongly_hidden_visible_cell_is_counted_and_never_fatal():
    hit = np.full((4, 4), 7, dtype=np.int32)
    depth = np.full((4, 4), 5.0)
    zero = np.zeros((2, 2), np.float32)
    assert C.visible_cells(hit, depth, zero) == (1, 1), "one visible cell, all its rays cut: lost"
    big = np.full((2, 2), 10.0, np.float32)
    assert C.visible_cells(hit, depth, big) == (1, 0), "a limit beyond the hit keeps the cell"
    part = hit.copy()
    part[0, 0] = 9
    lim = np.array([[0.0, 10.0], [10.0, 10.0]], np.float32)  # tile (0, 0) cut: pixel (0, 0) is cell 9 only
    assert C.visible_cells(part, depth, lim) == (2, 1)


def test_weighted_tests_and_saving_on_hand_values():
    base = {"box": np.array([10.0]), "tri": np.array([5.0])}
    arm = {"box": np.array([5.0]), "tri": np.array([2.0])}
    assert abs(C.weighted(np.array([10.0]), np.array([5.0]))[0] - 16.0) < 1e-12
    assert abs(C.saving_percent(base, arm)[0] - 100.0 * (1.0 - 7.4 / 16.0)) < 1e-9
    empty = {"box": np.array([0.0]), "tri": np.array([0.0])}
    assert np.isnan(C.saving_percent(empty, arm)[0])


def test_oracle_step_is_no_go_with_its_text_when_it_saves_too_little_and_passes_at_four_meshes():
    meshes = ["a", "b", "c", "d", "e"]
    ten = {m: 10.0 for m in meshes}
    zero = {m: 0.0 for m in meshes}
    ok, text = C.oracle_reason({"held": zero, "wide": zero})
    assert not ok and text.startswith("NO GO:")
    four = {"a": 10.0, "b": 10.0, "c": 10.0, "d": 10.0, "e": 0.0}
    assert C.oracle_reason({"held": four})[0] is True
    assert C.oracle_reason({"held": ten})[0] is True


def test_the_view_set_for_the_gate_is_the_one_with_the_most_passing_meshes():
    ten = {m: 10.0 for m in "abcde"}
    short = {"a": 10.0, "b": 1.0, "c": 1.0, "d": 1.0, "e": 1.0}
    assert C.count_passing(short) == 1
    assert C.best_view_set({"held": short, "wide": ten}) == "wide"
    assert C.best_view_set({"held": ten, "wide": short}) == "held"


def test_a_mesh_cutoff_saving_is_the_lowest_of_its_seeds_and_nan_when_one_is_missing():
    assert C.mesh_cutoff_saving([6.0, 5.5, 9.0]) == 5.5
    assert np.isnan(C.mesh_cutoff_saving([6.0, float("nan")]))


def test_expand_limits_repeats_each_tile_over_its_pixels():
    lim = np.array([[1.0, 2.0], [3.0, 4.0]], np.float32)
    grid = C.expand_limits(lim, 4)
    assert grid[0, 0] == 1.0 and grid[1, 1] == 1.0 and grid[0, 3] == 2.0 and grid[3, 0] == 3.0


def test_the_control_mask_is_all_ones_and_its_limit_is_at_least_the_cutoffs_on_every_tile():
    cent, radii = _three_spheres()
    proj = C.project_cells(EYE, TARGET, UP, 45.0, 1.0, cent, radii)
    ctrl_kept = C.control_kept(1, 3)[0]
    assert ctrl_kept.tolist() == [True, True, True]
    cut = C.tile_limits(proj, np.array([True, False, False]), 1.0, 2, 4)
    ctl = C.tile_limits(proj, ctrl_kept, 1.0, 2, 4)
    assert np.all(ctl >= cut - 1e-6)
    assert np.allclose(cut, 12.0, atol=1e-5) and np.allclose(ctl, 32.0, atol=1e-5), "cell C (30 + 2) beats cell A (10 + 2)"


def test_the_read_out_line_counts_the_meshes_and_names_the_right_conclusion():
    five = ["a", "b", "c", "d", "e"]
    held4 = {m: 6.0 for m in five[:4]}
    held4["e"] = 0.0
    wide0 = {m: 0.0 for m in five}
    line = C.control_readout({"held": held4, "wide": wide0})
    assert "adds at least 5 points over the control on 4 of 5 meshes (held) and 0 of 5 (wide)" in line
    assert line.endswith("the learned surface adds a clear saving over the control on held.")
    held3 = {m: 6.0 for m in five[:3]}
    held3["d"] = 1.0
    held3["e"] = 0.0
    line3 = C.control_readout({"held": held3, "wide": wide0})
    assert "on 3 of 5 meshes (held) and 0 of 5 (wide)" in line3
    assert line3.endswith("the learned surface adds nothing clear over a plain tile mask for ray traversal.")
    both = C.control_readout({"held": {m: 9.0 for m in five}, "wide": {m: 9.0 for m in five}})
    assert line_ends_with_both(both)


def line_ends_with_both(line: str) -> bool:
    return line.endswith("the learned surface adds a clear saving over the control on held and wide.")


def test_pooled_split_arithmetic_on_hand_values():
    base = {"hit_box": np.array([10.0]), "hit_tri": np.array([0.0]),
            "miss_box": np.array([0.0]), "miss_tri": np.array([10.0])}
    arm = {"hit_box": np.array([5.0]), "hit_tri": np.array([0.0]),
           "miss_box": np.array([0.0]), "miss_tri": np.array([5.0])}
    s = C.pooled_split([base], [arm])
    # weighted: hit base 10, hit arm 5 (saved 5); miss base 12, miss arm 6 (saved 6); total saved 11
    assert abs(s["saved_hit"] - 5.0) < 1e-9 and abs(s["saved_miss"] - 6.0) < 1e-9
    assert abs(s["miss_share_pct"] - 100.0 * 6.0 / 11.0) < 1e-9
    assert abs(s["hit_saving_pct"] - 50.0) < 1e-9
    nothing = C.pooled_split([base], [base])
    assert nothing["saved_total"] == 0.0 and np.isnan(nothing["miss_share_pct"])


def test_the_split_sentence_states_the_rounded_shares_from_the_pooled_split():
    base = {"hit_box": np.array([10.0]), "hit_tri": np.array([0.0]),
            "miss_box": np.array([0.0]), "miss_tri": np.array([10.0])}
    arm = {"hit_box": np.array([5.0]), "hit_tri": np.array([0.0]),
           "miss_box": np.array([0.0]), "miss_tri": np.array([5.0])}
    s = C.pooled_split([base], [arm])
    text = C.split_sentence("held", "1337", 5, s, s)
    assert "54.5 % of the cutoff's saved weighted tests come from rays that miss the mesh" in text
    assert "rays that hit save 50.0 %" in text and "for the oracle, 54.5 %" in text
