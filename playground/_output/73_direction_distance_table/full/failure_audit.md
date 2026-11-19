# Failure audit (automatic first pass): 73_direction_distance_table (full)

Verdict: **FAIL** (8 / 9)  
Detail: every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5: 8/9 pass; Gate declared before any code or run (plan_enhance_top_ideas.md, section 2; owner rounds 14 and 15)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| pins | 0.0 | 0.0 % | data / inputs |
| score | 1.1 | 100.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| scoring / report | 1.1 | 100.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
