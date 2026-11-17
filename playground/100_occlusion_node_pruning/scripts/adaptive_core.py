"""
Idea 100's opt-in adaptive stop (owner decision 61 item 6): the Python side of the tool's --adaptive mode
(cpp/src/x100_adaptive.hpp). Numbers in, numbers out; numpy only, no import of another idea.

The draw keeps N = 512 draws per timer query and the maximum of timed rounds; with config "adaptive": true the tool
times the views in passes (adaptive_min_rounds timed rounds, then + adaptive_step, up to the maximum) and stops a mesh
early once (a) its A/A control's bootstrap CI half-width is at most the gate's limit and either (b) "clear": the worst
seed's ratio over the denominator arm has a CI entirely below 1 - margin or above 1 + margin, or (c) "futile" (owner
request 2026-11-16): that CI lies entirely inside [1 - margin, 1 + margin] with a half-width at most
adaptive_futile_half_width (default 0.003; 0 is off) - the idea is a no-op on the mesh, and more rounds shrink only the
per-view median noise, not the spread between directions the bootstrap resamples. The statistic is the score stage's
on one mesh (idea 93's pooled_core: per-view medians summed into the shared direction ids, ratio of sums, percentile CI
over the score stage's own resamples of whole directions).

Pass costs (owner request 2026-11-16): a view's meshes are uploaded once and stay resident for the later passes while
the views fit the residency budget (greedy in view order, `take_resident`), and a later pass repeats a resident view's
warm-up rounds only after a gap above adaptive_rewarm_gap_ms since the last GPU round (`needs_warmup`). The tool
records, per pass, whether warm-up ran; `header_record` reads it back.

    schedule            the passes' cumulative timed-round targets (as AdaptiveSchedule)
    worst_ratio_ci      the worst-of-arms ratio of direction sums and its percentile CI (as WorstRatioCi)
    decide              the stopping rule after one pass (as AdaptiveDecide): clear, futile or no stop
    needs_warmup        the warm-up rule of one visit (as NeedsWarmup)
    resident_budget_bytes, take_resident   the residency budget and the greedy take (as the tool's)
    simulate            the rule run over synthetic per-round samples: the rounds a mesh would use
    rounds_drawn        the rounds (warm-up + timed) and uploads one view costs, resident or not
    write_inputs        the --adaptive-boot and --adaptive-dirs files the tool reads
    tool_arguments      the tool's --adaptive flags from idea 100's config
    header_record       rounds_used and the tool's last decision, read from the draw CSV header
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

CONFIG_KEYS = ("adaptive", "adaptive_min_rounds", "adaptive_step", "adaptive_margin")
# Optional config keys and their defaults (the tool's defaults in x100_adaptive.hpp).
DEFAULT_FUTILE_HALF_WIDTH = 0.003    # adaptive_futile_half_width
DEFAULT_REWARM_GAP_MS = 1000         # adaptive_rewarm_gap_ms
DEFAULT_RESIDENT_MB = 6144           # adaptive_resident_mb
VIDMEM_RESERVE_MB = 1024             # free video memory the tool leaves to the driver and the non-resident path
BYTES_PER_KEPT_TRIANGLE = 84         # 3 vertices x (position 12 + normal 12 + colour 4)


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


def stop_decision(medians: Mapping[str, Sequence[float]], num_arms: Sequence[str], den_arm: str, dir_pos: Sequence[int],
           directions: int, draws: np.ndarray, level: float, aa_half_width_max: float, margin: float, rounds: int,
           min_rounds: int, futile_half_width: float = DEFAULT_FUTILE_HALF_WIDTH) -> Dict[str, Any]:
    """The rule after a pass: `medians[arm]` is each view's median ns per draw so far (full, full_b and the arms).
    stop = rounds >= min_rounds and A/A half-width <= aa_half_width_max and (the ratio CI clears 1 by `margin`, or it
    lies inside [1 - margin, 1 + margin] with a half-width <= futile_half_width; futile_half_width <= 0 is off).
    reason: "clear", "futile" or "none"."""
    aa = worst_ratio_ci([medians["full_b"]], medians["full"], dir_pos, directions, draws, level)
    ratio = worst_ratio_ci([medians[a] for a in num_arms], medians[den_arm], dir_pos, directions, draws, level)
    aa_ok = bool(np.isfinite(aa["half_width"]) and aa["half_width"] <= float(aa_half_width_max))
    finite = bool(np.isfinite(ratio["lower"]) and np.isfinite(ratio["upper"]))
    m = float(margin)
    clear = bool(finite and (ratio["upper"] < 1.0 - m or ratio["lower"] > 1.0 + m))
    futile = bool(float(futile_half_width) > 0.0 and finite and ratio["lower"] >= 1.0 - m and ratio["upper"] <= 1.0 + m
                  and ratio["half_width"] <= float(futile_half_width))
    stop = bool(int(rounds) >= int(min_rounds) and aa_ok and (clear or futile))
    reason = "none" if not stop else ("clear" if clear else "futile")
    return {"stop": stop, "aa_ok": aa_ok, "ratio_clear": clear, "futile": futile, "reason": reason,
            "aa": aa, "ratio": ratio, "rounds": int(rounds)}


def needs_warmup(first_visit: bool, resident: bool, gap_ms: float, gap_limit_ms: float) -> bool:
    """The tool's warm-up rule for one visit: always on a view's first visit and when its meshes were uploaded again
    (not resident); on a later visit of a resident view only when more than gap_limit_ms passed since the last GPU round
    (a stall or pause; an unknown, NaN gap warms up too)."""
    return bool(first_visit or not resident or not float(gap_ms) <= float(gap_limit_ms))


def resident_budget_bytes(flag_mb: int, free_mb: int) -> int:
    """min(flag_mb, free_mb - VIDMEM_RESERVE_MB) MB in bytes when the driver reports free memory (free_mb > 0), else
    flag_mb MB."""
    mb = int(flag_mb)
    if int(free_mb) > 0:
        mb = min(mb, max(0, int(free_mb) - VIDMEM_RESERVE_MB))
    return mb * 1024 * 1024


def take_resident(view_bytes: Sequence[int], budget_bytes: int) -> List[bool]:
    """The tool's greedy residency in view order: a view is resident when its bytes fit in what the budget has left."""
    used, out = 0, []
    for b in view_bytes:
        ok = used + int(b) <= int(budget_bytes)
        used += int(b) if ok else 0
        out.append(ok)
    return out


