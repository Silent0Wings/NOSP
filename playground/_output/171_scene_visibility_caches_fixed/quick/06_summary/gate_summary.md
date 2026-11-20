# Idea 171: scene visibility caches (fixed), summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden parts) are reported only.

## Declared gate: one verdict per cache arm

| arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| v3 | 0.4319 | 0.4666 | 0.6277 | 0.7101 | PASS |
| v2 | 0.4464 | 0.5158 | 0.6748 | 0.7281 | PASS |
| onion4 | 0.4125 | 0.4583 | 0.6092 | 0.6761 | PASS |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00216 | 0.00216 | 0.00297 | 6 | yes |

## Wrongly hidden parts and pixels (reported only, never a criterion)

Drawn-pixel check of the tool: the arm's own indirect draw of each frustum-kept object against the exact per-object reference, S10, path mix_1, seed 1337, 128 frames from empty caches.

| arm | hidden parts (share of visible parts) | hidden pixels (share of visible pixels) |
|---|---:|---:|
| v3 | 4.002 % | 0.376 % |
| v2 | 1.381 % | 0.117 % |
| onion4 | 1.421 % | 0.102 % |

Mixed-scene check: 0 differing object-frames of 2163 (the same object in the scene and alone, each cache arm).

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.7 | - | 1.5356 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 148.9 | 0.6512 | - | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | obj_frustum_b | 148.9 | 0.6511 | 0.9998 | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | v3 | 98.7 | 0.4319 | 0.6277 | 5.45 | 5.45 | 467396 | 7341 | 0.34 | 93.5 % | 3.233 % |
| S10 | v2 | 102.1 | 0.4464 | 0.6748 | 5.45 | 5.45 | 497881 | 7818 | 0.43 | 91.8 % | 1.433 % |
| S10 | onion4 | 94.3 | 0.4125 | 0.6092 | 5.45 | 5.45 | 496640 | 7799 | 0.26 | 94.9 % | 1.460 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 200.5 | - | 2.3304 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 86.6 | 0.4324 | - | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | obj_frustum_b | 86.8 | 0.4333 | 1.0022 | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | v3 | 67.0 | 0.3349 | 0.7720 | 2.36 | 2.36 | 313003 | 4915 | 0.20 | 91.5 % | 1.330 % |
| S10 | v2 | 76.6 | 0.3831 | 0.8812 | 2.36 | 2.36 | 320932 | 5040 | 0.30 | 86.9 % | 1.132 % |
| S10 | onion4 | 65.8 | 0.3290 | 0.7577 | 2.36 | 2.36 | 320841 | 5038 | 0.17 | 92.8 % | 1.133 % |

## Conditional results (decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs draw_all | vs obj_frustum | beats both baselines |
|---|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | onion4 | 0.3290 | 0.7577 | yes |
| S10 | slow (0.165 deg per frame) | v2 | 0.3831 | 0.8812 | yes |
| S10 | slow (0.165 deg per frame) | v3 | 0.3349 | 0.7720 | yes |
| S10 | walk_through (1.659 deg per frame) | onion4 | 0.4125 | 0.6092 | yes |
| S10 | walk_through (1.659 deg per frame) | v2 | 0.4464 | 0.6748 | yes |
| S10 | walk_through (1.659 deg per frame) | v3 | 0.4319 | 0.6277 | yes |

- v3: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame).
- v2: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame).
- onion4: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame).


## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.7 | 244.4 | 244.4 | 0.12 |
| S10 | obj_frustum | 148.9 | 211.3 | 211.3 | 0.19 |
| S10 | obj_frustum_b | 148.9 | 211.3 | 211.3 | 0.19 |
| S10 | v3 | 98.7 | 131.1 | 131.1 | 1.87 |
| S10 | v2 | 102.1 | 138.3 | 138.3 | 1.46 |
| S10 | onion4 | 94.3 | 128.0 | 128.0 | 1.55 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty caches.
- 'Objects drawn' is the number of objects with at least one part drawn (read back); 'frustum kept' is the per-object frustum count. They are not the same column (owner item 168).
- Holes are measured against the tool's exact per-object reference (same object-frame camera); reported only.
- Triangles drawn of a cache arm are read back from its indirect commands (index count / 3).
