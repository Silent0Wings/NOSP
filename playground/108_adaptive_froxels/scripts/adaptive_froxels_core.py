"""
Idea 108 (adaptive froxel resolution per region from the camera position), REDESIGNED 2026-11-13 (owner round 51, item 5):
the gate sentence, its note, its GateSpec, the screen tiles and the levels, the regions over idea 100's tree (with their
bounding spheres), the projection of regions onto the screen tiles, the labels, the softmax model, the constant and the
distance-rule maps, the degenerate-map guard, the synthetic scene content and the timing sums. Numbers in, numbers out;
numpy only. Plan: .ignore/implementation/plan_adaptive_froxels.md, sections 2, 3.1 to 3.5.

How a region's level reaches the froxel grid (plan 3.2): the screen is cut into TILES_X x TILES_Y = 10 x 5 tiles, the same
tiles at every level. A region covers the tiles its projected bounding sphere touches (tile_coverage, conservative). A tile
takes the FINEST level of the regions covering it (tile_levels); a tile covered by no region takes UNCOVERED_LEVEL (0), for
the learned, constant and distance arms alike. The fixed baseline is level 1 everywhere. The tool
draws each tile at its own level, so a tile at level 0 costs a quarter of the same tile at level 1.

    GATE, DECLARED, GATE_SPEC        the redesigned gate sentence (plan section 2, verbatim), its status and its GateSpec
    LEVEL_SCALE, froxel_dims         the three x-y scales of the levels and the grid each level gives
    tile_froxels, TILE_COUNT         the froxels of one tile at a level, and the number of tiles
    region_ids, region_spheres       each group's region, and each region's bounding sphere (from idea 100's boxes)
    tile_coverage                    the tiles each region covers, from the pose's camera (eye, target, up, fovy)
    region_labels, cheapest_levels   the cheapest level within eps per view and region (uncovered regions: UNCOVERED_LEVEL)
    tile_levels, distance_tiles      the learned, the constant (via tile_levels) and the distance-rule tile maps (uint8)
    masked_accuracy, label_counts_by_shell, unearned_tiers
                                     calibration accuracy over covered pairs, label counts per shell, the unearned PASS check
    mode_level                       the level the training labels favour most (the constant arm's level)
    median_distance                  the training median of camera-to-region distances (the distance rule's threshold)
    camera_features, fit_softmax, predict_levels
                                     the 5 network inputs, the per-region softmax and its argmax
    map_problems, network_problems   the degenerate-map guard on a learned arm's timing rows; the network guard on predictions
    covered_froxel_ratio             the covered-tiles-only froxel ratio (reported, a proxy)
    froxels_per_view                 the froxels per view of a tile map (reported, never gated)
    split_lights, split_fog_volumes, split_train_rows
                                     the synthetic scene content and the training rows, seeded (repo rule 9)
    read_timing_csv, timing_header_problems, series, pooled_sums
                                     the tool's timing CSV, its header rules and the per-direction sums (plan 3.4, 3.5)
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length).
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights and fog "
        "volumes of seed 20261108 (the same for every mesh) and on idea 96's far cap views (the same for every arm), taking "
        "each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU "
        "time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query, per "
        "pass) with the learned per-region tile levels / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the "
        "usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. A learned map that is degenerate on any mesh and seed "
        "(the same map on every view, one level on every tile on every view, or no tile changed from the fixed grid on every "
        "view) ends the run INCOMPLETE, recorded BLOCKED, never a verdict. Per tier, a pooled A/A control (the fixed grid "
        "timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier "
        "has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The "
        "constant-level and distance-rule arms, the image error against a 320 x 180 x 64 reference grid, the froxel count "
        "per view and the classifier's held-out accuracy are reported only.")
DECLARED = ("Gate REDESIGNED 2026-11-13 by the main session (owner round 51, item 5; [ambigious] [need revision]); the owner "
            "reads it before the run (plan_adaptive_froxels.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_fixed", "<", 1.0), Criterion("ci_upper_vs_fixed", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the fixed uniform froxel grid of 160 x 90 x 64 for the whole frustum (the usual engine technique), timed in "
             "the same rounds on the same far cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned tile map / fixed 160 x 90 x 64 pass), with a percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control (fixed_b / fixed) is read before the gate; a degenerate learned map ends the run INCOMPLETE; the constant "
          "and distance-rule arms, the image error, the froxel count and the classifier's accuracy are reported, never gated")

# -- screen tiles, levels and regions (plan 3.1, 3.2) ----------------------------------------------------------------

BASE_GRID = (160, 90, 64)          # the fixed arm, and level 1
LEVEL_SCALE = (0.5, 1.0, 2.0)      # the x-y scale of levels 0, 1 and 2
DEPTH_SLICES = 64                  # fixed for every level
REFERENCE_LEVEL = 2                # 320 x 180 x 64, the reference grid
FIXED_LEVEL = 1                    # 160 x 90 x 64, the baseline
UNCOVERED_LEVEL = 0                # a tile no region covers (learned, constant and distance arms alike)
TREE_DEPTH = 4                     # regions are the tree nodes at this depth (plan 3.1)
TILES_X, TILES_Y = 10, 5           # the screen tiles, the same at every level (plan 3.2)
TILE_COUNT = TILES_X * TILES_Y
ASPECT = 16.0 / 9.0                # 320 x 180 is 16:9; the grid is fixed


def froxel_dims(level: int) -> Tuple[int, int, int]:
    """The grid of a level: x and y scaled from BASE_GRID by LEVEL_SCALE, depth slices fixed. ValueError for a level that
    is not 0, 1 or 2."""
    if level not in (0, 1, 2):
        raise ValueError(f"level must be 0, 1 or 2, got {level!r}")
    s = LEVEL_SCALE[int(level)]
    return (int(round(BASE_GRID[0] * s)), int(round(BASE_GRID[1] * s)), DEPTH_SLICES)


def tile_froxels(level: int) -> int:
    """The froxels of one screen tile at a level (its cells times the depth slices)."""
    x, y, z = froxel_dims(level)
    if x % TILES_X or y % TILES_Y:
        raise ValueError(f"level {level} grid {x} x {y} does not split into {TILES_X} x {TILES_Y} tiles")
    return (x // TILES_X) * (y // TILES_Y) * z


def _regions(left: Any, right: Any, group: Any, depth: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(node_region (N,), root (R,) node of each region, group of each node) over idea 100's tree arrays (breadth-first)."""
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    grp = np.asarray(group, np.int64).reshape(-1)
    n = lft.shape[0]
    if rgt.shape[0] != n or grp.shape[0] != n or n == 0:
        raise ValueError("left, right and group must be non-empty arrays of the same length")
    parent = np.full(n, -1, np.int64)
    dep = np.zeros(n, np.int64)
    for k in range(n):
        if lft[k] >= 0:
            parent[lft[k]] = k
            parent[rgt[k]] = k
    for k in range(1, n):  # parents first
        dep[k] = dep[parent[k]] + 1
    node_region = np.full(n, -1, np.int64)
    roots: List[int] = []
    for k in range(n):
        leaf = lft[k] < 0
        if dep[k] == depth or (leaf and dep[k] < depth):
            node_region[k] = len(roots)
            roots.append(k)
        elif dep[k] > depth or (not leaf and dep[k] < depth and k > 0):
            node_region[k] = node_region[parent[k]]
    return node_region, np.asarray(roots, np.int64), grp


