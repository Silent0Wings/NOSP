"""
Idea 79 (view-culled imposter buckets): the pure rules of the flow. Files and arrays in, numbers out.
No torch, no pipeline, no other idea's code. Plan: .ignore/implementation/plan_view_culled_imposter_buckets.md (section 12).

    FEATURE_DIM                            length of a feature row (33)
    BucketTable, GroupTable, ArmViews      tables read from the tool's CSV files
    read_bucket_csv, read_groups_csv       bucket.csv and groups.csv (header checked)
    read_views_csv, read_label_poses_csv   _views.csv (per arm, sorted by view) and label_poses.csv
    read_float_matrix, read_mask, write_mask   flat float32 and uint8 files, entries x groups, row-major
    arm_cost, hole_share, worst_hole_share     cost and hole share of one arm over view rows
    pose_frame, far_rows, cap_min_y        the pose file, the far shells and the cap's lowest direction
    features                               the network's input rows, one per (entry, group)
    visible_labels, trainable_mask, inner_entries, calibrate_threshold, mask_from_probs   the training rules
    worst_of_seeds                         the worst of several seeds, per key
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

FEATURE_DIM = 33
VIEWS_PER_SHELL = 240
POSE_ROWS = 1440  # 6 shells x 240 directions
MAX_GROUP = 64  # the recipe's --max-group; triangles / MAX_GROUP is a scale, not a measurement
POSE_RTOL = 1e-5  # the relative tolerance of section 12 for pose values that must not vary

BUCKET_COLUMNS = ("entry", "cx", "cy", "cz", "radius", "shell", "direction")
GROUP_COLUMNS = ("group", "removable", "cx", "cy", "cz", "nx", "ny", "nz", "cone", "area", "triangles")
VIEW_COLUMNS = ("arm", "view", "entry", "cost", "box_tests", "tri_tests", "hit_rays", "holes",
                "cull_node_tests", "cull_object_tests", "cull_visible")
LABEL_POSE_COLUMNS = ("entry", "traced", "rejected")
POSE_COLUMNS = ("index", "px", "py", "pz", "tx", "ty", "tz", "ux", "uy", "uz", "fovy", "azimuth_deg",
                "elevation_deg", "radius")
_FLAGS = {"1": True, "0": False, "true": True, "false": False}


@dataclass
class BucketTable:
    centre: np.ndarray  # (E, 3) float64
    radius: np.ndarray  # (E,) float64
    shell: np.ndarray  # (E,) int64
    direction: np.ndarray  # (E,) int64


@dataclass
class GroupTable:
    removable: np.ndarray  # (G,) bool
    centroid: np.ndarray  # (G, 3) float64
    normal: np.ndarray  # (G, 3) float64
    cone: np.ndarray  # (G,) float64
    area: np.ndarray  # (G,) float64
    triangles: np.ndarray  # (G,) int64


@dataclass
class ArmViews:
    view: np.ndarray  # (V,) int64, sorted
    entry: np.ndarray
    cost: np.ndarray  # float64
    box_tests: np.ndarray  # int64
    tri_tests: np.ndarray
    hit_rays: np.ndarray
    holes: np.ndarray
    cull_node_tests: np.ndarray
    cull_object_tests: np.ndarray
    cull_visible: np.ndarray


# -- CSV readers ---------------------------------------------------------------------------------

def _read_csv(path: Path, columns: Tuple[str, ...], skip_comments: bool = False) -> List[Dict[str, str]]:
    """The rows of a CSV file as dicts. ValueError when the header is not exactly `columns`."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = (line for line in f if not line.startswith("#")) if skip_comments else f
        reader = csv.DictReader(lines)
        header = tuple(reader.fieldnames or ())
        if header != tuple(columns):
            raise ValueError(f"{path}: header {list(header)} is not {list(columns)}")
        return list(reader)


def _floats(rows: Sequence[Mapping[str, str]], key: str) -> np.ndarray:
    return np.array([float(r[key]) for r in rows], np.float64)


