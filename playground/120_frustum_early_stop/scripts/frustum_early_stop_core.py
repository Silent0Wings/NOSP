"""
Idea 120 (a frustum test that stops early on tree nodes fully inside the view): the gate sentence, its note, its GateSpec,
the view frustum, the triangle groups and their boxes, the node classes, the reference walk, the accept threshold, the
distance-rule ablation, the degenerate-output guard, the features and the binary writers. Numbers in, numbers out; numpy
only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_frustum_early_stop.md sections 2, 3.1 to 3.4 (redesigned 2026-11-13).

    GATE, DECLARED, GATE_SPEC     the redesigned gate sentence (plan section 2, verbatim), its note and its GateSpec
    view_proj, frustum_planes     the OpenGL view-projection of a camera and its six planes (plan 3.2)
    split_views                   seeded camera positions round the rig, each looking at a seeded point near it (plan 3.2)
    pick_views                    a seeded subset of candidate views (plan 3.2; repo rule 9)
    read_obj                      a triangle mesh from its OBJ file (triangles only)
    morton_groups                 this idea's triangle groups: Morton order of the centroids, chunks of a fixed size (3.1)
    bound_boxes                   node boxes from the groups' triangle bounds, bottom-up (plan 3.1)
    classify_nodes                OUTSIDE, INTERSECT, INSIDE per (view, node) (plan 3.3)
    walk_frustum                  the walk of one view, the C++ tool's semantics (plan 3.3)
    choose_accept_tau             the lowest tau_hi whose accepted nodes are wrong at most `budget` (plan 3.4)
    distance_probs                the distance-rule ablation's keep probabilities (report only, plan 3.4)
    degenerate_reasons            the network-must-decide guard: same on every view, keeps or drops everything (plan 3.4)
    frustum_features              the 8 network inputs per view (plan 3.4)
    write_tree_bin, write_planes_bin   the binary layouts the C++ tool reads (plan 3.4)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Optional, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

OUTSIDE, INTERSECT, INSIDE = 0, 1, 2
N_FEATURES = 8  # unit direction (3), log radius (1), bias (1), look direction (3)
MORTON_BITS = 10

# The redesigned sentence (plan section 2, verbatim): one string, split across literals only for line length. Tagged for
# the owner: [ambigious] [need revision]. Not run; a fable re-audit comes before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k) where meshes apply, on idea 96's 9 merged meshes, on 48 of "
        "idea 95's measured camera poses per mesh (each kept where the exact early-stop walk tests between 5 % and 80 % of "
        "the tree's nodes, drawn with seed 20261121), taking each mesh's worst of 3 seeds: the median over "
        "the tier's meshes of the pooled sum over views of the CPU time per view of the frustum walk with the learned early "
        "stop (a node whose keep_prob is at least tau_hi is accepted with no box test, and a node whose box is fully inside "
        "accepts its subtree) / the same pooled sum for the exact early stop alone (a node whose box is fully inside accepts "
        "its subtree) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), "
        "resampled jointly across the tier's meshes, < 1; and the same two numbers for the standard hierarchical frustum walk "
        "(every reached node's box tested against the six planes) in place of the exact early stop, both < 1. Per tier, a "
        "pooled A/A control (the hierarchical walk timed twice) must have a CI half-width of at most 0.5 % and a ratio within "
        "0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the learned output is degenerate on any mesh "
        "and seed (the same on every view, keeps or drops every node, or changes no decision beyond the exact early stop), "
        "the verdict is INCOMPLETE, recorded BLOCKED. The distance-rule ablation, the extra kept groups and the missed kept "
        "groups are reported only; the learned walk plus its inference per view against the exact early stop is reported "
        "beside the gate, and a PASS whose learned walk plus inference is not faster, or whose distance rule is at least as "
        "fast as the learned walk, is marked unearned in the summary.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 item 5 [ambigious] [need revision]; not run, fable re-audit pending "
            "(plan_frustum_early_stop.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_exact", "<", 1.0), Criterion("ci_upper_vs_exact", "<", 1.0),
              Criterion("median_ratio_vs_hier", "<", 1.0), Criterion("ci_upper_vs_hier", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact early stop alone (a box fully inside the view accepts its subtree) and the standard hierarchical "
             "frustum walk (every reached node's box tested against the six planes, Ericson 2005 ch. 7), timed on the same "
             "views in the same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio of the learned early stop to the exact early stop, and to the standard hierarchical walk, each with "
          "a percentile CI from resampling the shared direction indices jointly across the tier's meshes (idea 56's draws, "
          "10000, seed 20261109); the tier's pooled A/A control (hier_b / hier) is read before the gate; the degenerate-output "
          "guard ends the run BLOCKED before any ratio is read; the distance-rule ablation, the box tests, the accepted "
          "subtrees, the extra kept groups, the missed kept groups and the ONNX inference time per view are reported, never "
          "gated")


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


def split_views(rig_centre: Any, unit_radius: float, radius_lo: float, radius_hi: float, target_frac: float, n: int,
                seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """(n, 3) camera positions and (n, 3) unit look directions. A camera lies on a shell round the rig centre: a uniform
    direction, a uniform radius in [radius_lo, radius_hi] unit radii. It looks at a point drawn uniformly in a ball of
    radius target_frac unit radii round the rig centre. From np.random.default_rng(seed) (repo rule 9). ValueError for a
    bad range."""
    if not (unit_radius > 0.0 and 0.0 < radius_lo <= radius_hi and target_frac >= 0.0):
        raise ValueError("unit_radius must be positive, 0 < radius_lo <= radius_hi and target_frac non-negative")
    rig = np.asarray(rig_centre, np.float64).reshape(1, 3)
    rng = np.random.default_rng(int(seed))
    d = _unit(rng.normal(size=(int(n), 3)))
    radius = rng.uniform(radius_lo, radius_hi, size=(int(n), 1)) * float(unit_radius)
    cams = rig + d * radius
    t_dir = _unit(rng.normal(size=(int(n), 3)))
    t_r = rng.uniform(0.0, 1.0, size=(int(n), 1)) ** (1.0 / 3.0) * float(target_frac) * float(unit_radius)
    targets = rig + t_dir * t_r
    return cams, _unit(targets - cams)


def split_pick_views(n_candidates: int, n_pick: int, seed: int) -> np.ndarray:
    """Sorted positions of n_pick candidates, drawn without replacement from np.random.default_rng(seed). The only draw
    of the view selection (repo rule 9). ValueError when there are fewer candidates than picks."""
    if n_pick < 1 or n_candidates < n_pick:
        raise ValueError(f"cannot pick {n_pick} views out of {n_candidates} candidates")
    rng = np.random.default_rng(int(seed))
    return np.sort(rng.choice(int(n_candidates), size=int(n_pick), replace=False)).astype(np.int64)


def look_forward(cameras: Any, targets: Any) -> np.ndarray:
    """(V, 3) unit directions from each camera to its target."""
    return _unit(np.asarray(targets, np.float64).reshape(-1, 3) - np.asarray(cameras, np.float64).reshape(-1, 3))


# -- triangle groups and boxes (plan 3.1) ------------------------------------------------------------------------------

def read_obj(path: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(vertices (n, 3) float64, triangles (m, 3) int64, 0-based) of a triangle OBJ file (v and f lines only, as idea 95's
    merged meshes are written). ValueError for a face that is not a triangle or an index out of range."""
    verts: List[List[str]] = []
    faces: List[List[int]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("v "):
                verts.append(line.split()[1:4])
            elif line.startswith("f "):
                parts = line.split()[1:]
                if len(parts) != 3:
                    raise ValueError(f"{path}: a face with {len(parts)} corners; triangles only")
                faces.append([int(p.split("/")[0]) for p in parts])
    v = np.asarray(verts, np.float64).reshape(-1, 3)
    t = np.asarray(faces, np.int64).reshape(-1, 3) - 1
    if t.size and (t.min() < 0 or t.max() >= v.shape[0]):
        raise ValueError(f"{path}: a face index is out of range")
    return v, t


def morton_groups(vertices: Any, triangles: Any, group_size: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray,
                                                                          np.ndarray, np.ndarray]:
    """This idea's leaf groups of triangles: the triangles sorted by the Morton code of their centroid within the mesh
    box (10 bits per axis, ties by triangle index), then cut into runs of group_size. Returns (group_of (m,), centroid
    (G, 3) the mean of the triangle centroids, triangles per group (G,), group_lo (G, 3), group_hi (G, 3) the bounds of
    the group's triangle vertices). Deterministic. This is not idea 79's grouping (its file has no triangle membership);
    plan 3.1. ValueError for an empty mesh or a bad size."""
    v = np.asarray(vertices, np.float64).reshape(-1, 3)
    t = np.asarray(triangles, np.int64).reshape(-1, 3)
    m = t.shape[0]
    if m == 0 or int(group_size) < 1:
        raise ValueError("morton_groups needs triangles and a group size of at least 1")
    pts = v[t]  # (m, 3, 3)
    cen = pts.mean(axis=1)
    lo_v, hi_v = v.min(axis=0), v.max(axis=0)
    extent = hi_v - lo_v
    scale = np.where(extent > 0.0, (1 << MORTON_BITS) / np.where(extent > 0.0, extent, 1.0), 0.0)
    q = np.minimum(np.floor(np.clip((cen - lo_v) * scale, 0.0, None)), (1 << MORTON_BITS) - 1).astype(np.uint64)
    code = np.zeros(m, np.uint64)
    for b in range(MORTON_BITS):
        bit = np.uint64(b)
        code |= ((q[:, 0] >> bit) & np.uint64(1)) << np.uint64(3 * b + 2)
        code |= ((q[:, 1] >> bit) & np.uint64(1)) << np.uint64(3 * b + 1)
        code |= ((q[:, 2] >> bit) & np.uint64(1)) << np.uint64(3 * b)
    order = np.argsort(code, kind="stable")  # ties keep the triangle index order
    starts = np.arange(0, m, int(group_size))
    counts = np.diff(np.append(starts, m))
    group_of = np.empty(m, np.int64)
    group_of[order] = np.repeat(np.arange(starts.size), counts)
    cen_s = cen[order]
    pts_s = pts[order]
    centroid = np.add.reduceat(cen_s, starts, axis=0) / counts[:, None]
    tri_lo = pts_s.min(axis=1)
    tri_hi = pts_s.max(axis=1)
    group_lo = np.minimum.reduceat(tri_lo, starts, axis=0)
    group_hi = np.maximum.reduceat(tri_hi, starts, axis=0)
    return group_of, centroid, counts.astype(np.int64), group_lo, group_hi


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
                 prob: Optional[Any] = None, tau_hi: float = 0.0) -> Tuple[np.ndarray, int, int, int]:
    """One view, the C++ tool's semantics (plan 3.3). cls_row (N,) from classify_nodes. A node with prob >= tau_hi is
    accepted with no box test (a probability accept); otherwise its box is tested (counted). An OUTSIDE node drops its
    subtree. With exact_stop an INSIDE node accepts its subtree; an accepted subtree keeps every leaf under it with no
    further test. Returns (kept (groups,) bool, box_tests, accepted, prob_accepts)."""
    lc, rc, gr = (np.asarray(a, np.int64).reshape(-1) for a in (left, right, group))
    cls = np.asarray(cls_row).reshape(-1)
    kp = None if prob is None else np.asarray(prob, np.float64).reshape(-1)
    kept = np.zeros(int(groups), bool)
    tests = 0
    accepted = 0
    prob_accepts = 0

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
            prob_accepts += 1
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
    return kept, tests, accepted, prob_accepts


