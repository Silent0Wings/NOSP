"""
Idea 139 (instance culling that earns its saving: a camera-cell table, or a per-instance logistic model, in place of idea 111's
per-view network inference): the gate (copied from idea 111, the owner's to confirm), the camera cell (octahedral direction x
distance shell), the table build (keep / drop / test classes per instance and cell from idea 111's network), the
leave-one-sample-out drop risk, the calibrated unsure threshold, the fallback rule, the per-instance logistic fit, the MLP
weight export for the native network arm, the binary files the C++ tool reads, the tool's CSV contract, the counted ratio and
the path shares. Numbers in, numbers out; numpy only (onnx only inside export_mlp_layers). Idea 111's core is loaded by path
for the frustum, the sphere test, the band and the guards; nothing of idea 111 is edited.
Plan: .ignore/implementation/plan_instance_culling_table.md sections 2, 3.

    GATE, GATE_SPEC, READING          idea 111's gate verbatim, its GateSpec, and this idea's reading of it (owner to confirm)
    octa_encode, octa_decode          unit direction <-> octahedral square [0, 1]^2 (no trig; the tool uses the same ops)
    shell_edges, shell_of             distance shells (in unit radii) from the training radii; -1 outside the outer edges
    camera_key                        (key = cell * S + shell, shell) of camera positions, the tool's features phase
    grid_points, cell_sample_ids      the build-time sample directions: a (2N+1)^2 half-step grid, 3 x 3 per cell
    classes_from_samples              KEEP / TEST / DROP per instance from the min / max of the samples' keep_prob
    drop_risk                         leave-one-sample-out drop risk of a cell (share of instances one sample alone saves)
    paths_for                         HIT / EMPTY / UNSURE per key from the sample counts, the risk and the threshold
    table_draw, table_reference       the table arm of one view (the fallback tests every instance) and its counts
    calibrate_unsure                  the largest risk threshold whose wrong-drop share on the calibration views meets the target
    fit_logistic, logistic_probs      per-instance logistic regression on the 5 camera features (vectorised Newton, ridge)
    logit                             probability thresholds as logits (the tool compares logits, no sigmoid)
    export_mlp_layers, mlp_logits     idea 111's ONNX network as dense layers, and its numpy forward pass (reference)
    write_table_bin, read_table_bin   the tool's table file (X139TAB1); write_logistic_bin, write_mlp_bin, and readers
    CSV_COLUMNS, parse_header, check_csv, read_tool_rows   the tool's CSV contract (PREFIX_table.csv)
    counted_ratio, path_shares, table_guard, phase_sums     the reported counted line, fallback shares, guard, phase totals
"""
from __future__ import annotations

import importlib.util
import math
import struct
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

IDEA111_CORE = _PLAYGROUND / "111_instance_culling" / "scripts" / "instance_culling_core.py"


