# Failure audit (automatic first pass): 102_occlusion_node_lod (full)

Verdict: **FAIL** (0 / 3)  
Detail: every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1: 0/3 pass; Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_node_lod.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| tree | 1.1 | 0.0 % | build / structure / search |
| labels | 147.1 | 1.8 % | data / inputs |
| distance | 515.6 | 6.2 % | other |
| train | 5861.6 | 70.1 % | training |
| levels | 11.2 | 0.1 % | other |
| draw | 1825.7 | 21.8 % | timed work (draw / traversal / decision) |
| score | 0.2 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 5861.6 | 70.1 % |
| timed work (draw / traversal / decision) | 1825.7 | 21.8 % |
| other | 526.8 | 6.3 % |
| data / inputs | 147.1 | 1.8 % |
| build / structure / search | 1.2 | 0.0 % |
| scoring / report | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
