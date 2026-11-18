"""
Idea 131 (onion anchor gating): the report's onion solution as a gate in front of a network. 192 anchors on six concentric
shells (0.4, 0.6, 1, 2, 4, 8 times R0; 32 directions each) store the network's answer; each anchor has a measured 16-bin
anisotropic validity envelope (r*, beta*). A pose inside its anchor's envelope is served the stored answer with no inference;
a miss runs the network and prefetches the anchor next along the camera's motion.

This module is pure: geometry (anchor lattice, azimuth bins, lookup), the probe rays and their first-failure radii, the
conformal lower bound (the engine's ConformalLowerBound rule, mirrored: src/neural/AnisotropicRadiusMap.cpp:85), the envelope
of an anchor, the serve decision, the degenerate guard, the held-out and calibration paths, the bootstrap, the A/A control,
the unearned rule, the answer decode (the tool's rule), the tool's files, the time estimate and the gate rows. No GPU, no tool, no network, no torch. Random draws
happen only in functions named split_* (rule 9).

    GATE, DECLARED, GATE_SPEC         the gate sentence (plan section 2 with the owner's rewording), its note, its GateSpec
    anchor_lattice, locate_anchor     the anchors of one mesh and the lookup of a pose
    split_probe_rays                  probe rays per azimuth bin (training side only)
    probe_poses                       the radius march and the view march of each ray (deterministic given the draws)
    conformal_lower_bound             the engine's bound: the (n-k+1)-th smallest sample, k = ceil((n+1)(1-alpha))
    envelope_from_ray_samples         the 16-bin (r*, beta*) of one anchor, uncalibrated bins always inferred
    serves, reuse_decision, guard_verdict     the serve test, the runtime decision and the degenerate-layer guard
    decode_answers, fnv1a64           the answer decode the tool also applies (argmax, threshold, tree), and its hash
    lookup_tables, locate_fast,       the build-time constants of the per-frame lookup and the fast lookup / test the tool
      serves_fast, azimuth_bin_fast   runs (no log, division, acos or atan2 per frame; 2026-11-16)
    pack_network, pack_byte_table     the files of the GPU run-time path (network layers, stored answers, build reference)
    cost_breakdown, quantiles_ns      the per-decision cost line (lookup, network passes, p50 / p95 / p99)
    build_check                       the untimed count of answers that differ between the tool's GPU and the build answers
    stage_rows, estimate_seconds      network rows per stage and the time estimate scaled from the quick run
    split_camera_paths                held-out and calibration paths (orbit and rotation walk, pitch varying along the path)
    split_bootstrap_indices           path resamples for the joint bootstrap
    network_gate, aa_control          per network: the worst-seed pooled ratio, its CI, fidelity share, A/A
    unearned_reason                   a PASS that a cheaper arm matches at equal fidelity is recorded unearned, verdict kept

Plan: .ignore/implementation/plan_onion_anchor_gating.md (sections 1 to 3). The gate is PROPOSED [ambigious] [need revision].
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The gate. The plan's section 2 sentence with the owner's two decisions applied (2026-11-15, items 36 and 39): one camera speed
# (not three), and for idea 56 "the same split picked" in place of the report's rho. [ambigious] [need revision]: the owner
# confirms the wording and the numbers before any run.
# PROPOSED rewording, the owner confirms: "in C++ with a reused ONNX session" -> "in a GPU compute pass (the network evaluated on the
# GPU, its answer kept there)". The declared gate below is NOT changed by this note; the owner decides.
GATE_PLAN = ("for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged "
             "meshes, idea 106's network on its 9 meshes), on held-out camera paths (8 per mesh, idea 99's orbit paths with idea "
             "126's rotation walk, 240 frames; three speeds, the gate uses the middle one), taking each mesh's worst of 3 seeds: "
             "(a) the median over meshes of the pooled per-frame decision time of the onion arm (anchor lookup and envelope test on "
             "every frame, plus the network's inference on miss frames, in C++ with a reused ONNX session) over that of running the "
             "network on every frame, < 0.5, with the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed "
             "20261109) < 0.5; and (b) fidelity: on at least 97 % of frames the served answer equals the every-frame answer (for "
             "idea 56: retention rho >= 0.97 of the every-frame split, the report's measure; for masks and lists: at most 0.1 % of "
             "cells or pairs differ). A pooled A/A control (two every-frame arms) must have a CI half-width of at most 0.5 % and a "
             "ratio within 0.25 % of 1, else INCOMPLETE. A PASS where idea 132's bucket arm (no envelope, always served) or the "
             "fixed-interval arm is at least as fast at equal fidelity is recorded unearned with the verdict kept. The hit rate "
             "(the report's 82 % claim), envelope sizes per shell, fidelity to the oracle and the end-to-end frame effect are "
             "reported only.")
OWNER_REWORDS: Tuple[Tuple[str, str], ...] = (
    ("taking each mesh's worst of 3 seeds", "taking each mesh's worst of the network's seeds"),
    ("three speeds, the gate uses the middle one", "one camera speed, gated"),
    ("retention rho >= 0.97 of the every-frame split, the report's measure",
     "the same split picked on >= 97 % of frames"),
)
GATE = GATE_PLAN
for _old, _new in OWNER_REWORDS:
    GATE = GATE.replace(_old, _new)
DECLARED = ("PROPOSED 2026-11-15 from plan_onion_anchor_gating.md section 2 by a coding worker, with the owner's rewording "
            "(one camera speed; idea 56 picks the same split); [ambigious] [need revision]; the owner confirms before any run")

NETWORKS: Tuple[str, ...] = ("classifier_56", "occlusion_100", "tiled_106")
UNITS_EXPECTED = len(NETWORKS)

SHELL_FACTORS: Tuple[float, ...] = (0.4, 0.6, 1.0, 2.0, 4.0, 8.0)   # the report's six shells, in units of R0
DIRECTIONS = 32               # Fibonacci directions per shell
BINS = 16                     # azimuth sectors of the anisotropic envelope
ALPHA = 0.03                  # conformal miscoverage; with alpha 0.03 a bin needs n >= 33 rays (k <= n)
MIN_RAYS_PER_BIN = 33
RATIO_MAX = 0.5               # gate (a): median pooled ratio and its CI upper end
FIDELITY_MIN = 0.97           # gate (b): share of frames whose served answer equals the every-frame answer
MISMATCH_MAX = 0.001          # a probe is served-ok when at most 0.1 % of its answer cells differ
CI_LEVEL = 0.95
AA_HALF_WIDTH_MAX = 0.005     # A/A control: CI half-width at most 0.5 %
AA_RATIO_MAX = 0.0025         # A/A control: ratio within 0.25 % of 1
HIT_MIN = 0.05                # degenerate-layer guard on calibration poses: hit rate within [5 %, 99.5 %], inclusive
HIT_MAX = 0.995
LOG_EPS = 1e-12
FNV_OFFSET = 0xCBF29CE484222325
FNV_PRIME = 0x100000001B3
FNV_MASK = (1 << 64) - 1

GATE_SPEC = GateSpec(
    quantifier="every", unit="network",
    criteria=(Criterion("median_ratio_vs_every", "<", RATIO_MAX),
              Criterion("ci_upper_vs_every", "<", RATIO_MAX),
              Criterion("fidelity_share", ">=", FIDELITY_MIN)),
    quantifier_phrase="for each of the three networks",
    min_units=UNITS_EXPECTED,
    baseline="running the network on every frame",
    notes="Units are the three networks; each row is the worst-seed pooled ratio over the network's meshes.",
)


# -- geometry ---------------------------------------------------------------------------------------------------------------

def fibonacci_directions(n: int = DIRECTIONS) -> np.ndarray:
    """n unit vectors on the sphere, deterministic (Fibonacci lattice). The y axis is the lattice's polar axis."""
    if n < 1:
        raise ValueError("at least one direction is needed")
    golden = math.pi * (3.0 - math.sqrt(5.0))
    i = np.arange(n, dtype=np.float64)
    y = 1.0 - (2.0 * i + 1.0) / n
    r = np.sqrt(np.maximum(0.0, 1.0 - y * y))
    phi = i * golden
    out = np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def anchor_lattice(centre: Sequence[float], r0: float, shells: Sequence[float] = SHELL_FACTORS) -> Dict[str, Any]:
    """The anchors of one mesh: shell s, direction k -> id s * DIRECTIONS + k. Each anchor's view points at the centre.
    Idea 106 uses only its trained shells (2, 4, 8 times R0); the others use the six report shells."""
    if not r0 > 0.0:
        raise ValueError(f"R0 must be positive, got {r0}")
    c = np.asarray(centre, np.float64).reshape(3)
    dirs = fibonacci_directions()
    radii = np.asarray(shells, np.float64) * float(r0)
    pos = (c[None, None, :] + radii[:, None, None] * dirs[None, :, :]).reshape(-1, 3)
    view = np.broadcast_to(-dirs[None, :, :], (len(shells), DIRECTIONS, 3)).reshape(-1, 3).copy()
    shell = np.repeat(np.arange(len(shells)), DIRECTIONS)
    direction = np.tile(np.arange(DIRECTIONS), len(shells))
    return {"pos": pos, "view": view, "shell": shell, "dir": direction, "centre": c, "r0": float(r0),
            "dirs": dirs, "shells": np.asarray(shells, np.float64)}