def _load(name: str, path: Path) -> ModuleType:
    """Import another idea's file under a private name (read only; nothing is rebound)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


Q111 = _load("idea111_core", IDEA111_CORE)

# -- the gate: idea 111's sentence, copied verbatim (owner to confirm; plan section 2) ----------------------------------------

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes, each with "
        "its own instance scene (split_scene: 1024 instances placed from the mesh's own bounds, rig centre and unit radius, "
        "drawn from a per-mesh seed, so the 3 meshes of a tier are 3 different measurements), on idea 89's held-out far cap "
        "views (all of idea 96's cap_far_rows, three far shells per direction, pooled per direction before the joint CI), each "
        "mesh's network trained on idea 79's "
        "training poses, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views "
        "of the CPU time of the cull pass of the per-instance culling network (instances with keep_prob at or above tau_hi "
        "kept without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their "
        "bounding spheres; the kept transforms written) / the same sum for the baseline (a CPU bounding-sphere test of every "
        "instance against the six frustum planes; the kept transforms written) < 1, and the upper end of its 95 % bootstrap "
        "CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Only the "
        "cull pass is timed: the instanced draw lies outside the timed region and is reported only. The network's inference is "
        "timed per view and reported beside the saving (inference_ns and gap_ns); a PASS whose inference exceeds the saving is "
        "marked unearned as a saving. Per tier, a pooled A/A control (the baseline timed twice) "
        "must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also "
        "INCOMPLETE if a tier has fewer than 3 meshes, the machine is not the RTX 3080 laptop on AC power, or the network's "
        "output is degenerate (the network-must-decide guard). Image quality, correctness (instances wrongly dropped, hole "
        "share, measurable only as the frustum-level wrong-drop share here), the instances drawn and the constant and distance "
        "ablations are reported only; an ablation at least as fast as the baseline is marked unearned.")

READING = ("idea 139 keeps idea 111's gate sentence unchanged (copied 2026-11-16; the owner's to confirm). Its reading here: the "
           "per-instance culling network's keep_prob is read through a build-time camera-cell table (octahedral direction x "
           "distance shell) filled from idea 111's own networks, so the cull pass of the gated arm starts from the camera "
           "position: the cell lookup and the fallback (every instance tested when the cell is empty, unsure or out of range) "
           "are INSIDE the timed region, and the network's per-view inference is replaced by that lookup. The per-instance "
           "logistic arm, the native MLP arm, idea 111's own arm (keep_prob precomputed), the training-views-only table and "
           "the geometry-filled table are reported only")
DECLARED = ("COPIED 2026-11-16 from idea 111 (owner request: make idea 111 earn its saving); gate unchanged, the reading "
            "(the table arm is the gated learned arm, lookup inside the timed pass) is the owner's to confirm "
            "(plan_instance_culling_table.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="a CPU bounding-sphere frustum test of every instance, the kept transforms written (the usual engine technique), "
             "timed in the same rounds on the same held-out far cap views; only the cull pass is timed",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (camera-cell table arm: features + lookup + cull, fallback included) / (sphere test of every "
          "instance), CPU time only, each mesh with its own instance scene, with a percentile CI from resampling the shared "
          "cap directions jointly across the tier's meshes (10000, seed 20261109); the tier's pooled A/A control "
          "(baseline_b / baseline) is read before the gate; the counted lines of the other arms, the fallback shares, the "
          "phase times and the wrong-drop shares are reported, never gated")

# -- constants shared with the C++ tool (passed through its input files; one source of truth) --------------------------------

KEEP, TEST, DROP = 2, 1, 0
HIT, EMPTY, UNSURE, OUT = 0, 1, 2, 3
PATH_NAMES = {HIT: "hit", EMPTY: "empty", UNSURE: "unsure", OUT: "out"}
TABLE_MAGIC = b"X139TAB1"
LOGISTIC_MAGIC = b"X139LOG1"
MLP_MAGIC = b"X139MLP1"
N_FEATURES = 5


# -- the camera cell ------------------------------------------------------------------------------------------------------

def octa_encode(u: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(s, t) in [0, 1] of unit directions (n, 3), the octahedral map with z as the fold axis. The arithmetic is the tool's
    (abs, (ax + ay) + az, divisions, the fold for z < 0, sign(0) = +1), in float64, so the cell ids agree exactly."""
    u = np.asarray(u, np.float64).reshape(-1, 3)
    ax, ay, az = np.abs(u[:, 0]), np.abs(u[:, 1]), np.abs(u[:, 2])
    l1 = (ax + ay) + az
    if np.any(l1 <= 0.0):
        raise ValueError("a direction has zero length")
    px, py, pz = u[:, 0] / l1, u[:, 1] / l1, u[:, 2] / l1
    sx = np.where(px >= 0.0, 1.0, -1.0)
    sy = np.where(py >= 0.0, 1.0, -1.0)
    fx = (1.0 - np.abs(py)) * sx
    fy = (1.0 - np.abs(px)) * sy
    neg = pz < 0.0
    qx = np.where(neg, fx, px)
    qy = np.where(neg, fy, py)
    return qx * 0.5 + 0.5, qy * 0.5 + 0.5


def octa_decode(s: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Unit directions (n, 3) of octahedral coordinates (s, t) in [0, 1] (the inverse of octa_encode)."""
    x = np.asarray(s, np.float64).reshape(-1) * 2.0 - 1.0
    y = np.asarray(t, np.float64).reshape(-1) * 2.0 - 1.0
    z = 1.0 - np.abs(x) - np.abs(y)
    neg = z < 0.0
    fx = (1.0 - np.abs(y)) * np.where(x >= 0.0, 1.0, -1.0)
    fy = (1.0 - np.abs(x)) * np.where(y >= 0.0, 1.0, -1.0)
    x2, y2 = np.where(neg, fx, x), np.where(neg, fy, y)
    v = np.column_stack([x2, y2, z])
    return v / np.linalg.norm(v, axis=1)[:, None]


def cell_of(u: np.ndarray, n: int) -> np.ndarray:
    """Cell ids (row-major, i + n * j) in 0..n^2-1 of unit directions on an n x n octahedral grid."""
    s, t = octa_encode(u)
    i = np.minimum(np.floor(s * n), n - 1).astype(np.int64)
    j = np.minimum(np.floor(t * n), n - 1).astype(np.int64)
    return i + n * j


def shell_edges(radii_units: Sequence[float]) -> np.ndarray:
    """(S + 1,) shell edges in unit radii from the S distinct shell radii (ascending): geometric midpoints between shells,
    and the outer edges one half-ratio beyond the first and last shell. ValueError on fewer than 2 or unsorted radii."""
    r = np.asarray(radii_units, np.float64).reshape(-1)
    if r.size < 2 or np.any(r <= 0.0) or np.any(np.diff(r) <= 0.0):
        raise ValueError(f"shell radii must be at least 2 positive ascending values, got {r}")
    mids = np.sqrt(r[:-1] * r[1:])
    lo = r[0] / math.sqrt(r[1] / r[0])
    hi = r[-1] * math.sqrt(r[-1] / r[-2])
    return np.concatenate([[lo], mids, [hi]])


def shell_of(r_units: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """Shell ids (0..S-1) of distances in unit radii: edges[k] <= r < edges[k + 1]; -1 outside [edges[0], edges[S])."""
    r = np.asarray(r_units, np.float64).reshape(-1)
    e = np.asarray(edges, np.float64)
    k = np.searchsorted(e, r, side="right") - 1
    return np.where((k < 0) | (k >= e.size - 1), -1, k).astype(np.int64)


def distinct_radii(r_units: np.ndarray, decimals: int = 6) -> np.ndarray:
    """The distinct shell radii (ascending) of training camera distances in unit radii."""
    return np.unique(np.round(np.asarray(r_units, np.float64).reshape(-1), decimals))


def camera_key(eyes: np.ndarray, targets: np.ndarray, unit_radius: float, n: int,
               edges: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(key, shell) per camera: key = cell * S + shell, or -1 (with shell -1) when the distance is outside the shells.
    Direction = (eye - target) / |eye - target|, distance in unit radii; the same float64 ops as the tool."""
    d = np.asarray(eyes, np.float64).reshape(-1, 3) - np.asarray(targets, np.float64).reshape(-1, 3)
    r = np.sqrt((d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1]) + d[:, 2] * d[:, 2])
    if np.any(r <= 0.0):
        raise ValueError("a camera lies at its target")
    u = d / r[:, None]
    shell = shell_of(r / float(unit_radius), edges)
    s_count = np.asarray(edges).size - 1
    key = np.where(shell < 0, -1, cell_of(u, n) * s_count + shell)
    return key.astype(np.int64), shell


