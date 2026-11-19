# Idea 167: scene visibility caches, summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden parts) are reported only.

## Declared gate: one verdict per cache arm

| arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| v3 | 0.3996 | 0.4289 | 0.5947 | 0.6594 | PASS |
| v2 | 0.4126 | 0.4858 | 0.6424 | 0.6678 | PASS |
| onion4 | 0.3813 | 0.4281 | 0.5711 | 0.6268 | PASS |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00047 | 0.00047 | 0.00506 | 6 | NO |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | - | 1.5362 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 148.9 | 0.6510 | - | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | obj_frustum_b | 148.9 | 0.6509 | 0.9999 | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | v3 | 91.8 | 0.3996 | 0.5947 | 5.45 | 5.45 | 356976 | 8252 | 0.34 | 93.5 % | 23.014 % |
| S10 | v2 | 94.4 | 0.4126 | 0.6424 | 5.45 | 5.45 | 309140 | 9306 | 0.43 | 91.8 % | 22.539 % |
| S10 | onion4 | 87.2 | 0.3813 | 0.5711 | 5.45 | 5.45 | 310934 | 9267 | 0.26 | 94.9 % | 22.851 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 202.1 | - | 2.3260 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 87.5 | 0.4334 | - | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | obj_frustum_b | 87.1 | 0.4315 | 0.9961 | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | v3 | 65.0 | 0.3222 | 0.7398 | 2.36 | 2.36 | 295245 | 5089 | 0.20 | 91.5 % | 17.090 % |
| S10 | v2 | 75.0 | 0.3717 | 0.8516 | 2.36 | 2.36 | 297331 | 5245 | 0.30 | 86.9 % | 16.633 % |
| S10 | onion4 | 63.8 | 0.3164 | 0.7258 | 2.36 | 2.36 | 298154 | 5248 | 0.17 | 92.8 % | 17.079 % |

## Conditional results (decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs draw_all | vs obj_frustum | condition |
|---|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | onion4 | 0.3164 | 0.7258 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | slow (0.165 deg per frame) | v2 | 0.3717 | 0.8516 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | slow (0.165 deg per frame) | v3 | 0.3222 | 0.7398 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | onion4 | 0.3813 | 0.5711 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | v2 | 0.4126 | 0.6424 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | v3 | 0.3996 | 0.5947 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | 244.4 | 244.4 | 0.19 |
| S10 | obj_frustum | 148.9 | 211.2 | 211.2 | 0.25 |
| S10 | obj_frustum_b | 148.9 | 211.3 | 211.3 | 0.25 |
| S10 | v3 | 91.8 | 118.8 | 118.8 | 2.05 |
| S10 | v2 | 94.4 | 125.2 | 125.2 | 1.70 |
| S10 | onion4 | 87.2 | 114.3 | 114.3 | 1.75 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty caches.
- 'Objects drawn' is the number of objects with at least one part drawn (read back); 'frustum kept' is the per-object frustum count. They are not the same column (owner item 168).
- Holes are measured against the tool's exact per-object reference (same object-frame camera); reported only.
- Triangles drawn of a cache arm are read back from its indirect commands (index count / 3).
