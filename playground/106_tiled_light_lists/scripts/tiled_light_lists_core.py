"""
Idea 106 (a learned light list per screen tile from the camera position): the gate sentence (REDESIGNED 2026-11-13), its
note, its GateSpec, the synthetic scene per mesh (lights and camera rows, fixed seeds), the screen tiles, the network
features, the threshold rule, the two ablation probability tables, the tool's CSV reader and the pure guards (the
network-must-decide guard and the baseline-share check). Numbers in, numbers out; numpy only, no import of another idea
(only the engine's gate_spec, as idea 97's pick_core does). Plan: .ignore/implementation/plan_tiled_light_lists.md.

    GATE, DECLARED, GATE_SPEC     the redesigned gate sentence (plan section 2, verbatim), its tag and its GateSpec
    mesh_seed, mesh_extent        the per-mesh seed and the scene radius (the mesh's extent about its rig centre)
    obj_vertices                  the vertices of a merged mesh (OBJ 'v' lines), for the extent
    split_lights, split_views     deterministic synthetic lights and camera rows (plan 3.2)
    read_poses_cameras            the held-out camera rows of a mesh, from idea 95's poses CSV (plan 3.2)
    tile_rects                    the screen tiles, row-major (plan 3.1)
    tile_features                 the 7 network inputs per (view, tile) (plan 3.3)
    choose_tau                    the largest tau whose list drops at most `budget` of the visible pairs (plan 3.3)
    const_probs, distance_probs   the two ablation tables: a camera-independent prior and a distance rule (plan 3.3)
    reference_inside              numpy reference of the tile frustum test, for the tests (plan 3.1)
    write_cameras, write_lights   the CSV inputs of the tool (plan 3.5)
    read_arm_csv                  the tool's PREFIX_lights.csv: (header, rows) (plan 3.5)
    header_problems, rows_problems   the header and the (view, arm) coverage checks of that file
    arm_stats, degenerate_problems, kept_share_problems   the network-must-decide guard and the baseline-share check (plan 2)
"""
from __future__ import annotations

import csv
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED: the owner
# confirms or changes it by multiple choice; it is tagged [ambigious] [need revision] until then.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own "
        "synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) "
        "and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's "
        "held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a "
        "seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 "
        "seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light "
        "list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with "
        "keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the "
        "exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the "
        "upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across "
        "the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of "
        "at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is "
        "not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and "
        "seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair "
        "on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is "
        "recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as "
        "fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the "
        "exact kept share per shell are reported only, never gated.")
DECLARED = "REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision] (plan_tiled_light_lists.md section 2)"

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact per-tile frustum test of every light (the usual tiled light culling pass, CPU, single thread), on the "
             "same tile frusta and the same held-out views of each mesh",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned list build) / (exact build), each mesh with its own lights, networks and views, with a "
          "percentile CI from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, "
          "10000, seed 20261109); the tier's pooled A/A control (full_b / full, the same statistic) is read before the gate; "
          "the constant and distance-rule ratios, the holes and the lights tested are reported, never gated")

# -- the fixed scene and the tile grid (plan 3.1 and 3.2) --------------------------------------------------------------

IMAGE_W = 1024
IMAGE_H = 1024
TILE = 64
LIGHTS = 128
FOVY_DEG = 45.0
CAP_Y_MAX = 0.7         # directions with y above this are not used (idea 95's held-out cap)
SCENE_SEED = 20261106   # the light set of each mesh (offset by the mesh's name)
CALIB_SEED = 20261110   # calibration views (threshold only)
TRAIN_SEED = 20261111   # training views (labels of the network)
LIGHT_RADIUS_SHARE = (0.05, 0.15)


def mesh_seed(base: int, mesh: str) -> int:
    """A fixed seed per mesh: the base seed plus a hash of the mesh's name, below 2**31. Deterministic across runs."""
    return (int(base) + zlib.crc32(str(mesh).encode("utf-8"))) % (2 ** 31)