def azimuth_bin(vec: np.ndarray) -> np.ndarray:
    """The envelope's bin of a displacement (any vectors, shape (..., 3)): the azimuth around the y axis, BINS sectors."""
    v = np.asarray(vec, np.float64)
    az = np.arctan2(v[..., 2], v[..., 0])                        # [-pi, pi]
    return (np.floor((az + math.pi) / (2.0 * math.pi) * BINS).astype(np.int64)) % BINS


def view_angle_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Angle in degrees between two sets of view vectors (shape (..., 3)); the vectors are normalised first."""
    na = np.asarray(a, np.float64)
    nb = np.asarray(b, np.float64)
    na = na / np.maximum(np.linalg.norm(na, axis=-1, keepdims=True), LOG_EPS)
    nb = nb / np.maximum(np.linalg.norm(nb, axis=-1, keepdims=True), LOG_EPS)
    return np.degrees(np.arccos(np.clip(np.sum(na * nb, axis=-1), -1.0, 1.0)))


def locate_anchor(pos: Sequence[float], centre: Sequence[float], r0: float, shells: Sequence[float] = SHELL_FACTORS,
                  dirs: Optional[np.ndarray] = None) -> int:
    """The anchor id of a pose: the shell nearest in log distance from the centre, then the direction cell nearest in angle."""
    dirs = fibonacci_directions() if dirs is None else dirs
    v = np.asarray(pos, np.float64) - np.asarray(centre, np.float64)
    d = float(np.linalg.norm(v))
    if d <= 0.0:
        raise ValueError("the pose sits on the centre: no direction cell")
    factors = np.log(np.asarray(shells, np.float64))
    shell = int(np.argmin(np.abs(factors - math.log(d / float(r0)))))
    cell = int(np.argmax(dirs @ (v / d)))
    return shell * DIRECTIONS + cell


# -- probe rays and the conformal bound ---------------------------------------------------------------------------------

def split_probe_rays(rays_per_bin: int, seed: int) -> Dict[str, np.ndarray]:
    """Probe rays from an anchor: rays_per_bin per azimuth bin, each direction drawn inside its own sector (uniform azimuth
    within the sector, uniform height). Also the raw normals of the view march (orthogonalised later). Training side only."""
    rng = np.random.default_rng(int(seed))
    n = BINS * int(rays_per_bin)
    bins = np.repeat(np.arange(BINS), int(rays_per_bin))
    az = (bins + rng.uniform(0.0, 1.0, n)) / BINS * 2.0 * math.pi - math.pi
    y = rng.uniform(-1.0, 1.0, n)
    rr = np.sqrt(np.maximum(0.0, 1.0 - y * y))
    dirs = np.stack([rr * np.cos(az), y, rr * np.sin(az)], axis=1)
    tilt_raw = rng.normal(size=(n, 3))
    return {"dirs": dirs, "bins": bins, "tilt_raw": tilt_raw}


def probe_poses(anchor_pos: Sequence[float], anchor_view: Sequence[float], r0: float, rays: Mapping[str, np.ndarray],
                steps: int, max_dist_r0: float, max_angle_deg: float) -> Dict[str, np.ndarray]:
    """The probe poses of one anchor. Radius march: step s moves the camera s / steps * max_dist_r0 * R0 along the ray, the view
    unchanged. View march: step s tilts the view s / steps * max_angle_deg towards a unit vector orthogonal to the anchor view,
    the position unchanged. Returns radius_pos, radius_view (rays, steps, 3); angle_pos, angle_view (rays, steps, 3); and the
    step distances (steps,) in R0 and degrees."""
    p0 = np.asarray(anchor_pos, np.float64).reshape(3)
    v0 = np.asarray(anchor_view, np.float64).reshape(3)
    v0 = v0 / np.linalg.norm(v0)
    dirs = np.asarray(rays["dirs"], np.float64)
    raw = np.asarray(rays["tilt_raw"], np.float64)
    tilt = raw - (raw @ v0)[:, None] * v0[None, :]
    tilt /= np.maximum(np.linalg.norm(tilt, axis=1, keepdims=True), LOG_EPS)
    s = np.arange(1, int(steps) + 1, dtype=np.float64)
    dist_r0 = s / steps * float(max_dist_r0)
    ang_deg = s / steps * float(max_angle_deg)
    rad_pos = p0[None, None, :] + (dist_r0[None, :, None] * float(r0)) * dirs[:, None, :]
    rad_view = np.broadcast_to(v0, rad_pos.shape).copy()
    a = np.radians(ang_deg)
    ang_view = np.cos(a)[None, :, None] * v0[None, None, :] + np.sin(a)[None, :, None] * tilt[:, None, :]
    ang_pos = np.broadcast_to(p0, ang_view.shape).copy()
    return {"radius_pos": rad_pos, "radius_view": rad_view, "angle_pos": ang_pos, "angle_view": ang_view,
            "step_dist_r0": dist_r0, "step_angle_deg": ang_deg}


def ray_first_fail(ok: np.ndarray, step_values: np.ndarray) -> np.ndarray:
    """ok (rays, steps) bool, step_values (steps,) increasing. Per ray: the largest step value before the first bad answer
    (0 when the first step is bad). A ray that is good at every step keeps the largest step (no extrapolation)."""
    good = np.asarray(ok, bool)
    if good.ndim != 2 or good.shape[1] != np.asarray(step_values).shape[0]:
        raise ValueError("ok must be (rays, steps) with one column per step value")
    steps = good.shape[1]
    first_bad = np.where(good.all(axis=1), steps, np.argmin(good, axis=1))
    vals = np.concatenate([[0.0], np.asarray(step_values, np.float64)])
    return vals[first_bad]


def conformal_rank(n: int, alpha: float = ALPHA) -> int:
    """k = ceil((n + 1)(1 - alpha)), the engine's rank (AnisotropicRadiusMap.cpp:90); a bin needs k <= n samples."""
    return int(math.ceil((n + 1.0) * (1.0 - alpha) - 1e-9))


