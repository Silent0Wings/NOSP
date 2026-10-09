"""Scratch analysis of the real collection output (deleted after the run)."""
import csv
import json
from collections import defaultdict
from pathlib import Path

DIR = Path(r"C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\quick\01_collect\whole-view_both")

cells = list(csv.DictReader((DIR / "cells.csv").open(encoding="utf-8")))
costs = list(csv.DictReader((DIR / "costs.csv").open(encoding="utf-8")))
print("cells rows", len(cells), "costs rows", len(costs))
print("cells header", list(cells[0]))
print("costs header", list(costs[0]))

totals = defaultdict(float)
per_cell = defaultdict(dict)
for c in costs:
    key = (c["workload"], int(c["depthLevel"]), int(c["poseId"]))
    per_cell[key][int(c["slot"])] = float(c["composite"])
    totals[c["workload"]] += float(c["composite"]) * 0  # placeholder
gtot = defaultdict(float)
for c in costs:
    gtot[c["workload"]] += 0
slot_totals = defaultdict(lambda: defaultdict(float))
for c in costs:
    slot_totals[c["workload"]][int(c["slot"])] += float(c["composite"])

for w in ("W_ray", "W_cull"):
    st = slot_totals[w]
    best = min(sorted(st), key=lambda s: st[s])
    print(f"\n{w}: slot totals { {s: round(v, 1) for s, v in sorted(st.items())} } -> global best slot {best}")

print("\nper-cell detail (first 4 cells of each workload):")
seen = defaultdict(int)
for (w, level, pose), slots in sorted(per_cell.items()):
    if seen[w] >= 4:
        continue
    seen[w] += 1
    row = next(c for c in cells if c["workload"] == w and int(c["depthLevel"]) == level
               and int(c["poseId"]) == pose)
    winner = min(sorted(slots), key=lambda s: slots[s])
    print(f"  {w} L{level} pose{pose}: composites { {s: round(v, 1) for s, v in sorted(slots.items())} }"
          f" | argmin slot {winner} | cells.csv winnerSlot {row['winnerSlot']}"
          f" oracleCost {row['oracleCost']!r} globalBestSlot {row['globalBestSlot']!r}"
          f" globalBestCost {row['globalBestCost']!r} tieMask {row['tieMask']}")

print("\nflow-style computation from composite (sums over all cells):")
for w in ("W_ray", "W_cull"):
    st = slot_totals[w]
    best = min(sorted(st), key=lambda s: st[s])
    oracle = sum(min(slots.values()) for (ww, _, _), slots in per_cell.items() if ww == w)
    glob = sum(slots[best] for (ww, _, _), slots in per_cell.items() if ww == w)
    print(f"  {w}: sum(min composite)={oracle:.4f} sum(globalBest composite)={glob:.4f} "
          f"net gain={100 * (1 - oracle / glob):.6f} %  globalBestSlot={best}")

print("\nsum of cells.csv oracleCost per workload:")
agg = defaultdict(float)
for c in cells:
    if c["oracleCost"]:
        agg[c["workload"]] += float(c["oracleCost"])
print(" ", {k: round(v, 4) for k, v in agg.items()})

print("\ntournament.json keys and net gain extraction:")
tj = json.loads((DIR.parent / "02_tournament" / "tournament.json").read_text(encoding="utf-8")) \
    if (DIR.parent / "02_tournament" / "tournament.json").is_file() else None
print("  file exists:", tj is not None)
if tj is not None:
    print("  top keys:", list(tj))
    print("  json head:", json.dumps(tj, indent=2)[:1500])
