"""Idea 158 (onion low-latency inference on the GPU): the gate, the arms and the pure rules, in Python.

The tool (cpp/src/nosp_x158_onion_low_latency.cpp) runs the same rules on the GPU; these functions are the reference the
tests and the flow use. Nothing here runs a network or times a frame. Plan: .ignore/implementation/plan_onion_low_latency_gpu.md.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
if str(_PLAYGROUND / "_shared") not in sys.path:
    sys.path.insert(0, str(_PLAYGROUND / "_shared"))

from gate_spec import Criterion, GateSpec  # noqa: E402

KINDS = {0: "hit", 1: "anchor_empty", 2: "miss", 9: "none"}
ARMS: Tuple[str, ...] = ("whole", "fixed", "every", "live", "onion_pf0", "onion_pf1")
TIERS: Tuple[str, ...] = ("T100k", "T250k", "T500k")
KINDS_FULL_MESHES = 9          # idea 96's 9 merged meshes: 3 per tier, 3 seeds each

GATE = (
    "DECLARED 2026-11-18 (owner, standard gate of the brief). For every size tier (T100k, T250k, T500k) of idea 95, on idea "
    "96's 9 merged meshes, on one held-out camera path per mesh (winner 125's recorded path, 0.03 rad per frame, 240 frames), "
    "taking each mesh's worst of 3 seeds: the whole frame time of the onion arm (onion_pf0; decision, draw and every other cost "
    "inside the timed window) is below EACH of four baselines: the plain whole-mesh draw, the fixed mask (winner 125's constant "
    "mask; the strongest baseline, a faster reported arm that hides holes, which the owner does not gate on), the "
    "network-every-frame arm and the live-cache arm. Each comparison: the median over the tier's meshes of the per-mesh ratio "
    "< 1, and the upper end of its 95 % path-bootstrap CI (10000 resamples, seed 20261109) < 1. The A/A control must hold. "
    "Holes and answer differences are reported only. A FAIL against the fixed mask is the expected result unless the served "
    "masks shrink."
)

QUANTIFIER_PHRASE = "For every size tier"

GATE_BASELINES: Tuple[str, ...] = ("whole", "fixed", "every", "live")
GATE_ONION_ARM = "onion_pf0"

GATE_SPEC = GateSpec(
    quantifier="every",
    unit="size tier",
    criteria=tuple(
        c for b in GATE_BASELINES
        for c in (Criterion(f"median_ratio_{b}", "<", 1.0), Criterion(f"ci_upper_{b}", "<", 1.0))
    ),
    quantifier_phrase=QUANTIFIER_PHRASE,
    min_units=3,
    baseline="the whole mesh, the fixed pooled mask (the strongest baseline), the network on every frame, the live cache",
    baseline_nested=False,
    model_scored=True,
    min_views_full=240,
    min_seeds_full=3,
    notes="Declared 2026-11-18 by the owner's standard gate (the brief of the build wave). Holes and answer differences are reported only.",
)

# ---- the camera features and the ball rule (idea 100's features, idea 99's ball) ---------------------------------------------


def camera_features(camera: Sequence[float], rig: Sequence[float], unit_radius: float) -> np.ndarray:
    """(5,) float32: the unit direction of camera - rig (3), log(|camera - rig| / unit radius), 1.0 (the GPU's rule)."""
    if not float(unit_radius) > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius!r}")
    d = np.asarray(camera, np.float64) - np.asarray(rig, np.float64)
    r = float(np.sqrt(np.sum(d * d)))
    rr = r if r > 0.0 else 1e-12
    return np.asarray([d[0] / rr, d[1] / rr, d[2] / rr, math.log(rr / float(unit_radius)), 1.0], np.float32)


def ball_radius(distance_to_rig: float, covering_radius_rad: float, margin: float, scale: float) -> float:
    """Idea 99's live ball radius (as 125): scale x 2 x distance x sin(covering / 2) x (1 + margin)."""
    return float(scale) * 2.0 * float(distance_to_rig) * math.sin(0.5 * float(covering_radius_rad)) * (1.0 + float(margin))


