# Failure audit (automatic first pass): 147_one_mesh_table_normal_bins (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass; Gate declared 2026-11-17 by the main session from the owner's order for a fixed variant of idea 121 (the fair baseline is the whole mesh with the GPU's hardware back-face culling; every cost counted; holes reported, never gated), before any run (plan_one_mesh_table_normal_bins.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| masks | 0.2 | 0.0 % | inference (untimed) |
| timing | 3059.4 | 100.0 % | timed work (draw / traversal / decision) |
| score | 0.2 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 3059.4 | 100.0 % |
| inference (untimed) | 0.2 | 0.0 % |
| scoring / report | 0.2 | 0.0 % |
| build / structure / search | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
