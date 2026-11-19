"""
Idea 146 (idea 109's fixed variant): shadow casters from a precomputed table over light poses, always intersected with the
light frustum, with every per-frame cost counted. The gate sentence, its GateSpec, the pose table (cells, build, file,
rows), the keep rule (table AND frustum), the frame cost, the room pre-check, the guards and the reader of the tool's CSV.
Numbers in, numbers out; numpy only (and the shared gate_spec). Nothing here imports another idea: the flow passes idea
109's frustum mask in.
Plan: .ignore/implementation/plan_shadow_caster_table_frustum.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier;
                                   four criteria: the table against the flat and the box-tree frustum baselines)
    estimate_labels_units, scale_seconds   the full-run estimate: pose x (group + 1) units of the labels, scaled from a quick run
    cell_of                        the table cell of a light position: the float32 mirror of the tool's CellOf
    build_table, one_cell_table    per cell, the union of the groups its training poses saw; the one-cell ablation
    write_table, read_table        the X146TBL1 file the tool's lookup reads (layout in cpp/src/x146_table.hpp)
    table_rows                     the table's answer per pose: the cell's groups on a hit, every group on a miss
    final_keep                     the keep rule: the table's answer AND the light-frustum mask (design rule 1)
    hit_rate, hidden_share         the share of poses that hit a filled cell; the share of visible groups a kept set drops
    table_reasons                  why a table decides nothing on a mesh and seed (INCOMPLETE, never a verdict)
    frame_cost                     per pose: GPU ns of the pass + CPU ns of the decision + CPU ns of the hand-off
    room_share, ROOM_MIN           the pre-check: 1 - oracle / frustum in frame cost; under 2 % ends the run INCOMPLETE
    read_shadow_csv, header_problems   the tool's CSV and its header, read and checked here
    arm names, pct_faster, text9   small helpers shared by the flow and the tests
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. One string, split across literals only for line length.
GATE = ("for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea "
        "109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times "
        "the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds "
        "(a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled "
        "sum over light poses of the frame cost of the shadow-map pass with the pose table (the cell of the light position "
        "in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; each listed "
        "group's box is tested against the light frustum, so the kept list is the table's answer AND the light frustum's; an "
        "empty cell or a pose outside the table runs the light-frustum test alone) / the same sum for light-frustum culling "
        "(every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for "
        "shadow casters) < 1, and the same ratio against the box-tree light-frustum culling (the light frustum's test walked "
        "over a bounding-volume hierarchy of the group boxes, built once per mesh, keeping the same groups as the flat test) "
        "< 1, and the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. The frame cost of a pose counts everything on both "
        "sides: the GPU time of one depth-only pass drawing the kept groups as merged ranges of one resident vertex buffer "
        "with one multi-draw call, plus the CPU time of the whole decision (the frustum planes, the table lookup, the box "
        "tests, merging the kept groups into ranges) and the CPU time of handing the ranges to the GPU (the multi-draw "
        "call), all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control "
        "(the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if a "
        "table changes nothing beyond the light frustum on a mesh and seed, or if the room pre-check (the frame cost of "
        "the exact visible groups, the oracle, against the light frustum's, timed before the long stages) finds under 2 % "
        "of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a "
        "one-cell table (the same groups for every pose, tested against the light frustum) is at least as fast as the pose "
        "table. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept "
        "shares, the oracle and the split of the frame cost are reported only, never a reason to stop the run.")
DECLARED = ("DECLARED: confirmed by the owner 2026-11-18 (multiple choice): the table must beat the flat and the box-tree "
            "frustum baselines. Gate first declared 2026-11-17 by the builder from the owner's brief for idea 109's fixed variant (keep list AND "
            "light frustum, a table over light poses, more light poses, every decision and hand-off cost counted, holes "
            "reported and not gated), before any run (plan_shadow_caster_table_frustum.md section 2)")

UNITS_EXPECTED = 3
ROOM_MIN = 0.02               # the pre-check: under 2 % of room for the exact visible set ends the run INCOMPLETE
TABLE_MAGIC = b"X146TBL1"

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_frustum", "<", 1.0), Criterion("ci_upper_vs_frustum", "<", 1.0),
              Criterion("median_ratio_vs_frustum_tree", "<", 1.0), Criterion("ci_upper_vs_frustum_tree", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    # The gated arm is a table of measured labels read natively; no trained model's prediction is scored (the miss path is
    # the light-frustum test itself). The table files' sha256 are still recorded in the verdict's provenance.
    model_scored=False,
    baseline="two baselines, both exact light-frustum culling at the light pose, field of view 30 degrees, with their own "
             "decision and hand-off time counted, the same buffer, the same rounds, the same light poses: arm frustum (a flat "
             "loop over every group's box) and arm frustum_tree (the same test walked over a box hierarchy built once per "
             "mesh; the same kept groups as the flat loop, checked on every pose)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio (pose table frame cost) / (light-frustum frame cost), and the same against the box-tree "
          "frustum (frustum_tree arm); frame cost = GPU pass + CPU "
          "decision + CPU hand-off per frame, with a percentile CI from resampling the shared light direction ids jointly "
          "across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, "
          "the same statistic) is read before the gate; the room pre-check, the one-cell table, the oracle, the holes, the "
          "hit rate and the cost split are reported, never gated")

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b", "frustum", "frustum_tree", "oracle")
ROOM_ARMS: Tuple[str, ...] = ("full", "full_b", "frustum", "frustum_tree", "oracle")
TREE_ARM = "frustum_tree"
CONST_ARM = "const_table"


def table_arm(seed: Any) -> str:
    return f"table_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """Every arm of the draw stage, in the tool's order."""
    return [*ARMS_FIXED, *[table_arm(s) for s in seeds], CONST_ARM]


