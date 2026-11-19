"""
Idea 112 (a material and state sort learned together with the draw order): the gate sentence (REDESIGNED 2026-11-13), its
note and its GateSpec, the synthetic material ids, the state sort (the baseline), the oracle order used as the training
target, the pair features, the ablation keys, the network-must-decide guard, the order CSV reader and the pixel counter.
Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_state_sort_order.md sections 2, 3.1 to 3.4 and 3.6.

    GATE, DECLARED, GATE_SPEC      the redesigned gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_materials                deterministic shader and texture id per group (plan 3.2; a fixed seed, no other source)
    state_sort_order               the baseline: shader, then texture, then front to back (plan 3.1)
    learned_order                  the order of a key row (the network, or an ablation key)
    count_switches                 state switches of an order: changes of (shader, texture) between consecutive draws
    bucketed_order, oracle_order, rank_targets   the bucketed orders (plan 3.1) and the training target (plan 3.3)
    pair_features                  the 10 network inputs of one view, one row per group (plan 3.4)
    distance_keys, constant_keys   the ablation keys: camera distance per group, and one constant key (plan 3.6)
    pick_directions, pick_rows     the held-out views: evenly spaced direction ids, then their rows (plan 3.6)
    spearman                       rank correlation of two vectors (the held-out check of the network)
    key_guard                      the network-must-decide guard (plan 3.6): the list of problems, empty when it passes
    read_order_csv, ORDER_COLUMNS  the tool's PREFIX_order.csv (plan 3.5): header keys and typed rows
    header_problems                the tool's header checks (order seed, warm-up, repeats, draws, AC power, no repeat arm)
    diff_pixels                    the count of pixels that differ between two frames (reported, never gated)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, List, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED 2026-11-13
# (owner round 51, item 5: a reduced design, 12 directions, 3 seeds, 3 meshes per tier, N = 64 passes per query); tagged
# [ambigious] [need revision] for the owner to read before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes (3 per tier), on the synthetic "
        "material and texture ids of section 3.2 and on 12 of idea 89's held-out far cap directions (their cap_holdout views "
        "at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of "
        "N = 64 repeated passes per timer query over the mesh's draw set in the learned order (the network's sort key per view, cut into 3 depth buckets and state-sorted inside each; "
        "state switches counted, not timed separately) / that of the state sort (the same draw set sorted by shader, "
        "then texture, front to back within each state) < 1, the median over the tier's meshes, and the upper end of its "
        "95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, "
        "< 1, with two arms of one view never timed back to back; the network-must-decide guard (plan section 3.6) must pass "
        "on every mesh and seed, else the verdict is BLOCKED (degenerate). Per tier, a pooled A/A control (the state sort "
        "timed twice, on two separate uploads of the mesh) must have a CI half-width of at most 0.5 % and a ratio within "
        "0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict "
        "is INCOMPLETE, recorded BLOCKED. The constant-key and distance-order ablations, the state switches, the ONNX "
        "inference time per view, the kept triangles and the pixel differences against the state sort are reported only; holes are reported only, never a demotion or a gate criterion. A PASS is recorded as UNEARNED (verdict kept, the note says so) when the constant-key or the distance-order ablation is at least as fast as the learned order on some tier.")
DECLARED = ("REDESIGNED 2026-11-13 (owner round 51, items 5 and 6; [ambigious] [need revision], for the owner to read "
            "before any run; plan_state_sort_order.md section 2)")

UNITS_EXPECTED = 3
FEATURES = 10  # the width of pair_features

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_statesort", "<", 1.0), Criterion("ci_upper_vs_statesort", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same draw set sorted by shader, then texture, front to back within each state (the usual engine key), "
             "timed in the same rounds on the same held-out views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned order GPU time) / (state sort GPU time), with a percentile CI from resampling the shared "
          "direction ids jointly across the tier's meshes (10000, seed 20261109); the tier's pooled A/A control "
          "(statesort_b / statesort) is read before the gate; the network-must-decide guard is read before the gate and "
          "ends the run BLOCKED, never a verdict; the ablations, the state switches, the ONNX inference time, the kept "
          "triangles and the pixel differences are reported, never gated")


# -- the synthetic ids (plan 3.2) -------------------------------------------------------------------------------------

def split_materials(groups: int, mesh_index: int, shaders: int, textures: int, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """Shader and texture id per group, drawn from default_rng([seed, mesh_index]): shader in [0, shaders), texture in
    [0, textures). Deterministic for a fixed (seed, mesh_index); the only source of material ids in this idea.
    ValueError for a group count below 1 or fewer than 1 shader or texture."""
    if groups < 1 or shaders < 1 or textures < 1:
        raise ValueError("groups, shaders and textures must each be at least 1")
    rng = np.random.default_rng([int(seed), int(mesh_index)])
    shader = rng.integers(0, shaders, size=groups, dtype=np.int64)
    texture = rng.integers(0, textures, size=groups, dtype=np.int64)
    return shader, texture


# -- the baseline and the counts (plan 3.1) ---------------------------------------------------------------------------

def state_sort_order(draw_set: Any, shader: Any, texture: Any, distance: Any) -> np.ndarray:
    """The baseline order of a view's draw set: the group indices sorted by shader, then texture, then distance (front to
    back); ties by group index (np.lexsort is stable on the index order). `draw_set` is the group indices kept by the
    view. ValueError for mismatched per-group arrays."""
    ids = np.asarray(draw_set, np.int64).reshape(-1)
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    d = np.asarray(distance, np.float64).reshape(-1)
    if not (sh.shape == te.shape == d.shape):
        raise ValueError(f"shader {sh.shape}, texture {te.shape} and distance {d.shape} must cover the same groups")
    if ids.size == 0:
        return ids
    # Keys are the group's values taken in the draw set's own order, so the sort is over the drawn groups only.
    order = np.lexsort((ids, d[ids], te[ids], sh[ids]))  # primary: shader; then texture; then distance; then index
    return ids[order]


def learned_order(draw_set: Any, keys: Any) -> np.ndarray:
    """The learned order of a view's draw set: the group indices sorted by the network's key (ascending), ties by group
    index. Mirrors the tool's learned arm (plan 3.5). ValueError for a key that is not finite."""
    ids = np.asarray(draw_set, np.int64).reshape(-1)
    k = np.asarray(keys, np.float64).reshape(-1)
    if not np.isfinite(k[ids]).all():
        raise ValueError("a key of a drawn group is not finite")
    if ids.size == 0:
        return ids
    order = np.lexsort((ids, k[ids]))
    return ids[order]


