# Failure audit (automatic first pass): 42_recursive_node_wise_beam_search (full)

Verdict: **FAIL** (0 / 3)  
Detail: every seed must satisfy ratio_vs_greedy <= 0.98: 0/3 pass; PROVISIONAL: the gate's threshold awaits owner confirmation

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| labels | 22.1 | 13.9 % | data / inputs |
| train | 70.8 | 44.4 % | training |
| expand | 5.2 | 3.3 % | other |
| trace | 42.7 | 26.8 % | timed work (draw / traversal / decision) |
| score_arms | 8.0 | 5.0 % | scoring / report |
| parity | 10.7 | 6.7 % | other |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 70.8 | 44.4 % |
| timed work (draw / traversal / decision) | 42.7 | 26.8 % |
| data / inputs | 22.1 | 13.9 % |
| other | 15.9 | 10.0 % |
| scoring / report | 8.0 | 5.0 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 2 metric(s) are identical across every seed (e.g. `trees_traced_per_view_k2`): the seed may not reach the method (or the method has no randomness; then it is fine)

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
