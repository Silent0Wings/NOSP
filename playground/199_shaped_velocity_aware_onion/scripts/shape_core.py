"""Idea 199: pure helpers for the shaped validity region of a cached visibility answer (numpy only, no GPU, no I/O
except the pose CSV).

Frame of an anchor: x runs along the right vector R, y along the up vector U, z along the toward vector T, which
points from the eye to the object centre. Offsets are given as fractions of the anchor distance d (eye to centre).
Reaches are fractions of d too, one per direction in DIRS order: toward, away, left, right, up, down.

The plane test (one anchor, offset f in fractions): inside when |x| / (rx * scale) + |y| / (ry * scale) + |z| / (rz *
scale) <= 1, with the reach of the sign of each component. The sphere test is idea 165's inside_ball (copied, not
edited): a zone of zone_deg degrees and a half shell in log2 distance.
"""
from __future__ import annotations

import csv
import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

DIRS = ("toward", "away", "left", "right", "up", "down")
DIR_INDEX = {d: i for i, d in enumerate(DIRS)}
RADIAL = ("toward", "away")
DIR_VEC = {"toward": (0.0, 0.0, 1.0), "away": (0.0, 0.0, -1.0), "left": (-1.0, 0.0, 0.0),
           "right": (1.0, 0.0, 0.0), "up": (0.0, 1.0, 0.0), "down": (0.0, -1.0, 0.0)}
POSE_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy"
EPS = 1e-12


def unit(v: Sequence[float]) -> np.ndarray:
    a = np.asarray(v, float)
    n = float(np.linalg.norm(a))
    if n < 1e-15:
        raise ValueError("zero vector has no direction")
    return a / n


def distance(eye: Sequence[float], rig: Sequence[float]) -> float:
    return float(np.linalg.norm(np.asarray(eye, float) - np.asarray(rig, float)))


def frame_matrix(eye: Sequence[float], rig: Sequence[float], up_hint: Sequence[float]) -> np.ndarray:
    """3 x 3 matrix with rows R (right), U (up), T (toward). T = unit(rig - eye); U is the up hint made orthogonal to
    T (the first hint that is not parallel to T is used); R = T x U (camera convention: right = forward x up)."""
    T = unit(np.asarray(rig, float) - np.asarray(eye, float))
    U = None
    for hint in (up_hint, (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)):
        u0 = np.asarray(hint, float)
        cand = u0 - float(np.dot(u0, T)) * T
        if float(np.linalg.norm(cand)) > 1e-6:
            U = unit(cand)
            break
    R = unit(np.cross(T, U))
    return np.stack([R, U, T])


def to_frame(eye: Sequence[float], rig: Sequence[float], up_hint: Sequence[float], point: Sequence[float]) -> np.ndarray:
    """Offset (x, y, z) of a world point from the eye, in fractions of the anchor distance."""
    d = distance(eye, rig)
    M = frame_matrix(eye, rig, up_hint)
    return (M @ (np.asarray(point, float) - np.asarray(eye, float))) / d


def world_offset(eye: Sequence[float], rig: Sequence[float], up_hint: Sequence[float],
                 frac: Sequence[float]) -> np.ndarray:
    """World position of the eye moved by frac (x, y, z), fractions of the anchor distance."""
    d = distance(eye, rig)
    M = frame_matrix(eye, rig, up_hint)
    return np.asarray(eye, float) + d * (np.asarray(frac, float) @ M)


def probe_eyes(eye: Sequence[float], rig: Sequence[float], up_hint: Sequence[float], side_steps: Sequence[float],
               radial_steps: Sequence[float], quadrants: Sequence[Tuple[str, str]]) -> Dict[str, Dict]:
    """Probe eyes of one anchor. 'axis' maps each direction to one eye per step (radial directions use radial_steps,
    the others side_steps); 'diag' maps each sideways quadrant ('right-up' and so on) to one eye per side step, at
    (q, q) on the two axes of the quadrant.

    Radial probes move the eye linearly along the view axis. Sideways and diagonal probes ORBIT the eye round the object
    centre at constant distance (since 2026-11-27: the first count shifted the eye sideways, which also moved it away by
    sqrt(1 + q^2)): a sideways step q is the angle atan(q); a diagonal step q is the angle atan(q * sqrt(2)) toward the
    diagonal. The reach is still recorded as the step value q (a tangent of the orbit angle)."""
    out: Dict[str, Dict] = {"axis": {}, "diag": {}}
    for name in DIRS:
        if name in RADIAL:
            out["axis"][name] = [world_offset(eye, rig, up_hint, np.asarray(DIR_VEC[name]) * q) for q in radial_steps]
        else:
            d2 = _dir2(name)
            out["axis"][name] = [orbit_eye(eye, rig, up_hint, d2, q) for q in side_steps]
    for a, b in quadrants:
        d2 = (_dir2(a) + _dir2(b)) / math.sqrt(2.0)
        out["diag"][f"{a}-{b}"] = [orbit_eye(eye, rig, up_hint, d2, q * math.sqrt(2.0)) for q in side_steps]
    return out