def count_switches(order: Any, shader: Any, texture: Any) -> int:
    """State switches of an order: the number of consecutive pairs whose (shader, texture) differ. An order of one draw or
    none has no switch."""
    o = np.asarray(order, np.int64).reshape(-1)
    if o.size < 2:
        return 0
    sh = np.asarray(shader, np.int64)[o]
    te = np.asarray(texture, np.int64)[o]
    return int(np.count_nonzero((sh[1:] != sh[:-1]) | (te[1:] != te[:-1])))


# -- the training target (plan 3.3) -----------------------------------------------------------------------------------

def bucket_order(ranked: Any, shader: Any, texture: Any, buckets: int) -> list:
    """Cuts a ranked sequence of group ids into `buckets` equal-count buckets by rank (bucket of rank k is k * B // n), then
    state-sorts inside each bucket (by shader, then texture, then index). Runs of one state therefore stay inside a
    bucket: at most buckets x states runs per order (owner re-audit S0-2). ValueError for buckets below 1."""
    if int(buckets) < 1:
        raise ValueError("buckets must be at least 1")
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    r = np.asarray(ranked, np.int64).reshape(-1)
    n = r.size
    seq: list = []
    if n == 0:
        return seq
    bucket_of = (np.arange(n, dtype=np.int64) * int(buckets)) // n
    for b in range(int(buckets)):
        block = r[bucket_of == b]
        if block.size:
            block = block[np.lexsort((block, te[block], sh[block]))]
            seq.extend(int(x) for x in block)
    return seq


def bucketed_order(draw_set: Any, keys: Any, shader: Any, texture: Any, buckets: int) -> np.ndarray:
    """The bucketed order of a draw set by one key row (the learned key, the distance, or the constant): the draw set sorted
    by the key (ties by index), cut into `buckets` buckets, state-sorted inside each (plan 3.1). The learned, distance and
    constant arms use this order; the state sort is `state_sort_order`."""
    ids = np.asarray(draw_set, np.int64).reshape(-1)
    k = np.asarray(keys, np.float64).reshape(-1)
    if not np.isfinite(k[ids]).all():
        raise ValueError("a key of a drawn group is not finite")
    if ids.size == 0:
        return ids
    ranked = ids[np.lexsort((ids, k[ids]))]
    return np.asarray(bucket_order(ranked, shader, texture, buckets), np.int64)


