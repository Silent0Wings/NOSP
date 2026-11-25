"""Idea 180: the zone predictor (host side, pure Python floats, no numpy, no GPU).

It predicts a ZONE, not a pose. From the last three camera eyes (object frame: relative to the rig) it takes the
direction on the sphere, the angular velocity (a rotation vector, radians per frame), its change per frame (angular
acceleration) and the log2-distance velocity. It then marches that arc ahead, frame by frame, until the camera leaves
the zone of the anchor that serves the current frame. The tool's predictor (cpp/src/x180_predict.hpp) does the same
operations in double precision; tests compare the two through the tool's dump.

    motion_of(e0, e1, e2, rig, share)        the motion of the last three eyes and the confidence test
    frames_to_edge(motion, anchor, ...)      frames until the marched arc leaves the anchor's zone (None: not within L)
    anchor_ahead(exit_state, motion, ...)    the prefetch anchor, placed AHEAD of the edge on the arc
    extrapolate_pose, within_tolerance       idea 126's predictor and its test, copied (diagnosis arm `pred126` only)
    prefetch_point_158                       idea 158's rule, copied (arm `pf158`)

Every function is plain arithmetic: a few dozen operations per frame.
"""
from __future__ import annotations

import math
from typing import NamedTuple, Optional, Sequence, Tuple

Vec = Tuple[float, float, float]

MIN_SPEED_RAD = 1.0e-7   # below this turn per frame (radians) the camera does not turn
MIN_SPEED_LOG = 1.0e-5   # below this log2-distance step per frame the camera's distance does not change
RADIAL_SLACK = 2.0e-3    # log2-distance velocities that differ by less than this per frame always agree
EDGE_BISECTIONS = 24     # halvings that locate the zone-edge crossing inside one step
TINY = 1.0e-15


def sub(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(a: Sequence[float], s: float) -> Vec:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Sequence[float]) -> float:
    return math.sqrt(dot(a, a))


def dir_logdist(eye: Sequence[float], rig: Sequence[float]) -> Tuple[Vec, float]:
    """(unit direction from the rig, log2 of the distance)."""
    r = sub(eye, rig)
    n = max(norm(r), 1.0e-12)
    return scale(r, 1.0 / n), math.log2(n)


def rotation_vector(d0: Sequence[float], d1: Sequence[float]) -> Vec:
    """The rotation vector (axis x angle, radians) of the great-circle turn that takes unit d0 to unit d1."""
    c = cross(d0, d1)
    s = norm(c)
    if s < TINY:
        return (0.0, 0.0, 0.0)
    return scale(c, math.atan2(s, dot(d0, d1)) / s)


def rotate(d: Sequence[float], w: Sequence[float]) -> Vec:
    """Unit d turned by the rotation vector w (Rodrigues), renormalised."""
    ang = norm(w)
    if ang < TINY:
        return (d[0], d[1], d[2])
    k = scale(w, 1.0 / ang)
    c, s = math.cos(ang), math.sin(ang)
    kxd = cross(k, d)
    kd = dot(k, d) * (1.0 - c)
    out = (d[0] * c + kxd[0] * s + k[0] * kd, d[1] * c + kxd[1] * s + k[1] * kd, d[2] * c + kxd[2] * s + k[2] * kd)
    n = norm(out)
    return scale(out, 1.0 / n)


class Motion(NamedTuple):
    d: Vec            # the current unit direction from the rig
    l: float          # the current log2 distance
    w: Vec            # angular velocity of the last step (rotation vector, radians per frame)
    a: Vec            # its change over the last step (radians per frame per frame)
    vl: float         # log2-distance velocity of the last step
    confident: bool   # the camera moves, and its last two steps agree within the share


