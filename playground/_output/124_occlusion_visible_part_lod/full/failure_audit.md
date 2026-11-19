# Failure audit (automatic first pass): 124_occlusion_visible_part_lod (full)

Verdict: **FAIL** (1 / 3)  
Detail: every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1: 1/3 pass; Gate DECLARED 2026-11-14 by the owner (plan_occlusion_visible_part_lod.md section 2; proposed 2026-11-13)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| tree | 0.9 | 0.0 % | build / structure / search |
| labels | 246.6 | 1.5 % | data / inputs |
| train | 9929.7 | 61.8 % | training |
| levels | 220.7 | 1.4 % | other |
| draw | 5681.7 | 35.3 % | timed work (draw / traversal / decision) |
| score | 0.3 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 9929.7 | 61.8 % |
| timed work (draw / traversal / decision) | 5681.7 | 35.3 % |
| data / inputs | 246.8 | 1.5 % |
| other | 220.7 | 1.4 % |
| build / structure / search | 1.0 | 0.0 % |
| scoring / report | 0.3 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
