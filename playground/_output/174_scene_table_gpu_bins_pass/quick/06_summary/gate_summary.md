# Idea 174: scene table with the GPU bin test, summary (QUICK RUN (wiring and control only; never a result))

Usable: yes (the A/A control holds at every size and every gate unit is present)

GATE: not evaluated in a quick run (one size only; the gate needs all three sizes of a full run).

Plain English; percentages are of the frame. Frame time = every cost inside the timed number (the per-frame upload, the compute pass, the barrier, the draws, the host decision). Holes (wrongly hidden groups and pixels) are reported only. t147_oracle knows the camera path in advance: it is an upper limit, not a method.

## Gate: t147_gpu per scene size (walk-through mix; median and 95 % upper end, worst of the seeds)

| size | vs draw_all median | upper | vs obj_frustum median | upper | passes |
|---|---:|---:|---:|---:|---|
| S10 | 0.5848 | 0.6318 | 0.8985 | 0.9461 | yes |

## Is the GPU bin test worth it?

t147_gpu against the stored table alone (t145, winner 168's arm), against the host bins (t147) and against the upper limit (t147_oracle); walk-through mix, median and upper end, worst of the seeds.

| size | vs t145 median | upper | vs t147 median | upper | vs t147_oracle median | upper |
|---|---:|---:|---:|---:|---:|---:|
| S10 | 1.1021 | 1.1360 | 0.5583 | 0.6073 | 1.2385 | 1.2956 |

- S10: slower than the table alone by 10.2 %: the pass costs more than the bins save.

The upper limit knows the camera path in advance: a result against it is a bound, not a result for the scene.

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99968 | 0.00032 | 0.00056 | 6 | yes |

## Per path set and scene size, every arm (frame time, what is drawn, what the pass touches)

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | triangles drawn | commands touched by the pass | commands drawn | draw calls | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | - | - | 10.00 | 2258560 | 0 | 0 | 10.00 | - | - | - |
| S10 | obj_frustum | 148.9 | - | - | 5.45 | 1233135 | 0 | 0 | 5.45 | - | - | - |
| S10 | obj_frustum_b | 148.8 | - | - | 5.45 | 1233135 | 0 | 0 | 5.45 | - | - | - |
| S10 | t145 | 121.4 | 0.5306 | 0.8153 | 5.45 | 869029 | 0 | 0 | 5.45 | 13659 | 0.12 | 2.160 % |
| S10 | t147 | 239.7 | 1.0476 | 1.6098 | 5.45 | 735476 | 0 | 0 | 5.45 | 11815 | 0.12 | 2.160 % |
| S10 | t147_oracle (ORACLE, not a method) | 108.0 | - | - | 5.45 | 735476 | 0 | 0 | 5.45 | - | - | - |
| S10 | t147_gpu | 133.8 | 0.5848 | 0.8985 | 5.45 | 735476 | 21807 | 17095 | 5.45 | 11815 | 0.12 | 2.160 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | triangles drawn | commands touched by the pass | commands drawn | draw calls | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 200.5 | - | - | 10.00 | 2258560 | 0 | 0 | 10.00 | - | - | - |
| S10 | obj_frustum | 87.2 | - | - | 2.36 | 680033 | 0 | 0 | 2.36 | - | - | - |
| S10 | obj_frustum_b | 87.2 | - | - | 2.36 | 680033 | 0 | 0 | 2.36 | - | - | - |
| S10 | t145 | 72.0 | 0.3602 | 0.8215 | 2.36 | 460916 | 0 | 0 | 2.36 | 7245 | 0.00 | 0.678 % |
| S10 | t147 | 137.9 | 0.6902 | 1.5693 | 2.36 | 383946 | 0 | 0 | 2.36 | 6188 | 0.00 | 0.678 % |
| S10 | t147_oracle (ORACLE, not a method) | 61.2 | - | - | 2.36 | 383946 | 0 | 0 | 2.36 | - | - | - |
| S10 | t147_gpu | 83.8 | 0.4185 | 0.9589 | 2.36 | 383946 | 11211 | 8687 | 2.36 | 6188 | 0.00 | 0.678 % |

## Drawn-pixel check per scene size (what each table arm really draws; reported only)

| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows | offlist groups |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | t145 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147_gpu | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |

## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)

### t145: beats both baselines on every path set and size measured (2 of 2 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.3602 | 0.8215 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5306 | 0.8153 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

### t147: beats both baselines on none of the 2 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.6902 | 1.5693 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.0476 | 1.6098 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

### t147_gpu: beats both baselines on every path set and size measured (2 of 2 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.4185 | 0.9589 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5848 | 0.8985 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |

## Time per frame, percentiles over the timed rounds (walk-through mix; per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | 244.4 | 244.4 | 0.13 |
| S10 | obj_frustum | 148.9 | 211.2 | 211.2 | 0.19 |
| S10 | obj_frustum_b | 148.8 | 211.2 | 211.2 | 0.19 |
| S10 | t145 | 121.4 | 174.6 | 174.6 | 0.42 |
| S10 | t147 | 239.7 | 368.5 | 368.5 | 104.76 |
| S10 | t147_oracle | 108.0 | 155.0 | 155.0 | 0.43 |
| S10 | t147_gpu | 133.8 | 179.9 | 179.9 | 0.54 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- Commands touched by the pass: the entries t147_gpu writes per frame (one per row entry of every kept object, zero counts included); commands drawn: the entries with a non-zero count (the draws of that frame).
- Draw calls: GL draw calls per frame (one indirect multi-draw per kept object for t145, t147_gpu and the oracle; t147: one multi-draw per kept object with ranges).
- Bin tests: t147's per-object bin tests per frame; bin cone tests: the cone tests of the mixed groups' bins.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