def obj_vertices(path: Any) -> np.ndarray:
    """(N, 3) float64 vertices of an OBJ file (its 'v' lines). ValueError when the file holds none."""
    rows = []
    with Path(path).open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                parts = line.split()
                if len(parts) < 4:
                    raise ValueError(f"a vertex line with fewer than 3 coordinates in {path}")
                rows.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if not rows:
        raise ValueError(f"no vertices in {path}")
    return np.asarray(rows, np.float64)


def mesh_extent(vertices: Any, centre: Sequence[float]) -> float:
    """The largest distance from `centre` to a vertex: the radius of the scene around the rig centre. ValueError when it is
    not positive and finite."""
    v = np.asarray(vertices, np.float64).reshape(-1, 3)
    radius = float(np.linalg.norm(v - np.asarray(centre, np.float64).reshape(3), axis=1).max())
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError("the mesh extent about the rig centre is not positive")
    return radius


def split_lights(seed: int, count: int, centre: Sequence[float], region_radius: float,
                 radius_share: Tuple[float, float] = LIGHT_RADIUS_SHARE) -> np.ndarray:
    """(count, 4) float32: x, y, z and radius of each synthetic point light, uniform in a ball of `region_radius` around
    `centre`; each radius is a share of the region in `radius_share` (so a light covers a few tiles from the far shells).
    Fixed seed, so every run has the same lights. ValueError for a bad count or radius."""
    if int(count) < 1 or not (float(region_radius) > 0.0):
        raise ValueError("count must be at least 1 and region_radius positive")
    rng = np.random.default_rng(int(seed))
    dirs = rng.normal(size=(int(count), 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    r = float(region_radius) * rng.uniform(0.0, 1.0, size=int(count)) ** (1.0 / 3.0)
    pos = np.asarray(centre, np.float64).reshape(3) + dirs * r[:, None]
    lo, hi = float(radius_share[0]), float(radius_share[1])
    radius = float(region_radius) * rng.uniform(lo, hi, size=int(count))
    return np.column_stack([pos, radius]).astype(np.float32)


def split_views(seed: int, count: int, centre: Sequence[float], distances: Sequence[float]) -> np.ndarray:
    """(count, 7) float64 camera rows px, py, pz, tx, ty, tz, fovy (degrees): a random direction from `centre`, a distance
    from the shells, the target at `centre`. Fixed seed. ValueError for no shell or a non-positive distance."""
    shells = np.asarray(distances, np.float64).reshape(-1)
    if shells.size == 0 or not (shells > 0.0).all():
        raise ValueError("distances must be a non-empty list of positive numbers")
    rng = np.random.default_rng(int(seed))
    dirs = cap_directions(rng, int(count))
    d = shells[rng.integers(0, shells.size, size=int(count))]
    c = np.asarray(centre, np.float64).reshape(3)
    eye = c + dirs * d[:, None]
    target = np.broadcast_to(c, eye.shape)
    fovy = np.full((int(count), 1), FOVY_DEG)
    return np.column_stack([eye, target, fovy])


def cap_directions(rng: Any, count: int) -> np.ndarray:
    """(count, 3) unit directions with y <= CAP_Y_MAX (idea 95's held-out cap excludes the top): drawn from the generator,
    the ones above the cap are redrawn, so the result is fixed by the seed."""
    out = np.empty((0, 3))
    while out.shape[0] < count:
        dirs = rng.normal(size=(count, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        out = np.vstack([out, dirs[dirs[:, 1] <= CAP_Y_MAX]])
    return out[:count]


def split_view_offsets(seed: int, count: int, radius: float, share: float) -> np.ndarray:
    """(count, 3) float64 offsets of the light ball per view: uniform in a ball of radius share * radius about zero. It is
    applied to the lights of each view (the tool moves them, untimed), so the lit tiles move across the screen. Fixed seed.
    ValueError for a non-positive radius or a share outside (0, 1]."""
    if not (float(radius) > 0.0) or not (0.0 < float(share) <= 1.0):
        raise ValueError("radius must be positive and the share in (0, 1]")
    rng = np.random.default_rng(int(seed))
    dirs = rng.normal(size=(int(count), 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    r = float(radius) * float(share) * rng.uniform(0.0, 1.0, size=int(count)) ** (1.0 / 3.0)
    return dirs * r[:, None]


def read_poses_cameras(path: Any, indices: Sequence[int]) -> np.ndarray:
    """(len(indices), 7) float64 camera rows (px, py, pz, tx, ty, tz, fovy) of the poses CSV rows with these `index` values,
    in the order given. The CSV has one '#' comment line, then the header index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,... ValueError
    for a missing header column, a missing index, an up vector other than (0, 1, 0), or a repeated index."""
    wanted = [int(i) for i in indices]
    if len(set(wanted)) != len(wanted):
        raise ValueError("a held-out index is asked for twice")
    with Path(path).open("r", encoding="utf-8", newline="") as fh:
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
    reader = csv.DictReader(lines)
    need = ["index", "px", "py", "pz", "tx", "ty", "tz", "ux", "uy", "uz", "fovy"]
    if reader.fieldnames is None or any(k not in reader.fieldnames for k in need):
        raise ValueError(f"{path} lacks the columns {need}")
    by_index: Dict[int, Dict[str, str]] = {}
    for row in reader:
        by_index[int(row["index"])] = row
    out = np.empty((len(wanted), 7), np.float64)
    for k, i in enumerate(wanted):
        if i not in by_index:
            raise ValueError(f"{path} has no row with index {i}")
        r = by_index[i]
        if (float(r["ux"]), float(r["uy"]), float(r["uz"])) != (0.0, 1.0, 0.0):
            raise ValueError(f"{path} row {i}: the up vector is not (0, 1, 0)")
        out[k] = [float(r[c]) for c in ("px", "py", "pz", "tx", "ty", "tz", "fovy")]
    return out


def tile_rects(width: int = IMAGE_W, height: int = IMAGE_H, tile: int = TILE) -> np.ndarray:
    """(T, 4) int64 pixel rectangles x0, y0, x1, y1 of the tiles, row-major (t = ty * tiles_across + tx). ValueError when the
    image is not a whole number of tiles."""
    if width % tile or height % tile:
        raise ValueError(f"the {width} x {height} image is not a whole number of {tile} px tiles")
    across, down = width // tile, height // tile
    out = np.zeros((across * down, 4), np.int64)
    for j in range(down):
        for i in range(across):
            out[j * across + i] = (i * tile, j * tile, (i + 1) * tile, (j + 1) * tile)
    return out


def tile_features(cameras: Any, rects: Any, width: int, height: int, centre: Any,
                  region_radius: float) -> np.ndarray:
    """(V, T, 7) float32 network inputs per camera row and tile: unit(eye - centre) (3), log(|eye - centre| / region_radius)
    (1), the tile centre u and v in [0, 1] (2), and 1.0 (bias). `centre` is one (3,) point or one (V, 3) point per view (the
    light ball's centre of that view). ValueError for an eye at its centre or a bad radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    rc = np.asarray(rects, np.int64).reshape(-1, 4)
    if not (float(region_radius) > 0.0):
        raise ValueError("region_radius must be positive")
    ctr = np.asarray(centre, np.float64).reshape(-1, 3)
    if ctr.shape[0] not in (1, cam.shape[0]):
        raise ValueError("centre must be one point or one point per camera row")
    d = cam[:, :3] - ctr
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any():
        raise ValueError("a camera eye lies at the scene centre, which has no direction")
    unit = d / r[:, None]
    logr = np.log(r / float(region_radius))
    u = (rc[:, 0] + rc[:, 2]) / 2.0 / float(width)
    v = (rc[:, 1] + rc[:, 3]) / 2.0 / float(height)
    feat = np.empty((cam.shape[0], rc.shape[0], 7), np.float64)
    feat[:, :, 0:3] = unit[:, None, :]
    feat[:, :, 3] = logr[:, None]
    feat[:, :, 4] = u[None, :]
    feat[:, :, 5] = v[None, :]
    feat[:, :, 6] = 1.0
    return feat.astype(np.float32)


def choose_tau(probs: Any, visible: Any, budget: float) -> float:
    """The largest tau whose learned list drops at most `budget` of the visible pairs over the calibration views.

    probs (V, T, L) are the keep probabilities, visible (V, T, L) bool the exact lists. A pair is dropped when its probability
    is below tau, so the dropped count is the number of visible probabilities below tau: it only grows with tau, and it
    changes only at a visible probability. The candidates are 0 and the visible probabilities, sorted ascending, and a binary
    search keeps the largest candidate whose dropped share is at most `budget`. Candidate 0 always qualifies. With no visible
    pair the largest probability is returned (every pair qualifies). ValueError for a negative budget or mismatched shapes."""
    p = np.asarray(probs, np.float64)
    vis = np.asarray(visible, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if p.ndim != 3 or p.shape != vis.shape:
        raise ValueError(f"probs {p.shape} and visible {vis.shape} must be the same (V, T, L) array")
    pv = np.sort(p[vis])
    total = int(pv.size)
    if total == 0:
        return float(p.max()) if p.size else 0.0
    allowed = float(budget) * total
    candidates = np.unique(np.concatenate([[0.0], pv]))
    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        dropped = int(np.searchsorted(pv, candidates[mid], side="left"))
        if dropped <= allowed:
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


def const_probs(visible: Any) -> np.ndarray:
    """(T, L) float32 ablation prior: the share of views in which each (tile, light) pair is exactly visible (the training
    labels averaged over views). It ignores the camera, so it is the constant list. ValueError for a non-3D input."""
    vis = np.asarray(visible, bool)
    if vis.ndim != 3 or vis.shape[0] < 1:
        raise ValueError("visible must be a non-empty (V, T, L) array")
    return vis.mean(axis=0).astype(np.float32)


def eye_light_distances(cameras: Any, lights: Any, offsets: Any = None) -> np.ndarray:
    """(V, L) float64 distances from each camera eye to each light centre of its view (the light centres moved by the view's
    offset, when given)."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    off = np.zeros((cam.shape[0], 3)) if offsets is None else np.asarray(offsets, np.float64).reshape(-1, 3)
    centres = lt[None, :, :3] + off[:, None, :]
    return np.linalg.norm(cam[:, None, :3] - centres, axis=2)


def distance_probs(cameras: Any, lights: Any, tiles: int, dmax: float, offsets: Any = None) -> np.ndarray:
    """(V, T, L) float32 ablation rule: the keep score 1 - d / dmax, clipped to [0, 1], where d is the eye-to-light distance.
    It ignores the tile, so it is the distance rule. `dmax` is fixed on the calibration views (see calibrate). ValueError for a
    dmax that is not positive."""
    if not (float(dmax) > 0.0):
        raise ValueError("dmax must be positive")
    d = eye_light_distances(cameras, lights, offsets)
    p = np.clip(1.0 - d / float(dmax), 0.0, 1.0).astype(np.float32)
    return np.broadcast_to(p[:, None, :], (p.shape[0], int(tiles), p.shape[1])).copy()


def reference_inside(camera: Sequence[float], rects: Any, width: int, height: int, lights: Any) -> np.ndarray:
    """(T, L) bool reference of the tile frustum test of plan 3.1 for one camera row (px, py, pz, tx, ty, tz, fovy degrees):
    the four side planes through the eye, unit inward normals, and the conservative sphere test. Loops, for the tests only."""
    cam = np.asarray(camera, np.float64).reshape(7)
    rc = np.asarray(rects, np.int64).reshape(-1, 4)
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    eye, target = cam[:3], cam[3:6]
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 1.0, 0.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    tan_y = np.tan(np.radians(cam[6]) / 2.0)
    tan_x = tan_y * float(width) / float(height)

    def ray(ndc_x: float, ndc_y: float) -> np.ndarray:
        return fwd + ndc_x * tan_x * right + ndc_y * tan_y * up

    def nx(px: float) -> float:
        return 2.0 * px / float(width) - 1.0

    def ny(py: float) -> float:
        return 1.0 - 2.0 * py / float(height)

    out = np.zeros((rc.shape[0], lt.shape[0]), bool)
    for t, (x0, y0, x1, y1) in enumerate(rc):
        corners = [ray(nx(x0), ny(y0)), ray(nx(x1), ny(y0)), ray(nx(x1), ny(y1)), ray(nx(x0), ny(y1))]
        mid = ray(nx((x0 + x1) / 2.0), ny((y0 + y1) / 2.0))
        normals = []
        for k in range(4):
            n = np.cross(corners[k], corners[(k + 1) % 4])
            n /= np.linalg.norm(n)
            if float(n @ mid) < 0.0:
                n = -n
            normals.append(n)
        for l, (cx, cy, cz, rad) in enumerate(lt):
            dvec = np.array([cx, cy, cz]) - eye
            out[t, l] = all(float(n @ dvec) >= -rad for n in normals)
    return out


def write_cameras(path: Any, cameras: Any) -> Path:
    """Writes the camera CSV the tool reads: header px,py,pz,tx,ty,tz,fovy, one row per camera. Returns the path."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["px,py,pz,tx,ty,tz,fovy"] + [",".join(f"{v:.9g}" for v in row) for row in cam]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def write_offsets(path: Any, offsets: Any) -> Path:
    """Writes the per-view light offsets the tool reads: header dx,dy,dz, one row per camera row. Returns the path."""
    off = np.asarray(offsets, np.float64).reshape(-1, 3)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["dx,dy,dz"] + [",".join(f"{v:.9g}" for v in row) for row in off]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def write_lights(path: Any, lights: Any) -> Path:
    """Writes the light CSV the tool reads: header x,y,z,radius, one row per light. Returns the path."""
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["x,y,z,radius"] + [",".join(f"{v:.9g}" for v in row) for row in lt]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def grid_shape(width: int = IMAGE_W, height: int = IMAGE_H, tile: int = TILE) -> Tuple[int, int]:
    """(tiles across, tiles down)."""
    return width // tile, height // tile


# -- the tool's output file (plan 3.5) ---------------------------------------------------------------------------------

COLUMNS = ["view", "arm", "tests", "kept_pairs", "lit_tiles", "holes", "list_hash", "median_ns", "min_ns"]
_TOKEN = re.compile(r"(\w+)=(\S+)")


def read_arm_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_lights.csv: (header, rows). The header is the '#' lines: `key=value` tokens, and the renderer and vendor lines
    whole (they hold spaces). Each row: view, arm, tests, kept_pairs, holes (ints), list_hash (int from hex), median_ns and
    min_ns (floats). ValueError for a missing column, a bad number or a bad hash."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.rstrip("\r\n")
            if s.startswith("#"):
                text = s[1:].strip()
                if text.startswith("renderer=") or text.startswith("vendor="):
                    key, _, value = text.partition("=")
                    header[key] = value
                else:
                    header.update({k: v for k, v in _TOKEN.findall(text)})
            elif s.strip():
                body.append(s)
    if not body or [c.strip() for c in body[0].split(",")] != COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for line in body[1:]:
        parts = line.split(",")
        if len(parts) != len(COLUMNS):
            raise ValueError(f"{path}: a row with {len(parts)} fields: {line!r}")
        r = dict(zip(COLUMNS, parts))
        rows.append({"view": int(r["view"]), "arm": r["arm"], "tests": int(r["tests"]),
                     "kept_pairs": int(r["kept_pairs"]), "lit_tiles": int(r["lit_tiles"]), "holes": int(r["holes"]),
                     "list_hash": int(r["list_hash"], 16), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"])})
    return header, rows


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, inner: int,
                    allow_battery: bool = False) -> List[str]:
    """Every header problem except the renderer (checked by the flow). Empty when the header is as asked."""
    need = ["adjacent_same_unit", "order_seed", "warmup", "repeats", "picks", "power_start", "power_end"]
    missing = [k for k in need if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    if header["adjacent_same_unit"] != "0":
        problems.append(f"adjacent_same_unit is {header['adjacent_same_unit']!r}: two draws of one unit were back to back")
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("picks", inner)):
        if str(header[key]) != str(int(want)):
            problems.append(f"{key} {header[key]!r}, expected {int(want)}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def rows_problems(rows: Sequence[Mapping[str, Any]], views: int, arms: Sequence[str]) -> List[str]:
    """Empty when the rows hold exactly one row for every (view, arm) with view in range(views), and nothing else."""
    seen: Dict[Tuple[int, str], int] = {}
    for r in rows:
        key = (int(r["view"]), str(r["arm"]))
        seen[key] = seen.get(key, 0) + 1
    want = {(v, a) for v in range(int(views)) for a in arms}
    problems: List[str] = []
    extra = sorted(k for k in seen if k not in want)
    if extra:
        problems.append(f"rows for unasked (view, arm) {extra[:5]}")
    repeated = sorted(k for k, n in seen.items() if n > 1)
    if repeated:
        problems.append(f"repeated (view, arm) {repeated[:5]}")
    missing = sorted(want - set(seen))
    if missing:
        problems.append(f"missing (view, arm) {missing[:5]} ({len(missing)} in all)")
    return problems


# -- the network-must-decide guard and the baseline share (plan 2) -----------------------------------------------------

def arm_stats(rows: Sequence[Mapping[str, Any]], arm: str, views: int) -> Dict[str, np.ndarray]:
    """Per-view arrays of one arm in view order: tests, kept, lit, holes (int64), list_hash (uint64) and median (float64).
    ValueError unless the arm has exactly one row per view."""
    by_view: Dict[int, Mapping[str, Any]] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        v = int(r["view"])
        if v in by_view:
            raise ValueError(f"arm {arm!r} repeats view {v}")
        by_view[v] = r
    if sorted(by_view) != list(range(int(views))):
        raise ValueError(f"arm {arm!r} does not cover views 0..{int(views) - 1}")
    order = range(int(views))
    return {"tests": np.asarray([by_view[v]["tests"] for v in order], np.int64),
            "kept": np.asarray([by_view[v]["kept_pairs"] for v in order], np.int64),
            "lit": np.asarray([by_view[v]["lit_tiles"] for v in order], np.int64),
            "holes": np.asarray([by_view[v]["holes"] for v in order], np.int64),
            "hash": np.asarray([by_view[v]["list_hash"] for v in order], np.uint64),
            "median": np.asarray([by_view[v]["median_ns"] for v in order], np.float64)}


def degenerate_problems(nets: Mapping[str, Mapping[str, np.ndarray]], full: Mapping[str, np.ndarray], pairs: int) -> List[str]:
    """The network-must-decide guard for one mesh. `nets[name]` holds the arm_stats of one learned arm, `full` those of the
    exact baseline, `pairs` the tile-light pairs per view. A reason per arm when, on every held-out view, the learned list
    (a) is the same list (same hash) on every view, (b) keeps none or all of the pairs, or (c) skips no pair (its tests equal
    the baseline's tests). Empty when the network decided something."""
    problems: List[str] = []
    full_tests = np.asarray(full["tests"], np.int64)
    for name, s in nets.items():
        hashes = np.asarray(s["hash"], np.uint64)
        kept = np.asarray(s["kept"], np.int64)
        tests = np.asarray(s["tests"], np.int64)
        if tests.shape != full_tests.shape:
            raise ValueError(f"{name}: {tests.size} views, the baseline has {full_tests.size}")
        if hashes.size > 1 and np.unique(hashes).size == 1:
            problems.append(f"{name}: the same list on all {hashes.size} held-out views")
        if ((kept == 0) | (kept == int(pairs))).all():
            problems.append(f"{name}: keeps or drops every pair on every held-out view")
        if (tests == full_tests).all():
            problems.append(f"{name}: skips no pair on any held-out view (tests equal the baseline's)")
    return problems


def kept_share_problems(kept_full: Sequence[float], pairs: int, low: float, high: float) -> List[str]:
    """Empty when the exact list keeps between `low` and `high` of the pairs on average over the views: a list near empty
    means the lights are not seen, a list near full means the culling does no work."""
    mean = float(np.mean(np.asarray(kept_full, np.float64))) / float(pairs)
    if not (float(low) <= mean <= float(high)):
        return [f"the exact list keeps {100.0 * mean:.3f} % of the pairs on average, outside [{100.0 * low:.2f} %, "
                f"{100.0 * high:.2f} %]: the baseline does no real culling work at these views"]
    return []


# Rule-9 lint (random draws only inside split_*/train_* functions, 2026-11-14): the seeded view offsets are a data split; the old name stays an alias.
view_offsets = split_view_offsets