def hit_in_ball(eye: Sequence[float], centre: Sequence[float], radius: float) -> bool:
    """A live hit: the camera is inside the stored ball (closed)."""
    e = np.asarray(eye, np.float64)
    c = np.asarray(centre, np.float64)
    return float(np.sum((e - c) ** 2)) <= float(radius) ** 2


def live_step(balls: List[dict], hint: int, clock: int, eye: Sequence[float], rig: Sequence[float], k: float):
    """One frame of the GPU ball rule (the tool's kLookupLive, in the same order). balls: dicts with used, centre, radius,
    last. Returns (kind, slot, hint, clock). kind 0 = hit, 2 = miss (the slot is filled with the pose's ball)."""
    clock += 1
    d = np.asarray(eye, np.float64) - np.asarray(rig, np.float64)
    dist = float(np.sqrt(np.sum(d * d)))
    rad = k * dist
    found = -1
    if 0 <= hint < len(balls) and balls[hint]["used"] and hit_in_ball(eye, balls[hint]["centre"], balls[hint]["radius"]):
        found = hint
    else:
        for s, b in enumerate(balls):
            if b["used"] and hit_in_ball(eye, b["centre"], b["radius"]):
                found = s
                break
    if found >= 0:
        balls[found]["last"] = clock
        return 0, found, found, clock
    victim = next((s for s, b in enumerate(balls) if not b["used"]), -1)
    if victim < 0:
        best = None
        for s, b in enumerate(balls):
            if best is None or b["last"] < best:
                best = b["last"]
                victim = s
    balls[victim] = {"used": True, "centre": [float(x) for x in eye], "radius": rad, "last": clock}
    return 2, victim, victim, clock


# ---- the onion entry and miss rules (plan section 1.1) ----------------------------------------------------------------------


def onion_kind(anchor: int, flagged: bool, envelope_serves: bool) -> int:
    """0 hit (filled anchor and the pose is inside its envelope), 1 anchor entry empty, 2 miss (outside the envelope or no
    anchor). The tool's rule: an empty entry is checked first."""
    if anchor >= 0 and not flagged:
        return 1
    if anchor >= 0 and envelope_serves:
        return 0
    return 2


def prefetch_point(previous: Sequence[float], current: Sequence[float], ahead: int) -> np.ndarray:
    """The pose the camera will reach `ahead` frames on at its last step (causal: uses only the two poses)."""
    p = np.asarray(current, np.float64)
    return p + float(ahead) * (p - np.asarray(previous, np.float64))


def rows_after_pose_fill(last: int, fill: int, anchor_row: int, kind: int, fill_rows: Tuple[int, int]) -> Tuple[int, int]:
    """(last served row, fill parity) after one frame, as the tool's commit: a hit serves its anchor row; a pose miss makes
    its fill row the next served row and flips the parity; an anchor fill leaves the served row alone."""
    if kind == 0:
        return anchor_row, fill
    if kind == 2:
        return fill_rows[fill], 1 - fill
    return last, fill


# ---- statistics -------------------------------------------------------------------------------------------------------------


def percentiles(values: Sequence[float]) -> Dict[str, float]:
    """p50, p95, p99 by the nearest rank (as the tool's summary)."""
    v = sorted(float(x) for x in values)
    if not v:
        return {"p50": float("nan"), "p95": float("nan"), "p99": float("nan")}

    def nearest(q: float) -> float:
        pos = math.ceil(q * len(v)) - 1
        return v[min(max(pos, 0), len(v) - 1)]

    return {"p50": nearest(0.50), "p95": nearest(0.95), "p99": nearest(0.99)}


def median(values: Sequence[float]) -> float:
    v = sorted(float(x) for x in values)
    if not v:
        return float("nan")
    m = len(v) // 2
    return v[m] if len(v) % 2 else 0.5 * (v[m - 1] + v[m])


