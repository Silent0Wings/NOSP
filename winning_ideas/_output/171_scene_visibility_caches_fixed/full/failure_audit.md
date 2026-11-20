# Failure audit (automatic first pass): 171_scene_visibility_caches_fixed (full)

Verdict: **PASS** (3 / 3)  
Detail: at least one cache arm must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o) and 161-167): each cache arm is its own verdict unit; at least one cache arm passes. Holes are reported only.

## Breakdown (breakdown.json)

| category | time (per frame, us) | share |
|---|---:|---:|
| decision_inference | not measured | - |
| feature_building | not measured | - |
| search | not measured | - |
| traversal | 1.2 | 0.1 % |
| draw | 1511.2 | 99.9 % |
| fallback | not measured | - |
| scoring | not measured | - |

Total measured: 1512.3 us (per frame).

Oracle gap: not measured.

| path | share of views |
|---|---:|
| walk_through | 44.4 % |
| slow | 22.2 % |
| fast | 22.2 % |
| in_place | 11.1 % |

Notes: obj_frustum at S160, walk-through mix: draw = max(GPU, submit) per frame, traversal = the host's per-object frustum test; medians over runs; path shares by path count

First guess from the breakdown: largest category `draw`.

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| tool | 19.9 | 2.7 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| timing | 704.0 | 96.7 % | timed work (draw / traversal / decision) |
| score | 4.0 | 0.5 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 704.0 | 96.7 % |
| build / structure / search | 19.9 | 2.7 % |
| scoring / report | 4.0 | 0.5 % |
| data / inputs | 0.2 | 0.0 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
