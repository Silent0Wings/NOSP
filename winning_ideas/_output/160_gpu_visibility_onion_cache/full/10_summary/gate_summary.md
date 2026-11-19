# 160_gpu_visibility_onion_cache - gate summary (full run; timing 'fast', 64 frames per sample)

gate: DECLARED under the standard gate (wave brief, 2026-11-18) and the owner's split decision of 2026-11-18: the verdict is on V2 ALONE, the network with the onion cache on the GPU (inside a stored answer's validity zone the last visible list is reused with no work; the network runs only when the camera leaves the zone). The verdict, for every size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views ideas 125 and 145 use, each view walked as a camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of V2's whole frame time (decision + draw, GPU timer query, every cost inside the query: network passes, cache test, list writes and the draw) is below the three live GPU culls (frustum, back-face cone and depth pyramid per part, one indirect multi-draw, the pyramid of the frame) AND below the plain whole-mesh draw, and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is below 1 against each of the two baselines. Per tier, a pooled A/A control (the live baseline run twice) must be within the limits (ratio within 0.25 % of 1, CI half-width at most 0.5 %), else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible parts V2 did not draw) are reported only, never pass or fail. V1, V3, V4 are reported beside it; a reported variant faster than V2 on a tier is named in the summary as not a clean pass.

Gate declared 2026-11-18 under the standard-gate authorisation and the owner's split decision: V2 alone, per tier, against the live culls and the whole mesh (plan_gpu_visibility_onion_cache.md).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1 and median_ratio_vs_whole < 1 and ci_upper_vs_whole < 1: 3/3 pass). a reported variant is faster than the gated one: not a clean pass (T100k: V3 faster than V2; T250k: V3 faster than V2; T500k: V3 faster than V2).

Where a network runs: always on the GPU, in the tool's compute shader, FP32. The gated V2: the network runs only when the camera leaves the validity zone of the stored list; inside the zone the stored list is drawn with no network run. v1, v3, v4 are reported beside it.

## Every variant against the live baseline and the whole mesh, pooled per tier, worst seed (V2 is the gated variant; the other three are reported beside it)

| tier | variant | vs live (median) | vs live (CI upper) | vs whole mesh (median) | vs whole mesh (CI upper) | role | no room (pre-check) |
|---|---|---:|---:|---:|---:|---|---|
| T100k | V1 | 2.9 % faster | 0.9727 | 222.2 % slower | 3.2479 | reported |  |
| T100k | V2 | 77.3 % faster | 0.2307 | 15.4 % faster | 0.8612 | gated |  |
| T100k | V3 | 83.0 % faster | 0.1760 | 36.7 % faster | 0.6569 | reported |  |
| T100k | V4 | 28.5 % faster | 0.7172 | 116.0 % slower | 2.1986 | reported |  |
| T250k | V1 | 4.7 % faster | 0.9622 | 89.0 % slower | 1.9117 | reported |  |
| T250k | V2 | 64.1 % faster | 0.3612 | 28.9 % faster | 0.7176 | gated |  |
| T250k | V3 | 68.3 % faster | 0.3222 | 37.1 % faster | 0.6406 | reported |  |
| T250k | V4 | 18.9 % faster | 0.8167 | 65.7 % slower | 1.6696 | reported |  |
| T500k | V1 | 8.6 % faster | 0.9306 | 35.0 % slower | 1.3722 | reported |  |
| T500k | V2 | 62.3 % faster | 0.3820 | 44.5 % faster | 0.5650 | gated |  |
| T500k | V3 | 67.2 % faster | 0.3355 | 51.6 % faster | 0.4973 | reported |  |
| T500k | V4 | 15.6 % faster | 0.8466 | 24.1 % slower | 1.2555 | reported |  |

## What makes V2 specific: cache hit rate (share of frames that reuse the stored list; no network run)

Camera path: 4 degrees out and back, 64 frames per cold pass and per warm pass; zone (validity ball) 2 degrees: a stored answer holds while the eye stays inside its ball (angle and distance limits of visibility_core.inside_ball).

