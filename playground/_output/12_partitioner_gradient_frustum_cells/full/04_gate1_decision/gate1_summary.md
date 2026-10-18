# 12_partitioner_gradient_frustum_cells — Gate 1 rows for variant C

**Gate:** Gate 1, variant C: tournament rows exist for all 12 (T in {2,4}) x (S in {2,3,4}) x (uniform, log) configurations x both workloads, with the global best taken from a whole-view baseline over the same poses and bucket; PASS when at least one (configuration, workload) has net oracle gain (restart + duplicate overhead charged) >= 1% on at least one depth level (W_cull rows whose cell union misses full-frustum objects are flagged 'conservative-test mismatch' and not ranked); otherwise FAIL (exit 4)

mode: full; params: radius scales 0.4,0.6,1,2,4,8, 1024 directions, 64x64 rays, look offsets 0

Net gain = 1 - C_oracle(variant C, restart + duplicate overhead charged) / C_globalBest(one structure, whole bunny, no layout overhead; from the whole-view baseline over the same poses). Gross = the same without the booked overhead.

| configuration | workload | pooled net % | pooled gross % | best level | best-level net % | net % per level | view-dep | flag |
|---|---|---:|---:|---:|---:|---|---:|---|
| C_T2_S2_uniform | W_ray | -14.098 | -8.100 | 0 | -8.274 | -8.3, -11.4, -18.9, -39.5, -69.7, -89.8 | 0.053 |  |
| C_T2_S2_uniform | W_cull | -78.938 | -63.728 | 0 | -53.594 | -53.6, -83.9, -84.0, -84.0, -84.0, -84.0 | 1.000 |  |
| C_T2_S2_log | W_ray | -19.216 | -12.788 | 0 | -14.645 | -14.6, -16.6, -21.6, -40.4, -69.9, -89.8 | 0.045 |  |
| C_T2_S2_log | W_cull | -77.161 | -62.383 | 0 | -45.063 | -45.1, -81.7, -83.9, -84.1, -84.1, -84.1 | 1.000 |  |
| C_T2_S3_uniform | W_ray | -28.830 | -16.493 | 0 | -17.763 | -17.8, -23.5, -36.9, -77.5, -138.8, -179.2 | 0.102 |  |
| C_T2_S3_uniform | W_cull | -96.739 | -77.756 | 0 | -69.124 | -69.1, -102.1, -102.3, -102.3, -102.3, -102.3 | 1.000 |  |
| C_T2_S3_log | W_ray | -34.150 | -21.158 | 0 | -25.482 | -25.5, -27.7, -38.7, -78.1, -139.2, -179.2 | 0.084 |  |
| C_T2_S3_log | W_cull | -94.767 | -76.263 | 0 | -60.341 | -60.3, -99.5, -101.9, -102.2, -102.3, -102.3 | 1.000 |  |
| C_T2_S4_uniform | W_ray | -41.888 | -23.241 | 0 | -25.778 | -25.8, -33.7, -52.8, -113.8, -206.5, -268.5 | 0.143 |  |
| C_T2_S4_uniform | W_cull | -112.383 | -90.112 | 0 | -82.304 | -82.3, -118.3, -118.4, -118.4, -118.4, -118.4 | 1.000 |  |
| C_T2_S4_log | W_ray | -47.342 | -27.736 | 0 | -33.461 | -33.5, -38.2, -54.9, -114.7, -206.7, -268.5 | 0.132 |  |
| C_T2_S4_log | W_cull | -110.440 | -88.619 | 0 | -73.929 | -73.9, -115.2, -118.0, -118.5, -118.5, -118.5 | 0.999 |  |
| C_T4_S2_uniform | W_ray | -14.001 | -8.003 | 0 | -8.196 | -8.2, -11.2, -18.8, -39.5, -69.7, -89.8 | 0.503 |  |
| C_T4_S2_uniform | W_cull | -112.667 | -90.767 | 5 | -84.515 | -143.5, -169.0, -109.9, -84.5, -84.5, -84.5 | 0.619 |  |
| C_T4_S2_log | W_ray | -19.027 | -12.599 | 0 | -14.431 | -14.4, -16.4, -21.4, -40.4, -69.9, -89.8 | 0.481 |  |
| C_T4_S2_log | W_cull | -110.482 | -89.040 | 5 | -84.545 | -132.9, -165.9, -110.3, -84.6, -84.6, -84.5 | 0.619 |  |
| C_T4_S3_uniform | W_ray | -28.607 | -16.271 | 0 | -17.549 | -17.5, -23.2, -36.7, -77.5, -138.8, -179.2 | 0.552 |  |
| C_T4_S3_uniform | W_cull | -134.337 | -108.215 | 5 | -103.019 | -170.5, -196.3, -130.2, -103.0, -103.0, -103.0 | 0.619 |  |
| C_T4_S3_log | W_ray | -33.878 | -20.886 | 0 | -25.205 | -25.2, -27.3, -38.6, -78.1, -139.2, -179.2 | 0.535 |  |
| C_T4_S3_log | W_cull | -131.892 | -106.297 | 3 | -102.966 | -158.8, -193.9, -129.6, -103.0, -103.0, -103.0 | 0.618 |  |
| C_T4_S4_uniform | W_ray | -41.555 | -22.908 | 0 | -25.401 | -25.4, -33.3, -52.6, -113.8, -206.5, -268.5 | 0.584 |  |
| C_T4_S4_uniform | W_cull | -153.789 | -123.938 | 5 | -119.397 | -193.7, -221.1, -149.8, -119.4, -119.4, -119.4 | 0.619 |  |
| C_T4_S4_log | W_ray | -46.949 | -27.344 | 0 | -33.002 | -33.0, -37.7, -54.7, -114.7, -206.7, -268.5 | 0.571 |  |
| C_T4_S4_log | W_cull | -151.199 | -121.853 | 5 | -119.432 | -181.7, -217.6, -149.4, -119.4, -119.5, -119.4 | 0.617 |  |

