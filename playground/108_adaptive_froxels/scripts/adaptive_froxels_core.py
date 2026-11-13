"""
Idea 108 (adaptive froxel resolution per region from the camera position): the gate sentence, its note, its GateSpec, the
froxel levels, the regions over idea 100's tree, the labels, the softmax model, the synthetic scene content (split_*) and
the timing sums. Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's
pick_core does). Plan: .ignore/implementation/plan_adaptive_froxels.md sections 2, 3.1 to 3.3.

    GATE, DECLARED, GATE_SPEC        the PROPOSED gate sentence (plan section 2, verbatim), its note and its GateSpec
    LEVEL_SCALE, froxel_dims         the three x-y scales of the levels and the grid each level gives (plan 3.2)
    region_ids                       each group's region: the tree node at the given depth (plan 3.1)
    cheapest_levels                  the cheapest level within eps per view and region, else the finest (plan 3.3)
    camera_features                  the 5 network inputs per pose (plan 3.3)
    fit_softmax, predict_levels      the per-region softmax over the levels (plan 3.3)
    cost_proxy                       the froxels per view of a level map (reported, never gated)
    split_lights, split_fog_volumes, split_camera_paths, split_train_rows
                                     the synthetic scene content and the training rows, seeded (repo rule 9)
    series, pooled_sums              the per-direction sums of the timing CSV rows (plan 3.5)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights, fog "
        "volumes and camera paths of seed 20261108 (idea 108's split_* functions, the same for every mesh), taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time "
        "on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query) with the "
        "learned per-region froxel resolution / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual "
        "engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the fixed grid timed "
        "twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has "
        "fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image "
        "error against a 320 x 180 x 64 reference grid is reported only.")
DECLARED = ("Gate PROPOSED 2026-11-13 by the main session, not yet confirmed by the owner (plan_adaptive_froxels.md "
            "section 2)")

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
          "pooled ratio (learned per-region froxel pass) / (fixed 160 x 90 x 64 pass), with a percentile CI from resampling "
          "the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (fixed_b / fixed, the same statistic) is read before the gate; the image error, the froxel "
          "count per view and the classifier's held-out accuracy are reported, never gated")

# -- levels and regions (plan 3.1, 3.2) ------------------------------------------------------------------------------

BASE_GRID = (160, 90, 64)          # the fixed arm, and level 1
LEVEL_SCALE = (0.5, 1.0, 2.0)      # the x-y scale of levels 0, 1 and 2 (the finest is 2)
DEPTH_SLICES = 64                  # fixed for every level
REFERENCE_LEVEL = 2                # 320 x 180 x 64, the reference grid
FIXED_LEVEL = 1                    # 160 x 90 x 64, the baseline
TREE_DEPTH = 4                     # regions are the tree nodes at this depth (plan 3.1)


def froxel_dims(level: int) -> Tuple[int, int, int]:
    """The grid of a level: x and y scaled from BASE_GRID by LEVEL_SCALE, depth slices fixed. ValueError for a level that
    is not 0, 1 or 2."""
    if level not in (0, 1, 2):
        raise ValueError(f"level must be 0, 1 or 2, got {level!r}")
    s = LEVEL_SCALE[int(level)]
    return (int(round(BASE_GRID[0] * s)), int(round(BASE_GRID[1] * s)), DEPTH_SLICES)


def region_ids(left: Any, right: Any, group: Any, depth: int = TREE_DEPTH) -> Tuple[np.ndarray, int]:
    """Each leaf group's region, over idea 100's tree arrays (breadth-first: children have larger ids than their parent;
    left and right are -1 for a leaf, group is the leaf's group index). A region is a node at `depth`, or a leaf above
    `depth`; a node below `depth` takes the region of its parent. Returns ((G,) int64 region per group, number of
    regions). ValueError for mismatched arrays, a group index outside 0..G-1, or a group with no leaf."""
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
    count = 0
    for k in range(n):
        leaf = lft[k] < 0
        if dep[k] == depth or (leaf and dep[k] < depth):
            node_region[k] = count
            count += 1
        elif dep[k] > depth or (not leaf and dep[k] < depth and k > 0):
            node_region[k] = node_region[parent[k]]
    num_groups = int(grp[lft < 0].max()) + 1 if np.any(lft < 0) else 0
    of_group = np.full(num_groups, -1, np.int64)
    for k in np.flatnonzero(lft < 0):
        of_group[grp[k]] = node_region[k]
    if of_group.size == 0 or (of_group < 0).any():
        raise ValueError("a group has no leaf in the tree")
    return of_group, count


# -- labels and the model (plan 3.3) ---------------------------------------------------------------------------------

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


def fit_softmax(features: Any, labels: Any, seed: int, *, steps: int = 2000, lr: float = 0.1, l2: float = 1e-4,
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


def cost_proxy(levels: Any, region_share: Any) -> np.ndarray:
    """(V,) froxels per view of a (V, R) level map: sum over regions of region_share[r] times the froxel count of its level.
    Reported, never gated. ValueError for a share vector that does not match the regions."""
    lv = np.asarray(levels, np.int64)
    share = np.asarray(region_share, np.float64).reshape(-1)
    if lv.ndim != 2 or share.shape[0] != lv.shape[1]:
        raise ValueError(f"levels {lv.shape} and shares {share.shape} must agree on the regions")
    table = np.array([np.prod(froxel_dims(k)) for k in range(3)], np.float64)
    return (table[lv] * share[None, :]).sum(axis=1)


# -- synthetic scene content (plan 3.1; repo rule 9: seeded, deterministic) ----------------------------------------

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
    """(count, 7) float64 fog boxes: centre (3), half extent (3, a fraction of the radius), density (1, in 0..0.2)."""
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    centres = c + float(radius) * rng.uniform(-0.6, 0.6, size=(int(count), 3))
    half = float(radius) * rng.uniform(0.2, 0.5, size=(int(count), 3))
    density = rng.uniform(0.0, 0.2, size=(int(count), 1))
    return np.column_stack([centres, half, density])


def split_camera_paths(seed: int, centre: Any, distances: Sequence[float], count: int) -> np.ndarray:
    """(count, 3) float64 camera positions on the shells of `distances` about `centre`: a direction drawn uniformly on the
    sphere and a shell drawn from `distances`. ValueError for an empty distance list or a count below 1."""
    if not distances or int(count) < 1:
        raise ValueError("need at least one distance and one camera")
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    d = rng.standard_normal((int(count), 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    shells = np.asarray(distances, np.float64)[rng.integers(0, len(distances), size=int(count))]
    return c + shells[:, None] * d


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


# -- timing sums (plan 3.4, 3.5) -------------------------------------------------------------------------------------

TIMING_COLUMNS = ("view", "arm", "froxels", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median", "image_error_mean")


def read_timing_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """The tool's PREFIX_timing.csv: `# key=value` header lines, then the column row, then one row per (view, arm). Returns
    (header, rows). ValueError when a column is missing or a row is short."""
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
        rec["view"], rec["froxels"] = int(rec["view"]), int(rec["froxels"])
        for key in ("gpu_ns_median", "gpu_ns_min", "cpu_ns_median", "image_error_mean"):
            rec[key] = float(rec[key])
        rows.append(rec)
    return header, rows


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
