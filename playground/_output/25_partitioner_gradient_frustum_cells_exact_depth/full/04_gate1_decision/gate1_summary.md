# 25_partitioner_gradient_frustum_cells_exact_depth — Gate 1 rows for variant C

**Gate:** Gate 1, variant C: tournament rows exist for all 12 (T in {2,4}) x (S in {2,3,4}) x (uniform, log) configurations x both workloads, with the global best taken from a whole-view baseline over the same poses and bucket; PASS when at least one (configuration, workload) has net oracle gain (restart + duplicate overhead charged) >= 1% on at least one depth level (W_cull rows whose cell union misses full-frustum objects are flagged 'conservative-test mismatch' and not ranked); otherwise FAIL (exit 4)

mode: full; params: radius scales 0.4,0.6,1,2,4,8, 1024 directions, 64x64 rays, look offsets 0

Net gain = 1 - C_oracle(variant C, restart + duplicate overhead charged) / C_globalBest(one structure, whole bunny, no layout overhead; from the whole-view baseline over the same poses). Gross = the same without the booked overhead.

| configuration | workload | pooled net % | pooled gross % | best level | best-level net % | net % per level | view-dep | flag |
|---|---|---:|---:|---:|---:|---|---:|---|
| C_T2_S2_uniform | W_ray | -13.716 | -7.735 | 0 | -7.795 | -7.8, -11.1, -18.6, -39.3, -69.5, -89.8 | 0.053 |  |
| C_T2_S2_uniform | W_cull | -79.260 | -64.033 | 0 | -53.849 | -53.8, -84.2, -84.4, -84.4, -84.4, -84.4 | 1.000 |  |
| C_T2_S2_log | W_ray | -16.463 | -10.323 | 0 | -11.185 | -11.2, -13.9, -20.0, -39.7, -69.6, -89.8 | 0.046 |  |
| C_T2_S2_log | W_cull | -78.547 | -63.489 | 0 | -50.180 | -50.2, -83.8, -84.3, -84.4, -84.3, -84.3 | 1.000 |  |
| C_T2_S3_uniform | W_ray | -28.443 | -16.295 | 0 | -16.933 | -16.9, -23.2, -37.3, -78.4, -139.1, -179.3 | 0.083 |  |
| C_T2_S3_uniform | W_cull | -102.408 | -82.279 | 0 | -73.551 | -73.6, -108.1, -108.2, -108.2, -108.2, -108.2 | 1.000 |  |
| C_T2_S3_log | W_ray | -32.348 | -19.951 | 0 | -22.076 | -22.1, -26.9, -39.0, -78.8, -139.3, -179.3 | 0.070 |  |
| C_T2_S3_log | W_cull | -101.719 | -81.756 | 0 | -70.134 | -70.1, -107.6, -108.0, -108.1, -108.2, -108.2 | 1.000 |  |
| C_T2_S4_uniform | W_ray | -42.372 | -24.068 | 0 | -25.313 | -25.3, -34.6, -55.0, -116.3, -208.0, -268.9 | 0.104 |  |
| C_T2_S4_uniform | W_cull | -124.586 | -99.618 | 0 | -92.366 | -92.4, -130.9, -131.1, -131.1, -131.1, -131.1 | 1.000 |  |
| C_T2_S4_log | W_ray | -48.937 | -30.203 | 0 | -34.601 | -34.6, -40.0, -57.5, -117.2, -208.1, -269.0 | 0.089 |  |
| C_T2_S4_log | W_cull | -123.737 | -98.995 | 0 | -88.011 | -88.0, -130.3, -131.0, -131.1, -131.1, -131.0 | 1.000 |  |
| C_T4_S2_uniform | W_ray | -13.629 | -7.649 | 0 | -7.736 | -7.7, -10.9, -18.4, -39.3, -69.5, -89.8 | 0.505 |  |
| C_T4_S2_uniform | W_cull | -112.999 | -91.081 | 4 | -84.852 | -143.9, -169.4, -110.2, -84.9, -84.9, -84.9 | 0.619 |  |
| C_T4_S2_log | W_ray | -16.372 | -10.232 | 0 | -11.128 | -11.1, -13.8, -19.8, -39.7, -69.6, -89.8 | 0.492 |  |
| C_T4_S2_log | W_cull | -112.260 | -90.519 | 5 | -84.809 | -139.4, -169.1, -110.5, -84.8, -84.8, -84.8 | 0.619 |  |
| C_T4_S3_uniform | W_ray | -28.282 | -16.133 | 0 | -16.806 | -16.8, -23.0, -37.1, -78.4, -139.1, -179.3 | 0.540 |  |
| C_T4_S3_uniform | W_cull | -141.176 | -113.834 | 4 | -108.936 | -176.9, -205.4, -138.0, -108.9, -108.9, -108.9 | 0.619 |  |
| C_T4_S3_log | W_ray | -32.149 | -19.753 | 0 | -21.901 | -21.9, -26.6, -38.8, -78.8, -139.3, -179.3 | 0.525 |  |
| C_T4_S3_log | W_cull | -140.564 | -113.391 | 3 | -108.854 | -173.5, -205.3, -138.0, -108.9, -108.9, -108.9 | 0.619 |  |
| C_T4_S4_uniform | W_ray | -42.124 | -23.819 | 0 | -25.086 | -25.1, -34.2, -54.8, -116.3, -208.0, -268.9 | 0.562 |  |
| C_T4_S4_uniform | W_cull | -168.191 | -135.484 | 3 | -132.030 | -208.8, -239.3, -164.9, -132.0, -132.0, -132.0 | 0.619 |  |
| C_T4_S4_log | W_ray | -48.636 | -29.903 | 0 | -34.300 | -34.3, -39.6, -57.3, -117.2, -208.1, -269.0 | 0.544 |  |
| C_T4_S4_log | W_cull | -167.564 | -135.077 | 5 | -131.999 | -204.6, -239.6, -165.2, -132.0, -132.0, -132.0 | 0.619 |  |

