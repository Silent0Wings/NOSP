# Failure audit (automatic first pass): 166_real_scene_harness (quick)

Verdict: **ERROR** (None / None)  
Detail: cannot read the pyramid check for S10|mix_1: see 04_paths/logs/pyr_S10_mix_1.log

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.1 | 6.2 % | data / inputs |
| tool | 1.5 | 93.8 % | build / structure / search |
| scene | 0.0 | 0.0 % | data / inputs |

| category | seconds | share |
|---|---:|---:|
| build / structure / search | 1.5 | 93.8 % |
| data / inputs | 0.1 | 6.2 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
