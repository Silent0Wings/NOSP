# 86_wide_bvh_cpu - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of tinybvh's BVH8_CPU / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_wide_bvh_cpu.md section 2).

The gated pair is tinybvh's BVH8_CPU over the default SAH tree at 64 rays per side. Below 1 is better. The A/A control reads sah_b over sah, with the half-width of its CI.

| mesh | tb_bvh8/sah | CI upper | A/A sah_b/sah | A/A half-width | gate |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 0.3715 | 0.3734 | 0.9998 | 0.076 % | pass |
| elongated_diagonal | 0.3984 | 0.4026 | 1.0001 | 0.061 % | pass |
| ellipsoid_cluster | 0.3479 | 0.3502 | 1.0001 | 0.077 % | pass |
| curved_torus | 0.3421 | 0.3439 | 1.0005 | 0.098 % | pass |
| suzane_lvl_1 | 0.3014 | 0.3033 | 1.0002 | 0.125 % | pass |
| bunny | 0.2959 | 0.2978 | 0.9992 | 0.171 % | pass |
| dragon_res4 | 0.3074 | 0.3093 | 0.9992 | 0.119 % | pass |
| dragon_res3 | 0.3158 | 0.3190 | 0.9988 | 0.265 % | pass |
| crytek_sponza | 0.2319 | 0.2336 | 1.0006 | 0.167 % | pass |

## Reported, not gated

Each ratio carries the upper end of its 95 % CI in brackets. `tb_bvh8/tb_bvh` is the layout gain with the code held fixed; `tb_bvh/sah` is how much is code, not layout.

| mesh | tb_bvh8/tb_bvh | tb_bvh/sah | tb_bvh8/plain | plain/sah |
|---|---:|---:|---:|---:|
| high_depth_complexity | 0.6756 (0.6825) | 0.5498 (0.5537) | 0.3672 (0.3685) | 1.0117 (1.0149) |
| elongated_diagonal | 0.7499 (0.7583) | 0.5313 (0.5378) | 0.3928 (0.3963) | 1.0142 (1.0190) |
| ellipsoid_cluster | 0.6312 (0.6377) | 0.5512 (0.5548) | 0.3455 (0.3476) | 1.0071 (1.0081) |
| curved_torus | 0.5545 (0.5599) | 0.6170 (0.6255) | 0.3565 (0.3583) | 0.9596 (0.9612) |
| suzane_lvl_1 | 0.5248 (0.5332) | 0.5744 (0.5837) | 0.3107 (0.3124) | 0.9700 (0.9733) |
| bunny | 0.4709 (0.4746) | 0.6284 (0.6322) | 0.2965 (0.2983) | 0.9979 (1.0025) |
| dragon_res4 | 0.4569 (0.4630) | 0.6728 (0.6791) | 0.3109 (0.3128) | 0.9888 (0.9914) |
| dragon_res3 | 0.4416 (0.4472) | 0.7151 (0.7241) | 0.3209 (0.3238) | 0.9841 (0.9864) |
| crytek_sponza | 0.4026 (0.4066) | 0.5759 (0.5817) | 0.2743 (0.2764) | 0.8453 (0.8491) |

## Trees: bytes and build time (reported, not gated)

Build time is the median of 3 builds, in milliseconds. sah_b is a copy of sah's tree, so it repeats sah's build time rather than timing a build of its own.

