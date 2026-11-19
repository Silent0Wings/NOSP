# Failure audit (automatic first pass): 144_structure_kmeans_density (full)

Verdict: **FAIL** (1 / 3)  
Detail: every mesh must satisfy seen_ok >= 1 and seen_ci_ok >= 1 and unseen_ok >= 1: 1/3 pass; gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 71's original gate is printed beside it as a reported reading and decides nothing

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| inputs | 0.3 | 1.4 % | data / inputs |
| headroom | 0.3 | 1.4 % | scoring / report |
| density | 9.7 | 44.5 % | build / structure / search |
| score | 10.7 | 49.1 % | scoring / report |
| timing | 0.8 | 3.7 % | timed work (draw / traversal / decision) |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| scoring / report | 11.0 | 50.5 % |
| build / structure / search | 9.7 | 44.5 % |
| timed work (draw / traversal / decision) | 0.8 | 3.7 % |
| data / inputs | 0.3 | 1.4 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 13 metric(s) are identical across every seed (e.g. `k_bunny_cap_holdout`): the seed may not reach the method (or the method has no randomness; then it is fine)
- **count_vs_time** (gate_baseline): even the near-free table path is slower than the baseline in measured time: the walk itself loses, so the count-based gate and the timed reading disagree

First guess of the cause (not a decision): harness_bug, gate_baseline

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
