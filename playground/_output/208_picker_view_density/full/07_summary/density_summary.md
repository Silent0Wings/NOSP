# 208_picker_view_density - summary (full run)

gate: idea 208, a measurement of view density: the stored-view table and a random forest at four extra-view levels (gaps 9, 6.5, 4 and 2 degrees from the held-out test views) against the baseline level 13 (no extra views), on fresh held-out cap views, for every mesh of the nine. PASS means the measurement is valid, never a win.

Measurement only: valid means every mesh and level finished on all test views, the level-13 table is computed by idea 207's code path, no test direction is within its level's gap of an extra direction, and the pins match. Nothing is gated on which arm wins.

## Pooled over meshes

Pooled ratios are means of the per-mesh ratios; the pooled minimum distance is the smallest over meshes.

### Pooled

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.95102 | 0 % | 0.95015 | 0.96141 | 0 % | 0.92880 | 24.26 | 13.12 |
| 9 | 720 | 0.93246 | 84 % | 0.93207 | 0.93140 | 92 % | 0.92880 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.92999 | 95 % | 0.93026 | 0.93014 | 96 % | 0.92880 | 7.12 | 6.50 |
| 4 | 2160 | 0.92966 | 96 % | 0.92985 | 0.92981 | 97 % | 0.92880 | 4.58 | 4.02 |
| 2 | 2880 | 0.92934 | 98 % | 0.92951 | 0.92946 | 98 % | 0.92880 | 2.35 | 2.00 |

## Per mesh

### high_depth_complexity

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.93079 | 0 % | 0.93079 | 0.94613 | 0 % | 0.80386 | 24.26 | 13.12 |
| 9 | 720 | 0.81566 | 91 % | 0.81437 | 0.80386 | 100 % | 0.80386 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.80511 | 99 % | 0.80538 | 0.80529 | 99 % | 0.80386 | 7.12 | 6.50 |
| 4 | 2160 | 0.80418 | 100 % | 0.80478 | 0.80441 | 100 % | 0.80386 | 4.58 | 4.02 |
| 2 | 2880 | 0.80400 | 100 % | 0.80409 | 0.80386 | 100 % | 0.80386 | 2.35 | 2.00 |

### elongated_diagonal

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.98699 | 0 % | 0.98595 | 0.99416 | 0 % | 0.97983 | 24.26 | 13.12 |
| 9 | 720 | 0.98174 | 73 % | 0.98166 | 0.98218 | 84 % | 0.97983 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.98132 | 79 % | 0.98181 | 0.98227 | 83 % | 0.97983 | 7.12 | 6.50 |
| 4 | 2160 | 0.98100 | 84 % | 0.98102 | 0.98204 | 85 % | 0.97983 | 4.58 | 4.02 |
| 2 | 2880 | 0.98066 | 88 % | 0.98104 | 0.98112 | 91 % | 0.97983 | 2.35 | 2.00 |

### ellipsoid_cluster

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.98533 | 0 % | 0.98056 | 0.98141 | 0 % | 0.96344 | 24.26 | 13.12 |
| 9 | 720 | 0.96996 | 70 % | 0.96682 | 0.96775 | 76 % | 0.96344 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.96518 | 92 % | 0.96446 | 0.96425 | 95 % | 0.96344 | 7.12 | 6.50 |
| 4 | 2160 | 0.96422 | 96 % | 0.96402 | 0.96406 | 97 % | 0.96344 | 4.58 | 4.02 |
| 2 | 2880 | 0.96371 | 99 % | 0.96401 | 0.96368 | 99 % | 0.96344 | 2.35 | 2.00 |

### curved_torus

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.95287 | 0 % | 0.95175 | 0.97864 | 0 % | 0.95154 | 24.26 | 13.12 |
| 9 | 720 | 0.95182 | 79 % | 0.95187 | 0.95162 | 100 % | 0.95154 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.95172 | 86 % | 0.95177 | 0.95159 | 100 % | 0.95154 | 7.12 | 6.50 |
| 4 | 2160 | 0.95170 | 88 % | 0.95175 | 0.95161 | 100 % | 0.95154 | 4.58 | 4.02 |
| 2 | 2880 | 0.95158 | 97 % | 0.95166 | 0.95158 | 100 % | 0.95154 | 2.35 | 2.00 |

### suzane_lvl_1

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.94514 | 0 % | 0.94239 | 0.98110 | 0 % | 0.92497 | 24.26 | 13.12 |
| 9 | 720 | 0.92703 | 90 % | 0.92693 | 0.92912 | 93 % | 0.92497 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.92586 | 96 % | 0.92578 | 0.92605 | 98 % | 0.92497 | 7.12 | 6.50 |
| 4 | 2160 | 0.92574 | 96 % | 0.92572 | 0.92598 | 98 % | 0.92497 | 4.58 | 4.02 |
| 2 | 2880 | 0.92534 | 98 % | 0.92535 | 0.92559 | 99 % | 0.92497 | 2.35 | 2.00 |

### bunny

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.97167 | 0 % | 0.96986 | 0.97574 | 0 % | 0.96372 | 24.26 | 13.12 |
| 9 | 720 | 0.96585 | 73 % | 0.96822 | 0.96833 | 62 % | 0.96372 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.96532 | 80 % | 0.96801 | 0.96635 | 78 % | 0.96372 | 7.12 | 6.50 |
| 4 | 2160 | 0.96486 | 86 % | 0.96597 | 0.96540 | 86 % | 0.96372 | 4.58 | 4.02 |
| 2 | 2880 | 0.96441 | 91 % | 0.96514 | 0.96480 | 91 % | 0.96372 | 2.35 | 2.00 |