def simulate(rounds: Mapping[str, np.ndarray], num_arms: Sequence[str], den_arm: str, dir_pos: Sequence[int],
             directions: int, draws: np.ndarray, level: float, aa_half_width_max: float, margin: float,
             min_rounds: int, step: int, max_rounds: int,
             futile_half_width: float = DEFAULT_FUTILE_HALF_WIDTH) -> Dict[str, Any]:
    """The tool's pass loop over synthetic samples: `rounds[arm]` is (views, max_rounds) timed samples in round order.
    After each pass the medians are over the first t rounds of every view. Returns rounds_used, stopped_early,
    stopped_futile, passes and the last decision."""
    last: Dict[str, Any] = {}
    plan = schedule(min_rounds, step, max_rounds)
    for i, t in enumerate(plan, start=1):
        medians = {arm: np.median(np.asarray(x, np.float64)[:, :t], axis=1) for arm, x in rounds.items()}
        last = stop_decision(medians, num_arms, den_arm, dir_pos, directions, draws, level, aa_half_width_max, margin, t,
                      min_rounds, futile_half_width)
        if last["stop"]:
            return {"rounds_used": t, "stopped_early": t < int(max_rounds), "stopped_futile": last["reason"] == "futile",
                    "passes": i, "decision": last}
    return {"rounds_used": plan[-1] if plan else 0, "stopped_early": False, "stopped_futile": False,
            "passes": len(plan), "decision": last}


