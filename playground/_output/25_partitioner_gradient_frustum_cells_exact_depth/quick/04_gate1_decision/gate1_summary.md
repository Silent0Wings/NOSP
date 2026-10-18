# 25_partitioner_gradient_frustum_cells_exact_depth — Gate 1 rows for variant C

**Gate:** Gate 1, variant C: tournament rows exist for all 12 (T in {2,4}) x (S in {2,3,4}) x (uniform, log) configurations x both workloads, with the global best taken from a whole-view baseline over the same poses and bucket; PASS when at least one (configuration, workload) has net oracle gain (restart + duplicate overhead charged) >= 1% on at least one depth level (W_cull rows whose cell union misses full-frustum objects are flagged 'conservative-test mismatch' and not ranked); otherwise FAIL (exit 4)

mode: quick; params: radius scales 0.4,8, 16 directions, 16x16 rays, look offsets 0

Net gain = 1 - C_oracle(variant C, restart + duplicate overhead charged) / C_globalBest(one structure, whole bunny, no layout overhead; from the whole-view baseline over the same poses). Gross = the same without the booked overhead.

| configuration | workload | pooled net % | pooled gross % | best level | best-level net % | net % per level | view-dep | flag |
|---|---|---:|---:|---:|---:|---|---:|---|
| C_T2_S2_uniform | W_ray | -10.375 | -6.949 | 0 | -8.017 | -8.0, -97.9 | 0.449 |  |
| C_T2_S2_uniform | W_cull | -67.282 | -53.669 | 0 | -51.558 | -51.6, -83.0 | 1.000 |  |
| C_T2_S2_log | W_ray | -12.703 | -9.074 | 0 | -10.409 | -10.4, -97.9 | 0.445 |  |
| C_T2_S2_log | W_cull | -66.316 | -53.050 | 0 | -49.357 | -49.4, -83.3 | 1.000 |  |
| C_T2_S3_uniform | W_ray | -21.183 | -14.151 | 0 | -16.486 | -16.5, -195.6 | 0.497 |  |
| C_T2_S3_uniform | W_cull | -89.529 | -71.128 | 0 | -72.069 | -72.1, -107.0 | 1.000 |  |
| C_T2_S3_log | W_ray | -27.953 | -20.545 | 0 | -23.442 | -23.4, -195.4 | 0.466 |  |
| C_T2_S3_log | W_cull | -88.277 | -70.383 | 0 | -69.186 | -69.2, -107.4 | 1.000 |  |
| C_T2_S4_uniform | W_ray | -32.974 | -22.333 | 0 | -25.967 | -26.0, -293.1 | 0.531 |  |
| C_T2_S4_uniform | W_cull | -110.925 | -88.137 | 0 | -91.053 | -91.1, -130.8 | 1.000 |  |
| C_T2_S4_log | W_ray | -41.824 | -30.547 | 0 | -35.057 | -35.1, -293.1 | 0.498 |  |
| C_T2_S4_log | W_cull | -108.939 | -86.738 | 0 | -87.240 | -87.2, -130.6 | 1.000 |  |
| C_T4_S2_uniform | W_ray | -10.331 | -6.906 | 0 | -7.972 | -8.0, -97.9 | 0.588 |  |
| C_T4_S2_uniform | W_cull | -111.524 | -89.472 | 1 | -83.489 | -139.6, -83.5 | 0.625 |  |
| C_T4_S2_log | W_ray | -12.637 | -9.008 | 0 | -10.342 | -10.3, -97.9 | 0.577 |  |
| C_T4_S2_log | W_cull | -110.471 | -88.756 | 1 | -83.757 | -137.2, -83.8 | 0.625 |  |
| C_T4_S3_uniform | W_ray | -21.009 | -13.977 | 0 | -16.307 | -16.3, -195.6 | 0.636 |  |
| C_T4_S3_uniform | W_cull | -140.417 | -112.916 | 1 | -107.714 | -173.1, -107.7 | 0.625 |  |
| C_T4_S3_log | W_ray | -27.785 | -20.378 | 0 | -23.270 | -23.3, -195.4 | 0.604 |  |
| C_T4_S3_log | W_cull | -139.226 | -112.265 | 1 | -108.093 | -170.4, -108.1 | 0.625 |  |
| C_T4_S4_uniform | W_ray | -32.797 | -22.157 | 0 | -25.786 | -25.8, -293.1 | 0.661 |  |
| C_T4_S4_uniform | W_cull | -168.005 | -135.662 | 1 | -131.763 | -204.2, -131.8 | 0.625 |  |
| C_T4_S4_log | W_ray | -41.489 | -30.212 | 0 | -34.714 | -34.7, -293.1 | 0.633 |  |
| C_T4_S4_log | W_cull | -167.227 | -135.313 | 1 | -131.605 | -202.9, -131.6 | 0.625 |  |

## Layout overhead and union vs full frustum (per configuration)

| configuration | ray restarts | cull restarts | duplicate visible | union missing | union extra | ray hit mismatches | poses | collect s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_T2_S2_uniform | 5488 | 224 | 21422 | 0 | 0 | 0 | 32 | 0.0883769 |
| C_T2_S2_log | 5814 | 224 | 20870 | 0 | 0 | 0 | 32 | 0.0996483 |
| C_T2_S3_uniform | 11266 | 352 | 28908 | 0 | 0 | 0 | 32 | 0.118321 |
| C_T2_S3_log | 11868 | 352 | 28101 | 0 | 0 | 0 | 32 | 0.153809 |
| C_T2_S4_uniform | 17047 | 480 | 35755 | 0 | 0 | 0 | 32 | 0.15592 |
| C_T2_S4_log | 18067 | 480 | 34822 | 0 | 0 | 0 | 32 | 0.223024 |
| C_T4_S2_uniform | 5488 | 992 | 34073 | 0 | 0 | 0 | 32 | 0.132195 |
| C_T4_S2_log | 5814 | 992 | 33537 | 0 | 0 | 0 | 32 | 0.136577 |
| C_T4_S3_uniform | 11266 | 1504 | 42225 | 0 | 0 | 0 | 32 | 0.164787 |
| C_T4_S3_log | 11868 | 1504 | 41366 | 0 | 0 | 0 | 32 | 0.16966 |
| C_T4_S4_uniform | 17047 | 2016 | 49412 | 0 | 0 | 0 | 32 | 0.205886 |
| C_T4_S4_log | 18067 | 2016 | 48731 | 0 | 0 | 0 | 32 | 0.244554 |

## Computed result

- best configuration for W_ray (pooled net gain): **C_T4_S2_uniform** at -10.331 % (best level 0: -7.972 %)
- best configuration for W_cull (pooled net gain): **C_T2_S2_log** at -66.316 % (best level 0: -49.357 %)
- (configuration, workload) rows clearing 1% on some level: 0 of 24 ranked (0 flagged)
- C++ tournament: 0 of 24 pairs not NOTHING TO LEARN; recommendation none. (Its rule 2 'dropped' marks the worst C configuration only; the cross-variant drop is the parent's.)

Cell winner maps (T x T x S, per depth level): `cell_maps.md`.
