"""
Idea 114 (mouse picking, the child the network keeps is entered first): the gate sentence, its note, its GateSpec, the keep
checks (the network-must-decide guard), the pick pixels, the tree, keep and pick file layouts and the tool's argument list.
Numbers in, numbers out; numpy and the engine's gate_spec only, no import of another idea.
Plan: .ignore/implementation/plan_pick_ray_first_node.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC          the gate sentence (plan section 2, verbatim), its tag and its GateSpec (one row per tier)
    keep_problem                       the network-must-decide guard on one mesh and seed's keep probabilities (plan 2)
    split_pick_pixels                  the seeded mouse pixels that every arm and view shares (plan 3.4)
    write_pixels                       the pixel file the tool reads (plan 3.5)
    read_pick_csv                      the tool's PREFIX_pick.csv: (header, rows) (plan 3.5)
    pick_header_problems               the header checks of one pick file (power, order rule, sizes) (plan 3.5)
    view_values                        one arm's per-view value from the tool's rows, in view order (plan 3.5)
    flip_shares, flip_share_problem    the guard: a learned arm's flips over its both-hit nodes, at least 1 % pooled over the views and a non-zero share on at least 90 % of the views (plan 2, owner decision 58)
    baseline_work_problem              the guard: the standard walk must hit something on some view (plan 2)
    direction_sums                     per cap direction, the sum of its views' values (plan 3.6)
    tool_arguments                     the tool's argv (plan 3.5)
    write_tree_file, read_tree_file    the tree file the tool reads (plan 3.2)
    write_keep_file                    the (views, nodes) float32 keep file the tool reads (plan 3.3)
"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED 2026-11-13:
# the owner's round 51 item 5 asks for a redesign, so the learned arm is now the child order of the same exact walk, and the
# sentence is tagged [ambigious] [need revision] for the owner to read before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled sum over views of the CPU time per ray of the learned pick (the same near-first tree walk, "
        "entering first the child of each node that the network keeps more) / the pooled sum over views of the CPU time per "
        "ray of the standard near-first tree walk (no network) < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A "
        "control (the standard walk timed twice, each with its own sample order) must have a CI half-width of at most 0.5 % and "
        "a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, "
        "the verdict is INCOMPLETE, recorded BLOCKED. A network output that is the same on every view, that keeps or drops every "
        "node on every view at the network's calibrated threshold tau (idea 100's train stage), or whose child-order flip share "
        "(flips over the inner nodes with both children hit) is below 1 % on any view, on any mesh and seed, ends the run BLOCKED "
        "(degenerate). The pick is exact, so the correctness counts (picks whose hit differs from the standard walk), the two "
        "ablations (a constant child order, a camera-distance child order), the tinybvh reference arm, the order flips, the flip "
        "shares and the hit shares are reported only.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision] (plan_pick_ray_first_node.md "
            "section 2, the owner to read before any run)")

UNITS_EXPECTED = 3
GIB = 1024 ** 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the standard near-first tree walk (no network, idea 114's tool, arm baseline=bvh), timed on the same views and rays",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned child order) / (standard walk), with a percentile CI from resampling the shared cap direction "
          "ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control "
          "(baseline_b / baseline, the same statistic) is read before the gate; the two ablations (constant and camera-distance "
          "child order), the order flips, the hit shares and the correctness counts are reported, never gated")


# -- keep probabilities and the network-must-decide guard (plan 2, 3.3) ---------------------------------------------------

def keep_problem(keep: Any, tau: float) -> Optional[str]:
    """None when the network's keep probabilities (V, N) say something per view, else the BLOCKED reason. Degenerate when
    every view gets the same output, or when every node of every view is kept or every node is dropped at the network's own
    calibrated threshold tau (idea 100: a node is kept when keep_prob >= tau). ValueError for a wrong shape, a non-finite value
    or a tau that is not a finite number in [0, 1]."""
    kp = np.asarray(keep, np.float64)
    if kp.ndim != 2 or kp.shape[0] < 1 or kp.shape[1] < 1:
        raise ValueError(f"keep must be a non-empty (views, nodes) array, got {kp.shape}")
    if not np.isfinite(kp).all():
        raise ValueError("a keep probability is not finite")
    if not (np.isfinite(float(tau)) and 0.0 <= float(tau) <= 1.0):
        raise ValueError(f"tau must be a finite number in [0, 1], got {tau!r}")
    if kp.shape[0] > 1 and float(np.ptp(kp, axis=0).max()) == 0.0:
        return "degenerate: the network gives the same output on every view"
    share = (kp >= float(tau)).mean(axis=1)
    if bool(np.all((share == 0.0) | (share == 1.0))):
        return f"degenerate: the network keeps or drops every node on every view at tau {float(tau):.6g}"
    return None


FLIP_SHARE_FLOOR = 0.01  # the owner's round 51 floor: a learned order must flip at least 1 % of the both-hit nodes, pooled over the views
FLIP_VIEW_SHARE_MIN = 0.90  # owner decision 58 (2026-11-16): at least 90 % of the views must have a non-zero flip share


def flip_shares(rows: Sequence[Mapping[str, str]], arm: str, views: Sequence[int]) -> List[float]:
    """Per view, the flip share of arm `arm`: order flips over the inner nodes with both children hit (0 when there are none).
    ValueError when a view has no row for the arm."""
    flips = _per_view(rows, arm, views, "order_flips")
    both = _per_view(rows, arm, views, "both_hit")
    return [(f / b if b > 0 else 0.0) for f, b in zip(flips, both)]


def flip_share_problem(rows: Sequence[Mapping[str, str]], arm: str, views: Sequence[int]) -> Optional[str]:
    """None when arm `arm` changes the child order enough (owner decision 58, 2026-11-16, read over the views POOLED, not per
    view): the pooled flip share (sum of order_flips over the views / sum of both_hit over the views) is at least 1 %, and at
    least 90 % of the views have a non-zero flip share. Else the BLOCKED reason (plan 2), naming the pooled share, the share of
    views with non-zero flips and up to 5 views with zero flips. ValueError when a view has no row for the arm."""
    flips = _per_view(rows, arm, views, "order_flips")
    both = _per_view(rows, arm, views, "both_hit")
    shares = [(f / b if b > 0 else 0.0) for f, b in zip(flips, both)]
    total_both = sum(both)
    if total_both == 0:
        return f"degenerate: arm {arm} has no both-hit node on any of the {len(views)} views (no child order to flip)"
    pooled = sum(flips) / total_both
    nonzero = sum(1 for s in shares if s > 0) / len(views)
    zero_views = [int(v) for v, s in zip(views, shares) if s <= 0]
    if pooled >= FLIP_SHARE_FLOOR and nonzero >= FLIP_VIEW_SHARE_MIN:
        return None
    return (f"degenerate: arm {arm} pooled flip share {100.0 * pooled:.2f} % (floor {100.0 * FLIP_SHARE_FLOOR:g} %), "
            f"{100.0 * nonzero:.1f} % of views with a non-zero flip share (floor {100.0 * FLIP_VIEW_SHARE_MIN:g} %), "
            f"zero-flip views {zero_views[:5]} (the learned order changes nothing there)")


def baseline_work_problem(rows: Sequence[Mapping[str, str]], arm: str, views: Sequence[int]) -> Optional[str]:
    """None when the standard walk hits something on some view (the baseline does real work at the evaluated cameras)."""
    hits = _per_view(rows, arm, views, "hits")
    if not any(h > 0 for h in hits):
        return f"degenerate: arm {arm} hits nothing on any of the {len(views)} views, the baseline does no work"
    return None


def _per_view(rows: Sequence[Mapping[str, str]], arm: str, views: Sequence[int], column: str) -> List[int]:
    seen: Dict[int, int] = {}
    for r in rows:
        if r["arm"] == arm:
            v = int(r["view"])
            if v in seen:
                raise ValueError(f"arm {arm}: view {v} has two rows")
            seen[v] = int(r[column])
    missing = [int(v) for v in views if int(v) not in seen]
    if missing:
        raise ValueError(f"arm {arm}: no row for views {missing[:5]}")
    return [seen[int(v)] for v in views]


# -- pixels (plan 3.4) -------------------------------------------------------------------------------------------------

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


# -- the tool's CSV (plan 3.5) -----------------------------------------------------------------------------------------

PICK_COLUMNS = ("view", "arm", "rays", "hits", "tri_tests", "box_tests", "both_hit", "order_flips", "median_ns", "min_ns",
                "hit_checksum")
HEADER_KEYS = ("renderer", "power_start", "power_end", "order_seed", "adjacent_same_arm", "warmup", "repeats", "rays",
               "max_group", "triangles", "groups")


def read_pick_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """PREFIX_pick.csv: (header, rows). The `#` lines are the header (`key=value` pairs, the renderer and vendor lines taken
    whole); the other lines are the CSV with the PICK_COLUMNS header. ValueError for a missing column."""
    text = Path(path).read_text(encoding="utf-8")
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            body_text = line[1:].strip()
            if "=" not in body_text:
                continue
            key, value = body_text.split("=", 1)
            if key.strip() in ("renderer", "vendor"):
                header[key.strip()] = value.strip()
                continue
            for word in body_text.split():
                if "=" in word:
                    k, v = word.split("=", 1)
                    header[k.strip()] = v.strip()
        elif line.strip():
            body.append(line)
    reader = csv.DictReader(io.StringIO("\n".join(body)))
    if reader.fieldnames is None or tuple(reader.fieldnames) != PICK_COLUMNS:
        raise ValueError(f"{path}: columns {reader.fieldnames} are not {list(PICK_COLUMNS)}")
    return header, [dict(r) for r in reader]


def pick_header_problems(header: Mapping[str, str], *, renderer_required: str, order_seed: int, warmup: int, repeats: int,
                         rays: int, max_group: int, allow_battery: bool) -> List[str]:
    """Every problem of the tool's header that the flow checks (plan 3.5). Empty when the header is as asked."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    renderer = header["renderer"]
    if renderer_required not in renderer:
        problems.append(f"renderer {renderer!r} does not contain {renderer_required!r}")
    if header["adjacent_same_arm"] != "0":
        problems.append(f"adjacent_same_arm is {header['adjacent_same_arm']!r}, two draws of one arm were back to back")
    expect = {"order_seed": order_seed, "warmup": warmup, "repeats": repeats, "rays": rays, "max_group": max_group}
    for key, want in expect.items():
        if _int_or_none(header[key]) != int(want):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def _int_or_none(text: str) -> Optional[int]:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def disk_problem(free_bytes: float, min_gb: float) -> Optional[str]:
    free_gb = float(free_bytes) / GIB
    if free_gb < float(min_gb):
        return f"{free_gb:.1f} GB free, below min_free_gb {min_gb}; the run is INCOMPLETE"
    return None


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


