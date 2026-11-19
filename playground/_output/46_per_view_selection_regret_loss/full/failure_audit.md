# Failure audit (automatic first pass): 46_per_view_selection_regret_loss (full)

Verdict: **FAIL** (0 / 6)  
Detail: every seed x split must satisfy ratio_vs_global_best <= 0.985 and ratio_vs_ce <= 1: 0/6 pass; PROVISIONAL: the gate's thresholds await owner confirmation

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| poses | 0.2 | 0.0 % | data / inputs |
| select | 321.4 | 70.8 % | build / structure / search |
| precheck | 0.1 | 0.0 % | scoring / report |
| train | 132.1 | 29.1 % | training |
| score | 0.4 | 0.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 321.4 | 70.8 % |
| training | 132.1 | 29.1 % |
| scoring / report | 0.5 | 0.1 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 4 metric(s) are identical across every seed (e.g. `ratio_vs_ce_cap_holdout`): the seed may not reach the method (or the method has no randomness; then it is fine)

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