# -- thresholds, ablation and guard (plan 3.4) ------------------------------------------------------------------------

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


def distance_probs(cameras: Any, centres: Any) -> np.ndarray:
    """(V, N) float32 keep probabilities of the distance-rule ablation: per view, 1 - d / d_max, where d is the distance from
    the camera to each node's box centre and d_max the largest such distance of the view. A near node scores high. Report
    only (plan 3.4): it stands in for the network, with the same threshold rule."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    c = np.asarray(centres, np.float64).reshape(-1, 3)
    out = np.empty((cam.shape[0], c.shape[0]), np.float32)
    for v in range(cam.shape[0]):
        d = np.linalg.norm(c - cam[v], axis=1)
        dmax = float(d.max())
        out[v] = 1.0 - d / dmax if dmax > 0.0 else 1.0
    return out


def degenerate_reasons(probs: Any, tau_hi: float, same_tol: float = 1e-6) -> List[str]:
    """The network-must-decide guard on the evaluated views (plan 3.4). Empty when the learned output decides something:
    (a) it is not the same on every view (the largest spread of any node over the views is above same_tol); (b) it does
    not keep and drop both: the accepted share at tau_hi is 0 or 1 (nothing or everything accepted, tau_hi inf included)."""
    p = np.asarray(probs, np.float64)
    if p.ndim != 2 or p.shape[0] == 0 or p.shape[1] == 0:
        raise ValueError(f"probs must be a non-empty (V, N) array, got {p.shape}")
    reasons: List[str] = []
    spread = float((p.max(axis=0) - p.min(axis=0)).max()) if p.shape[0] > 1 else 0.0
    if spread <= same_tol:
        reasons.append(f"the output is the same on every view (largest spread {spread:.3g})")
    share = float((p >= float(tau_hi)).mean())
    if share == 0.0 or share == 1.0:
        reasons.append(f"it keeps or drops everything at tau_hi {tau_hi:.6g} (accepted share {share:.3f})")
    return reasons


def unit_radius_from_distances(distances: Any) -> float:
    """The unit radius of a mesh from idea 95's shell distances (idea 96's state, distances per mesh): the far shells are
    the radius scales 2, 4 and 8, so the unit (scale 1) is the first distance over 2. ValueError unless the three distances
    have the ratios 1 : 2 : 4."""
    d = np.asarray(distances, np.float64).reshape(-1)
    if d.size != 3 or not (d > 0.0).all():
        raise ValueError(f"expected three positive shell distances, got {d.tolist()}")
    if not (abs(d[1] / d[0] - 2.0) < 1e-4 and abs(d[2] / d[0] - 4.0) < 1e-4):
        raise ValueError(f"shell distances {d.tolist()} are not the radius scales 2, 4, 8")
    return float(d[0] / 2.0)


# -- features and binary layouts the C++ tool reads (plan 3.4) ---------------------------------------------------------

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


def unearned_flags(learned_plus_median: float, learned_median: float, dist_median: float) -> List[str]:
    """The summary's marks on a verdict (plan section 2, re-audit). 'saving': the learned walk plus its inference is not
    faster than the exact early stop (ratio >= 1). 'ablation': the distance rule is at least as fast as the learned walk
    (its ratio to exact at most the learned walk's). Empty when neither holds. NaN inputs give no mark."""
    flags: List[str] = []
    if np.isfinite(learned_plus_median) and learned_plus_median >= 1.0:
        flags.append("saving")
    if np.isfinite(dist_median) and np.isfinite(learned_median) and dist_median <= learned_median:
        flags.append("ablation")
    return flags


def read_tree_bin(path: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The tree file as write_tree_bin wrote it: (left, right, group) int64 (N,), box_min, box_max float64 (N, 3).
    ValueError on a size that does not match the node count."""
    raw = Path(path).read_bytes()
    if len(raw) < 4:
        raise ValueError(f"{path}: shorter than the node count")
    n = int(np.frombuffer(raw[:4], "<i4")[0])
    if n <= 0 or len(raw) != 4 + 36 * n:
        raise ValueError(f"{path}: {len(raw)} bytes, expected {4 + 36 * n} for {n} nodes")
    body = raw[4:]
    ints = np.frombuffer(body[:12 * n], "<i4").astype(np.int64).reshape(3, n)
    floats = np.frombuffer(body[12 * n:], "<f4").astype(np.float64).reshape(2, n, 3)
    return ints[0], ints[1], ints[2], floats[0], floats[1]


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


# Rule-9 lint (random draws only inside split_*/train_* functions, 2026-11-14): the seeded view pick is a data split; the old name stays an alias.
pick_views = split_pick_views
