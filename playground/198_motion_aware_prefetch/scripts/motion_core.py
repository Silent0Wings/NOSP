"""
Idea 198 (motion-aware texture prefetch): pure numpy helpers for the count. No file access, no import of another idea: the
flow passes in idea 195's extrapolate_poses and greedy (read by path) where a function needs them. Random draws only inside
split_motion_path (seeded, the same pattern as idea 113's split_camera_path): the abrupt motion kinds.
Plan: .ignore/implementation/plan_198_motion_aware_prefetch.md.

    curved_walk          the smooth kind at speed k: a smooth Catmull-Rom curve through the coarse walk's poses, k views per
                         step (speed 1 is the coarse walk itself)
    split_motion_path    an abrupt walk of one kind at speed k: built at the fine step (no curve smoothing), with its abrupt
                         changes at the fine frames and the shell switches as events
    shell_switch_frames  the frames where the camera changes shell (counted as abrupt; used for the smooth kind too)
    frames_near_events   the frames within a window after an abrupt change
    velocity_guess       the pose of each view guessed from the two poses before it (constant velocity, one step ahead)
    guess_errors         per view: the angle (degrees) and the position (percent of the radius) between the guess and the
                         true pose
    gate_open            per view: True when the guess made for the PREVIOUS view was within the threshold. Causal.
    plans_carry          one plan per view with 113's residency carry: score = 3 * need + 2 * previous plan + coarse weight.
    plans_gated          the gated guess: the guessed need where the gate is open, else the feedback need of view v-1
    arm_rows             one row per motion kind, tier, speed and arm
    oracle_gap_closed    0 for feedback, 1 for the oracle
    gap_share            (stall of the arm - stall of the oracle) / needed bytes
    verdict_by_rule      GO to step 2 or NO second step: per size tier, pooled over the speeds (bytes summed first)
    verdict_by_kind      verdict_by_rule per motion kind; a kind with no rows, or a missing tier, is NO
    kind_summary_line    one summary line per motion kind, naming the failing condition
    summary_lines        the summary report as markdown lines (the flow writes it; tests call it on small results)
    used_seed_set        every path or texture seed an earlier idea used (each base plus the mesh index)
    new_seed_list        the new path seeds and the new texture seeds, one per mesh index
    seeds_in_used       the new seeds that clash with the used ones
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np

GO = "GO to step 2"
NO = "NO second step"
ARMS = ("feedback", "oracle", "guess", "gated_guess")
SMOOTH = "smooth"
ABRUPT_KINDS = ("sudden_turns", "stop_and_go", "reversals")
KINDS = (SMOOTH,) + ABRUPT_KINDS


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _fmt(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if v != v else f"{v:.{nd}f}"


def coarse_weight(mips: int) -> np.ndarray:
    """113's coarse weight: (mips,) float, the coarsest level 1, the finest 1/mips."""
    return (np.arange(int(mips), dtype=np.float64) + 1.0) / float(mips)


def _catmull_rom(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray, t: float) -> np.ndarray:
    """Uniform Catmull-Rom segment from b (t = 0) to c (t = 1), with a and d the neighbours of b and c."""
    return 0.5 * ((2.0 * b) + (-a + c) * t + (2.0 * a - 5.0 * b + 4.0 * c - d) * t * t + (-a + 3.0 * b - 3.0 * c + d) * t ** 3)