def region_ids(left: Any, right: Any, group: Any, depth: int = TREE_DEPTH) -> Tuple[np.ndarray, int]:
    """Each group's region over idea 100's tree arrays (left and right are -1 for a leaf; group is the leaf's group index).
    A region is a node at `depth`, or a leaf above `depth`; a node below `depth` takes the region of its parent. Returns
    ((G,) int64 region per group, number of regions). ValueError for mismatched arrays or a group with no leaf."""
    node_region, roots, grp = _regions(left, right, group, depth)
    lft = np.asarray(left, np.int64).reshape(-1)
    num_groups = int(grp[lft < 0].max()) + 1 if np.any(lft < 0) else 0
    of_group = np.full(num_groups, -1, np.int64)
    for k in np.flatnonzero(lft < 0):
        of_group[grp[k]] = node_region[k]
    if of_group.size == 0 or (of_group < 0).any():
        raise ValueError("a group has no leaf in the tree")
    return of_group, int(roots.size)


def region_spheres(left: Any, right: Any, group: Any, box_min: Any, box_max: Any,
                   depth: int = TREE_DEPTH) -> Tuple[np.ndarray, np.ndarray]:
    """(R, 3) centres and (R,) radii of the regions' bounding spheres: the centroid box of each region's root node (idea 100's
    box_min and box_max bound the group centroids under a node). ValueError for a box that does not fit the tree."""
    _, roots, _ = _regions(left, right, group, depth)
    bmin = np.asarray(box_min, np.float64).reshape(-1, 3)
    bmax = np.asarray(box_max, np.float64).reshape(-1, 3)
    if bmin.shape != bmax.shape or bmin.shape[0] != np.asarray(left).reshape(-1).shape[0]:
        raise ValueError("box_min and box_max must hold one box per tree node")
    lo, hi = bmin[roots], bmax[roots]
    return (lo + hi) / 2.0, np.linalg.norm(hi - lo, axis=1) / 2.0


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if not n > 0.0:
        raise ValueError("a zero vector has no direction")
    return v / n


