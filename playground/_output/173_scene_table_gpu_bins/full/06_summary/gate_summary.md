# Idea 173 (step 1, measurement): scene stored tables with GPU bins, summary (FULL RUN)

MEASUREMENT ONLY (owner_decisions items 184 (1) and 186). No pass or fail; no winner can come out of this step.

Usable: yes (the A/A control holds at every size and every row is present)

DECISION: room for GPU bins: yes

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden groups and pixels) are reported only. The oracle (t147_oracle) knows the camera path in advance: it is an upper limit, not a method.

## Oracle against t145 and obj_frustum (walk-through mix, median and 95 % upper end, worst of the seeds)

| size | oracle vs t145 median | upper | oracle vs obj_frustum median | upper | at least 2 % faster than t145 with upper below 1 |
|---|---:|---:|---:|---:|---|
| S10 | 0.8968 | 0.9051 | 0.7252 | 0.7299 | yes |
| S40 | 0.9020 | 0.9214 | 0.7292 | 0.7417 | yes |
| S160 | 0.9009 | 0.9071 | 0.7309 | 0.7482 | yes |

## Counts per frame (untimed stats pass; the walk-through mix)

| size | arm | draw calls | indirect commands | index ranges | triangles | bin tests | bin cone tests |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 10.00 | 0.00 | 10.00 | 2258560 | - | - |
| S10 | obj_frustum | 5.45 | 0.00 | 5.45 | 1233135 | - | - |
| S10 | obj_frustum_b | 5.45 | 0.00 | 5.45 | 1233135 | - | - |
| S10 | t145 | 5.45 | 1235.65 | 1235.65 | 849481 | - | - |
| S10 | t147 | 5.45 | 0.00 | 1972.74 | 723606 | 5.45 | 7590.67 |
| S10 | t147_oracle | 5.45 | 1972.74 | 1972.74 | 723606 | - | - |
| S40 | draw_all | 40.00 | 0.00 | 40.00 | 9174380 | - | - |
| S40 | obj_frustum | 17.77 | 0.00 | 17.77 | 3901780 | - | - |
| S40 | obj_frustum_b | 17.77 | 0.00 | 17.77 | 3901780 | - | - |
| S40 | t145 | 17.77 | 3884.61 | 3884.61 | 2706260 | - | - |
| S40 | t147 | 17.77 | 0.00 | 6428.76 | 2327655 | 17.77 | 25062.65 |
| S40 | t147_oracle | 17.77 | 6428.76 | 6428.76 | 2327655 | - | - |
| S160 | draw_all | 160.00 | 0.00 | 160.00 | 38146900 | - | - |
| S160 | obj_frustum | 72.25 | 0.00 | 72.25 | 17378200 | - | - |
| S160 | obj_frustum_b | 72.25 | 0.00 | 72.25 | 17378200 | - | - |
| S160 | t145 | 72.25 | 17228.45 | 17228.45 | 11817800 | - | - |
| S160 | t147 | 72.25 | 0.00 | 27794.20 | 10158500 | 72.25 | 104008.00 |
| S160 | t147_oracle | 72.25 | 27794.20 | 27794.20 | 10158500 | - | - |

## Gate-shaped rows (measurement: no pass or fail)

