# Failure audit (automatic first pass): 173_scene_table_gpu_bins (full)

Verdict: **INCOMPLETE** (3 / 3)  
Detail: usable; room for GPU bins: yes; S10: oracle against t145 median 0.8968, upper 0.9051; S40: oracle against t145 median 0.9020, upper 0.9214; S160: oracle against t145 median 0.9009, upper 0.9071; MEASUREMENT ONLY (owner_decisions items 184 (1) and 186): the room for GPU bins. No pass or fail; no winner can come out of this step.

## Breakdown (breakdown.json)

| category | time (per frame, us) | share |
|---|---:|---:|
| decision_inference | not measured | - |
| feature_building | not measured | - |
| search | not measured | - |
| traversal | 1.4 | 0.1 % |
| draw | 1512.6 | 99.9 % |
| fallback | not measured | - |
| scoring | not measured | - |

Total measured: 1514.0 us (per frame).

Oracle gap: not measured.

| path | share of views |
|---|---:|
| walk_through | 66.7 % |
| slow | 33.3 % |

Notes: obj_frustum at S160, walk-through mix: draw = max(GPU, submit) per frame, traversal = the host's per-object frustum test; medians over runs; path shares by path count

First guess from the breakdown: largest category `draw`.

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.7 | 0.1 % | data / inputs |
| tool | 19.7 | 3.4 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| timing | 524.5 | 91.7 % | timed work (draw / traversal / decision) |
| score | 27.3 | 4.8 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 524.5 | 91.7 % |
| scoring / report | 27.3 | 4.8 % |
| build / structure / search | 19.7 | 3.4 % |
| data / inputs | 0.7 | 0.1 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
