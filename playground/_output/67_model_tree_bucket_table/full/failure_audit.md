# Failure audit (automatic first pass): 67_model_tree_bucket_table (full)

Verdict: **FAIL** (1 / 3)  
Detail: every mesh must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1: 1/3 pass; Gate declared in .ignore/implementation/plan_merge_ideas_66_70.md, section 67 (owner round 11), before any run

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| datasets | 421.4 | 6.4 % | data / inputs |
| poses | 0.4 | 0.0 % | data / inputs |
| labels | 1113.4 | 16.9 % | data / inputs |
| train | 2093.7 | 31.8 % | training |
| rollouts | 26.2 | 0.4 % | other |
| table | 2749.2 | 41.7 % | build / structure / search |
| score | 188.0 | 2.9 % | scoring / report |
| summary | 0.2 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 2749.2 | 41.7 % |
| training | 2093.7 | 31.8 % |
| data / inputs | 1535.2 | 23.3 % |
| scoring / report | 188.2 | 2.9 % |
| other | 26.2 | 0.4 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
