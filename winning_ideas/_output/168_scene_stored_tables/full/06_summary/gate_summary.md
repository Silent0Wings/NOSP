# Idea 168: scene stored tables, summary (FULL RUN)

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden groups and pixels) are reported only.

Gated arm for reported_arms.json: t145 (the fastest table arm that passes at every size; t145 when none passes).

## Declared gate: one verdict per table arm

| table arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| t145 | 0.5307 | 0.5901 | 0.8242 | 0.8361 | PASS |
| t147 | 1.0660 | 1.3423 | 1.9861 | 2.5372 | FAIL |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99997 | 0.00003 | 0.00094 | 27 | yes |
| S160 | 0.99996 | 0.00004 | 0.00179 | 27 | yes |
| S40 | 0.99975 | 0.00025 | 0.00166 | 27 | yes |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.7 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 148.8 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | obj_frustum_b | 148.9 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | t145 | 119.5 | 0.5228 | 0.8012 | 5.45 | 5.45 | 849481 | 13348 | 0.12 | 2.733 % |
| S10 | t147 | 240.9 | 1.0533 | 1.6219 | 5.45 | 5.45 | 723606 | 11620 | 0.12 | 2.733 % |
| S40 | draw_all | 886.0 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 459.0 | - | - | 17.77 | 17.77 | 3901780 | - | - | - |
| S40 | obj_frustum_b | 456.7 | - | - | 17.77 | 17.77 | 3901780 | - | - | - |
| S40 | t145 | 363.9 | 0.4118 | 0.8065 | 17.77 | 17.77 | 2706260 | 42542 | 7.94 | 2.075 % |
| S40 | t147 | 848.3 | 0.9608 | 1.8684 | 17.77 | 17.77 | 2327655 | 37491 | 7.94 | 2.075 % |
| S160 | draw_all | 3461.4 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 1506.8 | - | - | 72.25 | 72.25 | 17378200 | - | - | - |
| S160 | obj_frustum_b | 1506.5 | - | - | 72.25 | 72.25 | 17378200 | - | - | - |
| S160 | t145 | 1216.3 | 0.3488 | 0.8147 | 72.25 | 72.25 | 11817800 | 185711 | 52.12 | 3.110 % |
| S160 | t147 | 3228.0 | 0.9301 | 1.9401 | 72.25 | 72.25 | 10158500 | 163106 | 52.12 | 3.110 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 201.6 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 87.6 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | obj_frustum_b | 87.2 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | t145 | 70.6 | 0.3502 | 0.8080 | 2.36 | 2.36 | 457916 | 7197 | 0.00 | 0.734 % |
| S10 | t147 | 143.1 | 0.7111 | 1.6250 | 2.36 | 2.36 | 381632 | 6152 | 0.00 | 0.734 % |
| S40 | draw_all | 930.4 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 624.0 | - | - | 7.00 | 7.00 | 1778060 | - | - | - |
| S40 | obj_frustum_b | 622.6 | - | - | 7.00 | 7.00 | 1778060 | - | - | - |
| S40 | t145 | 499.5 | 0.5362 | 0.8018 | 7.00 | 7.00 | 1188943 | 18670 | 1.00 | 4.664 % |
| S40 | t147 | 1152.7 | 1.2328 | 1.8376 | 7.00 | 7.00 | 1038966 | 16658 | 1.00 | 4.664 % |
| S160 | draw_all | 3267.5 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 771.6 | - | - | 22.38 | 22.38 | 5942785 | - | - | - |
| S160 | obj_frustum_b | 772.1 | - | - | 22.38 | 22.38 | 5942785 | - | - | - |
| S160 | t145 | 617.1 | 0.1887 | 0.8039 | 22.38 | 22.38 | 4070165 | 63920 | 7.69 | 2.515 % |
| S160 | t147 | 1360.2 | 0.4154 | 1.7524 | 22.38 | 22.38 | 3510390 | 56358 | 7.69 | 2.515 % |