def text9(value: float) -> str:
    """A number as the flow hands it to the tool (9 significant digits, enough to round-trip a float32)."""
    return f"{float(value):.9g}"


def f32_of_text(value: float) -> np.float32:
    """The float32 the tool parses from text9(value); the table header stores this value."""
    return np.float32(float(text9(value)))


# -- the cell of a light position (mirror of the tool's CellOf, float32 operation for operation) -------------------------------

def cell_of(lights: Any, rig: Sequence[float], radius: float, edges: Sequence[float], dir_bins: int) -> np.ndarray:
    """(V,) int32: the table cell of each light position, -1 for a light at the rig centre or outside every shell bin.
    The shell bin of |d| / radius (d = light - rig, edges ascending), then the octahedral map of d onto a dir_bins x
    dir_bins grid; cell = (shell * dir_bins + iv) * dir_bins + iu. Float32 throughout, as the tool. The flow builds the
    table from the TOOL's cells (its --mode cells); this mirror is what the tests and the flow's cross-check use."""
    f = np.float32
    n = int(dir_bins)
    e = np.asarray(edges, np.float32).reshape(-1)
    if n < 1 or e.size < 2 or not (e[0] > 0.0) or not np.all(np.diff(e) > 0.0):
        raise ValueError(f"dir_bins {dir_bins} or shell edges {list(map(float, e))} are not usable")
    if not float(radius) > 0.0:
        raise ValueError(f"radius must be positive, got {radius}")
    p = np.asarray(lights, np.float32).reshape(-1, 3)
    d = p - np.asarray(rig, np.float32).reshape(1, 3)
    dx, dy, dz = d[:, 0], d[:, 1], d[:, 2]
    r = np.sqrt(dx * dx + dy * dy + dz * dz)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = r / f(radius)
        inside = (r > f(0.0)) & (ratio >= e[0]) & (ratio < e[-1])
        shell = np.searchsorted(e[1:-1], ratio, side="right").astype(np.int64)
        inv = f(1.0) / (np.abs(dx) + np.abs(dy) + np.abs(dz))
        px, py = dx * inv, dy * inv
        qx = (f(1.0) - np.abs(py)) * np.where(px >= f(0.0), f(1.0), f(-1.0)).astype(np.float32)
        qy = (f(1.0) - np.abs(px)) * np.where(py >= f(0.0), f(1.0), f(-1.0)).astype(np.float32)
        lower = dz < f(0.0)
        px = np.where(lower, qx, px).astype(np.float32)
        py = np.where(lower, qy, py).astype(np.float32)
        u = (px * f(0.5) + f(0.5)) * f(n)
        v = (py * f(0.5) + f(0.5)) * f(n)
    u = np.where(inside, u, f(0.0))
    v = np.where(inside, v, f(0.0))
    iu = np.clip(u.astype(np.int64), 0, n - 1)   # astype truncates toward zero, as the tool's cast
    iv = np.clip(v.astype(np.int64), 0, n - 1)
    cell = (np.where(inside, shell, 0) * n + iv) * n + iu
    return np.where(inside, cell, -1).astype(np.int32)