def _dir2(name: str) -> np.ndarray:
    """Unit pair (right, up) of a sideways direction name in the anchor frame."""
    return np.asarray(DIR_VEC[name][:2], float)


def orbit_eye(eye: Sequence[float], rig: Sequence[float], up_hint: Sequence[float], dir2: Sequence[float],
              tan_angle: float) -> np.ndarray:
    """The eye moved round the object centre at the SAME distance: the angle atan(tan_angle) from the anchor's eye, toward
    dir2 (a unit pair in the anchor frame's right and up axes). The frame comes from the anchor (the up-vector guard of
    frame_matrix stays in use near the poles)."""
    d = distance(eye, rig)
    M = frame_matrix(eye, rig, up_hint)
    th = math.atan(float(tan_angle))
    c = np.array([float(dir2[0]) * math.sin(th), float(dir2[1]) * math.sin(th), -math.cos(th)])
    return np.asarray(rig, float) + d * (M.T @ c)


def toward_ceiling(dist_units: float, steps: Sequence[float], bound_units: float = 1.0) -> float:
    """Geometric ceiling of the toward reach for an anchor at dist_units from the object centre (units of the unit
    radius): the largest toward step q that keeps the eye in front of the object (q < 1) and outside the bounding sphere
    (distance (1 - q) * d at least the bound). 0 when no step is allowed."""
    best = 0.0
    for q in steps:
        q = float(q)
        if q < 1.0 and (1.0 - q) * float(dist_units) >= float(bound_units) - EPS:
            best = q
    return best


def ratio_pair(num: float, den: float) -> float:
    """num over den for one anchor: +infinity when den is 0 and num above 0, NaN when both are 0 (as lopsided_ratio)."""
    if den > 0.0:
        return float(num) / float(den)
    return float("inf") if num > 0.0 else float("nan")


def inside_bounding(eye: Sequence[float], rig: Sequence[float], radius: float) -> bool:
    """True when the camera would stand inside the bounding sphere of the mesh (centred on the rig): not rendered."""
    return distance(eye, rig) < float(radius)


def inverse_reaches(reach6: Sequence[float]) -> np.ndarray:
    """The six reciprocal reaches (the form the test uses: 3 multiplies, 2 adds, one compare)."""
    return 1.0 / np.maximum(np.asarray(reach6, float), EPS)


def plane_values(frac: np.ndarray, inv: np.ndarray, scale) -> np.ndarray:
    """Plane test value per row: tan_x / rx + tan_y / ry + |radial| / rz with the sign's reach, divided by the leave scale.
    frac (A, 3), inv (A, 6) in DIRS order, scale scalar or (A,). Inside when the value is at most 1."""
    f = np.atleast_2d(np.asarray(frac, float))
    iv = np.atleast_2d(np.asarray(inv, float))
    s = np.broadcast_to(np.asarray(scale, float), (f.shape[0],))
    ix = np.where(f[:, 0] >= 0, iv[:, DIR_INDEX["right"]], iv[:, DIR_INDEX["left"]])
    iy = np.where(f[:, 1] >= 0, iv[:, DIR_INDEX["up"]], iv[:, DIR_INDEX["down"]])
    # radial coordinate: how much nearer the centre the point is than the stored eye, as a fraction of the anchor
    # distance (positive toward, negative away). An orbit at constant distance has radial 0; a pure toward or away
    # step has radial z. (Main session, 2026-11-27: the linear z of an orbit point is curvature, not a radial move.)
    radial = 1.0 - np.sqrt(f[:, 0] ** 2 + f[:, 1] ** 2 + (1.0 - f[:, 2]) ** 2)
    iz = np.where(radial >= 0, iv[:, DIR_INDEX["toward"]], iv[:, DIR_INDEX["away"]])
    # sideways probes orbit at constant distance (orbit_eye), so the sideways reach q is a tangent of the orbit angle:
    # the lateral offset of an eye seen from the object centre is (x, y) / (1 - z) for an offset (x, y, z) from the
    # stored eye in its frame (the centre sits at z = +1 from the eye). Beyond the centre (1 - z <= 0) a lateral offset
    # is infinitely far; no lateral offset gives 0.
    den = 1.0 - f[:, 2]
    ok = den > 1e-12
    safe = np.where(ok, den, 1.0)
    ax, ay = np.abs(f[:, 0]), np.abs(f[:, 1])
    tx = np.where(ok, ax / safe, np.where(ax > 0.0, np.inf, 0.0))
    ty = np.where(ok, ay / safe, np.where(ay > 0.0, np.inf, 0.0))
    # at or past the object centre (1 - z <= 0) a point is never inside a region
    return np.where(ok, (tx * ix + ty * iy + np.abs(radial) * iz) / s, np.inf)


