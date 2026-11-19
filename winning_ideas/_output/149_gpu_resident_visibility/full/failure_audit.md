# Failure audit (automatic first pass): 149_gpu_resident_visibility (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1 and median_ratio_vs_whole < 1 and ci_upper_vs_whole < 1: 3/3 pass; Gate declared 2026-11-18 by the owner (multiple choice: best of V1 to V4 on the same data it is judged on; plan_gpu_resident_visibility.md section 9); best variant per tier: T100k: best V3; T250k: best V3; T500k: best V3

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 0.0 % | data / inputs |
| tool | 0.8 | 0.0 % | build / structure / search |
| labels | 23.5 | 0.4 % | data / inputs |
| train | 81.0 | 1.5 % | training |
| export | 0.1 | 0.0 % | other |
| guard | 58.0 | 1.1 % | other |
| estimate | 0.0 | 0.0 % | other |
| timing | 5285.6 | 96.9 % | timed work (draw / traversal / decision) |
| score | 5.9 | 0.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 5285.6 | 96.9 % |
| training | 81.0 | 1.5 % |
| other | 58.1 | 1.1 % |
| data / inputs | 23.6 | 0.4 % |
| scoring / report | 5.9 | 0.1 % |
| build / structure / search | 0.8 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
