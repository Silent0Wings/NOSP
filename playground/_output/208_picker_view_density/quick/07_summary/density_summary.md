# 208_picker_view_density - summary (quick run)

gate: idea 208, a measurement of view density: the stored-view table and a random forest at four extra-view levels (gaps 9, 6.5, 4 and 2 degrees from the held-out test views) against the baseline level 13 (no extra views), on fresh held-out cap views, for every mesh of the nine. PASS means the measurement is valid, never a win.

Measurement only: valid means every mesh and level finished on all test views, the level-13 table is computed by idea 207's code path, no test direction is within its level's gap of an extra direction, and the pins match. Nothing is gated on which arm wins.

## Pooled over meshes

Pooled ratios are means of the per-mesh ratios; the pooled minimum distance is the smallest over meshes.

### Pooled

| level (gap) | extra views | table ratio | table gap closed | knn75 ratio | forest ratio (worst seed) | forest gap closed | oracle | median nearest stored (deg) | min nearest stored (deg) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 13 | 0 | 0.96770 | 0 % | 0.96577 | 0.97390 | 0 % | 0.91571 | 24.26 | 13.12 |
| 9 | 720 | 0.92245 | 87 % | 0.92095 | 0.91793 | 96 % | 0.91571 | 9.99 | 9.08 |
| 6.5 | 1440 | 0.91720 | 97 % | 0.91722 | 0.91727 | 97 % | 0.91571 | 7.12 | 6.50 |
| 4 | 2160 | 0.91646 | 99 % | 0.91661 | 0.91683 | 98 % | 0.91571 | 4.58 | 4.02 |
| 2 | 2880 | 0.91612 | 99 % | 0.91638 | 0.91622 | 99 % | 0.91571 | 2.35 | 2.00 |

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

## Read-out

- high_depth_complexity: halving the gap from 13 to 6.5 degrees moves the table from 0.9308 to 0.8051 and the forest from 0.9461 to 0.8053; the oracle is 0.8039. At 2 degrees the table closes 100 % of the gap and the forest 100 %: mainly view density.
- elongated_diagonal: halving the gap from 13 to 6.5 degrees moves the table from 0.9870 to 0.9813 and the forest from 0.9942 to 0.9823; the oracle is 0.9798. At 2 degrees the table closes 88 % of the gap and the forest 91 %: mainly view density.
- ellipsoid_cluster: halving the gap from 13 to 6.5 degrees moves the table from 0.9853 to 0.9652 and the forest from 0.9814 to 0.9642; the oracle is 0.9634. At 2 degrees the table closes 99 % of the gap and the forest 99 %: mainly view density.
- Pooled: halving the gap from 13 to 6.5 degrees moves the table from 0.9677 to 0.9172 and the forest from 0.9739 to 0.9173; the oracle is 0.9157. At 2 degrees the table closes 99 % of the gap and the forest 99 %: mainly view density.

Counting the extra views (idea 188's tool, all levels, all meshes): 53.7 s.

## Gate

Quick run: wiring only, never a verdict.