### fast (paths: fast_7, fast_8)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 229.6 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 161.0 | - | - | 5.88 | 5.88 | 1315970 | - | - | - |
| S10 | obj_frustum_b | 161.0 | - | - | 5.88 | 5.88 | 1315970 | - | - | - |
| S10 | t145 | 126.5 | 0.5509 | 0.7911 | 5.88 | 5.88 | 897548 | 14106 | 0.48 | 2.576 % |
| S10 | t147 | 271.7 | 1.1833 | 1.6795 | 5.88 | 5.88 | 774598 | 12466 | 0.48 | 2.576 % |
| S40 | draw_all | 870.7 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 485.0 | - | - | 17.45 | 17.45 | 4084310 | - | - | - |
| S40 | obj_frustum_b | 486.2 | - | - | 17.45 | 17.45 | 4084310 | - | - | - |
| S40 | t145 | 388.5 | 0.4477 | 0.8023 | 17.45 | 17.45 | 2817645 | 44277 | 8.23 | 2.654 % |
| S40 | t147 | 893.6 | 1.0196 | 1.8046 | 17.45 | 17.45 | 2424855 | 39010 | 8.23 | 2.654 % |
| S160 | draw_all | 3457.8 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 1411.7 | - | - | 25.69 | 25.69 | 7198210 | - | - | - |
| S160 | obj_frustum_b | 1410.5 | - | - | 25.69 | 25.69 | 7198210 | - | - | - |
| S160 | t145 | 1148.4 | 0.3314 | 0.8189 | 25.69 | 25.69 | 4952465 | 77758 | 8.19 | 2.959 % |
| S160 | t147 | 2715.3 | 0.7841 | 1.9286 | 25.69 | 25.69 | 4251695 | 68228 | 8.19 | 2.959 % |

### in_place (paths: inplace_9)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 190.3 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 90.4 | - | - | 2.20 | 2.20 | 706932 | - | - | - |
| S10 | obj_frustum_b | 90.1 | - | - | 2.20 | 2.20 | 706932 | - | - | - |
| S10 | t145 | 84.1 | 0.4405 | 0.9260 | 2.20 | 2.20 | 471825 | 7405 | 0.00 | 0.298 % |
| S10 | t147 | 161.5 | 0.8457 | 1.7823 | 2.20 | 2.20 | 409216 | 6571 | 0.00 | 0.298 % |
| S40 | draw_all | 888.8 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 495.8 | - | - | 12.31 | 12.31 | 3094750 | - | - | - |
| S40 | obj_frustum_b | 495.5 | - | - | 12.31 | 12.31 | 3094750 | - | - | - |
| S40 | t145 | 387.9 | 0.4364 | 0.7819 | 12.31 | 12.31 | 2055450 | 32292 | 3.53 | 5.143 % |
| S40 | t147 | 909.9 | 1.0238 | 1.8343 | 12.31 | 12.31 | 1771160 | 28502 | 3.53 | 5.143 % |
| S160 | draw_all | 3391.8 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 1243.4 | - | - | 36.88 | 36.88 | 8399140 | - | - | - |
| S160 | obj_frustum_b | 1243.0 | - | - | 36.88 | 36.88 | 8399140 | - | - | - |
| S160 | t145 | 999.9 | 0.2948 | 0.8005 | 36.88 | 36.88 | 5627110 | 88476 | 30.12 | 2.030 % |
| S160 | t147 | 2285.1 | 0.6737 | 1.8343 | 36.88 | 36.88 | 4841350 | 77816 | 30.12 | 2.030 % |

## Drawn-pixel check per scene size (what each table arm really draws; reported only)

| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows | offlist groups |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | t145 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S160 | t145 | 2.781 | 1.712 | 15125 | 3735870 | 0 | 0 |
| S160 | t147 | 2.781 | 1.712 | 15125 | 3735869 | 0 | 0 |
| S40 | t145 | 2.530 | 4.105 | 7903 | 2142990 | 0 | 0 |
| S40 | t147 | 2.530 | 4.105 | 7903 | 2142990 | 0 | 0 |

## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)