# -- the build-time samples -----------------------------------------------------------------------------------------------

def grid_points(n: int) -> np.ndarray:
    """(2n + 1)^2 unit directions on the half-step octahedral grid, point (a, b) at s = a / 2n, t = b / 2n, index a + (2n+1) b.
    Every cell (i, j) owns the 3 x 3 points a in 2i..2i+2, b in 2j..2j+2 (corners, edge midpoints, centre)."""
    m = 2 * int(n) + 1
    a = np.arange(m, dtype=np.float64) / (2.0 * n)
    s, t = np.meshgrid(a, a, indexing="xy")  # s varies along a (columns), t along b (rows)
    return octa_decode(s.reshape(-1), t.reshape(-1))


def cell_sample_ids(n: int) -> np.ndarray:
    """(n^2, 9) indices into grid_points(n) of the 3 x 3 samples of every cell (cell id i + n j)."""
    m = 2 * int(n) + 1
    out = np.empty((n * n, 9), np.int64)
    for j in range(n):
        for i in range(n):
            ids = [(2 * i + da) + m * (2 * j + db) for db in range(3) for da in range(3)]
            out[i + n * j] = ids
    return out


# -- classes, risk, paths -------------------------------------------------------------------------------------------------

def classes_from_samples(probs: np.ndarray, tau_lo: float, tau_hi: float) -> np.ndarray:
    """uint8 (I,) classes of one cell from its samples' keep_prob (K, I): KEEP when every sample is at or above tau_hi, DROP
    when every sample is below tau_lo, TEST otherwise (the interval rule: a class holds over the whole cell). K = 0 is TEST."""
    p = np.asarray(probs, np.float64)
    if p.ndim != 2:
        raise ValueError("probs must be (samples, instances)")
    out = np.full(p.shape[1], TEST, np.uint8)
    if p.shape[0] == 0:
        return out
    out[p.min(axis=0) >= tau_hi] = KEEP
    out[p.max(axis=0) < tau_lo] = DROP
    return out


def drop_risk(probs: np.ndarray, tau_lo: float) -> float:
    """Leave-one-sample-out drop risk of a cell: the largest share, over its samples k, of instances that only sample k keeps
    out of the drop class (p_k >= tau_lo while every other sample is below tau_lo). Such an instance is dropped by the table
    built without k, though k says it may be visible. 0 for fewer than 2 samples (no sample to leave out: see paths_for)."""
    p = np.asarray(probs, np.float64)
    if p.ndim != 2 or p.shape[0] < 2:
        return 0.0
    above = p >= tau_lo
    alone = above & (above.sum(axis=0) == 1)[None, :]
    return float(alone.sum(axis=1).max()) / float(p.shape[1])


def paths_for(counts: np.ndarray, risk: np.ndarray, threshold: float, min_samples: int = 1) -> np.ndarray:
    """uint8 path per key: EMPTY when the key has fewer than min_samples samples, UNSURE when its drop risk is above the
    threshold, HIT otherwise. EMPTY and UNSURE keys take the fallback (every instance tested exactly)."""
    c = np.asarray(counts, np.int64)
    r = np.asarray(risk, np.float64)
    out = np.full(c.shape, HIT, np.uint8)
    out[r > threshold] = UNSURE
    out[c < int(min_samples)] = EMPTY
    return out


def table_draw(classes: np.ndarray, path: int, planes: np.ndarray, centres: np.ndarray,
               radii: np.ndarray) -> Tuple[np.ndarray, int]:
    """(drawn bool (I,), tests run) of the table arm on one view: on a HIT, KEEP drawn, DROP not, TEST by the sphere test; on
    any other path (EMPTY, UNSURE, OUT) the fallback tests every instance exactly (the baseline's rule)."""
    centres = np.asarray(centres, np.float64)
    radii = np.asarray(radii, np.float64)
    if int(path) != HIT:
        return Q111.sphere_visible(planes, centres, radii), int(centres.shape[0])
    cls = np.asarray(classes)
    test = cls == TEST
    drawn = cls == KEEP
    if np.any(test):
        drawn = drawn.copy()
        drawn[test] = Q111.sphere_visible(planes, centres[test], radii[test])
    return drawn, int(np.count_nonzero(test))


