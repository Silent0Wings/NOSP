"""
Idea 164 (idea 148 with a wide pose table): pure functions. Numbers in, numbers out; numpy only.
Idea 106's core is loaded by path for its tile rectangles, its reference tile test, its CSV header and row checks and its
kept-share check; nothing of another idea is edited or copied. No network, no model: the table is built by geometry.
Plan: .ignore/implementation/plan_tiled_lights_wide_pose_table.md.

    GATE, DECLARED, GATE_SPEC          the gate sentence, its tag, its GateSpec (the gated arm is a table, not a model)
    camera_basis, boundary_planes      the view basis and the across + 1, down + 1 boundary planes (the tool's BuildPlanes)
    binned_mask, brute_mask            the (tiles, lights) kept pairs by the separable build and by the per-tile test
    cube_cell, pose_features, pose_key the table key of a view, as the tool computes it
    pose_from_cell, camera_space       a pose of a cell (the tool's PoseFromCell) and a point in its camera space
    view_ranges                        the table's ranges (log distance, sideways shift) from the training views
    read_table, cell_mask              the table file and one cell's kept pairs
    read_time_csv, header_problems, arm_stats, read_phases, read_fill_stats   the tool's files
    room, hit_share, growth, pooled_share   the reported numbers
    worst_seed_median_ci               the gate statistic: per mesh the worst of its seeds, each against its own baseline
    scaled_run_seconds, scaled_fill_seconds, estimate_minutes   the full-run estimate, scaled from idea 148's full run
    reported_arm_rows                  the rows of reported_arms.json (tools/runq/reported_arms.py)
    pin_problems                       the pinned inputs
"""
from __future__ import annotations

import csv
import importlib.util
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_HERE = Path(__file__).resolve()
PLAYGROUND = _HERE.parents[2]
_SHARED = PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

CORE106 = PLAYGROUND / "106_tiled_light_lists" / "scripts" / "tiled_light_lists_core.py"