| tier | hit rate measured, cold pass | warm pass | expected by the rule, cold | warm | at 1 deg zone, cold / warm | at 4 deg zone, cold / warm |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 89.6 % | 90.2 % | 89.5 % | 90.1 % | 78.7 % / 79.5 % | 95.8 % / 96.0 % |
| T250k | 90.1 % | 90.6 % | 89.7 % | 90.1 % | 78.5 % / 79.3 % | 95.6 % / 95.9 % |
| T500k | 89.7 % | 90.5 % | 89.5 % | 90.0 % | 78.6 % / 79.2 % | 95.6 % / 95.8 % |

The expected column is the cache rule run on the recorded camera paths (no GPU); the measured column is the tool's count for seed 1337. The sensitivity columns re-run the same rule at other zone sizes, and are not measured timings.


A/A control per tier (live twice): T100k median 1.0002, half-width 0.045 %; T250k median 0.9995, half-width 0.026 %; T500k median 0.9999, half-width 0.016 %.
Whole mesh against live: T100k 69.2 % faster; T250k 51.0 % faster; T500k 32.0 % faster.


## Per mesh (first seed): microseconds per frame, network runs per frame (cold pass, warm pass), parts drawn, holes (reported, never gated)

| mesh | parts | truly visible | arm | us per frame (cold, warm) | network runs per frame | parts drawn | visible parts wrongly hidden | their pixels |
|---|---:|---:|---|---|---|---:|---:|---:|
| T100k_1 | 1464 | 20.7 % | whole | 11.9 (11.9, 11.9) | 0.000, 0.000 | 100 % | 0 | 0 |
| T100k_1 | 1464 | 20.7 % | live | 44.5 (43.8, 44.8) | 0.000, 0.000 | 92.9 % | 0.01 % | 0.000 % |
| T100k_1 | 1464 | 20.7 % | v1_seed1337 | 38.0 (38.1, 37.5) | 1.000, 1.000 | 42.1 % | 0.81 % | 0.019 % |
| T100k_1 | 1464 | 20.7 % | v2_seed1337 | 9.8 (9.9, 9.5) | 0.105, 0.097 | 42.1 % | 0.81 % | 0.019 % |
| T100k_1 | 1464 | 20.7 % | v3_seed1337 | 7.2 (8.4, 5.9) | 0.072, 0.004 | 40.3 % | 1.01 % | 0.024 % |
| T100k_1 | 1464 | 20.7 % | v4_seed1337 | 31.8 (30.5, 32.5) | 0.072, 0.004 | 86.9 % | 0.12 % | 0.003 % |
| T100k_2 | 1902 | 37.3 % | whole | 15.9 (15.9, 15.9) | 0.000, 0.000 | 100 % | 0 | 0 |
| T100k_2 | 1902 | 37.3 % | live | 45.4 (44.8, 45.6) | 0.000, 0.000 | 78.6 % | 0.00 % | 0.000 % |
| T100k_2 | 1902 | 37.3 % | v1_seed1337 | 43.7 (43.8, 43.1) | 1.000, 1.000 | 55.1 % | 0.84 % | 0.060 % |
| T100k_2 | 1902 | 37.3 % | v2_seed1337 | 14.6 (14.7, 14.4) | 0.110, 0.102 | 55.1 % | 0.84 % | 0.060 % |
| T100k_2 | 1902 | 37.3 % | v3_seed1337 | 11.8 (12.8, 10.6) | 0.061, 0.001 | 53.5 % | 1.20 % | 0.087 % |
| T100k_2 | 1902 | 37.3 % | v4_seed1337 | 33.6 (33.4, 33.2) | 0.061, 0.001 | 75.1 % | 0.15 % | 0.010 % |
| T100k_3 | 1372 | 9.1 % | whole | 10.6 (10.6, 10.6) | 0.000, 0.000 | 100 % | 0 | 0 |
| T100k_3 | 1372 | 9.1 % | live | 34.4 (34.0, 34.4) | 0.000, 0.000 | 51.3 % | 0.00 % | 0.000 % |
| T100k_3 | 1372 | 9.1 % | v1_seed1337 | 35.9 (35.9, 35.5) | 1.000, 1.000 | 19.6 % | 0.86 % | 0.006 % |
| T100k_3 | 1372 | 9.1 % | v2_seed1337 | 7.1 (7.2, 7.0) | 0.097, 0.094 | 19.6 % | 0.86 % | 0.006 % |
| T100k_3 | 1372 | 9.1 % | v3_seed1337 | 4.9 (6.0, 3.5) | 0.072, 0.005 | 19.0 % | 1.04 % | 0.007 % |
| T100k_3 | 1372 | 9.1 % | v4_seed1337 | 22.8 (23.0, 22.1) | 0.000, 0.000 | 51.9 % | 0.00 % | 0.000 % |
| T250k_1 | 3315 | 27.1 % | whole | 29.1 (29.1, 29.1) | 0.000, 0.000 | 100 % | 0 | 0 |
| T250k_1 | 3315 | 27.1 % | live | 57.8 (57.4, 57.8) | 0.000, 0.000 | 87.6 % | 0.00 % | 0.000 % |
| T250k_1 | 3315 | 27.1 % | v1_seed1337 | 53.7 (53.7, 53.2) | 1.000, 1.000 | 48.0 % | 0.92 % | 0.073 % |
| T250k_1 | 3315 | 27.1 % | v2_seed1337 | 20.7 (20.7, 20.6) | 0.096, 0.094 | 48.0 % | 0.92 % | 0.073 % |
| T250k_1 | 3315 | 27.1 % | v3_seed1337 | 18.2 (19.7, 16.5) | 0.086, 0.008 | 46.6 % | 1.23 % | 0.097 % |
| T250k_1 | 3315 | 27.1 % | v4_seed1337 | 47.3 (46.9, 47.2) | 0.086, 0.008 | 83.7 % | 0.11 % | 0.009 % |
| T250k_2 | 3284 | 20.0 % | whole | 27.7 (27.7, 27.7) | 0.000, 0.000 | 100 % | 0 | 0 |
| T250k_2 | 3284 | 20.0 % | live | 57.4 (57.0, 57.4) | 0.000, 0.000 | 88.3 % | 0.00 % | 0.000 % |
| T250k_2 | 3284 | 20.0 % | v1_seed1337 | 49.5 (49.5, 48.9) | 1.000, 1.000 | 42.0 % | 1.08 % | 0.058 % |
| T250k_2 | 3284 | 20.0 % | v2_seed1337 | 18.3 (18.4, 18.1) | 0.101, 0.094 | 42.0 % | 1.09 % | 0.058 % |
| T250k_2 | 3284 | 20.0 % | v3_seed1337 | 15.2 (16.3, 13.9) | 0.067, 0.005 | 39.6 % | 1.61 % | 0.087 % |
| T250k_2 | 3284 | 20.0 % | v4_seed1337 | 46.1 (46.1, 45.5) | 0.000, 0.000 | 88.3 % | 0.00 % | 0.000 % |
| T250k_3 | 3177 | 21.3 % | whole | 27.3 (27.3, 27.2) | 0.000, 0.000 | 100 % | 0 | 0 |
| T250k_3 | 3177 | 21.3 % | live | 55.6 (55.2, 55.7) | 0.000, 0.000 | 82.5 % | 0.00 % | 0.000 % |
| T250k_3 | 3177 | 21.3 % | v1_seed1337 | 52.3 (52.2, 51.8) | 1.000, 1.000 | 47.3 % | 0.87 % | 0.055 % |
| T250k_3 | 3177 | 21.3 % | v2_seed1337 | 19.5 (19.6, 19.3) | 0.100, 0.094 | 47.3 % | 0.87 % | 0.055 % |
| T250k_3 | 3177 | 21.3 % | v3_seed1337 | 16.6 (17.9, 15.2) | 0.074, 0.005 | 44.8 % | 1.41 % | 0.089 % |
| T250k_3 | 3177 | 21.3 % | v4_seed1337 | 45.0 (44.6, 44.8) | 0.074, 0.005 | 83.3 % | 0.10 % | 0.006 % |
| T500k_1 | 6318 | 18.3 % | whole | 59.2 (59.2, 59.1) | 0.000, 0.000 | 100 % | 0 | 0 |
| T500k_1 | 6318 | 18.3 % | live | 87.0 (86.5, 87.1) | 0.000, 0.000 | 86.6 % | 0.00 % | 0.000 % |
| T500k_1 | 6318 | 18.3 % | v1_seed1337 | 78.2 (78.0, 77.8) | 1.000, 1.000 | 41.6 % | 0.53 % | 0.045 % |
| T500k_1 | 6318 | 18.3 % | v2_seed1337 | 32.8 (32.9, 32.6) | 0.101, 0.094 | 41.6 % | 0.53 % | 0.045 % |
| T500k_1 | 6318 | 18.3 % | v3_seed1337 | 28.2 (29.6, 26.6) | 0.060, 0.001 | 39.6 % | 0.71 % | 0.061 % |
| T500k_1 | 6318 | 18.3 % | v4_seed1337 | 73.3 (73.4, 72.7) | 0.000, 0.000 | 86.3 % | 0.00 % | 0.000 % |
| T500k_2 | 6889 | 19.8 % | whole | 62.6 (62.6, 62.6) | 0.000, 0.000 | 100 % | 0 | 0 |
| T500k_2 | 6889 | 19.8 % | live | 91.9 (91.5, 91.9) | 0.000, 0.000 | 88.6 % | 0.00 % | 0.000 % |
| T500k_2 | 6889 | 19.8 % | v1_seed1337 | 91.9 (91.8, 91.6) | 1.000, 1.000 | 48.7 % | 0.48 % | 0.051 % |
| T500k_2 | 6889 | 19.8 % | v2_seed1337 | 41.4 (41.5, 41.1) | 0.106, 0.098 | 48.7 % | 0.48 % | 0.051 % |
| T500k_2 | 6889 | 19.8 % | v3_seed1337 | 36.9 (38.8, 34.8) | 0.079, 0.008 | 47.0 % | 0.65 % | 0.070 % |
| T500k_2 | 6889 | 19.8 % | v4_seed1337 | 79.7 (79.9, 79.0) | 0.000, 0.000 | 88.6 % | 0.00 % | 0.000 % |
| T500k_3 | 6308 | 14.7 % | whole | 52.1 (52.1, 52.1) | 0.000, 0.000 | 100 % | 0 | 0 |
| T500k_3 | 6308 | 14.7 % | live | 77.0 (76.6, 77.1) | 0.000, 0.000 | 77.5 % | 0.00 % | 0.000 % |
| T500k_3 | 6308 | 14.7 % | v1_seed1337 | 70.1 (70.0, 69.8) | 1.000, 1.000 | 36.4 % | 0.70 % | 0.071 % |
| T500k_3 | 6308 | 14.7 % | v2_seed1337 | 28.7 (28.8, 28.5) | 0.102, 0.094 | 36.4 % | 0.70 % | 0.071 % |
| T500k_3 | 6308 | 14.7 % | v3_seed1337 | 25.2 (26.9, 23.4) | 0.080, 0.006 | 34.9 % | 0.95 % | 0.097 % |
| T500k_3 | 6308 | 14.7 % | v4_seed1337 | 64.5 (64.8, 63.7) | 0.000, 0.000 | 78.3 % | 0.00 % | 0.000 % |

