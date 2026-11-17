# Failure audit (automatic first pass): 121_occlusion_cell_mask_one_mesh (full)

Verdict: **FAIL** (0 / 3)  
Detail: every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 0/3 pass; REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision]; not yet run (plan_occlusion_cell_mask_one_mesh.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| tree | 0.9 | 0.0 % | build / structure / search |
| mask | 24.7 | 0.6 % | inference (untimed) |
| draw | 4426.4 | 99.4 % | timed work (draw / traversal / decision) |
| score | 0.1 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 4426.4 | 99.4 % |
| inference (untimed) | 24.7 | 0.6 % |
| build / structure / search | 1.0 | 0.0 % |
| data / inputs | 0.2 | 0.0 % |
| scoring / report | 0.1 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
