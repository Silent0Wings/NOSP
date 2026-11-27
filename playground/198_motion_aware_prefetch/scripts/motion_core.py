"""
Idea 198 (motion-aware texture prefetch): pure numpy helpers for the count. No file access, no random numbers, no import of
another idea: the flow passes in idea 195's extrapolate_poses and greedy (read by path) where a function needs them.
Plan: .ignore/implementation/plan_198_motion_aware_prefetch.md.

    curved_walk        the walk of one speed k: a smooth Catmull-Rom curve through the coarse walk's poses, k views per step
                       (speed 1 is the coarse walk itself; the flow uses it directly)
    velocity_guess     the pose of each view guessed from the two poses before it (constant velocity, one step ahead)
    guess_errors       per view: the angle (degrees) and the position (percent of the radius) between the guess and the
                       true pose
    gate_open          per view: True when the guess made for the PREVIOUS view was within the threshold. Causal: view v
                       uses only poses up to v-1.
    plans_carry        one plan per view with 113's residency carry: score = 3 * need + 2 * previous plan + coarse weight.
                       Fed the true need it is idea 187's oracle rule; fed the guessed need it is the guess arm.
    plans_gated        the gated guess: the guessed need where the gate is open, else the feedback need of view v-1
    arm_rows           one row per tier, speed and arm: bytes summed over the walks, ratios to feedback, the gap closed
    oracle_gap_closed  0 for feedback, 1 for the oracle
    gap_share          (stall of the arm - stall of the oracle) / needed bytes: the room a learned model could take
    verdict_by_rule    GO to step 2 or NO second step: per size tier, pooled over the speeds (bytes summed first)
    used_seed_set      every path or texture seed an earlier idea used (each base plus the mesh index)
    new_seed_list      the new path seeds and the new texture seeds, one per mesh index
    seeds_in_used      the new seeds that clash with the used ones
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Mapping, Sequence, Set, Tuple

import numpy as np

GO = "GO to step 2"
NO = "NO second step"
ARMS = ("feedback", "oracle", "guess", "gated_guess")


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def coarse_weight(mips: int) -> np.ndarray:
    """113's coarse weight: (mips,) float, the coarsest level 1, the finest 1/mips."""
    return (np.arange(int(mips), dtype=np.float64) + 1.0) / float(mips)


def _catmull_rom(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray, t: float) -> np.ndarray:
    """Uniform Catmull-Rom segment from b (t = 0) to c (t = 1), with a and d the neighbours of b and c."""
    return 0.5 * ((2.0 * b) + (-a + c) * t + (2.0 * a - 5.0 * b + 4.0 * c - d) * t * t + (-a + 3.0 * b - 3.0 * c + d) * t ** 3)