def conformal_lower_bound(samples: Sequence[float], alpha: float = ALPHA) -> Tuple[float, bool, int, int]:
    """The engine's ConformalLowerBound (src/neural/AnisotropicRadiusMap.cpp:85) mirrored: k = ceil((n + 1)(1 - alpha) - 1e-9);
    not ok when k > n or k == 0 (bound 0); else the (n - k + 1)-th smallest sample, i.e. sorted[n - k] (0-based), clipped at 0.
    Returns (bound, ok, n, k)."""
    x = np.asarray(samples, np.float64).reshape(-1)
    n = int(x.size)
    if n == 0 or not (0.0 < alpha < 1.0):
        return 0.0, False, n, 0
    k = int(math.ceil((n + 1.0) * (1.0 - alpha) - 1e-9))
    if k > n or k == 0:
        return 0.0, False, n, k
    rank = n - k
    return float(max(0.0, np.sort(x)[rank])), True, n, k


def envelope_from_ray_samples(bins: Sequence[int], radius_samples: Sequence[float], angle_samples: Sequence[float],
                              alpha: float = ALPHA) -> Dict[str, np.ndarray]:
    """The 16-bin envelope of one anchor from its rays. Per bin: r* is the conformal lower bound of the bin's radius samples and
    beta* the conformal lower bound of its angle samples. A bin is calibrated only when both bounds are ok; otherwise r* =
    beta* = 0 and the bin is always inferred (the engine's cellsUncalibrated rule)."""
    b_arr = np.asarray(bins, np.int64)
    rs = np.asarray(radius_samples, np.float64)
    ang = np.asarray(angle_samples, np.float64)
    if not (b_arr.shape == rs.shape == ang.shape):
        raise ValueError("bins, radius and angle samples must share one shape")
    r = np.zeros(BINS)
    beta = np.zeros(BINS)
    calibrated = np.zeros(BINS, bool)
    for b in range(BINS):
        sel = b_arr == b
        if not sel.any():
            continue
        rb, ok_r, _, _ = conformal_lower_bound(rs[sel], alpha)
        ab, ok_a, _, _ = conformal_lower_bound(ang[sel], alpha)
        if ok_r and ok_a:
            r[b], beta[b], calibrated[b] = rb, ab, True
    return {"r": r, "beta": beta, "calibrated": calibrated}


def serves(env: Mapping[str, np.ndarray], dist_r0: float, angle_deg: float, bin_id: int) -> bool:
    """True when the pose lies inside its bin's envelope: calibrated, distance within r*, view angle within beta* (inclusive)."""
    b = int(bin_id)
    return bool(env["calibrated"][b] and dist_r0 <= env["r"][b] and angle_deg <= env["beta"][b])


def reuse_decision(env: Mapping[str, np.ndarray], pos: Sequence[float], view: Sequence[float], anchor_pos: Sequence[float],
           anchor_view: Sequence[float], r0: float) -> Tuple[bool, float, float]:
    """The runtime test for one pose against its anchor: (hit, distance in R0, view angle in degrees)."""
    disp = np.asarray(pos, np.float64) - np.asarray(anchor_pos, np.float64)
    dist = float(np.linalg.norm(disp)) / float(r0)
    angle = float(view_angle_deg(np.asarray(view), np.asarray(anchor_view)))
    bin_id = int(azimuth_bin(disp))
    return serves(env, dist, angle, bin_id), dist, angle


def guard_verdict(hit_rate: float, reference_constant: bool) -> Tuple[str, str]:
    """The degenerate-layer guard on the calibration poses, before any timing. Returns (status, text):
      'ok'         the rate is inside [HIT_MIN, HIT_MAX] (inclusive);
      'unearned'   the host answer is constant on the calibration paths: serving every frame is correct, so the layer may
                   serve everything; reported and marked unearned, verdict kept (owner decision);
      'incomplete' the answers vary and the layer never or always serves: no verdict."""
    if not math.isfinite(hit_rate):
        return "incomplete", "hit rate is not finite"
    if reference_constant:
        return "unearned", f"host answer constant on the calibration paths (hit rate {hit_rate:.4f}): serving every frame is correct"
    if hit_rate < HIT_MIN:
        return "incomplete", f"never serving (hit rate {hit_rate:.4f} < {HIT_MIN}) while the answers vary"
    if hit_rate > HIT_MAX:
        return "incomplete", f"always serving (hit rate {hit_rate:.4f} > {HIT_MAX}) while the answers vary"
    return "ok", ""


def prefetch_anchor(anchor_id: int, motion: Sequence[float], dirs: Optional[np.ndarray] = None) -> int:
    """The anchor next along the camera's motion: the same shell, the direction cell best aligned with the motion (a zero
    motion keeps the anchor). Reported only: the prefetch is not timed in the gate."""
    dirs = fibonacci_directions() if dirs is None else dirs
    shell, _ = divmod(int(anchor_id), DIRECTIONS)
    m = np.asarray(motion, np.float64)
    n = float(np.linalg.norm(m))
    if n <= LOG_EPS:
        return int(anchor_id)
    return shell * DIRECTIONS + int(np.argmax(dirs @ (m / n)))