def plane_inside(frac: Sequence[float], inv: Sequence[float], scale: float = 1.0) -> bool:
    return bool(plane_values(np.asarray(frac, float)[None, :], np.asarray(inv, float)[None, :], scale)[0]
                <= 1.0 + EPS)


def frac_many(point: Sequence[float], eyes: np.ndarray, mats: np.ndarray, dists: np.ndarray) -> np.ndarray:
    """Offsets (A, 3) of one world point from A anchors: eyes (A, 3), mats (A, 3, 3) frame matrices, dists (A,)."""
    diff = np.asarray(point, float)[None, :] - eyes
    return np.einsum("aij,aj->ai", mats, diff) / dists[:, None]


def sphere_inside_many(point: Sequence[float], eyes: np.ndarray, rig: Sequence[float], zone_deg: float,
                       shells_per_octave: float) -> np.ndarray:
    """Idea 165's inside_ball for many stored eyes at once (float64): angle to the stored direction within
    zone_deg / 2 and |log2 distance ratio| within half a shell."""
    r = np.asarray(rig, float)
    a = np.asarray(point, float) - r
    b = np.asarray(eyes, float) - r[None, :]
    la = max(float(np.linalg.norm(a)), EPS)
    lb = np.maximum(np.linalg.norm(b, axis=1), EPS)
    cos = np.clip((b @ a) / (lb * la), -1.0, 1.0)
    ang = np.degrees(np.arccos(cos))
    return (ang <= 0.5 * float(zone_deg)) & (np.abs(np.log2(la / lb)) <= 0.5 / float(shells_per_octave))


def lead_point(eye_now: Sequence[float], eye_prev: Optional[Sequence[float]], lead_frames: float) -> np.ndarray:
    """Where the camera is predicted to be: now plus lead_frames times the last step. No history or no lead: now."""
    now = np.asarray(eye_now, float)
    if eye_prev is None or float(lead_frames) == 0.0:
        return now.copy()
    return now + float(lead_frames) * (now - np.asarray(eye_prev, float))


def pick_holder(inside: np.ndarray, held_pos: int, lead_inside: Optional[np.ndarray], eyes_sel: np.ndarray,
                eye: Sequence[float]) -> int:
    """Position (within the filled slots) of the stored point that holds the current eye, or -1.
    inside: which filled points contain the current eye. held_pos: the position of the held point (or -1).
    lead_inside: None without momentum; else which points contain the lead point. With momentum the lead point
    only chooses among the containing points: the held one if it contains the lead point, else the first that
    does, else the nearest (distance from the eye to the stored eye)."""
    cand = np.flatnonzero(inside)
    if cand.size == 0:
        return -1
    if lead_inside is None:
        return held_pos if (held_pos >= 0 and bool(inside[held_pos])) else int(cand[0])
    pref = cand[lead_inside[cand]]
    if pref.size:
        if held_pos >= 0 and bool(inside[held_pos]) and bool(lead_inside[held_pos]):
            return held_pos
        return int(pref[0])
    dd = np.linalg.norm(np.asarray(eyes_sel, float)[cand] - np.asarray(eye, float)[None, :], axis=1)
    return int(cand[int(np.argmin(dd))])


def reach_from_series(steps: Sequence[float], passes: Sequence[bool]) -> Tuple[float, bool]:
    """(reach, censored): the last passing step before the first failure (0 when the first step fails).
    Censored when every step passes: the reach is then only a lower bound, the largest step."""
    reach = 0.0
    for s, ok in zip(steps, passes):
        if not ok:
            return reach, False
        reach = float(s)
    return reach, True


def censored_mask(censored: Sequence[bool]) -> int:
    """Bit k set when direction k (DIRS order) is censored."""
    return int(sum(1 << i for i, c in enumerate(censored) if c))


