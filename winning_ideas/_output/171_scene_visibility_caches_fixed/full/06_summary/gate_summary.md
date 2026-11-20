# Idea 171: scene visibility caches (fixed), summary (FULL RUN)

Plain English; percentages are of the frame. Frame time = max(GPU, submit) + decide, per frame (every cost inside). Holes (wrongly hidden parts) are reported only.

## Declared gate: one verdict per cache arm

| arm | median vs draw_all (worst size) | upper vs draw_all | median vs obj_frustum (worst size) | upper vs obj_frustum | per-arm verdict |
|---|---:|---:|---:|---:|---|
| v3 | 0.4484 | 0.4877 | 0.6675 | 0.9130 | PASS |
| v2 | 0.4569 | 0.5168 | 0.6864 | 0.8747 | PASS |
| onion4 | 0.4211 | 0.4630 | 0.6479 | 0.8831 | PASS |

## A/A control (obj_frustum_b against obj_frustum, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00063 | 0.00063 | 0.00183 | 27 | yes |
| S160 | 0.99984 | 0.00016 | 0.00097 | 27 | yes |
| S40 | 0.99977 | 0.00023 | 0.00035 | 27 | yes |

## Wrongly hidden parts and pixels (reported only, never a criterion)

Drawn-pixel check of the tool: the arm's own indirect draw of each frustum-kept object against the exact per-object reference, S10, path mix_1, seed 1337, 128 frames from empty caches.

| arm | hidden parts (share of visible parts) | hidden pixels (share of visible pixels) |
|---|---:|---:|
| v3 | 4.002 % | 0.391 % |
| v2 | 1.379 % | 0.126 % |
| onion4 | 1.422 % | 0.090 % |

Mixed-scene check: 0 differing object-frames of 2163 (the same object in the scene and alone, each cache arm).

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | - | 1.5365 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 149.0 | 0.6508 | - | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | obj_frustum_b | 148.9 | 0.6503 | 1.0008 | 5.45 | 5.45 | 1233135 | - | - | - | - |
| S10 | v3 | 101.3 | 0.4369 | 0.6378 | 5.45 | 5.45 | 486285 | 7636 | 0.34 | 93.5 % | 2.270 % |
| S10 | v2 | 105.3 | 0.4537 | 0.6858 | 5.45 | 5.45 | 500154 | 7854 | 0.43 | 91.8 % | 1.359 % |
| S10 | onion4 | 97.0 | 0.4183 | 0.6126 | 5.45 | 5.45 | 498636 | 7830 | 0.26 | 94.9 % | 1.387 % |
| S40 | draw_all | 872.9 | - | 2.0084 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 453.1 | 0.5157 | - | 17.77 | 17.77 | 3901780 | - | - | - | - |
| S40 | obj_frustum_b | 453.1 | 0.5157 | 1.0000 | 17.77 | 17.77 | 3901780 | - | - | - | - |
| S40 | v3 | 285.8 | 0.3319 | 0.5783 | 17.77 | 17.77 | 1259835 | 19790 | 1.03 | 95.0 % | 3.488 % |
| S40 | v2 | 270.0 | 0.3097 | 0.5875 | 17.77 | 17.77 | 1348480 | 21181 | 0.97 | 95.5 % | 2.185 % |
| S40 | onion4 | 260.6 | 0.3013 | 0.5473 | 17.77 | 17.77 | 1347655 | 21168 | 0.80 | 96.5 % | 2.192 % |
| S160 | draw_all | 3475.6 | - | 2.4111 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1512.3 | 0.4323 | - | 72.25 | 72.25 | 17378200 | - | - | - | - |
| S160 | obj_frustum_b | 1512.6 | 0.4322 | 1.0000 | 72.25 | 72.25 | 17378200 | - | - | - | - |
| S160 | v3 | 945.1 | 0.2707 | 0.6481 | 72.25 | 72.25 | 4451560 | 69909 | 9.56 | 86.7 % | 5.437 % |
| S160 | v2 | 957.2 | 0.2738 | 0.6384 | 72.25 | 72.25 | 4690750 | 73678 | 9.06 | 87.3 % | 3.431 % |
| S160 | onion4 | 959.5 | 0.2745 | 0.6405 | 72.25 | 72.25 | 4690750 | 73678 | 9.06 | 87.4 % | 3.431 % |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 201.4 | - | 2.3249 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 87.1 | 0.4326 | - | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | obj_frustum_b | 87.3 | 0.4338 | 1.0011 | 2.36 | 2.36 | 680033 | - | - | - | - |
| S10 | v3 | 68.6 | 0.3412 | 0.7848 | 2.36 | 2.36 | 317540 | 4986 | 0.20 | 91.5 % | 1.210 % |
| S10 | v2 | 76.8 | 0.3820 | 0.8801 | 2.36 | 2.36 | 325804 | 5116 | 0.30 | 86.9 % | 1.031 % |
| S10 | onion4 | 66.4 | 0.3302 | 0.7613 | 2.36 | 2.36 | 325674 | 5114 | 0.17 | 92.8 % | 1.034 % |
| S40 | draw_all | 936.4 | - | 1.5044 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 626.0 | 0.6676 | - | 7.00 | 7.00 | 1778060 | - | - | - | - |
| S40 | obj_frustum_b | 626.0 | 0.6676 | 0.9998 | 7.00 | 7.00 | 1778060 | - | - | - | - |
| S40 | v3 | 317.2 | 0.3388 | 0.5216 | 7.00 | 7.00 | 662698 | 10409 | 0.42 | 92.6 % | 1.624 % |
| S40 | v2 | 323.8 | 0.3455 | 0.5199 | 7.00 | 7.00 | 684924 | 10757 | 0.39 | 90.9 % | 1.084 % |
| S40 | onion4 | 319.3 | 0.3406 | 0.5113 | 7.00 | 7.00 | 683916 | 10741 | 0.27 | 94.5 % | 1.092 % |
| S160 | draw_all | 3270.5 | - | 4.2976 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 774.6 | 0.2365 | - | 22.38 | 22.38 | 5942785 | - | - | - | - |
| S160 | obj_frustum_b | 771.4 | 0.2355 | 1.0000 | 22.38 | 22.38 | 5942785 | - | - | - | - |
| S160 | v3 | 499.9 | 0.1526 | 0.6467 | 22.38 | 22.38 | 1792235 | 28134 | 3.12 | 86.0 % | 3.208 % |
| S160 | v2 | 500.9 | 0.1530 | 0.6545 | 22.38 | 22.38 | 1905625 | 29910 | 2.94 | 86.9 % | 1.970 % |
| S160 | onion4 | 508.6 | 0.1553 | 0.6579 | 22.38 | 22.38 | 1905625 | 29910 | 2.94 | 86.9 % | 1.970 % |