# -- answers: the decode the tool applies, and its hash ----------------------------------------------------------------------

def decode_answers(mode: str, out: np.ndarray, tau: Optional[float] = None, tree: Optional[Mapping[str, np.ndarray]] = None,
                   levels: Optional[Mapping[str, Any]] = None) -> np.ndarray:
    """(N, W) uint8 answers from the network outputs (N, D). Modes: 'argmax' (W = 1, the class index), 'threshold:<tau>'
    (W = D, out >= tau), 'tree' (W = G groups: walk the tree from the root, a node with output < tau drops its subtree, a
    leaf with output >= tau keeps its group; the answer is the drawn mask, kept or not removable; batched level by level,
    levels = tree_levels(tree) may be passed to reuse it). The tool applies the same rule in C++."""
    o = np.asarray(out, np.float32)
    if o.ndim != 2:
        raise ValueError("network outputs must be (N, D)")
    if mode == "argmax":
        return np.argmax(o, axis=1).astype(np.uint8).reshape(-1, 1)
    if mode == "threshold":
        if tau is None:
            raise ValueError("threshold needs tau")
        return (o >= np.float32(tau)).astype(np.uint8)
    if mode == "tree":
        if tree is None or tau is None:
            raise ValueError("tree needs tau and the tree")
        return decode_tree_drawn(o, float(np.float32(tau)), tree, levels)
    raise ValueError(f"unknown decode mode {mode!r}")


def tree_levels(tree: Mapping[str, np.ndarray]) -> Dict[str, Any]:
    """The tree's nodes by depth from the root (node 0), with each node's parent, and the leaves with their groups. Nodes not
    reachable from the root are left out (the walk never reads them). Built once per tree; the batched decode reads it."""
    left = np.asarray(tree["left"], np.int64)
    right = np.asarray(tree["right"], np.int64)
    group = np.asarray(tree["group"], np.int64)
    n = left.shape[0]
    parent = np.full(n, -1, np.int64)
    levels: List[np.ndarray] = [np.array([0], np.int64)]
    seen = np.zeros(n, bool)
    seen[0] = True
    while True:
        cur = levels[-1]
        inner = cur[left[cur] >= 0]
        if inner.size == 0:
            break
        kids = np.concatenate([left[inner], right[inner]])
        par = np.concatenate([inner, inner])
        if seen[kids].any():
            raise ValueError("the tree file is not a tree (a node is reached twice)")
        seen[kids] = True
        parent[kids] = par
        levels.append(kids)
    reach = np.flatnonzero(seen)
    leaves = reach[left[reach] < 0]
    return {"levels": levels, "parent": parent, "leaves": leaves, "leaf_group": group[leaves]}


def decode_tree_drawn(out: np.ndarray, tau: float, tree: Mapping[str, np.ndarray],
                      levels: Optional[Mapping[str, Any]] = None) -> np.ndarray:
    """The tree decode for many poses at once (the walk of idea 100's node_core.walk_batch, level by level): a node is alive
    when it and every ancestor has output >= tau; a live leaf keeps its group. The answer is the DRAWN mask of idea 100's draw
    (viewmask_rows removes a group only when it is not kept AND removable): drawn = kept | not removable, (N, G) uint8.
    2026-11-16: the earlier answer was kept & not removable, which compared only the groups that are never removed; fixed."""
    o = np.asarray(out, np.float32)
    lv = tree_levels(tree) if levels is None else levels
    removable = np.asarray(tree["removable"], bool)
    t32 = np.float32(tau)
    alive = np.zeros(o.shape, bool)
    alive[:, 0] = o[:, 0] >= t32
    for nodes in lv["levels"][1:]:
        alive[:, nodes] = alive[:, lv["parent"][nodes]] & (o[:, nodes] >= t32)
    kept = np.zeros((o.shape[0], removable.shape[0]), bool)
    np.logical_or.at(kept.T, lv["leaf_group"], alive[:, lv["leaves"]].T)
    return (kept | ~removable[None, :]).astype(np.uint8)


def decode_tree_walk_reference(out: np.ndarray, tau: float, tree: Mapping[str, np.ndarray]) -> np.ndarray:
    """The one-pose stack walk (the tool's DecodeInto), row by row: the reference the batched decode is tested against."""
    o = np.asarray(out, np.float32)
    left, right, group = tree["left"], tree["right"], tree["group"]
    removable = np.asarray(tree["removable"], bool)
    rows = np.zeros((o.shape[0], removable.shape[0]), np.uint8)
    t32 = np.float32(tau)
    for i in range(o.shape[0]):
        stack = [0]
        while stack:
            node = stack.pop()
            if o[i, node] < t32:
                continue
            if left[node] < 0:
                rows[i, int(group[node])] = 1
            else:
                stack.append(int(left[node]))
                stack.append(int(right[node]))
    return rows | (~removable).astype(np.uint8)[None, :]


def fnv1a64(row: np.ndarray) -> int:
    """FNV-1a over the bytes of one answer row (the tool's out_hash)."""
    h = FNV_OFFSET
    for byte in np.asarray(row, np.uint8).tobytes():
        h = ((h ^ byte) * FNV_PRIME) & FNV_MASK
    return h


