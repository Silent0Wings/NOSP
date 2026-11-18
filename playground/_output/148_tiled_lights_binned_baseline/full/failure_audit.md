# Failure audit (automatic first pass): 148_tiled_lights_binned_baseline (full)

Verdict: **INCOMPLETE** (None / None)  
Detail: BLOCKED: T100k: the table serves 33.02 % of the held-out views, under 50 % (it does not cover the views); T250k: the table serves 33.64 % of the held-out views, under 50 % (it does not cover the views); T500k: the table serves 32.41 % of the held-out views, under 50 % (it does not cover the views)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.4 | 0.0 % | build / structure / search |
| precheck | 440.1 | 32.3 % | scoring / report |
| time | 922.5 | 67.7 % | timed work (draw / traversal / decision) |
| verify | 0.1 | 0.0 % | other |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 922.5 | 67.7 % |
| scoring / report | 440.1 | 32.3 % |
| build / structure / search | 0.4 | 0.0 % |
| other | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
