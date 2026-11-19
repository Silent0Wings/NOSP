# Failure audit (automatic first pass): 65_structure_bucket_table (full)

Verdict: **FAIL** (2 / 6)  
Detail: every mesh x split must satisfy ratio_vs_best_single <= 0.97: 2/6 pass; Gate declared by the owner on 2026-11-08 (owner_decisions.md, round 10), before any code or run

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| poses | 0.9 | 0.0 % | data / inputs |
| select | 3778.8 | 100.0 % | build / structure / search |
| score | 0.4 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 3778.8 | 100.0 % |
| data / inputs | 0.9 | 0.0 % |
| scoring / report | 0.4 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
