# Failure audit (automatic first pass): 142_selection_regret_vs_single (full)

Verdict: **PASS** (6 / 6)  
Detail: every seed x split must satisfy excess_vs_best_single_limit <= 0: 6/6 pass; gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 46's original gate is a reported reading and decides nothing

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| poses | 0.2 | 0.0 % | data / inputs |
| select | 1788.9 | 92.8 % | build / structure / search |
| precheck | 0.1 | 0.0 % | scoring / report |
| train | 114.1 | 5.9 % | training |
| score | 3.8 | 0.2 % | scoring / report |
| bake | 2.1 | 0.1 % | build / structure / search |
| timing | 18.0 | 0.9 % | timed work (draw / traversal / decision) |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 1791.0 | 92.9 % |
| training | 114.1 | 5.9 % |
| timed work (draw / traversal / decision) | 18.0 | 0.9 % |
| scoring / report | 3.9 | 0.2 % |
| data / inputs | 0.2 | 0.0 % |

## Flags (recorded numbers that need a look)

- **path_share** (harness_bug) x3: `share_network_interleaved` = 0: this path was never used (0 %); check the rule that routes views to it
- **path_share** (harness_bug) x3: `share_local_single_interleaved` = 1: this path was used for every view (100 %); check the rule that routes views to it
- **path_share** (harness_bug) x3: `share_network_cap_holdout` = 0: this path was never used (0 %); check the rule that routes views to it
- **path_share** (harness_bug) x3: `share_local_single_cap_holdout` = 1: this path was used for every view (100 %); check the rule that routes views to it
- **seeds_identical** (harness_bug): 13 metric(s) are identical across every seed (e.g. `baked_ratio_vs_best_single_cap_holdout`): the seed may not reach the method (or the method has no randomness; then it is fine)
- **count_vs_time** (gate_baseline): even the near-free table path is slower than the baseline in measured time: the walk itself loses, so the count-based gate and the timed reading disagree

First guess of the cause (not a decision): harness_bug, gate_baseline

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
