"""Scratch: compare the flow's recomputation with the C++ tournament rows (deleted after use)."""
import json
import sys
from collections import Counter
from pathlib import Path

IDEA = Path(r"C:\Users\silent\Github\NOSP-\playground\10_partitioner_gradient_whole_view")
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))
import plot_partitioner_gradient as pg  # noqa: E402
import run_flow as rf  # noqa: E402

QUICK = IDEA.parent / "_output" / "10_partitioner_gradient_whole_view" / "quick"
DIR = QUICK / "01_collect" / "whole-view_both"
tournament = json.loads((QUICK / "02_tournament" / "tournament.json").read_text(encoding="utf-8"))

measured = rf.measure(DIR)
print("=== my per-level ===")
for row in measured["perLevel"]:
    print(f"  {row['workload']} d{row['level']}: best_slot={row['globalBestSlot']} "
          f"net={row['netOracleGainPct']:.6f}% vdi={row['viewDependenceIndex']:.6f} "
          f"flat={row['flatShare']:.6f} winners={row['winnerSlots']}")
print("=== my pooled ===")
for w, row in measured["pooled"].items():
    print(f"  {w}: net={row['netOracleGainPct']:.6f}% vdi={row['viewDependenceIndex']:.6f} "
          f"flat={row['flatShare']:.6f} best={row['globalBestSlot']}")

print("=== tool rows ===")
for row in tournament["rows"]:
    print(f"  {row['workload']} d{row['depthLevel']}: pos={row['poses']} net={row['netGainPct']} "
          f"vdi={row['viewDependenceIndex']} flat={row['flatShare']} "
          f"best={row['globalBestSlot']} memory={row['memoryBytes']}")

print("=== winner distribution in cells.csv ===")
cells = pg.read_cells(DIR)
for w in ("W_ray", "W_cull"):
    for level in (0, 1):
        rows = [c for c in cells if c.workload == w and c.level == level]
        print(f"  {w} d{level}: winners {dict(Counter(c.winner for c in rows))} "
              f"ties(bits>1) {sum(1 for c in rows if bin(c.tieMask).count('1') > 1)}")
    rows = [c for c in cells if c.workload == w]
    print(f"  {w} all:    winners {dict(Counter(c.winner for c in rows))}")

print("=== how many cells differ from the workload-wide argmin slot ===")
costs = pg.read_costs(DIR)
for w in ("W_ray", "W_cull"):
    totals = Counter()
    for c in costs:
        if c.workload == w:
            totals[c.slot] += c.composite
    best = min(sorted(totals), key=lambda s: totals[s])
    diff = sum(1 for c in cells if c.workload == w and c.winner != best)
    print(f"  {w}: argmin slot {best} totals {dict(totals)} -> cells differing {diff}/{sum(1 for c in cells if c.workload == w)}")
