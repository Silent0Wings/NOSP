"""
Idea 109 (shadow-caster culling learned from the light view): the gate sentence, its note, its GateSpec, the synthetic
light poses (on the mesh's own bounding radius R), the light features, the threshold rule, the mask rows, the guards (network
must decide, baseline does work), the two ablations calibrated to the hole budget, a numpy copy of the baseline's frustum
test, and the readers of idea 95's groups.csv and of the tool's CSV. Numbers in, numbers out; numpy only, no import of
another idea (the walk is passed in by the flow, as idea 100's walk_batch).
Plan: .ignore/implementation/plan_shadow_caster_culling.md sections 2, 3.2 to 3.7.

    GATE, DECLARED, GATE_SPEC       the redesigned gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_light_poses               the deterministic synthetic light poses (plan 3.2), one row per pose
    light_features                  the 5 network inputs per light pose (plan 3.4)
    choose_threshold                the largest tau whose walk drops at most `budget` of the visible groups (plan 3.4)
    shadow_mask_rows                the (views, G) uint8 rows the draw reads, 1 = drawn into the shadow map (plan 3.5)
    degenerate_reasons              the network-must-decide guard: why a network's kept set decides nothing (BLOCKED)
    baseline_reasons                the baseline-does-work guard: the light-frustum culling must remove groups (BLOCKED)
    shell_keep_limit                the baseline guard's keep limit per shell (0.90, loosened per shell by config, owner item 40e)
    box_meets_frustum, frustum_keep_mask   numpy copy of the tool's light-frustum test (plan 3.6), used by the tests
    smallest_budget_k               the smallest k whose drop share is within the hole budget (ablation calibration)
    constant_masks, distance_masks  the two ablations, the same k groups per view (plan 3.5), reported only
    read_shadow_csv, header_problems, renderer_problem   the tool's CSV and its header, read and checked here
    read_groups_csv, read_group_counts, group_count_problems   idea 95's groups.csv and the tool's group counts
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. REDESIGNED 2026-11-13 (owner round 51 item 5): [ambigious] [need revision].
# One string, split across literals only for line length.
GATE = ("for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the "
        "held-out light poses (split_light_poses, seed 20261114, distance shells 1.25 and 1.75 times the mesh's bounding radius "
        "R about its rig centre, field of view 30 degrees, so the light frustum covers part of the mesh), taking each mesh's "
        "worst of 3 seeds: the median over the tier's meshes of the pooled sum over light poses of the GPU time of the "
        "shadow-map pass drawing the learned kept mesh (its kept groups from the shadow-caster network at the light pose) / "
        "the same pass drawing the light-frustum culled mesh (every group's box tested exactly against the light's view "
        "frustum at the pose, the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI "
        "over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A run "
        "is BLOCKED, never a verdict, when on any mesh and seed the network keeps every group, keeps none, keeps the same "
        "groups on every view, keeps exactly the light-frustum groups, or when the light-frustum culling keeps more than 90 % on any shell "
        "of the groups. A PASS is unearned, and recorded with the PASS verdict kept, when a calibrated ablation (the constant or the distance "
        "rule, each calibrated inside the light frustum to the hole budget) is at least as fast as the network. Per tier, a pooled A/A control (two separate "
        "uploads of the full mesh, drawn in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within "
        "0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict "
        "is INCOMPLETE, recorded BLOCKED. The calibrated constant and distance ablations and the light-visible groups the "
        "network drops (holes) are reported only, never a "
        "reason to stop the run.")
DECLARED = ("Gate REDESIGNED 2026-11-13 by the main session per owner round 51 item 5, tagged [ambigious] [need revision] "
            "for the owner (plan_shadow_caster_culling.md section 2)")

UNITS_EXPECTED = 3
BASELINE_MAX_KEEP = 0.9        # the light-frustum culling must remove at least 10 % of the groups (it does real work)
DEGENERATE_STD = 1e-6          # a network output whose spread over views is below this is "the same on every view"

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_lightfrustum", "<", 1.0), Criterion("ci_upper_vs_lightfrustum", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact light-frustum culling of every group's box at the light pose, field of view 30 degrees (arm "
             "lightfrustum, drawn in the same rounds on the same light poses)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (shadow-caster network kept mesh) / (exact light-frustum kept mesh), with a percentile CI from "
          "resampling the shared light direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the tier's pooled A/A control (full_b / full, the same statistic) is read before the gate; the calibrated "
          "ablations (constant, distance) are compared with the network, and a PASS whose ablation is at least as fast is "
          "recorded as unearned; the walk's nodes tested, the inference time, the kept groups and the hole shares are "
          "reported, never gated")


# -- synthetic light poses (plan 3.2) ----------------------------------------------------------------------------------

def _rotation(rng: np.random.Generator) -> np.ndarray:
    """A uniform random rotation (QR of a Gaussian matrix, sign fixed so the result is a proper rotation)."""
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def split_light_poses(rig_centre: Sequence[float], unit_radius: float, shells: Sequence[float], directions: int,
                      seed: int, split: str) -> List[Dict[str, Any]]:
    """Deterministic synthetic light poses: `directions` points on a golden-spiral sphere (no random draw), rotated once by a
    rotation from numpy's default_rng(seed); each direction at each shell (shell x unit_radius from the rig centre), where
    unit_radius is the mesh's bounding radius R (plan 3.2). Row order: shell-major, then direction. Every row: pose, split,
    shell, direction_id, x, y, z (the light position; the light aims at the rig centre). ValueError for fewer than one
    direction or a non-positive radius."""
    if directions < 1:
        raise ValueError("directions must be at least 1")
    if not unit_radius > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius}")
    centre = np.asarray(rig_centre, np.float64).reshape(3)
    golden = np.pi * (3.0 - np.sqrt(5.0))
    i = np.arange(directions, dtype=np.float64)
    z = 1.0 - 2.0 * (i + 0.5) / directions
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    dirs = np.stack([r * np.cos(golden * i), r * np.sin(golden * i), z], axis=1)
    dirs = dirs @ _rotation(np.random.default_rng(seed)).T
    rows: List[Dict[str, Any]] = []
    pose = 0
    for shell in shells:
        for k in range(directions):
            p = centre + float(shell) * float(unit_radius) * dirs[k]
            rows.append({"pose": pose, "split": split, "shell": float(shell), "direction_id": k,
                         "x": float(p[0]), "y": float(p[1]), "z": float(p[2])})
            pose += 1
    return rows


# -- network inputs and the threshold (plan 3.4) -------------------------------------------------------------------------

def light_features(light_xyz: Any, rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(V, 5) float32: unit(light - rig) (3), log(|light - rig| / unit_radius), and 1.0 (bias). ValueError for a light at the
    rig centre, a non-finite position or a non-positive radius."""
    if not unit_radius > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius}")
    p = np.asarray(light_xyz, np.float64)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError(f"light positions must be (V, 3), got {p.shape}")
    if not np.isfinite(p).all():
        raise ValueError("a light position is not finite")
    d = p - np.asarray(rig_centre, np.float64).reshape(1, 3)
    norm = np.linalg.norm(d, axis=1)
    if (norm <= 0.0).any():
        raise ValueError("a light sits at the rig centre; its direction is undefined")
    out = np.empty((p.shape[0], 5), np.float32)
    out[:, :3] = d / norm[:, None]
    out[:, 3] = np.log(norm / float(unit_radius))
    out[:, 4] = 1.0
    return out


