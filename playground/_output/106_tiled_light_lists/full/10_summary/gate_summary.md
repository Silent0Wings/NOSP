# 106_tiled_light_lists - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision] (plan_tiled_light_lists.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

| tier | meshes | learned / exact build (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | constant / exact (reported) | distance / exact (reported) | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| T100k | 3 | 0.3835 | 0.3829 | 0.3846 | 0.9999 | 0.063 % | 1.2370 | 1.2372 | pass | no |
| T250k | 3 | 0.4030 | 0.4016 | 0.4044 | 1.0003 | 0.070 % | 1.2365 | 1.2373 | pass | no |
| T500k | 3 | 0.4094 | 0.4073 | 0.4115 | 1.0002 | 0.062 % | 1.2379 | 1.2403 | pass | no |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261113, 64 builds per sample, tau per mesh in scores.json.

## Per mesh (reported, never gated)

| mesh | tier | triangles | region radius | pairs | kept exact (share) | tested exact | tested learned (mean, worst seed) | holes learned (mean) | hole share | worst-seed ratio | constant ratio | distance ratio | idea 89's worst hole share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | 1.3216 | 32768 | 240.9 (0.74 %) | 32768.0 | 3790.5 | 2.7 | 1.13 % | 0.4010 | 1.2379 | 1.2372 | 0.0156 |
| T100k_1 | T100k | 92507 | 1.2201 | 32768 | 241.6 (0.74 %) | 32768.0 | 3356.0 | 3.9 | 1.62 % | 0.3835 | 1.2370 | 1.2391 | 0.0102 |
| T100k_2 | T100k | 120414 | 1.1650 | 32768 | 227.9 (0.70 %) | 32768.0 | 3221.5 | 1.8 | 0.79 % | 0.3833 | 1.2354 | 1.2357 | 0.0314 |
| T250k_3 | T250k | 202027 | 2.5375 | 32768 | 244.9 (0.75 %) | 32768.0 | 3704.1 | 2.7 | 1.08 % | 0.4030 | 1.2365 | 1.2373 | 0.0205 |
| T250k_2 | T250k | 208739 | 1.9900 | 32768 | 239.9 (0.73 %) | 32768.0 | 4281.5 | 1.0 | 0.42 % | 0.4320 | 1.2362 | 1.2370 | 0.0191 |
| T250k_1 | T250k | 210815 | 1.3788 | 32768 | 243.3 (0.74 %) | 32768.0 | 3529.3 | 2.4 | 0.98 % | 0.3918 | 1.2383 | 1.2396 | 0.0151 |
| T500k_3 | T500k | 402375 | 2.9973 | 32768 | 256.9 (0.78 %) | 32768.0 | 3844.0 | 4.6 | 1.80 % | 0.4148 | 1.2379 | 1.2405 | 0.0148 |
| T500k_1 | T500k | 403068 | 2.7155 | 32768 | 247.3 (0.75 %) | 32768.0 | 3605.6 | 3.0 | 1.22 % | 0.4043 | 1.2369 | 1.2383 | 0.0124 |
| T500k_2 | T500k | 439678 | 3.0588 | 32768 | 246.6 (0.75 %) | 32768.0 | 3641.4 | 3.1 | 1.26 % | 0.4094 | 1.2382 | 1.2403 | 0.0104 |

## Per shell (reported, never gated): exact kept share and lit tiles

| mesh | shell | distance | views | exact kept share | lit tiles (mean) |
|---|---:|---:|---:|---:|---:|
| T100k_3 | 0 | 7.943 | 36 | 1.014 % | 44.9 |
| T100k_3 | 1 | 15.886 | 36 | 0.670 % | 15.4 |
| T100k_3 | 2 | 31.773 | 36 | 0.521 % | 5.2 |
| T100k_1 | 0 | 7.587 | 36 | 1.021 % | 42.3 |
| T100k_1 | 1 | 15.174 | 36 | 0.670 % | 14.0 |
| T100k_1 | 2 | 30.348 | 36 | 0.521 % | 4.8 |
| T100k_2 | 0 | 7.942 | 36 | 0.951 % | 36.1 |
| T100k_2 | 1 | 15.883 | 36 | 0.628 % | 12.4 |
| T100k_2 | 2 | 31.766 | 36 | 0.507 % | 4.1 |
| T250k_3 | 0 | 15.760 | 36 | 1.049 % | 42.6 |
| T250k_3 | 1 | 31.520 | 36 | 0.670 % | 14.2 |
| T250k_3 | 2 | 63.041 | 36 | 0.523 % | 5.1 |
| T250k_2 | 0 | 12.633 | 36 | 1.021 % | 41.9 |
| T250k_2 | 1 | 25.265 | 36 | 0.668 % | 14.2 |
| T250k_2 | 2 | 50.531 | 36 | 0.508 % | 4.5 |
| T250k_1 | 0 | 8.596 | 36 | 1.045 % | 42.0 |
| T250k_1 | 1 | 17.192 | 36 | 0.670 % | 13.8 |
| T250k_1 | 2 | 34.384 | 36 | 0.513 % | 4.7 |
| T500k_3 | 0 | 18.014 | 36 | 1.124 % | 47.5 |
| T500k_3 | 1 | 36.029 | 36 | 0.703 % | 15.6 |
| T500k_3 | 2 | 72.058 | 36 | 0.525 % | 5.4 |
| T500k_1 | 0 | 16.385 | 36 | 1.066 % | 45.3 |
| T500k_1 | 1 | 32.771 | 36 | 0.685 % | 14.6 |
| T500k_1 | 2 | 65.541 | 36 | 0.513 % | 5.1 |
| T500k_2 | 0 | 18.520 | 36 | 1.061 % | 44.4 |
| T500k_2 | 1 | 37.040 | 36 | 0.678 % | 15.1 |
| T500k_2 | 2 | 74.079 | 36 | 0.518 % | 5.2 |

## What this does not say

- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.
- The frusta are built outside the timed part; shading is not timed.
- The lights are synthetic (one set per mesh, drawn in the mesh's extent); a moved light needs new labels and training.
- Holes are reported as raw data, not a caveat, and are not a gate criterion.
- Quick runs use the quick pair, one seed and 3 timed rounds, and are never a verdict.