def split_bootstrap_indices(n_paths: int, resamples: int, seed: int) -> np.ndarray:
    """Path ids resampled with replacement, shape (resamples, n_paths). Rule 9 keeps random draws in functions named split*:
    these pick which measured paths a resample holds, never a cost (as idea 131's split_bootstrap_indices)."""
    if int(n_paths) < 1 or int(resamples) < 1:
        raise ValueError(f"cannot bootstrap {n_paths} paths {resamples} times")
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_paths), size=(int(resamples), int(n_paths)))


def path_bootstrap_ci(per_frame_a: np.ndarray, per_frame_b: np.ndarray, resamples: int = 10000, seed: int = 20261109,
                      upper_q: float = 0.975) -> Tuple[float, float]:
    """95 % bootstrap CI over whole paths of the ratio of pooled means (a paths x frames pair of arrays). The draws come from
    split_bootstrap_indices; the statistic is the ratio of the resampled pooled means."""
    a = np.asarray(per_frame_a, np.float64)
    b = np.asarray(per_frame_b, np.float64)
    if a.shape != b.shape or a.ndim != 2 or a.shape[0] < 1:
        raise ValueError("expected two paths x frames arrays of the same shape")
    idx = split_bootstrap_indices(a.shape[0], resamples, seed)
    ratios = a[idx].mean(axis=(1, 2)) / b[idx].mean(axis=(1, 2))
    return float(np.quantile(ratios, 0.025)), float(np.quantile(ratios, upper_q))


def gate_row(tier: str, ratios: Dict[str, Tuple[float, Tuple[float, float]]]) -> Dict[str, object]:
    """One row of the GateSpec for one tier. ratios: baseline name -> (median ratio, (CI low, CI upper)) of the onion arm
    against that baseline (worst of 3 seeds per mesh, decided by the flow's score stage)."""
    missing = [b for b in GATE_BASELINES if b not in ratios]
    if missing:
        raise ValueError(f"gate row {tier}: no ratio for {missing}")
    row: Dict[str, object] = {"tier": tier}
    for b in GATE_BASELINES:
        med, ci = ratios[b]
        row[f"median_ratio_{b}"] = float(med)
        row[f"ci_upper_{b}"] = float(ci[1])
    return row


# ---- inputs of the timed stage: CSV reading, the group map, the mesh selection -----------------------------------------------

def csv_rows(lines: Sequence[str]) -> List[Dict[str, str]]:
    """DictReader rows of CSV lines; lines starting with '#' are comments (idea 95's poses.csv starts with one)."""
    import csv as _csv
    body = [ln for ln in lines if not ln.lstrip().startswith("#")]
    return list(_csv.DictReader(body))


def check_group_map(tri_group: Sequence[int], groups: int, csv_triangles: Sequence[int], mesh_triangles: int) -> np.ndarray:
    """The triangle-to-group map of one mesh against idea 95's groups.csv: one entry per triangle of the mesh, ids in
    0..groups-1, and the triangles per group equal groups.csv's `triangles` column in order. Returns the per-group counts.
    ValueError on any difference (the grouping must be the one the network and winner 125's mask use)."""
    g = np.asarray(tri_group, np.int64).reshape(-1)
    want = np.asarray(csv_triangles, np.int64).reshape(-1)
    if g.size != int(mesh_triangles):
        raise ValueError(f"the map has {g.size} entries, the mesh {mesh_triangles} triangles")
    if want.size != int(groups):
        raise ValueError(f"groups.csv has {want.size} rows, the network has {groups} groups")
    if g.size == 0 or g.min() < 0 or g.max() >= int(groups):
        raise ValueError(f"group ids must lie in 0..{groups - 1}")
    counts = np.bincount(g, minlength=int(groups))
    if not np.array_equal(counts, want):
        bad = np.nonzero(counts != want)[0][:5].tolist()
        raise ValueError(f"triangles per group differ from groups.csv at groups {bad}")
    return counts