| table arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum |
|---|---:|---:|---:|---:|
| t145 | 0.5304 | 0.5903 | 0.8220 | 0.8350 |
| t147 | 1.0626 | 1.2877 | 1.9948 | 2.1179 |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99993 | 0.00007 | 0.00245 | 18 | yes |
| S160 | 1.00010 | 0.00010 | 0.00202 | 18 | yes |
| S40 | 1.00019 | 0.00019 | 0.00153 | 18 | yes |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 148.9 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | obj_frustum_b | 148.9 | - | - | 5.45 | 5.45 | 1233135 | - | - | - |
| S10 | t145 | 119.4 | 0.5220 | 0.8010 | 5.45 | 5.45 | 849481 | 13348 | 0.12 | 2.733 % |
| S10 | t147 | 238.8 | 1.0417 | 1.6065 | 5.45 | 5.45 | 723606 | 11620 | 0.12 | 2.733 % |
| S10 | t147_oracle (ORACLE, not a method) | 106.8 | - | - | 5.45 | 5.45 | 723606 | - | - | - |
| S40 | draw_all | 879.4 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 456.8 | - | - | 17.77 | 17.77 | 3901780 | - | - | - |
| S40 | obj_frustum_b | 456.8 | - | - | 17.77 | 17.77 | 3901780 | - | - | - |
| S40 | t145 | 364.1 | 0.4102 | 0.8050 | 17.77 | 17.77 | 2706260 | 42542 | 7.94 | 2.075 % |
| S40 | t147 | 824.6 | 0.9322 | 1.7806 | 17.77 | 17.77 | 2327655 | 37491 | 7.94 | 2.075 % |
| S40 | t147_oracle (ORACLE, not a method) | 325.8 | - | - | 17.77 | 17.77 | 2327655 | - | - | - |
| S160 | draw_all | 3479.7 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 1513.8 | - | - | 72.25 | 72.25 | 17378200 | - | - | - |
| S160 | obj_frustum_b | 1508.2 | - | - | 72.25 | 72.25 | 17378200 | - | - | - |
| S160 | t145 | 1214.7 | 0.3476 | 0.8149 | 72.25 | 72.25 | 11817800 | 185711 | 52.12 | 3.110 % |
| S160 | t147 | 2916.4 | 0.8358 | 1.9738 | 72.25 | 72.25 | 10158500 | 163106 | 52.12 | 3.110 % |
| S160 | t147_oracle (ORACLE, not a method) | 1089.6 | - | - | 72.25 | 72.25 | 10158500 | - | - | - |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 201.7 | - | - | 10.00 | 10.00 | 2258560 | - | - | - |
| S10 | obj_frustum | 87.6 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | obj_frustum_b | 87.5 | - | - | 2.36 | 2.36 | 680033 | - | - | - |
| S10 | t145 | 70.7 | 0.3512 | 0.7969 | 2.36 | 2.36 | 457916 | 7197 | 0.00 | 0.734 % |
| S10 | t147 | 138.2 | 0.6867 | 1.5541 | 2.36 | 2.36 | 381632 | 6152 | 0.00 | 0.734 % |
| S10 | t147_oracle (ORACLE, not a method) | 60.8 | - | - | 2.36 | 2.36 | 381632 | - | - | - |
| S40 | draw_all | 927.9 | - | - | 40.00 | 40.00 | 9174380 | - | - | - |
| S40 | obj_frustum | 620.3 | - | - | 7.00 | 7.00 | 1778060 | - | - | - |
| S40 | obj_frustum_b | 620.3 | - | - | 7.00 | 7.00 | 1778060 | - | - | - |
| S40 | t145 | 496.9 | 0.5350 | 0.8016 | 7.00 | 7.00 | 1188943 | 18670 | 1.00 | 4.664 % |
| S40 | t147 | 1117.2 | 1.1965 | 1.7809 | 7.00 | 7.00 | 1038966 | 16658 | 1.00 | 4.664 % |
| S40 | t147_oracle (ORACLE, not a method) | 446.7 | - | - | 7.00 | 7.00 | 1038966 | - | - | - |
| S160 | draw_all | 3271.2 | - | - | 160.00 | 160.00 | 38146900 | - | - | - |
| S160 | obj_frustum | 774.2 | - | - | 22.38 | 22.38 | 5942785 | - | - | - |
| S160 | obj_frustum_b | 773.5 | - | - | 22.38 | 22.38 | 5942785 | - | - | - |
| S160 | t145 | 618.0 | 0.1892 | 0.8045 | 22.38 | 22.38 | 4070165 | 63920 | 7.69 | 2.515 % |
| S160 | t147 | 1319.8 | 0.4045 | 1.7051 | 22.38 | 22.38 | 3510390 | 56358 | 7.69 | 2.515 % |
| S160 | t147_oracle (ORACLE, not a method) | 558.9 | - | - | 22.38 | 22.38 | 3510390 | - | - | - |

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

### t145: beats both baselines on every path set and size measured (6 of 6 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.3512 | 0.7969 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5220 | 0.8010 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.1892 | 0.8045 | beats both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.3476 | 0.8149 | beats both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | slow (0.126 deg per frame) | 0.5350 | 0.8016 | beats both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.4102 | 0.8050 | beats both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

### t147: beats both baselines on none of the 6 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.6867 | 1.5541 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.0417 | 1.6065 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.4045 | 1.7051 | does not beat both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.8358 | 1.9738 | does not beat both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | slow (0.126 deg per frame) | 1.1965 | 1.7809 | does not beat both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.9322 | 1.7806 | does not beat both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.8 | 244.2 | 244.2 | 0.13 |
| S10 | obj_frustum | 148.9 | 211.1 | 211.1 | 0.19 |
| S10 | obj_frustum_b | 148.9 | 211.1 | 211.1 | 0.19 |
| S10 | t145 | 119.4 | 170.7 | 170.7 | 0.43 |
| S10 | t147 | 238.8 | 381.6 | 381.6 | 102.03 |
| S10 | t147_oracle | 106.8 | 152.6 | 152.6 | 0.43 |
| S160 | draw_all | 3479.7 | 3678.4 | 3678.4 | 0.35 |
| S160 | obj_frustum | 1513.8 | 2012.2 | 2012.2 | 1.38 |
| S160 | obj_frustum_b | 1508.2 | 2021.5 | 2021.5 | 1.27 |
| S160 | t145 | 1214.7 | 1623.0 | 1623.0 | 3.42 |
| S160 | t147 | 2916.4 | 3876.4 | 3876.4 | 1266.29 |
| S160 | t147_oracle | 1089.6 | 1457.8 | 1457.8 | 3.39 |
| S40 | draw_all | 879.4 | 989.3 | 989.3 | 0.17 |
| S40 | obj_frustum | 456.8 | 714.5 | 714.5 | 0.38 |
| S40 | obj_frustum_b | 456.8 | 715.5 | 715.5 | 0.39 |
| S40 | t145 | 364.1 | 573.8 | 573.8 | 1.08 |
| S40 | t147 | 824.6 | 1230.0 | 1230.0 | 356.07 |
| S40 | t147_oracle | 325.8 | 518.1 | 518.1 | 1.01 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- Draw calls: GL draw calls per frame (t145 and the oracle: one indirect multi-draw per kept object; t147: one multi-draw per kept object with ranges). Indirect commands: entries of GPU command buffers (t145 rows, the oracle's ready lists); t147 passes its ranges as host arrays, so 0. Index ranges: ranges drawn.
- Bin tests: t147's per-object bin tests per frame; bin cone tests: the cone tests of the mixed groups' bins.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