def _ints(rows: Sequence[Mapping[str, str]], key: str) -> np.ndarray:
    return np.array([int(r[key]) for r in rows], np.int64)


def _flag(text: str, path: Path) -> bool:
    key = text.strip().lower()
    if key not in _FLAGS:
        raise ValueError(f"{path}: removable flag {text!r} is not 0, 1, true or false")
    return _FLAGS[key]


def read_bucket_csv(path: Path) -> BucketTable:
    """bucket.csv: entry centres, radii, shells and directions, in file order."""
    p = Path(path)
    rows = _read_csv(p, BUCKET_COLUMNS)
    centre = np.stack([_floats(rows, "cx"), _floats(rows, "cy"), _floats(rows, "cz")], axis=1).reshape(-1, 3)
    return BucketTable(centre=centre, radius=_floats(rows, "radius"), shell=_ints(rows, "shell"),
                       direction=_ints(rows, "direction"))


def read_groups_csv(path: Path) -> GroupTable:
    """groups.csv: per group its removable flag, centroid, normal, cone half-angle, area and triangle count."""
    p = Path(path)
    rows = _read_csv(p, GROUP_COLUMNS)
    removable = np.array([_flag(r["removable"], p) for r in rows], dtype=bool)
    centroid = np.stack([_floats(rows, "cx"), _floats(rows, "cy"), _floats(rows, "cz")], axis=1).reshape(-1, 3)
    normal = np.stack([_floats(rows, "nx"), _floats(rows, "ny"), _floats(rows, "nz")], axis=1).reshape(-1, 3)
    return GroupTable(removable=removable, centroid=centroid, normal=normal, cone=_floats(rows, "cone"),
                      area=_floats(rows, "area"), triangles=_ints(rows, "triangles"))


def read_views_csv(path: Path) -> Dict[str, ArmViews]:
    """_views.csv: one ArmViews per arm name, each sorted by view. ValueError on a wrong header or a repeated view."""
    p = Path(path)
    rows = _read_csv(p, VIEW_COLUMNS)
    out: Dict[str, ArmViews] = {}
    for name in sorted({r["arm"] for r in rows}):
        items = [r for r in rows if r["arm"] == name]
        views = _ints(items, "view")
        order = np.argsort(views, kind="stable")
        ordered = views[order]
        if np.unique(ordered).size != ordered.size:
            raise ValueError(f"{p}: arm {name!r} lists a view twice")
        out[name] = ArmViews(view=ordered, entry=_ints(items, "entry")[order], cost=_floats(items, "cost")[order],
                             box_tests=_ints(items, "box_tests")[order], tri_tests=_ints(items, "tri_tests")[order],
                             hit_rays=_ints(items, "hit_rays")[order], holes=_ints(items, "holes")[order],
                             cull_node_tests=_ints(items, "cull_node_tests")[order],
                             cull_object_tests=_ints(items, "cull_object_tests")[order],
                             cull_visible=_ints(items, "cull_visible")[order])
    return out


def read_label_poses_csv(path: Path) -> np.ndarray:
    """The traced column of label_poses.csv as int64, in entry order."""
    rows = _read_csv(Path(path), LABEL_POSE_COLUMNS)
    entry = _ints(rows, "entry")
    traced = _ints(rows, "traced")
    return traced[np.argsort(entry, kind="stable")]


# -- flat matrices and masks ---------------------------------------------------------------------

def _check_size(path: Path, size: int, entries: int, groups: int) -> None:
    if size != entries * groups:
        raise ValueError(f"{path}: {size} values, expected {entries} x {groups} = {entries * groups}")


def read_float_matrix(path: Path, entries: int, groups: int) -> np.ndarray:
    """A little-endian float32 file of entries x groups values, row-major, as float32 (E, G)."""
    data = np.fromfile(str(path), dtype="<f4")
    _check_size(Path(path), data.size, entries, groups)
    return data.astype(np.float32).reshape(entries, groups)


