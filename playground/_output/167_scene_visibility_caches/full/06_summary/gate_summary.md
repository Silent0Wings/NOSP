# Idea 167: scene visibility caches, summary (FULL RUN)

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden parts) are reported only.

## Declared gate: one verdict per cache arm

| arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| v3 | 0.4163 | 0.4536 | 0.6086 | 0.7978 | PASS |
| v2 | 0.4196 | 0.4922 | 0.6401 | 0.7879 | PASS |
| onion4 | 0.3851 | 0.4318 | 0.5849 | 0.7903 | PASS |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99940 | 0.00060 | 0.00247 | 27 | yes |
| S160 | 1.00013 | 0.00013 | 0.00112 | 27 | yes |
| S40 | 0.99995 | 0.00005 | 0.00044 | 27 | yes |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | - | 1.5367 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 149.0 | 0.6507 | - | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | obj_frustum_b | 148.9 | 0.6508 | 1.0003 | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | v3 | 92.8 | 0.4038 | 0.5931 | 5.45 | 5.45 | 376943 | 8722 | 0.34 | 93.5 % | 21.582 % |
| S10 | v2 | 95.7 | 0.4158 | 0.6355 | 5.45 | 5.45 | 311679 | 9532 | 0.43 | 91.8 % | 21.960 % |
| S10 | onion4 | 88.5 | 0.3849 | 0.5682 | 5.45 | 5.45 | 313383 | 9488 | 0.26 | 94.9 % | 22.281 % |
| S40 | draw_all | 872.1 | - | 2.0113 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 456.3 | 0.5151 | - | 17.77 | 17.77 | 3901780 | - | - | - | - |
| S40 | obj_frustum_b | 456.5 | 0.5152 | 0.9999 | 17.77 | 17.77 | 3901780 | - | - | - | - |
| S40 | v3 | 248.9 | 0.2902 | 0.5074 | 17.77 | 17.77 | 1088732 | 19754 | 1.03 | 95.0 % | 34.243 % |
| S40 | v2 | 236.6 | 0.2709 | 0.5165 | 17.77 | 17.77 | 759279 | 23855 | 0.97 | 95.5 % | 26.481 % |
| S40 | onion4 | 244.9 | 0.2728 | 0.4729 | 17.77 | 17.77 | 757855 | 23870 | 0.80 | 96.5 % | 26.450 % |
| S160 | draw_all | 3529.8 | - | 2.4284 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1521.4 | 0.4301 | - | 72.25 | 72.25 | 17378200 | - | - | - | - |
| S160 | obj_frustum_b | 1523.4 | 0.4305 | 0.9998 | 72.25 | 72.25 | 17378200 | - | - | - | - |
| S160 | v3 | 868.2 | 0.2447 | 0.5837 | 72.25 | 71.75 | 4061865 | 66166 | 9.56 | 86.7 % | 36.843 % |
| S160 | v2 | 872.9 | 0.2457 | 0.5732 | 72.25 | 72.25 | 3411490 | 75459 | 9.06 | 87.3 % | 29.529 % |
| S160 | onion4 | 871.7 | 0.2459 | 0.5742 | 72.25 | 72.25 | 3411490 | 75459 | 9.06 | 87.4 % | 29.529 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 202.4 | - | 2.3009 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 88.4 | 0.4374 | - | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | obj_frustum_b | 87.8 | 0.4357 | 1.0002 | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | v3 | 67.4 | 0.3347 | 0.7607 | 2.36 | 2.36 | 303452 | 5185 | 0.20 | 91.5 % | 16.077 % |
| S10 | v2 | 76.7 | 0.3797 | 0.8642 | 2.36 | 2.36 | 304436 | 5347 | 0.30 | 86.9 % | 15.563 % |
| S10 | onion4 | 65.9 | 0.3261 | 0.7428 | 2.36 | 2.36 | 305026 | 5347 | 0.17 | 92.8 % | 16.039 % |
| S40 | draw_all | 933.5 | - | 1.5053 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 623.9 | 0.6672 | - | 7.00 | 7.00 | 1778060 | - | - | - | - |
| S40 | obj_frustum_b | 624.0 | 0.6673 | 1.0003 | 7.00 | 7.00 | 1778060 | - | - | - | - |
| S40 | v3 | 284.5 | 0.2983 | 0.4506 | 7.00 | 6.55 | 604288 | 9576 | 0.42 | 92.6 % | 31.702 % |
| S40 | v2 | 271.8 | 0.2910 | 0.4363 | 7.00 | 7.00 | 644810 | 10099 | 0.39 | 90.9 % | 37.937 % |
| S40 | onion4 | 267.5 | 0.2863 | 0.4290 | 7.00 | 7.00 | 644084 | 10087 | 0.27 | 94.5 % | 37.976 % |
| S160 | draw_all | 3280.3 | - | 4.2754 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 781.1 | 0.2377 | - | 22.38 | 22.38 | 5942785 | - | - | - | - |
| S160 | obj_frustum_b | 780.2 | 0.2375 | 0.9989 | 22.38 | 22.38 | 5942785 | - | - | - | - |
| S160 | v3 | 454.3 | 0.1386 | 0.5878 | 22.38 | 22.38 | 1679270 | 27086 | 3.12 | 86.0 % | 33.226 % |
| S160 | v2 | 458.6 | 0.1395 | 0.5875 | 22.38 | 22.38 | 1606410 | 30967 | 2.94 | 86.9 % | 23.881 % |
| S160 | onion4 | 459.2 | 0.1397 | 0.5880 | 22.38 | 22.38 | 1606410 | 30967 | 2.94 | 86.9 % | 23.881 % |

