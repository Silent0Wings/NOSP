"""Idea 180: the zone predictor on known arcs."""
import math
import os

import numpy as np
import pytest

import predict_rule as P

RIG = (0.5, -0.25, 1.0)


def turn_path(speed_deg, frames, radius=6.0, tilt=0.0, growth=0.0):
    """A constant turn about the y axis through the rig; `tilt` lifts the eye off the equator (a small circle);
    `growth` is the log2-distance step per frame."""
    out = []
    for k in range(frames):
        a = math.radians(speed_deg * k)
        r = radius * 2.0 ** (growth * k)
        c = math.cos(tilt)
        out.append((RIG[0] + r * c * math.cos(a), RIG[1] + r * math.sin(tilt), RIG[2] + r * c * math.sin(a)))
    return out


def angle_between(e1, e2):
    d1, _ = P.dir_logdist(e1, RIG)
    d2, _ = P.dir_logdist(e2, RIG)
    return math.degrees(math.acos(min(1.0, P.dot(d1, d2))))


def test_rotation_vector_and_rotate_are_inverse():
    rng = np.random.default_rng(3)
    for _ in range(50):
        a = rng.normal(size=3)
        b = a + 0.2 * rng.normal(size=3)
        a, b = tuple(a / np.linalg.norm(a)), tuple(b / np.linalg.norm(b))
        back = P.rotate(a, P.rotation_vector(a, b))
        assert max(abs(x - y) for x, y in zip(back, b)) < 1e-12


@pytest.mark.parametrize("speed", [0.125, 0.5, 1.5])
def test_constant_turn_is_confident_and_speed_is_right(speed):
    p = turn_path(speed, 3)
    m = P.motion_of(p[0], p[1], p[2], RIG, 0.25)
    assert m.confident
    assert math.degrees(P.norm(m.w)) == pytest.approx(speed, rel=1e-9)
    assert P.norm(m.a) < 1e-12 and abs(m.vl) < 1e-12


def test_still_camera_reversal_and_jump_are_not_confident():
    p = turn_path(0.5, 4)
    assert not P.motion_of(p[0], p[0], p[0], RIG, 0.25).confident          # still
    assert not P.motion_of(p[0], p[1], p[0], RIG, 0.25).confident          # reversal
    far = turn_path(40.0, 2)[1]
    assert not P.motion_of(p[0], p[1], far, RIG, 0.25).confident           # jump
    assert not P.motion_of(p[0], far, turn_path(40.5, 2)[1], RIG, 0.25).confident  # the frame after a jump


def test_radial_move_is_confident_and_a_radial_jump_is_not():
    p = turn_path(1e-12, 3, growth=0.02)
    assert P.motion_of(p[0], p[1], p[2], RIG, 0.25).confident
    q = (RIG[0] + 12.0, RIG[1], RIG[2])
    assert not P.motion_of(p[0], p[1], q, RIG, 0.25).confident


@pytest.mark.parametrize("speed,zone", [(0.13, 2.0), (0.45, 2.0), (0.3, 4.0)])
def test_frames_to_edge_matches_the_true_exit_frame(speed, zone):
    path = turn_path(speed, 64)
    anchor = path[0]
    ad, al = P.dir_logdist(anchor, RIG)
    true_exit = next(k for k in range(64) if angle_between(path[k], anchor) > 0.5 * zone + 1e-9)
    for k in range(2, true_exit):
        m = P.motion_of(path[k - 2], path[k - 1], path[k], RIG, 0.25)
        ex = P.frames_to_edge(m, ad, al, zone, 2.0, 64)
        assert ex is not None
        assert k + ex.frames == true_exit
    m = P.motion_of(path[0], path[1], path[2], RIG, 0.25)
    if true_exit > 3:
        assert P.frames_to_edge(m, ad, al, zone, 2.0, true_exit - 3) is None  # the edge is one frame further


def test_edge_crossing_is_on_the_edge_and_the_anchor_covers_it_with_the_margin():
    zone, margin = 2.0, 0.1
    path = turn_path(0.3, 16)
    ad, al = P.dir_logdist(path[0], RIG)
    m = P.motion_of(path[1], path[2], path[3], RIG, 0.25)
    ex = P.frames_to_edge(m, ad, al, zone, 2.0, 8)
    assert ex is not None and ex.frames == 1
    assert math.degrees(math.acos(P.dot(ex.d, ad))) == pytest.approx(1.0, abs=1e-5)
    anchor = P.anchor_ahead(ex, m, RIG, zone, 2.0, margin)
    cd, cl = P.dir_logdist(anchor, RIG)
    assert math.degrees(math.acos(P.dot(ex.d, cd))) == pytest.approx(0.9, abs=1e-6)   # (1 - margin) of half a zone
    assert angle_between(anchor, path[0]) == pytest.approx(1.9, abs=1e-5)             # ahead of the edge, on the arc
    assert abs(cl - al) < 1e-9
    # the camera stays inside the new zone for the next 1.9 degrees of travel
    inside = [k for k in range(4, 16) if P.inside_zone(*P.dir_logdist(path[k], RIG), cd, cl, zone, 2.0)]
    assert inside == list(range(4, 10))  # 1.2 .. 2.7 degrees; 3.0 is outside (edge 2.9)