### t145: beats both baselines on every path set and size measured (12 of 12 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | fast (6.668 deg per frame) | 0.5509 | 0.7911 | beats both baselines on the fast path set at S10 (camera turn 6.668 deg per frame) |
| S10 | in_place (0.213 deg per frame) | 0.4405 | 0.9260 | beats both baselines on the in_place path set at S10 (camera turn 0.213 deg per frame) |
| S10 | slow (0.165 deg per frame) | 0.3502 | 0.8080 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5228 | 0.8012 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | fast (6.564 deg per frame) | 0.3314 | 0.8189 | beats both baselines on the fast path set at S160 (camera turn 6.564 deg per frame) |
| S160 | in_place (0.036 deg per frame) | 0.2948 | 0.8005 | beats both baselines on the in_place path set at S160 (camera turn 0.036 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.1887 | 0.8039 | beats both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.3488 | 0.8147 | beats both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | fast (6.421 deg per frame) | 0.4477 | 0.8023 | beats both baselines on the fast path set at S40 (camera turn 6.421 deg per frame) |
| S40 | in_place (0.094 deg per frame) | 0.4364 | 0.7819 | beats both baselines on the in_place path set at S40 (camera turn 0.094 deg per frame) |
| S40 | slow (0.126 deg per frame) | 0.5362 | 0.8018 | beats both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.4118 | 0.8065 | beats both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

### t147: beats both baselines on none of the 12 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | fast (6.668 deg per frame) | 1.1833 | 1.6795 | does not beat both baselines on the fast path set at S10 (camera turn 6.668 deg per frame) |
| S10 | in_place (0.213 deg per frame) | 0.8457 | 1.7823 | does not beat both baselines on the in_place path set at S10 (camera turn 0.213 deg per frame) |
| S10 | slow (0.165 deg per frame) | 0.7111 | 1.6250 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.0533 | 1.6219 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | fast (6.564 deg per frame) | 0.7841 | 1.9286 | does not beat both baselines on the fast path set at S160 (camera turn 6.564 deg per frame) |
| S160 | in_place (0.036 deg per frame) | 0.6737 | 1.8343 | does not beat both baselines on the in_place path set at S160 (camera turn 0.036 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.4154 | 1.7524 | does not beat both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.9301 | 1.9401 | does not beat both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | fast (6.421 deg per frame) | 1.0196 | 1.8046 | does not beat both baselines on the fast path set at S40 (camera turn 6.421 deg per frame) |
| S40 | in_place (0.094 deg per frame) | 1.0238 | 1.8343 | does not beat both baselines on the in_place path set at S40 (camera turn 0.094 deg per frame) |
| S40 | slow (0.126 deg per frame) | 1.2328 | 1.8376 | does not beat both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.9608 | 1.8684 | does not beat both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.7 | 244.3 | 244.3 | 0.13 |
| S10 | obj_frustum | 148.8 | 211.2 | 211.2 | 0.19 |
| S10 | obj_frustum_b | 148.9 | 211.2 | 211.2 | 0.19 |
| S10 | t145 | 119.5 | 170.8 | 170.8 | 0.43 |
| S10 | t147 | 240.9 | 395.0 | 395.0 | 104.59 |
| S160 | draw_all | 3461.4 | 3697.3 | 3697.3 | 0.39 |
| S160 | obj_frustum | 1506.8 | 2026.3 | 2026.3 | 1.33 |
| S160 | obj_frustum_b | 1506.5 | 2024.0 | 2024.0 | 1.43 |
| S160 | t145 | 1216.3 | 1616.4 | 1616.4 | 3.33 |
| S160 | t147 | 3228.0 | 4057.6 | 4057.6 | 1454.62 |
| S40 | draw_all | 886.0 | 983.8 | 983.8 | 0.17 |
| S40 | obj_frustum | 459.0 | 714.6 | 714.6 | 0.38 |
| S40 | obj_frustum_b | 456.7 | 715.1 | 715.1 | 0.39 |
| S40 | t145 | 363.9 | 572.3 | 572.3 | 1.07 |
| S40 | t147 | 848.3 | 1273.8 | 1273.8 | 367.35 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- 'Frustum kept' is the per-object frustum count; 'objects drawn' is the objects with at least one group drawn.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
- The table arms draw through the GPU's indirect multi-draw; the draw count's maximum is each row's own command count.
