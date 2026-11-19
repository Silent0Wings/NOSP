# Failure audit (automatic first pass): 160_gpu_visibility_onion_cache (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1 and median_ratio_vs_whole < 1 and ci_upper_vs_whole < 1: 3/3 pass; Gate declared 2026-11-18 under the standard-gate authorisation and the owner's split decision: V2 alone, per tier, against the live culls and the whole mesh (plan_gpu_visibility_onion_cache.md); a reported variant is faster than the gated one: not a clean pass (T100k: V3 faster than V2; T250k: V3 faster than V2; T500k: V3 faster than V2). Host work (idea 149's tool, since 2026-11-18): the validity test and the decision to run the network run on the host; 

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 0.0 % | data / inputs |
| tool | 0.8 | 0.0 % | build / structure / search |
| labels | 23.4 | 0.9 % | data / inputs |
| train | 81.0 | 3.0 % | training |
| export | 0.1 | 0.0 % | other |
| guard | 58.4 | 2.2 % | other |
| estimate | 0.0 | 0.0 % | other |
| timing | 2471.9 | 93.0 % | timed work (draw / traversal / decision) |
| score | 21.2 | 0.8 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 2471.9 | 93.0 % |
| training | 81.0 | 3.0 % |
| other | 58.5 | 2.2 % |
| data / inputs | 23.5 | 0.9 % |
| scoring / report | 21.2 | 0.8 % |
| build / structure / search | 0.8 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
