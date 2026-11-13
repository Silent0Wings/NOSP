# 99_occlusion_live_onion_cache - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes with idea 95's trained networks (3 seeds), on 8 camera paths per mesh of 240 frames each (seed 20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of (CPU time of the frame's cache lookup, and on a miss its features, inference, index build and index upload + the GPU draw time of the frame's live network kept mesh) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_live_onion_cache.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 0/3 pass).

| tier | meshes | (CPU + live net GPU) / full GPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 17.5364 | 13.1991 | 21.2879 | 1.0001 | 0.005 % | fail |
| T250k | 3 | 17.0078 | 13.1384 | 20.6764 | 1.0000 | 0.004 % | fail |
| T500k | 3 | 17.0650 | 13.1422 | 20.6573 | 1.0000 | 0.004 % | fail |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 240 frames each; order seed 20261299.

## Per tier, reported with the gate

| tier | live net GPU / full GPU (no CPU) | (CPU + back-face GPU) / full GPU | (CPU + net) / (CPU + back-face) | CPU / full GPU |
|---|---:|---:|---:|---:|
| T100k | 0.4001 | 6.4905 | 2.5551 | 16.9675 |
| T250k | 0.5481 | 5.7508 | 2.9692 | 16.5395 |
| T500k | 0.5456 | 5.3498 | 3.2507 | 16.5194 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | hit rate | CPU ns per hit | CPU ns per miss | kept triangles (mean) | live ns per frame (net, mean) | live net GPU ns (mean) | full GPU ns (mean) | idea 96 net GPU ns (mean, no CPU) | holes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k_3 | T100k | 86431 | 0.9401 | 1669.2705 | 5091316.8116 | 24100 | 311974.7750 | 5456.8236 | 17855.7458 | 5529.4722 | not wired |
| T100k_1 | T100k | 92507 | 0.9401 | 1765.9649 | 5551893.9130 | 31797 | 342493.8937 | 8298.3903 | 20747.5917 | 8613.1883 | not wired |
| T100k_2 | T100k | 120414 | 0.9401 | 1772.2253 | 7861011.0145 | 66164 | 489240.2806 | 16732.3986 | 27912.1667 | 17235.2994 | not wired |
| T250k_3 | T250k | 202027 | 0.9401 | 1720.3693 | 12815308.9855 | 100982 | 793071.5444 | 23870.6069 | 45491.5292 | 24270.8457 | not wired |
| T250k_2 | T250k | 208739 | 0.9401 | 1821.6620 | 12933594.4928 | 92790 | 798461.4028 | 22080.4306 | 47000.8000 | 22666.9290 | not wired |
| T250k_1 | T250k | 210815 | 0.9401 | 1912.2438 | 13233671.8841 | 107606 | 820662.6458 | 26223.1319 | 48465.9000 | 26669.6759 | not wired |
| T500k_3 | T500k | 402375 | 0.9401 | 2057.1745 | 24345653.6232 | 209515 | 1507754.5229 | 47617.3528 | 88669.9625 | 48952.2562 | not wired |
| T500k_1 | T500k | 403068 | 0.9401 | 2136.1958 | 24421981.7391 | 176638 | 1505694.1806 | 40910.9861 | 89202.4417 | 41878.4352 | not wired |
| T500k_2 | T500k | 439678 | 0.9401 | 2146.0572 | 27668775.3623 | 243365 | 1715766.4208 | 56504.5458 | 98871.9167 | 57211.6173 | not wired |

## What this does not say

- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.
- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.
- The live ball reuses networks trained on idea 79's bucket balls; a camera far from every trained ball is outside their training range (plan section 5). Holes are not measured in this version.
- The gate was declared by the owner in round 50 (plan section 2).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