### fast (paths: fast_7, fast_8)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 229.8 | - | 1.4258 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 161.2 | 0.7014 | - | 5.88 | 5.88 | 1315970 | - | - | - | - |
| S10 | obj_frustum_b | 161.2 | 0.7013 | 1.0000 | 5.88 | 5.88 | 1315970 | - | - | - | - |
| S10 | v3 | 105.9 | 0.4608 | 0.6537 | 5.88 | 5.88 | 428430 | 8499 | 0.57 | 90.3 % | 25.071 % |
| S10 | v2 | 103.7 | 0.4512 | 0.6365 | 5.88 | 5.88 | 427230 | 8888 | 0.49 | 91.6 % | 23.730 % |
| S10 | onion4 | 99.9 | 0.4346 | 0.6144 | 5.88 | 5.88 | 426866 | 8922 | 0.40 | 93.2 % | 23.577 % |
| S40 | draw_all | 883.0 | - | 1.7994 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 490.7 | 0.5558 | - | 17.45 | 17.45 | 4084310 | - | - | - | - |
| S40 | obj_frustum_b | 490.9 | 0.5559 | 1.0003 | 17.45 | 17.45 | 4084310 | - | - | - | - |
| S40 | v3 | 266.8 | 0.3020 | 0.5437 | 17.45 | 17.45 | 1164701 | 22147 | 1.42 | 91.9 % | 26.651 % |
| S40 | v2 | 264.0 | 0.2987 | 0.5377 | 17.45 | 17.45 | 1188002 | 22708 | 1.22 | 93.1 % | 25.415 % |
| S40 | onion4 | 259.8 | 0.2945 | 0.5301 | 17.45 | 17.45 | 1194692 | 22775 | 1.14 | 93.5 % | 25.094 % |
| S160 | draw_all | 3465.2 | - | 2.4702 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1418.7 | 0.4086 | - | 25.69 | 25.69 | 7198210 | - | - | - | - |
| S160 | obj_frustum_b | 1421.3 | 0.4101 | 0.9996 | 25.69 | 25.69 | 7198210 | - | - | - | - |
| S160 | v3 | 861.7 | 0.2488 | 0.6197 | 25.69 | 25.69 | 2100380 | 35430 | 4.00 | 84.4 % | 29.744 % |
| S160 | v2 | 842.8 | 0.2432 | 0.6078 | 25.69 | 25.69 | 1528826 | 40645 | 3.31 | 87.1 % | 25.640 % |
| S160 | onion4 | 856.6 | 0.2475 | 0.5972 | 25.69 | 25.69 | 1528712 | 40645 | 3.25 | 87.3 % | 25.640 % |

