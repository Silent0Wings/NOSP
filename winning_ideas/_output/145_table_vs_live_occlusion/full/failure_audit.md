# Failure audit (automatic first pass): 145_table_vs_live_occlusion (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1: 3/3 pass; Gate declared 2026-11-17 by the main session from the owner's goal ("network optimised strip of back faces and occluded parts vs on-the-fly occlusion culling and back-face culling = win") and the owner's two multiple-choice answers (live baseline: GPU occlusion queries as idea 101; back faces: hardware culling on both sides), before any run (plan_table_vs_live_occlusion.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| masks | 0.3 | 0.0 % | inference (untimed) |
| timing | 5524.7 | 100.0 % | timed work (draw / traversal / decision) |
| score | 0.2 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 5524.7 | 100.0 % |
| inference (untimed) | 0.3 | 0.0 % |
| scoring / report | 0.2 | 0.0 % |
| build / structure / search | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
