# 99_occlusion_live_onion_cache - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes with idea 95's trained networks (3 seeds), on 8 camera paths per mesh of 240 frames each (seed 20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of (CPU time of the frame's cache lookup, and on a miss its features, inference, index build and index upload + the GPU draw time of the frame's live network kept mesh) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (plan_occlusion_live_onion_cache.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 0/3 pass).

| tier | meshes | (CPU + live net GPU) / full GPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 17.6416 | 13.4205 | 21.4039 | 1.0001 | 0.006 % | fail |
| T250k | 3 | 16.8901 | 12.9472 | 20.6558 | 1.0000 | 0.005 % | fail |
| T500k | 3 | 17.4478 | 13.4363 | 21.0325 | 1.0000 | 0.005 % | fail |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 240 frames each; order seed 20261299.

## Per tier, reported with the gate

| tier | live net GPU / full GPU (no CPU) | (CPU + back-face GPU) / full GPU | (CPU + net) / (CPU + back-face) | CPU / full GPU |
|---|---:|---:|---:|---:|
| T100k | 0.4001 | 6.4608 | 2.5717 | 17.3406 |
| T250k | 0.5482 | 5.6722 | 2.9935 | 16.4390 |
| T500k | 0.5455 | 5.4530 | 3.2654 | 16.9170 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | hit rate | CPU ns per hit | CPU ns per miss | kept triangles (mean) | live ns per frame (net, mean) | live net GPU ns (mean) | full GPU ns (mean) | idea 96 net GPU ns (mean, no CPU) | holes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k_3 | T100k | 86431 | 0.9401 | 1779.8523 | 5076397.6812 | 24100 | 311184.0965 | 5455.7806 | 17845.0875 | 5529.4722 | not wired |
| T100k_1 | T100k | 92507 | 0.9401 | 1700.5540 | 5431951.5942 | 31797 | 335262.6069 | 8312.6417 | 20783.0250 | 8613.1883 | not wired |
| T100k_2 | T100k | 120414 | 0.9401 | 1770.5448 | 7855252.4638 | 66164 | 488922.6389 | 16761.2500 | 27957.3083 | 17235.2994 | not wired |
| T250k_3 | T250k | 202027 | 0.9401 | 1813.5180 | 12253663.7681 | 100982 | 759199.6056 | 23551.3069 | 44873.0083 | 24270.8457 | not wired |
| T250k_2 | T250k | 208739 | 0.9401 | 1944.9677 | 12728683.7681 | 92790 | 786145.8701 | 21922.2764 | 46662.7833 | 22666.9290 | not wired |
| T250k_1 | T250k | 210815 | 0.9401 | 1973.5549 | 12756430.7246 | 107606 | 791642.2347 | 25729.8389 | 47549.5250 | 26669.6759 | not wired |
| T500k_3 | T500k | 402375 | 0.9401 | 2175.3278 | 24401610.4348 | 209515 | 1510123.3250 | 46523.4986 | 86648.5458 | 48952.2562 | not wired |
| T500k_1 | T500k | 403068 | 0.9401 | 2030.6002 | 24321629.2754 | 176638 | 1498536.2625 | 39863.0333 | 86931.6125 | 41878.4352 | not wired |
| T500k_2 | T500k | 439678 | 0.9401 | 2157.3038 | 27736806.9565 | 243365 | 1717939.0972 | 54591.8403 | 95531.4333 | 57211.6173 | not wired |

## What this does not say

- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.
- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.
- The live ball reuses networks trained on idea 79's bucket balls; a camera far from every trained ball is outside their training range (plan section 5). Holes are not measured in this version.
- The gate was declared by the owner in round 50 (plan section 2).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