def select_meshes(order: Sequence[str], tiers: Sequence[str], only: Sequence[str] = ()) -> List[str]:
    """The meshes of a run: those of the tiers, or only the named ones (quick mode: one real tier mesh, e.g. T100k_1).
    ValueError when a named mesh is not in the order or not in the tiers."""
    tiers_set = set(tiers)
    picked = [m for m in order if m.split("_")[0] in tiers_set]
    if only:
        missing = [m for m in only if m not in picked]
        if missing:
            raise ValueError(f"meshes {missing} are not in tiers {list(tiers)}")
        keep = set(only)
        picked = [m for m in picked if m in keep]
    if not picked:
        raise ValueError(f"no meshes for tiers {list(tiers)}")
    return picked


def estimate_from_quick(quick_arm_mean_ns: Dict[str, float], quick_triangles: int, tier_triangles: Dict[str, int],
                        jobs_per_tier: Dict[str, int], frames: int, warmup: int, repeats: int, arms: int,
                        baseline_arms: int, queries_per_frame: int = 2) -> Dict[str, Any]:
    """Full-run estimate scaled from a COMPLETED quick run (never from a constant): the slowest arm's measured mean frame
    time on the quick mesh, scaled by the triangles of each tier's largest mesh, times the timed and warm-up frames of every
    arm of every job. Network rows: upper bound as estimate_stage. quick_arm_mean_ns: arm -> mean wall ns per frame."""
    if not quick_arm_mean_ns or min(quick_arm_mean_ns.values()) <= 0.0:
        raise ValueError("the quick run has no frame times for its arms")
    if int(quick_triangles) < 1:
        raise ValueError("the quick mesh has no triangles")
    worst = float(max(quick_arm_mean_ns.values()))
    rounds = int(warmup) + int(repeats)
    compute_arms = max(int(arms) - int(baseline_arms), 0)
    per_tier: Dict[str, Dict[str, float]] = {}
    for tier, tri in tier_triangles.items():
        jobs = int(jobs_per_tier[tier])
        scale = float(tri) / float(quick_triangles)
        seconds = jobs * frames * rounds * int(arms) * worst * scale * 1e-9
        rows = jobs * frames * int(repeats) * compute_arms * int(queries_per_frame)
        per_tier[tier] = {"jobs": float(jobs), "triangle_scale": scale, "timed_seconds_upper": float(seconds),
                          "network_rows_upper": float(rows)}
    total_s = sum(v["timed_seconds_upper"] for v in per_tier.values())
    total_rows = sum(v["network_rows_upper"] for v in per_tier.values())
    return {"worst_arm_mean_ns": worst, "per_tier": per_tier, "timed_seconds_upper": total_s,
            "network_rows_upper": total_rows}


# ---- estimate (scaled from recorded runs; never gated) -----------------------------------------------------------------------


def estimate_stage(meshes: int, seeds: int, frames: int, warmup: int, repeats: int, arms: int,
                   worst_frame_ns: float, queries_per_frame: int = 2, baseline_arms: int = 3) -> Dict[str, float]:
    """Network rows and seconds of the timed stage. Rows: every frame of every timed round, at most `queries_per_frame`
    network rows per frame for the compute arms (an upper bound: the live and onion arms run network rows on misses only).
    Seconds: every timed and warm-up frame at the worst recorded frame time (a whole-mesh frame times 2, from idea 125's
    record) for each arm, mesh and seed."""
    rounds = warmup + repeats
    jobs = meshes * seeds
    compute_arms = max(arms - int(baseline_arms), 0)   # whole, whole again (A/A) and fixed run no network
    rows = jobs * frames * repeats * compute_arms * queries_per_frame
    seconds = jobs * frames * rounds * arms * worst_frame_ns * 1e-9
    return {"jobs": float(jobs), "network_rows_upper": float(rows), "timed_seconds_upper": float(seconds)}