## Layout overhead and union vs full frustum (per configuration)

| configuration | ray restarts | cull restarts | duplicate visible | union missing | union extra | ray hit mismatches | poses | collect s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_T2_S2_uniform | 20134003 | 43008 | 4600573 | 0 | 0 | 0 | 6144 | 144.306 |
| C_T2_S2_log | 21578029 | 43008 | 4468755 | 0 | 0 | 0 | 6144 | 158.867 |
| C_T2_S3_uniform | 41411249 | 67584 | 5728104 | 0 | 0 | 0 | 6144 | 176.927 |
| C_T2_S3_log | 43612614 | 67584 | 5581573 | 0 | 0 | 0 | 6144 | 194.087 |
| C_T2_S4_uniform | 62593826 | 92160 | 6707065 | 0 | 0 | 0 | 6144 | 206.494 |
| C_T2_S4_log | 65812004 | 92160 | 6569707 | 0 | 0 | 0 | 6144 | 223.781 |
| C_T4_S2_uniform | 20134003 | 190464 | 6495354 | 0 | 0 | 0 | 6144 | 144.006 |
| C_T4_S2_log | 21578029 | 190464 | 6355683 | 0 | 0 | 0 | 6144 | 160.731 |
| C_T4_S3_uniform | 41411249 | 288768 | 7686128 | 0 | 0 | 0 | 6144 | 178.593 |
| C_T4_S3_log | 43612614 | 288768 | 7525448 | 0 | 0 | 0 | 6144 | 195.222 |
| C_T4_S4_uniform | 62593826 | 387072 | 8726383 | 0 | 0 | 0 | 6144 | 207.113 |
| C_T4_S4_log | 65812004 | 387072 | 8572123 | 0 | 0 | 0 | 6144 | 224.577 |

## Computed result

- best configuration for W_ray (pooled net gain): **C_T4_S2_uniform** at -14.001 % (best level 0: -8.196 %)
- best configuration for W_cull (pooled net gain): **C_T2_S2_log** at -77.161 % (best level 0: -45.063 %)
- (configuration, workload) rows clearing 1% on some level: 0 of 24 ranked (0 flagged)
- C++ tournament: 0 of 24 pairs not NOTHING TO LEARN; recommendation none. (Its rule 2 'dropped' marks the worst C configuration only; the cross-variant drop is the parent's.)

Cell winner maps (T x T x S, per depth level): `cell_maps.md`.
