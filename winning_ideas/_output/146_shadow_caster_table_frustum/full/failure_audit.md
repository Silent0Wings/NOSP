# Failure audit (automatic first pass): 146_shadow_caster_table_frustum (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_frustum < 1 and ci_upper_vs_frustum < 1 and median_ratio_vs_frustum_tree < 1 and ci_upper_vs_frustum_tree < 1: 3/3 pass; DECLARED: confirmed by the owner 2026-11-18 (multiple choice): the table must beat the flat and the box-tree frustum baselines. Gate first declared 2026-11-17 by the builder from the owner's brief for idea 109's fixed variant (keep list AND light frustum, a table over light poses, more light poses, every decision and hand-off cost counted, holes reported and not gated), before any run (plan_shadow_caster_table_frustum.md section 2)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 2.6 | 0.2 % | build / structure / search |
| room | 105.4 | 6.5 % | other |
| estimate | 0.0 | 0.0 % | other |
| poses | 1.4 | 0.1 % | data / inputs |
| labels | 1050.3 | 64.4 % | data / inputs |
| table | 6.7 | 0.4 % | build / structure / search |
| draw | 463.0 | 28.4 % | timed work (draw / traversal / decision) |
| score | 0.3 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| data / inputs | 1051.7 | 64.5 % |
| timed work (draw / traversal / decision) | 463.0 | 28.4 % |
| other | 105.4 | 6.5 % |
| build / structure / search | 9.3 | 0.6 % |
| scoring / report | 0.3 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
