"""
Idea 127 core (onion inference hysteresis): the pure helpers of the flow. No tool, no network, no GPU, no torch, no host import.

What is in here: the gate (the plan's section 2 sentence, verbatim, marked PROPOSED), the camera paths (the only random draws,
inside split_*), the envelope (a 16-bin anisotropic map of (radius, angle) fitted on TRAINING pairs only, so the reused answer
stays within the fidelity budget there), the replay of the hysteresis decision along a path, fidelity and stale streaks, the
guard, the JOINT path bootstrap over meshes x seeds x paths (per resample: the worst seed of each mesh, then the median over
meshes; the same rule as idea 131's pooled ratio, written here, not imported), the pooled A/A control, the per-network gate row
and the unearned rule.

Units. Poses: float arrays (..., 6) = position (x, y, z) then unit view direction (dx, dy, dz). Answers: integer arrays
(frames, K). Times: nanoseconds.

The direction bin is the VIEW YAW about the vertical axis (16 equal sectors of atan2(dz, dx)); it is not the engine's OctBin.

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

BINS = 16                     # 16 equal yaw sectors of the view direction
FIDELITY_MIN = 0.97           # gate (b): share of frames whose reused answer is faithful
ENVELOPE_EPS = 1.0 - FIDELITY_MIN
TIME_RATIO_MAX = 0.5          # gate (a)
AA_HALF_WIDTH_MAX = 0.005     # A/A control
AA_RATIO_TOL = 0.0025
BOOT_RESAMPLES = 10000
BOOT_SEED = 20261109
BOOT_CI = 0.95
SKIP_MIN = 0.05               # guard: the envelope must skip something ...
SKIP_MAX = 0.995              # ... and not everything (unless the reference answers never change)
GUARD_CONSTANT = "CONSTANT_ANSWERS"
GUARD_OK_STATUSES = ("OK", GUARD_CONSTANT)


class MissingCombination(Exception):
    """A mesh x seed x path combination or an arm is absent from the timing rows (the flow turns it into INCOMPLETE)."""


# -- camera paths (the only random draws; split_* by the rule-9 convention) ---------------------------------------------

def split_hysteresis_paths(rig_centre: Sequence[float], radius: float, seed: int, n_paths: int, frames: int,
                           step_rad: float, rotation_rad: float, height_share: float = 0.2) -> np.ndarray:
    """Orbit camera paths around a rig centre (y up), shape (n_paths, frames, 6).

    The camera advances `step_rad` per frame on a circle of `radius` at height `height_share * radius` above the centre,
    looking at the centre; a rotation walk (a normal step of `rotation_rad` per frame, accumulated) turns the view about the
    vertical axis. One generator seeded by `seed`: the same arguments give the same paths."""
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
    """The 16-bin index of the VIEW YAW (atan2(dz, dx) in 16 equal sectors), in [0, BINS). Not the engine's OctBin."""
    d = np.asarray(direction, dtype=np.float64)
    theta = np.mod(np.arctan2(d[..., 2], d[..., 0]), 2.0 * math.pi)
    return np.minimum((theta * BINS / (2.0 * math.pi)).astype(np.int64), BINS - 1)