def motion_of(e0: Sequence[float], e1: Sequence[float], e2: Sequence[float], rig: Sequence[float], share: float) -> Motion:
    """The motion of the last three eyes (e0 oldest, e2 newest). Confident when the camera moves (it turns, or its
    distance changes) and the last two steps agree: the angular velocities differ by at most `share` of the newest
    one, and the log-distance velocities by at most `share` of the newest one plus RADIAL_SLACK. A jump or a reversal
    fails this."""
    d0, l0 = dir_logdist(e0, rig)
    d1, l1 = dir_logdist(e1, rig)
    d2, l2 = dir_logdist(e2, rig)
    w1 = rotation_vector(d0, d1)
    w2 = rotation_vector(d1, d2)
    a = sub(w2, w1)
    n2 = norm(w2)
    vl, vl1 = l2 - l1, l1 - l0
    moving = n2 >= MIN_SPEED_RAD or abs(vl) >= MIN_SPEED_LOG
    confident = (moving and norm(a) <= share * n2 + MIN_SPEED_RAD
                 and abs(vl - vl1) <= share * abs(vl) + RADIAL_SLACK)
    return Motion(d2, l2, w2, a, vl, confident)


def inside_zone(d: Sequence[float], l: float, anchor_d: Sequence[float], anchor_l: float, zone_deg: float,
                shells_per_octave: float) -> bool:
    """The validity ball on (unit direction, log2 distance): within zone_deg / 2 of the anchor's direction and within
    half a distance shell. Double precision; the cache's own test (the winners' InsideBall) decides the real frame."""
    c = min(1.0, max(-1.0, dot(d, anchor_d)))
    return math.degrees(math.acos(c)) <= 0.5 * zone_deg and abs(l - anchor_l) <= 0.5 / shells_per_octave


class ExitState(NamedTuple):
    frames: int   # frames ahead of the current one at which the marched arc is first outside the zone (1 = the next)
    d: Vec        # the direction where the marched arc crosses the zone edge (the last point still inside)
    l: float      # the log2 distance at that crossing
    w: Vec        # the marched angular velocity of the step that crosses
    pd: Vec       # the marched direction at that first outside frame (where the camera is expected to be)
    pl: float     # its log2 distance


def frames_to_edge(m: Motion, anchor_d: Sequence[float], anchor_l: float, zone_deg: float, shells_per_octave: float,
                   lead: int, use_accel: bool = True) -> Optional[ExitState]:
    """March the arc ahead at most `lead` frames. Returns the first frame at which it is outside the anchor's zone and
    the point where it crosses the edge (bisection inside that step, EDGE_BISECTIONS halvings), or None when the
    camera stays inside for `lead` frames."""
    d, l, w = m.d, m.l, m.w
    for j in range(1, int(lead) + 1):
        if use_accel:
            w = add(w, m.a)
        nd = rotate(d, w)
        nl = l + m.vl
        if not inside_zone(nd, nl, anchor_d, anchor_l, zone_deg, shells_per_octave):
            lo, hi = 0.0, 1.0
            for _ in range(EDGE_BISECTIONS):
                mid = 0.5 * (lo + hi)
                if inside_zone(rotate(d, scale(w, mid)), l + m.vl * mid, anchor_d, anchor_l, zone_deg, shells_per_octave):
                    lo = mid
                else:
                    hi = mid
            return ExitState(j, rotate(d, scale(w, lo)), l + m.vl * lo, w, nd, nl)
        d, l = nd, nl
    return None


def anchor_ahead(ex: ExitState, m: Motion, rig: Sequence[float], zone_deg: float, shells_per_octave: float,
                 margin: float) -> Optional[Vec]:
    """The prefetch anchor (an eye position): the point the camera reaches t frames after it crosses the edge, where t
    is the longest time for which the crossing point is still inside the new zone, a share `margin` of half a zone (and
    of half a shell) from its border. So the new zone overlaps the old one a little and the camera crosses nearly its
    whole width. None when the camera does not move."""
    theta = (1.0 - margin) * 0.5 * math.radians(zone_deg)
    lim = (1.0 - margin) * 0.5 / shells_per_octave
    wn = norm(ex.w)
    avl = abs(m.vl)
    t = math.inf
    if wn >= MIN_SPEED_RAD:
        t = theta / wn
    if avl >= MIN_SPEED_LOG:
        t = min(t, lim / avl)
    if t == math.inf:
        return None
    d_c = rotate(ex.d, scale(ex.w, t))
    r = 2.0 ** (ex.l + m.vl * t)
    return (rig[0] + d_c[0] * r, rig[1] + d_c[1] * r, rig[2] + d_c[2] * r)