def _load(name: str, path: Path) -> Any:
    """A file of another idea under a private name, loaded once (never edited, never copied)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


Q106 = _load("idea106_core", CORE106)

# -- the gate (DECLARED by the owner 2026-11-19: the standard gate with the plain arm as its whole-frame counterpart) ------------

ROOM_MIN = 0.02          # the pre-check: under this room in any tier the flow ends INCOMPLETE
HIT_SHARE_MIN = 0.5      # the table must serve at least this share of a tier's held-out views
GROWTH_UNEARNED = 0.10   # a PASS is unearned when the table lists hold more than this share of extra pairs

GATE = ("the standard gate with the plain arm as its whole-frame counterpart: for every size tier (T100k, T250k, T500k), on "
        "each of idea 96's 9 merged meshes with idea 106's light set (128 point lights) and the held-out far cap views of idea "
        "140's run (read from its recorded run and pinned), each mesh entering with its worst of the 3 draw-order seeds, the "
        "median over the tier's meshes of the method's whole cost (the table arm: the pose key of the view; on a hit the cell's "
        "conservative per-tile light lists copied out, on a miss the binned build; then the per-tile light loop over the lists; "
        "then the upload of the tile grid and the light index list to two GL buffers; every cost counted) is below 1 against "
        "the binned baseline (the view's boundary planes, every light tested against them, the per-tile lists from column and "
        "row bit sets, the same per-tile light loop, the same upload) AND below 1 against the plain arm (every tile's light loop "
        "over all lights of the scene, with no list build, no lookup and no hand-off upload), and the upper end of the 95 % "
        "bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is "
        "below 1 against each of the two; the table arm misses no (tile, light) pair of the exact lists on any held-out view "
        "of the tier; and the table serves at least half of the tier's held-out views, else INCOMPLETE. The pooled A/A control "
        "(the binned build timed twice, alternating) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, "
        "and the renderer must be the RTX 3080; if one of these fails, the verdict is INCOMPLETE. A PASS is recorded unearned "
        "when a tier's table lists hold more than 10 % more pairs than the exact lists, or when its table arm, timed as single "
        "calls with the cell evicted from the CPU cache before each call, is not faster than the binned build timed as single "
        "calls. The 16 x 4 x 4 layout, the narrow table of idea 148, the exact lists (oracle), the table memory, the list growth "
        "and the cold calls are reported only.")
DECLARED = ("DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, PLAYGROUND_RULES sections 16 "
            "and 17)")
UNITS_EXPECTED = 3
SEEDS = (1337, 2024, 7)           # the draw-order seeds of the timing; a mesh enters with its worst of these
TABLE_MB_LIMIT = 512.0           # per mesh, MiB (the tool's --max-mb)
ESTIMATE_LIMIT_MIN = 180.0       # a full run estimated over 3 hours is stopped loudly (owner, 2026-11-18)

# The timed arms of the tool, in the tool's order (the flow's rows must hold exactly these).
ARM_GATED = "table_wide"          # the method: the layout `table` of the config
ARM_BINNED = "binned"             # the gated baseline
ARM_CONTROL = "binned_b"          # the A/A twin of the binned build: a control, not a method
ARM_EXACT = "oracle"              # the finished exact lists copied out: a lower bound, not a method
ARM_PLAIN = "plain"               # the second baseline: no tiling at all
ARMS = ("binned", "binned_b", "oracle", "plain", "table_wide", "table_16x4x4", "table_narrow148")

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_binned", "<", 1.0), Criterion("ci_upper_vs_binned", "<", 1.0),
              Criterion("median_ratio_vs_plain", "<", 1.0), Criterion("ci_upper_vs_plain", "<", 1.0),
              Criterion("missed_pairs", "<=", 0.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="two baselines on the same held-out views, timed in the same rounds: the binned tile light list build (boundary "
             "planes, column and row bit sets, CPU, single thread, AVX2) with the same per-tile light loop and upload, and the "
             "plain arm (every tile's loop over all lights, no build, no lookup, no upload)",
    notes="one row per size tier: the median over the tier's 3 merged meshes of the pooled whole-cost ratio of the table arm "
          "against each baseline, each mesh at its worst of 3 draw-order seeds (per baseline), with a percentile CI from "
          "resampling the shared cap direction ids jointly across the tier's meshes (10000, seed 20261109), and the table "
          "arm's missed pairs summed over the tier's held-out views (must be 0). The tier's pooled A/A control and the table's "
          "hit share (at least 50 %) are read before the gate. The gated arm is a table built by geometry, not a trained "
          "model (model_scored False); there is no network anywhere in this idea")

LIGHTS = Q106.LIGHTS
WORLD_UP = np.array([0.0, 1.0, 0.0])


# -- the tile test: boundary planes, the binned build, the brute-force build (float64 references) ---------------------------

def camera_basis(camera: Sequence[float], width: int, height: int) -> Dict[str, Any]:
    """Idea 106's MakeView for one camera row (px, py, pz, tx, ty, tz, fovy degrees): eye, unit forward, right, up and the
    half extents of the image plane. ValueError for a view axis of no length or along the world up."""
    cam = np.asarray(camera, np.float64).reshape(7)
    eye = cam[:3]
    fwd = cam[3:6] - eye
    n = float(np.linalg.norm(fwd))
    if not n > 0.0:
        raise ValueError("the camera target is at its eye")
    fwd = fwd / n
    right = np.cross(fwd, WORLD_UP)
    rn = float(np.linalg.norm(right))
    if not rn > 0.0:
        raise ValueError("the view axis is along the world up")
    right = right / rn
    tan_y = math.tan(math.radians(float(cam[6])) / 2.0)
    return {"eye": eye, "forward": fwd, "right": right, "up": np.cross(right, fwd), "tan_y": tan_y,
            "tan_x": tan_y * float(width) / float(height)}


def boundary_planes(view: Mapping[str, Any], width: int, height: int, tile: int) -> Tuple[np.ndarray, np.ndarray]:
    """(across + 1, 3) and (down + 1, 3) unit normals of the planes through the eye and the image columns px = i * tile
    (normal to the right of the image) and rows py = j * tile (normal down the image). ValueError unless whole tiles."""
    if width % tile or height % tile:
        raise ValueError(f"the {width} x {height} image is not a whole number of {tile} px tiles")
    across, down = width // tile, height // tile
    ax = (2.0 * np.arange(across + 1) * tile / float(width) - 1.0) * view["tan_x"]
    by = (1.0 - 2.0 * np.arange(down + 1) * tile / float(height)) * view["tan_y"]
    xn = view["right"][None, :] - ax[:, None] * view["forward"][None, :]
    yn = by[:, None] * view["forward"][None, :] - view["up"][None, :]
    return xn / np.linalg.norm(xn, axis=1, keepdims=True), yn / np.linalg.norm(yn, axis=1, keepdims=True)


def slab_sets(normals: Any, d: Any, radius: Any) -> np.ndarray:
    """(slabs, lights) bool: light l is in slab i (between planes i and i + 1) when n_i . d >= -r and n_(i+1) . d <= r."""
    s = np.asarray(normals, np.float64) @ np.asarray(d, np.float64).T
    r = np.asarray(radius, np.float64)[None, :]
    return (s[:-1] >= -r) & (s[1:] <= r)


def binned_mask(camera: Sequence[float], lights: Any, width: int, height: int, tile: int) -> np.ndarray:
    """(tiles, lights) bool by the binned build: every light against the boundary planes only, a set of lights per column
    and per row, each tile the AND of its column's and its row's set. Tiles row-major. No (tile, light) pair is tested."""
    view = camera_basis(camera, width, height)
    xn, yn = boundary_planes(view, width, height, tile)
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    d = lt[:, :3] - view["eye"][None, :]
    cols = slab_sets(xn, d, lt[:, 3])
    rows = slab_sets(yn, d, lt[:, 3])
    return (rows[:, None, :] & cols[None, :, :]).reshape(rows.shape[0] * cols.shape[0], lt.shape[0])


def brute_mask(camera: Sequence[float], lights: Any, width: int, height: int, tile: int) -> np.ndarray:
    """(tiles, lights) bool by brute force: idea 106's reference tile test (four side planes from each tile's own corner
    rays, every light against every tile). The reference the binned build must equal."""
    return Q106.reference_inside(camera, Q106.tile_rects(width, height, tile), width, height, lights)


# -- the table key (the tool's PoseKey, PoseFromCell and CameraSpace) -------------------------------------------------------

def _dominant_axis(d: np.ndarray) -> np.ndarray:
    """The axis of the largest |component| per row (the first one on a tie, as the tool's DominantAxis)."""
    return np.argmax(np.abs(np.asarray(d, np.float64).reshape(-1, 3)), axis=1).astype(np.int64)


def cube_cell(directions: Any, per_side: int) -> np.ndarray:
    """(V,) cube-map cell of each direction (idea 140's cube_cell): the dominant axis (first maximum wins), its sign, and
    per_side x per_side cells on that face."""
    d = np.asarray(directions, np.float64).reshape(-1, 3)
    a = np.abs(d)
    axis = np.argmax(a, axis=1)
    rows = np.arange(d.shape[0])
    dominant = a[rows, axis]
    negative = (d[rows, axis] < 0.0).astype(np.int64)
    safe = np.where(dominant > 0.0, dominant, 1.0)
    ps = int(per_side)

    def cell(c: np.ndarray) -> np.ndarray:
        return np.clip(np.floor((c / safe + 1.0) * 0.5 * ps), 0, ps - 1).astype(np.int64)

    out = (axis * 2 + negative) * ps * ps + cell(d[rows, (axis + 1) % 3]) * ps + cell(d[rows, (axis + 2) % 3])
    return np.where(dominant > 0.0, out, 0).astype(np.int64)


def _tangents(u: np.ndarray, axis: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The tool's face frame (Tangents in x164_table.cpp): t1 = unit(e - (e . u) u) with e the face's first world axis
    (axis + 1) % 3, t2 = u x t1 per row, and ok (False only when the projection vanishes, which a cube face never does)."""
    n = u.shape[0]
    rows = np.arange(n)
    a1 = (np.asarray(axis, np.int64) + 1) % 3
    v = -u * u[rows, a1][:, None]
    v[rows, a1] += 1.0
    length = np.linalg.norm(v, axis=1)
    ok = length > 1e-9
    t1 = v / np.where(ok, length, 1.0)[:, None]
    return t1, np.cross(u, t1), ok


def pose_features(cameras: Any, balls: Any, radius: float) -> Dict[str, np.ndarray]:
    """Per view: u (V, 3) = unit(eye - ball), logr = log(|eye - ball| / radius), a and b (the view axis about -u, in region
    radii at the ball) and ok (False for an eye at its ball or a view axis that does not face the ball; a pole is an ordinary
    point of the top and bottom cube faces).
    `balls` is one (3,) point or one per view."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    ball = np.broadcast_to(np.asarray(balls, np.float64).reshape(-1, 3), (cam.shape[0], 3))
    if not float(radius) > 0.0:
        raise ValueError("the region radius must be positive")
    e = cam[:, :3] - ball
    rho = np.linalg.norm(e, axis=1)
    ok = rho > 0.0
    safe = np.where(ok, rho, 1.0)
    u = e / safe[:, None]
    t1, t2, tok = _tangents(u, _dominant_axis(u))
    fv = cam[:, 3:6] - cam[:, :3]
    fn = np.linalg.norm(fv, axis=1)
    ok = ok & tok & (fn > 0.0)
    den = -np.einsum("ij,ij->i", fv, u) / np.where(fn > 0.0, fn, 1.0)
    ok = ok & (den > 1e-6)
    scale = safe / float(radius) / np.where(ok, den * fn, 1.0)
    return {"u": u, "logr": np.log(safe / float(radius)), "a": np.einsum("ij,ij->i", fv, t1) * scale,
            "b": np.einsum("ij,ij->i", fv, t2) * scale, "ok": ok, "fovy": cam[:, 6]}


def cell_count(per_side: int, bands: int, angle_cells: int) -> int:
    return 6 * int(per_side) ** 2 * int(bands) * int(angle_cells) ** 2


def pose_key(cameras: Any, balls: Any, radius: float, spec: Mapping[str, Any]) -> np.ndarray:
    """(V,) the table key of each view, -1 for a miss. `spec`: per_side, bands, angle_cells, lo, hi, amax, fovy."""
    f = pose_features(cameras, balls, radius)
    ps, nb, na = int(spec["per_side"]), int(spec["bands"]), int(spec["angle_cells"])
    lo, hi, amax = float(spec["lo"]), float(spec["hi"]), float(spec["amax"])
    ok = f["ok"] & (np.abs(f["fovy"] - float(spec["fovy"])) <= 1e-6)
    ok = ok & (f["logr"] >= lo) & (f["logr"] <= hi) & (np.abs(f["a"]) <= amax) & (np.abs(f["b"]) <= amax)
    band = np.minimum(nb - 1, np.floor((np.where(ok, f["logr"], lo) - lo) / (hi - lo) * nb)).astype(np.int64)
    ia = np.minimum(na - 1, np.floor((np.where(ok, f["a"], 0.0) + amax) / (2.0 * amax) * na)).astype(np.int64)
    ib = np.minimum(na - 1, np.floor((np.where(ok, f["b"], 0.0) + amax) / (2.0 * amax) * na)).astype(np.int64)
    key = ((cube_cell(f["u"], ps) * nb + band) * na + ia) * na + ib
    return np.where(ok, key, -1).astype(np.int64)


def pose_from_cell(spec: Mapping[str, Any], radius: float, key: int, frac: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """(e, f): the eye relative to the ball and the unit view axis at fractions frac[0..5) of cell `key` (cube u, cube v,
    band, a, b). ValueError for a view axis that is exactly vertical (no camera basis)."""
    ps, nb, na = int(spec["per_side"]), int(spec["bands"]), int(spec["angle_cells"])
    lo, hi, amax = float(spec["lo"]), float(spec["hi"]), float(spec["amax"])
    k = int(key)
    if not 0 <= k < cell_count(ps, nb, na):
        raise ValueError(f"key {key} is not a cell")
    ib, k = k % na, k // na
    ia, k = k % na, k // na
    band, cube = k % nb, k // nb
    face, rem = cube // (ps * ps), cube % (ps * ps)
    axis = face // 2
    d = np.zeros(3)
    d[axis] = -1.0 if face % 2 else 1.0
    d[(axis + 1) % 3] = -1.0 + 2.0 * (rem // ps + float(frac[0])) / ps
    d[(axis + 2) % 3] = -1.0 + 2.0 * (rem % ps + float(frac[1])) / ps
    u = d / np.linalg.norm(d)
    rho = float(radius) * math.exp(lo + (band + float(frac[2])) * (hi - lo) / nb)
    width = 2.0 * amax / na
    alpha = (-amax + (ia + float(frac[3])) * width) * float(radius) / rho
    beta = (-amax + (ib + float(frac[4])) * width) * float(radius) / rho
    t1, t2, ok = _tangents(u[None, :], np.asarray([axis]))
    if not bool(ok[0]):
        raise ValueError("the cell point has no tangent frame")
    fv = -u + alpha * t1[0] + beta * t2[0]
    if not float(np.hypot(fv[0], fv[2])) > 1e-6:
        raise ValueError("the view axis is vertical (no camera basis)")
    return rho * u, fv / np.linalg.norm(fv)


def camera_space(e: Any, f: Any, q: Any) -> np.ndarray:
    """(N, 3) right, up, forward coordinates of points q (relative to the ball) for an eye at e looking along unit f."""
    f = np.asarray(f, np.float64)
    right = np.cross(f, WORLD_UP)
    right = right / np.linalg.norm(right)
    up = np.cross(right, f)
    d = np.asarray(q, np.float64).reshape(-1, 3) - np.asarray(e, np.float64)[None, :]
    return np.column_stack([d @ right, d @ up, d @ f])


def view_ranges(cameras: Any, balls: Any, radius: float, log_margin: float, shift_margin: float) -> Dict[str, float]:
    """The table's ranges from a set of views (the training views): lo, hi = the log distance range widened by
    `log_margin` on each side, amax = the largest |a| or |b| times (1 + shift_margin). ValueError with no usable view."""
    f = pose_features(cameras, balls, radius)
    ok = f["ok"]
    if not ok.any():
        raise ValueError("no view has a direction about its light ball")
    lo, hi = float(f["logr"][ok].min()) - float(log_margin), float(f["logr"][ok].max()) + float(log_margin)
    amax = float(max(np.abs(f["a"][ok]).max(), np.abs(f["b"][ok]).max())) * (1.0 + float(shift_margin))
    if not hi > lo:
        hi = lo + 1e-9
    return {"lo": lo, "hi": hi, "amax": max(amax, 1e-6)}


# -- the table file ---------------------------------------------------------------------------------------------------------

_TABLE_HEAD = struct.Struct("<4siiiiiiidddddQQ")


def read_table(path: Any) -> Dict[str, Any]:
    """The table file of the tool (x164_table.hpp): its header, offsets (cells + 1) and blob. ValueError when malformed."""
    raw = Path(path).read_bytes()
    if len(raw) < _TABLE_HEAD.size:
        raise ValueError(f"{path}: shorter than a table header")
    (magic, version, ps, nb, na, tiles, lights, _zero, lo, hi, amax, fovy, radius, cells,
     blob_bytes) = _TABLE_HEAD.unpack_from(raw, 0)
    if magic != b"X164" or version != 1 or cells != cell_count(ps, nb, na):
        raise ValueError(f"{path}: not a version 1 X164 table")
    at = _TABLE_HEAD.size
    if len(raw) != at + 8 * (cells + 1) + blob_bytes:
        raise ValueError(f"{path}: {len(raw)} bytes, its header asks for {at + 8 * (cells + 1) + blob_bytes}")
    offsets = np.frombuffer(raw, np.uint64, cells + 1, at).astype(np.int64)
    blob = np.frombuffer(raw, np.uint8, blob_bytes, at + 8 * (cells + 1))
    return {"per_side": ps, "bands": nb, "angle_cells": na, "tiles": tiles, "lights": lights, "lo": lo, "hi": hi,
            "amax": amax, "fovy": fovy, "radius": radius, "cells": cells, "offsets": offsets, "blob": blob}


def cell_mask(table: Mapping[str, Any], key: int) -> np.ndarray:
    """(tiles, lights) bool kept pairs of one cell; all False for an empty cell."""
    tiles, lights = int(table["tiles"]), int(table["lights"])
    out = np.zeros((tiles, lights), bool)
    a, b = int(table["offsets"][key]), int(table["offsets"][key + 1])
    if b == a:
        return out
    cell = np.frombuffer(table["blob"][a:b].tobytes(), np.uint16)
    counts = cell[:tiles].astype(np.int64)
    idx = cell[tiles:].astype(np.int64)
    if idx.size != int(counts.sum()):
        raise ValueError(f"cell {key}: {idx.size} indices, its counts add to {int(counts.sum())}")
    out[np.repeat(np.arange(tiles), counts), idx] = True
    return out


# -- the tool's files -------------------------------------------------------------------------------------------------------

COLUMNS = ["view", "arm", "kept_pairs", "lit_tiles", "missed", "extra", "list_hash", "median_ns", "min_ns", "path", "key",
           "bytes"]
PATHS = ("brute", "binned", "oracle", "plain", "table")
_TOKEN = re.compile(r"(\w+)=(\S+)")


def read_time_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_lights.csv of the tool: (header, rows). ValueError for other columns, a bad number or an unknown path."""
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
        if r["path"] not in PATHS:
            raise ValueError(f"{path}: unknown path {r['path']!r}")
        rows.append({"view": int(r["view"]), "arm": r["arm"], "kept_pairs": int(r["kept_pairs"]),
                     "lit_tiles": int(r["lit_tiles"]), "missed": int(r["missed"]), "extra": int(r["extra"]),
                     "list_hash": int(r["list_hash"], 16), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"]), "path": r["path"], "key": int(r["key"]), "bytes": int(r["bytes"])})
    return header, rows


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, inner: int,
                    profile_reps: int, upload: str, allow_battery: bool = False) -> List[str]:
    """Every header problem except the renderer (checked by the flow): idea 106's checks plus this tool's keys."""
    problems = list(Q106.header_problems(header, order_seed=order_seed, warmup=warmup, repeats=repeats, inner=inner,
                                         allow_battery=allow_battery))
    for key, want in (("profile_reps", str(int(profile_reps))), ("upload", str(upload))):
        if str(header.get(key)) != want:
            problems.append(f"{key} {header.get(key)!r}, expected {want}")
    return problems


def rows_problems(rows: Sequence[Mapping[str, Any]], views: int, arms: Sequence[str]) -> List[str]:
    return list(Q106.rows_problems(rows, views, arms))


def arm_stats(rows: Sequence[Mapping[str, Any]], arm: str, views: int) -> Dict[str, Any]:
    """Per-view arrays of one arm in view order: kept, missed, extra, bytes, key (int64), median (float64), and the path
    per view (list). ValueError unless the arm has exactly one row per view."""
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
    out: Dict[str, Any] = {name: np.asarray([by_view[v][col] for v in order], np.int64)
                           for name, col in (("kept", "kept_pairs"), ("missed", "missed"), ("extra", "extra"),
                                             ("bytes", "bytes"), ("key", "key"))}
    out["median"] = np.asarray([by_view[v]["median_ns"] for v in order], np.float64)
    out["path"] = [str(by_view[v]["path"]) for v in order]
    return out


PHASE_COLUMNS = ["view", "arm", "path", "reps", "lookup_ns", "build_ns", "upload_ns", "total_ns", "single_ns", "cold_ns"]


def read_phases(path: Any) -> List[Dict[str, Any]]:
    """PREFIX_phases_view.csv: one row per (view, arm) of the profile pass."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    reader = csv.DictReader(lines)
    if reader.fieldnames != PHASE_COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(PHASE_COLUMNS)}")
    out = []
    for r in reader:
        row: Dict[str, Any] = {"view": int(r["view"]), "arm": r["arm"], "path": r["path"], "reps": int(r["reps"])}
        for c in PHASE_COLUMNS[4:]:
            row[c] = float(r[c])
        out.append(row)
    return out


def phase_means(phases: Sequence[Mapping[str, Any]], arm: str) -> Dict[str, float]:
    """The mean over views of each profile column of one arm, in ns (NaN when the arm has no row)."""
    mine = [r for r in phases if r["arm"] == arm]
    return {c: (float(np.mean([r[c] for r in mine])) if mine else float("nan")) for c in PHASE_COLUMNS[4:]}


def read_fill_stats(path: Any) -> Dict[str, float]:
    """TABLE.stats of the tool's fill mode: key=value lines as numbers."""
    out: Dict[str, float] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            out[key.strip()] = float(value)
    need = ["cells", "filled", "skipped_cap", "skipped_degenerate", "pairs", "bytes", "delta_max", "delta_mean", "seconds",
            "too_large"]
    missing = [k for k in need if k not in out]
    if missing:
        raise ValueError(f"{path} lacks {missing}")
    return out


# -- the reported numbers ---------------------------------------------------------------------------------------------------

def room(ratio_oracle_vs_binned: float) -> float:
    """The room left for any table or learned method: 1 - oracle / binned (NaN stays NaN)."""
    return 1.0 - float(ratio_oracle_vs_binned)


def hit_share(paths: Sequence[str]) -> float:
    """The share of views the table served (path 'table')."""
    return float(np.mean([p == "table" for p in paths])) if len(paths) else float("nan")


def growth(kept_arm: Any, kept_exact: Any) -> float:
    """The share of extra pairs of an arm's lists over the exact lists, pooled over the views."""
    exact = float(np.sum(np.asarray(kept_exact, np.float64)))
    return float(np.sum(np.asarray(kept_arm, np.float64))) / exact - 1.0 if exact > 0.0 else float("nan")


def pooled_share(num: Any, den: Any) -> float:
    d = float(np.sum(np.asarray(den, np.float64)))
    return float(np.sum(np.asarray(num, np.float64))) / d if d > 0.0 else float("nan")


def worst_seed_median_ci(num: Mapping[str, Sequence[np.ndarray]], den: Mapping[str, Sequence[np.ndarray]], draws: Any,
                         level: float) -> Dict[str, Any]:
    """The gate statistic against one baseline. `num[mesh]` and `den[mesh]` hold one per-direction sum array per seed (the
    arm and its baseline, timed in the same run of that seed). Per mesh, the ratio of each seed is sum(num) / sum(den); the
    mesh's value is its worst (largest) seed. The statistic is the median over meshes; its CI resamples the shared direction
    ids jointly (`draws`: (resamples, directions) positions), so every resample recomputes each mesh's worst seed and then
    the median. Percentile CI, as idea 93's pooled statistic. NaN everywhere when a sum is not finite or not positive."""
    meshes = sorted(num)
    if not meshes or sorted(den) != meshes:
        raise ValueError(f"numerator meshes {meshes}, baseline meshes {sorted(den)}")
    draws = np.asarray(draws)
    nan = float("nan")
    worst = np.empty(len(meshes))
    resampled = np.empty((draws.shape[0], len(meshes)))
    for j, mesh in enumerate(meshes):
        nums = [np.asarray(n, np.float64) for n in num[mesh]]
        dens = [np.asarray(d, np.float64) for d in den[mesh]]
        if not nums or len(nums) != len(dens) or any(n.shape != d.shape for n, d in zip(nums, dens)):
            raise ValueError(f"{mesh}: the seeds of the arm and of its baseline do not match")
        if draws.ndim != 2 or draws.shape[1] != nums[0].size:
            raise ValueError(f"the draws cover {draws.shape[-1] if draws.ndim else 0} directions, {mesh} has {nums[0].size}")
        if not all(np.isfinite(x).all() and x.sum() > 0.0 for x in dens) or not all(np.isfinite(n).all() for n in nums):
            return {"meshes": len(meshes), "median": nan, "ci_lower": nan, "ci_upper": nan, "half_width": nan, "per_mesh": {}}
        worst[j] = max(float(n.sum() / d.sum()) for n, d in zip(nums, dens))
        resampled[:, j] = np.max([n[draws].sum(axis=1) / d[draws].sum(axis=1) for n, d in zip(nums, dens)], axis=0)
    tail = 100.0 * (1.0 - float(level)) / 2.0
    lower, upper = (float(x) for x in np.percentile(np.median(resampled, axis=1), [tail, 100.0 - tail]))
    return {"meshes": len(meshes), "median": float(np.median(worst)), "ci_lower": lower, "ci_upper": upper,
            "half_width": 0.5 * (upper - lower), "per_mesh": {m: float(w) for m, w in zip(meshes, worst)}}


def unearned_reasons(growth_share: float, cold_ratio: float, growth_max: float = GROWTH_UNEARNED) -> List[str]:
    """Why a tier's PASS would be unearned: lists that grew past `growth_max`, or a cold-cell call that is not faster."""
    out: List[str] = []
    if not (np.isfinite(growth_share) and growth_share <= float(growth_max)):
        out.append(f"the table lists hold {100.0 * growth_share:.1f} % more pairs than the exact lists")
    if not (np.isfinite(cold_ratio) and cold_ratio < 1.0):
        out.append(f"the table arm with a cold cell is {cold_ratio:.3f} x the binned build (single calls)")
    return out


def table_mib(cells: int, filled_share: float, kept_per_filled: float) -> float:
    """The table's size in MiB, the pre-check's formula: cells x (8 + f x (512 + 2K)) / 2^20, with f the filled share of the
    cells and K the kept pairs per filled cell (per-cell uint16 counts and indices, 8 bytes of offset per cell)."""
    return float(cells) * (8.0 + float(filled_share) * (512.0 + 2.0 * float(kept_per_filled))) / 1048576.0


def memory_problem(table_bytes: float, limit_mib: float = TABLE_MB_LIMIT) -> Any:
    """None when the table fits its limit, else the reason (the gate is INCOMPLETE then)."""
    mib = float(table_bytes) / 1048576.0
    if not (mib <= float(limit_mib)):
        return f"the table is {mib:.1f} MiB, over the {float(limit_mib):.0f} MiB limit"
    return None


def coverage_problem(hit_share_value: float, minimum: float = 0.5) -> Any:
    """None when the table serves at least `minimum` of the held-out views (148's guard), else the reason."""
    if not (np.isfinite(hit_share_value) and float(hit_share_value) >= float(minimum)):
        return (f"the table serves {100.0 * float(hit_share_value):.1f} % of the held-out views, under "
                f"{100.0 * float(minimum):.0f} % (it does not cover the views)")
    return None


def scaled_run_seconds(src_seconds: float, src_views: int, views: int, src_picks: int, picks: int, src_arms: int,
                       arms: int) -> float:
    """One timed run of a mesh, scaled from a finished run's measured seconds: the rounds scale with the views, the calls
    per round with the picks (the inner loop), the work per view with the timed arms (every arm counted)."""
    if min(int(src_views), int(src_picks), int(src_arms)) <= 0 or not float(src_seconds) > 0.0:
        raise ValueError("the finished run has no timed views, picks, arms or seconds")
    return (float(src_seconds) * (float(views) / float(src_views)) * (float(picks) / float(src_picks))
            * (float(arms) / float(src_arms)))


def scaled_fill_seconds(src_seconds: float, src_cells: int, cells: int) -> float:
    """A table fill, scaled by its cells from a finished fill of the same mesh (one pass over the cells)."""
    if int(src_cells) <= 0 or not float(src_seconds) > 0.0:
        raise ValueError("the finished fill has no cells or seconds")
    return float(src_seconds) * float(cells) / float(src_cells)


def estimate_minutes(run_seconds: Mapping[str, float], fill_seconds: Mapping[str, float], seeds: int) -> float:
    """Full-run minutes: every mesh pays its table fills once (all layouts) and one timed run per draw-order seed."""
    if not run_seconds or sorted(run_seconds) != sorted(fill_seconds):
        raise ValueError("the timed runs and the fills must cover the same meshes")
    total = sum(int(seeds) * float(run_seconds[m]) + float(fill_seconds[m]) for m in run_seconds)
    return total / 60.0


def estimate_problem(minutes: float, limit_min: float = ESTIMATE_LIMIT_MIN) -> Any:
    """None when the full run may start, else the loud reason (over 3 hours: it is not started)."""
    if not (np.isfinite(minutes) and float(minutes) <= float(limit_min)):
        return (f"ESTIMATE OVER 3 HOURS: the full run is estimated at {float(minutes):.0f} minutes "
                f"(limit {float(limit_min):.0f}); it is NOT started, the owner decides. To bring it under the limit, drop the "
                f"reported arm table_narrow148 first, then table_16x4x4 (both are reported only)")
    return None


# -- the reported arms (tools/runq/reported_arms.py) -------------------------------------------------------------------------

REAL_METHOD = {"binned": True, "binned_b": False, "oracle": False, "plain": True, "table_16x4x4": True,
               "table_narrow148": True}
ARM_NOTES = {"binned": "the gated baseline (the binned build, the same whole cost)",
             "binned_b": "the A/A twin of the binned build: a control, not a method",
             "oracle": "the finished exact lists copied out: a lower bound, not a method",
             "plain": "no tiling: every tile's loop over all lights (no build, no lookup, no upload)",
             "table_16x4x4": "a reported table layout (16 per side, 4 bands, 4 x 4 cells)",
             "table_narrow148": "idea 148's own narrow table layout (8 per side, 6 bands, 6 x 6, cap 0.7)"}


def reported_arm_rows(ratio_vs_gated: Mapping[str, Mapping[str, float]]) -> List[Dict[str, Any]]:
    """The rows of reported_arms.json: every arm except the gated one, with its whole cost against the gated table arm per
    tier. ratio_vs_gated[arm][tier] is the pooled whole time of the arm over the gated arm's, both over the tier's views."""
    rows: List[Dict[str, Any]] = []
    for arm in ARMS:
        if arm == ARM_GATED:
            continue
        if arm not in ratio_vs_gated:
            raise ValueError(f"no ratio for the reported arm {arm}")
        rows.append({"name": arm, "ratio_vs_gated": {t: float(v) for t, v in ratio_vs_gated[arm].items()},
                     "real_method": bool(REAL_METHOD.get(arm, False)), "winner": None, "note": ARM_NOTES[arm]})
    return rows

# -- the quick unit (one real tier mesh of idea 96's 9 merged meshes; never a toy pair) -----------------------------------

QUICK_MESH_PATTERN = re.compile(r"^T(100k|250k|500k)_[0-9]+$")


def quick_units(cfg: Mapping[str, Any]) -> List[str]:
    """The one mesh a quick run times: cfg quick_mesh, which must be a real size-tier mesh name (T100k_1 in this config)."""
    mesh = str(cfg["quick_mesh"])
    if not QUICK_MESH_PATTERN.match(mesh):
        raise ValueError(f"quick_mesh {mesh!r} is not a size-tier mesh name (T100k_1, T250k_1, ...)")
    return [mesh]


# -- the quick views and the full-run start (owner, 2026-11-19: "More views in quick mode") --------------------------------

def split_quick_views(directions: Any, k: int, seed: int) -> np.ndarray:
    """k held-out views spread over the directions: the views are sorted by their direction id, cut into k equal runs, and one
    view is drawn from each run with a fixed seed. Sorted indices into the held-out views."""
    d = np.asarray(directions, np.int64).reshape(-1)
    n = d.size
    if not 0 < int(k) <= n:
        raise ValueError(f"cannot take {k} of {n} views")
    order = np.argsort(d, kind="stable")
    rng = np.random.default_rng(int(seed))
    bounds = np.linspace(0, n, int(k) + 1).astype(np.int64)
    picks = [int(order[rng.integers(lo, hi)]) for lo, hi in zip(bounds[:-1], bounds[1:])]
    return np.sort(np.asarray(picks, np.int64))


def full_start_problem(rate_written: bool, minutes: float, limit_min: float = ESTIMATE_LIMIT_MIN) -> Any:
    """None when the full run may start. It refuses only when no measured rate exists (no quick timing stage finished, so no
    estimate.json), or when the estimate is over the limit. A quick run whose control failed still wrote its rate."""
    if not rate_written:
        return ("NO MEASURED RATE: the full run is not started (a quick run must finish its timing stage first; it writes "
                "estimate.json)")
    return estimate_problem(minutes, limit_min)


# -- the pins ---------------------------------------------------------------------------------------------------------------

def pin_problems(pins: Mapping[str, str], digest_of: Any) -> Tuple[List[str], List[str]]:
    """(unpinned, broken) for `pins` (path -> sha256); `digest_of(path)` returns the current sha256 or '' when missing."""
    unpinned: List[str] = []
    broken: List[str] = []
    for rel, want in pins.items():
        have = digest_of(rel)
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not have:
            broken.append(f"{rel} is missing")
        elif have != want:
            broken.append(f"{rel} is {have}, pinned {want}")
    return unpinned, broken
