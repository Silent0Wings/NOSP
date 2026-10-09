# 12_partitioner_gradient_frustum_cells — Gate 1 rows for variant C

**Gate:** Gate 1, variant C: tournament rows exist for all 12 (T in {2,4}) x (S in {2,3,4}) x (uniform, log) configurations x both workloads, with the global best taken from a whole-view baseline over the same poses and bucket; PASS when at least one (configuration, workload) has net oracle gain (restart + duplicate overhead charged) >= 1% on at least one depth level (W_cull rows whose cell union misses full-frustum objects are flagged 'conservative-test mismatch' and not ranked); otherwise FAIL (exit 4)

mode: quick; params: radius scales 0.4,8, 16 directions, 16x16 rays, look offsets 0

Net gain = 1 - C_oracle(variant C, restart + duplicate overhead charged) / C_globalBest(one structure, whole bunny, no layout overhead; from the whole-view baseline over the same poses). Gross = the same without the booked overhead.

| configuration | workload | pooled net % | pooled gross % | best level | best-level net % | net % per level | view-dep | flag |
|---|---|---:|---:|---:|---:|---|---:|---|
| C_T2_S2_uniform | W_ray | -10.968 | -7.519 | 0 | -8.631 | -8.6, -97.8 | 0.445 |  |
| C_T2_S2_uniform | W_cull | -66.936 | -53.280 | 0 | -51.552 | -51.6, -82.3 | 1.000 |  |
| C_T2_S2_log | W_ray | -16.319 | -12.267 | 0 | -14.122 | -14.1, -97.9 | 0.406 |  |
| C_T2_S2_log | W_cull | -63.304 | -50.561 | 0 | -44.110 | -44.1, -82.5 | 1.000 |  |
| C_T2_S3_uniform | W_ray | -22.269 | -15.031 | 0 | -17.608 | -17.6, -195.3 | 0.529 |  |
| C_T2_S3_uniform | W_cull | -84.476 | -67.450 | 0 | -67.932 | -67.9, -101.0 | 1.000 |  |
| C_T2_S3_log | W_ray | -30.208 | -22.007 | 0 | -25.767 | -25.8, -195.1 | 0.508 |  |
| C_T2_S3_log | W_cull | -79.785 | -63.621 | 0 | -58.466 | -58.5, -101.1 | 1.000 |  |
| C_T2_S4_uniform | W_ray | -33.127 | -22.126 | 0 | -26.135 | -26.1, -292.7 | 0.533 |  |
| C_T2_S4_uniform | W_cull | -98.672 | -78.500 | 0 | -80.344 | -80.3, -117.0 | 1.000 |  |
| C_T2_S4_log | W_ray | -40.642 | -28.260 | 0 | -33.850 | -33.8, -292.8 | 0.521 |  |
| C_T2_S4_log | W_cull | -94.751 | -75.529 | 0 | -72.658 | -72.7, -116.8 | 1.000 |  |
| C_T4_S2_uniform | W_ray | -10.870 | -7.421 | 0 | -8.529 | -8.5, -97.8 | 0.591 |  |
| C_T4_S2_uniform | W_cull | -111.459 | -89.333 | 1 | -82.803 | -140.1, -82.8 | 0.625 |  |
| C_T4_S2_log | W_ray | -16.193 | -12.141 | 0 | -13.993 | -14.0, -97.9 | 0.547 |  |
| C_T4_S2_log | W_cull | -106.457 | -85.272 | 1 | -82.981 | -129.9, -83.0 | 0.625 |  |
| C_T4_S3_uniform | W_ray | -22.128 | -14.890 | 0 | -17.464 | -17.5, -195.3 | 0.642 |  |
| C_T4_S3_uniform | W_cull | -134.316 | -108.266 | 1 | -101.743 | -166.9, -101.7 | 0.625 |  |
| C_T4_S3_log | W_ray | -29.818 | -21.617 | 0 | -25.366 | -25.4, -195.1 | 0.614 |  |
| C_T4_S3_log | W_cull | -128.366 | -103.264 | 1 | -101.828 | -154.9, -101.8 | 0.625 |  |
| C_T4_S4_uniform | W_ray | -32.601 | -21.600 | 0 | -25.595 | -25.6, -292.7 | 0.665 |  |
| C_T4_S4_uniform | W_cull | -154.075 | -124.366 | 1 | -117.965 | -190.2, -118.0 | 0.625 |  |
| C_T4_S4_log | W_ray | -40.189 | -27.807 | 0 | -33.385 | -33.4, -292.8 | 0.649 |  |
| C_T4_S4_log | W_cull | -147.877 | -119.242 | 1 | -117.809 | -177.9, -117.8 | 0.625 |  |

## Layout overhead and union vs full frustum (per configuration)

| configuration | ray restarts | cull restarts | duplicate visible | union missing | union extra | ray hit mismatches | poses | collect s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_T2_S2_uniform | 5526 | 224 | 21490 | 0 | 0 | 0 | 32 | 0.117865 |
| C_T2_S2_log | 6491 | 224 | 20038 | 0 | 0 | 0 | 32 | 0.139819 |
| C_T2_S3_uniform | 11596 | 352 | 26720 | 0 | 0 | 0 | 32 | 0.135682 |
| C_T2_S3_log | 13139 | 352 | 25349 | 0 | 0 | 0 | 32 | 0.177185 |
| C_T2_S4_uniform | 17624 | 480 | 31594 | 0 | 0 | 0 | 32 | 0.225386 |
| C_T2_S4_log | 19838 | 480 | 30084 | 0 | 0 | 0 | 32 | 0.221692 |
| C_T4_S2_uniform | 5526 | 992 | 34189 | 0 | 0 | 0 | 32 | 0.166517 |
| C_T4_S2_log | 6491 | 992 | 32694 | 0 | 0 | 0 | 32 | 0.16491 |
| C_T4_S3_uniform | 11596 | 1504 | 39918 | 0 | 0 | 0 | 32 | 0.186862 |
| C_T4_S3_log | 13139 | 1504 | 38410 | 0 | 0 | 0 | 32 | 0.232537 |
| C_T4_S4_uniform | 17624 | 2016 | 45223 | 0 | 0 | 0 | 32 | 0.337118 |
| C_T4_S4_log | 19838 | 2016 | 43516 | 0 | 0 | 0 | 32 | 0.263091 |

## Computed result

- best configuration for W_ray (pooled net gain): **C_T4_S2_uniform** at -10.870 % (best level 0: -8.529 %)
- best configuration for W_cull (pooled net gain): **C_T2_S2_log** at -63.304 % (best level 0: -44.110 %)
- (configuration, workload) rows clearing 1% on some level: 0 of 24 ranked (0 flagged)
- C++ tournament: 0 of 24 pairs not NOTHING TO LEARN; recommendation none. (Its rule 2 'dropped' marks the worst C configuration only; the cross-variant drop is the parent's.)

Cell winner maps (T x T x S, per depth level): `cell_maps.md`.
