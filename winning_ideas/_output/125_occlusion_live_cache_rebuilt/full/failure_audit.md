# Failure audit (automatic first pass): 125_occlusion_live_cache_rebuilt (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass; declared 2026-11-15, owner_decisions item 40; UNEARNED (verdict kept): T100k: the constant mask (0.2473 of the full draw) is at least as fast as the live arm (0.8431); T250k: the constant mask (0.1005 of the full draw) is at least as fast as the live arm (0.8708); T500k: the constant mask (0.1959 of the full draw) is at least as fast as the live arm (0.7471)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| early | 0.0 | 0.0 % | other |
| tool | 0.1 | 0.0 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| tree | 1.0 | 0.0 % | build / structure / search |
| weights | 4.0 | 0.1 % | other |
| paths | 0.3 | 0.0 % | other |
| infer | 727.0 | 12.3 % | inference (untimed) |
| live | 5194.9 | 87.6 % | other |
| score | 1.4 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| other | 5199.2 | 87.7 % |
| inference (untimed) | 727.0 | 12.3 % |
| scoring / report | 1.4 | 0.0 % |
| build / structure / search | 1.1 | 0.0 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
