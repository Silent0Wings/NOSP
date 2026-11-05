"""
Idea 13's Gate D arithmetic, recomputed from the raw counters of a `--pairs` collection and checked
against the C++ audit (`nosp_partitioner_gradient --depth-audit`, RunDepthAudit). Nothing here reads
a file or runs a tool, so every rule can be tested on a hand table. run_flow.py owns the I/O.

Plan: .ignore/implementation/plan_partitioner_gradient_algorithm_depth.md, Stage 2 Item 3 and section 1.2.

    (a) pair oracle              per cell, best (entrant, rung)
    (b) best fixed rungs         one rung per entrant over the whole input, then the per-cell entrant argmin
    (c) default rungs            the per-cell entrant argmin at each entrant's PartitionConfig setting
    (d) best fixed pair          one (entrant, rung) for everything
    (e) depth spread             per entrant, share of cells with a strictly better rung than its fixed one

Rule (plan): depth is worth learning only if 1 - C(a)/C(b) >= 1 % on >= 2 depth levels of a workload.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

import numpy as np

WORTH_LEARNING_PCT = 1.0  # plan Stage 2 Item 3, rule 1
MIN_LEVELS = 2            # plan Stage 2 Item 3, rule 1
BOUNDARY_SHARE = 0.05     # plan section 1.2: an end rung winning on > 5 % of cells extends the ladder
MAX_DEPTH_KNOB = 64       # DepthLadder.hpp: ExtendLadderAtBoundary clamps MaxDepth to [1, 64]
POOLED = -1               # GradientTournament.hpp: kPooledDepthLevel
BOUNDARY_EPS = 1e-9       # DepthAudit.cpp: "exactly 1 %" counts as reaching 1 %
AGREE_REL_TOL = 1e-6      # the C++ audit prints 6 decimals; two routes to one measured number


@dataclass(frozen=True)
class Slots:
    """The pair-slot table of one collection, in slot order."""
    entrant: Sequence[int]    # entrant id per slot
    rung: Sequence[int]       # ladder rung index per slot
    requested: Sequence[int]  # requested knob value per slot
    default: Sequence[bool]   # the Phase 1 setting

    def of(self, entrant: int) -> List[int]:
        return [s for s, e in enumerate(self.entrant) if e == entrant]

    @property
    def entrants(self) -> List[int]:
        return list(dict.fromkeys(self.entrant))


def _gain_pct(cost: float, baseline: float) -> float:
    return 100.0 * (1.0 - cost / baseline) if baseline > 0.0 else 0.0


def audit(costs: np.ndarray, levels: np.ndarray, slots: Slots, sah_slot: int) -> Dict[str, Any]:
    """Rows (a) to (e) per level and pooled. `costs` is [cells, slots], `levels` is [cells].

    Ties go to the lower slot, as RunDepthAudit does (np.argmin returns the first minimum)."""
    costs = np.asarray(costs, dtype=np.float64)
    levels = np.asarray(levels)
    if costs.ndim != 2 or costs.shape[0] != levels.shape[0] or costs.shape[1] != len(slots.entrant):
        raise ValueError(f"costs {costs.shape} do not match {levels.shape[0]} cells x {len(slots.entrant)} slots")
    if not np.all(np.isfinite(costs)):
        raise ValueError("a measured pair cost is not finite")
    if not 0 <= sah_slot < costs.shape[1]:
        raise ValueError(f"SAH slot {sah_slot} is outside the slot table")

    totals = costs.sum(axis=0)
    per_entrant = {e: slots.of(e) for e in slots.entrants}
    fixed = {e: ids[int(np.argmin(totals[ids]))] for e, ids in per_entrant.items()}
    default = {e: next((s for s in ids if slots.default[s]), ids[0]) for e, ids in per_entrant.items()}
    best_pair = int(np.argmin(totals))

    a = costs.min(axis=1)
    b = costs[:, list(fixed.values())].min(axis=1)
    c = costs[:, list(default.values())].min(axis=1)
    d = costs[:, best_pair]
    sah = costs[:, sah_slot]
    off = {e: costs[:, ids].min(axis=1) < costs[:, fixed[e]] for e, ids in per_entrant.items()}

    rows: List[Dict[str, Any]] = []
    for level in [*sorted({int(v) for v in levels}), POOLED]:
        mask = np.ones(levels.shape, bool) if level == POOLED else levels == level
        row = {"level": level, "cells": int(mask.sum()), "cost_a": float(a[mask].sum()),
               "cost_b": float(b[mask].sum()), "cost_c": float(c[mask].sum()), "cost_d": float(d[mask].sum()),
               "cost_sah": float(sah[mask].sum()),
               "spread": {e: float(off[e][mask].mean()) for e in slots.entrants}}
        row["gain_depth_pct"] = _gain_pct(row["cost_a"], row["cost_b"])
        row["gain_phase1_pct"] = _gain_pct(row["cost_a"], row["cost_c"])
        row["reaches"] = level != POOLED and row["gain_depth_pct"] >= WORTH_LEARNING_PCT - BOUNDARY_EPS
        for arm, key in (("a", "cost_a"), ("b", "cost_b"), ("c", "cost_c"), ("d", "cost_d")):
            row[f"{arm}_vs_sah_pct"] = _gain_pct(row[key], row["cost_sah"])
        rows.append(row)

    reaching = sum(1 for r in rows if r["reaches"])
    return {"rows": rows, "levels_reaching": reaching, "depth_worth_learning": reaching >= MIN_LEVELS,
            "best_fixed_slot": fixed, "default_slot": default, "best_pair_slot": best_pair, "sah_slot": sah_slot}


def cross_check(cpp: Dict[str, Any], mine: Dict[str, Any], slots: Slots) -> List[str]:
    """Every disagreement between the C++ audit's JSON and the recomputation; [] when they agree."""
    problems: List[str] = []
    if not cpp.get("valid"):
        problems.append("the C++ audit reports no usable cells")
    if cpp.get("depth_worth_learning") != mine["depth_worth_learning"]:
        problems.append(f"verdict: C++ {cpp.get('depth_worth_learning')}, recomputed {mine['depth_worth_learning']}")
    if cpp.get("levels_reaching_threshold") != mine["levels_reaching"]:
        problems.append(f"levels reaching: C++ {cpp.get('levels_reaching_threshold')}, recomputed {mine['levels_reaching']}")
    if cpp.get("best_fixed_pair_slot") != mine["best_pair_slot"]:
        problems.append(f"best fixed pair: C++ slot {cpp.get('best_fixed_pair_slot')}, recomputed {mine['best_pair_slot']}")
    for entry in cpp.get("entrants", []):
        slot = mine["best_fixed_slot"].get(entry["id"])
        if slot is None or slots.rung[slot] != entry["best_fixed_rung"]:
            problems.append(f"best fixed rung of entrant {entry['id']}: C++ {entry['best_fixed_rung']}, recomputed slot {slot}")
    by_level = {r["level"]: r for r in cpp.get("rows", [])}
    if set(by_level) != {r["level"] for r in mine["rows"]}:
        problems.append(f"levels: C++ {sorted(by_level)}, recomputed {sorted(r['level'] for r in mine['rows'])}")
    for row in mine["rows"]:
        other = by_level.get(row["level"])
        if other is None:
            continue
        if other["cells"] != row["cells"]:
            problems.append(f"level {row['level']} cells: C++ {other['cells']}, recomputed {row['cells']}")
        for key in ("cost_a", "cost_b", "cost_c", "cost_d", "gain_depth_pct", "gain_phase1_pct"):
            tol = AGREE_REL_TOL * max(1.0, abs(row[key]))
            if abs(other[key] - row[key]) > tol:
                problems.append(f"level {row['level']} {key}: C++ {other[key]}, recomputed {row[key]}")
        for e, value in zip(row["spread"], other["spread"]):
            if abs(row["spread"][e] - value) > AGREE_REL_TOL:
                problems.append(f"level {row['level']} spread of entrant {e}: C++ {value}, recomputed {row['spread'][e]}")
    return problems


