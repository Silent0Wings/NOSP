# Failure audit (automatic first pass): 156_structure_walk_time_check (full)

Verdict: **FAIL** (3 / 4)  
Detail: every mesh x config must satisfy structures_not_timed == 0 and views_missing == 0 and hit_mismatch == 0 and aa_abs_error <= 0.01: 3/4 pass; Gate DECLARED: confirmed by the owner 2026-11-18 (multiple choice) (plan_structure_walk_time_check.md section 3)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| build | 3.2 | 0.7 % | build / structure / search |
| poses | 0.3 | 0.1 % | data / inputs |
| estimate | 0.0 | 0.0 % | other |
| measure | 428.8 | 99.0 % | timed work (draw / traversal / decision) |
| score | 0.8 | 0.2 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 428.8 | 99.0 % |
| build / structure / search | 3.2 | 0.7 % |
| scoring / report | 0.8 | 0.2 % |
| data / inputs | 0.3 | 0.1 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