def tool_arguments(*, mesh_args: Sequence[str], max_group: int, tree: Any, poses: Any, view_rows: Any, pixels: Any, out: Any,
                   width: int, height: int, fovy: float, warmup: int, repeats: int, order_seed: int,
                   arms: Sequence[str]) -> List[str]:
    """The tool's argv after the executable (plan 3.5). `mesh_args` is idea 96's ["--mesh", PATH]. Every arm is NAME=KIND
    (bvh, const, camdist, or order:PATH). ValueError for an arm without '=' or no arm."""
    if not arms:
        raise ValueError("at least one arm is needed")
    for a in arms:
        if "=" not in a:
            raise ValueError(f"arm {a!r} needs NAME=KIND")
    args: List[str] = [*[str(x) for x in mesh_args], "--max-group", str(int(max_group)),
                       "--tree", str(tree), "--poses", str(poses), "--view-rows", str(view_rows), "--pixels", str(pixels),
                       "--out", str(out), "--width", str(int(width)), "--height", str(int(height)),
                       "--fovy", f"{float(fovy):.9g}", "--warmup", str(int(warmup)), "--repeats", str(int(repeats)),
                       "--order-seed", str(int(order_seed))]
    for a in arms:
        args += ["--arm", a]
    return args


# -- the tree and keep files (plan 3.2, 3.3) ----------------------------------------------------------------------------

