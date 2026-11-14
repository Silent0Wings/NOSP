# 104_occlusion_draw_order - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time (N = 512 draws per timer query, the depth buffer cleared before each draw in every arm) of drawing all of the mesh's groups in the network's node order / in front-to-back order of the node boxes' nearest points, with a fragment shader of fixed cost (64 dependent arithmetic steps per pixel, so rejected pixels matter), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (front-to-back drawn from two uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Overdraw is reported.

Gate redesigned 2026-11-13 by the owner (round 51, item 5: the depth buffer cleared before each draw) [ambigious] [need revision] (plan_occlusion_draw_order.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_front_to_back < 1 and ci_upper_vs_front_to_back < 1: 0/3 pass).

| tier | meshes | learned / front-to-back (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | constant / front-to-back (reported) | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.0002 | 0.9999 | 1.0006 | 1.0001 | 0.038 % | 0.9996 | fail |
| T250k | 3 | 1.0002 | 0.9999 | 1.0007 | 1.0003 | 0.048 % | 0.9997 | fail |
| T500k | 3 | 0.9999 | 0.9996 | 1.0006 | 1.0001 | 0.054 % | 0.9997 | fail |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 512 draws per timer query, order seed 20261104.

## Per mesh (reported, never gated)

| mesh | tier | triangles | overdraw (front_to_back / learned, per seed) | ns per draw, front_to_back | ns per clear (clear-only query) | clears' share of a front-to-back draw set | mean rank distance, learned (per seed) | idea 89's worst hole share |
|---|---|---:|---|---:|---:|---:|---|---:|
| T100k_3 | T100k | 86431 | 1.4773 / 1.5282, 1.5548, 1.5293 | 16753.7 | 450.00 | 1375.2 % | 390.89, 270.74, 368.10 | 0.0156 |
| T100k_1 | T100k | 92507 | 1.3971 / 1.4415, 1.4436, 1.4458 | 18219.2 | 458.00 | 1287.1 % | 178.07, 198.45, 161.73 | 0.0102 |
| T100k_2 | T100k | 120414 | 1.2884 / 1.3460, 1.3338, 1.3506 | 25908.9 | 512.00 | 1011.8 % | 520.33, 509.52, 499.32 | 0.0314 |
| T250k_3 | T250k | 202027 | 1.2999 / 1.3410, 1.3428, 1.3425 | 41544.8 | 492.00 | 606.3 % | 1060.43, 1070.25, 1040.24 | 0.0205 |
| T250k_2 | T250k | 208739 | 1.3386 / 1.3871, 1.3873, 1.4094 | 42605.9 | 482.50 | 579.8 % | 1100.18, 1022.86, 1018.18 | 0.0191 |
| T250k_1 | T250k | 210815 | 1.3207 / 1.4017, 1.4095, 1.3979 | 43752.3 | 494.00 | 578.1 % | 1214.61, 1226.93, 1209.41 | 0.0151 |
| T500k_3 | T500k | 402375 | 1.3311 / 1.3754, 1.3706, 1.3681 | 80309.6 | 478.00 | 304.7 % | 1810.31, 1805.13, 1729.39 | 0.0148 |
| T500k_1 | T500k | 403068 | 1.2697 / 1.3220, 1.3190, 1.3228 | 80985.8 | 480.00 | 303.5 % | 1025.98, 1429.95, 1275.64 | 0.0124 |
| T500k_2 | T500k | 439678 | 1.2463 / 1.3260, 1.3316, 1.3256 | 88324.3 | 478.00 | 277.1 % | 1861.35, 1770.13, 1721.69 | 0.0104 |

## What this does not say

- Front-to-back is a heuristic order, not the best order; the gate compares the learned order with it.
- The labels are the pixels of the full mesh; a learned order that never sees the pixels of its own view is tested only on held-out far cap views.
- 512 draws per timer query, the depth buffer cleared before each draw (in every arm); the shader is a fixed-cost loop, and a real frame's fragment cost differs.
- The constant arm (one order for every view, the network's output replaced by a constant) and the clear-only query are reported, never gated.
- Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs use idea 96's quick pair, 1 seed and 3 timed rounds, and are never a verdict.