def curved_walk(pos: np.ndarray, fwd: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """The smooth kind at speed k. Each segment between two poses of the coarse walk is cut into k views along a Catmull-Rom
    curve through the coarse poses (the neighbours at the ends repeat the end pose). Positions use the curve; forwards use
    the same curve and are normalised. The walk keeps the coarse poses at views i * k. The last pose is appended.
    Length (V-1)*k + 1. Used for the smooth kind only: the abrupt kinds are built at the fine step instead."""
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


def shell_switch_frames(pos: np.ndarray, rig: Sequence[float], radius: float) -> np.ndarray:
    """The frames at which the camera's distance from the rig jumps (a shell switch), sorted. A switch to the same shell is
    not a change and is not counted. No draws: this only reads a walk, so it also counts the smooth kind's switches without
    changing that walk."""
    p = np.asarray(pos, np.float64)
    r = np.linalg.norm(p - np.asarray(rig, np.float64)[None, :], axis=1)
    moved = np.abs(np.diff(r)) > 1e-9 * float(radius)
    return (np.nonzero(moved)[0] + 1).astype(np.int64)


def _turn(h: np.ndarray, u: np.ndarray, angle: float) -> np.ndarray:
    """Turn the tangent heading h by `angle` (radians) about the unit normal u of the shell (h stays tangent). No draws."""
    return h * np.cos(angle) + np.cross(u, h) * np.sin(angle)


def _spaced_pick(order: np.ndarray, count: int, gap: int) -> np.ndarray:
    """The first `count` frames of `order` (a random order, drawn by the caller) that lie at least `gap` frames from each
    other, sorted. Raises when fewer fit. No draws."""
    chosen: List[int] = []
    for c in np.asarray(order, np.int64):
        if all(abs(int(c) - x) >= int(gap) for x in chosen):
            chosen.append(int(c))
            if len(chosen) == int(count):
                break
    if len(chosen) < int(count):
        raise ValueError(f"only {len(chosen)} of {count} frames fit with a gap of {gap}")
    return np.array(sorted(chosen), np.int64)


def split_motion_path(kind: str, seed: int, views: int, rig_centre: Sequence[float], radius: float,
                      cfg: Mapping[str, Any], speed_k: int = 1) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """An abrupt camera walk of one kind at speed k, seeded (the same seed gives the same walk). `views` is the coarse frame
    count (idea 113's score views); the walk at speed k has (views - 1) * k + 1 fine frames.
    The camera stays on a shell around the rig (0.25, 0.5 or 1.0 times the radius). Between abrupt changes it moves like the
    smooth kind (113's split_camera_path): each view turns the camera along its shell by an angle drawn from N(mean, sd) rad,
    divided by k at the fine step (cfg step_law), and it switches shell with probability shell_switch_per_coarse_view / k.
    The heading is a unit tangent of the shell, moved along a geodesic. The abrupt changes are scheduled in COARSE frames
    (the same times at every speed) and placed at the fine frame coarse * k, so a turn is one sharp corner in the fine walk:
      sudden_turns  the heading turns by a sign times a magnitude in cfg turn_deg (at least turn_min_gap coarse frames apart);
      stop_and_go   the camera holds still for stop_frames * k fine frames (zero displacement), stops_per_walk times; on
                    restart the heading turns by a uniform angle in restart_turn_deg with probability restart_turn_prob;
      reversals     the heading flips by 180 degrees, at reversals_per_walk frames (at least reversal_min_gap apart).
    Returns (positions, forwards, events): forwards point at the rig; events are the sorted fine frames of the abrupt changes
    (for stop_and_go: each stop's start and restart) together with the shell switches of the walk. Abrupt changes start at
    coarse frame 2 or later. The smooth kind is not built here (idea 113's split_camera_path builds it)."""
    if kind not in ABRUPT_KINDS:
        raise ValueError(f"{kind!r} is not an abrupt kind; the smooth walk is idea 113's split_camera_path")
    k = int(speed_k)
    if k < 1:
        raise ValueError("speed_k must be at least 1")
    rng = np.random.default_rng(seed)
    V = int(views)
    Vf = (V - 1) * k + 1
    R = float(radius)
    rig = np.asarray(rig_centre, np.float64)
    shells = np.array([0.25, 0.5, 1.0], np.float64) * R
    law = cfg["step_law"]
    mean, sd = float(law["mean_rad"]), float(law["sd_rad"])
    floor = float(law["floor_rad"])
    switch_p = float(law["shell_switch_per_coarse_view"])
    # start: a point on the shell and a heading tangent to it
    u = _unit(rng.normal(size=3))
    h = rng.normal(size=3)
    h = _unit(h - u * float(np.dot(h, u)))
    shell = int(rng.integers(3))
    # the schedule, in coarse frames: drawn before any draw that depends on k, so it is the same at every speed
    jump = np.zeros(Vf, np.float64)
    reverse = np.zeros(Vf, bool)
    stopped = np.zeros(Vf, bool)
    sched: List[int] = []
    if kind == "sudden_turns":
        n = int(cfg["turns_per_walk"])
        frames = _spaced_pick(rng.permutation(np.arange(2, V)), n, int(cfg["turn_min_gap"]))
        signs = rng.choice(np.array([-1.0, 1.0]), size=n)
        mags = rng.uniform(float(cfg["turn_deg"][0]), float(cfg["turn_deg"][1]), size=n)
        for e, sign, mag in zip(frames, signs, mags):
            f = int(e) * k
            jump[f] += np.radians(sign * mag)
            sched.append(f)
    elif kind == "stop_and_go":
        n = int(cfg["stops_per_walk"])
        lo, hi = int(cfg["stop_frames"][0]), int(cfg["stop_frames"][1])
        starts = _spaced_pick(rng.permutation(np.arange(2, V - 2 - hi)), n, hi + 2)
        lengths = rng.integers(lo, hi + 1, size=n)
        turns = rng.random(n) < float(cfg["restart_turn_prob"])
        degs = rng.uniform(float(cfg["restart_turn_deg"][0]), float(cfg["restart_turn_deg"][1]), size=n)
        for s, length, turn, deg in zip(starts, lengths, turns, degs):
            a0 = int(s) * k
            a1 = (int(s) + int(length)) * k  # the stop lasts stop_frames * k fine frames
            stopped[a0:a1] = True
            sched.append(a0)
            if a1 < Vf:
                sched.append(a1)
                if turn:
                    jump[a1] += np.radians(deg)
    else:  # reversals
        frames = _spaced_pick(rng.permutation(np.arange(2, V - 2)), int(cfg["reversals_per_walk"]),
                              int(cfg["reversal_min_gap"]))
        for e in frames:
            f = int(e) * k
            reverse[f] = True
            sched.append(f)
    # the per-view draws at the fine step: the step law divided by k, and the shell switches at the same rate per coarse view
    ang = np.maximum(rng.normal(mean, sd, size=Vf), floor) / float(k)
    switch = rng.random(Vf) < switch_p / float(k)
    new_shell = rng.integers(3, size=Vf)
    pos = np.empty((Vf, 3), np.float64)
    d = float(shells[shell])
    pos[0] = rig + d * u
    for f in range(1, Vf):
        if reverse[f]:
            h = -h
        if jump[f] != 0.0:
            h = _turn(h, u, float(jump[f]))
        if not stopped[f]:
            if switch[f]:
                shell = int(new_shell[f])
                d = float(shells[shell])
            a = float(ang[f])
            u, h = u * np.cos(a) + h * np.sin(a), h * np.cos(a) - u * np.sin(a)  # geodesic step, heading moved along
            u = _unit(u)
            h = _unit(h - u * float(np.dot(h, u)))
        pos[f] = rig + d * u
    fwd = _unit(rig[None, :] - pos)
    events = sorted(set(int(x) for x in sched) | set(int(x) for x in shell_switch_frames(pos, rig, R)))
    return pos, fwd, np.asarray(events, np.int64)


def frames_near_events(views: int, events: Iterable[int], window: int) -> int:
    """How many frames lie within `window` frames after an abrupt change: frame v counts when some event e has
    0 <= v - e < window. An event itself counts. window 1 is the event frames themselves."""
    mask = np.zeros(int(views), bool)
    for e in np.asarray(list(events), np.int64):
        mask[int(e):min(int(e) + int(window), int(views))] = True
    return int(mask.sum())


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
             arms: Sequence[str] = ARMS, kinds: Sequence[str] = (SMOOTH,)) -> List[Dict[str, Any]]:
    """One row per motion kind, tier, speed and arm. Each result has tier, speed, needed_bytes, gate_open_fraction and arms[arm]
    with charged_bytes, stall_bytes, prefetch_bytes; a result without a "kind" is the smooth kind. Bytes are summed over the
    walks of the kind, tier and speed, then the ratios to feedback, the gap closed (oracle_gap_closed) and the gap to the oracle
    (gap_share_of_needed) are taken. A kind, tier and speed with no walks has no row."""
    rows: List[Dict[str, Any]] = []
    for kind in kinds:
        for tier in tiers:
            for speed in speeds:
                sel = [r for r in results.values() if str(r.get("kind", SMOOTH)) == kind and r["tier"] == tier
                       and int(r["speed"]) == int(speed)]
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
                        "kind": kind, "tier": tier, "speed_k": int(speed), "arm": arm, "walks": len(sel),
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
    of at least gap_min and an upload ratio of at most upload_max; a NaN fails. No tiers: NO. The rows passed in are one
    motion kind's (see verdict_by_kind)."""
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