def test_small_circle_turn_is_followed_by_the_acceleration_term():
    # 50 degrees off the equator the eye moves on a small circle: the great-circle step drifts, the march does not
    path = turn_path(0.6, 40, tilt=math.radians(50.0))
    m = P.motion_of(path[0], path[1], path[2], RIG, 0.25)
    assert m.confident
    d, w = m.d, m.w
    for _ in range(8):
        w = P.add(w, m.a)
        d = P.rotate(d, w)
    true_d, _ = P.dir_logdist(path[10], RIG)
    err_with = math.degrees(math.acos(min(1.0, P.dot(d, true_d))))
    d2 = m.d
    for _ in range(8):
        d2 = P.rotate(d2, m.w)
    err_without = math.degrees(math.acos(min(1.0, P.dot(d2, true_d))))
    assert err_with < 0.01 and err_with < 0.2 * err_without


def test_radial_exit_places_the_anchor_inside_the_next_shell():
    path = turn_path(1e-12, 40, growth=0.02)   # the distance doubles every 50 frames; half a shell = 0.25 octave
    ad, al = P.dir_logdist(path[0], RIG)
    m = P.motion_of(path[10], path[11], path[12], RIG, 0.25)
    ex = P.frames_to_edge(m, ad, al, 2.0, 2.0, 2)
    assert ex is not None and ex.frames == 1   # frame 13 is at 0.26 octave
    anchor = P.anchor_ahead(ex, m, RIG, 2.0, 2.0, 0.1)
    _, cl = P.dir_logdist(anchor, RIG)
    assert cl - al == pytest.approx(0.25 + 0.9 * 0.25, abs=1e-5)


def test_anchor_ahead_is_none_for_a_camera_that_does_not_move():
    e = turn_path(0.5, 1)[0]
    m = P.motion_of(e, e, e, RIG, 0.25)
    ex = P.ExitState(1, m.d, m.l, m.w, m.d, m.l)
    assert P.anchor_ahead(ex, m, RIG, 2.0, 2.0, 0.1) is None


def test_pred126_copy_matches_idea_126s_function():
    """The copied predictor against idea 126's own text (its two functions, executed from its file, read only)."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "126_free_view_predictive_masks", "scripts",
                       "free_view_core.py")
    with open(src, encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("def angle_deg("):text.index("# -- readers and writers")]
    ns = {"np": np, "math": math, "Any": object, "Tuple": tuple, "Sequence": tuple}
    exec(body, ns)  # noqa: S102 - the repo's own source
    rng = np.random.default_rng(5)
    for _ in range(30):
        pos = rng.normal(size=(3, 3))
        dirs = rng.normal(size=(3, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        rp, rd = ns["extrapolate_pose"](pos, dirs, 4)
        mp, md = P.extrapolate_pose([tuple(r) for r in pos], [tuple(r) for r in dirs], 4)
        assert np.allclose(rp, mp, atol=1e-12) and np.allclose(rd, md, atol=1e-12)
        tp, td = pos[2] + 0.5 * rng.normal(size=3), dirs[2]
        for tol in (0.05, 1.0, 3.0):
            assert ns["within_tolerance"](rp, rd, tp, td, 1.0, tol, 30.0) == \
                P.within_tolerance(mp, md, tuple(tp), tuple(td), 1.0, tol, 30.0)


def test_pf158_point_matches_idea_158s_rule():
    prev, cur = (1.0, 2.0, 3.0), (1.5, 2.0, 2.0)
    assert P.prefetch_point_158(prev, cur, 3) == (3.0, 2.0, -1.0)


# ---- the improved rule's anchor (2026-11-25) ----------------------------------------------------------------------

def test_centred_anchor_puts_the_served_frames_in_the_middle_of_the_zone():
    import math
    rig = (0.0, 0.0, 0.0)
    d0, l0 = (1.0, 0.0, 0.0), 2.0
    for speed, steps in ((0.5, 3), (0.125, 14), (0.93, 1), (2.0, 0)):       # floor(0.9 x 2 / speed) whole steps fit
        w = (0.0, math.radians(speed), 0.0)
        a = P.anchor_centred(d0, l0, w, 0.0, rig, 2.0, 2.0, 0.1)
        ad, al = P.dir_logdist(a, rig)
        ahead = math.degrees(math.acos(min(1.0, P.dot(ad, d0))))
        assert ahead == pytest.approx(0.5 * steps * speed, abs=1e-9) and al == pytest.approx(l0)
        # every served frame is inside the zone, with the same room before the first and after the last
        for k in range(steps + 1):
            assert P.inside_zone(P.rotate(d0, P.scale(w, k)), l0, ad, al, 2.0, 2.0)
        assert not P.inside_zone(P.rotate(d0, P.scale(w, steps + 1)), l0, ad, al, 2.0, 2.0) or speed < 0.2
    assert P.anchor_centred(d0, l0, (0.0, 0.0, 0.0), 0.0, rig, 2.0, 2.0, 0.1) is None            # a still camera
    # a camera that only moves in or out is centred on the distance shells
    a = P.anchor_centred(d0, l0, (0.0, 0.0, 0.0), 0.05, rig, 2.0, 2.0, 0.1)
    assert P.dir_logdist(a, rig)[1] == pytest.approx(l0 + 0.5 * 9 * 0.05)                        # floor(0.9 x 0.5 / 0.05) = 9 steps
