# Failure audit (automatic first pass): 174_scene_table_gpu_bins_pass (full)

Verdict: **PASS** (3 / 3)  
Detail: every scene size must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass

## Breakdown (breakdown.json)

| category | time (per frame, us) | share |
|---|---:|---:|
| decision_inference | not measured | - |
| feature_building | not measured | - |
| search | not measured | - |
| traversal | 1.2 | 0.1 % |
| draw | 1294.3 | 99.9 % |
| fallback | not measured | - |
| scoring | not measured | - |

Total measured: 1295.5 us (per frame).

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
| tool | 29.3 | 3.7 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| timing | 724.9 | 92.7 % | timed work (draw / traversal / decision) |
| score | 27.3 | 3.5 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 724.9 | 92.7 % |
| build / structure / search | 29.3 | 3.7 % |
| scoring / report | 27.3 | 3.5 % |
| data / inputs | 0.7 | 0.1 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