def guard_diagonals(raw6: Sequence[float], steps: Sequence[float], quad_passes: Dict[str, Sequence[bool]],
                    quadrants: Sequence[Tuple[str, str]], shrink_margin: float = 0.99):
    """Diagonal guard on RAW reaches, independent of quadrant order.

    A failure is a ladder step the plane test accepts for the quadrant's two axes on the raw reaches
    (q / ra + q / rb <= 1) whose diagonal probe fails. For each quadrant with failures, the factor is
    f = shrink_margin * q * (1 / ra + 1 / rb) with q the smallest failing step (the plane then rejects that step).
    Each axis takes the smallest factor of the quadrants it belongs to (1 if none). The guarded reach is raw * factor.
    Returns (failures, guarded reach6 as a list, quadrants that shrank)."""
    raw = [float(x) for x in raw6]
    fails = 0
    factor = [1.0] * len(DIRS)
    shrunk: List[str] = []
    for a, b in quadrants:
        key = f"{a}-{b}"
        ia, ib = DIR_INDEX[a], DIR_INDEX[b]
        ra, rb = raw[ia], raw[ib]
        if ra <= 0.0 or rb <= 0.0:
            continue
        bad = [q for q, ok in zip(steps, quad_passes[key]) if (q * (1.0 / ra + 1.0 / rb) <= 1.0 + EPS) and not ok]
        fails += len(bad)
        if bad:
            q = min(bad)
            f = float(shrink_margin) * q * (1.0 / ra + 1.0 / rb)
            factor[ia] = min(factor[ia], f)
            factor[ib] = min(factor[ib], f)
            shrunk.append(key)
    return fails, [raw[i] * factor[i] for i in range(len(DIRS))], shrunk


def lopsided_ratio(reach6: Sequence[float]) -> float:
    """Sideways reach over radial reach: mean of left, right, up, down over mean of toward, away. A radial mean of 0
    with sideways above 0 gives +infinity (kept). 0 over 0 gives NaN."""
    r = np.asarray(reach6, float)
    radial = float(np.mean(r[:2]))
    side = float(np.mean(r[2:]))
    if radial > 0.0:
        return side / radial
    return float("inf") if side > 0.0 else float("nan")


def wrong_share(hidden: Sequence[bool], counts: Sequence[int]) -> float:
    """Screen-weighted wrongly hidden share: pixels of parts the stored answer hides while the truth shows them, over
    all pixels of the truth's visible parts. counts: visible pixels per part from the labels tool."""
    h = np.asarray(hidden, bool)
    c = np.asarray(counts, np.int64)
    vis = c > 0
    denom = int(c[vis].sum())
    if denom == 0:
        return 0.0
    return float(c[h & vis].sum()) / float(denom)


def plane_volume(reach6: Sequence[float]) -> float:
    """Volume of the plane region in units of d cubed: (rR + rL)(rU + rD)(rT + rA) / 6 (eight octant tetrahedra)."""
    r = np.asarray(reach6, float)
    return float((r[0] + r[1]) * (r[2] + r[3]) * (r[4] + r[5]) / 6.0)


def winner_volume(zone_deg: float, shells_per_octave: float) -> float:
    """Volume of idea 180's sphere-test region in units of d cubed, as a cylinder: lateral radius tan(zone / 2) and a
    radial range of 2 ** (+-0.5 / shells) - 1 (the shell rule). An approximation of the cone section."""
    rho = math.tan(math.radians(float(zone_deg)) / 2.0)
    z_lo = 2.0 ** (-0.5 / float(shells_per_octave)) - 1.0
    z_hi = 2.0 ** (0.5 / float(shells_per_octave)) - 1.0
    return math.pi * rho * rho * (z_hi - z_lo)


def band_of(dist_units: float, edges: Sequence[float]) -> int:
    e = np.asarray(edges, float)
    i = int(np.searchsorted(e, float(dist_units), side="right")) - 1
    return min(max(i, 0), len(e) - 2)


def pack_bits(hidden: np.ndarray) -> np.ndarray:
    """Hidden flags (bool array, any shape) as packed bytes; the shape is kept by the caller."""
    return np.packbits(np.asarray(hidden, bool).ravel())


def unpack_bits(packed: np.ndarray, shape: Tuple[int, int]) -> np.ndarray:
    n = int(shape[0]) * int(shape[1])
    return np.unpackbits(np.asarray(packed, np.uint8))[:n].reshape(int(shape[0]), int(shape[1])).astype(bool)


def largest_zone_at_most(pairs: Sequence[Tuple[float, Optional[float]]], target: float) -> Optional[float]:
    """Even-zone reference: pairs are (zone_deg, stale share or None). Returns the LARGEST zone whose stale share is at
    most target (never above), or None when no zone qualifies."""
    ok = [z for z, s in pairs if s is not None and float(s) <= float(target) + 1e-15]
    return max(ok) if ok else None


