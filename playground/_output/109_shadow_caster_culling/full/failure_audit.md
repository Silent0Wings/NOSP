# Failure audit (automatic first pass): 109_shadow_caster_culling (full)

Verdict: **INCOMPLETE** (None / None)  
Detail: BLOCKED: T100k_3, shell 1.75: the light-frustum culling keeps 94.5 % of the groups, above 90 % (it does no work at these light poses)

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| tool | 0.1 | 0.0 % | build / structure / search |
| tree | 5.0 | 0.6 % | build / structure / search |
| poses | 0.1 | 0.0 % | data / inputs |
| labels | 147.7 | 18.8 % | data / inputs |
| train | 56.3 | 7.2 % | training |
| masks | 25.6 | 3.3 % | inference (untimed) |
| draw | 550.2 | 70.0 % | timed work (draw / traversal / decision) |
| guard | 0.6 | 0.1 % | other |
| score | 0.1 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 550.2 | 70.0 % |
| data / inputs | 147.8 | 18.8 % |
| training | 56.3 | 7.2 % |
| inference (untimed) | 25.6 | 3.3 % |
| build / structure / search | 5.1 | 0.6 % |
| other | 0.6 | 0.1 % |
| scoring / report | 0.1 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
