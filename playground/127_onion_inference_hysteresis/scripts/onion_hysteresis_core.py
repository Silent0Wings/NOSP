"""
Idea 127 core (onion inference hysteresis): the pure helpers of the flow. No tool, no network, no GPU, no torch.

What is in here: the gate (the plan's section 2 sentence, verbatim, marked PROPOSED), the camera paths (the only random draws,
inside split_*), the envelope (a 16-bin anisotropic map of (radius, angle) fitted on TRAINING pairs only, so the reused answer
stays within the fidelity budget there), the replay of the hysteresis decision along a path, the fidelity and stale-streak
measures, the guard (the envelope must skip something and not everything), the path bootstrap, the A/A control, the
per-network row of the gate, and the unearned rule.

Units. Poses are float arrays of shape (..., 6): position (x, y, z) then unit view direction (dx, dy, dz). Answers are integer
arrays of shape (frames, K): K answer values per frame (the classifier: K = 1; masks and light lists: one id per cell or pair).
Times are nanoseconds. The reference answers of the flow come from the host networks (see run_flow.py `reference`).

Plan: .ignore/implementation/plan_onion_inference_hysteresis.md (sections 1 to 4).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from gate_spec import Criterion, GateSpec  # type: ignore

# -- the gate: the plan's section 2 sentence, verbatim (PROPOSED [ambigious] [need revision]) -------------------------------

GATE_TEXT = (
    "for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged "
    "meshes, idea 106's network on its 9 meshes), on held-out camera paths (8 per mesh, idea 99's orbit paths with idea "
    "126's rotation walk, 240 frames, three speeds; the gate uses the middle speed), taking each mesh's worst of 3 seeds: "
    "(a) the median over meshes of the pooled per-frame decision time of the hysteresis arm (the envelope check on every "
    "frame plus the network's inference on the frames it recomputes, timed in C++ with a reused ONNX session) over that of "
    "running the network on every frame, < 0.5, and the upper end of its 95 % bootstrap CI over whole paths (10000 "
    "resamples, seed 20261109), < 0.5; and (b) fidelity: on at least 97 % of frames the reused answer equals the every-frame "
    "answer, or (where answers are masks or lists) differs by at most 0.1 % of its cells or pairs. An A/A control (two "
    "every-frame arms) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE. A PASS "
    "where the fixed-interval arm (recompute every K frames, K matched to the hysteresis arm's skip rate) is at least as fast "
    "at equal fidelity is recorded unearned with the verdict kept. Skip rate, fidelity per frame, worst-run streak of stale "
    "frames and the end-to-end frame-time effect are reported only."
)
GATE = "PROPOSED [ambigious] [need revision]: " + GATE_TEXT
QUANTIFIER_PHRASE = "for each of the three networks"

GATE_SPEC = GateSpec(
    quantifier="every",
    unit="network",
    criteria=(
        Criterion("time_ratio_median", "<", 0.5),
        Criterion("time_ci_upper", "<", 0.5),
        Criterion("fidelity_frac", ">=", 0.97),
    ),
    quantifier_phrase=QUANTIFIER_PHRASE,
    min_units=3,
    baseline="running the network on every frame (its own every-frame answer is the reference)",
    baseline_nested=False,
    model_scored=True,
    min_seeds_full=3,
    notes="The reference is the network's own every-frame answer: the gate measures the inference the onion removes, "
          "not the network's quality. PROPOSED [ambigious] [need revision]: the owner confirms before any run.",
)

NETWORKS = ("classifier_56", "node_100", "tiles_106")
ARM_EVERY = "every_frame"
ARM_EVERY_B = "every_frame_b"
ARM_HYST = "hysteresis"
ARM_ISO = "hysteresis_iso"
ARM_FIXED = "fixed_interval"
ARM_DRIFT = "drift_budget"
REUSE_ARMS = (ARM_HYST, ARM_ISO, ARM_FIXED, ARM_DRIFT)
ALL_ARMS = (ARM_EVERY, ARM_EVERY_B) + REUSE_ARMS

BINS = 16                     # the engine's anisotropic validity map: 16 direction bins
FIDELITY_MIN = 0.97           # gate (b): share of frames whose reused answer is faithful
ENVELOPE_EPS = 1.0 - FIDELITY_MIN  # calibration budget per bin (conformal-style upper bound below)
TIME_RATIO_MAX = 0.5          # gate (a)
AA_HALF_WIDTH_MAX = 0.005     # A/A control
AA_RATIO_TOL = 0.0025
BOOT_RESAMPLES = 10000
BOOT_SEED = 20261109
BOOT_CI = 0.95
SKIP_MIN = 0.05               # guard: the envelope must skip something ...
SKIP_MAX = 0.995              # ... and not everything


# -- camera paths (the only random draws; split_* by the rule-9 convention) ---------------------------------------------

def split_hysteresis_paths(rig_centre: Sequence[float], radius: float, seed: int, n_paths: int, frames: int,
                           step_rad: float, rotation_rad: float, height_share: float = 0.2) -> np.ndarray:
    """Orbit camera paths around a rig centre (y up), shape (n_paths, frames, 6).

    The camera advances `step_rad` per frame on a circle of `radius` at height `height_share * radius` above the centre,
    looking at the centre; a rotation walk (a normal step of `rotation_rad` per frame, accumulated) turns the view about the
    vertical axis. The draws come from one generator seeded by `seed`: the same arguments give the same paths."""
    if n_paths < 1 or frames < 2:
        raise ValueError("need at least one path of two frames")
    rng = np.random.default_rng(int(seed))
    centre = np.asarray(rig_centre, dtype=np.float64).reshape(3)
    out = np.zeros((n_paths, frames, 6), dtype=np.float64)
    t = np.arange(frames, dtype=np.float64)
    for p in range(n_paths):
        phase = rng.uniform(0.0, 2.0 * math.pi)
        yaw = np.cumsum(rng.normal(0.0, rotation_rad, size=frames))
        angle = phase + step_rad * t
        pos = centre + radius * np.stack([np.cos(angle), np.full(frames, height_share), np.sin(angle)], axis=-1)
        view = centre - pos
        view /= np.linalg.norm(view, axis=-1, keepdims=True)
        # rotate the view about the vertical axis by the accumulated yaw walk
        c, s = np.cos(yaw), np.sin(yaw)
        dx = c * view[:, 0] - s * view[:, 2]
        dz = s * view[:, 0] + c * view[:, 2]
        direction = np.stack([dx, view[:, 1], dz], axis=-1)
        direction /= np.linalg.norm(direction, axis=-1, keepdims=True)
        out[p, :, :3] = pos
        out[p, :, 3:] = direction
    return out


def split_bootstrap_indices(n_paths: int, resamples: int = BOOT_RESAMPLES, seed: int = BOOT_SEED) -> np.ndarray:
    """Path resamples for the bootstrap CI (resamples x n_paths), seeded (gate: 10000 resamples, seed 20261109)."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_paths), size=(int(resamples), int(n_paths)))