### in_place (paths: inplace_9)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 189.6 | - | 2.1096 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 89.9 | 0.4740 | - | 2.20 | 2.20 | 706932 | - | - | - | - |
| S10 | obj_frustum_b | 89.8 | 0.4733 | 1.0004 | 2.20 | 2.20 | 706932 | - | - | - | - |
| S10 | v3 | 57.6 | 0.3039 | 0.6411 | 2.20 | 2.20 | 250931 | 5212 | 0.02 | 98.9 % | 36.144 % |
| S10 | v2 | 58.3 | 0.3077 | 0.6492 | 2.20 | 2.20 | 255708 | 5294 | 0.02 | 98.9 % | 37.624 % |
| S10 | onion4 | 58.1 | 0.3063 | 0.6462 | 2.20 | 2.20 | 255708 | 5294 | 0.02 | 98.9 % | 37.624 % |
| S40 | draw_all | 900.2 | - | 1.7924 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 502.3 | 0.5579 | - | 12.31 | 12.31 | 3094750 | - | - | - | - |
| S40 | obj_frustum_b | 502.3 | 0.5578 | 1.0000 | 12.31 | 12.31 | 3094750 | - | - | - | - |
| S40 | v3 | 211.2 | 0.2346 | 0.4206 | 12.31 | 12.31 | 761999 | 14163 | 0.44 | 96.4 % | 30.862 % |
| S40 | v2 | 218.7 | 0.2429 | 0.4355 | 12.31 | 12.31 | 779675 | 14481 | 0.44 | 96.4 % | 36.759 % |
| S40 | onion4 | 219.0 | 0.2433 | 0.4361 | 12.31 | 12.31 | 779675 | 14481 | 0.44 | 96.4 % | 36.759 % |
| S160 | draw_all | 3392.2 | - | 2.7337 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1240.0 | 0.3658 | - | 36.88 | 36.88 | 8399140 | - | - | - | - |
| S160 | obj_frustum_b | 1240.8 | 0.3658 | 1.0000 | 36.88 | 36.88 | 8399140 | - | - | - | - |
| S160 | v3 | 642.7 | 0.1896 | 0.5183 | 36.88 | 36.88 | 1839490 | 29922 | 5.75 | 84.4 % | 39.508 % |
| S160 | v2 | 658.6 | 0.1941 | 0.5312 | 36.88 | 35.88 | 1992650 | 31849 | 5.75 | 84.4 % | 40.886 % |
| S160 | onion4 | 657.3 | 0.1939 | 0.5300 | 36.88 | 35.88 | 1992650 | 31849 | 5.75 | 84.4 % | 40.886 % |