def verdict_by_kind(rows: Sequence[Mapping[str, Any]], gap_min: float, upload_max: float,
                    kinds: Optional[Sequence[str]] = None, tiers: Optional[Sequence[str]] = None) -> Dict[str, Dict[str, Any]]:
    """The count's verdict per motion kind: verdict_by_rule on the rows of each kind (a row without a kind is smooth). Every
    kind in `kinds` gets an entry: a kind with no rows is NO ("no rows"); when `tiers` is given, a tier missing for a kind
    makes that kind NO (listed as missing)."""
    names = list(kinds) if kinds is not None else list(dict.fromkeys(str(r.get("kind", SMOOTH)) for r in rows))
    out: Dict[str, Dict[str, Any]] = {}
    for kind in names:
        sub = [r for r in rows if str(r.get("kind", SMOOTH)) == kind]
        if not sub:
            out[kind] = {"verdict": NO, "failing": ["no rows"], "tiers": {}}
            continue
        v = verdict_by_rule(sub, gap_min, upload_max)
        if tiers is not None:
            missing = [t for t in tiers if t not in v["tiers"]]
            if missing:
                v["verdict"] = NO
                v["failing"] = list(v["failing"]) + [f"missing {t}" for t in missing]
        out[kind] = v
    return out


def kind_summary_line(kind: str, verdict: Mapping[str, Any], gap_min: float, upload_max: float = 1.0) -> str:
    """One summary line for a motion kind: the smallest pooled gap over its tiers (named, with that tier's upload ratio), the
    rule's share, and second step yes only when the kind's verdict is GO. When no, the failing condition is named: a gap below
    the rule's share, or uploads above the rule's ratio of feedback's (per tier)."""
    tiers = verdict.get("tiers", {})
    if not tiers:
        return f"- {kind}: no rows; second step no"

    def key(t: str) -> float:
        g = float(tiers[t]["pooled_gap_share"])
        return float("-inf") if g != g else g

    worst = min(tiers, key=key)
    gap = float(tiers[worst]["pooled_gap_share"])
    up_worst = float(tiers[worst]["pooled_upload_ratio"])
    gap_txt = "n/a" if gap != gap else f"{100.0 * gap:.1f} %"
    up_txt = "n/a" if up_worst != up_worst else f"{up_worst:.2f}"
    yes = verdict.get("verdict") == GO
    line = (f"- {kind}: gap {gap_txt} (smallest tier {worst}, uploads {up_txt} times feedback's), rule asks "
            f"{100.0 * float(gap_min):g} %: second step {'yes' if yes else 'no'}")
    if not yes:
        gap_fail = [t for t in tiers if not float(tiers[t]["pooled_gap_share"]) >= float(gap_min)]
        up_fail = [t for t in tiers if not float(tiers[t]["pooled_upload_ratio"]) <= float(upload_max)]
        reasons = []
        if gap_fail:
            reasons.append(f"gap below {100.0 * float(gap_min):g} % in " + ", ".join(gap_fail))
        if up_fail:
            reasons.append(f"uploads above {float(upload_max):g} times feedback's in " + ", ".join(up_fail))
        missing = [f for f in verdict.get("failing", []) if str(f).startswith("missing ")]
        if missing:
            reasons.append("; ".join(missing))
        if reasons:
            line += " (fails: " + "; ".join(reasons) + ")"
    return line


