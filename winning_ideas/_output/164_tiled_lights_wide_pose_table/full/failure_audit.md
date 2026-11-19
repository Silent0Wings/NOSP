# Failure audit (automatic first pass): 164_tiled_lights_wide_pose_table (full)

Verdict: **PASS** (3 / 3)  
Detail: every tier must satisfy median_ratio_vs_binned < 1 and ci_upper_vs_binned < 1 and median_ratio_vs_plain < 1 and ci_upper_vs_plain < 1 and missed_pairs <= 0: 3/3 pass; DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, PLAYGROUND_RULES sections 16 and 17); PASS UNEARNED in T100k (the table lists hold 359.4 % more pairs than the exact lists); T250k (the table lists hold 374.5 % more pairs than the exact lists); T500k (the table lists hold 378.5 % more pairs than the exact lists)

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.4 | 0.0 % | build / structure / search |
| guard | 0.0 | 0.0 % | other |
| time | 1737.8 | 100.0 % | timed work (draw / traversal / decision) |
| estimate | 0.0 | 0.0 % | other |
| verify | 0.1 | 0.0 % | other |
| score | 0.3 | 0.0 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 1737.8 | 100.0 % |
| build / structure / search | 0.4 | 0.0 % |
| scoring / report | 0.3 | 0.0 % |
| other | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