### fast (paths: fast_7, fast_8)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 229.7 | - | 1.4262 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 161.0 | 0.7012 | - | 5.88 | 5.88 | 1315970 | - | - | - | - |
| S10 | obj_frustum_b | 161.1 | 0.7013 | 1.0002 | 5.88 | 5.88 | 1315970 | - | - | - | - |
| S10 | v3 | 114.6 | 0.4987 | 0.7117 | 5.88 | 5.88 | 509602 | 8001 | 0.57 | 90.3 % | 1.926 % |
| S10 | v2 | 113.1 | 0.4925 | 0.7014 | 5.88 | 5.88 | 525596 | 8253 | 0.49 | 91.6 % | 1.266 % |
| S10 | onion4 | 108.9 | 0.4740 | 0.6765 | 5.88 | 5.88 | 525486 | 8251 | 0.40 | 93.2 % | 1.267 % |
| S40 | draw_all | 877.7 | - | 1.7985 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 486.7 | 0.5560 | - | 17.45 | 17.45 | 4084310 | - | - | - | - |
| S40 | obj_frustum_b | 486.7 | 0.5560 | 1.0000 | 17.45 | 17.45 | 4084310 | - | - | - | - |
| S40 | v3 | 296.2 | 0.3430 | 0.6151 | 17.45 | 17.45 | 1327265 | 20845 | 1.42 | 91.9 % | 3.105 % |
| S40 | v2 | 296.8 | 0.3411 | 0.6131 | 17.45 | 17.45 | 1387980 | 21799 | 1.22 | 93.1 % | 2.016 % |
| S40 | onion4 | 295.5 | 0.3384 | 0.6104 | 17.45 | 17.45 | 1388045 | 21800 | 1.14 | 93.5 % | 2.017 % |
| S160 | draw_all | 3462.1 | - | 2.4816 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1411.9 | 0.4071 | - | 25.69 | 25.69 | 7198210 | - | - | - | - |
| S160 | obj_frustum_b | 1416.0 | 0.4083 | 0.9999 | 25.69 | 25.69 | 7198210 | - | - | - | - |
| S160 | v3 | 967.9 | 0.2761 | 0.6854 | 25.69 | 25.69 | 2298980 | 36081 | 4.00 | 84.4 % | 2.828 % |
| S160 | v2 | 946.6 | 0.2734 | 0.6765 | 25.69 | 25.69 | 2393740 | 37576 | 3.31 | 87.1 % | 2.032 % |
| S160 | onion4 | 968.9 | 0.2762 | 0.6728 | 25.69 | 25.69 | 2393740 | 37574 | 3.25 | 87.3 % | 2.032 % |

### in_place (paths: inplace_9)