def tier_verdict(worst: float, censored: bool, cautious: float, threshold: float = 2.0) -> Tuple[bool, str]:
    """Go rule for one tier. worst: the worst seed's median raw ratio (NaN fails, +inf passes). censored: the median
    anchor's radial reach is censored (an upper bound only). cautious: the same ratio with that censored reach held at
    its largest step. A censored tier prints the upper-bound label and passes only when cautious is at least the
    threshold; an uncensored tier passes at the threshold. Returns (pass, label)."""
    if np.isnan(worst) or not (worst >= threshold):
        return False, "NO GO"
    if censored:
        if cautious >= threshold:
            return True, "GO (upper bound: radial reach censored)"
        return False, "NO GO"
    return True, "GO"


def capped_shares(masks: Sequence[int]) -> List[float]:
    """Share of rows whose reach is capped, per direction in DIRS order. A reach is capped when it passed the largest
    ladder step (censored; bit k of the row's censored_mask set for direction k). Empty input gives NaN for each."""
    m = np.asarray(list(masks), np.int64)
    if m.size == 0:
        return [float("nan")] * len(DIRS)
    return [float(np.mean(((m >> k) & 1).astype(float))) for k in range(len(DIRS))]


def capped_status(shares_by_group: Sequence[Sequence[float]], limit: float = 0.20) -> Tuple[bool, str]:
    """Ratio status from the capped shares of every (tier, seed) group. Still capped, so the ratio is not trustworthy,
    when any direction in any group is above the limit (exactly at the limit is not above it). Returns (trustworthy,
    label); no finite share gives (False, a 'no reaches' label)."""
    vals = [float(x) for g in shares_by_group for x in g if not np.isnan(float(x))]
    if not vals:
        return False, "no anchor reaches, ratio status unknown"
    if max(vals) > float(limit):
        return False, "still capped, ratio not trustworthy"
    return True, "not capped above the limit, ratio not decided by capped reaches"


def lru_slot(filled: Sequence[bool], used: Sequence[int]) -> int:
    """Winner 165's slot order (onion_rule.py _slot_for_store with store 'lru'): the first empty slot, else the least
    recently used slot (argmin of the last-use clock; a hit or a store sets the clock of its slot)."""
    f = np.asarray(filled, bool)
    empty = np.flatnonzero(~f)
    if empty.size:
        return int(empty[0])
    return int(np.argmin(np.asarray(used, np.int64)))


def winner_fields(v2: Dict, layer2: Dict, field_names: Iterable[str]) -> Dict:
    """Winner 180's rule configuration, read from its configs/two_layer.json: the layer-1 setting (v2_setting: K, zone,
    shells, store) and the layer2 block (the arm two160 is mode arc2, the winner's gated arm). Keys the rule does not
    define are not read. The mode is set here to 'arc2' as the layer2 block's comment states."""
    names = set(field_names)
    d = {"K": v2["K"], "zone_deg": v2["zone_deg"], "shells_per_octave": v2["shells_per_octave"],
         "store": v2["store"], "mode": "arc2"}
    for k, v in layer2.items():
        if k in names:
            d[k] = v
    return {k: d[k] for k in d if k in names}


def write_pose_csv(path, rows: Iterable[Tuple[Sequence[float], Sequence[float], Sequence[float], float]]) -> int:
    """Rows of (eye, target, up, fovy) written with index 0, 1, ... Returns the number of rows."""
    n = 0
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(POSE_HEADER + "\n")
        for i, (e, t, u, fv) in enumerate(rows):
            fh.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{t[0]:.9g},{t[1]:.9g},{t[2]:.9g},"
                     f"{u[0]:.9g},{u[1]:.9g},{u[2]:.9g},{float(fv):.9g}\n")
            n += 1
    return n


def read_pose_csv(path) -> Dict[str, np.ndarray]:
    """Eyes (N, 3), targets (N, 3), ups (N, 3), fovy (N,) of a pose CSV written by write_pose_csv."""
    with open(path, encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        header = next(rd)
        if ",".join(header) != POSE_HEADER:
            raise ValueError(f"{path}: unexpected header {header}")
        vals = [[float(x) for x in row[1:]] for row in rd if row]
    a = np.asarray(vals, float).reshape(-1, 10)
    return {"eyes": a[:, 0:3], "targets": a[:, 3:6], "ups": a[:, 6:9], "fovy": a[:, 9]}
