# 77_root_bvh_timing - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An A/A control of the same tree against itself must have a CI half-width of at most 0.5 %; if it does not, the machine was too noisy and the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_timing.md section 2).

Pooled median traversal time (ns) of the pick over the baseline, on the cap_holdout views; the CI resamples whole directions (idea 56's split_bootstrap_draws and ratio_ci, 10000 resamples, seed 20261109). The A/A control was checked first and passed.

| mesh | pick/SAH | CI upper | pick/plain | CI upper | A/A ratio | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| bunny | 0.984152 | 0.986574 | 0.983243 | 0.986870 | 0.990425 | 0.050 % | pass |
| dragon_res4 | 0.979081 | 0.981974 | 0.988672 | 0.990414 | 0.989457 | 0.077 % | pass |
| dragon_res3 | 0.994206 | 0.997325 | 0.995966 | 0.998311 | 0.990773 | 0.111 % | pass |
| crytek_sponza | 0.811425 | 0.814861 | 0.961393 | 0.964642 | 0.993996 | 0.070 % | pass |

## Counted cost against time (reported, not gated)

Paired per-view delta (pick minus SAH) of the counted composite against the delta of time. Slope is ns of traversal time per unit of counted cost.

| mesh | counted pick/SAH | time pick/SAH | counted pick/plain | time pick/plain | Pearson r | slope (ns per cost) |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 0.974318 | 0.984152 | 0.980607 | 0.983243 | 0.9409 | 8.467212 |
| dragon_res4 | 0.967223 | 0.979081 | 0.979781 | 0.988672 | 0.9584 | 8.650863 |
| dragon_res3 | 0.976058 | 0.994206 | 0.988070 | 0.995966 | 0.5846 | 5.312078 |
| crytek_sponza | 0.845223 | 0.811425 | 0.956940 | 0.961393 | 0.9944 | 12.058814 |

## Cost of the pick (reported, not gated)

| mesh | fit_predict ms/view | usable trees MB | distinct picked trees | picked MB | SAH tree MB | plain tree MB | median joined build ms | break-even rays vs SAH | break-even rays vs plain |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 0.0898 | 17.45 | 25 | 3.60 | 0.14 | 0.14 | 3.32 | 1437061 | 1357851 |
| dragon_res4 | 0.0869 | 36.11 | 12 | 3.87 | 0.32 | 0.32 | 7.42 | 2582992 | 4816557 |
| dragon_res3 | 0.0882 | 153.04 | 33 | 45.48 | 1.39 | 1.38 | 33.40 | 36571314 | 52618675 |
| crytek_sponza | 0.0911 | 564.37 | 2 | 14.09 | 7.23 | 7.05 | 193.49 | 3778646 | 21867798 |

## Time per ray (reported)

| mesh | SAH ns/ray | plain ns/ray | pick ns/ray | rejected picks | views | repeats |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 145.92 | 146.05 | 143.61 | 12 | 216 | 50 |
| dragon_res4 | 137.33 | 136.00 | 134.46 | 0 | 216 | 50 |
| dragon_res3 | 157.66 | 157.38 | 156.74 | 12 | 216 | 50 |
| crytek_sponza | 271.55 | 229.19 | 220.34 | 81 | 216 | 50 |

## Counted parity (worst view, |counted / recorded - 1|)

| mesh | sah | sah_b | plain | pick |
|---|---:|---:|---:|---:|
| bunny | 5.18e-08 | 5.18e-08 | 0.00e+00 | 0.00e+00 |
| dragon_res4 | 5.20e-08 | 5.20e-08 | 0.00e+00 | 0.00e+00 |
| dragon_res3 | 5.09e-08 | 5.09e-08 | 0.00e+00 | 0.00e+00 |
| crytek_sponza | 5.21e-08 | 5.21e-08 | 0.00e+00 | 0.00e+00 |

## Not timed, not charged

- Shading, the GPU and any frame work: the kernel is `TraverseCountedTree<false>` on the CPU only.
- Tree builds are outside every timed loop; a per-view pick assumes the trees are prebuilt. Build time is reported from a sample of 5 planes, three builds each.
- The kNN lookup is timed apart, in Python, and never added to a traversal time.
- Memory traffic of 153 resident trees: only the trees of the views in flight are resident.

## What this does not say

- Single thread, one laptop, editor processes may be running; it is not a claim about other hardware.
- Sponza views are exterior only.
- Quick runs time the bunny only, with 5 rounds, and are never a verdict.