def table_reference(table: Mapping[str, np.ndarray], keys: np.ndarray, planes_all: Sequence[np.ndarray],
                    centres: np.ndarray, radii: np.ndarray) -> Dict[str, np.ndarray]:
    """Per view: path, drawn count, tests, visible count, wrong drops (visible but not drawn) of the table arm."""
    v = len(planes_all)
    path = np.zeros(v, np.int64)
    drawn_n = np.zeros(v, np.int64)
    tests = np.zeros(v, np.int64)
    vis_n = np.zeros(v, np.int64)
    wrong = np.zeros(v, np.int64)
    for k in range(v):
        key = int(keys[k])
        p = OUT if key < 0 else int(table["paths"][key])
        cls = table["classes"][key] if key >= 0 else None
        drawn, t = table_draw(cls, p, planes_all[k], centres, radii)
        visible = Q111.sphere_visible(planes_all[k], centres, radii)
        path[k], drawn_n[k], tests[k] = p, int(drawn.sum()), t
        vis_n[k], wrong[k] = int(visible.sum()), int(np.count_nonzero(visible & ~drawn))
    return {"path": path, "drawn": drawn_n, "tests": tests, "visible": vis_n, "wrong": wrong}


def wrong_share_at(classes: np.ndarray, paths: np.ndarray, keys: np.ndarray, visible: np.ndarray) -> float:
    """Share of visible instances the table arm drops on views given by their keys and visible masks (V, I). A view on a
    non-HIT path (or key -1) is tested exactly and drops no visible instance."""
    vis = np.asarray(visible, bool)
    total = int(vis.sum())
    if total == 0:
        return 0.0
    wrong = 0
    for k, key in enumerate(np.asarray(keys, np.int64)):
        if key < 0 or int(paths[key]) != HIT:
            continue
        wrong += int(np.count_nonzero(vis[k] & (classes[key] == DROP)))
    return wrong / total


def calibrate_unsure(classes: np.ndarray, counts: np.ndarray, risk: np.ndarray, keys: np.ndarray, visible: np.ndarray,
                     target: float, min_samples: int = 1) -> Tuple[float, float]:
    """(threshold, wrong-drop share at it) on the calibration views: the largest risk threshold (fewest UNSURE keys) at which
    the table's wrong-drop share on those views is at most `target`. Candidates are the distinct risks (descending) and -1
    (every key UNSURE, wrong-drop share 0, so a threshold always exists). Monotone: lowering the threshold only turns HIT
    keys into fallbacks, which drop nothing."""
    r = np.asarray(risk, np.float64)
    candidates = list(np.unique(r)[::-1]) + [-1.0]
    for thr in candidates:
        paths = paths_for(counts, r, float(thr), min_samples)
        share = wrong_share_at(classes, paths, keys, visible)
        if share <= target:
            return float(thr), float(share)
    return -1.0, 0.0  # unreachable: -1 makes every key a fallback


def build_table(sample_probs: Sequence[np.ndarray], tau_lo: float, tau_hi: float) -> Dict[str, np.ndarray]:
    """Classes (keys, I) uint8, sample counts (keys,) and drop risks (keys,) from one (K_k, I) sample array per key."""
    keys = len(sample_probs)
    if keys == 0:
        raise ValueError("no keys")
    inst = int(np.asarray(sample_probs[0]).shape[1])
    classes = np.empty((keys, inst), np.uint8)
    counts = np.zeros(keys, np.int64)
    risk = np.zeros(keys, np.float64)
    for k, p in enumerate(sample_probs):
        p = np.asarray(p, np.float64).reshape(-1, inst)
        classes[k] = classes_from_samples(p, tau_lo, tau_hi)
        counts[k] = p.shape[0]
        risk[k] = drop_risk(p, tau_lo)
    return {"classes": classes, "counts": counts, "risk": risk}


def key_samples(grid_probs: Optional[np.ndarray], cell_ids: np.ndarray, shells: int,
                extra_keys: Optional[np.ndarray] = None, extra_probs: Optional[np.ndarray] = None) -> List[np.ndarray]:
    """One (K_k, I) sample array per key (key = cell * S + shell): the cell's 3 x 3 grid samples at that shell (grid_probs
    (S, M, I), rows of grid_points; None leaves them out) plus the extra rows (e.g. the training views) whose key is k."""
    cells = int(np.asarray(cell_ids).shape[0])
    if grid_probs is None and extra_probs is None:
        raise ValueError("no samples at all")
    inst = int((grid_probs if grid_probs is not None else extra_probs).shape[-1])
    ek = np.asarray(extra_keys if extra_keys is not None else np.zeros(0), np.int64)
    ep = np.asarray(extra_probs if extra_probs is not None else np.zeros((0, inst)), np.float32)
    order = np.argsort(ek, kind="stable")
    ek_sorted = ek[order]
    out: List[np.ndarray] = []
    for c in range(cells):
        for s in range(int(shells)):
            key = c * int(shells) + s
            lo, hi = np.searchsorted(ek_sorted, key, "left"), np.searchsorted(ek_sorted, key, "right")
            parts = [ep[order[lo:hi]]]
            if grid_probs is not None:
                parts.insert(0, np.asarray(grid_probs[s][cell_ids[c]], np.float32))
            out.append(np.concatenate(parts, axis=0) if len(parts) > 1 else parts[0])
    return out