def summarise_frames(rows: Sequence[Dict[str, object]], arm: str) -> Dict[str, float]:
    """p50 / p95 / p99 of the wall time and the mean GPU time of one arm's frame rows (the tool's frames.csv)."""
    walls = [float(r["wall_ns"]) for r in rows if r["arm"] == arm]
    gpus = [float(r["gpu_ns"]) for r in rows if r["arm"] == arm]
    out = percentiles(walls)
    out["mean_gpu_ns"] = float(np.mean(gpus)) if gpus else float("nan")
    out["frames"] = float(len(walls))
    return out


def hit_share(kinds: Sequence[int]) -> Dict[str, float]:
    n = max(len(kinds), 1)
    return {name: sum(1 for k in kinds if k == code) / n for code, name in KINDS.items() if code != 9}


# ---- byte files of the tool (X158 magics; little-endian; layouts in cpp/src/nosp_x158_onion_low_latency.cpp) ----------------

def _u32(*values: int) -> bytes:
    return np.asarray(values, "<u4").tobytes()


def pack_net158(layers: Sequence[Tuple[np.ndarray, np.ndarray]], sigmoid: bool) -> bytes:
    """The camera network for the tool: u32 L, sigmoid; u32 in, out per layer; then f32 W (out, in) and f32 b (out,) per
    layer. layers: (W (out, in), b (out,)) as idea 131's read_mlp returns them. The first input width must be 5."""
    if not 1 <= len(layers) <= 15:
        raise ValueError("the tool reads 1 to 15 layers")
    dims: List[int] = []
    body = b""
    prev = None
    for w, b in layers:
        w = np.asarray(w, np.float32)
        b = np.asarray(b, np.float32)
        if w.ndim != 2 or b.shape != (w.shape[0],):
            raise ValueError(f"layer shapes {w.shape} and {b.shape} do not chain as (out, in) and (out,)")
        if prev is not None and w.shape[1] != prev:
            raise ValueError("layer widths do not chain")
        prev = w.shape[0]
        dims += [int(w.shape[1]), int(w.shape[0])]
        body += np.ascontiguousarray(w, "<f4").tobytes() + np.ascontiguousarray(b, "<f4").tobytes()
    if dims[0] != 5:
        raise ValueError(f"the camera network has 5 input features, got {dims[0]}")
    return b"X158NET1" + _u32(len(layers), 1 if sigmoid else 0) + np.asarray(dims, "<u4").tobytes() + body


def pack_tree158(left: Sequence[int], right: Sequence[int], group: Sequence[int], removable: Sequence[bool]) -> bytes:
    """The decode tree: u32 N, G; i32 left[N], right[N], group[N]; u8 removable[G] (idea 100's tree)."""
    left_a = np.asarray(left, "<i4").reshape(-1)
    right_a = np.asarray(right, "<i4").reshape(-1)
    group_a = np.asarray(group, "<i4").reshape(-1)
    rem = np.asarray(removable, np.uint8).reshape(-1)
    if not (left_a.size == right_a.size == group_a.size) or left_a.size < 1:
        raise ValueError("tree arrays must share one non-zero length")
    return b"X158TRE1" + _u32(left_a.size, rem.size) + left_a.tobytes() + right_a.tobytes() + group_a.tobytes() + rem.tobytes()


def pack_store158(filled: Sequence[bool], rows: np.ndarray) -> bytes:
    """The anchors' store: u32 A, G; u8 filled[A]; u8 rows[A][G] (the answers of the filled anchors; zero elsewhere)."""
    f = np.asarray(filled, np.uint8).reshape(-1)
    r = np.asarray(rows, np.uint8)
    if r.ndim != 2 or r.shape[0] != f.size:
        raise ValueError("store rows must be (A, G) with one flag per anchor")
    if np.any(r[f == 0]):
        raise ValueError("an empty anchor must hold zeros: its row is written by the GPU at run time")
    return b"X158STO1" + _u32(r.shape[0], r.shape[1]) + f.tobytes() + np.ascontiguousarray(r).tobytes()


def pack_mask158(mask: Sequence[int]) -> bytes:
    """The pooled mask (the fixed arm): u32 G; u8 mask[G], 0 or 1."""
    m = np.asarray(mask, np.uint8).reshape(-1)
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the mask holds only 0 and 1")
    return b"X158MSK1" + _u32(m.size) + m.tobytes()


