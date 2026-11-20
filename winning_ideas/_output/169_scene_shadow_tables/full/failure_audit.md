# Failure audit (automatic first pass): 169_scene_shadow_tables (full)

Verdict: **PASS** (3 / 3)  
Detail: every scene size must satisfy med_shadow_all < 1 and hi_shadow_all < 1 and med_grp_frustum_tuned < 1 and hi_grp_frustum_tuned < 1: 3/3 pass; DECLARED by the owner's scene-test answers (owner_decisions items 159 (o), 184 (2), 187, 190): one verdict unit per scene size; the table arm t_sun passes at every size. Wrongly dropped casters and texels are reported only.

## Breakdown (breakdown.json)

| category | time (per frame, us) | share |
|---|---:|---:|
| decision_inference | not measured | - |
| feature_building | not measured | - |
| search | not measured | - |
| traversal | 1389.4 | 21.0 % |
| draw | 5223.3 | 79.0 % |
| fallback | not measured | - |
| scoring | not measured | - |

Total measured: 6612.7 us (per frame).

Oracle gap: not measured.

| path | share of views |
|---|---:|
| fixed | 100.0 % |

Notes: grp_frustum_tuned at S160, fixed sun: draw = max(GPU, submit) per frame, traversal = the host's per-object group test; medians over the timed rounds and suns

First guess from the breakdown: largest category `draw`.

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.2 | 0.0 % | data / inputs |
| tables | 17.7 | 4.0 % | build / structure / search |
| tool | 38.5 | 8.8 % | build / structure / search |
| estimate | 0.0 | 0.0 % | other |
| timing | 377.2 | 86.0 % | timed work (draw / traversal / decision) |
| score | 5.0 | 1.1 % | scoring / report |
| summary | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| timed work (draw / traversal / decision) | 377.2 | 86.0 % |
| build / structure / search | 56.2 | 12.8 % |
| scoring / report | 5.0 | 1.1 % |
| data / inputs | 0.2 | 0.0 % |
| other | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