| size | arm | frame us | vs draw_all | vs obj_frustum | frustum kept | objects drawn | triangles drawn | parts drawn | network runs | hit rate | holes (share of visible parts) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | draw_all | 191.1 | - | 2.1031 | 10.00 | 10.00 | 2258560 | - | - | - | - |
| S10 | obj_frustum | 90.5 | 0.4755 | - | 2.20 | 2.20 | 706932 | - | - | - | - |
| S10 | obj_frustum_b | 91.2 | 0.4765 | 1.0004 | 2.20 | 2.20 | 706932 | - | - | - | - |
| S10 | v3 | 64.4 | 0.3368 | 0.7105 | 2.20 | 2.20 | 330113 | 5184 | 0.02 | 98.9 % | 0.441 % |
| S10 | v2 | 65.4 | 0.3390 | 0.7118 | 2.20 | 2.20 | 331759 | 5211 | 0.02 | 98.9 % | 0.379 % |
| S10 | onion4 | 65.2 | 0.3406 | 0.7150 | 2.20 | 2.20 | 331759 | 5211 | 0.02 | 98.9 % | 0.379 % |
| S40 | draw_all | 888.6 | - | 1.7926 | 40.00 | 40.00 | 9174380 | - | - | - | - |
| S40 | obj_frustum | 495.6 | 0.5578 | - | 12.31 | 12.31 | 3094750 | - | - | - | - |
| S40 | obj_frustum_b | 495.8 | 0.5580 | 1.0003 | 12.31 | 12.31 | 3094750 | - | - | - | - |
| S40 | v3 | 246.1 | 0.2769 | 0.4965 | 12.31 | 12.31 | 913066 | 14327 | 0.44 | 96.4 % | 3.362 % |
| S40 | v2 | 258.5 | 0.2911 | 0.5218 | 12.31 | 12.31 | 935975 | 14683 | 0.44 | 96.4 % | 2.212 % |
| S40 | onion4 | 257.9 | 0.2905 | 0.5207 | 12.31 | 12.31 | 935975 | 14683 | 0.44 | 96.4 % | 2.212 % |
| S160 | draw_all | 3389.6 | - | 2.7354 | 160.00 | 160.00 | 38146900 | - | - | - | - |
| S160 | obj_frustum | 1238.8 | 0.3656 | - | 36.88 | 36.88 | 8399140 | - | - | - | - |
| S160 | obj_frustum_b | 1238.4 | 0.3654 | 1.0000 | 36.88 | 36.88 | 8399140 | - | - | - | - |
| S160 | v3 | 733.8 | 0.2166 | 0.5924 | 36.88 | 36.88 | 2062790 | 32378 | 5.75 | 84.4 % | 6.669 % |
| S160 | v2 | 753.6 | 0.2224 | 0.6083 | 36.88 | 36.88 | 2149860 | 33740 | 5.75 | 84.4 % | 4.512 % |
| S160 | onion4 | 756.5 | 0.2233 | 0.6107 | 36.88 | 36.88 | 2149860 | 33740 | 5.75 | 84.4 % | 4.512 % |