def pack_ref158(answers: np.ndarray) -> bytes:
    """Every-frame answers of the flow for the tool's untimed check: u32 F, G; u8 answers[F][G]."""
    a = np.asarray(answers, np.uint8)
    if a.ndim != 2:
        raise ValueError("reference answers must be (frames, groups)")
    return b"X158REF1" + _u32(a.shape[0], a.shape[1]) + np.ascontiguousarray(a).tobytes()


def pack_poses158(pos: np.ndarray, view: np.ndarray) -> bytes:
    """One camera path: u32 N; f64 rows[N][6] (position, view direction)."""
    p = np.asarray(pos, np.float64).reshape(-1, 3)
    v = np.asarray(view, np.float64).reshape(-1, 3)
    if p.shape != v.shape or p.shape[0] < 1:
        raise ValueError("positions and view directions must be (N, 3) with N >= 1")
    rows = np.concatenate([p, v], axis=1).astype("<f8")
    return b"X158POS1" + _u32(p.shape[0]) + rows.tobytes()


def pack_mesh158(verts: np.ndarray, tris: np.ndarray, gfirst: Sequence[int]) -> bytes:
    """The mesh with its groups as contiguous triangle ranges: u32 V, T, G; f32 verts[V][3]; u32 tris[T][3]; u32 gfirst[G+1]."""
    vv = np.asarray(verts, np.float32).reshape(-1, 3)
    tt = np.asarray(tris, np.uint32).reshape(-1, 3)
    gf = np.asarray(gfirst, np.uint32).reshape(-1)
    if gf.size < 2 or gf[0] != 0 or gf[-1] != tt.shape[0] or np.any(np.diff(gf.astype(np.int64)) < 0):
        raise ValueError("group ranges must start at 0, end at T and not decrease")
    return b"X158MSH1" + _u32(vv.shape[0], tt.shape[0], gf.size - 1) + vv.tobytes() + tt.tobytes() + gf.tobytes()


# ---- anchors: the pre-measured share and the gate's tier statistic (pure, on the flow's arrays) ----------------------------

def premeasured_filled(train_anchor_ids: Sequence[int], anchors: int, share: float) -> np.ndarray:
    """(anchors,) bool: the share of the anchors that start filled, the most visited by the training poses first. An anchor is
    only pre-measured when a training pose lies in it. train_anchor_ids: the anchor id of each training pose."""
    if not 0.0 <= float(share) <= 1.0:
        raise ValueError(f"share must be in [0, 1], got {share!r}")
    ids = np.asarray(train_anchor_ids, np.int64).reshape(-1)
    counts = np.bincount(ids[(ids >= 0) & (ids < anchors)], minlength=anchors)
    want = int(round(float(share) * anchors))
    order = np.argsort(-counts, kind="stable")
    filled = np.zeros(anchors, bool)
    for a in order[:want]:
        if counts[a] > 0:
            filled[a] = True
    return filled


def tier_ratio(num: np.ndarray, den: np.ndarray, resamples: int = 10000, seed: int = 20261109) -> Dict[str, Any]:
    """The tier statistic of the gate. num, den: (meshes, seeds, frames) frame times of one arm and of its baseline. Per mesh the
    pooled ratio of each seed, then the worst seed (the largest); the tier's value is the median over the meshes. The 95 %
    CI is the bootstrap over whole paths (the meshes; split_bootstrap_indices), the gate reads its upper end."""
    a = np.asarray(num, np.float64)
    b = np.asarray(den, np.float64)
    if a.shape != b.shape or a.ndim != 3 or a.shape[0] < 1:
        raise ValueError("expected (meshes, seeds, frames) arrays of one shape")
    per_mesh = (a.mean(axis=2) / b.mean(axis=2)).max(axis=1)
    idx = split_bootstrap_indices(a.shape[0], resamples, seed)
    boot = np.median(per_mesh[idx], axis=1)
    return {"median": median(per_mesh), "ci_lo": float(np.quantile(boot, 0.025)),
            "ci_upper": float(np.quantile(boot, 0.975)), "per_mesh": [float(x) for x in per_mesh]}