def rounds_drawn(passes: int, min_rounds: int, step: int, max_rounds: int, warmup: int, resident: bool,
                 rewarms: int = 0) -> Dict[str, int]:
    """Rounds one view draws (warm-up + timed) when the mesh stops after `passes` passes of the schedule, and how often
    its meshes are uploaded. resident=False is the policy before 2026-11-16 (and a view over the residency budget):
    every pass uploads again and warms up again. resident=True: one upload, one warm-up, plus `rewarms` warm-ups after
    gaps. The timed rounds are the same either way."""
    plan = schedule(min_rounds, step, max_rounds)[:max(0, int(passes))]
    timed = plan[-1] if plan else 0
    if resident:
        warm = int(warmup) * (min(1, len(plan)) + int(rewarms))
        uploads = min(1, len(plan))
    else:
        warm = int(warmup) * len(plan)
        uploads = len(plan)
    return {"timed": timed, "warmup": warm, "total": timed + warm, "uploads": uploads}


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
    """The tool's --adaptive flags from idea 100's config (adaptive_min_rounds, adaptive_step, adaptive_margin, the
    gate's aa_half_width_max, and the optional adaptive_futile_half_width, adaptive_rewarm_gap_ms and
    adaptive_resident_mb, defaulted as the tool defaults them)."""
    return ["--adaptive", "--adaptive-min-rounds", str(int(cfg["adaptive_min_rounds"])),
            "--adaptive-step", str(int(cfg["adaptive_step"])),
            "--adaptive-boot", str(files["boot"]), "--adaptive-dirs", str(files["dirs"]),
            "--adaptive-num", ",".join(num_arms), "--adaptive-den", den_arm,
            "--adaptive-aa-half-width", f"{float(cfg['aa_half_width_max']):.9g}",
            "--adaptive-margin", f"{float(cfg['adaptive_margin']):.9g}",
            "--adaptive-futile-half-width",
            f"{float(cfg.get('adaptive_futile_half_width', DEFAULT_FUTILE_HALF_WIDTH)):.9g}",
            "--adaptive-rewarm-gap-ms", str(int(cfg.get("adaptive_rewarm_gap_ms", DEFAULT_REWARM_GAP_MS))),
            "--adaptive-resident-mb", str(int(cfg.get("adaptive_resident_mb", DEFAULT_RESIDENT_MB)))]


def _int_list(text: str) -> List[int]:
    return [int(x) for x in text.split(",") if x != ""]


def header_record(header: Mapping[str, str], max_rounds: int, min_rounds: int) -> Dict[str, Any]:
    """rounds_used and the tool's last decision from the draw CSV header, with the stop reason, the residency and the
    per-pass warm-up record (absent fields of an older tool read as unknown). ValueError when --adaptive was asked for
    and the header lacks it, rounds_used is outside [min(min_rounds, max_rounds), max_rounds], or the per-pass lists
    disagree with the passes."""
    if header.get("adaptive") != "1" or "rounds_used" not in header:
        raise ValueError("the tool's header has no adaptive record (adaptive=1, rounds_used)")
    used = int(header["rounds_used"])
    lo = min(int(min_rounds), int(max_rounds))
    if not lo <= used <= int(max_rounds):
        raise ValueError(f"rounds_used {used} is outside [{lo}, {max_rounds}]")
    passes = int(header.get("adaptive_passes", "0"))
    rec: Dict[str, Any] = {
        "rounds_used": used, "passes": passes,
        "stopped_early": header.get("adaptive_stopped_early") == "1",
        "stopped_futile": header.get("adaptive_stopped_futile") == "1",
        "stop_reason": header.get("adaptive_stop_reason", "unknown"),
        "aa_half_width": float(header.get("adaptive_aa_half_width", "nan")),
        "ci_lower": float(header.get("adaptive_ci_lower", "nan")),
        "ci_upper": float(header.get("adaptive_ci_upper", "nan"))}
    if "adaptive_pass_rounds" in header:
        rounds = _int_list(header["adaptive_pass_rounds"])
        lists = {k: _int_list(header.get(f"adaptive_pass_{k}", "")) for k in ("warmup", "warmed_views", "uploaded_views")}
        if len(rounds) != passes or any(len(v) != passes for v in lists.values()):
            raise ValueError(f"the per-pass lists do not have {passes} values, one per pass")
        if rounds and rounds[-1] != used:
            raise ValueError(f"the last pass's rounds {rounds[-1]} are not rounds_used {used}")
        if lists["warmup"] and lists["warmup"][0] != 1:
            raise ValueError("the first pass did not warm up")
        rec.update({"pass_rounds": rounds, "pass_warmup": [bool(x) for x in lists["warmup"]],
                    "pass_warmed_views": lists["warmed_views"], "pass_uploaded_views": lists["uploaded_views"],
                    "pass_max_gap_ms": [float(x) for x in header.get("adaptive_pass_max_gap_ms", "").split(",") if x],
                    "resident_views": int(header.get("adaptive_resident_views", "0")),
                    "resident_mb": float(header.get("adaptive_resident_mb", "nan"))})
    return rec
