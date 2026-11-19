# Failure audit (automatic first pass): 41_recursive_node_wise_with_memory (full)

Verdict: **FAIL** (None / None)  
Detail: stopped early: the measured-residual upper bound does not reach 0.99: seed 1337 0.99576, seed 7 0.99956, seed 42 0.99509; PROVISIONAL: the gate's thresholds await owner confirmation

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| dataset | 0.0 | 0.0 % | data / inputs |
| labels | 69.5 | 12.2 % | data / inputs |
| train_bound | 484.1 | 84.9 % | training |
| score_bound | 16.8 | 2.9 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 484.1 | 84.9 % |
| data / inputs | 69.5 | 12.2 % |
| scoring / report | 16.8 | 2.9 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