def oracle_order(depth: Any, shader: Any, texture: Any, buckets: int) -> np.ndarray:
    """Rank per group (int64, a permutation of 0..G-1) for one view: the visible groups (finite depth) in depth order, cut
    into `buckets` depth buckets and state-sorted inside each (bucket_order); invisible groups (inf depth) last, in index
    order. ValueError for buckets below 1 or mismatched arrays."""
    d = np.asarray(depth, np.float64).reshape(-1)
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    if int(buckets) < 1:
        raise ValueError("buckets must be at least 1")
    if not (d.shape == sh.shape == te.shape):
        raise ValueError(f"depth {d.shape}, shader {sh.shape} and texture {te.shape} must cover the same groups")
    g = d.shape[0]
    vis = np.flatnonzero(np.isfinite(d))
    ranked = vis[np.lexsort((vis, d[vis]))] if vis.size else vis
    seq = bucket_order(ranked, sh, te, buckets)
    seq.extend(int(x) for x in np.flatnonzero(~np.isfinite(d)))
    rank = np.empty(g, np.int64)
    rank[np.asarray(seq, np.int64)] = np.arange(g, dtype=np.int64)
    return rank


def rank_targets(depth_rows: Any, shader: Any, texture: Any, buckets: int) -> np.ndarray:
    """(V, G) float32 targets: oracle_order's rank divided by G - 1 (a value in [0, 1]), one row per training view. A single
    group gives 0. ValueError for a non-2-D depth array."""
    d = np.asarray(depth_rows, np.float64)
    if d.ndim != 2:
        raise ValueError(f"depth_rows must be (V, G), got {d.shape}")
    g = d.shape[1]
    out = np.zeros((d.shape[0], g), np.float32)
    for v in range(d.shape[0]):
        rank = oracle_order(d[v], shader, texture, buckets)
        out[v] = rank / float(max(g - 1, 1))
    return out


# -- the network inputs (plan 3.4) ------------------------------------------------------------------------------------

def pair_features(camera: Any, centroids: Any, normals: Any, triangles: Any, shader: Any, texture: Any, rig_centre: Any,
                  unit_radius: float, shaders: int, textures: int) -> np.ndarray:
    """(G, 10) float32 for one camera position. Columns: the unit direction of (camera - rig) (3), log(|camera - rig| /
    unit_radius) (1), the bias 1.0 (1), log(|centroid - camera| / unit_radius) (1), the dot of the group normal with the
    unit view direction from the group to the camera (1), shader / (shaders - 1) (1), texture / (textures - 1) (1), and
    log1p(triangles) / 10 (1). ValueError for a camera at the rig centre, a camera on a centroid, a non-positive radius or
    shapes that do not match."""
    cam = np.asarray(camera, np.float64).reshape(3)
    c = np.asarray(centroids, np.float64).reshape(-1, 3)
    n = np.asarray(normals, np.float64).reshape(-1, 3)
    tri = np.asarray(triangles, np.float64).reshape(-1)
    sh = np.asarray(shader, np.float64).reshape(-1)
    te = np.asarray(texture, np.float64).reshape(-1)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    if not (c.shape[0] == n.shape[0] == tri.shape[0] == sh.shape[0] == te.shape[0]):
        raise ValueError("centroids, normals, triangles, shader and texture must cover the same groups")
    if int(shaders) < 2 or int(textures) < 2:
        raise ValueError("shaders and textures must be at least 2 to scale their ids")
    d_rig = cam - rig
    r_rig = float(np.linalg.norm(d_rig))
    if r_rig <= 0.0:
        raise ValueError("the camera lies at the rig centre, which has no direction")
    unit_rig = d_rig / r_rig
    to_cam = cam[None, :] - c
    dist = np.linalg.norm(to_cam, axis=1)
    if (dist <= 0.0).any():
        raise ValueError("the camera lies on a group centroid, which has no view direction")
    view = to_cam / dist[:, None]
    out = np.empty((c.shape[0], FEATURES), np.float64)
    out[:, 0:3] = unit_rig[None, :]
    out[:, 3] = np.log(r_rig / radius)
    out[:, 4] = 1.0
    out[:, 5] = np.log(dist / radius)
    out[:, 6] = np.einsum("gk,gk->g", n, view)
    out[:, 7] = sh / float(shaders - 1)
    out[:, 8] = te / float(textures - 1)
    out[:, 9] = np.log1p(tri) / 10.0
    return out.astype(np.float32)


