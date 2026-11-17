# 136_occlusion_node_pruning_cap_usable - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 50), before any run (idea 100's plan section 2); idea 136 keeps the gate unchanged and adds the held-out far cap view test to idea 135's usable-network rule (owner decision 56, 2026-11-16). Usable-network retries: T100k_1 seed 1337: 3 retries, kept train seed 1340.

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 3/3 pass).

| tier | net / back-face (pooled, worst seed) | CI lower | CI upper | gate |
|---|---:|---:|---:|---|
| T100k | 0.9691 | 0.9657 | 0.9725 | pass |
| T250k | 0.9009 | 0.8960 | 0.9037 | pass |
| T500k | 0.8193 | 0.8082 | 0.8302 | pass |

## Usable-network retries (the rules of this idea, reported)

| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |
|---|---:|---:|---:|---:|---|---|
| T100k_3 | 1337 | 1337 | 0 | 0.0022662 | 1337 | usable |
| T100k_3 | 2024 | 2024 | 0 | 0.00299433 | 2024 | usable |
| T100k_3 | 7 | 7 | 0 | 0.000197768 | 7 | usable |
| T100k_1 | 1337 | 1340 | 3 | 1.56462e-05 | 1337, 1338, 1339, 1340 | held-out far cap views: the mask keeps or drops everything (share drawn 1); held-out far cap views: the mask keeps or drops everything (share drawn 1); held-out far cap views: the mask keeps or drops everything (share drawn 1); usable |
| T100k_1 | 2024 | 2024 | 0 | 2.10404e-05 | 2024 | usable |
| T100k_1 | 7 | 7 | 0 | 9.80496e-05 | 7 | usable |
| T100k_2 | 1337 | 1337 | 0 | 0.00855428 | 1337 | usable |
| T100k_2 | 2024 | 2024 | 0 | 0.00642663 | 2024 | usable |
| T100k_2 | 7 | 7 | 0 | 0.00393224 | 7 | usable |
| T250k_3 | 1337 | 1337 | 0 | 0.00303537 | 1337 | usable |
| T250k_3 | 2024 | 2024 | 0 | 0.00408864 | 2024 | usable |
| T250k_3 | 7 | 7 | 0 | 0.00237399 | 7 | usable |
| T250k_2 | 1337 | 1337 | 0 | 0.00528547 | 1337 | usable |
| T250k_2 | 2024 | 2024 | 0 | 0.00239724 | 2024 | usable |
| T250k_2 | 7 | 7 | 0 | 0.00735888 | 7 | usable |
| T250k_1 | 1337 | 1337 | 0 | 0.00793907 | 1337 | usable |
| T250k_1 | 2024 | 2024 | 0 | 0.00850183 | 2024 | usable |
| T250k_1 | 7 | 7 | 0 | 0.00579199 | 7 | usable |
| T500k_3 | 1337 | 1337 | 0 | 0.00751048 | 1337 | usable |
| T500k_3 | 2024 | 2024 | 0 | 0.00454727 | 2024 | usable |
| T500k_3 | 7 | 7 | 0 | 0.00712761 | 7 | usable |
| T500k_1 | 1337 | 1337 | 0 | 0.00202507 | 1337 | usable |
| T500k_1 | 2024 | 2024 | 0 | 0.00218609 | 2024 | usable |
| T500k_1 | 7 | 7 | 0 | 0.00268748 | 7 | usable |
| T500k_2 | 1337 | 1337 | 0 | 0.00252581 | 1337 | usable |
| T500k_2 | 2024 | 2024 | 0 | 0.00417972 | 2024 | usable |
| T500k_2 | 7 | 7 | 0 | 0.0033232 | 7 | usable |

## What this does not say

- Only the three-view usable-network rule is new; the gate, the tool, the training settings and the seeds are idea 100's.
- The held-out far cap views now help choose a network: a seed is retrained when it keeps or drops everything on them. This is the owner's decision 56 (2026-11-16), logged here, not a property of the gate. The gate's measurement still reads the same cap views.
- The far-training-view test reads the training split's far poses, which the network was fit on. It is not a held-out test on its own.
- A retrained seed is a different network from idea 100's for that seed; idea 100's record is not changed.
- The denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