def aa_verdict(ratio_median: float, ratio_ci: Tuple[float, float], half_width_max: float, ratio_max: float) -> str:
    """The A/A control (two whole-mesh arms): the CI half-width at most half_width_max and the median within ratio_max of 1,
    else 'INCOMPLETE' (the flow does not read a verdict)."""
    half = 0.5 * (float(ratio_ci[1]) - float(ratio_ci[0]))
    if half <= half_width_max and abs(float(ratio_median) - 1.0) <= ratio_max:
        return "OK"
    return "INCOMPLETE"


def hole_report(diff_cells: Sequence[int], groups: int) -> Dict[str, float]:
    """Holes, reported only: the share of frames whose served answer differs from the every-frame answer, and the cell share.
    diff_cells: per frame the count of differing cells (-1 where the arm draws without a network: not counted)."""
    d = np.asarray(diff_cells, np.int64).reshape(-1)
    d = d[d >= 0]
    if d.size == 0:
        return {"frames_with_holes": float("nan"), "cell_share": float("nan")}
    return {"frames_with_holes": float(np.mean(d > 0)), "cell_share": float(d.mean()) / float(max(groups, 1))}


def constant_mask(visible_train: Any, removable: Any, share: float = 0.5) -> np.ndarray:
    """(G,) uint8: the one fixed mask of winner 125's constant ablation (the fixed arm here). A cell is drawn when at least
    `share` of the training poses see it, or when it is not removable (always drawn). visible_train: (rows, G) bool, the
    training labels of idea 136. ValueError on a shape mismatch, an empty set or a share outside [0, 1]."""
    vis = np.asarray(visible_train, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if vis.ndim != 2 or vis.shape[0] == 0 or vis.shape[1] != rem.size:
        raise ValueError(f"visible_train {vis.shape} must be (rows, {rem.size}) with at least one row")
    if not (0.0 <= float(share) <= 1.0):
        raise ValueError(f"share must be in [0, 1], got {share!r}")
    keep = (vis.mean(axis=0) >= float(share)) | ~rem
    return keep.astype(np.uint8)


def per_frame_mean(rows: Sequence[Dict[str, Any]], arm: str, column: str = "wall_ns") -> np.ndarray:
    """(frames,) mean over the timed rounds of one arm's column, from the tool's frames rows (arm, round, frame, ...)."""
    sel = [r for r in rows if r["arm"] == arm]
    if not sel:
        raise ValueError(f"no frame rows for arm {arm!r}")
    frames = sorted({int(r["frame"]) for r in sel})
    rounds = sorted({int(r["round"]) for r in sel})
    grid = np.full((len(rounds), len(frames)), np.nan)
    fi = {f: i for i, f in enumerate(frames)}
    ri = {r: i for i, r in enumerate(rounds)}
    for r in sel:
        grid[ri[int(r["round"])], fi[int(r["frame"])]] = float(r[column])
    if np.isnan(grid).any():
        raise ValueError(f"arm {arm!r}: a timed round lacks frames")
    return grid.mean(axis=0)


def order_by_group(tri_group: Sequence[int], groups: int) -> Tuple[np.ndarray, np.ndarray]:
    """The triangle order that puts each group in one contiguous range: (order (T,) int64, gfirst (G+1,) int64). Stable within
    a group. ValueError for an id outside 0..G-1."""
    g = np.asarray(tri_group, np.int64).reshape(-1)
    if g.size == 0 or int(groups) < 1:
        raise ValueError("need triangles and at least one group")
    if g.min() < 0 or g.max() >= int(groups):
        raise ValueError(f"group ids must lie in 0..{groups - 1}")
    order = np.argsort(g, kind="stable")
    counts = np.bincount(g, minlength=int(groups))
    gfirst = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
    return order, gfirst
