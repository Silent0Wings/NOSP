# Idea 176: the counted run (sun shadow rays, four arms)

Counts only: box tests, node visits, triangle tests. No timer, no gate.

## Decision

`counted gain against the strongest baseline: -0.25 % (range -0.30 to -0.19): under 2 %: rest`

Strongest baseline (pooled): `best_panel`. Gain of `rule75_sun` against it: -0.25 %.

## Per scene size and sun (any-hit, per ray)

| case | arm | box top | box inside | box total | node visits | triangle tests | composite | occluded % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S10_sun1 | sah_default | 6.38 | 23.46 | 29.85 | 14.81 | 3.90 | 34.53 | 34.73 |
| S10_sun1 | bvh_index | 6.38 | 22.70 | 29.08 | 14.51 | 3.36 | 33.12 | 34.73 |
| S10_sun1 | best_panel | 6.38 | 23.03 | 29.42 | 14.53 | 2.85 | 32.84 | 34.73 |
| S10_sun1 | rule75_sun | 6.38 | 22.53 | 28.92 | 14.43 | 3.37 | 32.96 | 34.73 |
| S10_sun2 | sah_default | 6.35 | 23.40 | 29.75 | 14.77 | 3.96 | 34.50 | 34.62 |
| S10_sun2 | bvh_index | 6.35 | 22.60 | 28.95 | 14.46 | 3.37 | 32.99 | 34.62 |
| S10_sun2 | best_panel | 6.35 | 22.94 | 29.29 | 14.48 | 2.84 | 32.70 | 34.62 |
| S10_sun2 | rule75_sun | 6.35 | 22.53 | 28.88 | 14.42 | 3.35 | 32.89 | 34.62 |
| S10_sun3 | sah_default | 6.41 | 24.51 | 30.92 | 15.38 | 4.03 | 35.76 | 37.05 |
| S10_sun3 | bvh_index | 6.41 | 23.55 | 29.96 | 14.97 | 3.43 | 34.08 | 37.05 |
| S10_sun3 | best_panel | 6.41 | 23.95 | 30.36 | 15.03 | 2.89 | 33.83 | 37.05 |
| S10_sun3 | rule75_sun | 6.41 | 23.26 | 29.67 | 14.82 | 3.44 | 33.79 | 37.05 |
| S40_sun1 | sah_default | 10.16 | 23.78 | 33.94 | 16.84 | 4.03 | 38.78 | 34.83 |
| S40_sun1 | bvh_index | 10.16 | 22.92 | 33.09 | 16.48 | 3.33 | 37.09 | 34.83 |
| S40_sun1 | best_panel | 10.16 | 23.30 | 33.46 | 16.53 | 2.82 | 36.85 | 34.83 |
| S40_sun1 | rule75_sun | 10.16 | 22.79 | 32.95 | 16.41 | 3.34 | 36.95 | 34.83 |
| S40_sun2 | sah_default | 10.11 | 23.27 | 33.38 | 16.55 | 3.85 | 38.00 | 34.38 |
| S40_sun2 | bvh_index | 10.11 | 22.52 | 32.63 | 16.25 | 3.29 | 36.58 | 34.38 |
| S40_sun2 | best_panel | 10.11 | 22.80 | 32.91 | 16.25 | 2.78 | 36.24 | 34.38 |
| S40_sun2 | rule75_sun | 10.11 | 22.30 | 32.41 | 16.14 | 3.29 | 36.35 | 34.38 |
| S40_sun3 | sah_default | 10.22 | 24.37 | 34.59 | 17.16 | 3.98 | 39.37 | 36.15 |
| S40_sun3 | bvh_index | 10.22 | 23.53 | 33.75 | 16.79 | 3.30 | 37.72 | 36.15 |
| S40_sun3 | best_panel | 10.22 | 23.91 | 34.13 | 16.86 | 2.81 | 37.50 | 36.15 |
| S40_sun3 | rule75_sun | 10.22 | 23.36 | 33.58 | 16.71 | 3.30 | 37.54 | 36.15 |
| S160_sun1 | sah_default | 14.12 | 23.84 | 37.96 | 18.87 | 3.99 | 42.75 | 34.83 |
| S160_sun1 | bvh_index | 14.12 | 22.99 | 37.11 | 18.51 | 3.29 | 41.06 | 34.83 |
| S160_sun1 | best_panel | 14.12 | 23.31 | 37.43 | 18.54 | 2.79 | 40.78 | 34.83 |
| S160_sun1 | rule75_sun | 14.12 | 22.80 | 36.92 | 18.42 | 3.30 | 40.88 | 34.83 |
| S160_sun2 | sah_default | 14.05 | 23.35 | 37.41 | 18.57 | 3.83 | 42.00 | 34.25 |
| S160_sun2 | bvh_index | 14.05 | 22.48 | 36.53 | 18.20 | 3.21 | 40.39 | 34.25 |
| S160_sun2 | best_panel | 14.05 | 22.76 | 36.81 | 18.21 | 2.71 | 40.07 | 34.25 |
| S160_sun2 | rule75_sun | 14.05 | 22.28 | 36.34 | 18.10 | 3.21 | 40.19 | 34.25 |
| S160_sun3 | sah_default | 14.24 | 24.49 | 38.73 | 19.25 | 4.01 | 43.54 | 35.81 |
| S160_sun3 | bvh_index | 14.24 | 23.63 | 37.87 | 18.89 | 3.34 | 41.88 | 35.81 |
| S160_sun3 | best_panel | 14.24 | 24.00 | 38.24 | 18.94 | 2.84 | 41.65 | 35.81 |
| S160_sun3 | rule75_sun | 14.24 | 23.44 | 37.68 | 18.79 | 3.35 | 41.70 | 35.81 |

