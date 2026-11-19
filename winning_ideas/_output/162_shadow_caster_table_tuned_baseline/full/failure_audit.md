# Failure audit (automatic first pass): 162_shadow_caster_table_tuned_baseline (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_frustum_tuned < 1 and ci_upper_vs_frustum_tuned < 1 and median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass; DECLARED under the owner's standard-gate authorisation (PLAYGROUND_RULES sections 16 and 17, owner_decisions items 138 and 140): the table must beat the tuned flat frustum AND the whole-mesh draw, per tier. The tuned loop has no data-dependent setting; it is frozen before any verdict run and tuned on no held-out pose. Declared before any run (plan_shadow_caster_table_tuned_baseline.md).

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 2.7 | 0.5 % | build / structure / search |
| room | 113.0 | 19.4 % | other |
| estimate | 0.0 | 0.0 % | other |
| poses | 1.5 | 0.3 % | data / inputs |
| labels | 20.7 | 3.5 % | data / inputs |
| table | 6.6 | 1.1 % | build / structure / search |
| draw | 438.8 | 75.2 % | timed work (draw / traversal / decision) |
| score | 0.3 | 0.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 438.8 | 75.2 % |
| other | 113.0 | 19.4 % |
| data / inputs | 22.2 | 3.8 % |
| build / structure / search | 9.3 | 1.6 % |
| scoring / report | 0.3 | 0.1 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
