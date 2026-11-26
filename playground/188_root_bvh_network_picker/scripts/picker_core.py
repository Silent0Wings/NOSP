"""
Idea 188: the pure rules of a learned root picker over idea 75's joined trees. Arrays in, numbers out. No binaries,
no GPU, no data files, no torch.

The picker maps a view to one of 153 joined trees (plane ids). Its target is cost / SAH per kept plane. A plane that
the tool rejects is not a candidate: it is left out of the target and out of the argmin. The kNN keeps idea 75's rules
(a rejected pick costs plain bvh-index, ties to the lowest plane id); those live in root_core and knn_core, which
run_flow imports by path. Nothing here copies them.
"""
from __future__ import annotations

import csv
import math
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np

FEATURE_KINDS = ("dir_logr", "dir_logr_sh2", "dir_logr_ff")
FF_OCTAVES = 4             # dir_logr_ff: frequencies 2^k * pi for k = 0..3
DIRS_PER_SHELL = 240
SHELLS = 6
UNIT_SHELL = 2             # the shell whose radius scale is 1.0 (as in idea 73)
NO_HARM_MAX = 0.002        # 0.2 points of the ratio to the default SAH
GAP_CLOSED_MIN = 0.30      # share of the kNN-to-oracle gap the network must close


# -- directions and features -------------------------------------------------------------------------------------

def unit_rows(v: Iterable[Any]) -> np.ndarray:
    a = np.asarray(v, np.float64)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError(f"expected (n, 3) vectors, got {a.shape}")
    n = np.linalg.norm(a, axis=1, keepdims=True)
    if not np.all(n > 0.0):
        raise ValueError("a direction has zero length")
    return a / n


def features(key_direction: Any, key_log_radius: Any, kind: str = "dir_logr") -> np.ndarray:
    """(n, F) float32. The first four columns are always the unit direction and the log radius (the kNN key uses
    them). 'dir_logr_sh2' appends the five real l = 2 harmonics of the unit direction. 'dir_logr_ff' (28 columns)
    appends, for k = 0..3 and for each of x, y, z in turn, sin(2^k pi v) and cos(2^k pi v): a Fourier lift of the
    unit direction for sharp view-to-view changes. Computed in float64, cast to float32 at the end."""
    if kind not in FEATURE_KINDS:
        raise ValueError(f"feature kind must be one of {FEATURE_KINDS}, got {kind!r}")
    d = unit_rows(key_direction)
    x, y, z = d[:, 0], d[:, 1], d[:, 2]
    cols = [x, y, z, np.asarray(key_log_radius, np.float64)]
    if kind == "dir_logr_sh2":
        cols += [x * y, y * z, 3.0 * z * z - 1.0, x * z, x * x - y * y]
    if kind == "dir_logr_ff":
        for k in range(FF_OCTAVES):
            freq = (2.0 ** k) * math.pi
            for v in (x, y, z):
                cols += [np.sin(freq * v), np.cos(freq * v)]
    return np.stack(cols, axis=1).astype(np.float32)


def min_angle_deg(a: Any, b: Any) -> np.ndarray:
    """For each row of a, the smallest angle in degrees to any row of b."""
    dots = unit_rows(a) @ unit_rows(b).T
    return np.degrees(np.arccos(np.clip(dots, -1.0, 1.0))).min(axis=1)


def nearest_index(new: Any, stored: Any) -> np.ndarray:
    return np.argmax(unit_rows(new) @ unit_rows(stored).T, axis=1)


# -- targets, masks and picks -----------------------------------------------------------------------------------

def keep_planes(joined: np.ndarray) -> np.ndarray:
    """Planes with a finite cost on every row. The tool rejects a plane for all views at once; a plane that is finite
    on some rows only breaks that rule and raises ValueError."""
    fin = np.isfinite(np.asarray(joined, np.float64))
    partly = fin.any(axis=0) & ~fin.all(axis=0)
    if partly.any():
        raise ValueError(f"{int(partly.sum())} planes are rejected on some views only; the mask is not per plane")
    return np.flatnonzero(fin.all(axis=0)).astype(np.int64)


def targets(joined: np.ndarray, sah: np.ndarray, keep: np.ndarray) -> np.ndarray:
    """cost / SAH on the kept planes, (rows, kept) float32."""
    c = np.asarray(joined, np.float64)[:, keep]
    if not np.isfinite(c).all():
        raise ValueError("a kept plane has a non-finite cost")
    return (c / np.asarray(sah, np.float64)[:, None]).astype(np.float32)


