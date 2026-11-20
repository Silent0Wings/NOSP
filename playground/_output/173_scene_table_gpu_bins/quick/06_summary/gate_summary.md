# Idea 173 (step 1, measurement): scene stored tables with GPU bins, summary (QUICK RUN (wiring and control only; never a result))

MEASUREMENT ONLY (owner_decisions items 184 (1) and 186). No pass or fail; no winner can come out of this step.

Usable: yes (the A/A control holds at every size and every row is present)

DECISION: room for GPU bins: yes

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden groups and pixels) are reported only. The oracle (t147_oracle) knows the camera path in advance: it is an upper limit, not a method.

## Oracle against t145 and obj_frustum (walk-through mix, median and 95 % upper end, worst of the seeds)

| size | oracle vs t145 median | upper | oracle vs obj_frustum median | upper | at least 2 % faster than t145 with upper below 1 |
|---|---:|---:|---:|---:|---|
| S10 | 0.8902 | 0.9038 | 0.7265 | 0.7294 | yes |

## Counts per frame (untimed stats pass; the walk-through mix)

| size | arm | draw calls | indirect commands | index ranges | triangles | bin tests | bin cone tests |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 10.00 | 0.00 | 10.00 | 2258560 | - | - |
| S10 | obj_frustum | 5.45 | 0.00 | 5.45 | 1233135 | - | - |
| S10 | obj_frustum_b | 5.45 | 0.00 | 5.45 | 1233135 | - | - |
| S10 | t145 | 5.45 | 1152.11 | 1152.11 | 869029 | - | - |
| S10 | t147 | 5.45 | 0.00 | 1966.85 | 735476 | 5.45 | 7730.79 |
| S10 | t147_oracle | 5.45 | 1966.85 | 1966.85 | 735476 | - | - |

## Gate-shaped rows (measurement: no pass or fail)

| table arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum |
|---|---:|---:|---:|---:|
| t145 | 0.5314 | 0.5850 | 0.8162 | 0.8319 |
| t147 | 1.0664 | 1.2032 | 1.6283 | 1.6663 |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00087 | 0.00087 | 0.00130 | 6 | yes |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.5 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 148.8 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | obj_frustum_b | 148.9 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | t145 | 121.4 | 0.5314 | 0.8162 | 5.45 | 5.45 | 869029 | 13659 | 0.12 | 2.160 % |
| S10 | t147 | 243.7 | 1.0664 | 1.6283 | 5.45 | 5.45 | 735476 | 11815 | 0.12 | 2.160 % |
| S10 | t147_oracle (ORACLE, not a method) | 108.1 | - | - | 5.45 | 5.45 | 735476 | - | - | - |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 201.8 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 86.6 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | obj_frustum_b | 86.8 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | t145 | 71.7 | 0.3558 | 0.8237 | 2.36 | 2.36 | 460916 | 7245 | 0.00 | 0.678 % |
| S10 | t147 | 142.9 | 0.7090 | 1.6385 | 2.36 | 2.36 | 383946 | 6188 | 0.00 | 0.678 % |
| S10 | t147_oracle (ORACLE, not a method) | 61.5 | - | - | 2.36 | 2.36 | 383946 | - | - | - |

## Drawn-pixel check per scene size (what each table arm really draws; reported only)

| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows | offlist groups |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | t145 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |

## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)

### t145: beats both baselines on every path set and size measured (2 of 2 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.3558 | 0.8237 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5314 | 0.8162 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

### t147: beats both baselines on none of the 2 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.7090 | 1.6385 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.0664 | 1.6283 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.5 | 244.3 | 244.3 | 0.13 |
| S10 | obj_frustum | 148.8 | 211.2 | 211.2 | 0.19 |
| S10 | obj_frustum_b | 148.9 | 211.3 | 211.3 | 0.19 |
| S10 | t145 | 121.4 | 174.4 | 174.4 | 0.43 |
| S10 | t147 | 243.7 | 371.6 | 371.6 | 105.84 |
| S10 | t147_oracle | 108.1 | 155.0 | 155.0 | 0.42 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- Draw calls: GL draw calls per frame (t145 and the oracle: one indirect multi-draw per kept object; t147: one multi-draw per kept object with ranges). Indirect commands: entries of GPU command buffers (t145 rows, the oracle's ready lists); t147 passes its ranges as host arrays, so 0. Index ranges: ranges drawn.
- Bin tests: t147's per-object bin tests per frame; bin cone tests: the cone tests of the mixed groups' bins.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