def cell_count(edges: Sequence[float], dir_bins: int) -> int:
    return (len(list(edges)) - 1) * int(dir_bins) * int(dir_bins)


# -- the table ---------------------------------------------------------------------------------------------------------------

def build_table(visible: Any, cells: Any, n_cells: int, min_poses: int = 1) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(poses_in_cell (C,) uint32, offsets (C + 1,) uint32, indices uint32): per cell the ascending group indices of the
    union of `visible` (P, G) over the training poses whose `cells` entry is that cell. A cell with fewer than `min_poses`
    training poses is left empty with poses_in_cell 0 (the lookup treats it as a miss); a pose with cell -1 is ignored.
    ValueError on a shape mismatch, a cell index out of range or min_poses below 1."""
    vis = np.asarray(visible, bool)
    c = np.asarray(cells, np.int64).reshape(-1)
    n_cells = int(n_cells)
    if vis.ndim != 2 or vis.shape[0] != c.size:
        raise ValueError(f"visible {vis.shape} does not hold one row per pose ({c.size} cells)")
    if n_cells < 1 or int(min_poses) < 1:
        raise ValueError("n_cells and min_poses must be at least 1")
    if c.size and (c.max() >= n_cells or c.min() < -1):
        raise ValueError(f"a cell index is outside -1..{n_cells - 1}")
    counts = np.bincount(c[c >= 0], minlength=n_cells).astype(np.int64)
    filled = counts >= int(min_poses)
    order = np.argsort(c, kind="stable")
    order = order[c[order] >= 0]
    sorted_cells = c[order]
    starts = np.flatnonzero(np.r_[True, sorted_cells[1:] != sorted_cells[:-1]]) if order.size else np.zeros(0, np.int64)
    unions = np.logical_or.reduceat(vis[order], starts, axis=0) if order.size else np.zeros((0, vis.shape[1]), bool)
    present = sorted_cells[starts] if order.size else np.zeros(0, np.int64)
    lists: Dict[int, np.ndarray] = {int(cell): np.flatnonzero(unions[k]).astype(np.uint32)
                                    for k, cell in enumerate(present) if filled[cell]}
    offsets = np.zeros(n_cells + 1, np.uint32)
    parts: List[np.ndarray] = []
    at = 0
    for cell in range(n_cells):
        offsets[cell] = at
        if cell in lists:
            parts.append(lists[cell])
            at += int(lists[cell].size)
    offsets[n_cells] = at
    indices = np.concatenate(parts).astype(np.uint32) if parts else np.zeros(0, np.uint32)
    poses = np.where(filled, counts, 0).astype(np.uint32)
    return poses, offsets, indices


def one_cell_table(visible: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The constant ablation as a table: ONE cell holding the union over every training pose (the same groups for every
    light pose; the tool still tests them against the frustum). Used with dir_bins 1 and one shell bin."""
    vis = np.asarray(visible, bool)
    return build_table(vis, np.zeros(vis.shape[0], np.int64), 1, 1)


def write_table(path: Any, groups: int, dir_bins: int, rig: Sequence[float], radius: float, edges: Sequence[float],
                poses: Any, offsets: Any, indices: Any) -> None:
    """The X146TBL1 file (little endian; layout in cpp/src/x146_table.hpp). The rig centre and the radius are stored as the
    float32 the tool parses from text9 of each, so the lookup and the tool's --mode cells use the same numbers."""
    e = np.asarray(edges, np.float64).reshape(-1)
    cells = (e.size - 1) * int(dir_bins) * int(dir_bins)
    poses = np.asarray(poses, np.uint32).reshape(-1)
    offsets = np.asarray(offsets, np.uint32).reshape(-1)
    indices = np.asarray(indices, np.uint32).reshape(-1)
    if poses.size != cells or offsets.size != cells + 1 or int(offsets[-1]) != indices.size or int(offsets[0]) != 0:
        raise ValueError(f"table arrays do not fit {cells} cells ({poses.size} pose counts, {offsets.size} offsets, "
                         f"{indices.size} indices)")
    if indices.size and int(indices.max()) >= int(groups):
        raise ValueError("a table index is not a group index")
    head = TABLE_MAGIC + struct.pack("<4I", int(groups), int(dir_bins), int(e.size - 1), 0)
    geometry = np.asarray([f32_of_text(v) for v in rig] + [f32_of_text(radius)], "<f4").tobytes()
    body = (np.asarray([f32_of_text(v) for v in e], "<f4").tobytes() + poses.astype("<u4").tobytes()
            + offsets.astype("<u4").tobytes() + indices.astype("<u4").tobytes())
    Path(path).write_bytes(head + geometry + body)


