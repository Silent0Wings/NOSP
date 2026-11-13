"""
Idea 116 (a collision broad phase with learned pair pruning per region): the gate sentence, its note and its GateSpec, the
deterministic scene motion, the regions of a tree, the overlap pairs, the region features and labels, a logistic network in
numpy, the keep threshold, the binary writers of the tool's inputs and the tool's CSV reader. Numbers in, numbers out; numpy
only, no import of another idea (idea 100's node_core is loaded by path in run_flow; the engine's gate_spec only, as idea 97's
pick_core does). Plan: .ignore/implementation/plan_broadphase_pair_pruning.md, sections 2 and 3.

    GATE, DECLARED, GATE_SPEC              the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    SPLIT_SEEDS, split_motion              the scenes: deterministic body boxes (plan 3.1)
    tree_cut, region_ids                   the regions of a tree, and the region of each body centre (plan 3.2)
    overlap_pairs                          the overlapping body pairs of one frame (plan 3.1)
    region_features, region_labels         the network's inputs and labels for one scene (plan 3.3)
    split_init, fit_logistic, predict      the region network in numpy (plan 3.3)
    choose_tau, missed_share               the keep threshold (plan 3.4)
    write_regions, write_bodies, write_probs, read_dump    the tool's binary inputs and the parity dump (plan 3.5)
    read_rows, header_problems, check_rows, column_sums    the tool's CSV (plan 3.6)
"""
from __future__ import annotations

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
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (16 test "
        "scenes of 100 frames, 512 bodies each, split seed of the test split), taking each mesh's worst of 3 seeds: the median "
        "over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre "
        "in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in "
        "kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end "
        "of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's "
        "meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of "
        "at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's "
        "CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed "
        "overlapping pairs (correctness) are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_broadphase_pair_pruning.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_sap", "<", 1.0), Criterion("ci_upper_vs_sap", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="sort-and-sweep over every body with the same boxes (the usual engine broad phase), timed in the same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (CPU time of the learned pass) / (CPU time of sort-and-sweep over all bodies), with a percentile CI from "
          "resampling the test scenes jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (sort-and-sweep timed twice, the same statistic) is read before the gate; the candidate pairs, the "
          "missed overlapping pairs and their share, the kept bodies and the network's inference time are reported, never gated")

# The scenes: one seed per split (plan 3.1). A scene is drawn from default_rng([split seed, scene index]).
SPLIT_SEEDS = {"train": 20261116, "calib": 20261117, "test": 20261118}
ATTRACTORS = 3

# The tool's CSV (plan 3.6), frozen.
COLUMNS = ("scene", "frame", "arm", "candidates", "reported_pairs", "true_pairs", "kept_bodies", "cpu_ns_median",
           "cpu_ns_min")
HEADER_KEYS = ("tool", "host_cpu", "order_seed", "warmup", "repeats", "scenes", "frames", "bodies", "regions")
FEATURES = ("log_count_1", "log_count_2", "count_change", "mean_speed_1", "log_extent")


# -- scenes (plan 3.1) ------------------------------------------------------------------------------------------------