def _angles(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.arccos(np.clip(np.sum(a * b, axis=-1), -1.0, 1.0))


def look_at_quaternion(direction: Any) -> np.ndarray:
    """(w, x, y, z) of the rotation whose forward axis is `direction`, up = +y, roll 0. Used only to give a camera pose a
    rotation for the host encoder that reads one ([ambigious]: the host dataset's own convention is not confirmed here)."""
    f = np.asarray(direction, dtype=np.float64).reshape(3)
    f = f / np.linalg.norm(f)
    r = np.cross(np.array([0.0, 1.0, 0.0]), f)
    if np.linalg.norm(r) < 1e-9:
        r = np.cross(np.array([0.0, 0.0, 1.0]), f)
    r = r / np.linalg.norm(r)
    u = np.cross(f, r)
    m = np.column_stack([r, u, f])
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        w, x, y, z = (m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        w, x, y, z = (m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        w, x, y, z = (m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s
    q = np.array([w, x, y, z], dtype=np.float64)
    return q / np.linalg.norm(q)


def pair_table(poses: np.ndarray, answers: np.ndarray, tol: float, chunk: Optional[int] = None) -> Dict[str, np.ndarray]:
    """Every (anchor i, later frame j) pair of every path: distance, angle, the anchor's direction bin, the mismatch share of
    the answers and whether that share is over `tol` (a bad pair). poses (P, T, 6), answers (P, T, K). The answers are compared
    in chunks of pairs (about 4 million answer entries per chunk), so a wide answer (a 32768-entry light list) never builds a
    full pair-by-answer matrix."""
    poses = np.asarray(poses, dtype=np.float64)
    answers = np.asarray(answers)
    if poses.ndim != 3 or poses.shape[-1] != 6:
        raise ValueError(f"poses must be (paths, frames, 6), got {poses.shape}")
    if answers.ndim != 3 or answers.shape[:2] != poses.shape[:2]:
        raise ValueError(f"answers must be (paths, frames, K), got {answers.shape} for poses {poses.shape}")
    frames = poses.shape[1]
    width = max(1, int(answers.shape[2]))
    step = int(chunk) if chunk is not None else max(64, 4_000_000 // width)
    i, j = np.triu_indices(frames, 1)
    cols: Dict[str, List[np.ndarray]] = {k: [] for k in ("dist", "ang", "bin", "mismatch", "bad")}
    for p in range(poses.shape[0]):
        pos = poses[p, :, :3]
        dirs = poses[p, :, 3:]
        cols["dist"].append(np.linalg.norm(pos[j] - pos[i], axis=-1))
        cols["ang"].append(_angles(dirs[i], dirs[j]))
        cols["bin"].append(direction_bin(dirs[i]))
        mism = np.empty(i.size, dtype=np.float64)
        for start in range(0, i.size, step):
            sl = slice(start, min(start + step, i.size))
            mism[sl] = (answers[p, i[sl]] != answers[p, j[sl]]).mean(axis=-1)
        cols["mismatch"].append(mism)
        cols["bad"].append(mism > tol)
    return {k: np.concatenate(v) if v else np.zeros(0) for k, v in cols.items()}


@dataclass(frozen=True)
class Envelope:
    """The validity map: reuse the answer of an anchor in yaw bin k while the camera is within r[k] of the anchor position and
    within beta[k] radians of its view direction. r = beta = 0 never reuses (except an identical pose)."""
    r: np.ndarray
    beta: np.ndarray
    n_pairs: np.ndarray
    isotropic: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {"r": [float(x) for x in self.r], "beta": [float(x) for x in self.beta],
                "n_pairs": [int(x) for x in self.n_pairs], "isotropic": bool(self.isotropic)}

    def to_text(self) -> str:
        """The format the C++ tool reads: 'bins 16', then one 'r beta' line per bin (%.17g)."""
        lines = [f"bins {BINS}"] + [f"{float(a):.17g} {float(b):.17g}" for a, b in zip(self.r, self.beta)]
        return "\n".join(lines) + "\n"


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
    """Fit (r, beta) per yaw bin on TRAINING pairs only. Keeps the most pairs whose bad share stays within eps.
    isotropic=True fits one (r, beta) on all pairs (the ablation: one radius, one angle)."""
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
    """One path's decisions: (recompute, anchor) of length frames. Frame 0 always recomputes. The hysteresis arm recomputes when
    the envelope is left; fixed_k recomputes every K frames instead; drift_k also recomputes once the anchor is drift_k frames
    old (the drift budget, measured as frames since the anchor)."""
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
    anchor = np.asarray(anchor)
    mism = np.empty(answers.shape[0], dtype=np.float64)
    for start in range(0, answers.shape[0], 256):
        sl = slice(start, min(start + 256, answers.shape[0]))
        mism[sl] = (answers[anchor[sl]] != answers[sl]).mean(axis=-1)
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


def fixed_k_from_skip(skip: float, frames: int) -> int:
    """fixed_k_for, but a layer that never recomputes after frame 0 gets K = frames (one recompute, at frame 0)."""
    if float(skip) >= 1.0:
        return int(frames)
    return fixed_k_for(skip)


def guard_decision(skips: Sequence[float], constant_answers: bool, lo: float = SKIP_MIN, hi: float = SKIP_MAX) -> str:
    """Owner item 39. Constant reference answers on the calibration paths: a 100 % reuse is correct, reported as
    CONSTANT_ANSWERS (the row is marked unearned, not INCOMPLETE). Otherwise the mean skip rate must lie in [lo, hi]."""
    if constant_answers:
        return GUARD_CONSTANT
    m = float(np.mean(np.asarray(skips, dtype=np.float64)))
    if m < lo:
        return "DEGENERATE_NEVER_REUSES"
    if m > hi:
        return "DEGENERATE_ALWAYS_REUSES"
    return "OK"


# -- timing: the decision time, the joint bootstrap and the A/A control --------------------------------------------------

def decision_ns(check_ns: np.ndarray, infer_ns: np.ndarray, recompute: np.ndarray) -> np.ndarray:
    """Per-frame decision time of an arm: the envelope check on every frame, the inference on recomputed frames."""
    return np.asarray(check_ns, dtype=np.float64) + np.asarray(infer_ns, dtype=np.float64) * np.asarray(recompute, float)


def arm_tensor(rows: Sequence[Dict[str, str]], arm: str, meshes: Sequence[str], seeds: Sequence[str],
               paths: Sequence[int]) -> np.ndarray:
    """Decision time summed per (mesh, seed, path) for one arm, shape (M, S, P). Every combination must be present."""
    mi = {m: i for i, m in enumerate(meshes)}
    si = {s: i for i, s in enumerate(seeds)}
    pi = {p: i for i, p in enumerate(paths)}
    total = np.zeros((len(meshes), len(seeds), len(paths)))
    seen = np.zeros(total.shape, bool)
    for r in rows:
        if r["arm"] != arm:
            continue
        key = (mi[r["mesh"]], si[r["seed"]], pi[int(r["path"])])
        total[key] += float(r["check_ns"]) + float(r["infer_ns"]) * float(r["recompute"])
        seen[key] = True
    if not seen.all():
        raise MissingCombination(f"arm {arm!r} is missing mesh x seed x path combinations")
    return total


def pooled_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """num, den: (M, S, P) summed decision times. For each resample row of idx (R, P): per mesh the WORST seed of the pooled
    ratio, then the median over meshes. Returns (R,). One joint resample of paths serves every mesh and seed."""
    n = num[:, :, idx].sum(axis=-1)
    d = den[:, :, idx].sum(axis=-1)
    per_seed = n / np.maximum(d, 1e-300)
    per_mesh = per_seed.max(axis=1)
    return np.median(per_mesh, axis=0)


def joint_ratio_ci(num: np.ndarray, den: np.ndarray, idx: np.ndarray, ci: float = BOOT_CI) -> Tuple[float, float, float]:
    """(point, CI lower, CI upper) of the pooled ratio of one arm against the every-frame arm, from joint path resamples."""
    paths = num.shape[-1]
    point = float(pooled_ratio(num, den, np.arange(paths)[None, :])[0])
    boots = pooled_ratio(num, den, idx)
    a = (1.0 - ci) / 2.0
    lo, hi = np.quantile(boots, [a, 1.0 - a])
    return point, float(lo), float(hi)


def aa_control(num_b: np.ndarray, den: np.ndarray, idx: np.ndarray) -> Dict[str, Any]:
    """The pooled A/A control of one network: the second every-frame arm against the first. ok when the CI half-width is at
    most AA_HALF_WIDTH_MAX and the ratio is within AA_RATIO_TOL of 1 (the verdict is INCOMPLETE otherwise, never a PASS)."""
    point, lo, hi = joint_ratio_ci(num_b, den, idx)
    half = (hi - lo) / 2.0
    return {"ratio": point, "ci_lower": lo, "ci_upper": hi, "half_width": half,
            "ok": bool(half <= AA_HALF_WIDTH_MAX and abs(point - 1.0) <= AA_RATIO_TOL)}


# -- one network's gate row ---------------------------------------------------------------------------------------------

def unearned_fixed(row: Dict[str, Any]) -> bool:
    """The fixed-interval arm is at least as fast at equal fidelity (its ratio no higher, its fidelity on the gate's bar)."""
    return (row["fixed_time_ratio"] <= row["time_ratio_median"]
            and row["fixed_fidelity_frac"] >= FIDELITY_MIN)


def network_row(name: str, *, time_ratio: float, time_ci_upper: float, fidelity_frac: float, fixed_time_ratio: float,
                fixed_fidelity_frac: float, aa_ok: bool, guard_status: Dict[str, str], skip_rate_mean: float,
                stale_streak_max: int, meshes: int, seeds: int) -> Dict[str, Any]:
    """The gate row of one network (unit = network). The time ratio and its CI come from the joint pooled bootstrap; the
    fidelity is the lowest share over every mesh x seed. A constant-answer layer is marked unearned (kept, not INCOMPLETE)."""
    if not guard_status:
        raise ValueError(f"{name}: no guard statuses")
    bad = {k: v for k, v in guard_status.items() if v not in GUARD_OK_STATUSES}
    constant = any(v == GUARD_CONSTANT for v in guard_status.values())
    row: Dict[str, Any] = {
        "unit": name,
        "time_ratio_median": float(time_ratio),
        "time_ci_upper": float(time_ci_upper),
        "fidelity_frac": float(fidelity_frac),
        "fixed_time_ratio": float(fixed_time_ratio),
        "fixed_fidelity_frac": float(fixed_fidelity_frac),
        "skip_rate_mean": float(skip_rate_mean),
        "stale_streak_max": int(stale_streak_max),
        "aa_ok": bool(aa_ok),
        "guard_ok": not bad,
        "guard_bad": bad,
        "constant_answers": bool(constant),
        "meshes": int(meshes),
        "seeds": int(seeds),
    }
    row["unearned"] = bool(constant or unearned_fixed(row))
    return row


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