def boundary(best_rungs: np.ndarray, entrant_ids: Sequence[int], rung_counts: Sequence[int], slots: Slots) -> List[Dict[str, Any]]:
    """Plan section 1.2 per entrant with a knob. `best_rungs` is [cells, entrants], the ladder rung index.

    A top rung that collapsed into its predecessor has no slot: the tree stopped growing there, so going
    higher changes nothing and it can never trigger. `extendable_low` follows ExtendLadderAtBoundary."""
    out: List[Dict[str, Any]] = []
    for idx, (entrant, count) in enumerate(zip(entrant_ids, rung_counts)):
        if count < 2:
            continue
        by_rung = {slots.rung[s]: slots.requested[s] for s in slots.of(entrant)}
        share_low = float(np.mean(best_rungs[:, idx] == 0))
        top = count - 1
        share_top = float(np.mean(best_rungs[:, idx] == top))
        saturated = top not in by_rung
        first = by_rung[min(by_rung)]
        out.append({"entrant": entrant, "first_requested": first, "last_requested": by_rung[max(by_rung)],
                    "share_low": share_low, "share_top": share_top, "top_saturated": saturated,
                    "low_triggered": share_low > BOUNDARY_SHARE and max(1, first // 2) < first,
                    "high_triggered": (not saturated and share_top > BOUNDARY_SHARE
                                       and by_rung[top] < MAX_DEPTH_KNOB)})
    return out


def cull_gain_upper_bounds(costs: np.ndarray, levels: np.ndarray, full_visible: np.ndarray, brute_slot: int,
                           cn: float, co: float) -> Dict[int, float]:
    """Per level, the most `1 - C(a)/C(b)` could be under W_cull with ANY added rung.

    The cull kernel tests the root and has no fully-inside shortcut (CountedFrustumQuery.hpp), so any tree
    of any depth costs at least cn + co * visible on a pose, which bounds C(a) from below. BruteForce has no
    rungs and joins every per-cell argmin, so C(b) is at most its cost whatever the ladders hold. The bound
    therefore needs no tree that was not built. A measured cost below it refutes the premise and raises."""
    costs = np.asarray(costs, dtype=np.float64)
    levels = np.asarray(levels)
    floor = cn + co * np.asarray(full_visible, dtype=np.float64)
    if np.any(costs < floor[:, None] - 1e-9):
        raise ValueError("a measured W_cull cost is below cn + co * visible, the bound's premise")
    brute = costs[:, brute_slot]
    return {int(level): _gain_pct(float(floor[levels == level].sum()), float(brute[levels == level].sum()))
            for level in sorted({int(v) for v in levels})}


def precheck_status(workloads: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The pre-check's outcome from the measured per-workload facts.

    Each value holds `worth` (the audit's rule), `triggered` (boundary entries that fired) and `upper_bounds`
    (level -> bound, only where one can be proven: W_cull). A workload clears when it is worth learning. No
    workload clearing is `suffices` only if extending the ladders could not change that: nothing fired, or the
    bound leaves fewer than MIN_LEVELS levels able to reach the threshold. Otherwise it is `undetermined`."""
    clearing = [w for w, facts in workloads.items() if facts["worth"]]
    if clearing:
        return {"status": "worth", "workloads": clearing, "unresolved": []}
    unresolved = []
    for workload, facts in workloads.items():
        if not facts["triggered"]:
            continue
        bounds = facts.get("upper_bounds")
        possible = None if bounds is None else sum(1 for v in bounds.values() if v >= WORTH_LEARNING_PCT - BOUNDARY_EPS)
        if possible is None or possible >= MIN_LEVELS:
            unresolved.append(workload)
    return {"status": "undetermined" if unresolved else "suffices", "workloads": [], "unresolved": unresolved}


def phase1_parity(pair: Any, phase1: Any, mapping: Dict[str, str]) -> Dict[str, Any]:
    """Plan rule 2: the default rung reproduces the Phase 1 slot, counts bit for bit, on the same poses.

    `mapping` is {pair slot label: Phase 1 slot label}; a repeated Phase 1 label reads its first slot."""
    same_run = (pair.mesh_hash == phase1.mesh_hash and pair.pose_count == phase1.pose_count
                and pair.rays == phase1.rays and pair.cell_count == phase1.cell_count
                and np.array_equal(pair.radius_scales, phase1.radius_scales)
                and np.array_equal(pair.poses, phase1.poses))
    if not same_run:
        return {"status": "not_comparable", "note": "the two collections do not cover the same poses, rays and mesh"}
    compared = {}
    for label, phase1_label in mapping.items():
        if label not in pair.slot_labels or phase1_label not in phase1.slot_labels:
            return {"status": "not_comparable", "note": f"no slot pair {label} / {phase1_label}"}
        ours = pair.counts[:, :, pair.slot_labels.index(label)]
        theirs = phase1.counts[:, :, phase1.slot_labels.index(phase1_label)]
        compared[f"{label} = {phase1_label}"] = bool(np.array_equal(ours, theirs))
    return {"status": "match" if all(compared.values()) else "mismatch", "slots": compared}
