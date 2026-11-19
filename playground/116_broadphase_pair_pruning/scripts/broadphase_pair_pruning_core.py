"""
Idea 116 (a collision broad phase with learned pair pruning per region): the gate sentence, its note and its GateSpec, the
deterministic scene motion, the regions (a k-d partition of the motion space, a descent to the cell), the overlap pairs, the region features and
labels, a logistic network in numpy, the distance-rule and constant ablations, the keep threshold, the network guard, the
binary writers and readers of the tool's inputs, and the tool's CSV reader. Numbers in, numbers out; numpy only, no import
of another idea (the engine's gate_spec only, as idea 97's pick_core does). Plan: .ignore/implementation/plan_broadphase_pair_pruning.md, sections 2 and 3.

    GATE, DECLARED, GATE_SPEC              the gate sentence (plan section 2, verbatim), its note and its GateSpec
    SPLIT_SEEDS, split_motion              the scenes: deterministic body boxes (plan 3.1)
    kd_partition, region_ids               the regions: a k-d partition of the motion space, and the region of each body
                                           centre by descent (plan 3.2)
    overlap_pairs                          the overlapping body pairs of one frame (plan 3.1)
    region_features, region_labels         the network's inputs and labels for one scene (plan 3.3)
    split_init, fit_logistic, predict      the region network in numpy (plan 3.3)
    distance_probs, region_boxes           the distance-rule ablation's keep scores (plan 3.3)
    choose_tau, missed_share               the keep threshold (plan 3.4)
    network_reasons                        the network guard: a degenerate network ends the run BLOCKED (plan 3.7)
    write_regions, read_regions, write_bodies, write_probs, read_dump    the tool's binary files (plan 3.5)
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

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the owner
# in round 51, item 1 (2026-11-13). REDESIGNED 2026-11-13 (owner round 51, item 5): it names the confirm scenes; tagged
# [ambigious] [need revision] for the owner to read.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on held-out body motion (the confirm "
        "scenes: 16 fresh scenes of 100 frames, 512 bodies each, split seed 20261119 of the confirm split, at the one hole-budget "
        "step chosen on the test scenes, split seed 20261118), taking each mesh's worst of 3 seeds: the median "
        "over the tier's meshes of the pooled CPU time per frame of the learned broad phase (per body the region of its centre "
        "in the mesh's tree cut, the keep table of the region network at its threshold, then sort-and-sweep over the bodies in "
        "kept regions) / the pooled CPU time per frame of sort-and-sweep over all bodies, the same boxes < 1, and the upper end "
        "of its 95 % bootstrap CI over whole test scenes (10000 resamples, seed 20261109), resampled jointly across the tier's "
        "meshes, < 1. Per tier, a pooled A/A control (sort-and-sweep over all bodies timed twice) must have a CI half-width of "
        "at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the timing host's "
        "CPU is not the one named in configs/broadphase_pair_pruning.json, the verdict is INCOMPLETE, recorded BLOCKED. Missed "
        "overlapping pairs (correctness) are reported only.")
DECLARED = ("DECLARED 2026-11-13 by the owner (round 51, item 1); gate REDESIGNED 2026-11-13 (round 51, item 5) [ambigious] "
            "[need revision] (plan_broadphase_pair_pruning.md section 2)")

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
          "missed overlapping pairs and their share, the kept bodies, the constant and distance-rule ablations and the network's "
          "inference time are reported, never gated")

# The scenes: one seed per split (plan 3.1). A scene is drawn from default_rng([split seed, scene index]).
SPLIT_SEEDS = {"train": 20261116, "calib": 20261117, "test": 20261118, "confirm": 20261119}  # confirm: fresh, for the final step only
ATTRACTORS = 3

# The tool's CSV (plan 3.6), frozen.
COLUMNS = ("scene", "frame", "arm", "candidates", "reported_pairs", "true_pairs", "kept_bodies", "cpu_ns_median",
           "cpu_ns_min")
HEADER_KEYS = ("tool", "host_cpu", "order_seed", "warmup", "repeats", "scenes", "frames", "bodies", "regions")
FEATURES = ("log_count_1", "log_count_2", "count_change", "mean_speed_1", "log_extent", "label_lag_1", "label_lag_2")


# -- scenes (plan 3.1) ------------------------------------------------------------------------------------------------

def split_motion(split: str, scene: int, box_min: Any, box_max: Any, bodies: int, frames: int, half: float,
                 speed: float, spring: float = 0.01, damping: float = 0.9, rest_pairs: int = 0,
                 rest_speed: float = 0.02) -> np.ndarray:
    """(frames, bodies, 6) float32 boxes [min xyz, max xyz] of one scene. Each body is a damped spring to one of ATTRACTORS
    attractors (drawn per scene; they drift slowly), with noise of size `speed` * 0.3 per frame, reflected at the walls of
    the box [box_min, box_max] (the mesh's root box). The pull is proportional to the distance (not a constant speed), so the
    motion has a steady state (test_steady_motion_does_not_collapse checks the spread at the last frame).
    Seeded per (split, scene): the same scene in every run. ValueError when the box is too small for the body half size or a
    size is not positive."""
    if split not in SPLIT_SEEDS:
        raise ValueError(f"unknown split {split!r}")
    lo = np.asarray(box_min, np.float64).reshape(3)
    hi = np.asarray(box_max, np.float64).reshape(3)
    span = hi - lo
    if bodies < 1 or frames < 1 or not (half > 0.0 and speed > 0.0 and spring > 0.0 and 0.0 <= damping < 1.0):
        raise ValueError("bodies and frames must be 1 or more; the half size, speed and spring positive; damping in [0, 1)")
    if (span <= 2.0 * half).any():
        raise ValueError("the box is too small for the body half size")
    rng = np.random.default_rng([SPLIT_SEEDS[split], int(scene)])
    start = lo + span * rng.uniform(0.1, 0.9, size=(ATTRACTORS, 3))
    drift = rng.normal(0.0, speed * 0.05, size=(ATTRACTORS, 3))
    owner = rng.integers(0, ATTRACTORS, size=bodies)
    pos = lo + span * rng.uniform(0.0, 1.0, size=(bodies, 3))
    vel = rng.normal(0.0, speed, size=(bodies, 3))
    inner_lo, inner_hi = lo + half, hi - half
    # Resting pairs (plan 3.1): `rest_pairs` pairs (body k and body rest_pairs + k) share a slowly drifting centre
    # with members offset by half a size, so they stay in contact for many frames. The rest move as above.
    npairs = int(rest_pairs)
    if npairs < 0 or 2 * npairs > bodies:
        raise ValueError("rest_pairs must be between 0 and bodies / 2")
    if npairs:
        offset_dir = rng.normal(size=(npairs, 3))
        offset = 0.5 * half * offset_dir / np.maximum(np.linalg.norm(offset_dir, axis=1, keepdims=True), 1e-12)
        centre = lo + span * rng.uniform(0.2, 0.8, size=(npairs, 3))
        centre_vel = rng.normal(0.0, speed * rest_speed, size=(npairs, 3))
    out = np.empty((frames, bodies, 6), np.float32)
    for t in range(frames):
        attractor = np.clip(start + drift * t, lo, hi)
        pull = spring * (attractor[owner] - pos)
        noise = rng.normal(0.0, speed * 0.3, size=(bodies, 3))
        vel = damping * vel + pull + noise
        pos = pos + vel
        below, above = pos < inner_lo, pos > inner_hi
        pos = np.where(below, 2.0 * inner_lo - pos, pos)
        pos = np.where(above, 2.0 * inner_hi - pos, pos)
        vel = np.where(below | above, -vel, vel)
        if npairs:
            centre_vel = 0.99 * centre_vel + rng.normal(0.0, speed * rest_speed, size=(npairs, 3))
            centre = centre + centre_vel
            c_below, c_above = centre < inner_lo, centre > inner_hi
            centre = np.where(c_below, 2.0 * inner_lo - centre, centre)
            centre = np.where(c_above, 2.0 * inner_hi - centre, centre)
            centre_vel = np.where(c_below | c_above, -centre_vel, centre_vel)
            pos[:npairs] = centre + offset
            pos[npairs:2 * npairs] = centre - offset
            vel[:2 * npairs] = 0.0
        out[t, :, :3] = pos - half
        out[t, :, 3:] = pos + half
    return out


def body_centres(boxes: Any) -> np.ndarray:
    """Midpoints of (..., 6) boxes, float64 (the centre the tool's RegionOf uses: (min + max) * 0.5 of the float32 values)."""
    b = np.asarray(boxes, np.float64)
    return 0.5 * (b[..., :3] + b[..., 3:])


# -- regions (plan 3.2) -----------------------------------------------------------------------------------------------

def kd_partition(points: Any, box_min: Any, box_max: Any, depth: int) -> Dict[str, np.ndarray]:
    """A k-d partition of the motion space: the root box [box_min, box_max] split `depth` times, each cell split at the
    median of the training points inside it along its longest side (float32 split values, so the cells touch exactly).
    The 2**depth leaves tile the root box. Returns the tree arrays of write_regions: left, right (-1 for a leaf), region (the
    leaf index, -1 above the leaves), axis (the split axis, -1 for a leaf), split (the split value, float32 as float64; 0 for a
    leaf), box_min, box_max (the cells, BFS order, children after their parent).
    ValueError for a depth below 1, an empty root box or a point outside the root box by more than rounding."""
    if depth < 1:
        raise ValueError("the partition depth must be 1 or more")
    lo0 = np.asarray(box_min, np.float32).astype(np.float64).reshape(3)
    hi0 = np.asarray(box_max, np.float32).astype(np.float64).reshape(3)
    pts = np.asarray(points, np.float64).reshape(-1, 3)
    if not (hi0 > lo0).all():
        raise ValueError("the root box is empty")
    slack = 1e-5 * float(np.max(hi0 - lo0))
    if pts.size and (((pts < lo0 - slack) | (pts > hi0 + slack)).any()):
        raise ValueError("a point lies outside the root box")
    left: List[int] = [-1]
    right: List[int] = [-1]
    axis: List[int] = [-1]
    split: List[float] = [0.0]
    boxes_lo: List[np.ndarray] = [lo0]
    boxes_hi: List[np.ndarray] = [hi0]
    members: List[np.ndarray] = [np.arange(pts.shape[0])]
    frontier = [0]
    for _ in range(int(depth)):
        nxt: List[int] = []
        for node in frontier:
            lo, hi, idx = boxes_lo[node], boxes_hi[node], members[node]
            ax = int(np.argmax(hi - lo))
            values = pts[idx, ax]
            cut = float(np.float32(np.median(values))) if values.size else float(np.float32(0.5 * (lo[ax] + hi[ax])))
            if not (lo[ax] < cut < hi[ax]):
                cut = float(np.float32(0.5 * (lo[ax] + hi[ax])))
            l_hi = hi.copy()
            l_hi[ax] = cut
            r_lo = lo.copy()
            r_lo[ax] = cut
            low = values <= cut
            child_l, child_r = len(boxes_lo), len(boxes_lo) + 1
            boxes_lo += [lo, r_lo]
            boxes_hi += [l_hi, hi]
            members += [idx[low], idx[~low]]
            left += [-1, -1]
            right += [-1, -1]
            axis += [-1, -1]
            split += [0.0, 0.0]
            left[node], right[node], axis[node], split[node] = child_l, child_r, ax, cut
            nxt += [child_l, child_r]
        frontier = nxt
    region = np.full(len(left), -1, np.int64)
    region[np.asarray(frontier, np.int64)] = np.arange(len(frontier))
    return {"left": np.asarray(left, np.int64), "right": np.asarray(right, np.int64), "region": region,
            "axis": np.asarray(axis, np.int64), "split": np.asarray(split, np.float64),
            "box_min": np.asarray(boxes_lo, np.float64).reshape(-1, 3), "box_max": np.asarray(boxes_hi, np.float64).reshape(-1, 3)}


def region_ids(centres: Any, left: Any, right: Any, region: Any, axis: Any, split: Any) -> np.ndarray:
    """The region of each centre (..., 3) by plane tests, as the tool's RegionOf: from node 0, at each node above the cut
    compare the centre's coordinate on the node's axis with the node's split (<= goes left, the lower child), until a leaf
    (region >= 0). `left`, `right`, `region`, `axis`, `split` are (N,) arrays. Depth compares per body. Shape (...) int64.
    ValueError for bad shapes, a missing child or an axis outside 0..2."""
    p = np.asarray(centres, np.float64)
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    reg = np.asarray(region, np.int64).reshape(-1)
    ax = np.asarray(axis, np.int64).reshape(-1)
    sp = np.asarray(split, np.float64).reshape(-1)
    n = lft.size
    if p.shape[-1:] != (3,) or n < 1 or not (rgt.size == reg.size == ax.size == sp.size == n):
        raise ValueError(f"centres {p.shape}, tree arrays of {lft.size}, {rgt.size}, {reg.size}, {ax.size}, {sp.size} nodes")
    flat = p.reshape(-1, 3)
    cur = np.zeros(flat.shape[0], np.int64)
    for _ in range(n):
        active = reg[cur] < 0
        if not active.any():
            break
        a = cur[active]
        if (ax[a] < 0).any() or (ax[a] > 2).any():
            raise ValueError("a node above the leaves has no split axis")
        if (lft[a] < 0).any() or (rgt[a] < 0).any():
            raise ValueError("a node above the leaves has no children")
        value = flat[active][np.arange(a.size), ax[a]]
        cur[active] = np.where(value <= sp[a], lft[a], rgt[a])
    if (reg[cur] < 0).any():
        raise ValueError("the descent did not reach a region")
    return reg[cur].reshape(p.shape[:-1]).astype(np.int64)


def region_boxes(region: Any, box_min: Any, box_max: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(R, 3) min and max corners of the regions, in region-index order (the boxes of the nodes in the cut)."""
    reg = np.asarray(region, np.int64).reshape(-1)
    lo = np.asarray(box_min, np.float64).reshape(-1, 3)
    hi = np.asarray(box_max, np.float64).reshape(-1, 3)
    idx = np.flatnonzero(reg >= 0)
    count = int(reg.max()) + 1 if idx.size else 0
    out_lo = np.zeros((count, 3))
    out_hi = np.zeros((count, 3))
    out_lo[reg[idx]] = lo[idx]
    out_hi[reg[idx]] = hi[idx]
    return out_lo, out_hi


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


def region_features(region: Any, centres: Any, extent: Any, labels: Any) -> np.ndarray:
    """(frames, regions, 7) features of one scene. Frame t uses frames t-1 and t-2 only: log1p of the body counts of each
    region at t-1 and t-2, their difference, the mean body speed of the region at t-1 (the centre moves between t-2 and t-1),
    log1p of the region's cell diagonal (`extent`, length regions), and the region's overlap label at t-1 and t-2 (`labels`,
    the (frames, regions) labels of the scene; they come from the positions at t-1 and t-2, so they are causal). A frame that
    does not exist contributes zeros, never its own counts or label (no leak of frame t)."""
    reg = np.asarray(region, np.int64)
    cen = np.asarray(centres, np.float64)
    ext = np.asarray(extent, np.float64).reshape(-1)
    lab = np.asarray(labels, np.float64)
    frames, _ = reg.shape
    regions = ext.size
    if lab.shape != (frames, regions):
        raise ValueError(f"labels {lab.shape}, expected {(frames, regions)}")
    counts = np.zeros((frames, regions))
    speed_sum = np.zeros((frames, regions))
    for t in range(frames):
        move = np.linalg.norm(cen[t] - cen[max(t - 1, 0)], axis=1)
        counts[t] = np.bincount(reg[t], minlength=regions)
        speed_sum[t] = np.bincount(reg[t], weights=move, minlength=regions)
    mean_speed = speed_sum / np.maximum(counts, 1.0)
    idx = np.arange(frames)
    has1 = (idx >= 1)[:, None]
    has2 = (idx >= 2)[:, None]
    c1 = np.where(has1, counts[np.maximum(idx - 1, 0)], 0.0)
    c2 = np.where(has2, counts[np.maximum(idx - 2, 0)], 0.0)
    s1 = np.where(has1, mean_speed[np.maximum(idx - 1, 0)], 0.0)
    l1 = np.where(has1, lab[np.maximum(idx - 1, 0)], 0.0)
    l2 = np.where(has2, lab[np.maximum(idx - 2, 0)], 0.0)
    feats = np.stack([np.log1p(c1), np.log1p(c2), np.log1p(c1) - np.log1p(c2), s1,
                      np.broadcast_to(np.log1p(ext), (frames, regions)), l1, l2], axis=2)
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


def distance_probs(scene: Any, box_min: Any, box_max: Any) -> np.ndarray:
    """(frames, regions) float64 keep scores of the distance-rule ablation (no network): 1 / (1 + d), where d is the distance
    from the region's box to the nearest OVERLAPPING PAIR of the previous frame (the pair's midpoint of the two body centres).
    A region far from every overlap at t-1 scores low. Frame 0 uses frame 0 itself; a frame with no overlapping pair scores
    every region 0. Causal: frame t uses frame t-1 only."""
    cen = body_centres(scene)
    boxes = np.asarray(scene, np.float64)
    lo = np.asarray(box_min, np.float64).reshape(-1, 3)
    hi = np.asarray(box_max, np.float64).reshape(-1, 3)
    frames = cen.shape[0]
    out = np.zeros((frames, lo.shape[0]))
    for t in range(frames):
        src = max(t - 1, 0)
        pairs = overlap_pairs(boxes[src])
        if pairs.size == 0:
            continue
        mid = 0.5 * (cen[src][pairs[:, 0]] + cen[src][pairs[:, 1]])  # (P, 3)
        gap = np.maximum(np.maximum(lo[None, :, :] - mid[:, None, :], 0.0), mid[:, None, :] - hi[None, :, :])
        d2 = gap[..., 0] * gap[..., 0] + gap[..., 1] * gap[..., 1] + gap[..., 2] * gap[..., 2]
        out[t] = 1.0 / (1.0 + np.sqrt(d2.min(axis=0)))
    return out


def oracle_kept_share(region: Any, pairs_per_frame: Sequence[np.ndarray], regions: int) -> float:
    """The share of bodies a perfect region oracle keeps: a body is kept when its region holds an overlapping pair at its
    frame (the labels of region_labels, read back per body), averaged over all frames. The sanity bound of the motion stage
    (plan 3.1): the scene must not make the oracle keep nearly everything, or no network can prune."""
    reg = np.asarray(region, np.int64)
    y = region_labels(reg, pairs_per_frame, regions).astype(bool)
    kept = np.take_along_axis(y, reg, axis=1)
    return float(kept.mean())


def network_reasons(*, const_regions: int, regions: int, kept_share: float, candidate_ratio: float, keep_max: float,
                    keep_min: float) -> List[str]:
    """The network guard (owner round 51, item 3): the reasons a learned output is degenerate, empty when none. Degenerate
    when its output is the same on every view (every region constant over the test views), when it keeps (kept share at
    least keep_max) or drops (at most keep_min) nearly everything, or when it changes nothing beyond the baseline (the
    learned candidate pairs are at least the baseline's). The flow ends the run BLOCKED on any reason."""
    reasons: List[str] = []
    if regions > 0 and const_regions >= regions:
        reasons.append("the output is the same on every test view (every region is constant)")
    if kept_share >= keep_max:
        reasons.append(f"it keeps almost everything (kept share {kept_share:.4f}, at least {keep_max})")
    if kept_share <= keep_min:
        reasons.append(f"it drops almost everything (kept share {kept_share:.4f}, at most {keep_min})")
    if candidate_ratio >= 1.0:
        reasons.append(f"it changes nothing beyond the baseline (candidate pairs ratio {candidate_ratio:.4f})")
    return reasons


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

def write_regions(path: Path, left: Any, right: Any, region: Any, axis: Any, split: Any, box_min: Any,
                  box_max: Any) -> Path:
    """int32 R, int32 N, then N int32 left, N int32 right, N int32 region, N int32 axis, N float32 split, then N boxes (float32,
    min xyz then max xyz): the tool's regions file (plan 3.5). ValueError for mismatched arrays or a region set that is not
    0..R-1 once each."""
    lft = np.asarray(left, np.int64).reshape(-1)
    rgt = np.asarray(right, np.int64).reshape(-1)
    reg = np.asarray(region, np.int64).reshape(-1)
    ax = np.asarray(axis, np.int64).reshape(-1)
    sp = np.asarray(split, np.float32).reshape(-1)
    lo = np.asarray(box_min, np.float32).reshape(-1, 3)
    hi = np.asarray(box_max, np.float32).reshape(-1, 3)
    n = lft.size
    if n < 1 or not (rgt.size == reg.size == ax.size == sp.size == lo.shape[0] == hi.shape[0] == n):
        raise ValueError(f"tree arrays of {lft.size} nodes")
    ids = reg[reg >= 0]
    count = int(ids.max()) + 1 if ids.size else 0
    if count < 1 or sorted(ids.tolist()) != list(range(count)):
        raise ValueError("the region ids must be 0..R-1, each once")
    boxes = np.concatenate([lo, hi], axis=1).astype("<f4")
    with open(path, "wb") as f:
        np.array([count, n], "<i4").tofile(f)
        lft.astype("<i4").tofile(f)
        rgt.astype("<i4").tofile(f)
        reg.astype("<i4").tofile(f)
        ax.astype("<i4").tofile(f)
        sp.astype("<f4").tofile(f)
        boxes.tofile(f)
    return Path(path)


def read_regions(path: Path) -> Dict[str, Any]:
    """The regions file read back (write_regions): {count, left, right, region, axis, split, box_min, box_max}; the split
    values and the boxes as float64 of their float32 values (the tool reads float32 too)."""
    with open(path, "rb") as f:
        head = np.fromfile(f, "<i4", 2)
        if head.size != 2 or head[0] < 1 or head[1] < 1:
            raise ValueError(f"{path}: bad region or node count")
        n = int(head[1])
        ints = np.fromfile(f, "<i4", 4 * n)
        split = np.fromfile(f, "<f4", n)
        boxes = np.fromfile(f, "<f4", 6 * n)
    if ints.size != 4 * n or split.size != n or boxes.size != 6 * n:
        raise ValueError(f"{path}: short tree data")
    left, right, region, axis = (ints[k * n:(k + 1) * n] for k in range(4))
    b = boxes.reshape(n, 6).astype(np.float64)
    return {"count": int(head[0]), "left": left.astype(np.int64), "right": right.astype(np.int64),
            "region": region.astype(np.int64), "axis": axis.astype(np.int64), "split": split.astype(np.float64),
            "box_min": b[:, :3], "box_max": b[:, 3:]}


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
    """int32 S, T, R, then the (S, T, R) float32 keep scores, the tool's probability file."""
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


# -- audit 4 fixes (2026-11-14) -------------------------------------------------------------------------------------------

def no_history_kept(scores: Any) -> np.ndarray:
    """Keep scores (..., frames, regions) capped at 1.0, with every frame without history (t = 0) set to 1.0: the features
    read frames t-1 and t-2, so frame 0 has nothing to decide from and keeps every region (audit 4 S1-3)."""
    a = np.minimum(np.asarray(scores, np.float32), np.float32(1.0)).copy()
    if a.ndim < 2:
        raise ValueError(f"keep scores must be at least (frames, regions), got {a.shape}")
    a[..., 0, :] = 1.0
    return a


def lag_scores(labels: Any) -> np.ndarray:
    """The lagged-contact rule (audit 4 S1-1, an ablation with no learned choice): per frame t and region, (label at t-1 +
    0.5 x label at t-2) / 1.5, in [0, 1]; frames without that history count it as 0. `labels` (frames, regions) of 0/1."""
    lab = (np.asarray(labels) > 0).astype(np.float32)
    if lab.ndim != 2:
        raise ValueError(f"labels must be (frames, regions), got {lab.shape}")
    out = np.zeros_like(lab)
    out[1:] += lab[:-1]
    out[2:] += 0.5 * lab[:-2]
    return out / np.float32(1.5)


def unearned_ablations(ablation_medians: Mapping[str, float], gate_median: float) -> List[str]:
    """The ablations whose pooled median (learned / sweep) is at most the learned arm's: at least as fast, so a passing tier
    is recorded unearned with the verdict kept (owner round 51 item 8). Non-finite medians are never counted."""
    g = float(gate_median)
    return [k for k, v in ablation_medians.items() if np.isfinite(float(v)) and np.isfinite(g) and float(v) <= g]