def tile_coverage(eyes: Any, targets: Any, ups: Any, fovy_deg: Any, centres: Any, radii: Any,
                  aspect: float = ASPECT) -> np.ndarray:
    """(V, R, TILE_COUNT) bool: the screen tiles each region's bounding sphere touches from each camera. Camera: eye,
    target, up, vertical fovy in degrees (raylib's convention). Tile t = row * TILES_X + column, row 0 at the top. A
    sphere that reaches the camera's near plane (or behind it) covers every tile (a conservative bound). ValueError for
    mismatched shapes or a degenerate camera."""
    e = np.asarray(eyes, np.float64).reshape(-1, 3)
    tg = np.asarray(targets, np.float64).reshape(-1, 3)
    up = np.asarray(ups, np.float64).reshape(-1, 3)
    fov = np.asarray(fovy_deg, np.float64).reshape(-1)
    c = np.asarray(centres, np.float64).reshape(-1, 3)
    rad = np.asarray(radii, np.float64).reshape(-1)
    v_n = e.shape[0]
    if not (tg.shape[0] == up.shape[0] == fov.shape[0] == v_n) or c.shape[0] != rad.shape[0]:
        raise ValueError("eyes, targets, ups and fovy must cover the same views; centres and radii the same regions")
    out = np.zeros((v_n, c.shape[0], TILE_COUNT), bool)
    for v in range(v_n):
        fwd = _unit(tg[v] - e[v])
        right = _unit(np.cross(fwd, up[v]))
        upc = np.cross(right, fwd)
        ty = math.tan(math.radians(float(fov[v])) / 2.0)
        tx = ty * aspect
        d = c - e[v]
        z, x, y = d @ fwd, d @ right, d @ upc
        behind = z - rad <= 1e-9
        zs = np.maximum(z, 1e-9)
        den = np.maximum(z - rad, 1e-9)
        cx, cy = x / (zs * tx), y / (zs * ty)
        rx, ry = rad / (den * tx), rad / (den * ty)
        x0 = np.floor((cx - rx + 1.0) / 2.0 * TILES_X).astype(np.int64)
        x1 = np.floor((cx + rx + 1.0) / 2.0 * TILES_X).astype(np.int64)
        y0 = np.floor((1.0 - (cy + ry)) / 2.0 * TILES_Y).astype(np.int64)
        y1 = np.floor((1.0 - (cy - ry)) / 2.0 * TILES_Y).astype(np.int64)
        for r in range(c.shape[0]):
            if behind[r]:
                out[v, r, :] = True
                continue
            if x1[r] < 0 or x0[r] > TILES_X - 1 or y1[r] < 0 or y0[r] > TILES_Y - 1:
                continue
            cols = np.arange(max(x0[r], 0), min(x1[r], TILES_X - 1) + 1)
            rows = np.arange(max(y0[r], 0), min(y1[r], TILES_Y - 1) + 1)
            grid = (rows[:, None] * TILES_X + cols[None, :]).reshape(-1)
            out[v, r, grid] = True
    return out


