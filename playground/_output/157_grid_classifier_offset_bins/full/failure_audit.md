# Failure audit (automatic first pass): 157_grid_classifier_offset_bins (full)

Verdict: **ERROR** (None / None)  
Detail: estimated above the limit of 1800 s: train_bins (2442 s); fix the stage before the run

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| dataset | 0.0 | 0.0 % | data / inputs |
| pca_dataset | 0.0 | 0.0 % | data / inputs |
| split | 0.1 | 4.2 % | other |
| geometry_features | 2.3 | 95.8 % | other |

| category | seconds | share |
|---|---:|---:|
| other | 2.4 | 100.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
