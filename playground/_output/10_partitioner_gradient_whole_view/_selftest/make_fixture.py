"""Scratch fixture generator (deleted after verification).

Writes two synthetic collection directories that have exactly the cell/cost tables
the brief specifies, one where variant A has something to learn and one where it does
not, so the flow's Gate 1 rules can be exercised without the C++ tool.
"""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORKLOADS = ("W_ray", "W_cull")
SLOTS = (0, 1, 2, 3)
NAMES = {0: "BVHIndex", 1: "OctreeIndex", 2: "UniformGridIndex", 3: "BruteForceIndex"}
ENTRANTS = {0: 0, 1: 3, 2: 5, 3: 9}
LEVELS = (0, 1)
POSES = tuple(range(8))
TEAM = {(0, 0, 6)}  # one pose with a two-way tie, exercises the tie hatch


def composite(mode: str, workload: str, level: int, pose: int, slot: int) -> float:
    if mode == "gain":
        if workload == "W_ray":
            if slot == 1:
                return 85.0 if level == 0 else 120.0
            return 100.0 if slot == 0 else 110.0
        return 50.0
    if workload == "W_ray":
        return 99.6 if (slot == 1 and level == 0) else 100.0
    return 50.0


def build(mode: str) -> Path:
    out = ROOT / mode
    out.mkdir(parents=True, exist_ok=True)
    totals = {w: {s: 0.0 for s in SLOTS} for w in WORKLOADS}
    for w in WORKLOADS:
        for level in LEVELS:
            for pose in POSES:
                for slot in SLOTS:
                    totals[w][slot] += composite(mode, w, level, pose, slot)
    best_slot = {w: min(SLOTS, key=lambda s: totals[w][s]) for w in WORKLOADS}

    cell_rows, cost_rows = [], []
    for w in WORKLOADS:
        for level in LEVELS:
            for pose in POSES:
                values = {s: composite(mode, w, level, pose, s) for s in SLOTS}
                ordered = sorted(values.items(), key=lambda kv: (kv[1], kv[0]))
                winner, oracle = ordered[0]
                runner = ordered[1][1]
                tie_mask = 0b11 if (level, pose) in TEAM and mode == "gain" else 0b01
                cell_rows.append({
                    "workload": w, "depthLevel": level, "poseId": pose, "lookOffsetIdx": 0,
                    "lookAzimuthIdx": 0, "winnerSlot": winner, "tieMask": int(tie_mask),
                    "marginPct": round((runner - oracle) / runner * 100.0, 6),
                    "globalBestSlot": best_slot[w], "oracleCost": oracle,
                    "globalBestCost": values[best_slot[w]]})
                for slot in SLOTS:
                    cost_rows.append({
                        "workload": w, "depthLevel": level, "poseId": pose, "slot": slot,
                        "entrantId": ENTRANTS[slot], "nodeTests": int(values[slot]),
                        "triTests": 0, "composite": values[slot],
                        "overheadNodeTests": 0, "overheadObjectTests": 0})

    _write_csv(out / "cells.csv", [
        "workload", "depthLevel", "poseId", "lookOffsetIdx", "lookAzimuthIdx", "winnerSlot",
        "tieMask", "marginPct", "globalBestSlot", "oracleCost", "globalBestCost"], cell_rows)
    _write_csv(out / "costs.csv", [
        "workload", "depthLevel", "poseId", "slot", "entrantId", "nodeTests", "triTests",
        "composite", "overheadNodeTests", "overheadObjectTests"], cost_rows)

    (out / "bucket_table.json").write_text(json.dumps({
        "variant": "whole-view",
        "slots": [{"slot": s, "entrantId": ENTRANTS[s], "name": NAMES[s], "status": "Ok",
                   "reason": "", "memoryBytes": 1048576 * (s + 1)} for s in SLOTS],
        "excluded": [{"entrantId": 99, "name": "NospOracle", "status": "Uncounted",
                      "reason": "view-dependent, built per pose"},
                     {"entrantId": 50, "name": "GridCoarse", "status": "NotApplicable",
                      "reason": "degenerate cell size"}]}, indent=2), encoding="utf-8")

    poses = [{"poseId": p, "x": round(math.cos(2 * math.pi * p / len(POSES)) * 10.0, 6),
              "y": round(math.sin(2 * math.pi * p / len(POSES)) * 10.0, 6),
              "z": round(2.0 - 0.5 * p, 6)} for p in POSES]
    (out / "manifest.json").write_text(json.dumps({
        "variant": "whole-view", "workload": "both", "radiusScales": [0.4, 8.0],
        "directions": len(POSES), "rays": 16, "seed": 1337, "poses": poses}, indent=2),
        encoding="utf-8")
    (out / "whole-view_both.nospgrad").write_bytes(b"NOSPGRAD" + b"\x00" * 32)
    return out


def _write_csv(path: Path, columns, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    for name in ("gain", "nothing"):
        print("wrote", build(name))