def write_tree_file(path: Any, left: Any, right: Any, group: Any, group_triangles: Any) -> Path:
    """Writes the tree file, little-endian int32: N; left[N]; right[N]; group[N]; G; counts[G], where counts[g] is the triangle
    count of group g (the tool checks it against its own groups). ValueError for mismatched arrays, leaf ids that are not
    0..G-1 each once, or no leaf."""
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    grp = np.asarray(group, np.int64).reshape(-1)
    counts = np.asarray(group_triangles, np.int64).reshape(-1)
    n = int(lft.shape[0])
    if rgt.shape[0] != n or grp.shape[0] != n:
        raise ValueError("left, right and group must have one entry per node")
    leaves = int(np.count_nonzero(grp >= 0))
    if leaves == 0:
        raise ValueError("the tree has no leaf")
    if sorted(int(g) for g in grp[grp >= 0]) != list(range(leaves)):
        raise ValueError("leaf group ids must be 0..G-1, each once")
    if counts.shape[0] != leaves or (counts < 1).any():
        raise ValueError(f"{counts.shape[0]} group counts for {leaves} leaves (each at least 1 triangle)")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        np.asarray([n], "<i4").tofile(f)
        lft.astype("<i4").tofile(f)
        rgt.astype("<i4").tofile(f)
        grp.astype("<i4").tofile(f)
        np.asarray([leaves], "<i4").tofile(f)
        counts.astype("<i4").tofile(f)
    return out


def read_tree_file(path: Any) -> Dict[str, np.ndarray]:
    """Reads the tree file back (the layout of write_tree_file). ValueError for a short or inconsistent file."""
    raw = np.fromfile(Path(path), dtype="<i4").astype(np.int64)
    if raw.size < 1:
        raise ValueError(f"{path} is empty")
    n = int(raw[0])
    if n < 1 or raw.size < 1 + 3 * n + 1:
        raise ValueError(f"{path}: a tree of {n} nodes does not fit the file")
    left, right, group = raw[1:1 + n], raw[1 + n:1 + 2 * n], raw[1 + 2 * n:1 + 3 * n]
    leaves = int(raw[1 + 3 * n])
    counts = raw[2 + 3 * n:]
    if leaves < 1 or counts.size != leaves:
        raise ValueError(f"{path}: the group count table does not match {leaves} leaves")
    if int(np.count_nonzero(group >= 0)) != leaves:
        raise ValueError(f"{path}: the leaf count does not match the group ids")
    return {"left": left, "right": right, "group": group, "counts": counts}


def write_keep_file(path: Any, keep: Any) -> Path:
    """Writes the keep file: little-endian float32, (views, nodes) row-major (plan 3.3). ValueError for a non-2-D array or a
    non-finite value."""
    k = np.asarray(keep, np.float64)
    if k.ndim != 2 or k.shape[0] < 1:
        raise ValueError(f"keep must be (views, nodes), got {k.shape}")
    if not np.isfinite(k).all():
        raise ValueError("a keep probability is not finite")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    k.astype("<f4").tofile(out)
    return out