## Conditional results (decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs draw_all | vs obj_frustum | beats both baselines |
|---|---|---|---:|---:|---|
| S10 | fast (6.668 deg per frame) | onion4 | 0.4740 | 0.6765 | yes |
| S10 | fast (6.668 deg per frame) | v2 | 0.4925 | 0.7014 | yes |
| S10 | fast (6.668 deg per frame) | v3 | 0.4987 | 0.7117 | yes |
| S10 | in_place (0.213 deg per frame) | onion4 | 0.3406 | 0.7150 | yes |
| S10 | in_place (0.213 deg per frame) | v2 | 0.3390 | 0.7118 | yes |
| S10 | in_place (0.213 deg per frame) | v3 | 0.3368 | 0.7105 | yes |
| S10 | slow (0.165 deg per frame) | onion4 | 0.3302 | 0.7613 | yes |
| S10 | slow (0.165 deg per frame) | v2 | 0.3820 | 0.8801 | yes |
| S10 | slow (0.165 deg per frame) | v3 | 0.3412 | 0.7848 | yes |
| S10 | walk_through (1.659 deg per frame) | onion4 | 0.4183 | 0.6126 | yes |
| S10 | walk_through (1.659 deg per frame) | v2 | 0.4537 | 0.6858 | yes |
| S10 | walk_through (1.659 deg per frame) | v3 | 0.4369 | 0.6378 | yes |
| S160 | fast (6.564 deg per frame) | onion4 | 0.2762 | 0.6728 | yes |
| S160 | fast (6.564 deg per frame) | v2 | 0.2734 | 0.6765 | yes |
| S160 | fast (6.564 deg per frame) | v3 | 0.2761 | 0.6854 | yes |
| S160 | in_place (0.036 deg per frame) | onion4 | 0.2233 | 0.6107 | yes |
| S160 | in_place (0.036 deg per frame) | v2 | 0.2224 | 0.6083 | yes |
| S160 | in_place (0.036 deg per frame) | v3 | 0.2166 | 0.5924 | yes |
| S160 | slow (0.143 deg per frame) | onion4 | 0.1553 | 0.6579 | yes |
| S160 | slow (0.143 deg per frame) | v2 | 0.1530 | 0.6545 | yes |
| S160 | slow (0.143 deg per frame) | v3 | 0.1526 | 0.6467 | yes |
| S160 | walk_through (1.605 deg per frame) | onion4 | 0.2745 | 0.6405 | yes |
| S160 | walk_through (1.605 deg per frame) | v2 | 0.2738 | 0.6384 | yes |
| S160 | walk_through (1.605 deg per frame) | v3 | 0.2707 | 0.6481 | yes |
| S40 | fast (6.421 deg per frame) | onion4 | 0.3384 | 0.6104 | yes |
| S40 | fast (6.421 deg per frame) | v2 | 0.3411 | 0.6131 | yes |
| S40 | fast (6.421 deg per frame) | v3 | 0.3430 | 0.6151 | yes |
| S40 | in_place (0.094 deg per frame) | onion4 | 0.2905 | 0.5207 | yes |
| S40 | in_place (0.094 deg per frame) | v2 | 0.2911 | 0.5218 | yes |
| S40 | in_place (0.094 deg per frame) | v3 | 0.2769 | 0.4965 | yes |
| S40 | slow (0.126 deg per frame) | onion4 | 0.3406 | 0.5113 | yes |
| S40 | slow (0.126 deg per frame) | v2 | 0.3455 | 0.5199 | yes |
| S40 | slow (0.126 deg per frame) | v3 | 0.3388 | 0.5216 | yes |
| S40 | walk_through (1.242 deg per frame) | onion4 | 0.3013 | 0.5473 | yes |
| S40 | walk_through (1.242 deg per frame) | v2 | 0.3097 | 0.5875 | yes |
| S40 | walk_through (1.242 deg per frame) | v3 | 0.3319 | 0.5783 | yes |

- v3: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; walk_through at S160, camera turn 1.605 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame; walk_through at S40, camera turn 1.242 deg per frame).
- v2: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; walk_through at S160, camera turn 1.605 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame; walk_through at S40, camera turn 1.242 deg per frame).
- onion4: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; walk_through at S10, camera turn 1.659 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; walk_through at S160, camera turn 1.605 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame; walk_through at S40, camera turn 1.242 deg per frame).


## Time per frame, percentiles over the timed rounds (per frame, not per decision)

| size | arm | p50 us | p95 us | p99 us | decide p50 us |
|---|---|---:|---:|---:|---:|
| S10 | draw_all | 228.9 | 244.5 | 244.5 | 0.12 |
| S10 | obj_frustum | 149.0 | 211.4 | 211.4 | 0.18 |
| S10 | obj_frustum_b | 148.9 | 211.3 | 211.3 | 0.19 |
| S10 | v3 | 101.3 | 134.0 | 134.0 | 1.91 |
| S10 | v2 | 105.3 | 139.5 | 139.5 | 1.49 |
| S10 | onion4 | 97.0 | 129.5 | 129.5 | 1.61 |
| S160 | draw_all | 3475.6 | 3698.0 | 3698.0 | 0.29 |
| S160 | obj_frustum | 1512.3 | 2023.5 | 2023.5 | 1.18 |
| S160 | obj_frustum_b | 1512.6 | 2022.9 | 2022.9 | 1.24 |
| S160 | v3 | 945.1 | 1271.0 | 1271.0 | 18.66 |
| S160 | v2 | 957.2 | 1242.4 | 1242.4 | 14.44 |
| S160 | onion4 | 959.5 | 1239.7 | 1239.7 | 15.46 |
| S40 | draw_all | 872.9 | 979.2 | 979.2 | 0.16 |
| S40 | obj_frustum | 453.1 | 709.5 | 709.5 | 0.39 |
| S40 | obj_frustum_b | 453.1 | 710.1 | 710.1 | 0.38 |
| S40 | v3 | 285.8 | 406.3 | 406.3 | 4.92 |
| S40 | v2 | 270.0 | 397.9 | 397.9 | 4.05 |
| S40 | onion4 | 260.6 | 426.0 | 426.0 | 4.06 |

## Rows missing

- none

## Notes

- The stats columns come from one untimed pass over the first frames of each path from empty caches.
- 'Objects drawn' is the number of objects with at least one part drawn (read back); 'frustum kept' is the per-object frustum count. They are not the same column (owner item 168).
- Holes are measured against the tool's exact per-object reference (same object-frame camera); reported only.
- Triangles drawn of a cache arm are read back from its indirect commands (index count / 3).