def argmin_pick(pred: np.ndarray, plane_ids: Sequence[int]) -> np.ndarray:
    """Plane id with the lowest predicted ratio per row. Ties go to the lowest plane id (plane ids rise)."""
    ids = np.asarray(plane_ids, np.int64)
    if ids.size > 1 and np.any(np.diff(ids) <= 0):
        raise ValueError("plane ids must rise")
    return ids[np.argmin(np.asarray(pred), axis=1)]


def masked_pick_cost(joined: np.ndarray, rows: Sequence[int], picks: Sequence[int], keep: Sequence[int]) -> np.ndarray:
    """Cost of a masked pick: a plane outside the kept set is an error, never a silent plain-cost fallback."""
    rows = np.asarray(rows, np.int64)
    picks = np.asarray(picks, np.int64)
    if not np.isin(picks, np.asarray(keep, np.int64)).all():
        raise ValueError("a pick is outside the kept planes")
    cost = np.asarray(joined, np.float64)[rows, picks]
    if not np.isfinite(cost).all():
        raise ValueError("a masked pick has no finite cost")
    return cost


def mlp_forward(layers: Sequence[Tuple[np.ndarray, np.ndarray]], x: np.ndarray) -> np.ndarray:
    """Dense layers with ReLU between hidden layers (the last layer is linear). float32, as the native code."""
    h = np.asarray(x, np.float32)
    last = len(layers) - 1
    for i, (w, b) in enumerate(layers):
        h = h @ w.T + b
        if i < last:
            h = np.maximum(h, 0.0)
    return h


def layers_from_state(state: Mapping[str, np.ndarray]) -> List[Tuple[np.ndarray, np.ndarray]]:
    """nn.Sequential state dict (keys '0.weight', '0.bias', '2.weight', ...) -> [(W, b)] in layer order."""
    idx = sorted({int(k.split(".")[0]) for k in state if k.endswith(".weight")})
    return [(np.asarray(state[f"{i}.weight"], np.float32), np.asarray(state[f"{i}.bias"], np.float32)) for i in idx]


def pooled_ratio(cost: Sequence[float], sah: Sequence[float]) -> float:
    s = float(np.sum(np.asarray(sah, np.float64)))
    return float(np.sum(np.asarray(cost, np.float64)) / s) if s > 0.0 else math.nan


# -- paired bootstrap over whole directions ------------------------------------------------------------------