def read_mask(path: Path, entries: int, groups: int) -> np.ndarray:
    """A uint8 file of entries x groups values, row-major, as bool (E, G)."""
    data = np.fromfile(str(path), dtype=np.uint8)
    _check_size(Path(path), data.size, entries, groups)
    return data.reshape(entries, groups).astype(bool)


def write_mask(path: Path, mask: np.ndarray) -> None:
    """Writes a boolean mask as uint8, row-major (tofile always writes C order)."""
    np.asarray(mask).astype(np.uint8).tofile(str(path))


# -- arm costs and hole shares -------------------------------------------------------------------

def _positions(arm: ArmViews, rows: Sequence[int]) -> np.ndarray:
    """Index into arm.view of each requested view. ValueError when a requested view is absent."""
    wanted = np.asarray(rows, np.int64).reshape(-1)
    pos = np.searchsorted(arm.view, wanted)
    found = pos < arm.view.size
    found[found] = arm.view[pos[found]] == wanted[found]
    if not found.all():
        raise ValueError(f"views missing from the arm: {wanted[~found][:8].tolist()}")
    return pos


def arm_cost(arm: ArmViews, rows: Sequence[int]) -> np.ndarray:
    """float64 cost of each requested view, in the order of `rows`."""
    return np.asarray(arm.cost, np.float64)[_positions(arm, rows)]


def hole_share(holes: Sequence[float], hit_rays: Sequence[float]) -> np.ndarray:
    """holes / hit_rays as float64, NaN where hit_rays is 0."""
    h = np.asarray(holes, np.float64)
    n = np.asarray(hit_rays, np.float64)
    out = np.full(h.shape, np.nan)
    np.divide(h, n, out=out, where=n != 0)
    return out


def worst_hole_share(arm: ArmViews, rows: Sequence[int]) -> Tuple[float, int]:
    """(largest finite hole share over rows, number of rows left out for having no hit ray). NaN when all are left out."""
    pos = _positions(arm, rows)
    hit = np.asarray(arm.hit_rays)[pos]
    shares = hole_share(np.asarray(arm.holes)[pos], hit)
    finite = shares[np.isfinite(shares)]
    worst = float(finite.max()) if finite.size else math.nan
    return worst, int(np.count_nonzero(hit == 0))


# -- poses, shells and the cap --------------------------------------------------------------------

def _varies(values: np.ndarray, ref: np.ndarray) -> bool:
    return bool(np.any(np.abs(values - ref) > POSE_RTOL * np.abs(ref)))


def pose_frame(poses_csv: Path) -> Tuple[np.ndarray, np.ndarray, float]:
    """(rig_centre (3,), radius_by_shell (6,), fovy) from poses.csv. ValueError when the rows are not 1440, or the
    rig centre, a shell's radius or fovy varies beyond POSE_RTOL."""
    rows = _read_csv(Path(poses_csv), POSE_COLUMNS, skip_comments=True)
    if len(rows) != POSE_ROWS:
        raise ValueError(f"{poses_csv}: {len(rows)} pose rows, expected {POSE_ROWS}")
    centre_all = np.stack([_floats(rows, "tx"), _floats(rows, "ty"), _floats(rows, "tz")], axis=1)
    if _varies(centre_all, centre_all[0]):
        raise ValueError(f"{poses_csv}: the rig centre varies across the poses")
    radius = _floats(rows, "radius").reshape(-1, VIEWS_PER_SHELL)
    if _varies(radius, radius[:, :1]):
        raise ValueError(f"{poses_csv}: a shell's radius varies across its directions")
    fovy = _floats(rows, "fovy")
    if _varies(fovy, fovy[0]):
        raise ValueError(f"{poses_csv}: fovy varies across the poses")
    return centre_all[0].copy(), radius[:, 0].copy(), float(fovy[0])


def far_rows(rows: Sequence[int], shell_id: Sequence[int], far_shells: Sequence[int]) -> np.ndarray:
    """The view rows whose shell (shell_id indexed by view) is in far_shells, sorted."""
    r = np.asarray(rows, np.int64).reshape(-1)
    shells = np.asarray(shell_id)[r]
    keep = np.isin(shells, np.asarray(list(far_shells), np.int64))
    return np.sort(r[keep])