# -- the reported pixel count (plan 3.5) ------------------------------------------------------------------------------

def diff_pixels(frame_a: Any, frame_b: Any) -> int:
    """The number of pixels whose colour differs between two frames of the same size (a pixel differs when any channel
    does). Reported, never gated. ValueError for frames of different shape."""
    a = np.asarray(frame_a)
    b = np.asarray(frame_b)
    if a.shape != b.shape:
        raise ValueError(f"frames {a.shape} and {b.shape} differ in shape")
    if a.ndim == 3:
        return int(np.count_nonzero((a != b).any(axis=2)))
    return int(np.count_nonzero(a != b))


# -- the ablation keys and the held-out views (plan 3.6) --------------------------------------------------------------

def distance_keys(cameras: Any, centroids: Any) -> np.ndarray:
    """(V, G) float32: the distance from each camera to each group centroid. The distance-rule ablation's key (front to
    back, no network). ValueError for a camera row that is not 3 numbers."""
    cam = np.asarray(cameras, np.float64)
    c = np.asarray(centroids, np.float64)
    if cam.ndim != 2 or cam.shape[1] != 3 or c.ndim != 2 or c.shape[1] != 3:
        raise ValueError(f"cameras {cam.shape} and centroids {c.shape} must be (V, 3) and (G, 3)")
    return np.linalg.norm(c[None, :, :] - cam[:, None, :], axis=2).astype(np.float32)


def constant_keys(views: int, groups: int) -> np.ndarray:
    """(V, G) float32 of zeros: the constant-key ablation (every key tied, so the order is the group index order)."""
    if views < 1 or groups < 1:
        raise ValueError("views and groups must each be at least 1")
    return np.zeros((int(views), int(groups)), np.float32)


def pick_directions(direction_ids: Any, count: int) -> np.ndarray:
    """`count` direction ids spread evenly over the sorted shared ids (all of them when there are no more than `count`).
    ValueError for an empty set or a count below 1."""
    ids = np.unique(np.asarray(direction_ids, np.int64).reshape(-1))
    if ids.size == 0 or int(count) < 1:
        raise ValueError("need at least one direction id and a count of at least 1")
    if ids.size <= int(count):
        return ids
    pos = np.unique(np.round(np.linspace(0, ids.size - 1, int(count))).astype(np.int64))
    return ids[pos]


def pick_rows(rows: Any, row_directions: Any, chosen: Any) -> np.ndarray:
    """The view rows (sorted) whose direction (row_directions, aligned with rows) is one of `chosen`. ValueError when the
    two arrays differ in length."""
    r = np.asarray(rows, np.int64).reshape(-1)
    d = np.asarray(row_directions, np.int64).reshape(-1)
    if r.shape != d.shape:
        raise ValueError(f"{r.size} rows and {d.size} directions")
    keep = np.isin(d, np.asarray(chosen, np.int64))
    return np.sort(r[keep])


def subsample_rows(rows: Any, count: int) -> np.ndarray:
    """At most `count` rows, evenly spaced over the sorted rows (all of them when there are no more than `count`)."""
    r = np.unique(np.asarray(rows, np.int64).reshape(-1))
    if int(count) < 1:
        raise ValueError("count must be at least 1")
    if r.size <= int(count):
        return r
    pos = np.unique(np.round(np.linspace(0, r.size - 1, int(count))).astype(np.int64))
    return r[pos]


# -- the network-must-decide guard (plan 3.6) -------------------------------------------------------------------------

def spearman(a: Any, b: Any) -> float:
    """Spearman rank correlation of two vectors of one length (NaN when fewer than 2 values or one is constant)."""
    x = np.asarray(a, np.float64).reshape(-1)
    y = np.asarray(b, np.float64).reshape(-1)
    if x.size != y.size or x.size < 2:
        return float("nan")

    def ranks(v: np.ndarray) -> np.ndarray:
        r = np.empty(v.size, np.float64)
        r[np.argsort(v, kind="stable")] = np.arange(v.size, dtype=np.float64)
        return r

    rx = ranks(x) - (x.size - 1) / 2.0
    ry = ranks(y) - (y.size - 1) / 2.0
    den = float(np.sqrt((rx @ rx) * (ry @ ry)))
    return float("nan") if den == 0.0 else float((rx @ ry) / den)