def class_shares(classes: np.ndarray, paths: np.ndarray) -> Dict[str, float]:
    """Mean KEEP / TEST / DROP shares over the HIT keys (reported: how much the table decides alone)."""
    hit = np.asarray(paths) == HIT
    if not hit.any():
        return {"keep": 0.0, "test": 1.0, "drop": 0.0, "hit_keys": 0.0}
    c = np.asarray(classes)[hit]
    return {"keep": float((c == KEEP).mean()), "test": float((c == TEST).mean()), "drop": float((c == DROP).mean()),
            "hit_keys": float(hit.mean())}


# -- the per-instance logistic arm ---------------------------------------------------------------------------------------

def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(0.5 * z))


def fit_logistic(features: np.ndarray, targets: np.ndarray, ridge: float = 1e-2, iters: int = 40,
                 tol: float = 1e-8) -> Dict[str, Any]:
    """Per-instance logistic regressions on shared features, all at once: W (I, F) float64 minimising the mean binary
    cross-entropy plus ridge / 2 |w|^2 per instance, by Newton steps (the Hessian of each instance is F x F). Deterministic
    (no random draw). targets (P, I) in {0, 1}. Returns {"W", "iters", "max_step"}."""
    x = np.asarray(features, np.float64)
    y = np.asarray(targets, np.float64)
    if x.ndim != 2 or y.ndim != 2 or x.shape[0] != y.shape[0] or x.shape[0] < 2:
        raise ValueError(f"features {x.shape} and targets {y.shape} must be (P, F) and (P, I), P >= 2")
    p_count, f_count = x.shape
    inst = y.shape[1]
    w = np.zeros((inst, f_count))
    eye = np.eye(f_count)
    step_max, it = float("inf"), 0
    for it in range(1, int(iters) + 1):
        prob = _sigmoid(x @ w.T)  # (P, I)
        grad = (prob - y).T @ x / p_count + ridge * w  # (I, F)
        weight = prob * (1.0 - prob) / p_count  # (P, I)
        hess = np.empty((inst, f_count, f_count))
        for f in range(f_count):
            for g in range(f, f_count):
                hess[:, f, g] = hess[:, g, f] = weight.T @ (x[:, f] * x[:, g])
        hess += ridge * eye[None, :, :]
        step = np.linalg.solve(hess, grad[:, :, None])[:, :, 0]
        w -= step
        step_max = float(np.abs(step).max())
        if step_max < tol:
            break
    return {"W": w, "iters": int(it), "max_step": step_max}


def logistic_probs(features: np.ndarray, w: np.ndarray) -> np.ndarray:
    """(P, I) keep probabilities of the logistic arm (float64 reference)."""
    return _sigmoid(np.asarray(features, np.float64) @ np.asarray(w, np.float64).T)


def logistic_logits_f32(features: np.ndarray, w: np.ndarray) -> np.ndarray:
    """(P, I) float32 logits in the tool's order (sum over f of w[i, f] * x[f], f ascending, float32)."""
    x = np.asarray(features, np.float32)
    wf = np.asarray(w, np.float32)
    z = np.zeros((x.shape[0], wf.shape[0]), np.float32)
    for f in range(wf.shape[1]):
        z = (z + wf[:, f][None, :] * x[:, f][:, None]).astype(np.float32)
    return z


def logit(p: float) -> float:
    """log(p / (1 - p)); -inf at p <= 0 and +inf at p >= 1 (a threshold the tool compares logits against)."""
    p = float(p)
    if p <= 0.0:
        return float("-inf")
    if p >= 1.0:
        return float("inf")
    return math.log(p / (1.0 - p))