WalkFn = Callable[[Any, float, Any], Tuple[np.ndarray, np.ndarray]]


def hidden_share(kept: Any, visible: Any) -> float:
    """Pooled share of the visible groups that the kept set drops: dropped visible / all visible, over every light pose.
    0.0 when no group is visible anywhere."""
    vis = np.asarray(visible, bool)
    kept = np.asarray(kept, bool)
    if vis.shape != kept.shape:
        raise ValueError(f"kept {kept.shape} and visible {vis.shape} differ")
    total = int(np.count_nonzero(vis))
    if total == 0:
        return 0.0
    return float(np.count_nonzero(vis & ~kept)) / total


def choose_threshold(keep_prob: Any, visible: Any, tree: Any, budget: float, walk: WalkFn) -> float:
    """The largest tau whose walk drops at most `budget` of the visible groups (pooled, plan 3.4). The drop share never falls
    as tau rises, so a bisection over the sorted distinct probabilities (and 0.0) finds it. `walk(keep_prob, tau, tree)`
    returns (kept (V, G) bool, nodes_tested (V,)); it is idea 100's walk_batch, passed in. A tau of 0.0 keeps every node,
    so it is always feasible when the budget is at least 0; ValueError for a negative budget or a shape mismatch."""
    if budget < 0.0:
        raise ValueError(f"budget must be >= 0, got {budget}")
    kp = np.asarray(keep_prob, np.float64)
    if kp.ndim != 2:
        raise ValueError(f"keep_prob must be (V, N), got {kp.shape}")
    cands = np.unique(np.concatenate([[0.0], kp.ravel()]))
    lo, hi = 0, len(cands) - 1  # cands[lo] is always feasible (every node kept)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        kept, _ = walk(kp, float(cands[mid]), tree)
        if hidden_share(kept, visible) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return float(cands[lo])


