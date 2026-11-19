# 80_root_bvh_retime - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index, with every arm traced from its own copy of its tree and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_retime.md section 2).

Pooled median traversal time (ns) of the pick over the baseline, on the cap_holdout views; the CI resamples whole directions (idea 56's split_bootstrap_draws and ratio_ci, 10000 resamples, seed 20261109). The A/A control was checked first and passed.

| mesh | pick/SAH | CI upper | pick/plain | CI upper | A/A ratio | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| bunny | 0.981994 | 0.984107 | 0.983287 | 0.986897 | 1.000234 | 0.124 % | pass |
| dragon_res4 | 0.978172 | 0.981097 | 0.987296 | 0.989191 | 1.000031 | 0.067 % | pass |
| dragon_res3 | 0.982578 | 0.984813 | 0.994949 | 0.996840 | 0.999192 | 0.108 % | pass |
| crytek_sponza | 0.816044 | 0.819766 | 0.966264 | 0.970090 | 1.000051 | 0.118 % | pass |

## Counted cost against time (reported, not gated)

Paired per-view delta (pick minus SAH) of the counted composite against the delta of time. Slope is ns of traversal time per unit of counted cost.

| mesh | counted pick/SAH | time pick/SAH | counted pick/plain | time pick/plain | Pearson r | slope (ns per cost) |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 0.974318 | 0.981994 | 0.980607 | 0.983287 | 0.9044 | 9.316322 |
| dragon_res4 | 0.967223 | 0.978172 | 0.979781 | 0.987296 | 0.9672 | 9.023122 |
| dragon_res3 | 0.976058 | 0.982578 | 0.988070 | 0.994949 | 0.9028 | 9.757279 |
| crytek_sponza | 0.845223 | 0.816044 | 0.956940 | 0.966264 | 0.9940 | 12.378887 |

## Cost of the pick (reported, not gated)

| mesh | fit_predict ms/view | usable trees MB | distinct picked trees | picked MB | SAH tree MB | plain tree MB | median joined build ms | break-even rays vs SAH | break-even rays vs plain |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 0.0913 | 17.45 | 25 | 3.60 | 0.14 | 0.14 | 3.03 | 1126018 | 1214741 |
| dragon_res4 | 0.0929 | 36.11 | 12 | 3.87 | 0.32 | 0.32 | 7.13 | 2386158 | 4137996 |
| dragon_res3 | 0.0884 | 153.04 | 33 | 45.48 | 1.39 | 1.38 | 33.83 | 12075382 | 42170255 |
| crytek_sponza | 0.0988 | 564.37 | 2 | 14.09 | 7.23 | 7.05 | 199.12 | 3844803 | 24824020 |

## Time per ray (reported)

| mesh | SAH ns/ray | plain ns/ray | pick ns/ray | rejected picks | views | repeats |
|---|---:|---:|---:|---:|---:|---:|
| bunny | 149.67 | 149.47 | 146.98 | 12 | 216 | 50 |
| dragon_res4 | 136.89 | 135.63 | 133.91 | 0 | 216 | 50 |
| dragon_res3 | 160.80 | 158.80 | 158.00 | 12 | 216 | 50 |
| crytek_sponza | 281.54 | 237.77 | 229.75 | 81 | 216 | 50 |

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
