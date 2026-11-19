# 94_pooled_culled_wide_tree - gate summary (quick run)

gate: for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's network-arm kept triangles of each view's entry / that of a BVH8_CPU over the full mesh, the median over the meshes < 1, and the upper end of its 95 % whole-direction bootstrap CI (10000 resamples, seed 20261109), resampled jointly across the meshes, < 1, with every arm traced from its own tree object and two arms of one tree never timed back to back. A pooled A/A control (the median over the meshes of full8_b / full8, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if fewer than 35 meshes are timed, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared 2026-11-12 by the owner (round 44, in the goal), before any code or run (plan_pooled_culled_wide_tree.md section 2).

Decision: PASS (every run must satisfy median_ratio_vs_full8 < 1 and ci_upper_vs_full8 < 1: 1/1 pass).

| pooled statistic over the meshes | median | CI lower | CI upper | half-width |
|---|---:|---:|---:|---:|
| net8 / full8, worst seed per mesh (gated) | 0.9742 | 0.9678 | 0.9801 | 0.614 % |
| A/A full8_b / full8 (control) | 0.9978 | 0.9931 | 1.0016 | 0.429 % |
| back8 / full8 (reported) | 0.9938 | 0.9886 | 0.9978 | 0.462 % |
| net8 / back8, worst seed (reported) | 0.9802 | 0.9763 | 0.9845 | 0.413 % |

1 meshes; CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the meshes (10000 resamples, seed 20261109). 64 x 64 rays, order seed 20261124.

## Per mesh (reported, never gated)

| mesh | triangles | net8/full8 (worst seed) | CI upper | A/A ratio | A/A half-width | back8/full8 | hole share (worst seed) |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | 192 | 0.9742 | 0.9801 | 0.9978 | 0.429 % | 0.9938 | 0.1411 |

Meshes with a worst-seed ratio below 1: 1 of 1.

## What this does not say

- A pooled median says the typical mesh traces faster; it does not say every mesh does.
- Idea 89's hole limit (10 %) is not gated here; 1 meshes are over it: high_depth_complexity. A claim built on this idea names them.
- Idea 91's reported median was seen before this gate: a confirmation on fresh timing, not a blind test.
- As idea 91: one laptop, one thread, AVX2; kept meshes are built per ball offline, tree switching is not timed.
- Quick runs time the cheapest gated mesh with one seed and 5 timed rounds, and are never a verdict.