## Gain of rule75_sun in % (positive = rule cheaper)

| case | vs sah_default total | vs bvh_index total | vs best_panel total | vs sah_default inside | vs bvh_index inside | vs best_panel inside | strongest here |
|---|---:|---:|---:|---:|---:|---:|---|
| S10_sun1 | 4.54 | 0.47 | -0.38 | 5.57 | 0.58 | -0.47 | best_panel |
| S10_sun2 | 4.66 | 0.29 | -0.60 | 5.71 | 0.36 | -0.74 | best_panel |
| S10_sun3 | 5.50 | 0.84 | 0.11 | 6.70 | 1.04 | 0.13 | best_panel |
| S40_sun1 | 4.72 | 0.36 | -0.28 | 6.39 | 0.50 | -0.39 | best_panel |
| S40_sun2 | 4.35 | 0.62 | -0.29 | 5.92 | 0.85 | -0.41 | best_panel |
| S40_sun3 | 4.63 | 0.47 | -0.11 | 6.26 | 0.64 | -0.15 | best_panel |
| S160_sun1 | 4.37 | 0.43 | -0.25 | 6.52 | 0.66 | -0.38 | best_panel |
| S160_sun2 | 4.30 | 0.48 | -0.32 | 6.47 | 0.74 | -0.49 | best_panel |
| S160_sun3 | 4.22 | 0.42 | -0.13 | 6.27 | 0.64 | -0.20 | best_panel |

## Pooled over the nine cases

| baseline | gain total % | gain inside meshes % |
|---|---:|---:|
| sah_default | 4.57 | 6.21 |
| bvh_index | 0.49 | 0.67 |
| best_panel | -0.25 | -0.34 |

Bootstrap 95 % range of the gain against `best_panel` (rays resampled inside each case, 1000 draws): -0.30 to -0.19 %.

| baseline | bootstrap 95 % range of the total gain % |
|---|---:|
| sah_default | 4.49 to 4.65 |
| bvh_index | 0.44 to 0.52 |
| best_panel | -0.30 to -0.19 |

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