def read_table(path: Any) -> Dict[str, Any]:
    """The table file back as a dict (groups, dir_bins, shell_bins, rig, radius, edges, poses, offsets, indices), with the
    checks of the tool's ParseTable: magic, sizes, ascending edges, rising offsets, ascending in-range indices per cell."""
    raw = Path(path).read_bytes()
    if raw[:8] != TABLE_MAGIC or len(raw) < 8 + 16 + 16:
        raise ValueError(f"{path} is not an X146TBL1 table")
    groups, dir_bins, shell_bins, _ = struct.unpack_from("<4I", raw, 8)
    geometry = np.frombuffer(raw, "<f4", 4, 24)
    if groups == 0 or dir_bins == 0 or shell_bins == 0 or not geometry[3] > 0.0:
        raise ValueError(f"{path}: a zero size or radius in the header")
    cells = shell_bins * dir_bins * dir_bins
    at = 40
    need = 4 * ((shell_bins + 1) + cells + (cells + 1))
    if len(raw) < at + need:
        raise ValueError(f"{path}: the table arrays are cut short")
    edges = np.frombuffer(raw, "<f4", shell_bins + 1, at)
    at += 4 * (shell_bins + 1)
    poses = np.frombuffer(raw, "<u4", cells, at)
    at += 4 * cells
    offsets = np.frombuffer(raw, "<u4", cells + 1, at)
    at += 4 * (cells + 1)
    if not (edges[0] > 0.0 and np.all(np.diff(edges) > 0.0)):
        raise ValueError(f"{path}: the shell edges are not positive and ascending")
    if offsets[0] != 0 or np.any(np.diff(offsets.astype(np.int64)) < 0) or len(raw) != at + 4 * int(offsets[-1]):
        raise ValueError(f"{path}: the offsets do not rise to the index count")
    indices = np.frombuffer(raw, "<u4", int(offsets[-1]), at)
    if indices.size:
        if int(indices.max()) >= groups:
            raise ValueError(f"{path}: an index is not a group index")
        falls = np.flatnonzero(np.diff(indices.astype(np.int64)) <= 0) + 1   # positions that do not rise
        if np.setdiff1d(falls, offsets).size:
            raise ValueError(f"{path}: a cell's indices are not ascending")
    return {"groups": int(groups), "dir_bins": int(dir_bins), "shell_bins": int(shell_bins),
            "rig": geometry[:3].copy(), "radius": float(geometry[3]), "edges": edges.copy(), "poses": poses.copy(),
            "offsets": offsets.copy(), "indices": indices.copy()}


