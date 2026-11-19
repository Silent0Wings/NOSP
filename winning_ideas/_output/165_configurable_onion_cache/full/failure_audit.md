# Failure audit (automatic first pass): 165_configurable_onion_cache (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_v2 < 1 and ci_upper_vs_v2 < 1 and median_ratio_vs_whole < 1 and ci_upper_vs_whole < 1: 3/3 pass

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 0.0 % | data / inputs |
| tool | 2.8 | 0.0 % | build / structure / search |
| split | 0.1 | 0.0 % | other |
| tune | 764.2 | 8.7 % | other |
| estimate | 0.0 | 0.0 % | other |
| timing | 7985.3 | 91.2 % | timed work (draw / traversal / decision) |
| score | 4.7 | 0.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 7985.3 | 91.2 % |
| other | 764.3 | 8.7 % |
| scoring / report | 4.7 | 0.1 % |
| build / structure / search | 2.8 | 0.0 % |
| data / inputs | 0.1 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