# -- geometry and the envelope ----------------------------------------------------------------------------------------------

def direction_bin(direction: Any) -> np.ndarray:
    """The 16-bin direction index (yaw about the vertical axis), in [0, BINS)."""
    d = np.asarray(direction, dtype=np.float64)
    theta = np.mod(np.arctan2(d[..., 2], d[..., 0]), 2.0 * math.pi)
    return np.minimum((theta * BINS / (2.0 * math.pi)).astype(np.int64), BINS - 1)


def _angles(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.arccos(np.clip(np.sum(a * b, axis=-1), -1.0, 1.0))


@dataclass(frozen=True)
class Envelope:
    """The validity map: reuse the answer of an anchor in direction bin k while the camera is within r[k] of the anchor
    position and within beta[k] radians of its view direction. r = beta = 0 means the bin never reuses (except an identical
    pose). `isotropic` marks the one-radius ablation (every bin holds the same values)."""
    r: np.ndarray
    beta: np.ndarray
    n_pairs: np.ndarray
    isotropic: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {"r": [float(x) for x in self.r], "beta": [float(x) for x in self.beta],
                "n_pairs": [int(x) for x in self.n_pairs], "isotropic": bool(self.isotropic)}


def pair_table(poses: np.ndarray, answers: np.ndarray, tol: float) -> Dict[str, np.ndarray]:
    """Every (anchor i, later frame j) pair of every path: distance, angle, the anchor's direction bin, the mismatch share
    of the answers and whether that share is over `tol` (a bad pair). poses (P, T, 6), answers (P, T, K)."""
    poses = np.asarray(poses, dtype=np.float64)
    answers = np.asarray(answers)
    if poses.ndim != 3 or poses.shape[-1] != 6:
        raise ValueError(f"poses must be (paths, frames, 6), got {poses.shape}")
    if answers.shape[:2] != poses.shape[:2] or answers.ndim != 3:
        raise ValueError(f"answers must be (paths, frames, K), got {answers.shape} for poses {poses.shape}")
    frames = poses.shape[1]
    i, j = np.triu_indices(frames, 1)
    cols: Dict[str, List[np.ndarray]] = {k: [] for k in ("dist", "ang", "bin", "mismatch", "bad")}
    for p in range(poses.shape[0]):
        pos = poses[p, :, :3]
        dirs = poses[p, :, 3:]
        cols["dist"].append(np.linalg.norm(pos[j] - pos[i], axis=-1))
        cols["ang"].append(_angles(dirs[i], dirs[j]))
        cols["bin"].append(direction_bin(dirs[i]))
        mism = (answers[p, i] != answers[p, j]).mean(axis=-1)
        cols["mismatch"].append(mism)
        cols["bad"].append(mism > tol)
    return {k: np.concatenate(v) if v else np.zeros(0) for k, v in cols.items()}


def _fit_one(d: np.ndarray, a: np.ndarray, bad: np.ndarray, eps: float, min_pairs: int, n_r: int,
             n_beta: int) -> Tuple[float, float, int]:
    """The largest accepted set (distance <= r and angle <= beta) whose bad share, with a +1 correction, is within eps."""
    if d.size < min_pairs:
        return 0.0, 0.0, 0
    r_grid = np.unique(np.quantile(d, np.linspace(0.02, 1.0, n_r)))
    b_grid = np.unique(np.quantile(a, np.linspace(0.02, 1.0, n_beta)))
    best = (0.0, 0.0, 0)
    for rr in r_grid:
        within = d <= rr
        for bb in b_grid:
            acc = within & (a <= bb)
            n_acc = int(acc.sum())
            if n_acc < min_pairs or n_acc <= best[2]:
                continue
            bad_n = int((acc & bad).sum())
            if (bad_n + 1.0) / (n_acc + 1.0) <= eps:
                best = (float(rr), float(bb), n_acc)
    return best


def calibrate_envelope(pairs: Dict[str, np.ndarray], *, eps: float = ENVELOPE_EPS, min_pairs: int = 50, n_r: int = 24,
                       n_beta: int = 12, isotropic: bool = False) -> Envelope:
    """Fit (r, beta) per direction bin on TRAINING pairs only. The fit keeps the most pairs whose bad share stays within eps.
    isotropic=True fits one (r, beta) on all pairs (the ablation arm: one radius, one angle)."""
    d = np.asarray(pairs["dist"], dtype=np.float64)
    a = np.asarray(pairs["ang"], dtype=np.float64)
    b = np.asarray(pairs["bin"], dtype=np.int64)
    bad = np.asarray(pairs["bad"]).astype(bool)
    r = np.zeros(BINS)
    beta = np.zeros(BINS)
    n_acc = np.zeros(BINS, dtype=np.int64)
    if isotropic:
        rr, bb, n = _fit_one(d, a, bad, eps, min_pairs, n_r, n_beta)
        r[:], beta[:], n_acc[:] = rr, bb, n
    else:
        for k in range(BINS):
            sel = b == k
            r[k], beta[k], n_acc[k] = _fit_one(d[sel], a[sel], bad[sel], eps, min_pairs, n_r, n_beta)
    return Envelope(r=r, beta=beta, n_pairs=n_acc, isotropic=isotropic)


def reuses(env: Envelope, anchor: np.ndarray, pose: np.ndarray) -> bool:
    """The hysteresis test for one frame: may the answer computed at `anchor` be reused at `pose`?"""
    anchor = np.asarray(anchor, dtype=np.float64)
    pose = np.asarray(pose, dtype=np.float64)
    k = int(direction_bin(anchor[3:]))
    dist = float(np.linalg.norm(pose[:3] - anchor[:3]))
    ang = float(_angles(anchor[3:], pose[3:]))
    return dist <= env.r[k] and ang <= env.beta[k]


# -- the replay of the decision along one path -------------------------------------------------------------------------

def replay(poses: np.ndarray, env: Optional[Envelope] = None, *, fixed_k: Optional[int] = None,
           drift_k: Optional[int] = None) -> Tuple[np.ndarray, np.ndarray]:
    """One path's decisions: (recompute, anchor) arrays of length frames. Frame 0 always recomputes. The hysteresis arm
    recomputes when the envelope is left; fixed_k recomputes every K frames instead; drift_k also recomputes once the
    anchor is drift_k frames old (the drift budget)."""
    poses = np.asarray(poses, dtype=np.float64)
    frames = poses.shape[0]
    if fixed_k is None and env is None:
        raise ValueError("replay needs an envelope or a fixed interval")
    recompute = np.zeros(frames, dtype=bool)
    anchor = np.zeros(frames, dtype=np.int64)
    recompute[0] = True
    cur = 0
    for t in range(1, frames):
        if fixed_k is not None:
            need = t % int(fixed_k) == 0
        else:
            need = not reuses(env, poses[cur], poses[t])
        if drift_k is not None and t - cur >= int(drift_k):
            need = True
        if need:
            recompute[t] = True
            cur = t
        anchor[t] = cur
    return recompute, anchor


def frame_fidelity(answers: np.ndarray, anchor: np.ndarray, tol: float) -> Tuple[np.ndarray, np.ndarray]:
    """Per frame: (ok, mismatch share) of the reused answer (the anchor's) against the every-frame answer."""
    answers = np.asarray(answers)
    mism = (answers[np.asarray(anchor)] != answers).mean(axis=-1)
    return mism <= tol, mism


def skip_rate(recompute: np.ndarray) -> float:
    return 1.0 - float(np.mean(recompute))


def longest_run(flags: np.ndarray) -> int:
    """The longest run of True in a boolean array (the worst streak of stale frames when flags = reused)."""
    best = cur = 0
    for f in np.asarray(flags, dtype=bool):
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def fixed_k_for(skip: float) -> int:
    """K such that a fixed interval recomputes as often as the hysteresis arm (recompute share = 1 - skip)."""
    recompute_share = 1.0 - float(skip)
    if recompute_share <= 0.0:
        raise ValueError("a skip rate of 1 leaves nothing to recompute: the fixed-interval arm is undefined")
    return max(1, int(round(1.0 / recompute_share)))


def guard_status(skip_rates: Sequence[float], lo: float = SKIP_MIN, hi: float = SKIP_MAX) -> str:
    """Network-must-decide-on-both-sides: the mean skip rate over the calibration paths must lie in [lo, hi]."""
    m = float(np.mean(np.asarray(skip_rates, dtype=np.float64)))
    if m < lo:
        return "DEGENERATE_NEVER_REUSES"
    if m > hi:
        return "DEGENERATE_ALWAYS_REUSES"
    return "OK"


# -- timing, bootstrap and the A/A control --------------------------------------------------------------------------------

def decision_ns(check_ns: np.ndarray, infer_ns: np.ndarray, recompute: np.ndarray) -> np.ndarray:
    """The per-frame decision time of an arm: the envelope check on every frame, the inference on recomputed frames."""
    return np.asarray(check_ns, dtype=np.float64) + np.asarray(infer_ns, dtype=np.float64) * np.asarray(recompute, float)


def ratio_ci(num_paths: np.ndarray, den_paths: np.ndarray, idx: np.ndarray, ci: float = BOOT_CI) -> Tuple[float, float, float]:
    """Pooled ratio of per-path sums with its bootstrap CI over whole paths (idx from split_bootstrap_indices)."""
    num = np.asarray(num_paths, dtype=np.float64)
    den = np.asarray(den_paths, dtype=np.float64)
    if den.sum() <= 0.0:
        raise ValueError("the denominator arm has no time")
    point = float(num.sum() / den.sum())
    boots = num[idx].sum(axis=-1) / den[idx].sum(axis=-1)
    a = (1.0 - ci) / 2.0
    lo, hi = np.quantile(boots, [a, 1.0 - a])
    return point, float(lo), float(hi)


def aa_ok(point: float, lo: float, hi: float) -> bool:
    """The A/A control: CI half-width at most 0.5 % and the ratio within 0.25 % of 1."""
    return (hi - lo) / 2.0 <= AA_HALF_WIDTH_MAX and abs(point - 1.0) <= AA_RATIO_TOL


# -- one network's gate row ---------------------------------------------------------------------------------------------

def worst_seed(seed_results: Sequence[Dict[str, float]]) -> Dict[str, float]:
    """A mesh's result is its worst seed: the highest time ratio and CI end, the lowest fidelity, the longest streak."""
    if not seed_results:
        raise ValueError("a mesh needs at least one seed")
    return {
        "time_ratio": max(s["time_ratio"] for s in seed_results),
        "time_ci_upper": max(s["time_ci_upper"] for s in seed_results),
        "fidelity_frac": min(s["fidelity_frac"] for s in seed_results),
        "skip_rate": min(s["skip_rate"] for s in seed_results),
        "stale_streak": max(s["stale_streak"] for s in seed_results),
        "fixed_time_ratio": max(s["fixed_time_ratio"] for s in seed_results),
        "fixed_fidelity_frac": min(s["fixed_fidelity_frac"] for s in seed_results),
        "aa_ok": all(bool(s["aa_ok"]) for s in seed_results),
    }


def network_row(name: str, meshes: Dict[str, Dict[str, float]], guard: Dict[str, str]) -> Dict[str, Any]:
    """The gate row of one network (unit = network). Median over meshes for time, minimum for fidelity (conservative)."""
    if not meshes:
        raise ValueError(f"{name}: no meshes measured")
    med = lambda key: float(np.median([m[key] for m in meshes.values()]))  # noqa: E731
    row: Dict[str, Any] = {
        "unit": name,
        "time_ratio_median": med("time_ratio"),
        "time_ci_upper": med("time_ci_upper"),
        "fidelity_frac": float(min(m["fidelity_frac"] for m in meshes.values())),
        "skip_rate_mean": float(np.mean([m["skip_rate"] for m in meshes.values()])),
        "stale_streak_max": int(max(m["stale_streak"] for m in meshes.values())),
        "fixed_time_ratio_median": med("fixed_time_ratio"),
        "fixed_fidelity_frac": float(min(m["fixed_fidelity_frac"] for m in meshes.values())),
        "aa_ok": all(bool(m["aa_ok"]) for m in meshes.values()),
        "guard_ok": all(s == "OK" for s in guard.values()),
        "meshes": len(meshes),
    }
    row["unearned"] = unearned_fixed(row)
    return row


def unearned_fixed(row: Dict[str, Any]) -> bool:
    """The fixed-interval arm is at least as fast at equal fidelity (the fixed arm's ratio no higher, its fidelity on the
    gate's bar). A PASS with this row is recorded unearned; the verdict is kept."""
    return (row["fixed_time_ratio_median"] <= row["time_ratio_median"]
            and row["fixed_fidelity_frac"] >= FIDELITY_MIN)


# -- CSV contract of the timing stage ----------------------------------------------------------------------------------

FRAME_FIELDS = ("network", "mesh", "seed", "speed", "path", "frame", "arm", "recompute", "anchor", "check_ns",
                "infer_ns", "frame_ok", "mismatch")


def write_frames(path: Path, rows: Sequence[Dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(FRAME_FIELDS))
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in FRAME_FIELDS})
    return path