def table_rows(groups: int, poses: Any, offsets: Any, indices: Any, cells: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(rows (V, G) bool, hit (V,) bool): the table's answer per pose BEFORE the frustum. A pose whose cell is filled keeps
    the cell's groups (a hit); a pose with cell -1 or an empty cell keeps every group (a miss: the frustum decides alone)."""
    poses = np.asarray(poses).reshape(-1)
    offsets = np.asarray(offsets, np.int64).reshape(-1)
    indices = np.asarray(indices, np.int64).reshape(-1)
    c = np.asarray(cells, np.int64).reshape(-1)
    if c.size and (c.max() >= poses.size or c.min() < -1):
        raise ValueError(f"a cell index is outside -1..{poses.size - 1}")
    rows = np.ones((c.size, int(groups)), bool)
    hit = np.zeros(c.size, bool)
    for v, cell in enumerate(c):
        if cell >= 0 and poses[cell] > 0:
            hit[v] = True
            rows[v] = False
            rows[v, indices[offsets[cell]:offsets[cell + 1]]] = True
    return rows, hit


def final_keep(table_answer: Any, frustum: Any) -> np.ndarray:
    """(V, G) bool: the groups drawn = the table's answer AND the light-frustum mask (design rule 1: no group outside the
    light frustum is ever drawn, whatever the table says). ValueError on a shape mismatch."""
    t = np.asarray(table_answer, bool)
    fr = np.asarray(frustum, bool)
    if t.shape != fr.shape or t.ndim != 2:
        raise ValueError(f"table answer {t.shape} and frustum mask {fr.shape} differ")
    return t & fr


def hit_rate(hit: Any) -> float:
    h = np.asarray(hit, bool).reshape(-1)
    if h.size == 0:
        raise ValueError("no pose")
    return float(h.mean())


def hidden_share(kept: Any, visible: Any) -> float:
    """Pooled share of the visible groups that the kept set drops (the holes): dropped visible / all visible, over every
    light pose. 0.0 when no group is visible anywhere. The same definition as idea 109's hidden_share."""
    vis = np.asarray(visible, bool)
    k = np.asarray(kept, bool)
    if vis.shape != k.shape:
        raise ValueError(f"kept {k.shape} and visible {vis.shape} differ")
    total = int(np.count_nonzero(vis))
    return float(np.count_nonzero(vis & ~k)) / total if total else 0.0


def table_reasons(kept: Any, frustum: Any, hit: Any) -> List[str]:
    """Why a table decides nothing on this mesh and seed ([] when it decides): no held-out pose hits a filled cell, or the
    kept groups equal the light-frustum groups on every pose, or nothing is kept on any pose."""
    k = np.asarray(kept, bool)
    fr = np.asarray(frustum, bool)
    if k.shape != fr.shape or k.ndim != 2 or k.shape[0] == 0:
        raise ValueError(f"kept {k.shape} and frustum {fr.shape} must be the same non-empty (V, G)")
    reasons: List[str] = []
    if not np.asarray(hit, bool).any():
        reasons.append("no held-out pose hits a filled table cell (every pose falls back to the light frustum)")
    if np.array_equal(k, fr):
        reasons.append("the table changes nothing beyond the light frustum (the same groups on every pose)")
    if not k.any():
        reasons.append("the table keeps no group on any pose")
    return reasons


# -- the full-run estimate ------------------------------------------------------------------------------------------------------

ESTIMATE_LABELS_MAX_MIN = 30.0   # above this the labels stage must say why it cannot be faster
ESTIMATE_TOTAL_LOUD_H = 3.0      # above this the estimate is printed as a loud warning


def estimate_labels_units(poses_per_mesh: Sequence[int], groups_per_mesh: Sequence[int]) -> int:
    """The labels work of one run in pose x (group + 1) units: one depth prepass plus one samples-passed query and one
    draw call per group, per light pose. ValueError on differing lengths or a negative count."""
    p, g = list(map(int, poses_per_mesh)), list(map(int, groups_per_mesh))
    if len(p) != len(g) or any(v < 0 for v in p + g):
        raise ValueError("one non-negative pose count and group count per mesh")
    return int(sum(a * (b + 1) for a, b in zip(p, g)))


def scale_seconds(quick_seconds: float, quick_units: int, full_units: int) -> float:
    """Full-run seconds for `full_units` of work at the rate the quick run measured (`quick_seconds` for `quick_units`).
    ValueError unless the quick run measured positive work and time."""
    if not (quick_seconds > 0.0) or quick_units <= 0 or full_units < 0:
        raise ValueError("the quick run must have measured positive seconds and units")
    return float(quick_seconds) * float(full_units) / float(quick_units)


# -- frame cost and the room pre-check -----------------------------------------------------------------------------------------

def frame_cost(gpu_ns: Any, pick_ns: Any, submit_ns: Any, arm: str = "") -> np.ndarray:
    """Per pose, ns per frame: the GPU time of the pass + the CPU time of the decision + the CPU time of the hand-off (the
    multi-draw call). Everything an arm does per frame is in it. ValueError on a shape mismatch, a negative or non-finite
    part, or a total that is not positive."""
    g = np.asarray(gpu_ns, np.float64)
    p = np.asarray(pick_ns, np.float64)
    s = np.asarray(submit_ns, np.float64)
    if not (g.shape == p.shape == s.shape):
        raise ValueError(f"arm {arm!r}: GPU {g.shape}, decision {p.shape} and hand-off {s.shape} differ")
    for name, part in (("GPU", g), ("decision", p), ("hand-off", s)):
        if not np.isfinite(part).all() or (part < 0.0).any():
            raise ValueError(f"arm {arm!r}: a {name} time is not finite and >= 0")
    total = g + p + s
    if not (total > 0.0).all():
        raise ValueError(f"arm {arm!r}: a frame cost is not positive")
    return total


def room_share(oracle_over_frustum: float) -> float:
    """The room a perfect per-pose answer has against the light frustum, in frame cost: 1 - (oracle / frustum).
    NaN stays NaN."""
    return float(1.0 - float(oracle_over_frustum))


def room_problems(rooms: Dict[str, float], minimum: float = ROOM_MIN) -> List[str]:
    """One line per tier whose room is under `minimum` or not finite ([] when every tier has room)."""
    out: List[str] = []
    for tier, room in rooms.items():
        if not np.isfinite(room):
            out.append(f"{tier}: the room is not finite")
        elif room < minimum:
            out.append(f"{tier}: the exact visible set is only {100.0 * room:.2f} % cheaper than the light frustum "
                       f"(under {100.0 * minimum:.0f} %)")
    return out


def pct_faster(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


# -- the tool's CSV and header --------------------------------------------------------------------------------------------------

SHADOW_COLUMNS = ["pose", "arm", "casters", "kept_triangles", "ranges", "hit", "cell", "gpu_ns_median", "gpu_ns_min",
                  "pick_ns_median", "pick_ns_p95", "submit_ns_median"]
HEADER_KEYS = ["tool", "renderer", "vendor", "power_start", "power_end", "allow_battery", "adjacent_same_mesh",
               "order_seed", "warmup", "repeats", "draws", "ns_per", "map", "fovy", "near", "far", "poses", "groups",
               "triangles", "discrete_exports"]
_INT_COLUMNS = ("pose", "casters", "kept_triangles", "ranges", "hit", "cell")
_FLOAT_COLUMNS = ("gpu_ns_median", "gpu_ns_min", "pick_ns_median", "pick_ns_p95", "submit_ns_median")


def read_shadow_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """(header, rows): the '# key=value' lines as a dict, then the typed rows of SHADOW_COLUMNS (every *_ns value is per
    frame). ValueError when the column line is not SHADOW_COLUMNS or a row does not parse."""
    header: Dict[str, str] = {}
    rows: List[Dict[str, Any]] = []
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
            r: Dict[str, Any] = dict(zip(cols, fields))
            for c in _INT_COLUMNS:
                r[c] = int(r[c])
            for c in _FLOAT_COLUMNS:
                r[c] = float(r[c])
            rows.append(r)
    if cols is None:
        raise ValueError(f"{path}: no column line")
    return header, rows


def header_problems(header: Dict[str, str], *, order_seed: int, warmup: int, repeats: int, draws: int,
                    allow_battery: bool) -> List[str]:
    """Problems in the tool's header ([] when it is what the flow asked for): every key present, the recipe values as
    configured, times per frame, no arm timed twice in a row, and AC power at the start and the end unless allow_battery."""
    problems = [f"missing header key {k}" for k in HEADER_KEYS if k not in header]
    if problems:
        return problems
    want = {"order_seed": order_seed, "warmup": warmup, "repeats": repeats, "draws": draws}
    for k, v in want.items():
        if header[k] != str(v):
            problems.append(f"{k} is {header[k]}, configured {v}")
    if header["ns_per"] != "frame":
        problems.append(f"the times are per {header['ns_per']}, expected per frame")
    if header["adjacent_same_mesh"] != "0":
        problems.append("the order rule did not hold (adjacent_same_mesh is not 0)")
    if not allow_battery and (header["power_start"] != "1" or header["power_end"] != "1"):
        problems.append(f"not on AC power (power_start={header['power_start']}, power_end={header['power_end']})")
    return problems


def arm_series(rows: Sequence[Dict[str, Any]], arm: str, n_poses: int, column: str) -> np.ndarray:
    """(n_poses,) float64: `column` of one arm, in pose order. ValueError unless every pose 0..n_poses-1 appears once."""
    by_pose = {int(r["pose"]): float(r[column]) for r in rows if r["arm"] == arm}
    count = sum(1 for r in rows if r["arm"] == arm)
    if count != n_poses or sorted(by_pose) != list(range(n_poses)):
        raise ValueError(f"arm {arm}: {count} rows, expected one for each of {n_poses} poses")
    return np.asarray([by_pose[p] for p in range(n_poses)], np.float64)