def shadow_mask_rows(kept: Any) -> np.ndarray:
    """(V, G) uint8, 1 = the group is drawn into the shadow map at that light pose. ValueError when not two-dimensional."""
    k = np.asarray(kept, bool)
    if k.ndim != 2:
        raise ValueError(f"kept must be (V, G), got {k.shape}")
    return k.astype(np.uint8)


# -- guards (owner round 51 item 3 and the baseline rule) -----------------------------------------------------------------

def degenerate_reasons(keep_prob: Optional[Any], kept: Any, baseline: Optional[Any] = None) -> List[str]:
    """Why the network decides nothing on this mesh and seed (an empty list when it decides). The checks: keeps every group,
    keeps none, the same kept set on every view, an output that is the same on every view (when keep_prob is given), and
    (when the baseline mask is given) the same kept set as the light-frustum culling on every view. `kept` is (V, G) bool,
    `keep_prob` (V, N)."""
    k = np.asarray(kept, bool)
    if k.ndim != 2 or k.shape[0] == 0:
        raise ValueError(f"kept must be a non-empty (V, G) array, got {k.shape}")
    reasons: List[str] = []
    if k.all():
        reasons.append("the network keeps every group on every view")
    if not k.any():
        reasons.append("the network keeps no group on any view")
    if k.shape[0] > 1 and np.array_equal(k, np.repeat(k[:1], k.shape[0], axis=0)):
        reasons.append("the network keeps the same groups on every view")
    if keep_prob is not None:
        kp = np.asarray(keep_prob, np.float64)
        if kp.ndim == 2 and kp.shape[0] > 1 and float(kp.std(axis=0).max()) < DEGENERATE_STD:
            reasons.append("the network output is the same on every view")
    if baseline is not None:
        b = np.asarray(baseline, bool)
        if b.shape != k.shape:
            raise ValueError(f"kept {k.shape} and baseline {b.shape} differ")
        if np.array_equal(k, b):
            reasons.append("the network changes nothing beyond the light-frustum culling (the same groups on every view)")
    return reasons


def shell_keep_limit(shell: float, loosened: Optional[Dict[str, float]] = None) -> float:
    """The keep limit of the baseline guard on one light shell: BASELINE_MAX_KEEP, unless `loosened` (config
    guard_keep_max_by_shell, keyed by the shell as `{shell:g}`) names the shell. Loosening only: a value must lie in
    [BASELINE_MAX_KEEP, 1), otherwise ValueError."""
    if not loosened or f"{float(shell):g}" not in loosened:
        return BASELINE_MAX_KEEP
    limit = float(loosened[f"{float(shell):g}"])
    if not (BASELINE_MAX_KEEP <= limit < 1.0):
        raise ValueError(f"guard keep limit for shell {shell:g} must be in [{BASELINE_MAX_KEEP}, 1), got {limit}")
    return limit