def read_frames(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    missing = [k for k in FRAME_FIELDS if rows and k not in rows[0]]
    if missing:
        raise ValueError(f"{path.name} lacks the columns {missing}")
    return rows


def arm_arrays(rows: Sequence[Dict[str, str]], arm: str) -> Dict[str, np.ndarray]:
    """One arm of one (network, mesh, seed, speed) as arrays of shape (paths, frames)."""
    sel = [r for r in rows if r["arm"] == arm]
    if not sel:
        raise ValueError(f"arm {arm!r} has no frames")
    paths = sorted({int(r["path"]) for r in sel})
    frames = sorted({int(r["frame"]) for r in sel})
    index = {p: i for i, p in enumerate(paths)}
    shape = (len(paths), len(frames))
    out = {k: np.zeros(shape) for k in ("check_ns", "infer_ns", "recompute", "frame_ok")}
    for r in sel:
        i, t = index[int(r["path"])], int(r["frame"])
        out["check_ns"][i, t] = float(r["check_ns"])
        out["infer_ns"][i, t] = float(r["infer_ns"])
        out["recompute"][i, t] = float(r["recompute"])
        out["frame_ok"][i, t] = float(r["frame_ok"])
    return {k: v.astype(bool) if k in ("recompute", "frame_ok") else v for k, v in out.items()}


def score_seed(rows: Sequence[Dict[str, str]], idx: np.ndarray, *, reuse_arms: Sequence[str] = REUSE_ARMS) -> Dict[str, Any]:
    """One seed of one (network, mesh, speed): every reuse arm's pooled time ratio against the every-frame arm, its CI, its
    fidelity, skip rate and stale streak, plus the A/A control of the two every-frame arms."""
    every = arm_arrays(rows, ARM_EVERY)
    every_b = arm_arrays(rows, ARM_EVERY_B)
    every_path = decision_ns(every["check_ns"], every["infer_ns"], every["recompute"]).sum(axis=1)
    a_point, a_lo, a_hi = ratio_ci(decision_ns(every_b["check_ns"], every_b["infer_ns"], every_b["recompute"]).sum(axis=1),
                                   every_path, idx)
    res: Dict[str, Any] = {"aa_ratio": a_point, "aa_ci_lo": a_lo, "aa_ci_hi": a_hi, "aa_ok": aa_ok(a_point, a_lo, a_hi)}
    for arm in reuse_arms:
        arr = arm_arrays(rows, arm)
        path_ns = decision_ns(arr["check_ns"], arr["infer_ns"], arr["recompute"]).sum(axis=1)
        point, lo, hi = ratio_ci(path_ns, every_path, idx)
        stale = max(longest_run(~arr["recompute"][i]) for i in range(arr["recompute"].shape[0]))
        res[arm] = {"time_ratio": point, "time_ci_lo": lo, "time_ci_upper": hi,
                    "fidelity_frac": float(arr["frame_ok"].mean()), "skip_rate": skip_rate(arr["recompute"]),
                    "stale_streak": int(stale)}
    return res


def mesh_result(seed_results: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    """A mesh's gate inputs from its seeds (the hysteresis arm, the fixed-interval arm, the A/A control)."""
    per_seed = []
    for s in seed_results:
        h, f = s[ARM_HYST], s[ARM_FIXED]
        per_seed.append({"time_ratio": h["time_ratio"], "time_ci_upper": h["time_ci_upper"],
                         "fidelity_frac": h["fidelity_frac"], "skip_rate": h["skip_rate"],
                         "stale_streak": h["stale_streak"], "fixed_time_ratio": f["time_ratio"],
                         "fixed_fidelity_frac": f["fidelity_frac"], "aa_ok": s["aa_ok"]})
    return worst_seed(per_seed)
