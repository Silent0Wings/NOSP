# 112_state_sort_order - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes (3 per tier), on the synthetic material and texture ids of section 3.2 and on 12 of idea 89's held-out far cap directions (their cap_holdout views at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 64 repeated passes per timer query over the mesh's draw set in the learned order (the network's sort key per view, cut into 3 depth buckets and state-sorted inside each; state switches counted, not timed separately) / that of the state sort (the same draw set sorted by shader, then texture, front to back within each state) < 1, the median over the tier's meshes, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two arms of one view never timed back to back; the network-must-decide guard (plan section 3.6) must pass on every mesh and seed, else the verdict is BLOCKED (degenerate). Per tier, a pooled A/A control (the state sort timed twice, on two separate uploads of the mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant-key and distance-order ablations, the state switches, the ONNX inference time per view, the kept triangles and the pixel differences against the state sort are reported only; holes are reported only, never a demotion or a gate criterion. A PASS is recorded as UNEARNED (verdict kept, the note says so) when the constant-key or the distance-order ablation is at least as fast as the learned order on some tier.

REDESIGNED 2026-11-13 (owner round 51, items 5 and 6; [ambigious] [need revision], for the owner to read before any run; plan_state_sort_order.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_statesort < 1 and ci_upper_vs_statesort < 1: 0/3 pass).

| tier | meshes | learned / state sort (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.3302 | 1.2902 | 1.3663 | 1.0003 | 0.457 % | fail |
| T250k | 3 | 1.3647 | 1.3401 | 1.3929 | 1.0014 | 0.415 % | fail |
| T500k | 3 | 1.1309 | 1.1233 | 1.1424 | 1.0004 | 0.084 % | fail |

Reported, never gated (pooled ratio against the state sort, per tier):

- T100k: constant key 1.2586, distance order 1.2684, learned per seed learned_seed1337 1.3073, learned_seed2024 1.3088, learned_seed7 1.3302
- T250k: constant key 1.3439, distance order 1.3215, learned per seed learned_seed1337 1.3596, learned_seed2024 1.3647, learned_seed7 1.3574
- T500k: constant key 1.1119, distance order 1.0776, learned per seed learned_seed1337 1.1285, learned_seed2024 1.1309, learned_seed7 1.1246

CI: 95 % percentile bootstrap, the shared held-out direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 64 passes per timer query, 2 warm-up and 25 timed rounds, order seed 20261112; the state ids are synthetic (plan section 3.2).

## Per shell and CPU (reported, never gated)

| mesh | learned / state sort GPU per distance shell (seed 1337) | CPU submission ns per draw, mean (state sort / learned seed 1337 / distance) |
|---|---|---|
| T100k_3 | shell 3: 1.0665, shell 4: 1.4355, shell 5: 2.3778 | 440 / 1186 / 1201 |
| T100k_1 | shell 3: 1.0236, shell 4: 1.3188, shell 5: 2.2534 | 444 / 1225 / 1220 |
| T100k_2 | shell 3: 1.0868, shell 4: 1.5538, shell 5: 2.3748 | 431 / 1194 / 1190 |
| T250k_3 | shell 3: 1.2342, shell 4: 1.4702, shell 5: 2.0907 | 476 / 1319 / 1317 |
| T250k_2 | shell 3: 1.1823, shell 4: 1.4125, shell 5: 1.9480 | 449 / 1236 / 1239 |
| T250k_1 | shell 3: 1.1308, shell 4: 1.3390, shell 5: 2.0258 | 456 / 1254 / 1263 |
| T500k_3 | shell 3: 1.1402, shell 4: 1.1152, shell 5: 1.0437 | 464 / 1278 / 1279 |
| T500k_1 | shell 3: 1.1112, shell 4: 1.3052, shell 5: 1.0907 | 463 / 1281 / 1281 |
| T500k_2 | shell 3: 1.1032, shell 4: 1.2559, shell 5: 1.0495 | 450 / 1233 / 1233 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | state switches (state sort) | state switches (learned, seed 1337) | state sort GPU ns per draw (mean) | learned GPU ns per draw (seed 1337, mean) | pixels differing (learned, seed 1337, mean) | ONNX ms per view (seed 1337) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | 23.0 | 70.3 | 52686.2 | 68878.7 | 0.9722 | 0.6510 |
| T100k_1 | T100k | 92507 | 23.0 | 70.8 | 54186.2 | 67860.0 | 3.7222 | 0.7055 |
| T100k_2 | T100k | 120414 | 23.0 | 71.0 | 48568.0 | 66437.3 | 0.0278 | 0.9267 |
| T250k_3 | T250k | 202027 | 23.0 | 71.0 | 47926.7 | 68608.9 | 3.2500 | 1.4442 |
| T250k_2 | T250k | 208739 | 23.0 | 71.0 | 51991.6 | 70688.9 | 0.9722 | 1.4985 |
| T250k_1 | T250k | 210815 | 23.0 | 70.6 | 54506.2 | 71462.7 | 1.8611 | 1.0436 |
| T500k_3 | T500k | 402375 | 23.0 | 70.9 | 69360.4 | 76901.8 | 7.6944 | 2.5900 |
| T500k_1 | T500k | 403068 | 23.0 | 71.0 | 75780.9 | 87353.3 | 2.8333 | 2.8627 |
| T500k_2 | T500k | 439678 | 23.0 | 71.0 | 83119.6 | 93796.4 | 7.6944 | 3.2593 |

## What this does not say

- The state ids are synthetic (section 3.2); a real scene's material count and bind cost are not measured.
- The state sort is the usual engine key, not the best one; the learned order must beat it, not an oracle.
- Overdraw is not counted; the GPU time includes it implicitly, no per-pixel counter is read.
- Image quality (pixel differences against the state sort) is reported by the tool, never gated.
- The timing is hot, as in ideas 92 and 97; one RTX 3080 Laptop.
- The reduced design (plan section 3) uses 12 held-out directions, 3 meshes per tier and 3 seeds.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
