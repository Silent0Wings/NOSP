# Idea 168: scene stored tables, summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden groups and pixels) are reported only.

Gated arm for reported_arms.json: t145 (the fastest table arm that passes at every size; t145 when none passes).

## Declared gate: one verdict per table arm

| table arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| t145 | 0.5303 | 0.5850 | 0.8149 | 0.8184 | PASS |
| t147 | 1.1222 | 1.2430 | 1.6699 | 1.8112 | FAIL |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99807 | 0.00193 | 0.00178 | 6 | yes |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 148.9 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | obj_frustum_b | 148.8 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | t145 | 121.3 | 0.5303 | 0.8149 | 5.45 | 5.45 | 869029 | 13659 | 0.12 | 2.160 % |
| S10 | t147 | 256.8 | 1.1222 | 1.6699 | 5.45 | 5.45 | 735476 | 11815 | 0.12 | 2.160 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 201.5 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 86.7 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | obj_frustum_b | 86.6 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | t145 | 72.7 | 0.3617 | 0.8342 | 2.36 | 2.36 | 460916 | 7245 | 0.00 | 0.678 % |
| S10 | t147 | 146.4 | 0.7283 | 1.6734 | 2.36 | 2.36 | 383946 | 6188 | 0.00 | 0.678 % |

## Drawn-pixel check per scene size (what each table arm really draws; reported only)

| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows | offlist groups |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | t145 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |

## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)

### t145: beats both baselines on every path set and size measured (2 of 2 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.3617 | 0.8342 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5303 | 0.8149 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

### t147: beats both baselines on none of the 2 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.7283 | 1.6734 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.1222 | 1.6699 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | 245.0 | 245.0 | 0.13 |
| S10 | obj_frustum | 148.9 | 211.2 | 211.2 | 0.19 |
| S10 | obj_frustum_b | 148.8 | 211.2 | 211.2 | 0.19 |
| S10 | t145 | 121.3 | 174.6 | 174.6 | 0.43 |
| S10 | t147 | 256.8 | 389.4 | 389.4 | 112.46 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- 'Frustum kept' is the per-object frustum count; 'objects drawn' is the objects with at least one group drawn.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
- The table arms draw through the GPU's indirect multi-draw; the draw count's maximum is each row's own command count.
