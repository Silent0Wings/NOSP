"""
Idea 100's opt-in adaptive stop (owner decision 61 item 6): the Python side of the tool's --adaptive mode
(cpp/src/x100_adaptive.hpp). Numbers in, numbers out; numpy only, no import of another idea.

The draw keeps N = 512 draws per timer query and the maximum of timed rounds; with config "adaptive": true the tool
times the views in passes (adaptive_min_rounds timed rounds, then + adaptive_step, up to the maximum) and stops a mesh
early once BOTH (a) its A/A control's bootstrap CI half-width is at most the gate's limit and (b) the worst seed's
ratio over the denominator arm has a CI entirely below 1 - margin or above 1 + margin. The statistic is the score
stage's on one mesh (idea 93's pooled_core: per-view medians summed into the shared direction ids, ratio of sums,
percentile CI over the score stage's own resamples of whole directions).

    schedule            the passes' cumulative timed-round targets (as AdaptiveSchedule)
    worst_ratio_ci      the worst-of-arms ratio of direction sums and its percentile CI (as WorstRatioCi)
    decide              the stopping rule after one pass (as AdaptiveDecide)
    simulate            the rule run over synthetic per-round samples: the rounds a mesh would use
    write_inputs        the --adaptive-boot and --adaptive-dirs files the tool reads
    tool_arguments      the tool's --adaptive flags from idea 100's config
    header_record       rounds_used and the tool's last decision, read from the draw CSV header
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

CONFIG_KEYS = ("adaptive", "adaptive_min_rounds", "adaptive_step", "adaptive_margin")


def schedule(min_rounds: int, step: int, max_rounds: int) -> List[int]:
    """[min(min_rounds, max_rounds), + step, ..., max_rounds]; step 0 reads as 1; [] for max_rounds 0."""
    max_rounds = int(max_rounds)
    if max_rounds <= 0:
        return []
    step = max(1, int(step))
    t = max(1, min(int(min_rounds), max_rounds))
    out = [t]
    while t < max_rounds:
        t = t + step if max_rounds - t > step else max_rounds
        out.append(t)
    return out


def direction_positions(directions: Sequence[int], ids: Sequence[int]) -> np.ndarray:
    """Each view's position in the sorted shared direction ids. ValueError when a view's direction is not an id or an
    id has no view (the score stage's direction_sums refuses both too)."""
    ids = np.asarray(ids, np.int64)
    dirs = np.asarray(directions, np.int64)
    pos = np.searchsorted(ids, dirs)
    if (pos >= ids.size).any() or (ids[np.minimum(pos, ids.size - 1)] != dirs).any():
        raise ValueError("a view's direction is not one of the shared direction ids")
    if np.setdiff1d(ids, dirs).size:
        raise ValueError("a shared direction id has no view on this mesh")
    return pos.astype(np.int64)


def worst_ratio_ci(num: Sequence[Sequence[float]], den: Sequence[float], dir_pos: Sequence[int], directions: int,
                   draws: np.ndarray, level: float) -> Dict[str, float]:
    """The largest sum(num_k) / sum(den) over the arms k, with its percentile CI over `draws` (resamples, directions)
    of whole directions. NaN everywhere when a value is not finite or the denominator sum is not positive."""
    nan = float("nan")
    bad = {"point": nan, "lower": nan, "upper": nan, "half_width": nan}
    d = np.asarray(den, np.float64)
    nums = [np.asarray(n, np.float64) for n in num]
    if not nums or any(n.shape != d.shape for n in nums):
        return bad
    if not (np.isfinite(d).all() and all(np.isfinite(n).all() for n in nums)):
        return bad
    pos = np.asarray(dir_pos, np.int64)
    d_s = np.bincount(pos, d, int(directions))
    n_s = [np.bincount(pos, n, int(directions)) for n in nums]
    if not d_s.sum() > 0.0:
        return bad
    draws = np.asarray(draws)
    point = max(float(n.sum() / d_s.sum()) for n in n_s)
    d_res = d_s[draws].sum(axis=1)
    res = np.max([n[draws].sum(axis=1) / d_res for n in n_s], axis=0)
    tail = 100.0 * (1.0 - float(level)) / 2.0
    lower, upper = np.percentile(res, [tail, 100.0 - tail])
    return {"point": point, "lower": float(lower), "upper": float(upper), "half_width": 0.5 * float(upper - lower)}


def decide(medians: Mapping[str, Sequence[float]], num_arms: Sequence[str], den_arm: str, dir_pos: Sequence[int],
           directions: int, draws: np.ndarray, level: float, aa_half_width_max: float, margin: float, rounds: int,
           min_rounds: int) -> Dict[str, Any]:
    """The rule after a pass: `medians[arm]` is each view's median ns per draw so far (full, full_b and the arms).
    stop = rounds >= min_rounds and A/A half-width <= aa_half_width_max and the ratio CI clears 1 by `margin`."""
    aa = worst_ratio_ci([medians["full_b"]], medians["full"], dir_pos, directions, draws, level)
    ratio = worst_ratio_ci([medians[a] for a in num_arms], medians[den_arm], dir_pos, directions, draws, level)
    aa_ok = bool(np.isfinite(aa["half_width"]) and aa["half_width"] <= float(aa_half_width_max))
    clear = bool(np.isfinite(ratio["lower"]) and np.isfinite(ratio["upper"])
                 and (ratio["upper"] < 1.0 - float(margin) or ratio["lower"] > 1.0 + float(margin)))
    return {"stop": bool(int(rounds) >= int(min_rounds) and aa_ok and clear), "aa_ok": aa_ok, "ratio_clear": clear,
            "aa": aa, "ratio": ratio, "rounds": int(rounds)}


def simulate(rounds: Mapping[str, np.ndarray], num_arms: Sequence[str], den_arm: str, dir_pos: Sequence[int],
             directions: int, draws: np.ndarray, level: float, aa_half_width_max: float, margin: float,
             min_rounds: int, step: int, max_rounds: int) -> Dict[str, Any]:
    """The tool's pass loop over synthetic samples: `rounds[arm]` is (views, max_rounds) timed samples in round order.
    After each pass the medians are over the first t rounds of every view. Returns rounds_used, stopped_early, passes
    and the last decision."""
    last: Dict[str, Any] = {}
    plan = schedule(min_rounds, step, max_rounds)
    for i, t in enumerate(plan, start=1):
        medians = {arm: np.median(np.asarray(x, np.float64)[:, :t], axis=1) for arm, x in rounds.items()}
        last = decide(medians, num_arms, den_arm, dir_pos, directions, draws, level, aa_half_width_max, margin, t,
                      min_rounds)
        if last["stop"]:
            return {"rounds_used": t, "stopped_early": t < int(max_rounds), "passes": i, "decision": last}
    return {"rounds_used": plan[-1] if plan else 0, "stopped_early": False, "passes": len(plan), "decision": last}


def write_inputs(folder: Path, dir_pos: Sequence[int], draws: np.ndarray) -> Dict[str, Path]:
    """The tool's --adaptive-boot (int32 resamples, int32 directions, then the draws, little-endian) and --adaptive-dirs
    (one direction position per view row, in --view-rows order) files."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    d = np.asarray(draws, np.int64)
    if d.ndim != 2 or d.size == 0 or d.min() < 0 or d.max() >= d.shape[1]:
        raise ValueError(f"draws must be a (resamples, directions) array of positions, got {d.shape}")
    boot = folder / "adaptive_boot.bin"
    head = np.asarray([d.shape[0], d.shape[1]], "<i4")
    boot.write_bytes(head.tobytes() + d.astype("<i4").tobytes())
    dirs = folder / "adaptive_dirs.txt"
    dirs.write_text("".join(f"{int(p)}\n" for p in dir_pos), encoding="utf-8")
    return {"boot": boot, "dirs": dirs}


def tool_arguments(cfg: Mapping[str, Any], files: Mapping[str, Path], num_arms: Sequence[str],
                   den_arm: str) -> List[str]:
    """The tool's --adaptive flags from idea 100's config (adaptive_min_rounds, adaptive_step, adaptive_margin, and
    the gate's aa_half_width_max)."""
    return ["--adaptive", "--adaptive-min-rounds", str(int(cfg["adaptive_min_rounds"])),
            "--adaptive-step", str(int(cfg["adaptive_step"])),
            "--adaptive-boot", str(files["boot"]), "--adaptive-dirs", str(files["dirs"]),
            "--adaptive-num", ",".join(num_arms), "--adaptive-den", den_arm,
            "--adaptive-aa-half-width", f"{float(cfg['aa_half_width_max']):.9g}",
            "--adaptive-margin", f"{float(cfg['adaptive_margin']):.9g}"]


def header_record(header: Mapping[str, str], max_rounds: int, min_rounds: int) -> Dict[str, Any]:
    """rounds_used and the tool's last decision from the draw CSV header. ValueError when --adaptive was asked for and
    the header lacks it, or rounds_used is outside [min(min_rounds, max_rounds), max_rounds]."""
    if header.get("adaptive") != "1" or "rounds_used" not in header:
        raise ValueError("the tool's header has no adaptive record (adaptive=1, rounds_used)")
    used = int(header["rounds_used"])
    lo = min(int(min_rounds), int(max_rounds))
    if not lo <= used <= int(max_rounds):
        raise ValueError(f"rounds_used {used} is outside [{lo}, {max_rounds}]")
    return {"rounds_used": used, "passes": int(header.get("adaptive_passes", "0")),
            "stopped_early": header.get("adaptive_stopped_early") == "1",
            "aa_half_width": float(header.get("adaptive_aa_half_width", "nan")),
            "ci_lower": float(header.get("adaptive_ci_lower", "nan")),
            "ci_upper": float(header.get("adaptive_ci_upper", "nan"))}