def split_paired_draws(n_dirs: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, n_dirs) counts: how often each direction is drawn in each resample (whole directions, with
    replacement). The same draws serve every arm, so the comparison is paired."""
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, n_dirs, size=(int(resamples), n_dirs))
    counts = np.zeros((int(resamples), n_dirs), np.float64)
    np.add.at(counts, (np.arange(int(resamples))[:, None], idx), 1.0)
    return counts


def paired_ratio_difference(cost_a: Sequence[float], cost_b: Sequence[float], sah: Sequence[float],
                            dir_index: Sequence[int], counts: np.ndarray, level: float = 0.95) -> Dict[str, float]:
    """ratio_a - ratio_b on the same views, pooled as cost / SAH, with a percentile interval from the whole-direction
    draws. dir_index holds 0..n_dirs-1 per view."""
    n_dirs = counts.shape[1]
    d = np.asarray(dir_index, np.int64)
    sah_d = np.bincount(d, weights=np.asarray(sah, np.float64), minlength=n_dirs)
    a_d = np.bincount(d, weights=np.asarray(cost_a, np.float64), minlength=n_dirs)
    b_d = np.bincount(d, weights=np.asarray(cost_b, np.float64), minlength=n_dirs)
    ka = (counts @ a_d) / (counts @ sah_d)
    kb = (counts @ b_d) / (counts @ sah_d)
    diff = ka - kb
    alpha = (1.0 - level) / 2.0
    lo, hi = np.quantile(diff, [alpha, 1.0 - alpha])
    total = float(sah_d.sum())
    ra, rb = float(a_d.sum() / total), float(b_d.sum() / total)
    return {"ratio_a": ra, "ratio_b": rb, "diff": ra - rb, "lower": float(lo), "upper": float(hi),
            "resamples": int(counts.shape[0]), "level": float(level)}


# -- gate rules (plan section 8, option A) -----------------------------------------------------------------

def gap_closed(knn: float, net: float, oracle: float) -> float:
    return (knn - net) / (knn - oracle) if knn > oracle else math.nan


def claim_high_depth(ratio_net: float, ratio_knn: float, ratio_oracle: float, diff_upper: float,
                     gap_min: float = GAP_CLOSED_MIN) -> Dict[str, Any]:
    """The one-mesh claim: the worst-seed network is below the same-data kNN, the paired upper end of
    (network minus kNN) is below 0, and at least gap_min of the kNN-to-oracle gap is closed."""
    gap = gap_closed(ratio_knn, ratio_net, ratio_oracle)
    below = bool(ratio_net < ratio_knn)
    upper = bool(diff_upper < 0.0)
    closed = bool(math.isfinite(gap) and gap >= gap_min)
    return {"ok": below and upper and closed, "below_knn": below, "upper_below_zero": upper,
            "gap_closed": gap, "gap_closed_min": gap_min,
            "threshold_ratio": ratio_knn - gap_min * (ratio_knn - ratio_oracle)}


def no_harm(ratio_net: float, ratio_knn: float, limit: float = NO_HARM_MAX) -> Dict[str, Any]:
    diff = ratio_net - ratio_knn
    return {"ok": bool(diff <= limit), "diff": diff, "limit": limit}


# -- poses (idea 72's poses.csv layout) ------------------------------------------------------------------------

def read_poses(path: Any) -> Dict[str, np.ndarray]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    if not rows:
        raise ValueError(f"{path}: no pose rows")

    def grab(keys: Sequence[str]) -> np.ndarray:
        return np.array([[float(r[k]) for k in keys] for r in rows], np.float64)

    return {"eye": grab(("px", "py", "pz")), "target": grab(("tx", "ty", "tz")), "up": grab(("ux", "uy", "uz")),
            "fovy": grab(("fovy",))[:, 0], "radius": grab(("radius",))[:, 0]}


def write_poses(path: Any, poses: Mapping[str, np.ndarray], note: str) -> None:
    n = len(poses["fovy"])
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(f"# poses={n} {note}\n")
        f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n")
        for i in range(n):
            e, t, u = poses["eye"][i], poses["target"][i], poses["up"][i]
            vals = [*e, *t, *u]
            f.write(f"{i}," + ",".join(f"{v:.17g}" for v in vals)
                    + f",{poses['fovy'][i]:.17g},0,0,{poses['radius'][i]:.17g}\n")


def split_dense_directions(count: int, cap_dirs: Any, known_dirs: Any, min_cap_deg: float, min_gap_deg: float,
                           seed: int, max_tries: int = 200000, max_unit_y: float = 0.7) -> np.ndarray:
    """New view directions on the sphere. Each keeps at least min_cap_deg to every held-out cap direction (so the cap
    stays unseen, at the rig's own minimum separation) and at least min_gap_deg to every known direction and to the
    dense ones already drawn."""
    rng = np.random.default_rng(int(seed))
    cap = unit_rows(cap_dirs)
    known = unit_rows(known_dirs)
    cos_cap = math.cos(math.radians(min_cap_deg))
    cos_gap = math.cos(math.radians(min_gap_deg))
    accepted = np.zeros((0, 3), np.float64)
    tries = 0
    while len(accepted) < count:
        tries += 1
        if tries > max_tries:
            raise RuntimeError(f"could not place {count} dense directions in {max_tries} tries")
        v = rng.normal(size=3)
        v = v / np.linalg.norm(v)
        if v[1] > max_unit_y:          # the cap's own height rule: no dense direction above unit y = 0.7
            continue
        if (cap @ v).max() > cos_cap:
            continue
        if (known @ v).max() > cos_gap:
            continue
        if len(accepted) and (accepted @ v).max() > cos_gap:
            continue
        accepted = np.vstack([accepted, v])
    return accepted


def dense_views(new_dirs: Any, poses: Mapping[str, np.ndarray], dirs_per_shell: int = DIRS_PER_SHELL,
                shells: int = SHELLS, unit_shell: int = UNIT_SHELL) -> Dict[str, np.ndarray]:
    """Dense views in shell-major order (view = shell * n + k), like idea 72's stored poses.

    A new direction takes the target, up vector, field of view and radii of its nearest stored direction, on each
    shell. The rig's own radius rule is not re-derived here (see the README). The key log radius is the same as
    idea 73's: log(radius) minus log(radius on the unit shell of the same direction)."""
    new = unit_rows(new_dirs)
    n = len(new)
    stored = unit_rows(poses["eye"][:dirs_per_shell] - poses["target"][:dirs_per_shell])
    near = nearest_index(new, stored)
    base = poses["radius"][unit_shell * dirs_per_shell + near]
    parts: Dict[str, List[np.ndarray]] = {k: [] for k in ("eye", "target", "up", "fovy", "radius", "direction_id",
                                                          "shell_id")}
    for s in range(shells):
        src = s * dirs_per_shell + near
        r = poses["radius"][src]
        parts["target"].append(poses["target"][src])
        parts["up"].append(poses["up"][src])
        parts["fovy"].append(poses["fovy"][src])
        parts["radius"].append(r)
        parts["eye"].append(poses["target"][src] + r[:, None] * new)
        parts["direction_id"].append(np.arange(n, dtype=np.int64))
        parts["shell_id"].append(np.full(n, s, dtype=np.int64))
    out = {k: np.concatenate(v) for k, v in parts.items()}
    out["key_direction"] = np.tile(new, (shells, 1))
    out["key_log_radius"] = np.log(out["radius"]) - np.log(np.tile(base, shells))
    return out


def split_by_direction(dir_ids: Sequence[int]) -> Tuple[np.ndarray, int]:
    """Dense 0..n-1 index per view for the bootstrap, and the number of distinct directions."""
    uniq, inverse = np.unique(np.asarray(dir_ids, np.int64), return_inverse=True)
    return inverse.astype(np.int64), int(uniq.size)


# -- time shares and the deciding part -----------------------------------------------------------------------

def time_share(pick_us: float, traversal_us: float) -> float:
    """Pick time as a share of one view's traversal time: pick_us / traversal_us. Both in microseconds per view.
    A share of 0.25 means the pick costs a quarter of the traversal it steers."""
    if traversal_us is None or not (traversal_us > 0.0):
        raise ValueError("the traversal time must be positive")
    if pick_us < 0.0:
        raise ValueError("the pick time cannot be negative")
    return float(pick_us) / float(traversal_us)


PICK_TIME_DECIDES = 0.10     # a pick worth at least a tenth of the traversal it steers
PICK_QUALITY_DECIDES = 0.5   # points of ratio to SAH between the picker and the refitted kNN


def decider(gap_points: float, pick_share: Any) -> str:
    """Which part decides the result: 'pick quality' when the picker beats the refitted kNN by at least half a point,
    else 'pick time' when the pick takes at least a tenth of the traversal estimate, else 'neither'."""
    if gap_points is not None and math.isfinite(gap_points) and gap_points >= PICK_QUALITY_DECIDES:
        return "pick quality"
    if pick_share is not None and pick_share >= PICK_TIME_DECIDES:
        return "pick time"
    return "neither"


def decider_sentence(mesh: str, which: str) -> str:
    text = {"pick quality": "pick quality decides the result",
            "pick time": "pick time decides the result",
            "neither": "neither pick quality nor pick time decides the result at this size"}[which]
    return f"{mesh}: {text}."


# -- leak and pin guards (checked before any fit) -----------------------------------------------------------

def check_no_leak(fit: Sequence[int], inner: Sequence[int], cap: Sequence[int]) -> None:
    """No cap row may reach fitting or selection. Fit and inner-cap rows must be disjoint, and neither may contain
    a cap row. Raises ValueError naming the overlap."""
    f = set(int(x) for x in fit)
    i = set(int(x) for x in inner)
    c = set(int(x) for x in cap)
    if f & c:
        raise ValueError(f"{len(f & c)} cap rows are in the fit rows")
    if i & c:
        raise ValueError(f"{len(i & c)} cap rows are in the inner cap")
    if f & i:
        raise ValueError(f"{len(f & i)} inner-cap rows are also fit rows")


def pin_status(pins: Mapping[str, str], digest_of: Any) -> Tuple[List[str], List[str]]:
    """(missing, bad) for pinned files. digest_of(rel) returns the file's sha256, or None when it is absent.
    A changed pin is bad (the flow stops ERROR); an absent file is missing (INCOMPLETE)."""
    missing: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        got = digest_of(rel)
        if got is None:
            missing.append(rel)
        elif got != want:
            bad.append(f"{rel}: sha256 {got}, pinned {want}")
    return missing, bad