def split_motion(split: str, scene: int, box_min: Any, box_max: Any, bodies: int, frames: int, half: float,
                 speed: float) -> np.ndarray:
    """(frames, bodies, 6) float32 boxes [min xyz, max xyz] of one scene. Each body is pulled towards one of ATTRACTORS
    attractors (drawn per scene; they drift slowly) with noise, and reflected at the walls of the box [box_min, box_max]
    (the mesh's root box). Seeded per (split, scene): the same scene in every run. ValueError when the box is too small for
    the body half size or a size is not positive."""
    if split not in SPLIT_SEEDS:
        raise ValueError(f"unknown split {split!r}")
    lo = np.asarray(box_min, np.float64).reshape(3)
    hi = np.asarray(box_max, np.float64).reshape(3)
    span = hi - lo
    if bodies < 1 or frames < 1 or not (half > 0.0 and speed > 0.0):
        raise ValueError("bodies and frames must be 1 or more, the half size and speed positive")
    if (span <= 2.0 * half).any():
        raise ValueError("the box is too small for the body half size")
    rng = np.random.default_rng([SPLIT_SEEDS[split], int(scene)])
    start = lo + span * rng.uniform(0.1, 0.9, size=(ATTRACTORS, 3))
    drift = rng.normal(0.0, speed * 0.05, size=(ATTRACTORS, 3))
    owner = rng.integers(0, ATTRACTORS, size=bodies)
    pos = lo + span * rng.uniform(0.0, 1.0, size=(bodies, 3))
    vel = rng.normal(0.0, speed, size=(bodies, 3))
    inner_lo, inner_hi = lo + half, hi - half
    out = np.empty((frames, bodies, 6), np.float32)
    for t in range(frames):
        attractor = np.clip(start + drift * t, lo, hi)
        to = attractor[owner] - pos
        dist = np.linalg.norm(to, axis=1, keepdims=True)
        pull = speed * to / np.maximum(dist, 1e-12)
        noise = rng.normal(0.0, speed * 0.3, size=(bodies, 3))
        vel = 0.8 * vel + 0.5 * pull + noise
        pos = pos + vel
        below, above = pos < inner_lo, pos > inner_hi
        pos = np.where(below, 2.0 * inner_lo - pos, pos)
        pos = np.where(above, 2.0 * inner_hi - pos, pos)
        vel = np.where(below | above, -vel, vel)
        out[t, :, :3] = pos - half
        out[t, :, 3:] = pos + half
    return out


def body_centres(boxes: Any) -> np.ndarray:
    """Midpoints of (..., 6) boxes, float64 (the centre the tool's RegionOf uses)."""
    b = np.asarray(boxes, np.float64)
    return 0.5 * (b[..., :3] + b[..., 3:])


# -- regions (plan 3.2) -----------------------------------------------------------------------------------------------

def tree_cut(left: Any, right: Any, depth: int) -> np.ndarray:
    """Node ids of the regions: the nodes at `depth`, and the leaves above it. Children have larger ids than their parent
    (idea 100's breadth-first order). ValueError for mismatched arrays, a bad child id, a depth below 1 or an empty cut."""
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    n = lft.size
    if n < 1 or rgt.size != n:
        raise ValueError(f"tree arrays of {lft.size} and {rgt.size} nodes")
    if depth < 1:
        raise ValueError("the region depth must be 1 or more")
    level = np.zeros(n, np.int64)
    for node in range(n):
        for child in (int(lft[node]), int(rgt[node])):
            if child < 0:
                continue
            if child <= node or child >= n:
                raise ValueError(f"node {node} has child {child}: the tree is not breadth-first")
            level[child] = level[node] + 1
    leaf = lft < 0
    cut = np.flatnonzero((level == depth) | (leaf & (level < depth)))
    if cut.size == 0:
        raise ValueError("the tree cut is empty")
    return cut.astype(np.int64)


def region_ids(centres: Any, box_min: Any, box_max: Any) -> np.ndarray:
    """The region of each centre (..., 3): the box nearest it (squared distance, 0 inside a box, computed in float64), the
    lowest index on a tie (numpy's argmin takes the first). Shape (..., ) int64. ValueError for bad shapes."""
    p = np.asarray(centres, np.float64)
    lo = np.asarray(box_min, np.float64)
    hi = np.asarray(box_max, np.float64)
    if p.shape[-1:] != (3,) or lo.ndim != 2 or lo.shape[1] != 3 or lo.shape != hi.shape or lo.shape[0] < 1:
        raise ValueError(f"centres {p.shape}, boxes {lo.shape} and {hi.shape}")
    gap = np.maximum(np.maximum(lo - p[..., None, :], 0.0), p[..., None, :] - hi)
    d2 = np.sum(gap * gap, axis=-1)
    return np.argmin(d2, axis=-1).astype(np.int64)


# -- overlaps and labels (plan 3.1, 3.3) ------------------------------------------------------------------------------