def key_guard(keys: Any, shader: Any, texture: Any, distance: Any, buckets: int = 3, tie_max: float = 0.05) -> list:
    """The network-must-decide guard of one mesh and seed (plan section 3.6). `keys` and `distance` are (V, G) over the
    held-out views; the order checks use every group as the draw set. Returns the problems found (an empty list passes):
    the output is the same on every view; more than `tie_max` of one view's groups share a key; the learned order is the
    state sort, or the bucketed front-to-back order, on every view; a non-finite key. The held-out rank correlation with the oracle
    is REPORTED, not a guard (owner re-audit). ValueError for shapes that do not match."""
    k = np.asarray(keys, np.float64)
    d = np.asarray(distance, np.float64)
    if k.ndim != 2 or k.shape != d.shape:
        raise ValueError(f"keys {k.shape} and distance {d.shape} must be the same (V, G)")
    views, groups = k.shape
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    if sh.size != groups or te.size != groups:
        raise ValueError("shader and texture must cover every group")
    if views < 1 or groups < 2:
        return ["no held-out views or fewer than 2 groups"]
    if not np.isfinite(k).all():
        return ["a learned key is not finite"]
    problems: list = []
    if float(np.ptp(k, axis=0).max()) <= 1e-9:
        problems.append("the learned output is the same on every view")
    worst_tie = max(1.0 - np.unique(k[v]).size / float(groups) for v in range(views))
    if worst_tie > float(tie_max):
        problems.append(f"{100.0 * worst_tie:.1f} % of one view's groups share a key (limit {100.0 * tie_max:.0f} %)")
    ids = np.arange(groups, dtype=np.int64)
    same_state = True
    same_front = True
    for v in range(views):
        learned = bucketed_order(ids, k[v], sh, te, buckets)
        if same_state and not np.array_equal(learned, state_sort_order(ids, sh, te, d[v])):
            same_state = False
        if same_front and not np.array_equal(learned, bucketed_order(ids, d[v], sh, te, buckets)):
            same_front = False
        if not (same_state or same_front):
            break
    if same_state:
        problems.append("the learned order is the state sort on every view (it changes nothing beyond the baseline)")
    if same_front:
        problems.append("the learned order is the bucketed front-to-back order on every view (it changes nothing beyond "
                        "the distance rule)")
    return problems


# -- the tool's order file and its header (plan 3.5) ------------------------------------------------------------------

ORDER_COLUMNS = ("view", "arm", "draws", "state_switches", "kept_triangles", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median",
                 "diff_pixels_vs_statesort", "draw_calls")
HEADER_KEYS = ("renderer", "vendor", "power_start", "power_end", "order_seed", "adjacent_same_arm", "warmup", "repeats",
               "draws")


def read_order_csv(path: Any) -> tuple:
    """PREFIX_order.csv: (header, rows). The header is the '# key=value' lines; the rows are typed by ORDER_COLUMNS.
    ValueError when the columns differ or a value does not parse."""
    header: dict = {}
    body: list = []
    text = Path(path).read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("#"):
            t = line[1:].strip()
            if "=" in t:
                k, v = t.split("=", 1)
                header[k.strip()] = v.strip()
        elif line.strip():
            body.append(line)
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != ORDER_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(ORDER_COLUMNS)}")
    rows: list = []
    for r in reader:
        try:
            rows.append({"view": int(r["view"]), "arm": r["arm"], "draws": int(r["draws"]),
                         "state_switches": int(r["state_switches"]), "kept_triangles": int(r["kept_triangles"]),
                         "gpu_ns_median": float(r["gpu_ns_median"]), "gpu_ns_min": float(r["gpu_ns_min"]),
                         "cpu_ns_median": float(r["cpu_ns_median"]),
                         "diff_pixels_vs_statesort": int(r["diff_pixels_vs_statesort"]), "draw_calls": int(r["draw_calls"])})
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{path}: row {r!r} does not parse") from exc
    return header, rows


def header_problems(header: dict, *, order_seed: int, warmup: int, repeats: int, draws: int,
                    allow_battery: bool = False) -> list:
    """Every header problem except the renderer (the flow checks it with idea 87's renderer_problem). Empty when the
    header is as asked: the same order seed, warm-up, repeats and draws, no two arms back to back, on AC power."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: list = []
    if header["adjacent_same_arm"] != "0":
        problems.append(f"adjacent_same_arm is {header['adjacent_same_arm']!r}: two arms were timed back to back")
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("draws", draws)):
        try:
            got = int(header[key])
        except ValueError:
            got = None
        if got != int(want):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems
