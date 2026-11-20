# Idea 176: the counted run (sun shadow rays, four arms)

Counts only: box tests, node visits, triangle tests. No timer, no gate.

## Decision

`counted gain against the strongest baseline: -0.23 % (range -0.29 to -0.17): under 2 %: rest`

Strongest baseline (pooled): `best_panel`. Gain of `rule75_sun` against it: -0.23 %.

## Per scene size and sun (any-hit, per ray)

| case | arm | box top | box inside | box total | node visits | triangle tests | composite | occluded % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S10_sun1 | sah_default | 6.38 | 23.50 | 29.88 | 14.82 | 3.89 | 34.55 | 34.70 |
| S10_sun1 | bvh_index | 6.38 | 22.65 | 29.03 | 14.47 | 3.33 | 33.02 | 34.70 |
| S10_sun1 | best_panel | 6.38 | 22.99 | 29.37 | 14.50 | 2.84 | 32.77 | 34.70 |
| S10_sun1 | rule75_sun | 6.38 | 22.50 | 28.88 | 14.40 | 3.35 | 32.90 | 34.70 |
| S10_sun2 | sah_default | 6.35 | 23.38 | 29.73 | 14.76 | 3.92 | 34.44 | 34.65 |
| S10_sun2 | bvh_index | 6.35 | 22.54 | 28.89 | 14.42 | 3.35 | 32.92 | 34.65 |
| S10_sun2 | best_panel | 6.35 | 22.89 | 29.24 | 14.45 | 2.83 | 32.64 | 34.65 |
| S10_sun2 | rule75_sun | 6.35 | 22.49 | 28.84 | 14.40 | 3.36 | 32.88 | 34.65 |
| S10_sun3 | sah_default | 6.40 | 24.53 | 30.93 | 15.39 | 4.07 | 35.81 | 37.19 |
| S10_sun3 | bvh_index | 6.40 | 23.61 | 30.01 | 15.00 | 3.46 | 34.16 | 37.19 |
| S10_sun3 | best_panel | 6.40 | 24.03 | 30.42 | 15.07 | 2.90 | 33.90 | 37.19 |
| S10_sun3 | rule75_sun | 6.40 | 23.32 | 29.71 | 14.85 | 3.46 | 33.86 | 37.19 |
| S40_sun1 | sah_default | 10.16 | 23.79 | 33.96 | 16.85 | 3.98 | 38.73 | 35.00 |
| S40_sun1 | bvh_index | 10.16 | 22.94 | 33.10 | 16.49 | 3.35 | 37.12 | 35.00 |
| S40_sun1 | best_panel | 10.16 | 23.31 | 33.47 | 16.55 | 2.83 | 36.86 | 35.00 |
| S40_sun1 | rule75_sun | 10.16 | 22.74 | 32.90 | 16.40 | 3.37 | 36.94 | 35.00 |
| S40_sun2 | sah_default | 10.13 | 23.33 | 33.45 | 16.59 | 3.92 | 38.16 | 34.20 |
| S40_sun2 | bvh_index | 10.13 | 22.56 | 32.68 | 16.27 | 3.28 | 36.62 | 34.20 |
| S40_sun2 | best_panel | 10.13 | 22.85 | 32.97 | 16.28 | 2.77 | 36.30 | 34.20 |
| S40_sun2 | rule75_sun | 10.13 | 22.35 | 32.47 | 16.17 | 3.29 | 36.43 | 34.20 |
| S40_sun3 | sah_default | 10.24 | 24.44 | 34.68 | 17.21 | 4.04 | 39.53 | 36.08 |
| S40_sun3 | bvh_index | 10.24 | 23.56 | 33.80 | 16.83 | 3.36 | 37.84 | 36.08 |
| S40_sun3 | best_panel | 10.24 | 23.98 | 34.22 | 16.91 | 2.84 | 37.62 | 36.08 |
| S40_sun3 | rule75_sun | 10.24 | 23.41 | 33.64 | 16.76 | 3.38 | 37.69 | 36.08 |
| S160_sun1 | sah_default | 14.11 | 23.83 | 37.94 | 18.85 | 3.92 | 42.64 | 34.45 |
| S160_sun1 | bvh_index | 14.11 | 22.95 | 37.06 | 18.48 | 3.30 | 41.02 | 34.45 |
| S160_sun1 | best_panel | 14.11 | 23.28 | 37.40 | 18.52 | 2.79 | 40.75 | 34.45 |
| S160_sun1 | rule75_sun | 14.11 | 22.76 | 36.88 | 18.39 | 3.30 | 40.84 | 34.45 |
| S160_sun2 | sah_default | 14.05 | 23.51 | 37.56 | 18.66 | 3.92 | 42.25 | 34.29 |
| S160_sun2 | bvh_index | 14.05 | 22.63 | 36.68 | 18.29 | 3.24 | 40.56 | 34.29 |
| S160_sun2 | best_panel | 14.05 | 22.96 | 37.01 | 18.32 | 2.75 | 40.31 | 34.29 |
| S160_sun2 | rule75_sun | 14.05 | 22.44 | 36.48 | 18.19 | 3.25 | 40.39 | 34.29 |
| S160_sun3 | sah_default | 14.22 | 24.48 | 38.70 | 19.23 | 3.95 | 43.44 | 36.07 |
| S160_sun3 | bvh_index | 14.22 | 23.56 | 37.79 | 18.82 | 3.26 | 41.70 | 36.07 |
| S160_sun3 | best_panel | 14.22 | 24.01 | 38.24 | 18.93 | 2.73 | 41.52 | 36.07 |
| S160_sun3 | rule75_sun | 14.22 | 23.39 | 37.61 | 18.74 | 3.26 | 41.53 | 36.07 |

