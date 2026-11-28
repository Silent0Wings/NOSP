"""
Idea 222: the pure rules of the small-file variant. numpy-free Python: no GPU, no torch, no tool, nothing trained, no
random numbers.

    view_seed / used_view_seeds   the seeds of the new quality and timed view sets (and the round-order and bootstrap seeds)
    seed_problems                 clashes with idea 218's seeds and with any other list of earlier seeds
    limit_problems                every timeout is twice its estimate
    arm_problems / stage_problems the arm list is the five arms; no dropped arm; no training or profile stage
    file_cell / statue_row        the file-size leg of the gate (sine model bytes over atlas bytes, worst seed = largest)
    passes_gate                   a second reading of the gate rule for one statue (the verdict itself is GateSpec's)
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Mapping, Sequence

EXPECTED_ARMS = ("whole", "whole_b", "field", "field_b", "sine")
DROPPED_ARMS = ("exact", "stored_mask_wide", "field_nocache", "sine_nocache")
# Stage names of idea 218 that this idea must not have: training, labels for training, the profile and side stages.
FORBIDDEN_STAGES = ("train", "train_small", "labels", "reproduce", "match", "export", "profile", "side")
VIEW_KINDS = ("quality", "timed")
UPPER_LIMIT = 1.015
ROW_KEYS = ("ratio_median", "ratio_upper", "whole_ratio_median", "whole_ratio_upper", "file_ratio")


def view_seed(seed_base: Mapping[str, int], kind: str, statue_index: int) -> int:
    """The seed of a new view set for statue k, kind quality or timed."""
    if kind not in VIEW_KINDS or kind not in seed_base:
        raise ValueError(f"unknown view set {kind!r}")
    if statue_index < 0:
        raise ValueError("statue index must be 0 or more")
    return int(seed_base[kind]) + int(statue_index)


def round_order_seed(base: int, seed_index: int) -> int:
    return int(base) + int(seed_index)


def used_view_seeds(seed_base: Mapping[str, int], statues: int, shells: int, order_base: int, model_seeds: int,
                    bootstrap_seed: int) -> Dict[str, List[int]]:
    """Every seed number this idea feeds to a generator (the shell index is added by idea 179's split_shell_views)."""
    out: Dict[str, List[int]] = {}
    for kind in VIEW_KINDS:
        out[kind] = sorted({view_seed(seed_base, kind, k) + s for k in range(int(statues)) for s in range(int(shells))})
    out["round_order"] = [round_order_seed(order_base, i) for i in range(int(model_seeds))]
    out["bootstrap"] = [int(bootstrap_seed)]
    return out


def own_overlaps(used: Mapping[str, Sequence[int]]) -> List[str]:
    """Seed numbers two of this idea's own uses share (must be empty)."""
    names = sorted(used)
    out: List[str] = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            out += [f"{a}/{b}: {s}" for s in sorted(set(used[a]) & set(used[b]))]
    return out


def seed_problems(used: Mapping[str, Sequence[int]], earlier: Mapping[str, Iterable[int]]) -> List[str]:
    """Problems: own overlaps, and any number also in a list of earlier seeds (name -> numbers)."""
    problems = [f"own overlap {x}" for x in own_overlaps(used)]
    mine = {int(v) for vals in used.values() for v in vals}
    for name, nums in earlier.items():
        hit = sorted(mine & {int(v) for v in nums})
        if hit:
            problems.append(f"{name}: {hit[:5]}")
    return problems


def limit_problems(limits: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Each timeout must be exactly twice its estimate."""
    out: List[str] = []
    for name, v in limits.items():
        if abs(float(v["timeout_seconds"]) - 2.0 * float(v["estimate_seconds"])) > 1e-9:
            out.append(f"{name}: timeout {v['timeout_seconds']} s is not twice the {v['estimate_seconds']} s estimate")
    return out


def arm_problems(names: Sequence[str]) -> List[str]:
    out: List[str] = []
    if list(names) != list(EXPECTED_ARMS):
        out.append(f"the arms are {list(names)}, expected {list(EXPECTED_ARMS)}")
    dropped = [n for n in names if n in DROPPED_ARMS]
    if dropped:
        out.append(f"dropped arms present: {dropped}")
    return out


def stage_problems(names: Sequence[str]) -> List[str]:
    bad = [n for n in names if n in FORBIDDEN_STAGES or "train" in n]
    return [f"stages that do not belong to this idea: {bad}"] if bad else []


def file_cell(sine_bytes: Mapping[str, int], atlas_bytes: Mapping[str, int]) -> Dict[str, Any]:
    """The file-size leg per statue. Per seed sine bytes over atlas bytes; the worst seed is the largest ratio."""
    if not sine_bytes or set(sine_bytes) != set(atlas_bytes):
        raise ValueError("the seeds of the two file sets differ")
    ratios = {}
    for s in sine_bytes:
        if not (int(sine_bytes[s]) > 0 and int(atlas_bytes[s]) > 0):
            raise ValueError(f"seed {s}: a file of no bytes")
        ratios[str(s)] = float(sine_bytes[s]) / float(atlas_bytes[s])
    worst = max(ratios, key=lambda s: ratios[s])
    return {"ratios": ratios, "worst_seed": worst, "worst_ratio": ratios[worst],
            "sine_bytes": int(sine_bytes[worst]), "atlas_bytes": int(atlas_bytes[worst]),
            "times_smaller": float(atlas_bytes[worst]) / float(sine_bytes[worst])}


def statue_row(statue: str, sine_over_field: Mapping[str, Any], sine_over_whole: Mapping[str, Any],
               file: Mapping[str, Any]) -> Dict[str, Any]:
    """The gate row of one statue: worst seed's median and largest upper end for sine / field and sine / whole, and the
    worst seed's file ratio."""
    return {"unit": statue, "ratio_median": float(sine_over_field["worst_median"]),
            "ratio_upper": float(sine_over_field["upper_max"]),
            "whole_ratio_median": float(sine_over_whole["worst_median"]),
            "whole_ratio_upper": float(sine_over_whole["upper_max"]),
            "file_ratio": float(file["worst_ratio"]), "worst_seed": sine_over_field["worst_seed"]}


def passes_gate(row: Mapping[str, Any]) -> bool:
    """A statue passes: sine / field and its upper end at most 1.015, sine / whole and its upper end below 1, and the
    sine file smaller than the atlas file. Skipped triangles, the match and hidden cells are not read."""
    if not all(k in row and math.isfinite(float(row[k])) for k in ROW_KEYS):
        return False
    return (float(row["ratio_median"]) <= UPPER_LIMIT and float(row["ratio_upper"]) <= UPPER_LIMIT
            and float(row["whole_ratio_median"]) < 1.0 and float(row["whole_ratio_upper"]) < 1.0
            and float(row["file_ratio"]) < 1.0)


def count_passing(rows: Sequence[Mapping[str, Any]]) -> int:
    return sum(1 for r in rows if passes_gate(r))