def anchor_centred(d0: Sequence[float], l0: float, w: Sequence[float], vl: float, rig: Sequence[float], zone_deg: float,
                   shells_per_octave: float, margin: float) -> Optional[Vec]:
    """Mode arc2's anchor (an eye position). (d0, l0) is the first frame the new zone must serve; the camera then moves
    by w (rotation vector) and vl (log2 distance) per frame. The zone, less its margin, holds floor(T) whole steps;
    the anchor sits half of them ahead, so the served frames are centred in the zone, with room on both sides. When a
    step is wider than the zone the anchor is that first frame itself. None when the camera does not move."""
    theta2 = (1.0 - margin) * math.radians(zone_deg)
    lim2 = (1.0 - margin) / shells_per_octave
    wn = norm(w)
    avl = abs(vl)
    T = math.inf
    if wn >= MIN_SPEED_RAD:
        T = theta2 / wn
    if avl >= MIN_SPEED_LOG:
        T = min(T, lim2 / avl)
    if T == math.inf:
        return None
    t = 0.5 * math.floor(T)
    d_c = rotate(d0, scale(w, t))
    r = 2.0 ** (l0 + vl * t)
    return (rig[0] + d_c[0] * r, rig[1] + d_c[1] * r, rig[2] + d_c[2] * r)


# ---- idea 158's rule, copied (onion_lowlat_core.prefetch_point) -------------------------------------------------

def prefetch_point_158(previous: Sequence[float], current: Sequence[float], ahead: int) -> Vec:
    """The pose the camera will reach `ahead` frames on at its last step (causal: uses only the two poses)."""
    return (current[0] + float(ahead) * (current[0] - previous[0]),
            current[1] + float(ahead) * (current[1] - previous[1]),
            current[2] + float(ahead) * (current[2] - previous[2]))


# ---- idea 126's predictor and test, copied (free_view_core.extrapolate_pose / within_tolerance) ------------------

def extrapolate_pose(positions: Sequence[Sequence[float]], directions: Sequence[Sequence[float]],
                     horizon: float) -> Tuple[Vec, Vec]:
    """The pose `horizon` frames ahead from the last three poses (row 0 oldest, row 2 newest): position + horizon x the
    mean per-frame velocity of the last two steps; direction = the newest direction + horizon x the mean change of the
    last two steps, renormalised (the newest direction when that is zero)."""
    p, d = positions, directions
    h = float(horizon)
    pred_pos = add(p[2], scale(sub(p[2], p[0]), h / 2.0))
    cand = add(d[2], scale(sub(d[2], d[0]), h / 2.0))
    n = norm(cand)
    if n > 1e-12:
        pred_dir = scale(cand, 1.0 / n)
    else:
        pred_dir = scale(d[2], 1.0 / norm(d[2]))
    return pred_pos, pred_dir


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = norm(a), norm(b)
    if not (na > 0.0 and nb > 0.0):
        raise ValueError("an angle needs two non-zero vectors")
    return math.degrees(math.acos(min(1.0, max(-1.0, dot(a, b) / (na * nb)))))


def within_tolerance(pred_pos: Sequence[float], pred_dir: Sequence[float], true_pos: Sequence[float],
                     true_dir: Sequence[float], unit_radius: float, tol_pos: float, tol_deg: float) -> bool:
    """True when the predicted pose is within tol_pos unit radii of the true position and within tol_deg degrees of
    the true view direction (both inclusive)."""
    if not float(unit_radius) > 0.0:
        raise ValueError("unit_radius must be positive")
    dp = norm(sub(pred_pos, true_pos))
    return dp / float(unit_radius) <= float(tol_pos) and angle_deg(pred_dir, true_dir) <= float(tol_deg)
