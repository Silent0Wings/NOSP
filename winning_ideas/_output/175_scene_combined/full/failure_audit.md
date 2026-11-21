# Failure audit (automatic first pass): 175_scene_combined (full)

Verdict: **PASS** (2 / 2)  
Detail: at least one combined arm must satisfy med_plain < 1 and hi_plain < 1 and med_all_all < 1 and hi_all_all < 1: 2/2 pass; DECLARED by the owner's answers (owner_decisions items 159 (o), 184 (9), 199): each combined arm is its own verdict unit; an arm passes when, at S10, S40 and S160, its whole frame time is below plain AND below all_all on the walk-through mix with a fixed sun, worst of the 3 seeds. Holes are reported only.

## Breakdown (breakdown.json)

| category | time (per frame, us) | share |
|---|---:|---:|
| decision_inference | not measured | - |
| feature_building | not measured | - |
| search | not measured | - |
| traversal | 3.8 | 0.1 % |
| draw | 6527.5 | 99.9 % |
| fallback | not measured | - |
| scoring | not measured | - |

Total measured: 6531.3 us (per frame).

Oracle gap: not measured.

| path | share of views |
|---|---:|
| walk_through | 44.4 % |
| slow | 22.2 % |
| fast | 22.2 % |
| in_place | 11.1 % |

Notes: plain at S160, walk-through mix: draw = max(GPU, submit) per frame, traversal = the host's per-object frustum test and the sun pass's row lookups; medians over runs; path shares by path count

First guess from the breakdown: largest category `draw`.

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 2.0 | 0.1 % | data / inputs |
| tool | 235.5 | 7.8 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| timing | 2766.8 | 91.9 % | timed work (draw / traversal / decision) |
| score | 6.0 | 0.2 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 2766.8 | 91.9 % |
| build / structure / search | 235.5 | 7.8 % |
| scoring / report | 6.0 | 0.2 % |
| data / inputs | 2.0 | 0.1 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