| mesh | arm | bytes | build ms |
|---|---|---:|---:|
| high_depth_complexity | sah | 7128 | 0.05 |
| high_depth_complexity | sah_b | 7128 | 0.05 |
| high_depth_complexity | plain | 6888 | 0.10 |
| high_depth_complexity | tb_bvh | 5888 | 0.02 |
| high_depth_complexity | tb_bvh8 | 40384 | 0.06 |
| elongated_diagonal | sah | 8840 | 0.07 |
| elongated_diagonal | sah_b | 8840 | 0.07 |
| elongated_diagonal | plain | 8120 | 0.12 |
| elongated_diagonal | tb_bvh | 11280 | 0.03 |
| elongated_diagonal | tb_bvh8 | 47552 | 0.08 |
| ellipsoid_cluster | sah | 20120 | 0.23 |
| ellipsoid_cluster | sah_b | 20120 | 0.23 |
| ellipsoid_cluster | plain | 19800 | 0.35 |
| ellipsoid_cluster | tb_bvh | 25408 | 0.11 |
| ellipsoid_cluster | tb_bvh8 | 108224 | 0.21 |
| curved_torus | sah | 20632 | 0.25 |
| curved_torus | sah_b | 20632 | 0.25 |
| curved_torus | plain | 20632 | 0.36 |
| curved_torus | tb_bvh | 29696 | 0.12 |
| curved_torus | tb_bvh8 | 118336 | 0.24 |
| suzane_lvl_1 | sah | 117544 | 1.73 |
| suzane_lvl_1 | sah_b | 117544 | 1.73 |
| suzane_lvl_1 | plain | 117464 | 2.32 |
| suzane_lvl_1 | tb_bvh | 152064 | 0.86 |
| suzane_lvl_1 | tb_bvh8 | 627200 | 1.70 |
| bunny | sah | 150472 | 2.12 |
| bunny | sah_b | 150472 | 2.12 |
| bunny | plain | 151272 | 3.03 |
| bunny | tb_bvh | 198432 | 1.20 |
| bunny | tb_bvh8 | 817472 | 2.41 |
| dragon_res4 | sah | 339888 | 5.90 |
| dragon_res4 | sah_b | 339888 | 5.90 |
| dragon_res4 | plain | 337328 | 8.11 |
| dragon_res4 | tb_bvh | 406136 | 2.92 |
| dragon_res4 | tb_bvh8 | 1844288 | 5.27 |
| dragon_res3 | sah | 1453616 | 25.54 |
| dragon_res3 | sah_b | 1453616 | 25.54 |
| dragon_res3 | plain | 1446896 | 33.70 |
| dragon_res3 | tb_bvh | 1779656 | 13.67 |
| dragon_res3 | tb_bvh8 | 7875520 | 24.32 |
| crytek_sponza | sah | 7579988 | 128.36 |
| crytek_sponza | sah_b | 7579988 | 128.36 |
| crytek_sponza | plain | 7396788 | 196.65 |
| crytek_sponza | tb_bvh | 9480876 | 77.78 |
| crytek_sponza | tb_bvh8 | 39794304 | 124.34 |

## Rays whose closest hit differs from the default SAH tree (reported; owner round 33)

At most 1 ray in 10,000 per arm and mesh, and 1 per view, is allowed: BVH8_CPU's triangle test is not watertight on shared edges.

| mesh | rays traced per arm | sah_b | plain | tb_bvh | tb_bvh8 |
|---|---:|---:|---:|---:|---:|
| high_depth_complexity | 884736 | 0 | 0 | 0 | 0 |
| elongated_diagonal | 884736 | 0 | 0 | 0 | 0 |
| ellipsoid_cluster | 884736 | 0 | 0 | 0 | 0 |
| curved_torus | 884736 | 0 | 0 | 0 | 0 |
| suzane_lvl_1 | 884736 | 0 | 0 | 0 | 1 |
| bunny | 884736 | 0 | 0 | 0 | 0 |
| dragon_res4 | 884736 | 0 | 0 | 0 | 0 |
| dragon_res3 | 884736 | 0 | 0 | 0 | 0 |
| crytek_sponza | 884736 | 0 | 0 | 0 | 2 |

## What this does not say

- A PASS shows the wide tree is faster in these rounds, on these views, on this laptop. It does not show how much of the gap is layout and how much is code, beyond the reported pairs.
- A renderer traces a tree once per frame. This flow times shuffled rounds after a warm-up, not that case.
- Traversal only, one thread, one laptop (Ryzen 9 5900HS, AVX2), CPU only. The reported GPU gains of compressed wide BVHs are not tested here.
- Plain bvh-index is timed in the same rounds. Idea 83's recorded 8-tree pick is not compared in this flow.
- Quick runs time the bunny with 5 rounds and are never a verdict.