## Networks against the per-part prior (guard, held views; holes reported, never gated)

| mesh | seed | kind | trained | cut | calibrated wrong share | hides | wrongly hidden | prior hides | prior wrongly hidden | beats prior |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|
| T100k_1 | 1337 | all | yes | -1.823 | 1.00 % | 57.91 % | 0.77 % | 12.98 % | 0.03 % | NO (flagged) |
| T100k_1 | 1337 | occ | yes | -1.906 | 1.00 % | 55.08 % | 0.80 % | 13.23 % | 0.03 % | NO (flagged) |
| T100k_1 | 2024 | all | yes | -2.103 | 1.00 % | 58.78 % | 0.87 % | 12.98 % | 0.03 % | NO (flagged) |
| T100k_1 | 2024 | occ | yes | -2.090 | 1.00 % | 57.40 % | 1.02 % | 13.23 % | 0.03 % | NO (flagged) |
| T100k_1 | 7 | all | yes | -1.940 | 1.00 % | 55.50 % | 0.60 % | 12.98 % | 0.03 % | NO (flagged) |
| T100k_1 | 7 | occ | yes | -1.914 | 1.00 % | 52.66 % | 0.59 % | 13.23 % | 0.03 % | NO (flagged) |
| T100k_2 | 1337 | all | yes | -1.328 | 1.00 % | 44.88 % | 0.83 % | 4.89 % | 0.00 % | NO (flagged) |
| T100k_2 | 1337 | occ | yes | -1.239 | 1.00 % | 30.85 % | 0.80 % | 0.82 % | 0.00 % | NO (flagged) |
| T100k_2 | 2024 | all | yes | -1.151 | 1.00 % | 45.53 % | 1.04 % | 4.89 % | 0.00 % | NO (flagged) |
| T100k_2 | 2024 | occ | yes | -1.328 | 1.00 % | 30.05 % | 0.87 % | 0.82 % | 0.00 % | NO (flagged) |
| T100k_2 | 7 | all | yes | -1.241 | 1.00 % | 44.09 % | 0.72 % | 4.89 % | 0.00 % | NO (flagged) |
| T100k_2 | 7 | occ | yes | -1.194 | 1.00 % | 29.82 % | 0.86 % | 0.82 % | 0.00 % | NO (flagged) |
| T100k_3 | 1337 | all | yes | -2.237 | 0.99 % | 80.37 % | 0.90 % | 55.69 % | 0.07 % | NO (flagged) |
| T100k_3 | 1337 | occ | yes | -2.118 | 0.99 % | 80.72 % | 1.06 % | 56.54 % | 0.07 % | NO (flagged) |
| T100k_3 | 2024 | all | yes | -2.453 | 1.00 % | 80.00 % | 0.76 % | 55.69 % | 0.07 % | NO (flagged) |
| T100k_3 | 2024 | occ | yes | -2.449 | 1.00 % | 79.51 % | 0.74 % | 56.54 % | 0.07 % | NO (flagged) |
| T100k_3 | 7 | all | yes | -2.345 | 1.00 % | 80.26 % | 0.84 % | 55.69 % | 0.07 % | NO (flagged) |
| T100k_3 | 7 | occ | yes | -2.346 | 1.00 % | 79.95 % | 0.84 % | 56.54 % | 0.07 % | NO (flagged) |
| T250k_1 | 1337 | all | yes | -1.624 | 1.00 % | 51.98 % | 0.90 % | 6.30 % | 0.01 % | NO (flagged) |
| T250k_1 | 1337 | occ | yes | -1.608 | 1.00 % | 46.09 % | 0.88 % | 6.83 % | 0.01 % | NO (flagged) |
| T250k_1 | 2024 | all | yes | -1.668 | 1.00 % | 52.69 % | 1.08 % | 6.30 % | 0.01 % | NO (flagged) |
| T250k_1 | 2024 | occ | yes | -1.709 | 1.00 % | 44.73 % | 0.72 % | 6.83 % | 0.01 % | NO (flagged) |
| T250k_1 | 7 | all | yes | -1.596 | 1.00 % | 51.74 % | 0.86 % | 6.30 % | 0.01 % | NO (flagged) |
| T250k_1 | 7 | occ | yes | -1.411 | 1.00 % | 46.17 % | 0.93 % | 6.83 % | 0.01 % | NO (flagged) |
| T250k_2 | 1337 | all | yes | -1.869 | 1.00 % | 57.98 % | 1.08 % | 10.87 % | 0.04 % | NO (flagged) |
| T250k_2 | 1337 | occ | yes | -1.909 | 1.00 % | 53.19 % | 0.94 % | 11.58 % | 0.04 % | NO (flagged) |
| T250k_2 | 2024 | all | yes | -2.041 | 1.00 % | 56.32 % | 1.01 % | 10.87 % | 0.04 % | NO (flagged) |
| T250k_2 | 2024 | occ | yes | -2.000 | 1.00 % | 52.30 % | 0.99 % | 11.58 % | 0.04 % | NO (flagged) |
| T250k_2 | 7 | all | yes | -1.906 | 1.00 % | 56.61 % | 0.98 % | 10.87 % | 0.04 % | NO (flagged) |
| T250k_2 | 7 | occ | yes | -1.874 | 1.00 % | 52.77 % | 1.00 % | 11.58 % | 0.04 % | NO (flagged) |
| T250k_3 | 1337 | all | yes | -1.806 | 1.00 % | 52.63 % | 0.86 % | 6.70 % | 0.00 % | NO (flagged) |
| T250k_3 | 1337 | occ | yes | -1.826 | 1.00 % | 46.26 % | 0.74 % | 6.83 % | 0.00 % | NO (flagged) |
| T250k_3 | 2024 | all | yes | -2.082 | 1.00 % | 51.14 % | 0.81 % | 6.70 % | 0.00 % | NO (flagged) |
| T250k_3 | 2024 | occ | yes | -2.033 | 1.00 % | 45.43 % | 0.80 % | 6.83 % | 0.00 % | NO (flagged) |
| T250k_3 | 7 | all | yes | -2.042 | 1.00 % | 49.36 % | 0.56 % | 6.70 % | 0.00 % | NO (flagged) |
| T250k_3 | 7 | occ | yes | -2.011 | 1.00 % | 44.17 % | 0.60 % | 6.83 % | 0.00 % | NO (flagged) |
| T500k_1 | 1337 | all | yes | -2.462 | 1.00 % | 58.37 % | 0.54 % | 20.16 % | 0.07 % | NO (flagged) |
| T500k_1 | 1337 | occ | yes | -2.473 | 1.00 % | 54.15 % | 0.52 % | 18.14 % | 0.07 % | NO (flagged) |
| T500k_1 | 2024 | all | yes | -2.544 | 1.00 % | 59.22 % | 0.60 % | 20.16 % | 0.07 % | NO (flagged) |
| T500k_1 | 2024 | occ | yes | -2.366 | 1.00 % | 58.43 % | 0.94 % | 18.14 % | 0.07 % | NO (flagged) |
| T500k_1 | 7 | all | yes | -2.392 | 1.00 % | 61.53 % | 0.90 % | 20.16 % | 0.07 % | NO (flagged) |
| T500k_1 | 7 | occ | yes | -2.319 | 1.00 % | 55.63 % | 0.66 % | 18.14 % | 0.07 % | NO (flagged) |
| T500k_2 | 1337 | all | yes | -2.237 | 1.00 % | 51.28 % | 0.49 % | 12.44 % | 0.03 % | NO (flagged) |
| T500k_2 | 1337 | occ | yes | -2.256 | 1.00 % | 47.33 % | 0.54 % | 11.31 % | 0.03 % | NO (flagged) |
| T500k_2 | 2024 | all | yes | -2.360 | 1.00 % | 51.78 % | 0.52 % | 12.44 % | 0.03 % | NO (flagged) |
| T500k_2 | 2024 | occ | yes | -2.364 | 1.00 % | 47.05 % | 0.54 % | 11.31 % | 0.03 % | NO (flagged) |
| T500k_2 | 7 | all | yes | -2.208 | 1.00 % | 53.18 % | 0.69 % | 12.44 % | 0.03 % | NO (flagged) |
| T500k_2 | 7 | occ | yes | -2.208 | 1.00 % | 48.32 % | 0.69 % | 11.31 % | 0.03 % | NO (flagged) |
| T500k_3 | 1337 | all | yes | -2.190 | 1.00 % | 63.63 % | 0.71 % | 30.60 % | 0.02 % | NO (flagged) |
| T500k_3 | 1337 | occ | yes | -2.170 | 1.00 % | 61.42 % | 0.70 % | 31.85 % | 0.02 % | NO (flagged) |
| T500k_3 | 2024 | all | yes | -2.345 | 1.00 % | 64.03 % | 0.71 % | 30.60 % | 0.02 % | NO (flagged) |
| T500k_3 | 2024 | occ | yes | -2.321 | 1.00 % | 62.48 % | 0.83 % | 31.85 % | 0.02 % | NO (flagged) |
| T500k_3 | 7 | all | yes | -2.333 | 1.00 % | 63.95 % | 0.74 % | 30.60 % | 0.02 % | NO (flagged) |
| T500k_3 | 7 | occ | yes | -2.313 | 1.00 % | 61.38 % | 0.68 % | 31.85 % | 0.02 % | NO (flagged) |