def curved_walk(pos: np.ndarray, fwd: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """The walk of one speed k. Each segment between two poses of the coarse walk is cut into k views along a Catmull-Rom
    curve through the coarse poses (the neighbours at the ends repeat the end pose). Positions use the curve; forwards use
    the same curve and are normalised. View j of segment i is at t = j / k, so the camera moves 1/k of a coarse step per
    view on average, and the walk keeps the coarse poses at views i * k. The last pose is appended. Length (V-1)*k + 1.
    Not a straight cut: the steps change direction smoothly, so a constant-velocity guess is not exact."""
    k = int(k)
    if k < 1:
        raise ValueError("k must be at least 1")
    p = np.asarray(pos, np.float64)
    f = np.asarray(fwd, np.float64)
    V = int(p.shape[0])
    if V < 2 or k == 1:
        return p.copy(), _unit(f)
    P: List[np.ndarray] = []
    F: List[np.ndarray] = []
    for i in range(V - 1):
        i0, i1, i2, i3 = max(i - 1, 0), i, i + 1, min(i + 2, V - 1)
        for j in range(k):
            t = j / float(k)
            P.append(_catmull_rom(p[i0], p[i1], p[i2], p[i3], t))
            F.append(_catmull_rom(f[i0], f[i1], f[i2], f[i3], t))
    P.append(p[-1])
    F.append(f[-1])
    return np.asarray(P, np.float64), _unit(np.asarray(F, np.float64))


def velocity_guess(pos: np.ndarray, fwd: np.ndarray, extrapolate: Callable[..., Tuple[np.ndarray, np.ndarray]]
                   ) -> Tuple[np.ndarray, np.ndarray]:
    """The guessed pose of every view v, made from the poses v-2 and v-1 (one step ahead). `extrapolate(pos2, fwd2, k)` is
    idea 195's extrapolate_poses (passed in by the flow, k = 1). View 0 has no history and view 1 has one pose, so both
    guess the last pose seen (view 0: its own pose). Returns (positions, forwards), both (views, 3)."""
    p = np.asarray(pos, np.float64)
    f = np.asarray(fwd, np.float64)
    V = int(p.shape[0])
    p_hat = np.empty((V, 3), np.float64)
    f_hat = np.empty((V, 3), np.float64)
    for v in range(V):
        if v < 2:
            src = max(v - 1, 0)
            p_hat[v] = p[src]
            f_hat[v] = f[src]
            continue
        out_p, out_f = extrapolate(p[v - 2:v], f[v - 2:v], 1)
        p_hat[v] = np.asarray(out_p, np.float64)[0]
        f_hat[v] = np.asarray(out_f, np.float64)[0]
    return p_hat, _unit(f_hat)


def guess_errors(pos: np.ndarray, fwd: np.ndarray, p_hat: np.ndarray, f_hat: np.ndarray, radius: float
                 ) -> Dict[str, np.ndarray]:
    """Per view: "deg" the angle between the guessed and the true forward (degrees), "pct" the distance between the guessed
    and the true position as a percent of the scene radius."""
    if float(radius) <= 0.0:
        raise ValueError("radius must be positive")
    p = np.asarray(pos, np.float64)
    cos_ang = np.clip(np.sum(_unit(fwd) * _unit(f_hat), axis=1), -1.0, 1.0)
    deg = np.degrees(np.arccos(cos_ang))
    pct = np.linalg.norm(np.asarray(p_hat, np.float64) - p, axis=1) / float(radius) * 100.0
    return {"deg": deg, "pct": pct}


def gate_open(err_deg: np.ndarray, threshold_deg: float) -> np.ndarray:
    """(views,) bool. View v is open when the guess made for view v-1 was within threshold_deg of the true forward of
    view v-1 (the previous view's angle error only). View 0 is closed. A NaN error closes the gate."""
    e = np.asarray(err_deg, np.float64)
    g = np.zeros(e.shape[0], bool)
    g[1:] = e[:-1] < float(threshold_deg)
    return g


def plans_carry(need_rows: np.ndarray, first: int, budget: float, tb: Mapping[str, Any],
                greedy: Callable[..., np.ndarray]) -> np.ndarray:
    """(views, textures * mips) bool. Plan of view v from the need rows of view v, the plan of view v-1 (the residency
    carry) and the coarse weight, as 113's rule. Views before `first` keep nothing. `greedy` is idea 195's greedy
    (score, budget, tb), passed in by the flow."""
    n = np.asarray(need_rows, bool)
    V, E = n.shape
    cw = np.tile(coarse_weight(int(tb["M"])), int(tb["T"]))
    out = np.zeros((V, E), bool)
    prev = np.zeros(E, bool)
    for v in range(int(first), V):
        score = 3.0 * n[v] + 2.0 * prev + cw
        out[v] = greedy(score, budget, tb)
        prev = out[v]
    return out


def plans_gated(need_true: np.ndarray, need_hat: np.ndarray, gate: np.ndarray, first: int, budget: float,
                tb: Mapping[str, Any], greedy: Callable[..., np.ndarray]) -> np.ndarray:
    """(views, textures * mips) bool. The gated guess: where the gate of view v is open, the score uses the guessed need of
    view v; where it is closed, the score is 113's feedback score (the need of view v-1), so the arm falls back to feedback.
    The residency carry is the same as in plans_carry."""
    t = np.asarray(need_true, bool)
    h = np.asarray(need_hat, bool)
    g = np.asarray(gate, bool)
    V, E = t.shape
    cw = np.tile(coarse_weight(int(tb["M"])), int(tb["T"]))
    out = np.zeros((V, E), bool)
    prev = np.zeros(E, bool)
    for v in range(int(first), V):
        src = h[v] if g[v] else t[v - 1]
        score = 3.0 * src + 2.0 * prev + cw
        out[v] = greedy(score, budget, tb)
        prev = out[v]
    return out


def _ratio(x: float, y: float) -> float:
    return float(x) / float(y) if float(y) > 0 else float("nan")


def oracle_gap_closed(stall_feedback: float, stall_arm: float, stall_oracle: float) -> float:
    """Share of the feedback-to-oracle stall gap that the arm closes: 0 for feedback, 1 for the oracle. NaN when the oracle
    does not beat feedback (no gap to close)."""
    den = float(stall_feedback) - float(stall_oracle)
    if den <= 0.0:
        return float("nan")
    return (float(stall_feedback) - float(stall_arm)) / den


def gap_share(stall_arm: float, stall_oracle: float, needed_bytes: float) -> float:
    """(stall of the arm - stall of the oracle) / needed bytes. Negative when the arm beats 187's oracle rule (the oracle is
    not an optimal plan). NaN when there are no needed bytes."""
    if float(needed_bytes) <= 0.0:
        return float("nan")
    return (float(stall_arm) - float(stall_oracle)) / float(needed_bytes)


def arm_rows(results: Mapping[str, Mapping[str, Any]], tiers: Sequence[str], speeds: Sequence[int],
             arms: Sequence[str] = ARMS) -> List[Dict[str, Any]]:
    """One row per tier, speed and arm. Each result has tier, speed, needed_bytes, gate_open_fraction and arms[arm] with
    charged_bytes, stall_bytes, prefetch_bytes. Bytes are summed over the walks of the tier and speed, then the ratios to
    feedback, the gap closed (oracle_gap_closed) and the gap to the oracle (gap_share_of_needed) are taken. verdict_by_rule
    reads tier, arm, stall_MB, charged_MB and needed_MB of these same rows (pooled over the speeds)."""
    rows: List[Dict[str, Any]] = []
    for tier in tiers:
        for speed in speeds:
            sel = [r for r in results.values() if r["tier"] == tier and int(r["speed"]) == int(speed)]
            if not sel:
                continue
            tot = {arm: {"charged": 0.0, "stall": 0.0, "prefetch": 0.0} for arm in arms}
            needed = 0.0
            gate_sum = 0.0
            for r in sel:
                needed += float(r["needed_bytes"])
                gate_sum += float(r["gate_open_fraction"])
                for arm in arms:
                    a = r["arms"][arm]
                    tot[arm]["charged"] += float(a["charged_bytes"])
                    tot[arm]["stall"] += float(a["stall_bytes"])
                    tot[arm]["prefetch"] += float(a["prefetch_bytes"])
            fb, orc = tot["feedback"], tot["oracle"]
            for arm in arms:
                t = tot[arm]
                rows.append({
                    "tier": tier, "speed_k": int(speed), "arm": arm, "walks": len(sel),
                    "charged_MB": t["charged"] / 1e6, "stall_MB": t["stall"] / 1e6, "prefetch_MB": t["prefetch"] / 1e6,
                    "needed_MB": needed / 1e6,
                    "bytes_ratio": _ratio(t["charged"], fb["charged"]), "stall_ratio": _ratio(t["stall"], fb["stall"]),
                    "oracle_gap_closed": oracle_gap_closed(fb["stall"], t["stall"], orc["stall"]),
                    "gap_share_of_needed": gap_share(t["stall"], orc["stall"], needed),
                    "gate_open_fraction": (gate_sum / len(sel)) if arm == "gated_guess" else ""})
    return rows


def verdict_by_rule(rows: Sequence[Mapping[str, Any]], gap_min: float, upload_max: float) -> Dict[str, Any]:
    """The count's verdict, read per size tier and pooled over the speeds: bytes are summed over the speeds first, then the
    shares are taken. For each tier: the gated guess's gap to the oracle (stall_MB of gated_guess minus stall_MB of oracle,
    over needed_MB) and its upload bytes (charged_MB) over feedback's charged_MB. GO to step 2 only when every tier has a gap
    of at least gap_min and an upload ratio of at most upload_max; a NaN fails. No tiers: NO. Per-speed rows are not used
    here (the summary reports them)."""
    tiers: Dict[str, Dict[str, float]] = {}
    for r in rows:
        t = tiers.setdefault(str(r["tier"]), {"needed": 0.0, "stall_g": 0.0, "stall_o": 0.0, "charged_g": 0.0,
                                              "charged_f": 0.0})
        if r["arm"] == "feedback":
            t["needed"] += float(r["needed_MB"])
            t["charged_f"] += float(r["charged_MB"])
        elif r["arm"] == "gated_guess":
            t["stall_g"] += float(r["stall_MB"])
            t["charged_g"] += float(r["charged_MB"])
        elif r["arm"] == "oracle":
            t["stall_o"] += float(r["stall_MB"])
    if not tiers:
        return {"verdict": NO, "failing": ["no rows"], "tiers": {}}
    report: Dict[str, Dict[str, Any]] = {}
    failing: List[str] = []
    for name, t in tiers.items():
        gap = gap_share(t["stall_g"], t["stall_o"], t["needed"])
        up = _ratio(t["charged_g"], t["charged_f"])
        ok = (gap >= float(gap_min)) and (up <= float(upload_max))
        report[name] = {"pooled_gap_share": gap, "pooled_upload_ratio": up, "pass": bool(ok)}
        if not ok:
            failing.append(name)
    return {"verdict": GO if not failing else NO, "failing": failing, "tiers": report}


def used_seed_set(used_map: Mapping[str, Mapping[str, Any]]) -> Set[int]:
    """Every seed an earlier idea used: each base seed plus the mesh index 0 .. mesh_index_max."""
    used: Set[int] = set()
    for name, spec in used_map.items():
        if str(name).startswith("_") or not isinstance(spec, Mapping):
            continue  # a comment entry, not an idea
        top = int(spec["mesh_index_max"])
        for base in spec["bases"]:
            for i in range(top + 1):
                used.add(int(base) + i)
    return used


def new_seed_list(score_base: int, count_seeds: Iterable[int], n_meshes: int) -> Tuple[List[int], List[int]]:
    """The new path seeds (score_base plus the mesh index) and the new texture seeds (each count seed plus the mesh index)."""
    n = int(n_meshes)
    path = [int(score_base) + i for i in range(n)]
    tex = [int(c) + i for c in count_seeds for i in range(n)]
    return path, tex


def seeds_in_used(seeds: Iterable[int], used: Set[int]) -> List[int]:
    """The seeds that are in the used set, sorted."""
    return sorted(int(s) for s in seeds if int(s) in used)