def mismatch_share(served: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Per probe: the share of answer cells that differ from the every-frame answer. (N, W) arrays."""
    a = np.asarray(served, np.uint8)
    b = np.asarray(reference, np.uint8)
    if a.shape != b.shape:
        raise ValueError("served and reference answers must share one shape")
    return (a != b).mean(axis=1)


# -- paths and bootstrap (random draws only in split_*) -------------------------------------------------------------------

def split_camera_paths(centre: Sequence[float], r0: float, seed: int, paths: int, frames: int, orbit_step_rad: float,
                       rotation_step_rad: float, pitch_max_deg: float) -> Dict[str, np.ndarray]:
    """Held-out or calibration free-view paths around one mesh, at the radius r0 (the host's trained shell, see the config).
    The camera orbits (azimuth step orbit_step_rad, the sign drawn per path); the elevation varies along the path as a sine
    of random amplitude (up to pitch_max_deg), period and phase, so the pitch is not fixed; the view yaws by rotation_step_rad
    per frame (the sign drawn per frame). Returns pos and view, each (paths, frames, 3)."""
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    pitch_max = math.radians(pitch_max_deg)
    pos = np.zeros((paths, frames, 3))
    view = np.zeros((paths, frames, 3))
    t = np.arange(frames, dtype=np.float64)
    for p in range(paths):
        az0 = rng.uniform(0.0, 2.0 * math.pi)
        step = orbit_step_rad * (1.0 if rng.uniform() < 0.5 else -1.0)
        amp = pitch_max * rng.uniform(0.25, 1.0)
        period = rng.uniform(0.5, 1.0) * frames
        phase = rng.uniform(0.0, 2.0 * math.pi)
        el = np.clip(amp * np.sin(2.0 * math.pi * t / period + phase), -pitch_max, pitch_max)
        signs = np.where(rng.uniform(size=frames) < 0.5, 1.0, -1.0)
        yaw = np.cumsum(rotation_step_rad * signs)
        az = az0 + step * (t + 1.0)
        pos[p] = c + r0 * np.stack([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)], axis=1)
        toward = c[None, :] - pos[p]
        toward /= np.linalg.norm(toward, axis=1, keepdims=True)
        cy, sy = np.cos(yaw), np.sin(yaw)
        view[p] = np.stack([cy * toward[:, 0] + sy * toward[:, 2], toward[:, 1], -sy * toward[:, 0] + cy * toward[:, 2]], axis=1)
    return {"pos": pos, "view": view}


def split_bootstrap_indices(n_paths: int, resamples: int, seed: int) -> np.ndarray:
    """Path ids resampled with replacement, shape (resamples, n_paths). The same ids are used for every mesh and seed."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_paths), size=(int(resamples), int(n_paths)))


# -- scoring ----------------------------------------------------------------------------------------------------------------

def _pooled_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """num, den: (meshes, seeds, paths) summed frame times. For each resample row of idx (R, P): per mesh the worst seed of the
    pooled ratio, then the median over meshes. Returns (R,)."""
    n = num[:, :, idx].sum(axis=-1)
    d = den[:, :, idx].sum(axis=-1)
    per_seed = n / np.maximum(d, LOG_EPS)
    per_mesh = per_seed.max(axis=1)
    return np.median(per_mesh, axis=0)


def arm_tensor(rows: Sequence[Mapping[str, Any]], arm: str, meshes: Sequence[str], seeds: Sequence[int],
               paths: Sequence[int]) -> np.ndarray:
    """Frame times summed per (mesh, seed, path) for one arm. Every combination must be present (a missing one is an error)."""
    mi = {m: i for i, m in enumerate(meshes)}
    si = {s: i for i, s in enumerate(seeds)}
    pi = {p: i for i, p in enumerate(paths)}
    total = np.zeros((len(meshes), len(seeds), len(paths)))
    seen = np.zeros(total.shape, bool)
    for r in rows:
        if r["arm"] != arm:
            continue
        key = (mi[r["mesh"]], si[r["seed"]], pi[r["path"]])
        total[key] += float(r["ns"])
        seen[key] = True
    if not seen.all():
        raise ValueError(f"arm {arm!r} is missing mesh x seed x path combinations")
    return total


def fidelity_share(rows: Sequence[Mapping[str, Any]], arm: str, meshes: Sequence[str], seeds: Sequence[int]) -> float:
    """The lowest, over mesh x seed, of the share of frames whose served answer equals the every-frame answer (match is 0 or 1)."""
    shares = []
    for m in meshes:
        for s in seeds:
            hits = [int(r["match"]) for r in rows if r["arm"] == arm and r["mesh"] == m and r["seed"] == s]
            if not hits:
                raise ValueError(f"no frames for arm {arm!r}, mesh {m}, seed {s}")
            shares.append(sum(hits) / len(hits))
    return float(min(shares))


def ci_from_stats(stats: np.ndarray, level: float = CI_LEVEL) -> Tuple[float, float]:
    lo, hi = np.percentile(stats, [100.0 * (1.0 - level) / 2.0, 100.0 * (1.0 + level) / 2.0])
    return float(lo), float(hi)


def network_gate(rows: Sequence[Mapping[str, Any]], network: str, meshes: Sequence[str], seeds: Sequence[int],
                 paths: Sequence[int], bootstrap_resamples: int, bootstrap_seed: int,
                 onion: str = "anchors", every: str = "every") -> Dict[str, Any]:
    """One network's gate row. The ratio is the onion arm's pooled frame time over the every-frame arm's; the CI resamples whole
    paths jointly across the meshes. Fidelity is the lowest mesh x seed share of matching frames."""
    num = arm_tensor(rows, onion, meshes, seeds, paths)
    den = arm_tensor(rows, every, meshes, seeds, paths)
    idx = split_bootstrap_indices(len(paths), bootstrap_resamples, bootstrap_seed)
    point = float(_pooled_ratio(num, den, np.arange(len(paths))[None, :])[0])
    lo, hi = ci_from_stats(_pooled_ratio(num, den, idx))
    return {"unit": network, "median_ratio_vs_every": point, "ci_lower_vs_every": lo, "ci_upper_vs_every": hi,
            "fidelity_share": fidelity_share(rows, onion, meshes, seeds)}


def aa_control(rows: Sequence[Mapping[str, Any]], meshes: Sequence[str], seeds: Sequence[int], paths: Sequence[int],
               bootstrap_resamples: int, bootstrap_seed: int, every: str = "every", every_b: str = "every_b") -> Dict[str, Any]:
    """Two identical every-frame arms: the ratio must sit within AA_RATIO_MAX of 1 with a CI half-width of at most
    AA_HALF_WIDTH_MAX. ok is False otherwise (the verdict is then INCOMPLETE, never a PASS)."""
    num = arm_tensor(rows, every_b, meshes, seeds, paths)
    den = arm_tensor(rows, every, meshes, seeds, paths)
    idx = split_bootstrap_indices(len(paths), bootstrap_resamples, bootstrap_seed)
    point = float(_pooled_ratio(num, den, np.arange(len(paths))[None, :])[0])
    lo, hi = ci_from_stats(_pooled_ratio(num, den, idx))
    half = (hi - lo) / 2.0
    return {"ratio": point, "ci_lower": lo, "ci_upper": hi, "half_width": half,
            "ok": bool(half <= AA_HALF_WIDTH_MAX and abs(point - 1.0) <= AA_RATIO_MAX)}


def unearned_reason(onion_ratio: float, cheaper_ratio: float, cheaper_fidelity: float, label: str) -> str:
    """'' unless the cheaper arm (bucket-only or fixed-interval) is at least as fast as the onion arm at equal fidelity."""
    if cheaper_fidelity >= FIDELITY_MIN and cheaper_ratio <= onion_ratio:
        return f"{label} arm at least as fast at equal fidelity ({cheaper_ratio:.4f} vs {onion_ratio:.4f})"
    return ""


def gate_rows_to_decision_input(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The rows GATE_SPEC.evaluate reads: one per network, with the three measured criteria and the unit name."""
    return [{"unit": r["unit"], "median_ratio_vs_every": r["median_ratio_vs_every"],
             "ci_upper_vs_every": r["ci_upper_vs_every"], "fidelity_share": r["fidelity_share"]} for r in rows]


# -- files the C++ tool reads, and the Python replay of its decision -----------------------------------------------------------

ENVELOPE_MAGIC = b"X131ENV2"   # layout (v2 2026-11-16: lookup constants appended): cpp/src/nosp_x131_onion_anchor.cpp, ReadEnvelope
TREE_MAGIC = b"X131TRE1"       # layout: cpp/src/nosp_x131_onion_anchor.cpp, ReadTree


def isotropic_envelope(env: Mapping[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """The one-radius, one-angle variant (anchors_iso): per anchor, the smallest r* and beta* over its calibrated bins, given to
    every bin; an anchor with no calibrated bin is uncalibrated everywhere."""
    cal = np.asarray(env["calibrated"], bool)
    r = np.asarray(env["r"], np.float64)
    beta = np.asarray(env["beta"], np.float64)
    big = np.inf
    r_min = np.where(cal, r, big).min(axis=1)
    b_min = np.where(cal, beta, big).min(axis=1)
    any_cal = cal.any(axis=1)
    r_iso = np.where(any_cal, r_min, 0.0)
    b_iso = np.where(any_cal, b_min, 0.0)
    shape = cal.shape
    return {"r": np.broadcast_to(r_iso[:, None], shape).copy(), "beta": np.broadcast_to(b_iso[:, None], shape).copy(),
            "calibrated": np.broadcast_to(any_cal[:, None], shape).copy()}


def lookup_tables(centre: Sequence[float], r0: float, shells: Sequence[float], aview: np.ndarray,
                  env: Mapping[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """The build-time constants of the per-frame lookup (2026-11-16, owner request: the lookup must cost far less than the
    inference it skips). Written into the envelope file, so the tool and the Python replay use the SAME numbers and the
    per-frame path needs only +, *, one sqrt and comparisons (no log, no division, no acos, no atan2):
      cut2[S-1]   squared world distance of the boundary between shells s and s+1 (the geometric mean of the two radii, the
                  tie point of "nearest in log distance"): (f_s * f_{s+1}) * r0 * r0; the shells must be increasing
      aunit[A,3]  the anchor views, unit length
      r2[A,16]    (r* x R0)^2, compared with the squared displacement
      cosb[A,16]  cos(beta*), compared with the cosine of the view angle (angle <= beta <=> cos >= cos beta on [0, 180])
      edges[8,2]  unit vectors at k x 22.5 degrees (k = 0..7) for the azimuth sector test (see azimuth_bin_fast)."""
    f = np.asarray(shells, np.float64).reshape(-1)
    if f.size == 0 or np.any(f <= 0.0) or np.any(np.diff(f) <= 0.0):
        raise ValueError(f"the shells must be positive and increasing, got {f.tolist()}")
    r0f = float(r0)
    cut2 = np.array([(float(f[s]) * float(f[s + 1])) * r0f * r0f for s in range(f.size - 1)], np.float64)
    av = np.asarray(aview, np.float64).reshape(-1, 3)
    norms = np.sqrt(av[:, 0] * av[:, 0] + av[:, 1] * av[:, 1] + av[:, 2] * av[:, 2])
    if np.any(norms <= 0.0):
        raise ValueError("an anchor view has zero length")
    aunit = av / norms[:, None]
    r = np.asarray(env["r"], np.float64)
    rw = r * r0f
    r2 = rw * rw
    cosb = np.cos(np.radians(np.asarray(env["beta"], np.float64)))
    k = np.arange(8, dtype=np.float64) * (2.0 * math.pi / BINS)
    edges = np.stack([np.cos(k), np.sin(k)], axis=1)
    edges[0] = (1.0, 0.0)
    return {"cut2": cut2, "aunit": aunit, "r2": r2, "cosb": cosb, "edges": edges}


def azimuth_bin_fast(x: float, z: float, edges: np.ndarray) -> int:
    """azimuth_bin without atan2: the sector of phi = angle of (-x, -z) in [0, 2 pi) (= atan2(z, x) + pi), counted against
    the sector edges with cross products. The same up to rounding on a sector edge; (0, 0) gives sector 8 as atan2(0, 0) = 0
    does. The tool's AzimuthBinFast does the same operations in the same order."""
    wx, wz = -x, -z
    if wx == 0.0 and wz == 0.0:
        return BINS // 2
    base = 0
    if not (wz > 0.0 or (wz == 0.0 and wx > 0.0)):
        wx, wz = -wx, -wz
        base = BINS // 2
    count = 0
    for k in range(1, BINS // 2):
        if float(edges[k, 0]) * wz - float(edges[k, 1]) * wx >= 0.0:
            count += 1
    return base + count


def locate_fast(p: Sequence[float], centre: Sequence[float], dirs: np.ndarray, cut2: np.ndarray) -> int:
    """The anchor of a pose with the build-time cuts: the first shell whose squared cut is >= the squared distance (else the
    outer one), then the direction of largest dot product (no division by the distance: the argmax does not change; first on
    ties). -1 at the centre. The tool's LocateFast, same operations, same order."""
    v0 = float(p[0]) - float(centre[0])
    v1 = float(p[1]) - float(centre[1])
    v2 = float(p[2]) - float(centre[2])
    d2 = v0 * v0 + v1 * v1 + v2 * v2
    if not d2 > 0.0:
        return -1
    shell = cut2.shape[0]
    for s in range(cut2.shape[0]):
        if d2 <= float(cut2[s]):
            shell = s
            break
    cell = 0
    best = -math.inf
    for k in range(DIRECTIONS):
        dot = v0 * float(dirs[k, 0]) + v1 * float(dirs[k, 1]) + v2 * float(dirs[k, 2])
        if dot > best:
            best = dot
            cell = k
    return shell * DIRECTIONS + cell


def serves_fast(a: int, p: Sequence[float], v: Sequence[float], apos: np.ndarray, tables: Mapping[str, np.ndarray],
                calibrated: np.ndarray) -> bool:
    """The envelope test with the build-time constants: calibrated bin, squared displacement <= r2, and the view cosine
    against cos(beta) (one sqrt for the view length). The tool's ServesFast, same operations, same order."""
    d0 = float(p[0]) - float(apos[a, 0])
    d1 = float(p[1]) - float(apos[a, 1])
    d2 = float(p[2]) - float(apos[a, 2])
    dist2 = d0 * d0 + d1 * d1 + d2 * d2
    b = azimuth_bin_fast(d0, d2, tables["edges"])
    if not calibrated[a, b] or not dist2 <= float(tables["r2"][a, b]):
        return False
    u = tables["aunit"]
    dot = float(v[0]) * float(u[a, 0]) + float(v[1]) * float(u[a, 1]) + float(v[2]) * float(u[a, 2])
    nv = math.sqrt(float(v[0]) * float(v[0]) + float(v[1]) * float(v[1]) + float(v[2]) * float(v[2]))
    cb = float(tables["cosb"][a, b])
    if not nv > 0.0:
        return cb <= 0.0
    return dot >= cb * nv


def pack_envelope(centre: Sequence[float], r0: float, shells: Sequence[float], dirs: np.ndarray, apos: np.ndarray,
                  aview: np.ndarray, env: Mapping[str, np.ndarray], hashes: Sequence[int]) -> bytes:
    """The envelope file the tool reads: magic "X131ENV2", u32 A, S, 32, 16; f64 centre[3], r0; f64 shells[S]; f64 dirs[32][3];
    f64 apos[A][3]; f64 aview[A][3]; f64 r[A][16]; f64 beta[A][16]; u8 cal[A][16]; u64 hash[A]; then the lookup constants
    (lookup_tables): f64 cut2[S-1]; f64 aunit[A][3]; f64 r2[A][16]; f64 cosb[A][16]; f64 edges[8][2]."""
    shells_a = np.asarray(shells, "<f8").reshape(-1)
    a = int(apos.shape[0])
    if a != shells_a.shape[0] * DIRECTIONS:
        raise ValueError("the anchor count must be shells x 32")
    t = lookup_tables(centre, r0, shells_a, aview, env)
    head = ENVELOPE_MAGIC + np.array([a, shells_a.shape[0], DIRECTIONS, BINS], "<u4").tobytes()
    body = b"".join([
        np.concatenate([np.asarray(centre, "<f8").reshape(3), np.array([float(r0)], "<f8")]).tobytes(),
        shells_a.tobytes(),
        np.asarray(dirs, "<f8").reshape(DIRECTIONS, 3).tobytes(),
        np.asarray(apos, "<f8").reshape(a, 3).tobytes(),
        np.asarray(aview, "<f8").reshape(a, 3).tobytes(),
        np.asarray(env["r"], "<f8").reshape(a, BINS).tobytes(),
        np.asarray(env["beta"], "<f8").reshape(a, BINS).tobytes(),
        np.asarray(env["calibrated"], np.uint8).reshape(a, BINS).tobytes(),
        np.asarray(hashes, "<u8").reshape(a).tobytes(),
        np.asarray(t["cut2"], "<f8").tobytes(),
        np.asarray(t["aunit"], "<f8").reshape(a, 3).tobytes(),
        np.asarray(t["r2"], "<f8").reshape(a, BINS).tobytes(),
        np.asarray(t["cosb"], "<f8").reshape(a, BINS).tobytes(),
        np.asarray(t["edges"], "<f8").reshape(8, 2).tobytes(),
    ])
    return head + body


def pack_tree(left: Sequence[int], right: Sequence[int], group: Sequence[int], removable: Sequence[bool]) -> bytes:
    """The tree file the tool reads: magic, u32 N (nodes), u32 G (groups); i32 left[N]; i32 right[N]; i32 group[N]; u8 removable[G]."""
    n = len(left)
    if not (len(right) == n and len(group) == n):
        raise ValueError("left, right and group must share one length")
    g = len(removable)
    return (TREE_MAGIC + np.array([n, g], "<u4").tobytes() + np.asarray(left, "<i4").tobytes()
            + np.asarray(right, "<i4").tobytes() + np.asarray(group, "<i4").tobytes()
            + np.asarray(removable, np.uint8).tobytes())


def replay_decisions(env: Mapping[str, Any], poses: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The Python replay of the tool's lookup and test, for a (N, 6) array of position and view. env holds centre, r0, shells,
    dirs, apos, aview, r, beta, calibrated. Returns (anchor (N,) int, hit (N,) bool); anchor is -1 at the centre.
    It uses the build-time lookup (lookup_tables, locate_fast, serves_fast), the rule the tool runs; replay_decisions_reference
    keeps the original log / acos / atan2 rule, which agrees except on a bin, shell or angle edge (tested)."""
    p = np.asarray(poses, np.float64)
    tables = lookup_tables(env["centre"], float(env["r0"]), env["shells"], env["aview"], env)
    dirs = np.asarray(env["dirs"], np.float64)
    apos = np.asarray(env["apos"], np.float64)
    cal = np.asarray(env["calibrated"], bool)
    centre = np.asarray(env["centre"], np.float64).reshape(3)
    anchor = np.full(p.shape[0], -1, np.int64)
    hit = np.zeros(p.shape[0], bool)
    for i in range(p.shape[0]):
        a = locate_fast(p[i, :3], centre, dirs, tables["cut2"])
        if a < 0:
            continue
        anchor[i] = a
        hit[i] = serves_fast(a, p[i, :3], p[i, 3:], apos, tables, cal)
    return anchor, hit


def replay_decisions_reference(env: Mapping[str, Any], poses: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The original rule (nearest shell in log distance, angle by acos, bin by atan2): the reference of the fast lookup."""
    p = np.asarray(poses, np.float64)
    anchor = np.full(p.shape[0], -1, np.int64)
    hit = np.zeros(p.shape[0], bool)
    for i in range(p.shape[0]):
        try:
            a = locate_anchor(p[i, :3], env["centre"], float(env["r0"]), env["shells"], env["dirs"])
        except ValueError:
            continue
        anchor[i] = a
        h, _, _ = reuse_decision({"r": env["r"][a], "beta": env["beta"][a], "calibrated": env["calibrated"][a]}, p[i, :3], p[i, 3:],
                         env["apos"][a], env["aview"][a], float(env["r0"]))
        hit[i] = h
    return anchor, hit


# -- the files of the GPU run-time path (2026-11-18): the network's layers, the stored answers, the CPU reference -------------

NETWORK_MAGIC = b"X131NET1"    # layout: cpp/src/nosp_x131_onion_anchor.cpp, ReadNet
ANSWERS_MAGIC = b"X131ANS1"    # the anchors' stored answers (ReadByteTable)
REFERENCE_MAGIC = b"X131REF1"  # the CPU path's every-frame answers (ReadByteTable)


def pack_network(layers: Sequence[Tuple[np.ndarray, np.ndarray]], sigmoid: bool) -> bytes:
    """The network file the tool uploads to the GPU: magic, u32 L, u32 sigmoid; u32 (in, out) per layer; then per layer
    f32 W[out][in] (row-major) and f32 b[out]. layers: [(W (out, in), b (out,))], hidden layers are ReLU."""
    if not 1 <= len(layers) <= 15:
        raise ValueError("1 to 15 layers expected")
    dims: List[int] = []
    body: List[bytes] = []
    width = None
    for w, b in layers:
        w = np.asarray(w)
        b = np.asarray(b)
        if w.ndim != 2 or b.shape != (w.shape[0],) or (width is not None and w.shape[1] != width):
            raise ValueError("layer shapes do not chain")
        width = int(w.shape[0])
        dims += [int(w.shape[1]), int(w.shape[0])]
        body += [np.ascontiguousarray(w, "<f4").tobytes(), np.ascontiguousarray(b, "<f4").tobytes()]
    return NETWORK_MAGIC + np.array([len(layers), 1 if sigmoid else 0] + dims, "<u4").tobytes() + b"".join(body)


def pack_byte_table(magic: bytes, table: np.ndarray) -> bytes:
    """A (count, width) uint8 table for the tool: magic, u32 count, u32 width, the bytes."""
    t = np.ascontiguousarray(table, np.uint8)
    if t.ndim != 2 or len(magic) != 8:
        raise ValueError("a byte table is (count, width) with an 8-byte magic")
    return magic + np.array([t.shape[0], t.shape[1]], "<u4").tobytes() + t.tobytes()


def quantiles_ns(values: Sequence[float]) -> Dict[str, float]:
    """p50 / p95 / p99 of the time per decision (nearest rank, as the tool's phases file)."""
    v = np.sort(np.asarray(list(values), np.float64))
    if v.size == 0:
        raise ValueError("no values")
    out: Dict[str, float] = {}
    for name, q in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99)):
        out[name] = float(v[min(v.size - 1, max(0, int(math.ceil(q * v.size)) - 1))])
    return out


def build_check(tool_rows: Sequence[Mapping[str, Any]], arm: str) -> Dict[str, Any]:
    """The untimed count of one arm's answers of the GPU tool against the build stages' answers (diff_vs_build = answer cells
    that differ from the --ref answer at that frame; cells = the answer's cells): frames and cells that differ, and shares.
    2026-11-18 part 2: both sides are the GPU's (the CPU path is only a sampled report, see onion_host_answers.cpu_sample_check)."""
    rows = [r for r in tool_rows if r["arm"] == arm]
    if not rows:
        raise ValueError(f"no rows for arm {arm!r}")
    diff = np.asarray([int(r["diff_vs_build"]) for r in rows], np.int64)
    cells = np.asarray([int(r["cells"]) for r in rows], np.int64)
    if (diff < 0).any():
        raise ValueError("the tool ran without the build reference (--ref)")
    return {"frames": int(diff.shape[0]), "frames_differ": int((diff > 0).sum()),
            "frames_differ_share": float((diff > 0).mean()), "cells": int(cells.sum()), "cells_differ": int(diff.sum()),
            "cells_differ_share": float(diff.sum() / max(1, int(cells.sum())))}


# -- the time estimate (2026-11-18): network rows per stage, and seconds scaled from the quick run's records -----------------

ESTIMATE_STAGES = ("anchors", "envelopes", "reference", "guard", "timing")


def stage_rows(jobs: Sequence[Mapping[str, Any]], cfg: Mapping[str, Any], frames: int, paths: int, cal_paths: int,
               repeats: int, warmup: int, inner: int, arms: int) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Per network-work stage and network: jobs, poses and network feature rows (poses x rows per pose). timing counts the
    decisions sent to the GPU: frames x arms x (rounds x inner + 1 verification), an upper bound of the network rows (a hit
    and a fixed-interval skip run no network)."""
    out: Dict[str, Dict[str, Dict[str, int]]] = {s: {} for s in ESTIMATE_STAGES}
    per_anchor = 2 * int(cfg["rays_per_bin"]) * BINS * int(cfg["probe_steps"])
    for job in jobs:
        rows = int(job["rows"])
        anchors = len(job["shells"]) * DIRECTIONS
        poses = {"anchors": anchors, "envelopes": anchors * per_anchor, "reference": int(paths) * int(frames),
                 "guard": int(cal_paths) * int(frames),
                 "timing": int(paths) * int(frames) * int(arms) * ((int(repeats) + int(warmup)) * int(inner) + 1)}
        for stage, n in poses.items():
            slot = out[stage].setdefault(job["net"], {"jobs": 0, "poses": 0, "feature_rows": 0})
            slot["jobs"] += 1
            slot["poses"] += n
            slot["feature_rows"] += n * rows
    return out


def job_rate(seconds: float, feature_rows: int, work_seconds: float) -> Dict[str, float]:
    """One recorded job as a rate: seconds per network feature row (the measured work) and the fixed seconds of the job
    (opening the host, files)."""
    if feature_rows <= 0:
        raise ValueError("a recorded job has no feature rows")
    work = min(max(float(work_seconds), 0.0), float(seconds))
    return {"per_row_s": work / float(feature_rows), "per_job_s": float(seconds) - work}


def estimate_seconds(rows: Mapping[str, Mapping[str, Mapping[str, int]]],
                     rates: Mapping[str, Mapping[str, Mapping[str, float]]]) -> Dict[str, Any]:
    """Seconds per stage and network: jobs x per_job_s + feature_rows x per_row_s, with the rate of the same stage and
    network from the quick run. None where the quick run recorded no rate (never a guess)."""
    out: Dict[str, Any] = {"stages": {}, "total_s": 0.0, "unknown": []}
    for stage, nets in rows.items():
        out["stages"][stage] = {}
        for net, n in nets.items():
            rate = rates.get(stage, {}).get(net)
            sec = None if rate is None else n["jobs"] * rate["per_job_s"] + n["feature_rows"] * rate["per_row_s"]
            out["stages"][stage][net] = dict(n, seconds=sec)
            if sec is None:
                out["unknown"].append(f"{stage}/{net}")
            else:
                out["total_s"] += sec
    return out


# -- fallback shares and the reported per-decision cost (2026-11-16, owner request; GPU path 2026-11-18) ----------------------

def cost_breakdown(rows: Sequence[Mapping[str, Any]], arm: str, every: str = "every") -> Dict[str, Any]:
    """The line reported beside the gate: per frame, the decision time of the arm (ns, the gated time), the lookup alone
    (check_ns, its own window) and the rest (the network passes, empty on a hit), against the every-frame decision time; and
    the fallback shares (hit = served the anchor's answer, miss = the network ran). rows: the timing stage's frames.csv."""
    a = [r for r in rows if r["arm"] == arm]
    e = [r for r in rows if r["arm"] == every]
    if not a or not e:
        raise ValueError(f"no frames for arm {arm!r} or {every!r}")
    n = float(len(a))
    lookup = sum(float(r["check_ns"]) for r in a) / n
    total = sum(float(r["ns"]) for r in a) / n
    every_ns = sum(float(r["ns"]) for r in e) / float(len(e))
    misses = sum(int(r["recompute"]) for r in a)
    return {"arm": arm, "frames": int(n), "lookup_ns_per_frame": lookup, "miss_inference_ns_per_frame": total - lookup,
            "total_ns_per_frame": total, "every_ns_per_frame": every_ns,
            "ratio_vs_every": total / every_ns if every_ns > 0 else float("nan"),
            "lookup_share_of_every": lookup / every_ns if every_ns > 0 else float("nan"),
            "hit_share": 1.0 - misses / n, "miss_share": misses / n, **quantiles_ns([float(r["ns"]) for r in a])}