def overlap_pairs(boxes: Any) -> np.ndarray:
    """(P, 2) int64 index pairs i < j of the overlapping boxes of one frame, closed boxes (the tool's test)."""
    b = np.asarray(boxes, np.float64)
    if b.ndim != 2 or b.shape[1] != 6:
        raise ValueError(f"boxes of shape {b.shape}")
    lo, hi = b[:, :3], b[:, 3:]
    hit = np.all((lo[:, None, :] <= hi[None, :, :]) & (lo[None, :, :] <= hi[:, None, :]), axis=2)
    i, j = np.nonzero(np.triu(hit, k=1))
    return np.stack([i, j], axis=1).astype(np.int64).reshape(-1, 2)


def region_features(region: Any, centres: Any, extent: Any) -> np.ndarray:
    """(frames, regions, 5) features of one scene. Frame t uses frames t-1 and t-2 only (frames 0 and 1 reuse the first
    frames): log1p of the body counts of each region, their difference, the mean body speed of the region at t-1 (the
    centre moves between t-2 and t-1), and log1p of the region's box diagonal (`extent`, length regions)."""
    reg = np.asarray(region, np.int64)
    cen = np.asarray(centres, np.float64)
    ext = np.asarray(extent, np.float64).reshape(-1)
    frames, _ = reg.shape
    regions = ext.size
    counts = np.zeros((frames, regions))
    speed_sum = np.zeros((frames, regions))
    for t in range(frames):
        move = np.linalg.norm(cen[t] - cen[max(t - 1, 0)], axis=1)
        counts[t] = np.bincount(reg[t], minlength=regions)
        speed_sum[t] = np.bincount(reg[t], weights=move, minlength=regions)
    mean_speed = speed_sum / np.maximum(counts, 1.0)
    prev1 = np.maximum(np.arange(frames) - 1, 0)
    prev2 = np.maximum(np.arange(frames) - 2, 0)
    c1, c2 = counts[prev1], counts[prev2]
    feats = np.stack([np.log1p(c1), np.log1p(c2), np.log1p(c1) - np.log1p(c2), mean_speed[prev1],
                      np.broadcast_to(np.log1p(ext), (frames, regions))], axis=2)
    return feats


def region_labels(region: Any, pairs_per_frame: Sequence[np.ndarray], regions: int) -> np.ndarray:
    """(frames, regions) uint8: 1 when some overlapping pair of the frame has a body in the region."""
    reg = np.asarray(region, np.int64)
    y = np.zeros((reg.shape[0], int(regions)), np.uint8)
    for t, pairs in enumerate(pairs_per_frame):
        if pairs.size:
            y[t, reg[t, pairs[:, 0]]] = 1
            y[t, reg[t, pairs[:, 1]]] = 1
    return y


# -- network (plan 3.3) -----------------------------------------------------------------------------------------------

def split_init(seed: int, width: int) -> np.ndarray:
    """Seeded initial weights (a normal draw, scale 0.01): the network's only random draw."""
    return np.random.default_rng(int(seed)).normal(0.0, 0.01, size=int(width))


def fit_logistic(X: Any, y: Any, seed: int, epochs: int = 300, lr: float = 0.1, l2: float = 1e-4) -> Dict[str, Any]:
    """Logistic regression by full-batch gradient descent on standardised features, the positive class weighted by
    negatives over positives. Returns the standardisation and the weights. ValueError for empty or non-finite input."""
    x = np.asarray(X, np.float64)
    t = np.asarray(y, np.float64).reshape(-1)
    if x.ndim != 2 or x.shape[0] != t.size or x.shape[0] < 1 or not np.isfinite(x).all():
        raise ValueError(f"features {x.shape} and labels {t.shape}")
    mean = x.mean(axis=0)
    std = x.std(axis=0)
    std = np.where(std > 1e-12, std, 1.0)
    z = (x - mean) / std
    positives = float(t.sum())
    weight_pos = (t.size - positives) / positives if positives > 0 else 1.0
    sample_w = np.where(t > 0.5, weight_pos, 1.0)
    w = split_init(seed, x.shape[1])
    b = 0.0
    for _ in range(int(epochs)):
        p = 1.0 / (1.0 + np.exp(-np.clip(z @ w + b, -30.0, 30.0)))
        err = sample_w * (p - t)
        w = w - lr * (z.T @ err / t.size + l2 * w)
        b = b - lr * float(err.mean())
    return {"mean": mean, "std": std, "w": w, "b": float(b)}