## Layout overhead and union vs full frustum (per configuration)

| configuration | ray restarts | cull restarts | duplicate visible | union missing | union extra | ray hit mismatches | poses | collect s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_T2_S2_uniform | 20076497 | 43008 | 4605822 | 0 | 0 | 0 | 6144 | 132.598 |
| C_T2_S2_log | 20610099 | 43008 | 4554117 | 0 | 0 | 0 | 6144 | 139.47 |
| C_T2_S3_uniform | 40778888 | 67584 | 6077919 | 0 | 0 | 0 | 6144 | 163.353 |
| C_T2_S3_log | 41612627 | 67584 | 6026811 | 0 | 0 | 0 | 6144 | 173.299 |
| C_T2_S4_uniform | 61444348 | 92160 | 7530504 | 0 | 0 | 0 | 6144 | 191.485 |
| C_T2_S4_log | 62883348 | 92160 | 7461496 | 0 | 0 | 0 | 6144 | 207.078 |
| C_T4_S2_uniform | 20076497 | 190464 | 6501051 | 0 | 0 | 0 | 6144 | 133.234 |
| C_T4_S2_log | 20610099 | 190464 | 6446920 | 0 | 0 | 0 | 6144 | 139.736 |
| C_T4_S3_uniform | 40778888 | 288768 | 8058695 | 0 | 0 | 0 | 6144 | 163.708 |
| C_T4_S3_log | 41612627 | 288768 | 8007043 | 0 | 0 | 0 | 6144 | 172.652 |
| C_T4_S4_uniform | 61444348 | 387072 | 9598229 | 0 | 0 | 0 | 6144 | 194.188 |
| C_T4_S4_log | 62883348 | 387072 | 9531220 | 0 | 0 | 0 | 6144 | 216.877 |

## Computed result

- best configuration for W_ray (pooled net gain): **C_T4_S2_uniform** at -13.629 % (best level 0: -7.736 %)
- best configuration for W_cull (pooled net gain): **C_T2_S2_log** at -78.547 % (best level 0: -50.180 %)
- (configuration, workload) rows clearing 1% on some level: 0 of 24 ranked (0 flagged)
- C++ tournament: 0 of 24 pairs not NOTHING TO LEARN; recommendation none. (Its rule 2 'dropped' marks the worst C configuration only; the cross-variant drop is the parent's.)

Cell winner maps (T x T x S, per depth level): `cell_maps.md`.