def logit_split(z: np.ndarray, zlo: float, zhi: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(keep, drop, test) of logits against logit thresholds: z >= zhi kept, z < zlo dropped, the rest tested."""
    z = np.asarray(z, np.float64)
    keep = z >= zhi
    drop = (z < zlo) & ~keep
    return keep, drop, ~(keep | drop)


# -- the native network arm (idea 111's MLP, exported) --------------------------------------------------------------------

def export_mlp_layers(onnx_path: Any) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Dense layers [(W (out, in), b (out,)), ...] of idea 111's exported network (Gemm, ReLU, ..., Gemm, Sigmoid), read
    from the ONNX initializers in graph order. ValueError when the graph is not that chain."""
    import onnx  # inside the function: the core imports with numpy alone
    from onnx import numpy_helper

    model = onnx.load(str(onnx_path))
    init = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
    ops = [n.op_type for n in model.graph.node]
    if not ops or ops[-1] != "Sigmoid" or ops[0] != "Gemm":
        raise ValueError(f"{onnx_path}: expected Gemm ... Sigmoid, got {ops}")
    layers: List[Tuple[np.ndarray, np.ndarray]] = []
    for node in model.graph.node:
        if node.op_type == "Gemm":
            attrs = {a.name: onnx.helper.get_attribute_value(a) for a in node.attribute}
            if int(attrs.get("transB", 0)) != 1 or float(attrs.get("alpha", 1.0)) != 1.0 or float(attrs.get("beta", 1.0)) != 1.0:
                raise ValueError(f"{onnx_path}: a Gemm is not y = x W^T + b")
            layers.append((np.asarray(init[node.input[1]], np.float32), np.asarray(init[node.input[2]], np.float32)))
        elif node.op_type not in ("Relu", "Sigmoid"):
            raise ValueError(f"{onnx_path}: unexpected op {node.op_type}")
    return layers


def mlp_logits(features: np.ndarray, layers: Sequence[Tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """(P, out) logits of the dense chain with ReLU between layers (no sigmoid), float32 (reference)."""
    h = np.asarray(features, np.float32)
    for k, (w, b) in enumerate(layers):
        h = (h @ np.asarray(w, np.float32).T + np.asarray(b, np.float32)).astype(np.float32)
        if k < len(layers) - 1:
            h = np.maximum(h, 0.0)
    return h


def mlp_macs(layers: Sequence[Tuple[np.ndarray, np.ndarray]]) -> int:
    """Multiply-adds per view of the dense chain."""
    return int(sum(int(np.asarray(w).size) for w, _b in layers))


# -- binary files read by the tool (little-endian) ------------------------------------------------------------------------

def write_table_bin(path: Any, n: int, edges: np.ndarray, classes: np.ndarray, paths: np.ndarray) -> Path:
    """X139TAB1: int32 n, S, I; float64 edges (S + 1) in unit radii; uint8 path per key (n^2 S); then CSR lists:
    uint32 keep_offsets (keys + 1), uint32 test_offsets (keys + 1), uint16 keep ids, uint16 test ids (ascending per key).
    Keys = cell * S + shell. A non-HIT key keeps empty lists (the fallback ignores them)."""
    edges = np.asarray(edges, np.float64)
    s_count = edges.size - 1
    cls = np.asarray(classes, np.uint8)
    pth = np.asarray(paths, np.uint8)
    keys = n * n * s_count
    if cls.shape[0] != keys or pth.shape != (keys,):
        raise ValueError(f"classes {cls.shape} / paths {pth.shape} do not match {keys} keys")
    inst = cls.shape[1]
    if inst > 65535:
        raise ValueError("uint16 ids need at most 65535 instances")
    keep_ids: List[np.ndarray] = []
    test_ids: List[np.ndarray] = []
    for k in range(keys):
        if pth[k] == HIT:
            keep_ids.append(np.flatnonzero(cls[k] == KEEP).astype(np.uint16))
            test_ids.append(np.flatnonzero(cls[k] == TEST).astype(np.uint16))
        else:
            keep_ids.append(np.zeros(0, np.uint16))
            test_ids.append(np.zeros(0, np.uint16))
    keep_off = np.concatenate([[0], np.cumsum([a.size for a in keep_ids])]).astype(np.uint32)
    test_off = np.concatenate([[0], np.cumsum([a.size for a in test_ids])]).astype(np.uint32)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        fh.write(TABLE_MAGIC)
        fh.write(struct.pack("<iii", int(n), int(s_count), int(inst)))
        fh.write(edges.astype("<f8").tobytes())
        fh.write(pth.tobytes())
        fh.write(keep_off.astype("<u4").tobytes())
        fh.write(test_off.astype("<u4").tobytes())
        fh.write(np.concatenate(keep_ids + [np.zeros(0, np.uint16)]).astype("<u2").tobytes())
        fh.write(np.concatenate(test_ids + [np.zeros(0, np.uint16)]).astype("<u2").tobytes())
    return out


def read_table_bin(path: Any) -> Dict[str, Any]:
    """The inverse of write_table_bin: n, S, I, edges, paths, and classes rebuilt (non-HIT keys read back as TEST)."""
    raw = Path(path).read_bytes()
    if raw[:8] != TABLE_MAGIC:
        raise ValueError(f"{path}: not an X139TAB1 file")
    n, s_count, inst = struct.unpack_from("<iii", raw, 8)
    pos = 20
    edges = np.frombuffer(raw, "<f8", s_count + 1, pos).copy()
    pos += 8 * (s_count + 1)
    keys = n * n * s_count
    paths = np.frombuffer(raw, np.uint8, keys, pos).copy()
    pos += keys
    keep_off = np.frombuffer(raw, "<u4", keys + 1, pos).astype(np.int64)
    pos += 4 * (keys + 1)
    test_off = np.frombuffer(raw, "<u4", keys + 1, pos).astype(np.int64)
    pos += 4 * (keys + 1)
    keep_ids = np.frombuffer(raw, "<u2", int(keep_off[-1]), pos).astype(np.int64)
    pos += 2 * int(keep_off[-1])
    test_ids = np.frombuffer(raw, "<u2", int(test_off[-1]), pos).astype(np.int64)
    pos += 2 * int(test_off[-1])
    if pos != len(raw):
        raise ValueError(f"{path}: {len(raw) - pos} trailing bytes")
    classes = np.full((keys, inst), DROP, np.uint8)
    for k in range(keys):
        if paths[k] != HIT:
            classes[k] = TEST
            continue
        classes[k, keep_ids[keep_off[k]:keep_off[k + 1]]] = KEEP
        classes[k, test_ids[test_off[k]:test_off[k + 1]]] = TEST
    return {"n": n, "shells": s_count, "instances": inst, "edges": edges, "paths": paths, "classes": classes}


def write_logistic_bin(path: Any, w: np.ndarray, zlo: float, zhi: float) -> Path:
    """X139LOG1: int32 I, F; float32 W as F rows of I (structure of arrays, so the tool's loop over instances vectorises);
    float32 zlo, zhi (logit thresholds)."""
    wf = np.asarray(w, np.float32)
    inst, f_count = wf.shape
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        fh.write(LOGISTIC_MAGIC)
        fh.write(struct.pack("<ii", int(inst), int(f_count)))
        fh.write(np.ascontiguousarray(wf.T).astype("<f4").tobytes())
        fh.write(struct.pack("<ff", float(zlo), float(zhi)))
    return out


def read_logistic_bin(path: Any) -> Dict[str, Any]:
    raw = Path(path).read_bytes()
    if raw[:8] != LOGISTIC_MAGIC:
        raise ValueError(f"{path}: not an X139LOG1 file")
    inst, f_count = struct.unpack_from("<ii", raw, 8)
    w = np.frombuffer(raw, "<f4", inst * f_count, 16).reshape(f_count, inst).T.copy()
    zlo, zhi = struct.unpack_from("<ff", raw, 16 + 4 * inst * f_count)
    if 16 + 4 * inst * f_count + 8 != len(raw):
        raise ValueError(f"{path}: wrong size")
    return {"W": w, "zlo": zlo, "zhi": zhi}


def write_mlp_bin(path: Any, layers: Sequence[Tuple[np.ndarray, np.ndarray]], zlo: float, zhi: float) -> Path:
    """X139MLP1: int32 L; int32 dims (L + 1); per layer float32 W^T (in rows of out: the tool's axpy layout) then b (out);
    float32 zlo, zhi (logit thresholds of idea 111's band)."""
    dims = [int(np.asarray(layers[0][0]).shape[1])] + [int(np.asarray(w).shape[0]) for w, _b in layers]
    for k, (w, b) in enumerate(layers):
        if np.asarray(w).shape != (dims[k + 1], dims[k]) or np.asarray(b).shape != (dims[k + 1],):
            raise ValueError(f"layer {k} has W {np.asarray(w).shape} b {np.asarray(b).shape}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        fh.write(MLP_MAGIC)
        fh.write(struct.pack("<i", len(layers)))
        fh.write(np.asarray(dims, "<i4").tobytes())
        for w, b in layers:
            fh.write(np.ascontiguousarray(np.asarray(w, np.float32).T).astype("<f4").tobytes())
            fh.write(np.asarray(b, "<f4").tobytes())
        fh.write(struct.pack("<ff", float(zlo), float(zhi)))
    return out


def read_mlp_bin(path: Any) -> Dict[str, Any]:
    raw = Path(path).read_bytes()
    if raw[:8] != MLP_MAGIC:
        raise ValueError(f"{path}: not an X139MLP1 file")
    (count,) = struct.unpack_from("<i", raw, 8)
    dims = list(np.frombuffer(raw, "<i4", count + 1, 12))
    pos = 12 + 4 * (count + 1)
    layers = []
    for k in range(count):
        wt = np.frombuffer(raw, "<f4", dims[k] * dims[k + 1], pos).reshape(dims[k], dims[k + 1])
        pos += 4 * dims[k] * dims[k + 1]
        b = np.frombuffer(raw, "<f4", dims[k + 1], pos)
        pos += 4 * dims[k + 1]
        layers.append((wt.T.copy(), b.copy()))
    zlo, zhi = struct.unpack_from("<ff", raw, pos)
    if pos + 8 != len(raw):
        raise ValueError(f"{path}: wrong size")
    return {"layers": layers, "zlo": zlo, "zhi": zhi, "dims": [int(d) for d in dims]}


# -- the tool's CSV contract (PREFIX_table.csv) ---------------------------------------------------------------------------

CSV_COLUMNS = ("view", "arm", "instances_drawn", "tests_run", "path", "key", "cull_ns_median", "cull_ns_min",
               "features_ns", "lookup_ns", "infer_ns", "traverse_ns")
HEADER_KEYS = ("ac_power", "cpu", "order_seed", "warmup", "repeats", "batch", "profile_batch", "profile_repeats", "threads",
               "near", "far", "aspect", "instances", "views", "unit_radius")
PHASE_COLUMNS = ("features_ns", "lookup_ns", "infer_ns", "traverse_ns")
PATH_TOKENS = ("hit", "empty", "unsure", "out", "none")


def parse_header(line: str) -> Dict[str, str]:
    """The tool's first line, '# key=value ...', as a dict. ValueError when a key is missing."""
    if not line.startswith("#"):
        raise ValueError("the tool's CSV must start with a '#' header line")
    out: Dict[str, str] = {}
    for tok in line[1:].split():
        if "=" not in tok:
            raise ValueError(f"header token {tok!r} is not key=value")
        k, v = tok.split("=", 1)
        out[k] = v
    missing = [k for k in HEADER_KEYS if k not in out]
    if missing:
        raise ValueError(f"header lacks {missing}")
    return out


def check_csv(header: Sequence[str], rows: Sequence[Mapping[str, str]], instances: Optional[int] = None) -> None:
    """ValueError unless the columns are CSV_COLUMNS, the timed values are finite and positive (min <= median), the phase
    times finite and non-negative, the counts within 0..instances, the path a known token, and the baseline arms (and every
    fallback view) test every instance."""
    if tuple(header) != CSV_COLUMNS:
        raise ValueError(f"header {tuple(header)} is not {CSV_COLUMNS}")
    for r in rows:
        where = f"view {r['view']} arm {r['arm']}"
        med, mn = float(r["cull_ns_median"]), float(r["cull_ns_min"])
        if not (np.isfinite(med) and np.isfinite(mn)) or med <= 0.0 or mn <= 0.0:
            raise ValueError(f"cull time not positive in {where}")
        if mn > med:
            raise ValueError(f"cull_ns_min above the median in {where}")
        for col in PHASE_COLUMNS:
            v = float(r[col])
            if not np.isfinite(v) or v < 0.0:
                raise ValueError(f"{col} is {v} in {where}")
        if r["path"] not in PATH_TOKENS:
            raise ValueError(f"unknown path {r['path']!r} in {where}")
        drawn, tests = int(r["instances_drawn"]), int(r["tests_run"])
        if drawn < 0 or tests < 0:
            raise ValueError(f"negative count in {where}")
        if instances is not None:
            if drawn > instances or tests > instances:
                raise ValueError(f"count above {instances} in {where}")
            exact = r["arm"].startswith("baseline") or r["path"] in ("empty", "unsure", "out")
            if exact and tests != instances:
                raise ValueError(f"{where} is an exact pass but tested {tests} of {instances}")


def read_tool_rows(text: str, instances: Optional[int] = None) -> Tuple[Dict[str, str], Dict[str, Dict[str, np.ndarray]], int]:
    """(header, arm -> per-view arrays, views) of the tool's CSV text. Arrays: drawn, tests, key, median, min, the four
    phase columns, and path (int codes; 'none' is -1). ValueError unless the view ids are 0..V-1 for every arm."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header = parse_header(lines[0])
    cols = tuple(lines[1].split(","))
    rows = [dict(zip(cols, ln.split(","))) for ln in lines[2:]]
    check_csv(cols, rows, instances)
    views = sorted({int(r["view"]) for r in rows})
    if views != list(range(len(views))):
        raise ValueError("view ids are not 0..V-1")
    n = len(views)
    code = {"hit": HIT, "empty": EMPTY, "unsure": UNSURE, "out": OUT, "none": -1}
    arms: Dict[str, Dict[str, np.ndarray]] = {}
    for r in rows:
        a = arms.setdefault(r["arm"], {"drawn": np.full(n, -1, np.int64), "tests": np.zeros(n, np.int64),
                                       "key": np.zeros(n, np.int64), "path": np.zeros(n, np.int64),
                                       "median": np.zeros(n), "min": np.zeros(n),
                                       **{c: np.zeros(n) for c in PHASE_COLUMNS}})
        v = int(r["view"])
        a["drawn"][v] = int(r["instances_drawn"])
        a["tests"][v] = int(r["tests_run"])
        a["key"][v] = int(r["key"])
        a["path"][v] = code[r["path"]]
        a["median"][v] = float(r["cull_ns_median"])
        a["min"][v] = float(r["cull_ns_min"])
        for c in PHASE_COLUMNS:
            a[c][v] = float(r[c])
    for name, a in arms.items():
        if np.any(a["drawn"] < 0):
            raise ValueError(f"arm {name} lacks a view")
    return header, arms, n


# -- reported values ------------------------------------------------------------------------------------------------------

def counted_ratio(arm_ns: Sequence[float], baseline_ns: Sequence[float], extra_ns: float = 0.0) -> float:
    """(sum of the arm's per-view time + extra_ns) / (sum of the baseline's): the counted line, e.g. lookup + cull vs the
    baseline cull, or Python inference (extra_ns, summed over the views) + cull. NaN when the baseline sum is not positive."""
    a = float(np.sum(np.asarray(arm_ns, np.float64))) + float(extra_ns)
    b = float(np.sum(np.asarray(baseline_ns, np.float64)))
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0.0:
        return float("nan")
    return a / b


def path_shares(paths: Sequence[int]) -> Dict[str, float]:
    """Share of views per path (hit, empty, unsure, out); the fallback share is 1 - hit."""
    p = np.asarray(paths, np.int64)
    n = max(int(p.size), 1)
    out = {name: float(np.count_nonzero(p == code)) / n for code, name in PATH_NAMES.items()}
    out["fallback"] = 1.0 - out["hit"]
    return out


def phase_sums(arm: Mapping[str, np.ndarray]) -> Dict[str, float]:
    """Per-arm sums over the views of the four phase columns, their total, and the timed total (cull_ns_median)."""
    out = {c: float(np.sum(arm[c])) for c in PHASE_COLUMNS}
    out["phase_total_ns"] = float(sum(out[c] for c in PHASE_COLUMNS))
    out["timed_total_ns"] = float(np.sum(arm["median"]))
    return out


def table_guard(paths: Sequence[int], drawn: Sequence[int], tests: Sequence[int], instances: int, tau_lo: float,
                tau_hi: float) -> List[str]:
    """Reasons the table arm made no real decision (idea 111's network-must-decide guard, read through the table): the band
    collapsed; every view takes the fallback (the table never answers); every instance is tested on every view; no instance
    is tested on any view; it keeps or drops everything on every view."""
    reasons: List[str] = []
    if tau_lo >= tau_hi:
        reasons.append(f"band collapsed (tau_lo {tau_lo} >= tau_hi {tau_hi})")
    p = np.asarray(paths, np.int64)
    if p.size and np.all(p != HIT):
        reasons.append("every view takes the fallback (the table never answers)")
    t = np.asarray(tests, np.int64)
    d = np.asarray(drawn, np.int64)
    if np.all(t == instances):
        reasons.append("every instance is tested on every view (no decision)")
    if np.all(t == 0):
        reasons.append("no instance is tested on any view")
    if np.all((d == 0) | (d == instances)):
        reasons.append("it keeps or drops everything on every view")
    return reasons