def predict(model: Mapping[str, Any], X: Any) -> np.ndarray:
    """Keep probabilities (float64) of features X (rows) under a model from fit_logistic."""
    z = (np.asarray(X, np.float64) - model["mean"]) / model["std"]
    return 1.0 / (1.0 + np.exp(-np.clip(z @ model["w"] + float(model["b"]), -30.0, 30.0)))


# -- threshold (plan 3.4) ---------------------------------------------------------------------------------------------

def missed_share(probs: np.ndarray, body_region: np.ndarray, pairs_frame: np.ndarray, pair_i: np.ndarray,
                 pair_j: np.ndarray, tau: float, total: int) -> float:
    """1 - reported / total for keep threshold tau: a pair is reported when both bodies are in kept regions. probs (N, R)
    float32, body_region (N, K), pairs given by frame index and body indices; compared in float32, as the tool does."""
    keep = probs >= np.float32(tau)
    ok = keep[pairs_frame, body_region[pairs_frame, pair_i]] & keep[pairs_frame, body_region[pairs_frame, pair_j]]
    return 1.0 - float(ok.sum()) / float(total)


def choose_tau(probs: Any, body_region: Any, pairs_frame: Any, pair_i: Any, pair_j: Any, budget: float) -> float:
    """The largest keep threshold (one of the probabilities) whose missed share is at most `budget`. The missed share does
    not fall as tau rises, so a bisection finds it. ValueError when the calibration scenes hold no overlapping pair (the
    threshold is then not defined) or the probabilities are not finite."""
    p = np.asarray(probs, np.float32)
    total = int(np.asarray(pairs_frame).size)
    if p.ndim != 2 or not np.isfinite(p).all():
        raise ValueError("probabilities must be a finite (frames, regions) array")
    if total == 0:
        raise ValueError("no overlapping pair in the calibration scenes: the threshold is not defined")
    pf = np.asarray(pairs_frame, np.int64)
    pi = np.asarray(pair_i, np.int64)
    pj = np.asarray(pair_j, np.int64)
    br = np.asarray(body_region, np.int64)
    candidates = np.unique(p)
    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if missed_share(p, br, pf, pi, pj, float(candidates[mid]), total) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


# -- binary files (plan 3.5) ------------------------------------------------------------------------------------------

def write_regions(path: Path, box_min: Any, box_max: Any) -> Path:
    """int32 R, then R boxes (float32, min xyz then max xyz), the tool's regions file."""
    lo = np.asarray(box_min, np.float32).reshape(-1, 3)
    hi = np.asarray(box_max, np.float32).reshape(-1, 3)
    if lo.shape != hi.shape or lo.shape[0] < 1:
        raise ValueError(f"region boxes {lo.shape} and {hi.shape}")
    boxes = np.concatenate([lo, hi], axis=1).astype("<f4")
    with open(path, "wb") as f:
        np.array([boxes.shape[0]], "<i4").tofile(f)
        boxes.tofile(f)
    return Path(path)


def write_bodies(path: Path, boxes: Any) -> Path:
    """int32 S, T, K, then the (S, T, K, 6) float32 boxes, the tool's bodies file."""
    b = np.asarray(boxes, np.float32)
    if b.ndim != 4 or b.shape[3] != 6:
        raise ValueError(f"bodies of shape {b.shape}")
    with open(path, "wb") as f:
        np.array(b.shape[:3], "<i4").tofile(f)
        b.astype("<f4").tofile(f)
    return Path(path)