Networks that do not beat the per-part prior: T100k_1 seed 1337 all, T100k_1 seed 1337 occ, T100k_1 seed 2024 all, T100k_1 seed 2024 occ, T100k_1 seed 7 all, T100k_1 seed 7 occ, T100k_2 seed 1337 all, T100k_2 seed 1337 occ, T100k_2 seed 2024 all, T100k_2 seed 2024 occ, T100k_2 seed 7 all, T100k_2 seed 7 occ, T100k_3 seed 1337 all, T100k_3 seed 1337 occ, T100k_3 seed 2024 all, T100k_3 seed 2024 occ, T100k_3 seed 7 all, T100k_3 seed 7 occ, T250k_1 seed 1337 all, T250k_1 seed 1337 occ, T250k_1 seed 2024 all, T250k_1 seed 2024 occ, T250k_1 seed 7 all, T250k_1 seed 7 occ, T250k_2 seed 1337 all, T250k_2 seed 1337 occ, T250k_2 seed 2024 all, T250k_2 seed 2024 occ, T250k_2 seed 7 all, T250k_2 seed 7 occ, T250k_3 seed 1337 all, T250k_3 seed 1337 occ, T250k_3 seed 2024 all, T250k_3 seed 2024 occ, T250k_3 seed 7 all, T250k_3 seed 7 occ, T500k_1 seed 1337 all, T500k_1 seed 1337 occ, T500k_1 seed 2024 all, T500k_1 seed 2024 occ, T500k_1 seed 7 all, T500k_1 seed 7 occ, T500k_2 seed 1337 all, T500k_2 seed 1337 occ, T500k_2 seed 2024 all, T500k_2 seed 2024 occ, T500k_2 seed 7 all, T500k_2 seed 7 occ, T500k_3 seed 1337 all, T500k_3 seed 1337 occ, T500k_3 seed 2024 all, T500k_3 seed 2024 occ, T500k_3 seed 7 all, T500k_3 seed 7 occ.


## What this does not say

- A frame here is one mesh on an offscreen 1024 x 1024 target, flat shading; not a game frame.
- The path cost of a view is the mean of a cold pass (caches empty) and a warm pass over the same path.
- The live baseline tests against the depth pyramid of the last frame (one phase); it can show a part one frame late. Its holes are counted like every arm's.
- Holes are parts with pixels in the exact render that an arm did not draw, on audited frames only.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views.
- Host work (idea 149's tool, since 2026-11-18): the validity test and the decision to run the network run on the host; their time is measured per frame (host_decide_us) and is INSIDE the gated number: frame = max(GPU, host submit) + host decide, the rule of idea 145, for every arm.