## Gain of rule75_sun in % (positive = rule cheaper)

| case | vs sah_default total | vs bvh_index total | vs best_panel total | vs sah_default inside | vs bvh_index inside | vs best_panel inside | strongest here |
|---|---:|---:|---:|---:|---:|---:|---|
| S10_sun1 | 4.79 | 0.37 | -0.37 | 5.87 | 0.46 | -0.46 | best_panel |
| S10_sun2 | 4.55 | 0.13 | -0.72 | 5.57 | 0.16 | -0.89 | best_panel |
| S10_sun3 | 5.43 | 0.86 | 0.11 | 6.61 | 1.05 | 0.14 | best_panel |
| S40_sun1 | 4.63 | 0.50 | -0.20 | 6.28 | 0.68 | -0.28 | best_panel |
| S40_sun2 | 4.54 | 0.53 | -0.34 | 6.18 | 0.73 | -0.47 | best_panel |
| S40_sun3 | 4.64 | 0.38 | -0.19 | 6.26 | 0.52 | -0.26 | best_panel |
| S160_sun1 | 4.23 | 0.44 | -0.21 | 6.33 | 0.66 | -0.33 | best_panel |
| S160_sun2 | 4.41 | 0.43 | -0.20 | 6.61 | 0.66 | -0.30 | best_panel |
| S160_sun3 | 4.40 | 0.40 | -0.03 | 6.54 | 0.61 | -0.05 | best_panel |

## Pooled over the nine cases

| baseline | gain total % | gain inside meshes % |
|---|---:|---:|
| sah_default | 4.61 | 6.25 |
| bvh_index | 0.45 | 0.62 |
| best_panel | -0.23 | -0.32 |

Bootstrap 95 % range of the gain against `best_panel` (rays resampled inside each case, 1000 draws): -0.29 to -0.17 %.

| baseline | bootstrap 95 % range of the total gain % |
|---|---:|
| sah_default | 4.53 to 4.69 |
| bvh_index | 0.41 to 0.48 |
| best_panel | -0.29 to -0.17 |

## Panel choice (best panel member per mesh, separate sample)

| mesh | chosen member |
|---|---|
| T100k_1 | tinybvh |
| T100k_2 | bvh-index |
| T100k_3 | tinybvh |
| T250k_1 | tinybvh |
| T250k_2 | bvh-index |
| T250k_3 | tinybvh |
| T500k_1 | tinybvh |
| T500k_2 | tinybvh |
| T500k_3 | bvh-index |