def _row(rows: Sequence[Mapping[str, Any]], kind: str, arm: str, tier: str, speed: int) -> Optional[Mapping[str, Any]]:
    return next((r for r in rows if r["kind"] == kind and r["arm"] == arm and r["tier"] == tier
                 and int(r["speed_k"]) == int(speed)), None)


def _cell(row: Optional[Mapping[str, Any]], field: str, scale: float = 1.0, nd: int = 3) -> str:
    if row is None:
        return "n/a"
    return _fmt(float(row[field]) * scale, nd)


def summary_lines(*, head: str, gate_text: str, declared: str, kinds: Sequence[str], tiers: Sequence[str],
                  speeds: Sequence[int], rows: Sequence[Mapping[str, Any]], guess_rows: Sequence[Mapping[str, str]],
                  abrupt_rows: Sequence[Mapping[str, str]], left_out: Sequence[Mapping[str, Any]], dropped: Sequence[str],
                  times: Mapping[str, Mapping[str, float]], secs: Mapping[str, float], window: int, gap_min: float,
                  upload_max: float, arms: Sequence[str] = ARMS) -> Tuple[List[str], Dict[str, Dict[str, Any]]]:
    """The summary report as markdown lines, and the verdict per kind. Pure: the flow passes its rows and tables in, and
    tests pass small hand-made ones. A kind or tier without rows is shown as n/a and its verdict is NO."""
    verdicts = verdict_by_kind(rows, gap_min, upload_max, kinds, tiers)
    lines: List[str] = [f"# {head}", "", f"gate: {gate_text}", "", declared, "", "## Verdict lines, per motion kind", ""]
    lines.append(f"Rule (config count_rule), applied to each motion kind on its own: in every tier, pooled over the speeds, the "
                 f"gated guess's gap to the oracle is at least {100.0 * gap_min:g} % of the needed bytes, and its upload bytes "
                 f"are at most {upload_max:g} times feedback's. Each kind gets its own line; there is no single line across "
                 "kinds. A kind with no walks in some tier is NO.")
    lines.append("")
    for kind in kinds:
        lines.append(kind_summary_line(kind, verdicts[kind], gap_min, upload_max))
    lines += ["", "## The rule per tier, pooled over the speeds", "",
              "| kind | tier | pooled gap to oracle (% of needed bytes) | pooled upload / feedback | pass |", "|---|---|---:|---:|---|"]
    for kind in kinds:
        for t in tiers:
            tv = verdicts[kind]["tiers"].get(t)
            if tv is None:
                lines.append(f"| {kind} | {t} | n/a | n/a | no |")
            else:
                lines.append(f"| {kind} | {t} | {_fmt(100.0 * tv['pooled_gap_share'], 2)} | "
                             f"{_fmt(tv['pooled_upload_ratio'])} | {'yes' if tv['pass'] else 'no'} |")
    lines += ["", "## The rule per speed (the same test at one speed, for the reader; the pooled rule above decides)", "",
              "| kind | tier | speed k | gap to oracle (% of needed) | upload / feedback | passes at this speed |",
              "|---|---|---:|---:|---:|---|"]
    for kind in kinds:
        for t in tiers:
            for k in speeds:
                g = _row(rows, kind, "gated_guess", t, k)
                if g is None:
                    lines.append(f"| {kind} | {t} | {k} | n/a | n/a | no rows |")
                    continue
                ok = float(g["gap_share_of_needed"]) >= gap_min and float(g["bytes_ratio"]) <= upload_max
                lines.append(f"| {kind} | {t} | {k} | {_cell(g, 'gap_share_of_needed', 100.0, 2)} | "
                             f"{_cell(g, 'bytes_ratio')} | {'yes' if ok else 'no'} |")
    lines += ["", "## How much of each walk is abrupt (coarse walk, speed 1)", "",
              f"Window {window}: frame v is counted when some abrupt change e (scheduled turns, reversals, stop starts and "
              f"restarts, and every shell switch, for every kind including smooth) satisfies 0 <= v - e < {window}. Window 1 is "
              "the event frames themselves: the frames where the one-step guess is most likely wrong. Means over the meshes "
              "and texture seeds.", "",
              "| kind | tier | frames per walk | abrupt changes per walk | frames within window | share | frames within 1 | share |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for kind in kinds:
        for t in tiers:
            sel = [r for r in abrupt_rows if r["kind"] == kind and r["tier"] == t]
            if not sel:
                lines.append(f"| {kind} | {t} | n/a | n/a | n/a | n/a | n/a | n/a |")
                continue
            frames = float(np.mean([float(r["frames"]) for r in sel]))
            events = float(np.mean([float(r["abrupt_events"]) for r in sel]))
            near = float(np.mean([float(r["frames_within_window"]) for r in sel]))
            near1 = float(np.mean([float(r["frames_within_1"]) for r in sel]))
            lines.append(f"| {kind} | {t} | {_fmt(frames, 1)} | {_fmt(events, 1)} | {_fmt(near, 1)} | "
                         f"{_fmt(near / max(frames, 1.0), 3)} | {_fmt(near1, 1)} | {_fmt(near1 / max(frames, 1.0), 3)} |")
    lines += ["", "## Walks left out for a non-binding budget", "",
              "A walk left out at any speed is dropped from all speeds of its kind, so every speed compares the same walks. "
              f"Walks dropped in all: {len(dropped)}" + (": " + ", ".join(dropped) if dropped else "") + ".",
              "", "| kind | tier | speed k | walks left out at this speed | names |", "|---|---|---:|---:|---|"]
    for kind in kinds:
        for t in tiers:
            for k in speeds:
                names = [x["walk"] for x in left_out if x["tier"] == t and int(x["speed"]) == k and x["kind"] == kind]
                lines.append(f"| {kind} | {t} | {k} | {len(names)} | {', '.join(names) if names else '-'} |")
    lines.append("")
    for kind in kinds:
        lines += [f"## Motion kind: {kind}", "",
                  "### Guess error and the gate (median over meshes; views from the first scored view)", "",
                  "The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open "
                  "gate does not by itself keep a plan fixed.", "",
                  "| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | "
                  "guess error (deg, p95) | guess error (% of radius, median) | gate open share |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for t in tiers:
            for k in speeds:
                vals = [g for g in guess_rows if g["kind"] == kind and g["tier"] == t and int(g["speed_k"]) == k]

                def med(field: str) -> str:
                    return _fmt(float(np.median([float(g[field]) for g in vals]))) if vals else "n/a"

                lines.append(f"| {t} | {k} | {med('turn_deg_median')} | {med('move_pct_radius_median')} | "
                             f"{med('guess_err_deg_median')} | {med('guess_err_deg_p95')} | "
                             f"{med('guess_err_pos_pct_median')} | "
                             f"{_cell(_row(rows, kind, 'gated_guess', t, k), 'gate_open_fraction')} |")
        lines += ["", "### Bytes beside stalls (ratio to feedback; the loss beside the gain)", "",
                  "| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | "
                  "oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | "
                  "gap closed by gated (0 fb, 1 oracle) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for t in tiers:
            for k in speeds:
                g = _row(rows, kind, "gated_guess", t, k)
                gu = _row(rows, kind, "guess", t, k)
                o = _row(rows, kind, "oracle", t, k)
                f = _row(rows, kind, "feedback", t, k)
                lines.append(f"| {t} | {k} | {_cell(gu, 'bytes_ratio')} | {_cell(gu, 'stall_ratio')} | "
                             f"{_cell(g, 'bytes_ratio')} | {_cell(g, 'stall_ratio')} | {_cell(o, 'bytes_ratio')} | "
                             f"{_cell(o, 'stall_ratio')} | {_cell(f, 'gap_share_of_needed', 100.0, 2)} | "
                             f"{_cell(g, 'gap_share_of_needed', 100.0, 2)} | {_cell(g, 'oracle_gap_closed')} |")
        lines += ["", "### Absolute bytes per arm (MB, summed over the walks of the tier and speed)", "",
                  "| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |", "|---|---:|---|---:|---:|---:|---:|"]
        for t in tiers:
            for k in speeds:
                for arm in arms:
                    r = _row(rows, kind, arm, t, k)
                    lines.append(f"| {t} | {k} | {arm} | {_cell(r, 'charged_MB', 1.0, 2)} | {_cell(r, 'stall_MB', 1.0, 2)} | "
                                 f"{_cell(r, 'prefetch_MB', 1.0, 2)} | {_cell(r, 'needed_MB', 1.0, 2)} |")
        lines.append("")
    lines += ["## Room in time: idea 196's recorded per-view times (microseconds per view)", "",
              "| tier | stall time, feedback_fast | network part (feature + forward), learned | network part / stall |",
              "|---|---:|---:|---:|"]
    for t in tiers:
        tt = times[t]
        lines.append(f"| {t} | {_fmt(tt['stall_us'], 2)} | {_fmt(tt['net_us'], 2)} | "
                     f"{_fmt(tt['net_us'] / max(tt['stall_us'], 1e-12), 2)} |")
    lines.append("")
    for t in tiers:
        tt = times[t]
        ratio = tt["net_us"] / max(tt["stall_us"], 1e-12)
        lines.append(f"- {t}: the network part is {ratio:.2f} times the stall time per view "
                     f"({tt['net_us']:.2f} us against {tt['stall_us']:.2f} us, idea 196's recorded times). Time is shown, "
                     "not measured here.")
    lines += ["", "## Elapsed seconds per stage", "", "Read from the run's state.json (a resumed stage keeps the seconds of "
              "the run that made it):", ""]
    lines += [f"- {n}: {s} s" for n, s in secs.items()] or ["- none recorded"]
    lines += ["", "## What this does not say", "",
              "- Bytes, stalls and recorded per-view times only. No frame time is measured (the timed step is not built).",
              "- How the walks are made: smooth is idea 113's coarse walk (split_camera_path), with its speeds 2 to 16 as Catmull-Rom "
              "curves through the coarse poses. The abrupt kinds are seeded walks built at each speed's fine step: between "
              "changes they move like the smooth kind (the same step law, divided by k); an abrupt change is one sharp corner "
              "at its fine frame, not smoothed by a curve.",
              "- The velocity guess is one step ahead with constant velocity; no learned model is in this count.",
              "- The gate threshold (2 degrees) is a stand-in choice fixed before the count, not tuned.",
              "- The oracle is idea 187's oracle rule (true need, the same greedy step and budget), not an optimal plan, so a "
              "gap can be negative.",
              "- The abrupt kinds are synthetic, not recorded camera motion.",
              "- A valid count is never a win.", ""]
    return lines, verdicts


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
    """The new path seeds of the smooth kind (score_base plus the mesh index) and the new texture seeds (each count seed plus
    the mesh index). The abrupt kinds' path seeds are listed by the flow from its kind_seed_bases."""
    n = int(n_meshes)
    path = [int(score_base) + i for i in range(n)]
    tex = [int(c) + i for c in count_seeds for i in range(n)]
    return path, tex


def seeds_in_used(seeds: Iterable[int], used: Set[int]) -> List[int]:
    """The seeds that are in the used set, sorted."""
    return sorted(int(s) for s in seeds if int(s) in used)