# -- labels, maps and the model (plan 3.3, 3.5) ----------------------------------------------------------------------

def cheapest_levels(error: Any, eps: float) -> np.ndarray:
    """(V, R) int64 labels from error (V, R, 3): the cheapest level (smallest index, the coarsest) whose error is at most
    eps; when no level qualifies, the finest, REFERENCE_LEVEL. ValueError for a wrong shape or a negative eps."""
    e = np.asarray(error, np.float64)
    if e.ndim != 3 or e.shape[2] != 3:
        raise ValueError(f"error must be (V, R, 3), got {e.shape}")
    if float(eps) < 0.0:
        raise ValueError("eps must not be negative")
    ok = e <= float(eps)
    first = np.argmax(ok, axis=2).astype(np.int64)
    none = ~ok.any(axis=2)
    return np.where(none, REFERENCE_LEVEL, first)


def region_labels(tile_error: Any, coverage: Any, eps: float) -> np.ndarray:
    """(V, R) int64 labels. tile_error is (V, TILE_COUNT, 3): the mean absolute transmittance error of each level on each tile
    against the reference. A region's error per level is the mean over the tiles it covers; a region that covers no tile in
    a view gets UNCOVERED_LEVEL (it draws nothing, so its level does not matter). ValueError for mismatched shapes."""
    te = np.asarray(tile_error, np.float64)
    cov = np.asarray(coverage, bool)
    if te.ndim != 3 or te.shape[1:] != (TILE_COUNT, 3) or cov.ndim != 3 or cov.shape[0] != te.shape[0] or \
            cov.shape[2] != TILE_COUNT:
        raise ValueError(f"tile_error {te.shape} and coverage {cov.shape} must cover the same views and {TILE_COUNT} tiles")
    count = cov.sum(axis=2).astype(np.float64)                       # (V, R)
    summed = np.einsum("vrt,vtl->vrl", cov.astype(np.float64), te)   # (V, R, 3)
    mean = summed / np.maximum(count, 1.0)[:, :, None]
    lab = cheapest_levels(mean, eps)
    return np.where(count > 0, lab, UNCOVERED_LEVEL).astype(np.int64)


def tile_levels(region_levels: Any, coverage: Any) -> np.ndarray:
    """(V, TILE_COUNT) uint8 tile map: each tile takes the FINEST level of the regions covering it; a tile no region covers
    takes UNCOVERED_LEVEL. ValueError for mismatched shapes or a level outside 0..2."""
    lv = np.asarray(region_levels, np.int64)
    cov = np.asarray(coverage, bool)
    if lv.ndim != 2 or cov.ndim != 3 or cov.shape[:2] != lv.shape or cov.shape[2] != TILE_COUNT:
        raise ValueError(f"region levels {lv.shape} and coverage {cov.shape} must agree on views and regions")
    if lv.size and (lv.min() < 0 or lv.max() > REFERENCE_LEVEL):
        raise ValueError("region levels must lie in 0..2")
    masked = np.where(cov, lv[:, :, None], -1).max(axis=1)           # (V, T)
    return np.where(masked < 0, UNCOVERED_LEVEL, masked).astype(np.uint8)


def masked_accuracy(pred: Any, labels: Any, mask: Any) -> float:
    """Share of correct region labels over the covered (view, region) pairs only (mask (V, R) bool). NaN when none is
    covered. ValueError for mismatched shapes."""
    p, lab, m = np.asarray(pred), np.asarray(labels), np.asarray(mask, bool)
    if p.shape != lab.shape or p.shape != m.shape:
        raise ValueError(f"pred {p.shape}, labels {lab.shape} and mask {m.shape} must agree")
    if not m.any():
        return float("nan")
    return float((p[m] == lab[m]).mean())


