"""
Idea 114 (mouse picking that tests the likely-hit tree node first): the gate sentence, its note, its GateSpec, the hint rows,
the pick pixels, the tree and hint file layouts and the tool's argument list. Numbers in, numbers out; numpy only, no import
of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_pick_ray_first_node.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC          the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    hint_rows                          per view, the K leaves with the highest keep probability, best first (plan 3.3)
    split_pick_pixels                  the seeded mouse pixels that every arm and view shares (plan 3.4)
    write_pixels                       the pixel file the tool reads (plan 3.5)
    view_values                        one arm's per-view value from the tool's CSV rows (plan 3.5)
    direction_sums                     per cap direction, the sum of its views' values (plan 3.6)
    tool_arguments                     the tool's argv (plan 3.5)
    write_tree_file, read_tree_file    the tree and leaf triangle lists the tool reads (plan 3.2)
    write_hint_file                    the (views, K) int32 hint file the tool reads (plan 3.3)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled sum over views of the CPU time per ray of the learned pick (the leaves of the view's hint tested "
        "first, then the same near-first tree walk) / the pooled sum over views of the CPU time per ray of the standard "
        "near-first tree walk (no hint) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 "
        "resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the "
        "standard walk timed twice, each with its own sample order) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the "
        "verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness (picks whose hit differs from the standard "
        "walk) are reported only.")
DECLARED = "PROPOSED 2026-11-13, not yet confirmed by the owner (plan_pick_ray_first_node.md section 2)"

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the standard near-first tree walk (no hint, idea 114's tool, arm bvh), timed on the same views and rays",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned pick) / (standard walk), with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (baseline_b "
          "/ baseline, the same statistic) is read before the gate; the nodes tested, the hit shares, the ONNX inference time "
          "and the correctness counts are reported, never gated")


# -- hints and pixels (plan 3.3, 3.4) ------------------------------------------------------------------------------------

def hint_rows(keep_prob: Any, group_of_node: Any, k: int) -> np.ndarray:
    """(V, K) int64: per view, the K leaves (group ids) with the highest keep probability, best first; ties by node id, and
    -1 pads a view with fewer leaves than K. `group_of_node` is (N,) with a group id for a leaf and -1 for an inner node.
    ValueError for mismatched shapes, K < 1, a non-finite probability or a tree without a leaf."""
    kp = np.asarray(keep_prob, np.float64)
    grp = np.asarray(group_of_node, np.int64).reshape(-1)
    if kp.ndim != 2 or kp.shape[1] != grp.shape[0]:
        raise ValueError(f"keep_prob {kp.shape} must be (V, {grp.shape[0]})")
    if int(k) < 1:
        raise ValueError("k must be at least 1")
    if not np.isfinite(kp).all():
        raise ValueError("a keep probability is not finite")
    leaves = np.flatnonzero(grp >= 0)
    if leaves.size == 0:
        raise ValueError("the tree has no leaf")
    out = np.full((kp.shape[0], int(k)), -1, np.int64)
    for v in range(kp.shape[0]):
        order = leaves[np.lexsort((leaves, -kp[v, leaves]))]  # primary: probability, descending; then node id
        take = order[: int(k)]
        out[v, : take.size] = grp[take]
    return out


def split_pick_pixels(seed: int, count: int, width: int, height: int) -> np.ndarray:
    """(count, 2) int64 pixel positions (x, y), uniform over the image, from a fixed seed. Every arm and view uses this one
    list. ValueError for a count or size below 1."""
    if int(count) < 1 or int(width) < 1 or int(height) < 1:
        raise ValueError("count, width and height must be at least 1")
    rng = np.random.default_rng(int(seed))
    xs = rng.integers(0, int(width), size=int(count), dtype=np.int64)
    ys = rng.integers(0, int(height), size=int(count), dtype=np.int64)
    return np.column_stack([xs, ys])


def write_pixels(path: Any, pixels: Any) -> Path:
    """Writes the pixel file: one `x,y` line per pick, in order. Returns the path."""
    px = np.asarray(pixels, np.int64)
    if px.ndim != 2 or px.shape[1] != 2:
        raise ValueError(f"pixels must be (count, 2), got {px.shape}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{int(x)},{int(y)}\n" for x, y in px), encoding="utf-8")
    return out


# -- tool outputs and the gate sums (plan 3.5, 3.6) ----------------------------------------------------------------------

def view_values(rows: Sequence[Mapping[str, str]], arm: str, views: Sequence[int]) -> np.ndarray:
    """One arm's per-view value (the tool's median_ns, per ray) in the order of `views`. Every view must have exactly one
    row for the arm; ValueError otherwise, or for a non-finite value."""
    want = [int(v) for v in views]
    seen: Dict[int, float] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        v = int(r["view"])
        if v in seen:
            raise ValueError(f"arm {arm}: view {v} has two rows")
        seen[v] = float(r["median_ns"])
    missing = [v for v in want if v not in seen]
    if missing:
        raise ValueError(f"arm {arm}: no row for views {missing[:5]}")
    out = np.asarray([seen[v] for v in want], np.float64)
    if not np.isfinite(out).all():
        raise ValueError(f"arm {arm}: a value is not finite")
    return out


def direction_sums(values: Any, view_dirs: Any, ids: Any) -> np.ndarray:
    """(len(ids),) float64: for each cap direction id, the sum of the values of its views. ValueError for mismatched shapes."""
    v = np.asarray(values, np.float64).reshape(-1)
    d = np.asarray(view_dirs, np.int64).reshape(-1)
    if v.shape != d.shape:
        raise ValueError(f"values {v.shape} and view directions {d.shape} differ")
    out = np.zeros(len(ids), np.float64)
    for i, direction in enumerate(ids):
        out[i] = v[d == int(direction)].sum()
    return out


def tool_arguments(*, mesh_args: Sequence[str], tree: Any, poses: Any, view_rows: Any, pixels: Any, out: Any, width: int,
                   height: int, fovy: float, warmup: int, repeats: int, order_seed: int, arms: Sequence[str]) -> List[str]:
    """The tool's argv after the executable (plan 3.5). `mesh_args` is idea 96's ["--mesh", PATH]. Every arm is NAME=KIND
    (bvh, or hint:PATH). ValueError for an arm without '=' or no arm."""
    if not arms:
        raise ValueError("at least one arm is needed")
    for a in arms:
        if "=" not in a:
            raise ValueError(f"arm {a!r} needs NAME=KIND")
    args: List[str] = [*[str(x) for x in mesh_args],
                       "--tree", str(tree), "--poses", str(poses), "--view-rows", str(view_rows), "--pixels", str(pixels),
                       "--out", str(out), "--width", str(int(width)), "--height", str(int(height)),
                       "--fovy", f"{float(fovy):.9g}", "--warmup", str(int(warmup)), "--repeats", str(int(repeats)),
                       "--order-seed", str(int(order_seed))]
    for a in arms:
        args += ["--arm", a]
    return args


# -- the tree and hint files (plan 3.2, 3.3) -----------------------------------------------------------------------------

def write_tree_file(path: Any, left: Any, right: Any, group: Any, group_triangles: Sequence[Any]) -> Path:
    """Writes the tree file, little-endian int32: N; left[N]; right[N]; group[N]; G; offsets[G+1]; tris. `group_triangles[g]`
    lists the triangle indices of leaf g. ValueError for mismatched arrays, leaf ids that are not 0..G-1, or no leaf."""
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    grp = np.asarray(group, np.int64).reshape(-1)
    n = int(lft.shape[0])
    if rgt.shape[0] != n or grp.shape[0] != n:
        raise ValueError("left, right and group must have one entry per node")
    leaves = int(np.count_nonzero(grp >= 0))
    if leaves == 0:
        raise ValueError("the tree has no leaf")
    if sorted(int(g) for g in grp[grp >= 0]) != list(range(leaves)):
        raise ValueError("leaf group ids must be 0..G-1, each once")
    if len(group_triangles) != leaves:
        raise ValueError(f"{len(group_triangles)} triangle lists for {leaves} leaves")
    lists = [np.asarray(t, np.int64).reshape(-1) for t in group_triangles]
    if any((t < 0).any() or (t >= 2**31).any() for t in lists):
        raise ValueError("a triangle index is out of the int32 range")
    offsets = np.zeros(leaves + 1, np.int64)
    offsets[1:] = np.cumsum([t.size for t in lists])
    flat = np.concatenate(lists) if int(offsets[-1]) > 0 else np.zeros(0, np.int64)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        np.asarray([n], "<i4").tofile(f)
        lft.astype("<i4").tofile(f)
        rgt.astype("<i4").tofile(f)
        grp.astype("<i4").tofile(f)
        np.asarray([leaves], "<i4").tofile(f)
        offsets.astype("<i4").tofile(f)
        flat.astype("<i4").tofile(f)
    return out


def read_tree_file(path: Any) -> Dict[str, np.ndarray]:
    """Reads the tree file back (the layout of write_tree_file). ValueError for a short or inconsistent file."""
    raw = np.fromfile(Path(path), dtype="<i4").astype(np.int64)
    if raw.size < 1:
        raise ValueError(f"{path} is empty")
    n = int(raw[0])
    pos = 1
    if n < 1 or raw.size < pos + 3 * n + 1:
        raise ValueError(f"{path}: a tree of {n} nodes does not fit the file")
    left, right, group = raw[pos:pos + n], raw[pos + n:pos + 2 * n], raw[pos + 2 * n:pos + 3 * n]
    pos += 3 * n
    leaves = int(raw[pos])
    pos += 1
    if leaves < 1 or raw.size < pos + leaves + 1:
        raise ValueError(f"{path}: the leaf table does not fit the file")
    offsets = raw[pos:pos + leaves + 1]
    pos += leaves + 1
    tris = raw[pos:]
    if int(offsets[0]) != 0 or int(offsets[-1]) != tris.size or (np.diff(offsets) < 0).any():
        raise ValueError(f"{path}: the leaf offsets do not cover the triangle list")
    if int(np.count_nonzero(group >= 0)) != leaves:
        raise ValueError(f"{path}: the leaf count does not match the group ids")
    return {"left": left, "right": right, "group": group, "offsets": offsets, "tris": tris}


def write_hint_file(path: Any, hints: Any) -> Path:
    """Writes the hint file: little-endian int32, (views, K), row-major, -1 padded (plan 3.3). Returns the path."""
    h = np.asarray(hints, np.int64)
    if h.ndim != 2:
        raise ValueError(f"hints must be (views, K), got {h.shape}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    h.astype("<i4").tofile(out)
    return out
