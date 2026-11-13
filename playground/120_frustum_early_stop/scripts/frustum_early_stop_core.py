"""
Idea 120 (a frustum test that stops early on tree nodes fully inside the view): the gate sentence, its note, its GateSpec,
the view frustum, the node box classes, the reference walk, the accept threshold, the features and the binary writers.
Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_frustum_early_stop.md sections 2, 3.1 to 3.4.

    GATE, DECLARED, GATE_SPEC     the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    view_proj, frustum_planes     the OpenGL view-projection of a camera and its six planes (plan 3.2)
    split_orientations            seeded look-direction jitter of the camera views (plan 3.2; repo rule 9)
    split_train_cameras           seeded camera positions in a shell round the rig (plan 3.2; repo rule 9)
    bound_boxes                   node boxes from the groups' triangle bounds, bottom-up (plan 3.1)
    classify_nodes                OUTSIDE, INTERSECT, INSIDE per (view, node) (plan 3.3)
    walk_frustum                  the walk of one view, the C++ tool's semantics (plan 3.3)
    choose_accept_tau             the lowest tau_hi whose accepted nodes are wrong at most `budget` (plan 3.4)
    frustum_features              the 8 network inputs per view (plan 3.4)
    write_tree_bin, write_planes_bin   the binary layouts the C++ tool reads (plan 3.4)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Optional, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

OUTSIDE, INTERSECT, INSIDE = 0, 1, 2
N_FEATURES = 8  # unit direction (3), log radius (1), bias (1), look direction (3)

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on idea 89's "
        "held-out far cap views (cap_holdout at distance shells 2, 4 and 8) with their camera orientations from "
        "split_orientations, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over "
        "views of the CPU time per view of the frustum walk with the learned early stop (a node whose keep_prob is at least "
        "tau_hi is accepted as fully inside without a box test, and a node whose box is fully inside accepts its subtree) / "
        "the same pooled sum for the standard hierarchical frustum walk (every reached node's box tested against the six "
        "planes) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), "
        "resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the hierarchical walk timed twice) "
        "must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if a tier has fewer "
        "than 3 meshes, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (extra kept groups, "
        "missed kept groups) are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_frustum_early_stop.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_hier", "<", 1.0), Criterion("ci_upper_vs_hier", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the standard hierarchical frustum walk over the same tree (every reached node's box tested against the six "
             "planes, Ericson 2005 ch. 7), timed on the same views in the same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned early stop CPU time) / (hierarchical walk CPU time), with a percentile CI from resampling "
          "the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the "
          "tier's pooled A/A control (hier_b / hier, the same statistic) is read before the gate; the walk's box tests, the "
          "accepted subtrees, the ONNX inference time per view, the extra kept groups and the missed kept groups are "
          "reported, never gated")


# -- the view frustum (plan 3.2) --------------------------------------------------------------------------------------

def _unit(v: Any) -> np.ndarray:
    a = np.asarray(v, np.float64)
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    if (n <= 0.0).any():
        raise ValueError("a zero vector has no direction")
    return a / n


def view_proj(eye: Any, forward: Any, fovy_deg: float, aspect: float, near: float, far: float,
              up: Any = (0.0, 1.0, 0.0)) -> np.ndarray:
    """The 4x4 OpenGL view-projection (row-major, column vectors): a right-handed view that looks along -z in view space,
    then a perspective with clip z in [-w, w]. ValueError for a forward along up, a non-positive aspect or a bad range."""
    if not (0.0 < fovy_deg < 180.0 and aspect > 0.0 and 0.0 < near < far):
        raise ValueError("fovy must be in (0, 180), aspect positive and 0 < near < far")
    f = _unit(forward)
    r = _unit(np.cross(f, np.asarray(up, np.float64)))
    u = np.cross(r, f)
    e = np.asarray(eye, np.float64)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = r, u, -f
    view[:3, 3] = [-r @ e, -u @ e, f @ e]
    t = np.tan(np.radians(fovy_deg) / 2.0)
    proj = np.zeros((4, 4))
    proj[0, 0] = 1.0 / (aspect * t)
    proj[1, 1] = 1.0 / t
    proj[2, 2] = -(far + near) / (far - near)
    proj[2, 3] = -2.0 * far * near / (far - near)
    proj[3, 2] = -1.0
    return proj @ view


def frustum_planes(view_proj_matrix: Any) -> np.ndarray:
    """(6, 4) float64 planes n . p + d >= 0 inside, unit normals, from the rows of the view-projection (Gribb and Hartmann):
    left, right, bottom, top, near, far. Point p is inside when every plane gives >= 0."""
    m = np.asarray(view_proj_matrix, np.float64)
    if m.shape != (4, 4):
        raise ValueError(f"view-projection must be 4x4, got {m.shape}")
    rows = np.stack([m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3] + m[2], m[3] - m[2]])
    norms = np.linalg.norm(rows[:, :3], axis=1)
    if (norms <= 0.0).any():
        raise ValueError("a frustum plane has a zero normal")
    return rows / norms[:, None]


def look_at_forwards(cameras: Any, rig_centre: Any) -> np.ndarray:
    """(V, 3) unit directions from each camera to the rig centre (the default look direction of a view)."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    return _unit(np.asarray(rig_centre, np.float64).reshape(1, 3) - cam)


def split_orientations(forwards: Any, max_deg: float, seed: int) -> np.ndarray:
    """(V, 3) look directions: each forward turned by a uniform yaw and pitch of at most `max_deg` degrees, drawn from
    np.random.default_rng(seed). The only random draw of the view orientations (repo rule 9)."""
    f = _unit(np.asarray(forwards, np.float64).reshape(-1, 3))
    rng = np.random.default_rng(int(seed))
    ang = np.radians(float(max_deg)) * rng.uniform(-1.0, 1.0, size=(f.shape[0], 2))
    helper = np.where(np.abs(f[:, 1:2]) > 0.99, np.array([[1.0, 0.0, 0.0]]), np.array([[0.0, 1.0, 0.0]]))
    r = _unit(np.cross(f, helper))
    u = np.cross(r, f)
    return _unit(f + np.tan(ang[:, :1]) * r + np.tan(ang[:, 1:2]) * u)


def split_train_cameras(rig_centre: Any, unit_radius: float, radius_lo: float, radius_hi: float, n: int,
                        seed: int) -> np.ndarray:
    """(n, 3) camera positions on a shell round the rig centre: a uniform direction, a uniform radius in
    [radius_lo, radius_hi] unit radii. From np.random.default_rng(seed) (repo rule 9). ValueError for a bad range."""
    if not (unit_radius > 0.0 and 0.0 < radius_lo <= radius_hi):
        raise ValueError("unit_radius must be positive and 0 < radius_lo <= radius_hi")
    rng = np.random.default_rng(int(seed))
    d = _unit(rng.normal(size=(int(n), 3)))
    radius = rng.uniform(radius_lo, radius_hi, size=(int(n), 1)) * float(unit_radius)
    return np.asarray(rig_centre, np.float64).reshape(1, 3) + d * radius


def frustum_features(cameras: Any, forwards: Any, rig_centre: Any, unit_radius: float) -> np.ndarray:
    """(V, 8) float32 per view: unit(camera - rig) (3), log(|camera - rig| / unit_radius) (1), 1.0 (bias), the unit look
    direction (3). ValueError for a camera at the rig centre or a non-positive unit radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    if not (np.isfinite(unit_radius) and unit_radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    d = cam - rig
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any():
        raise ValueError("a camera lies at the rig centre, which has no direction")
    out = np.column_stack([d / r[:, None], np.log(r / float(unit_radius)), np.ones(cam.shape[0]), _unit(forwards)])
    return out.astype(np.float32)


# -- the tree boxes and the classes (plan 3.1, 3.3) -------------------------------------------------------------------

def bound_boxes(left: Any, right: Any, group: Any, group_lo: Any, group_hi: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(N, 3) float64 box_min and box_max per node: a leaf's box is its group's triangle bounds (group_lo, group_hi: (G, 3)),
    an inner node's box is the union of its children. Children have larger ids than their parent, so one reverse pass
    sees every child first. ValueError for a bad child id or a missing group."""
    lc, rc, gr = (np.asarray(a, np.int64).reshape(-1) for a in (left, right, group))
    lo_g, hi_g = np.asarray(group_lo, np.float64), np.asarray(group_hi, np.float64)
    n = lc.shape[0]
    if rc.shape[0] != n or gr.shape[0] != n or n == 0:
        raise ValueError("left, right and group must be one non-empty array of N nodes")
    if lo_g.ndim != 2 or lo_g.shape[1] != 3 or lo_g.shape != hi_g.shape:
        raise ValueError(f"group bounds must be two (G, 3) arrays, got {lo_g.shape} and {hi_g.shape}")
    lo = np.zeros((n, 3))
    hi = np.zeros((n, 3))
    for k in range(n - 1, -1, -1):
        if lc[k] < 0:
            if not 0 <= gr[k] < lo_g.shape[0]:
                raise ValueError(f"leaf {k} has no group bound")
            lo[k], hi[k] = lo_g[gr[k]], hi_g[gr[k]]
        else:
            if not (k < lc[k] < n and k < rc[k] < n):
                raise ValueError(f"inner node {k} has a child id out of order")
            lo[k] = np.minimum(lo[lc[k]], lo[rc[k]])
            hi[k] = np.maximum(hi[lc[k]], hi[rc[k]])
    return lo, hi


def classify_nodes(planes: Any, box_min: Any, box_max: Any) -> np.ndarray:
    """(V, N) int8: OUTSIDE (0), INTERSECT (1) or INSIDE (2) per view and node. planes (V, 6, 4). A box is outside when
    its positive vertex is behind any plane, inside when its negative vertex is in front of every plane (plan 3.3)."""
    pl = np.asarray(planes, np.float64)
    lo, hi = np.asarray(box_min, np.float64), np.asarray(box_max, np.float64)
    if pl.ndim != 3 or pl.shape[1:] != (6, 4):
        raise ValueError(f"planes must be (V, 6, 4), got {pl.shape}")
    if lo.shape != hi.shape or lo.ndim != 2 or lo.shape[1] != 3:
        raise ValueError("box_min and box_max must be (N, 3)")
    v, n = pl.shape[0], lo.shape[0]
    out = np.empty((v, n), np.int8)
    normal, dist = pl[:, :, :3], pl[:, :, 3]
    for k in range(n):
        pos = np.where(normal >= 0.0, hi[k], lo[k])  # (V, 6, 3)
        neg = np.where(normal >= 0.0, lo[k], hi[k])
        outside = ((normal * pos).sum(axis=2) + dist < 0.0).any(axis=1)
        intersect = ((normal * neg).sum(axis=2) + dist < 0.0).any(axis=1)
        out[:, k] = np.where(outside, OUTSIDE, np.where(intersect, INTERSECT, INSIDE))
    return out


def walk_frustum(cls_row: Any, left: Any, right: Any, group: Any, groups: int, exact_stop: bool,
                 prob: Optional[Any] = None, tau_hi: float = 0.0) -> Tuple[np.ndarray, int, int]:
    """One view, the C++ tool's semantics (plan 3.3). cls_row (N,) from classify_nodes. A node with prob >= tau_hi is
    accepted with no box test; otherwise its box is tested (counted). An OUTSIDE node drops its subtree. With exact_stop an
    INSIDE node accepts its subtree; an accepted subtree keeps every leaf under it with no further test. Returns
    (kept (groups,) bool, box_tests, accepted)."""
    lc, rc, gr = (np.asarray(a, np.int64).reshape(-1) for a in (left, right, group))
    cls = np.asarray(cls_row).reshape(-1)
    kp = None if prob is None else np.asarray(prob, np.float64).reshape(-1)
    kept = np.zeros(int(groups), bool)
    tests = 0
    accepted = 0

    def accept(root: int) -> None:
        stack = [root]
        while stack:
            k = stack.pop()
            if lc[k] < 0:
                kept[gr[k]] = True
            else:
                stack += [int(lc[k]), int(rc[k])]

    stack = [0]
    while stack:
        k = stack.pop()
        if kp is not None and kp[k] >= float(tau_hi):
            accepted += 1
            accept(k)
            continue
        tests += 1
        c = cls[k]
        if c == OUTSIDE:
            continue
        if exact_stop and c == INSIDE:
            accepted += 1
            accept(k)
            continue
        if lc[k] < 0:
            kept[gr[k]] = True
            continue
        stack += [int(lc[k]), int(rc[k])]
    return kept, tests, accepted


def choose_accept_tau(probs: Any, inside: Any, budget: float) -> float:
    """The lowest tau_hi whose accepted set is wrong (not fully inside) for at most `budget` of the accepted nodes, over the
    calibration views. probs (V, N) are the keep probabilities, inside (V, N) bool the INSIDE labels. Candidates are the
    distinct probabilities; the share of wrong accepts is taken over every node with probability >= the candidate. The
    most inclusive candidate that meets the budget is returned; inf when none does (nothing is accepted). ValueError for a
    negative budget or mismatched shapes."""
    p = np.asarray(probs, np.float64)
    y = np.asarray(inside, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if p.shape != y.shape or p.ndim != 2:
        raise ValueError(f"probs {p.shape} and inside {y.shape} must be the same (V, N) shape")
    flat_p = p.reshape(-1)
    order = np.argsort(-flat_p, kind="stable")
    ps = flat_p[order]
    wrong = 1.0 - y.reshape(-1)[order].astype(np.float64)
    n_acc = np.arange(1, ps.size + 1, dtype=np.float64)
    share = np.cumsum(wrong) / n_acc
    last = np.append(ps[:-1] != ps[1:], True)  # the last node of each tie group, so a candidate takes whole ties
    ok = np.flatnonzero(last & (share <= float(budget)))
    if ok.size == 0:
        return float("inf")
    return float(ps[ok[-1]])


# -- binary layouts the C++ tool reads (plan 3.4) ---------------------------------------------------------------------

def write_tree_bin(path: Any, left: Any, right: Any, group: Any, box_min: Any, box_max: Any) -> Path:
    """int32 N, then left, right, group (int32, N each), then box_min and box_max (float32, (N, 3) row-major each)."""
    lc, rc, gr = (np.asarray(a, np.int32).reshape(-1) for a in (left, right, group))
    lo, hi = np.asarray(box_min, np.float32), np.asarray(box_max, np.float32)
    n = lc.shape[0]
    if rc.shape[0] != n or gr.shape[0] != n or lo.shape != (n, 3) or hi.shape != (n, 3):
        raise ValueError("tree arrays must agree on N nodes, boxes (N, 3)")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        np.array([n], np.int32).tofile(f)
        for a in (lc, rc, gr):
            a.astype("<i4").tofile(f)
        lo.astype("<f4").tofile(f)
        hi.astype("<f4").tofile(f)
    return out


def write_planes_bin(path: Any, planes: Any) -> Path:
    """float32 (V, 6, 4) row-major: 24 values per view, as the tool reads them."""
    pl = np.asarray(planes, np.float32)
    if pl.ndim != 3 or pl.shape[1:] != (6, 4):
        raise ValueError(f"planes must be (V, 6, 4), got {pl.shape}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pl.astype("<f4").tofile(out)
    return out