def shell_of(distances: Any, shells: Any) -> np.ndarray:
    """Index of the nearest shell radius for each distance (the shells of idea 96's cost run). ValueError for no shell."""
    d = np.asarray(distances, np.float64).reshape(-1)
    s = np.asarray(shells, np.float64).reshape(-1)
    if s.size == 0:
        raise ValueError("need at least one shell")
    return np.argmin(np.abs(d[:, None] - s[None, :]), axis=1)


def label_counts_by_shell(labels: Any, coverage: Any, shell_index: Any, shells: int) -> Dict[int, List[int]]:
    """Per shell, the count of covered (view, region) labels at level 0, 1 and 2. labels (V, R), coverage (V, R, T),
    shell_index (V,). ValueError for mismatched shapes."""
    lab = np.asarray(labels, np.int64)
    cov = np.asarray(coverage, bool).any(axis=2)
    sh = np.asarray(shell_index, np.int64).reshape(-1)
    if lab.shape != cov.shape or sh.shape[0] != lab.shape[0]:
        raise ValueError("labels, coverage and shell_index must cover the same views and regions")
    out: Dict[int, List[int]] = {}
    for k in range(int(shells)):
        picked = lab[(sh == k)[:, None] & cov]
        out[k] = np.bincount(picked, minlength=3)[:3].astype(int).tolist()
    return out