def write_probs(path: Path, probs: Any) -> Path:
    """int32 S, T, R, then the (S, T, R) float32 keep probabilities, the tool's probability file."""
    p = np.asarray(probs, np.float32)
    if p.ndim != 3 or not np.isfinite(p).all():
        raise ValueError(f"probabilities of shape {p.shape}")
    with open(path, "wb") as f:
        np.array(p.shape, "<i4").tofile(f)
        p.astype("<f4").tofile(f)
    return Path(path)


def read_dump(path: Path) -> np.ndarray:
    """(S, T, K) int32 region ids written by the tool's --dump-regions (int32 S, T, K, then the ids)."""
    with open(path, "rb") as f:
        head = np.fromfile(f, "<i4", 3)
        if head.size != 3:
            raise ValueError(f"{path}: no header")
        data = np.fromfile(f, "<i4")
    if data.size != int(head[0]) * int(head[1]) * int(head[2]):
        raise ValueError(f"{path}: {data.size} ids, header says {head.tolist()}")
    return data.reshape(int(head[0]), int(head[1]), int(head[2]))


# -- the tool's CSV (plan 3.6) ----------------------------------------------------------------------------------------

def read_rows(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """(header, rows) of PREFIX_broadphase.csv: `# key=value` lines, the column line, then one row per (scene, frame, arm).
    ValueError for a missing or different column line."""
    header: Dict[str, str] = {}
    rows: List[Dict[str, Any]] = []
    columns: List[str] = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition("=")
            header[key.strip()] = value.strip()
            continue
        if not columns:
            columns = line.split(",")
            if tuple(columns) != COLUMNS:
                raise ValueError(f"{path}: columns {columns}, expected {list(COLUMNS)}")
            continue
        parts = line.split(",")
        if len(parts) != len(COLUMNS):
            raise ValueError(f"{path}: a row has {len(parts)} fields")
        row: Dict[str, Any] = dict(zip(COLUMNS, parts))
        for key in ("scene", "frame", "candidates", "reported_pairs", "true_pairs", "kept_bodies"):
            row[key] = int(row[key])
        for key in ("cpu_ns_median", "cpu_ns_min"):
            row[key] = float(row[key])
        rows.append(row)
    if not columns:
        raise ValueError(f"{path}: no column line")
    return header, rows


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, scenes: int, frames: int,
                    bodies: int, regions: int) -> List[str]:
    """Every header problem: a missing key, or a value that is not the one asked for. Empty when the header is as asked.
    The host CPU is checked separately (cpu_required in the config)."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    want = {"order_seed": order_seed, "warmup": warmup, "repeats": repeats, "scenes": scenes, "frames": frames,
            "bodies": bodies, "regions": regions}
    return [f"{k} is {header[k]!r}, expected {v}" for k, v in want.items() if header[k] != str(v)]


def check_rows(rows: Sequence[Mapping[str, Any]], scenes: int, frames: int, arms: Sequence[str]) -> None:
    """ValueError unless the rows hold exactly one row for every (scene, frame, arm) asked for, and nothing else."""
    want = {(s, t, a) for s in range(scenes) for t in range(frames) for a in arms}
    seen = [(int(r["scene"]), int(r["frame"]), str(r["arm"])) for r in rows]
    if len(seen) != len(set(seen)):
        raise ValueError("a (scene, frame, arm) row is repeated")
    if set(seen) != want:
        raise ValueError(f"rows hold {len(set(seen))} (scene, frame, arm) keys, expected {len(want)}")


def column_sums(rows: Sequence[Mapping[str, Any]], arm: str, column: str, scenes: int) -> np.ndarray:
    """(scenes,) float64: the sum of `column` over the frames of each scene, for one arm."""
    out = np.zeros(int(scenes), np.float64)
    for r in rows:
        if r["arm"] == arm:
            out[int(r["scene"])] += float(r[column])
    if not np.isfinite(out).all():
        raise ValueError(f"{column} of arm {arm} is not finite")
    return out