### dragon_res4

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.96556 | 0 % | 0.96817 | 0.96952 | 0 % | 0.95980 | 24.26 | 13.12 |
| 9 | 720 | 0.96307 | 43 % | 0.96231 | 0.96382 | 59 % | 0.95980 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.96135 | 73 % | 0.96119 | 0.96155 | 82 % | 0.95980 | 7.12 | 6.50 |
| 4 | 2160 | 0.96107 | 78 % | 0.96118 | 0.96115 | 86 % | 0.95980 | 4.58 | 4.02 |
| 2 | 2880 | 0.96091 | 81 % | 0.96091 | 0.96096 | 88 % | 0.95980 | 2.35 | 2.00 |

### dragon_res3

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.97732 | 0 % | 0.97746 | 0.98251 | 0 % | 0.96862 | 24.26 | 13.12 |
| 9 | 720 | 0.97350 | 44 % | 0.97294 | 0.97246 | 72 % | 0.96862 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.97053 | 78 % | 0.97050 | 0.97040 | 87 % | 0.96862 | 7.12 | 6.50 |
| 4 | 2160 | 0.97067 | 76 % | 0.97066 | 0.97018 | 89 % | 0.96862 | 4.58 | 4.02 |
| 2 | 2880 | 0.96992 | 85 % | 0.96992 | 0.97011 | 89 % | 0.96862 | 2.35 | 2.00 |

### crytek_sponza

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.84351 | 0 % | 0.84439 | 0.84349 | 0 % | 0.84348 | 24.26 | 13.12 |
| 9 | 720 | 0.84350 | 30 % | 0.84350 | 0.84349 | 30 % | 0.84348 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.84349 | 56 % | 0.84350 | 0.84349 | 31 % | 0.84348 | 7.12 | 6.50 |
| 4 | 2160 | 0.84349 | 64 % | 0.84351 | 0.84349 | 30 % | 0.84348 | 4.58 | 4.02 |
| 2 | 2880 | 0.84349 | 63 % | 0.84349 | 0.84349 | 31 % | 0.84348 | 2.35 | 2.00 |

## Read-out

- high_depth_complexity: halving the gap from 13 to 6.5 degrees moves the table from 0.9308 to 0.8051 and the forest from 0.9461 to 0.8053; the oracle is 0.8039. At 2 degrees the table closes 100 % of the gap and the forest 100 %: mainly view density.
- elongated_diagonal: halving the gap from 13 to 6.5 degrees moves the table from 0.9870 to 0.9813 and the forest from 0.9942 to 0.9823; the oracle is 0.9798. At 2 degrees the table closes 88 % of the gap and the forest 91 %: mainly view density.
- ellipsoid_cluster: halving the gap from 13 to 6.5 degrees moves the table from 0.9853 to 0.9652 and the forest from 0.9814 to 0.9642; the oracle is 0.9634. At 2 degrees the table closes 99 % of the gap and the forest 99 %: mainly view density.
- curved_torus: halving the gap from 13 to 6.5 degrees moves the table from 0.9529 to 0.9517 and the forest from 0.9786 to 0.9516; the oracle is 0.9515. At 2 degrees the table closes 97 % of the gap and the forest 100 %: mainly view density.
- suzane_lvl_1: halving the gap from 13 to 6.5 degrees moves the table from 0.9451 to 0.9259 and the forest from 0.9811 to 0.9261; the oracle is 0.9250. At 2 degrees the table closes 98 % of the gap and the forest 99 %: mainly view density.
- bunny: halving the gap from 13 to 6.5 degrees moves the table from 0.9717 to 0.9653 and the forest from 0.9757 to 0.9664; the oracle is 0.9637. At 2 degrees the table closes 91 % of the gap and the forest 91 %: mainly view density.
- dragon_res4: halving the gap from 13 to 6.5 degrees moves the table from 0.9656 to 0.9614 and the forest from 0.9695 to 0.9616; the oracle is 0.9598. At 2 degrees the table closes 81 % of the gap and the forest 88 %: mainly view density.
- dragon_res3: halving the gap from 13 to 6.5 degrees moves the table from 0.9773 to 0.9705 and the forest from 0.9825 to 0.9704; the oracle is 0.9686. At 2 degrees the table closes 85 % of the gap and the forest 89 %: mainly view density.
- crytek_sponza: halving the gap from 13 to 6.5 degrees moves the table from 0.8435 to 0.8435 and the forest from 0.8435 to 0.8435; the oracle is 0.8435. At 2 degrees the table closes 63 % of the gap and the forest 31 %: mainly view density.
- Pooled: halving the gap from 13 to 6.5 degrees moves the table from 0.9510 to 0.9300 and the forest from 0.9614 to 0.9301; the oracle is 0.9288. At 2 degrees the table closes 98 % of the gap and the forest 98 %: mainly view density.

Counting the extra views (idea 188's tool, all levels, all meshes): 219.5 s.

## Gate

Decision: PASS. Measurement only: valid means every mesh and level finished on all test views, the level-13 table is computed by idea 207's code path, no test direction is within its level's gap of an extra direction, and the pins match. Nothing is gated on which arm wins.