def unearned_tiers(gate_median: Mapping[str, float], ablation_median: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Tiers whose learned pooled median is NOT beaten: an ablation (constant or distance) is at least as fast (its median
    <= the learned median). Used to mark a PASS as unearned (owner round 51; re-audit). Returns 'tier:arm' strings."""
    out: List[str] = []
    for tier, learned in gate_median.items():
        for arm, meds in ablation_median.items():
            m = meds.get(tier)
            if m is not None and np.isfinite(m) and np.isfinite(learned) and m <= learned:
                out.append(f"{tier}:{arm}")
    return out


def mode_level(labels: Any, coverage: Any) -> int:
    """The level the labels favour most over the covered (view, region) pairs of the training rows. ValueError when no
    region covers a tile."""
    lab = np.asarray(labels, np.int64)
    cov = np.asarray(coverage, bool).any(axis=2)
    picked = lab[cov]
    if picked.size == 0:
        raise ValueError("no covered (view, region) pair in the training rows")
    return int(np.bincount(picked, minlength=3).argmax())


def median_distance(eyes: Any, centres: Any) -> float:
    """The median over every (camera, region centre) pair of their distance: the distance rule's threshold, read on the
    training rows only. ValueError for an empty input."""
    e = np.asarray(eyes, np.float64).reshape(-1, 3)
    c = np.asarray(centres, np.float64).reshape(-1, 3)
    if e.size == 0 or c.size == 0:
        raise ValueError("need at least one camera and one region")
    d = np.linalg.norm(e[:, None, :] - c[None, :, :], axis=2)
    return float(np.median(d))


def distance_tiles(eyes: Any, centres: Any, coverage: Any, threshold: float) -> np.ndarray:
    """(V, TILE_COUNT) uint8 map of the distance rule (reported, never gated): a region whose centre is within `threshold`
    of the camera takes the reference level, any other region level 0; then tile_levels as for the network."""
    e = np.asarray(eyes, np.float64).reshape(-1, 3)
    c = np.asarray(centres, np.float64).reshape(-1, 3)
    d = np.linalg.norm(e[:, None, :] - c[None, :, :], axis=2)
    lv = np.where(d <= float(threshold), REFERENCE_LEVEL, 0).astype(np.int64)
    return tile_levels(lv, coverage)


def froxels_per_view(tile_map: Any) -> np.ndarray:
    """(V,) froxels per view of a (V, TILE_COUNT) tile map (a cost proxy: reported, never gated)."""
    m = np.asarray(tile_map, np.int64)
    table = np.array([tile_froxels(k) for k in range(3)], np.int64)
    return table[m].sum(axis=1)


def camera_features(cameras: Any, rig_centre: Any, unit_radius: float) -> np.ndarray:
    """(V, 5) float32 per camera position: the unit direction of (camera - rig) (3), log(|camera - rig| / unit_radius) (1),
    and 1.0 (bias). Same layout as idea 100's camera_features. ValueError for a camera at the rig centre or a non-positive
    unit radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    d = cam - rig
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any():
        raise ValueError("a camera lies at the rig centre, which has no direction")
    unit = d / r[:, None]
    return np.column_stack([unit, np.log(r / radius), np.ones(cam.shape[0])]).astype(np.float32)


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def train_softmax(features: Any, labels: Any, seed: int, *, steps: int = 2000, lr: float = 0.1, l2: float = 1e-4,
                levels: int = 3) -> np.ndarray:
    """Weights (F, R, levels) of a per-region softmax over the levels: logits = features @ W. Full-batch gradient descent on
    the mean cross-entropy plus l2 * |W|^2 / 2, initial weights 0.01 * standard normal from default_rng(seed). Deterministic
    for a seed. ValueError for mismatched shapes, a label outside 0..levels-1, or steps < 1."""
    x = np.asarray(features, np.float64)
    y = np.asarray(labels, np.int64)
    if x.ndim != 2 or y.ndim != 2 or x.shape[0] != y.shape[0]:
        raise ValueError(f"features {x.shape} and labels {y.shape} must cover the same views")
    if y.size and (y.min() < 0 or y.max() >= levels):
        raise ValueError(f"labels must lie in 0..{levels - 1}")
    if int(steps) < 1:
        raise ValueError("steps must be at least 1")
    v, f = x.shape
    r = y.shape[1]
    onehot = np.eye(levels)[y]                      # (V, R, L)
    rng = np.random.default_rng(int(seed))
    w = 0.01 * rng.standard_normal((f, r * levels))
    for _ in range(int(steps)):
        logits = (x @ w).reshape(v, r, levels)
        p = _softmax(logits)
        g = ((p - onehot) / max(v, 1)).reshape(v, r * levels)
        w -= float(lr) * (x.T @ g + float(l2) * w)
    return w.reshape(f, r, levels)


def predict_levels(weights: Any, features: Any) -> np.ndarray:
    """(V, R) int64 levels: the argmax of the softmax logits per region. ValueError for a feature count that does not match
    the weights."""
    w = np.asarray(weights, np.float64)
    x = np.asarray(features, np.float64)
    if w.ndim != 3 or x.ndim != 2 or x.shape[1] != w.shape[0]:
        raise ValueError(f"features {x.shape} do not match weights {w.shape}")
    logits = np.einsum("vf,frl->vrl", x, w)
    return np.argmax(logits, axis=2).astype(np.int64)


def network_problems(pred: Any, mask: Any) -> List[str]:
    """The network-must-decide guard on one seed's predicted levels over the held-out far cap views: pred (V, R) levels and
    mask (V, R) bool for the covered pairs. Returns the reasons (empty when it decides): no covered pair; one level on every
    covered pair; the same output on every view (owner round 51 item 3; re-audit S1-4)."""
    p, m = np.asarray(pred, np.int64), np.asarray(mask, bool)
    if p.shape != m.shape:
        raise ValueError(f"pred {p.shape} and mask {m.shape} must agree")
    reasons: List[str] = []
    if not m.any():
        return ["no covered pair in the held-out views"]
    if np.unique(p[m]).size == 1:
        reasons.append(f"one level ({int(p[m][0])}) on every covered pair")
    if p.shape[0] > 1 and (p == p[0]).all():
        reasons.append("the same output on every view")
    return reasons


def covered_froxel_ratio(tile_map: Any, covered_tiles: Any) -> float:
    """Froxel count of the learned tile map over the covered tiles, divided by the fixed grid's count over the same tiles,
    averaged over the views. A cost proxy, reported only (re-audit S2-6): the real test is the constant comparison."""
    m = np.asarray(tile_map, np.int64)
    cov = np.asarray(covered_tiles, bool)
    if m.shape != cov.shape:
        raise ValueError(f"tile map {m.shape} and covered tiles {cov.shape} must agree")
    table = np.array([tile_froxels(k) for k in range(3)], np.float64)
    learned = (table[m] * cov).sum(axis=1)
    fixed = (tile_froxels(FIXED_LEVEL) * cov).sum(axis=1)
    ok = fixed > 0
    if not ok.any():
        return float("nan")
    return float((learned[ok] / fixed[ok]).mean())


def map_problems(rows: Sequence[Mapping[str, Any]], arm: str) -> List[str]:
    """The degenerate-map guard (owner round 51, item 3), read from the tool's per-row columns of one learned arm. Returns the
    reasons (empty when the map makes a choice on some view): (a) the same map on every view (one distinct map_hash);
    (b) one level holds every tile on every view; (c) no tile differs from the fixed level on any view. ValueError when the
    arm has no rows."""
    mine = [r for r in rows if r["arm"] == arm]
    if not mine:
        raise ValueError(f"arm {arm}: no rows")
    reasons: List[str] = []
    if len({str(r["map_hash"]) for r in mine}) == 1 and len(mine) > 1:
        reasons.append("the same map on every view")
    if all(max(int(r["tiles_level0"]), int(r["tiles_level1"]), int(r["tiles_level2"])) == TILE_COUNT for r in mine):
        reasons.append("one level on every tile of every view (keeps or drops everything)")
    if all(int(r["tiles_differ_from_fixed"]) == 0 for r in mine):
        reasons.append("no tile differs from the fixed grid on any view (changes nothing beyond the baseline)")
    return reasons


# -- synthetic scene content (plan 3.1; repo rule 9: seeded, deterministic) ------------------------------------------

def split_lights(seed: int, centre: Any, radius: float, count: int = 8) -> np.ndarray:
    """(count, 7) float64 point lights inside the sphere of `radius` about `centre`: position (3), colour (3, in 0..1),
    range (1, a fraction of the radius). Same seed, same lights."""
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    pos = c + float(radius) * rng.uniform(-0.8, 0.8, size=(int(count), 3))
    colour = rng.uniform(0.2, 1.0, size=(int(count), 3))
    rng_range = rng.uniform(0.2, 0.5, size=(int(count), 1)) * float(radius)
    return np.column_stack([pos, colour, rng_range])


def split_fog_volumes(seed: int, centre: Any, radius: float, count: int = 3) -> np.ndarray:
    """(count, 7) float64 fog boxes: centre (3), half extent (3, a fraction of the radius), density (1, in 0.3..1.5 per UNIT
    RADIUS). The flow divides the density by the unit radius before writing the scene, so the optical depth across a box
    does not depend on the mesh's size (re-audit S2-5). The range is wide on purpose: with a thin fog every region labels
    the coarsest level and the network decides nothing (the degenerate guard then ends the run)."""
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    centres = c + float(radius) * rng.uniform(-0.6, 0.6, size=(int(count), 3))
    half = float(radius) * rng.uniform(0.2, 0.5, size=(int(count), 3))
    density = rng.uniform(0.3, 1.5, size=(int(count), 1))
    return np.column_stack([centres, half, density])


def split_train_rows(num_views: int, held_out: Sequence[int], seed: int, fraction: float = 0.9) -> Tuple[np.ndarray, np.ndarray]:
    """The training and calibration rows of a pose file: the rows not held out, shuffled with `seed` and split by
    `fraction` (the first part trains, the rest calibrates). Held-out rows are never in either part. Returns
    (train rows, calibration rows), both sorted. ValueError for a held-out row outside the file or an empty part."""
    held = np.unique(np.asarray(held_out, np.int64))
    if held.size and (held.min() < 0 or held.max() >= int(num_views)):
        raise ValueError("a held-out row lies outside the pose file")
    rest = np.setdiff1d(np.arange(int(num_views), dtype=np.int64), held)
    rng = np.random.default_rng(int(seed))
    shuffled = rest[rng.permutation(rest.size)]
    cut = int(round(float(fraction) * shuffled.size))
    train, calib = np.sort(shuffled[:cut]), np.sort(shuffled[cut:])
    if train.size == 0 or calib.size == 0:
        raise ValueError("the training or the calibration part is empty")
    return train, calib


# -- timing rows (plan 3.4, 3.5) -------------------------------------------------------------------------------------

TIMING_COLUMNS = ("view", "arm", "froxels", "tiles_level0", "tiles_level1", "tiles_level2", "tiles_differ_from_fixed",
                  "map_hash", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median", "image_error_mean")
HEADER_KEYS = ("renderer", "order_seed", "warmup", "repeats", "passes_per_query", "power_start", "power_end",
               "allow_battery", "adjacent_same_arm")
_FLOAT_COLUMNS = ("gpu_ns_median", "gpu_ns_min", "cpu_ns_median", "image_error_mean")
_INT_COLUMNS = ("view", "froxels", "tiles_level0", "tiles_level1", "tiles_level2", "tiles_differ_from_fixed")


def read_timing_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """The tool's PREFIX_timing.csv: `# key=value` header lines, then the column row, then one row per (view, arm). Returns
    (header, rows). ValueError when a column is missing, a row is short, or a value does not parse."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            key, sep, value = line[1:].strip().partition("=")
            if sep:
                header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    reader = csv.reader(body)
    columns = next(reader, [])
    if tuple(columns) != TIMING_COLUMNS:
        raise ValueError(f"timing columns {columns}, expected {list(TIMING_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for cells in reader:
        if len(cells) != len(TIMING_COLUMNS):
            raise ValueError(f"a timing row has {len(cells)} cells, expected {len(TIMING_COLUMNS)}")
        rec: Dict[str, Any] = dict(zip(TIMING_COLUMNS, cells))
        for key in _INT_COLUMNS:
            rec[key] = int(rec[key])
        for key in _FLOAT_COLUMNS:
            rec[key] = float(rec[key])
        rows.append(rec)
    return header, rows


def timing_header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, passes: int,
                           allow_battery: bool, renderer_required: str) -> List[str]:
    """Every header problem of a timing run: missing keys, the renderer, the order seed, warm-up, repeats, passes per query,
    AC power (unless allowed), and the order rule (no arm twice in a row, across rounds). Empty when as asked."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    if renderer_required not in header["renderer"]:
        problems.append(f"renderer {header['renderer']!r} does not contain {renderer_required!r}")
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("passes_per_query", passes)):
        if header[key] != str(int(want)):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if header["adjacent_same_arm"] != "0":
        problems.append(f"adjacent_same_arm is {header['adjacent_same_arm']!r}, an arm ran twice in a row")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def series(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int], value: str = "gpu_ns_median") -> np.ndarray:
    """(len(views),) float64: the value of the arm's row for each view, in the order of `views`. ValueError when a view has
    no row for the arm or a value is not finite."""
    by_view: Dict[int, float] = {}
    for r in rows:
        if r["arm"] == arm:
            by_view[int(r["view"])] = float(r[value])
    out = np.empty(len(views), np.float64)
    for i, v in enumerate(views):
        if int(v) not in by_view:
            raise ValueError(f"arm {arm}: no row for view {v}")
        out[i] = by_view[int(v)]
    if not np.isfinite(out).all():
        raise ValueError(f"arm {arm}: a timed value is not finite")
    return out


def pooled_sums(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int], directions: Sequence[int],
                ids: np.ndarray, value: str = "gpu_ns_median") -> np.ndarray:
    """(len(ids),) per-direction sums of the arm's timed values, over the shared direction ids in sorted order. The same
    rule as idea 93's direction_sums: a view whose direction is not in `ids`, or an id with no view, is a ValueError."""
    vals = series(rows, arm, views, value)
    dirs = np.asarray(directions, np.int64)
    if vals.shape != dirs.shape:
        raise ValueError(f"{vals.size} values, {dirs.size} directions")
    ids = np.asarray(ids, np.int64)
    position = np.searchsorted(ids, dirs)
    if (position >= ids.size).any() or (ids[np.minimum(position, ids.size - 1)] != dirs).any():
        raise ValueError("a view's direction is not one of the shared direction ids")
    if np.setdiff1d(ids, dirs).size:
        raise ValueError("a shared direction id has no view on this mesh")
    return np.bincount(position, vals, ids.size)


# Rule-9 lint (random draws only inside split_*/train_* functions, 2026-11-14): the softmax fit is training; the old name stays an alias.
fit_softmax = train_softmax
