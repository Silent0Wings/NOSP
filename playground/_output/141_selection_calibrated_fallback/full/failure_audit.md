# Failure audit (automatic first pass): 141_selection_calibrated_fallback (full)

Verdict: **FAIL** (4 / 6)  
Detail: every seed x split must satisfy excess_vs_global_best_limit <= 0 and excess_vs_selector_limit <= 0: 4/6 pass; gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 40's original gate is a reported reading and decides nothing

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| pins | 0.0 | 0.0 % | data / inputs |
| poses | 0.2 | 0.0 % | data / inputs |
| select | 1774.2 | 95.5 % | build / structure / search |
| train | 39.9 | 2.1 % | training |
| calibrate | 5.8 | 0.3 % | training |
| score | 10.3 | 0.6 % | scoring / report |
| timing | 27.9 | 1.5 % | timed work (draw / traversal / decision) |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 1774.2 | 95.5 % |
| training | 45.7 | 2.5 % |
| timed work (draw / traversal / decision) | 27.9 | 1.5 % |
| scoring / report | 10.3 | 0.6 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- **path_share** (harness_bug) x2: `share_network_cap_holdout` = 1: this path was used for every view (100 %); check the rule that routes views to it
- **count_vs_time** (gate_baseline): even the near-free table path is slower than the baseline in measured time: the walk itself loses, so the count-based gate and the timed reading disagree

First guess of the cause (not a decision): harness_bug, gate_baseline

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
