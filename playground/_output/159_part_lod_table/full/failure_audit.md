# Failure audit (automatic first pass): 159_part_lod_table (full)

Verdict: **FAIL** (None / None)  
Detail: stopped early: the best case (the margin labels drawn on the held-out views) leaves no room: T100k: 25.5 % of the best case's views are below the 40 dB floor (limit 10 %); T250k: 55.1 % of the best case's views are below the 40 dB floor (limit 10 %); T500k: 46.6 % of the best case's views are below the 40 dB floor (limit 10 %)

no breakdown.json (required for new ideas: tools/runq/breakdown.py)
## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 1.7 | 0.1 % | build / structure / search |
| poses | 1.6 | 0.1 % | data / inputs |
| estimate | 0.0 | 0.0 % | other |
| labels | 1583.3 | 99.8 % | data / inputs |
| table | 0.4 | 0.0 % | build / structure / search |

| category | seconds | share |
|---|---:|---:|
| data / inputs | 1584.9 | 99.9 % |
| build / structure / search | 2.1 | 0.1 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
