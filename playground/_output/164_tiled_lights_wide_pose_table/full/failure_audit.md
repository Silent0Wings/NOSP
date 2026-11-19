# Failure audit (automatic first pass): 164_tiled_lights_wide_pose_table (full)

Verdict: **INCOMPLETE** (None / None)  
Detail: NO COMPLETED QUICK RUN: the full run is not started (run the quick mode first, it writes estimate.json)

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.4 | 100.0 % | build / structure / search |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 0.4 | 100.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