## Conditional results (decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs draw_all | vs obj_frustum | condition |
|---|---|---|---:|---:|---|
| S10 | fast (6.668 deg per frame) | onion4 | 0.4346 | 0.6144 | the arm beats both baselines only on the fast path set at S10 (camera turn 6.668 deg per frame) |
| S10 | fast (6.668 deg per frame) | v2 | 0.4512 | 0.6365 | the arm beats both baselines only on the fast path set at S10 (camera turn 6.668 deg per frame) |
| S10 | fast (6.668 deg per frame) | v3 | 0.4608 | 0.6537 | the arm beats both baselines only on the fast path set at S10 (camera turn 6.668 deg per frame) |
| S10 | in_place (0.213 deg per frame) | onion4 | 0.3063 | 0.6462 | the arm beats both baselines only on the in_place path set at S10 (camera turn 0.213 deg per frame) |
| S10 | in_place (0.213 deg per frame) | v2 | 0.3077 | 0.6492 | the arm beats both baselines only on the in_place path set at S10 (camera turn 0.213 deg per frame) |
| S10 | in_place (0.213 deg per frame) | v3 | 0.3039 | 0.6411 | the arm beats both baselines only on the in_place path set at S10 (camera turn 0.213 deg per frame) |
| S10 | slow (0.165 deg per frame) | onion4 | 0.3261 | 0.7428 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | slow (0.165 deg per frame) | v2 | 0.3797 | 0.8642 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | slow (0.165 deg per frame) | v3 | 0.3347 | 0.7607 | the arm beats both baselines only on the slow path set at S10 (camera turn 0.165 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | onion4 | 0.3849 | 0.5682 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | v2 | 0.4158 | 0.6355 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S10 | walk_through (1.659 deg per frame) | v3 | 0.4038 | 0.5931 | the arm beats both baselines only on the walk_through path set at S10 (camera turn 1.659 deg per frame) |
| S160 | fast (6.564 deg per frame) | onion4 | 0.2475 | 0.5972 | the arm beats both baselines only on the fast path set at S160 (camera turn 6.564 deg per frame) |
| S160 | fast (6.564 deg per frame) | v2 | 0.2432 | 0.6078 | the arm beats both baselines only on the fast path set at S160 (camera turn 6.564 deg per frame) |
| S160 | fast (6.564 deg per frame) | v3 | 0.2488 | 0.6197 | the arm beats both baselines only on the fast path set at S160 (camera turn 6.564 deg per frame) |
| S160 | in_place (0.036 deg per frame) | onion4 | 0.1939 | 0.5300 | the arm beats both baselines only on the in_place path set at S160 (camera turn 0.036 deg per frame) |
| S160 | in_place (0.036 deg per frame) | v2 | 0.1941 | 0.5312 | the arm beats both baselines only on the in_place path set at S160 (camera turn 0.036 deg per frame) |
| S160 | in_place (0.036 deg per frame) | v3 | 0.1896 | 0.5183 | the arm beats both baselines only on the in_place path set at S160 (camera turn 0.036 deg per frame) |
| S160 | slow (0.143 deg per frame) | onion4 | 0.1397 | 0.5880 | the arm beats both baselines only on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | slow (0.143 deg per frame) | v2 | 0.1395 | 0.5875 | the arm beats both baselines only on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | slow (0.143 deg per frame) | v3 | 0.1386 | 0.5878 | the arm beats both baselines only on the slow path set at S160 (camera turn 0.143 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | onion4 | 0.2459 | 0.5742 | the arm beats both baselines only on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | v2 | 0.2457 | 0.5732 | the arm beats both baselines only on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S160 | walk_through (1.605 deg per frame) | v3 | 0.2447 | 0.5837 | the arm beats both baselines only on the walk_through path set at S160 (camera turn 1.605 deg per frame) |
| S40 | fast (6.421 deg per frame) | onion4 | 0.2945 | 0.5301 | the arm beats both baselines only on the fast path set at S40 (camera turn 6.421 deg per frame) |
| S40 | fast (6.421 deg per frame) | v2 | 0.2987 | 0.5377 | the arm beats both baselines only on the fast path set at S40 (camera turn 6.421 deg per frame) |
| S40 | fast (6.421 deg per frame) | v3 | 0.3020 | 0.5437 | the arm beats both baselines only on the fast path set at S40 (camera turn 6.421 deg per frame) |
| S40 | in_place (0.094 deg per frame) | onion4 | 0.2433 | 0.4361 | the arm beats both baselines only on the in_place path set at S40 (camera turn 0.094 deg per frame) |
| S40 | in_place (0.094 deg per frame) | v2 | 0.2429 | 0.4355 | the arm beats both baselines only on the in_place path set at S40 (camera turn 0.094 deg per frame) |
| S40 | in_place (0.094 deg per frame) | v3 | 0.2346 | 0.4206 | the arm beats both baselines only on the in_place path set at S40 (camera turn 0.094 deg per frame) |
| S40 | slow (0.126 deg per frame) | onion4 | 0.2863 | 0.4290 | the arm beats both baselines only on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | slow (0.126 deg per frame) | v2 | 0.2910 | 0.4363 | the arm beats both baselines only on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | slow (0.126 deg per frame) | v3 | 0.2983 | 0.4506 | the arm beats both baselines only on the slow path set at S40 (camera turn 0.126 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | onion4 | 0.2728 | 0.4729 | the arm beats both baselines only on the walk_through path set at S40 (camera turn 1.242 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | v2 | 0.2709 | 0.5165 | the arm beats both baselines only on the walk_through path set at S40 (camera turn 1.242 deg per frame) |
| S40 | walk_through (1.242 deg per frame) | v3 | 0.2902 | 0.5074 | the arm beats both baselines only on the walk_through path set at S40 (camera turn 1.242 deg per frame) |

## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | 244.3 | 244.3 | 0.12 |
| S10 | obj_frustum | 149.0 | 211.1 | 211.1 | 0.18 |
| S10 | obj_frustum_b | 148.9 | 211.1 | 211.1 | 0.18 |
| S10 | v3 | 92.8 | 121.8 | 121.8 | 1.81 |
| S10 | v2 | 95.7 | 126.0 | 126.0 | 1.54 |
| S10 | onion4 | 88.5 | 116.4 | 116.4 | 1.52 |
| S160 | draw_all | 3529.8 | 3717.8 | 3717.8 | 0.29 |
| S160 | obj_frustum | 1521.4 | 2036.1 | 2036.1 | 1.30 |
| S160 | obj_frustum_b | 1523.4 | 2034.4 | 2034.4 | 1.26 |
| S160 | v3 | 868.2 | 1144.6 | 1144.6 | 19.96 |
| S160 | v2 | 872.9 | 1104.7 | 1104.7 | 13.95 |
| S160 | onion4 | 871.7 | 1102.5 | 1102.5 | 14.46 |
| S40 | draw_all | 872.1 | 975.7 | 975.7 | 0.16 |
| S40 | obj_frustum | 456.3 | 709.1 | 709.1 | 0.38 |
| S40 | obj_frustum_b | 456.5 | 708.7 | 708.7 | 0.38 |
| S40 | v3 | 248.9 | 358.0 | 358.0 | 5.34 |
| S40 | v2 | 236.6 | 332.0 | 332.0 | 4.08 |
| S40 | onion4 | 244.9 | 351.6 | 351.6 | 4.11 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty caches.
- 'Objects drawn' is the number of objects with at least one part drawn (read back); 'frustum kept' is the per-object frustum count. They are not the same column (owner item 168).
- Holes are measured against the tool's exact per-object reference (same object-frame camera); reported only.
- Triangles drawn of a cache arm are read back from its indirect commands (index count / 3).
