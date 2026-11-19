# Failure audit (automatic first pass): 139_instance_culling_table (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_baseline < 1 and ci_upper_vs_baseline < 1: 3/3 pass; COPIED 2026-11-16 from idea 111 (owner request: make idea 111 earn its saving); gate unchanged, the reading (the table arm is the gated learned arm, lookup inside the timed pass) is the owner's to confirm (plan_instance_culling_table.md section 2); the geometry-filled table is at least as fast with no more wrong drops in T100k, T250k, T500k (the network is unearned)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.0 | 0.0 % | build / structure / search |
| build | 38.3 | 11.1 % | build / structure / search |
| timing | 306.6 | 88.8 % | timed work (draw / traversal / decision) |
| score | 0.5 | 0.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 306.6 | 88.8 % |
| build / structure / search | 38.3 | 11.1 % |
| scoring / report | 0.5 | 0.1 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
