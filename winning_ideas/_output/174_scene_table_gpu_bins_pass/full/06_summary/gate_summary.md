# Idea 174: scene table with the GPU bin test, summary (FULL RUN)

Usable: yes (the A/A control holds at every size and every gate unit is present)

GATE: PASS (every scene size must satisfy med_draw_all < 1 and hi_draw_all < 1 and med_obj_frustum < 1 and hi_obj_frustum < 1: 3/3 pass)

Plain English; percentages are of the frame. Frame time = every cost inside the timed number (the per-frame upload, the compute pass, the barrier, the draws, the host decision). Holes (wrongly hidden groups and pixels) are reported only. t147_oracle knows the camera path in advance: it is an upper limit, not a method.

## Gate: t147_gpu per scene size (walk-through mix; median and 95 % upper end, worst of the seeds)

| size | vs draw_all median | upper | vs obj_frustum median | upper | passes |
|---|---:|---:|---:|---:|---|
| S10 | 0.5856 | 0.6316 | 0.8995 | 0.9440 | yes |
| S40 | 0.4252 | 0.5632 | 0.7804 | 0.7885 | yes |
| S160 | 0.2913 | 0.3775 | 0.7649 | 0.7855 | yes |

## Is the GPU bin test worth it?

t147_gpu against the stored table alone (t145, winner 168's arm), against the host bins (t147) and against the upper limit (t147_oracle); walk-through mix, median and upper end, worst of the seeds.

| size | vs t145 median | upper | vs t147 median | upper | vs t147_oracle median | upper |
|---|---:|---:|---:|---:|---:|---:|
| S10 | 1.1176 | 1.1508 | 0.5625 | 0.6075 | 1.2459 | 1.2966 |
| S40 | 0.9861 | 1.0143 | 0.4507 | 0.4826 | 1.0975 | 1.1110 |
| S160 | 0.9522 | 0.9592 | 0.4217 | 0.4256 | 1.0590 | 1.0679 |

- S10: slower than the table alone by 11.8 %: the pass costs more than the bins save.
- S40: faster than the table alone by 1.4 %.
- S160: faster than the table alone by 4.8 %.

The upper limit knows the camera path in advance: a result against it is a bound, not a result for the scene.

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00007 | 0.00007 | 0.00302 | 18 | yes |
| S160 | 1.00214 | 0.00214 | 0.00292 | 18 | yes |
| S40 | 1.00104 | 0.00104 | 0.00316 | 18 | yes |

## Per path set and scene size, every arm (frame time, what is drawn, what the pass touches)

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | triangles drawn | commands touched by the pass | commands drawn | draw calls | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | - | - | 10.00 | 2258560 | 0 | 0 | 10.00 | - | - | - |
| S10 | obj_frustum | 149.0 | - | - | 5.45 | 1233135 | 0 | 0 | 5.45 | - | - | - |
| S10 | obj_frustum_b | 148.9 | - | - | 5.45 | 1233135 | 0 | 0 | 5.45 | - | - | - |
| S10 | t145 | 119.4 | 0.5222 | 0.8003 | 5.45 | 849481 | 0 | 0 | 5.45 | 13348 | 0.12 | 2.733 % |
| S10 | t147 | 238.1 | 1.0401 | 1.5666 | 5.45 | 723606 | 0 | 0 | 5.45 | 11620 | 0.12 | 2.733 % |
| S10 | t147_oracle (ORACLE, not a method) | 106.8 | - | - | 5.45 | 723606 | 0 | 0 | 5.45 | - | - | - |
| S10 | t147_gpu | 132.8 | 0.5805 | 0.8921 | 5.45 | 723606 | 21236 | 16776 | 5.45 | 11620 | 0.12 | 2.733 % |
| S40 | draw_all | 891.6 | - | - | 40.00 | 9174380 | 0 | 0 | 40.00 | - | - | - |
| S40 | obj_frustum | 487.6 | - | - | 23.09 | 5148070 | 0 | 0 | 23.09 | - | - | - |
| S40 | obj_frustum_b | 487.5 | - | - | 23.09 | 5148070 | 0 | 0 | 23.09 | - | - | - |
| S40 | t145 | 385.8 | 0.4341 | 0.7995 | 23.09 | 3570010 | 0 | 0 | 23.09 | 56118 | 11.48 | 2.031 % |
| S40 | t147 | 855.1 | 0.9555 | 1.7694 | 23.09 | 3061505 | 0 | 0 | 23.09 | 49329 | 11.48 | 2.031 % |
| S40 | t147_oracle (ORACLE, not a method) | 344.8 | - | - | 23.09 | 3061505 | 0 | 0 | 23.09 | - | - | - |
| S40 | t147_gpu | 377.7 | 0.4251 | 0.7757 | 23.09 | 3061505 | 90322 | 71438 | 23.09 | 49329 | 11.48 | 2.031 % |
| S160 | draw_all | 3417.7 | - | - | 160.00 | 38146900 | 0 | 0 | 160.00 | - | - | - |
| S160 | obj_frustum | 1295.4 | - | - | 68.28 | 16351150 | 0 | 0 | 68.28 | - | - | - |
| S160 | obj_frustum_b | 1295.6 | - | - | 68.28 | 16351150 | 0 | 0 | 68.28 | - | - | - |
| S160 | t145 | 1043.4 | 0.3054 | 0.7990 | 68.28 | 11257000 | 0 | 0 | 68.28 | 176904 | 48.20 | 3.151 % |
| S160 | t147 | 2363.0 | 0.6928 | 1.8402 | 68.28 | 9617435 | 0 | 0 | 68.28 | 154816 | 48.20 | 3.151 % |
| S160 | t147_oracle (ORACLE, not a method) | 937.7 | - | - | 68.28 | 9617435 | 0 | 0 | 68.28 | - | - | - |
| S160 | t147_gpu | 990.7 | 0.2901 | 0.7587 | 68.28 | 9617435 | 278632 | 220798 | 68.28 | 154816 | 48.20 | 3.151 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | triangles drawn | commands touched by the pass | commands drawn | draw calls | groups drawn | rows beyond last band | holes (share of reference groups) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 204.3 | - | - | 10.00 | 2258560 | 0 | 0 | 10.00 | - | - | - |
| S10 | obj_frustum | 89.5 | - | - | 2.36 | 680033 | 0 | 0 | 2.36 | - | - | - |
| S10 | obj_frustum_b | 88.9 | - | - | 2.36 | 680033 | 0 | 0 | 2.36 | - | - | - |
| S10 | t145 | 71.9 | 0.3540 | 0.8072 | 2.36 | 457916 | 0 | 0 | 2.36 | 7197 | 0.00 | 0.734 % |
| S10 | t147 | 139.9 | 0.6879 | 1.5633 | 2.36 | 381632 | 0 | 0 | 2.36 | 6152 | 0.00 | 0.734 % |
| S10 | t147_oracle (ORACLE, not a method) | 61.7 | - | - | 2.36 | 381632 | 0 | 0 | 2.36 | - | - | - |
| S10 | t147_gpu | 82.3 | 0.4050 | 0.9280 | 2.36 | 381632 | 11123 | 8627 | 2.36 | 6152 | 0.00 | 0.734 % |
| S40 | draw_all | 913.2 | - | - | 40.00 | 9174380 | 0 | 0 | 40.00 | - | - | - |
| S40 | obj_frustum | 585.3 | - | - | 6.77 | 1732284 | 0 | 0 | 6.77 | - | - | - |
| S40 | obj_frustum_b | 585.3 | - | - | 6.77 | 1732284 | 0 | 0 | 6.77 | - | - | - |
| S40 | t145 | 466.8 | 0.5101 | 0.7971 | 6.77 | 1158740 | 0 | 0 | 6.77 | 18193 | 1.00 | 4.858 % |
| S40 | t147 | 1038.2 | 1.1238 | 1.7578 | 6.77 | 1014750 | 0 | 0 | 6.77 | 16262 | 1.00 | 4.858 % |
| S40 | t147_oracle (ORACLE, not a method) | 420.0 | - | - | 6.77 | 1014750 | 0 | 0 | 6.77 | - | - | - |
| S40 | t147_gpu | 450.5 | 0.4924 | 0.7699 | 6.77 | 1014750 | 27895 | 22374 | 6.77 | 16262 | 1.00 | 4.858 % |
| S160 | draw_all | 3353.1 | - | - | 160.00 | 38146900 | 0 | 0 | 160.00 | - | - | - |
| S160 | obj_frustum | 1015.9 | - | - | 22.53 | 6065675 | 0 | 0 | 22.53 | - | - | - |
| S160 | obj_frustum_b | 1016.0 | - | - | 22.53 | 6065675 | 0 | 0 | 22.53 | - | - | - |
| S160 | t145 | 831.2 | 0.2445 | 0.8258 | 22.53 | 4131310 | 0 | 0 | 22.53 | 64875 | 7.55 | 2.766 % |
| S160 | t147 | 1894.6 | 0.5494 | 1.8503 | 22.53 | 3569835 | 0 | 0 | 22.53 | 57301 | 7.55 | 2.766 % |
| S160 | t147_oracle (ORACLE, not a method) | 743.9 | - | - | 22.53 | 3569835 | 0 | 0 | 22.53 | - | - | - |
| S160 | t147_gpu | 784.8 | 0.2287 | 0.7743 | 22.53 | 3569835 | 102091 | 81261 | 22.53 | 57301 | 7.55 | 2.766 % |

## Drawn-pixel check per scene size (what each table arm really draws; reported only)

| size | arm | hidden groups % | hidden pixels % | table-hidden groups | arm pixels | pixels only the arm shows | offlist groups |
|---|---|---:|---:|---:|---:|---:|---:|
| S10 | t145 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147 | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S10 | t147_gpu | 2.532 | 5.208 | 3122 | 1757389 | 0 | 0 |
| S160 | t145 | 2.781 | 1.712 | 15125 | 3735870 | 0 | 0 |
| S160 | t147 | 2.781 | 1.712 | 15125 | 3735869 | 0 | 0 |
| S160 | t147_gpu | 2.781 | 1.712 | 15125 | 3735869 | 0 | 0 |
| S40 | t145 | 2.530 | 4.105 | 7903 | 2142990 | 0 | 0 |
| S40 | t147 | 2.530 | 4.105 | 7903 | 2142990 | 0 | 0 |
| S40 | t147_gpu | 2.530 | 4.105 | 7903 | 2142990 | 0 | 0 |

## Conditional results (decide nothing; each cell says where the arm beats both baselines and where not)

### t145: beats both baselines on every path set and size measured (6 of 6 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.3540 | 0.8072 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5222 | 0.8003 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.2445 | 0.8258 | beats both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.3054 | 0.7990 | beats both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | slow (0.126 deg per frame) | 0.5101 | 0.7971 | beats both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.4341 | 0.7995 | beats both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

### t147: beats both baselines on none of the 6 path set and size cells

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.6879 | 1.5633 | does not beat both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 1.0401 | 1.5666 | does not beat both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.5494 | 1.8503 | does not beat both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.6928 | 1.8402 | does not beat both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | slow (0.126 deg per frame) | 1.1238 | 1.7578 | does not beat both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.9555 | 1.7694 | does not beat both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

### t147_gpu: beats both baselines on every path set and size measured (6 of 6 cells)

| size | path set (camera turn) | vs draw_all | vs obj_frustum | result |
|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | 0.4050 | 0.9280 | beats both baselines on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | 0.5805 | 0.8921 | beats both baselines on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | slow (0.143 deg per frame) | 0.2287 | 0.7743 | beats both baselines on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | 0.2901 | 0.7587 | beats both baselines on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | slow (0.126 deg per frame) | 0.4924 | 0.7699 | beats both baselines on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | 0.4251 | 0.7757 | beats both baselines on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

## Time per frame, percentiles over the timed rounds (walk-through mix; per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | 244.4 | 244.4 | 0.14 |
| S10 | obj_frustum | 149.0 | 211.6 | 211.6 | 0.19 |
| S10 | obj_frustum_b | 148.9 | 211.6 | 211.6 | 0.19 |
| S10 | t145 | 119.4 | 171.4 | 171.4 | 0.43 |
| S10 | t147 | 238.1 | 365.7 | 365.7 | 102.25 |
| S10 | t147_oracle | 106.8 | 154.0 | 154.0 | 0.42 |
| S10 | t147_gpu | 132.8 | 178.1 | 178.1 | 0.54 |
| S160 | draw_all | 3417.7 | 3757.0 | 3757.0 | 0.35 |
| S160 | obj_frustum | 1295.4 | 2391.6 | 2391.6 | 1.16 |
| S160 | obj_frustum_b | 1295.6 | 2391.5 | 2391.5 | 1.08 |
| S160 | t145 | 1043.4 | 1919.4 | 1919.4 | 2.73 |
| S160 | t147 | 2363.0 | 4503.1 | 4503.1 | 1066.37 |
| S160 | t147_oracle | 937.7 | 1726.8 | 1726.8 | 2.76 |
| S160 | t147_gpu | 990.7 | 1803.5 | 1803.5 | 3.34 |
| S40 | draw_all | 891.6 | 994.7 | 994.7 | 0.19 |
| S40 | obj_frustum | 487.6 | 777.8 | 777.8 | 0.43 |
| S40 | obj_frustum_b | 487.5 | 778.2 | 778.2 | 0.43 |
| S40 | t145 | 385.8 | 620.9 | 620.9 | 1.06 |
| S40 | t147 | 855.1 | 1378.8 | 1378.8 | 382.23 |
| S40 | t147_oracle | 344.8 | 561.3 | 561.3 | 1.06 |
| S40 | t147_gpu | 377.7 | 597.1 | 597.1 | 1.33 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty state.
- Commands touched by the pass: the entries t147_gpu writes per frame (one per row entry of every kept object, zero counts included); commands drawn: the entries with a non-zero count (the draws of that frame).
- Draw calls: GL draw calls per frame (one indirect multi-draw per kept object for t145, t147_gpu and the oracle; t147: one multi-draw per kept object with ranges).
- Bin tests: t147's per-object bin tests per frame; bin cone tests: the cone tests of the mixed groups' bins.
- Holes are measured against the exact per-object reference (the drawn-pixel check, untimed, and the stats pass); reported only.
- Rows beyond the last distance band (8 R) are counted by the tool; the table answers those as the outer band.