def cap_min_y(key_direction: np.ndarray, cap_rows: Sequence[int]) -> float:
    """The smallest y of the cap rows' directions."""
    rows = np.asarray(cap_rows, np.int64).reshape(-1)
    if rows.size == 0:
        raise ValueError("no cap rows")
    return float(np.asarray(key_direction, np.float64)[rows, 1].min())


# -- the network's input -------------------------------------------------------------------------

def features(bucket: BucketTable, groups: GroupTable, rig_centre: Sequence[float],
             unit_radius: float) -> np.ndarray:
    """float32 (E * G, FEATURE_DIM), row e * G + g. Per row: d (3), log(dist / unit_radius), radius / dist,
    (centroid - rig_centre) / unit_radius (3), normal (3), cone, log1p(area / mean area), triangles / 64,
    dot(d, normal), then sin and cos of 2^k pi d_i for k = 0, 1, 2 and i = 0, 1, 2 (18). d is unit(centre - rig_centre)."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    unit = float(unit_radius)
    if not (math.isfinite(unit) and unit > 0.0):
        raise ValueError(f"unit_radius must be a finite positive length, got {unit_radius!r}")
    centre = np.asarray(bucket.centre, np.float64).reshape(-1, 3)
    radius = np.asarray(bucket.radius, np.float64)
    delta = centre - rig
    dist = np.linalg.norm(delta, axis=1)
    if not (dist > 0.0).all():
        raise ValueError("an entry centre coincides with the rig centre")
    d = delta / dist[:, None]
    centroid = np.asarray(groups.centroid, np.float64).reshape(-1, 3)
    normal = np.asarray(groups.normal, np.float64).reshape(-1, 3)
    cone = np.asarray(groups.cone, np.float64)
    area = np.asarray(groups.area, np.float64)
    triangles = np.asarray(groups.triangles, np.float64)
    mean_area = float(area.mean())
    if not (mean_area > 0.0):
        raise ValueError("the mean group area must be positive")
    e_count, g_count = centre.shape[0], centroid.shape[0]

    def per_group(values: np.ndarray) -> np.ndarray:
        return np.broadcast_to(values, (e_count, g_count, values.shape[-1]))

    def per_entry(values: np.ndarray) -> np.ndarray:
        return np.broadcast_to(values[:, None, None], (e_count, g_count, 1))

    d_block = np.broadcast_to(d[:, None, :], (e_count, g_count, 3))
    normal_block = np.broadcast_to(normal[None, :, :], (e_count, g_count, 3))
    fourier: List[np.ndarray] = []
    for k in range(3):
        for i in range(3):
            angle = (2.0 ** k) * math.pi * d[:, i]
            fourier.append(np.sin(angle))
            fourier.append(np.cos(angle))
    fourier_block = np.broadcast_to(np.stack(fourier, axis=1)[:, None, :], (e_count, g_count, 18))
    block = np.concatenate([
        d_block,
        per_entry(np.log(dist / unit)),
        per_entry(radius / dist),
        per_group((centroid - rig) / unit),
        normal_block,
        np.broadcast_to(cone[None, :, None], (e_count, g_count, 1)),
        np.broadcast_to(np.log1p(area / mean_area)[None, :, None], (e_count, g_count, 1)),
        np.broadcast_to((triangles / MAX_GROUP)[None, :, None], (e_count, g_count, 1)),
        np.sum(d_block * normal_block, axis=2, keepdims=True),
        fourier_block,
    ], axis=2)
    return block.reshape(e_count * g_count, FEATURE_DIM).astype(np.float32)


# -- training rules ------------------------------------------------------------------------------

def visible_labels(share_max: np.ndarray) -> np.ndarray:
    """float32: 1.0 where share_max is above 0, 0.0 otherwise; NaN stays NaN."""
    s = np.asarray(share_max, np.float64)
    out = np.where(s > 0.0, 1.0, 0.0).astype(np.float32)
    out[np.isnan(s)] = np.nan
    return out


def trainable_mask(share_max: np.ndarray, removable: np.ndarray) -> np.ndarray:
    """bool (E, G): share_max is finite and the group is removable."""
    return np.isfinite(np.asarray(share_max, np.float64)) & np.asarray(removable, bool)


def inner_entries(bucket: BucketTable, traced: np.ndarray, fraction: float) -> Tuple[np.ndarray, np.ndarray]:
    """(fit_entries, calibration_entries), both ascending, over the entries with traced > 0. Calibration is the top
    `fraction` by centre y (ties: the lower index first), taken as floor(fraction x count), at least 1 and leaving at
    least 1 for the fit. ValueError when fewer than two entries are traced or fraction is outside (0, 1]."""
    if not (0.0 < float(fraction) <= 1.0):
        raise ValueError(f"fraction must be in (0, 1], got {fraction!r}")
    t = np.asarray(traced, np.int64).reshape(-1)
    y = np.asarray(bucket.centre, np.float64).reshape(-1, 3)[:, 1]
    if t.shape != y.shape:
        raise ValueError(f"traced has {t.size} entries, the bucket has {y.size}")
    usable = np.flatnonzero(t > 0)
    if usable.size < 2:
        raise ValueError("at least two traced entries are needed to split a fit from a calibration")
    if not np.isfinite(y[usable]).all():
        raise ValueError("a traced entry has a non-finite centre y")
    order = sorted(usable.tolist(), key=lambda e: (-float(y[e]), e))
    size = min(max(int(math.floor(float(fraction) * usable.size)), 1), usable.size - 1)
    calibration = np.sort(np.asarray(order[:size], np.int64))
    fit = np.sort(np.asarray(order[size:], np.int64))
    return fit, calibration


def calibrate_threshold(probs: np.ndarray, share_max: np.ndarray, removable: np.ndarray, budget: float) -> float:
    """Over (E, G) calibration entries: per entry, removable finite groups sorted by ascending prob (ties by group id),
    accumulating share_max; the entry's limit is the prob of the first group that takes the sum above `budget`, or
    math.inf if none does. Returns the smallest limit over the entries (math.inf when there are none)."""
    p = np.asarray(probs, np.float64)
    s = np.asarray(share_max, np.float64)
    if p.shape != s.shape:
        raise ValueError(f"probs {p.shape} and share_max {s.shape} differ")
    rem = np.broadcast_to(np.asarray(removable, bool), s.shape)
    limit = math.inf
    for e in range(s.shape[0]):
        cand = np.flatnonzero(rem[e] & np.isfinite(s[e]))
        if cand.size == 0:
            continue
        if not np.isfinite(p[e, cand]).all():
            raise ValueError(f"entry {e}: a removable group has a non-finite prob")
        order = sorted(cand.tolist(), key=lambda g: (float(p[e, g]), g))
        total = 0.0
        entry_limit = math.inf
        for g in order:
            total += float(s[e, g])
            if total > budget:
                entry_limit = float(p[e, g])
                break
        limit = min(limit, entry_limit)
    return float(limit)


def mask_from_probs(probs: np.ndarray, tau: float, removable: np.ndarray) -> np.ndarray:
    """bool (E, G): prob below tau and removable. NaN probs are never removed."""
    return (np.asarray(probs, np.float64) < float(tau)) & np.asarray(removable, bool)


def worst_of_seeds(rows: Sequence[Mapping[str, Any]], lower_is_better: Sequence[str],
                   higher_is_better: Sequence[str]) -> Dict[str, float]:
    """Per lower-is-better key the max over rows, per higher-is-better key the min. NaN in any row gives NaN."""
    rows = list(rows)
    if not rows:
        raise ValueError("no seed rows")
    out: Dict[str, float] = {}
    for keys, pick in ((lower_is_better, max), (higher_is_better, min)):
        for key in keys:
            values = [float(r[key]) for r in rows]
            out[key] = math.nan if any(math.isnan(v) for v in values) else float(pick(values))
    return out