def baseline_reasons(baseline: Any, max_keep: float = BASELINE_MAX_KEEP) -> List[str]:
    """The baseline must do real work: the light-frustum culling keeps at most `max_keep` of the groups (pooled over the
    views); by default BASELINE_MAX_KEEP, i.e. it removes at least 10 %. The message names the limit used. An empty list
    when it does."""
    b = np.asarray(baseline, bool)
    if b.ndim != 2 or b.size == 0:
        raise ValueError(f"baseline must be a non-empty (V, G) array, got {b.shape}")
    if not (0.0 < max_keep < 1.0):
        raise ValueError(f"max_keep must be in (0, 1), got {max_keep}")
    share = float(b.mean())
    if share == 0.0:
        return ["the light-frustum culling keeps no group at these light poses (the arm would time nothing)"]
    if share > max_keep:
        return [f"the light-frustum culling keeps {100.0 * share:.1f} % of the groups, above "
                f"{100.0 * max_keep:.0f} % limit (it does no work at these light poses)"]
    return []


# -- the baseline's frustum test, in numpy (plan 3.6; the same planes as the tool) -----------------------------------------

def box_meets_frustum(eye: Any, target: Any, fovy_deg: float, near: float, far: float, lo: Any, hi: Any) -> np.ndarray:
    """(G,) bool: whether each box [lo, hi] (G, 3 each) meets the light's view frustum (eye aimed at target, field of view
    fovy_deg, aspect 1, near and far). The planes and the positive-vertex test are the tool's BoxMeetsFrustum; the reference
    up is world y, or world z when the aim is near vertical, as the tool's MakeFrustum."""
    e = np.asarray(eye, np.float64).reshape(3)
    fwd = np.asarray(target, np.float64).reshape(3) - e
    n_f = np.linalg.norm(fwd)
    if not n_f > 0.0:
        raise ValueError("the eye and the target coincide")
    fwd = fwd / n_f
    ref = np.array([0.0, 0.0, 1.0]) if abs(fwd[1]) > 0.99 else np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, ref)
    right = right / np.linalg.norm(right)
    up = np.cross(right, fwd)
    t = np.tan(0.5 * np.deg2rad(float(fovy_deg)))
    planes = [(1.0, 0.0, t, 0.0), (-1.0, 0.0, t, 0.0), (0.0, 1.0, t, 0.0), (0.0, -1.0, t, 0.0),
              (0.0, 0.0, 1.0, -float(near)), (0.0, 0.0, -1.0, float(far))]
    lo_a = np.asarray(lo, np.float64).reshape(-1, 3)
    hi_a = np.asarray(hi, np.float64).reshape(-1, 3)
    keep = np.ones(lo_a.shape[0], bool)
    for a, b, c, d in planes:
        n = a * right + b * up + c * fwd
        offset = d - float(n @ e)
        pv = np.where(n[None, :] >= 0.0, hi_a, lo_a)
        keep &= (pv @ n + offset) >= 0.0
    return keep


def frustum_keep_mask(eyes: Any, target: Any, fovy_deg: float, near: float, far: float, lo: Any, hi: Any) -> np.ndarray:
    """(V, G) uint8: the baseline mask for several light positions (one row each), by box_meets_frustum."""
    pts = np.asarray(eyes, np.float64).reshape(-1, 3)
    return np.stack([box_meets_frustum(p, target, fovy_deg, near, far, lo, hi) for p in pts]).astype(np.uint8)


# -- ablations (plan 3.5; reported, never gated; calibrated to the hole budget) ---------------------------------------------

def smallest_budget_k(drop_share_of_k: Callable[[int], float], budget: float, n_groups: int) -> int:
    """The smallest k in 0..n_groups whose pooled drop share (drop_share_of_k(k), non-increasing in k) is within `budget`.
    The share is 0 at k = n_groups, so the search always succeeds. ValueError for a negative budget or no group."""
    if budget < 0.0:
        raise ValueError(f"budget must be >= 0, got {budget}")
    if n_groups < 1:
        raise ValueError("n_groups must be at least 1")
    lo, hi = 0, int(n_groups)
    while lo < hi:
        mid = (lo + hi) // 2
        if drop_share_of_k(mid) <= budget:
            hi = mid
        else:
            lo = mid + 1
    return lo


def constant_masks(rank_visible: Any, within: Any, k: int) -> np.ndarray:
    """(V, G) uint8: per view, the k groups most often visible in rank_visible (the fit rows; a (P, G) bool) among the groups
    `within` the light frustum for that view (a (V, G) bool). The ablation is therefore inside the frustum (audit S1-2).
    Ties keep the lower group index. ValueError on a shape mismatch or a k out of range."""
    vis = np.asarray(rank_visible, bool)
    w = np.asarray(within, bool)
    if vis.ndim != 2 or vis.shape[0] == 0:
        raise ValueError(f"rank_visible must be a non-empty (P, G) array, got {vis.shape}")
    if w.ndim != 2 or w.shape[0] == 0 or w.shape[1] != vis.shape[1]:
        raise ValueError(f"within must be a non-empty (V, {vis.shape[1]}) array, got {w.shape}")
    if not 0 <= k <= vis.shape[1]:
        raise ValueError(f"k must be in 0..{vis.shape[1]}, got {k}")
    freq = vis.mean(axis=0)
    order = np.lexsort((np.arange(vis.shape[1]), -freq))
    out = np.zeros(w.shape, np.uint8)
    for v in range(w.shape[0]):
        cand = order[w[v][order]]
        out[v, cand[:k]] = 1
    return out


def distance_masks(centroids: Any, lights: Any, within: Any, k: int) -> np.ndarray:
    """(V, G) uint8: per light pose, the k candidate groups (those `within` the frustum for that pose) whose centroid is
    nearest the light (a stable sort on the distance). ValueError on a shape mismatch or a k out of range."""
    c = np.asarray(centroids, np.float64)
    p = np.asarray(lights, np.float64)
    w = np.asarray(within, bool)
    if c.ndim != 2 or c.shape[1] != 3 or c.shape[0] == 0:
        raise ValueError(f"centroids must be a non-empty (G, 3) array, got {c.shape}")
    if p.ndim != 2 or p.shape[1] != 3 or p.shape[0] == 0:
        raise ValueError(f"lights must be a non-empty (V, 3) array, got {p.shape}")
    if w.shape != (p.shape[0], c.shape[0]):
        raise ValueError(f"within must be ({p.shape[0]}, {c.shape[0]}), got {w.shape}")
    if not 0 <= k <= c.shape[0]:
        raise ValueError(f"k must be in 0..{c.shape[0]}, got {k}")
    out = np.zeros(w.shape, np.uint8)
    for v in range(p.shape[0]):
        cand = np.flatnonzero(w[v])
        d = np.linalg.norm(c[cand] - p[v][None, :], axis=1)
        out[v, cand[np.argsort(d, kind="stable")[:k]]] = 1
    return out


# -- the tool's CSV and header (plan 3.6), read and checked here -----------------------------------------------------------

SHADOW_COLUMNS = ["pose", "arm", "casters", "kept_triangles", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median"]
HEADER_KEYS = ["tool", "renderer", "vendor", "power_start", "power_end", "allow_battery", "adjacent_same_mesh",
               "order_seed", "warmup", "repeats", "draws", "map", "near", "far", "poses", "groups", "discrete_exports"]


def read_shadow_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """(header, rows): the '# key=value' lines as a dict, then the rows of SHADOW_COLUMNS as dicts. ValueError when the column
    line is not SHADOW_COLUMNS."""
    header: Dict[str, str] = {}
    rows: List[Dict[str, str]] = []
    cols: Optional[List[str]] = None
    with open(path, encoding="utf-8", newline="") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line[1:].strip()
                if "=" in body:
                    k, v = body.split("=", 1)
                    header[k.strip()] = v.strip()
                continue
            fields = line.split(",")
            if cols is None:
                if fields != SHADOW_COLUMNS:
                    raise ValueError(f"{path}: columns {fields}, expected {SHADOW_COLUMNS}")
                cols = fields
                continue
            if len(fields) != len(cols):
                raise ValueError(f"{path}: a row has {len(fields)} fields, expected {len(cols)}")
            rows.append(dict(zip(cols, fields)))
    if cols is None:
        raise ValueError(f"{path}: no column line")
    return header, rows


def header_problems(header: Dict[str, str], *, order_seed: int, warmup: int, repeats: int, draws: int,
                    allow_battery: bool) -> List[str]:
    """Problems in the tool's header ([] when it is what the flow asked for): every key present, the recipe values as
    configured, no two draws of one mesh adjacent, and AC power at the start and the end unless allow_battery."""
    problems = [f"missing header key {k}" for k in HEADER_KEYS if k not in header]
    if problems:
        return problems
    want = {"order_seed": order_seed, "warmup": warmup, "repeats": repeats, "draws": draws}
    for k, v in want.items():
        if header[k] != str(v):
            problems.append(f"{k} is {header[k]}, configured {v}")
    if header["adjacent_same_mesh"] != "0":
        problems.append("the order rule did not hold (adjacent_same_mesh is not 0)")
    if not allow_battery and (header["power_start"] != "1" or header["power_end"] != "1"):
        problems.append(f"not on AC power (power_start={header['power_start']}, power_end={header['power_end']})")
    return problems


def renderer_problem(renderer: str, required: str) -> Optional[str]:
    """None when the GL renderer string names the required GPU (case-insensitive), else the reason."""
    if required.lower() not in renderer.lower():
        return f"the renderer is '{renderer}', not {required}"
    return None


# -- idea 95's groups.csv (idea 79's groups, plan 3.1) and the tool's group map check ------------------------------------

GROUP_COLUMNS = ["group", "removable", "cx", "cy", "cz", "nx", "ny", "nz", "cone", "area", "triangles"]


def read_groups_csv(path: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centroid (G, 3), triangles (G,) int64) of idea 95's groups.csv (idea 79's columns). The group
    column must count 0..G-1 in order. ValueError on a missing column, a bad flag or an unordered group column."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in GROUP_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing columns {missing}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: the group column is not 0..G-1 in order")
    flags = []
    for r in rows:
        text = r["removable"].strip().lower()
        if text not in ("0", "1", "false", "true"):
            raise ValueError(f"{path}: removable flag {r['removable']!r} is not 0 or 1")
        flags.append(text in ("1", "true"))
    removable = np.asarray(flags, bool)
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centroid, triangles


def read_group_counts(path: Any) -> np.ndarray:
    """(G,) int64: the triangles per group of the tool's groups mode (columns group, triangles, rows in group order)."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: the group column is not 0..G-1 in order")
    return np.asarray([int(r["triangles"]) for r in rows], np.int64)


def group_count_problems(tool_triangles: Any, csv_triangles: Any) -> List[str]:
    """[] when the tool's grouping matches idea 95's groups.csv group for group (same count, same triangles per group);
    otherwise the first differences. This is the check that the triangle-to-group map is idea 79's grouping."""
    t = np.asarray(tool_triangles, np.int64).reshape(-1)
    c = np.asarray(csv_triangles, np.int64).reshape(-1)
    if t.size != c.size:
        return [f"the tool has {t.size} groups, groups.csv has {c.size}"]
    bad = np.flatnonzero(t != c)
    if bad.size:
        return [f"{bad.size} groups differ in triangle count, first at group {int(bad[0])} "
                f"(tool {int(t[bad[0]])}, groups.csv {int(c[bad[0]])})"]
    return []
