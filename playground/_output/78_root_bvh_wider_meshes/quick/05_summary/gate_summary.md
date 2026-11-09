# 78_root_bvh_wider_meshes - gate summary (quick run)

gate: for every mesh measured, at least 20 meshes, on the held-out unseen directions (cap_holdout): pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below more than half of the measured panel members, and pooled cost below both bvh-index and the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only), on the same views and rays.

Gate declared before any code or run (plan_root_bvh_wider_meshes.md section 2).

Decision: FAIL, 1/3 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1: 1/3 pass).

## Gate criteria per mesh

| mesh | category | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | gate |
|---|---|---:|---:|---:|---:|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | lowpoly | 0.937248 | 0.946282 | 1.000000 | 0.962078 | 0.960826 | pass |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | lowpoly | 1.002303 | 1.010737 | 0.625000 | 0.813434 | 1.002398 | fail |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | lowpoly | 0.973102 | 0.979504 | 1.000000 | 0.997633 | 1.001073 | fail |

## Reported arms per mesh (not gated; cap_holdout)

| mesh | constant vs SAH | oracle over SAH trees vs SAH | oracle over joined trees vs plain | rank among panel | gated vs best member | ratio vs bvh-index | kNN (k, beta, lam) | rejected picks | not charged |
|---|---:|---:|---:|---|---:|---:|---|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.975461 | 0.925996 | 0.959495 | 1 | 0.962078 | 0.962078 | (3, 1.0, 0.5) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1.000000 | 0.980407 | 0.805247 | 4 | 1.317246 | 0.813434 | (3, 1.0, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.984858 | 0.979235 | 0.992692 | 1 | 0.997633 | 0.997633 | (3, 0.5, 0.5) | 0.032407 | inference of the kNN lookup, rebuild of 153 joined trees, memory |

## Per-shell ratio to the default SAH, gated arm (reported)

| mesh | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.915721 | 0.940917 | 0.952923 | 0.976237 | 0.995090 | 0.998013 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1.002388 | 1.004291 | 0.999111 | 1.000061 | 0.999551 | 1.000230 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.965626 | 0.973599 | 0.978924 | 0.989455 | 0.997061 | 0.998364 |

## Interleaved split (reported, not gated)

| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |
|---|---:|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.962915 | 0.972454 | (5, 1.0, 0.5) |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.974089 | 0.859806 | (1, 0.5, 8.0) |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.972150 | 0.991120 | (9, 2.0, 8.0) |

## Fixed-plane arms (chosen on training views only)

| mesh | constant plane | static root plane | constant vs SAH | static root vs bvh-index |
|---|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 136 | 134 | 0.975461 | 1.017438 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0 | 38 | 1.000000 | 0.811488 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 74 | 74 | 0.984858 | 0.996563 |

## Parity and rejected planes

| mesh | plain vs panel bvh-index (|ratio-1|) | default SAH vs sahCost (|ratio-1|) | rejected cells | rejected cells differing from the dataset |
|---|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.000e+00 | 1.938e-09 | 48960 | 0 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.000e+00 | 5.102e-10 | 66240 | 0 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.000e+00 | 5.049e-09 | 69120 | 0 |

## Category roll-up (approximate labels; means over the category's meshes)

| category | meshes | passed | ratio_vs_sah | ci_upper | panel_beaten_fraction | ratio_vs_bvh_index | ratio_vs_best_fixed | constant_vs_sah | oracle_sah_vs_sah | oracle_joined_vs_plain | rank_among_panel | ratio_vs_best_member | interleaved_ratio_vs_sah | interleaved_ratio_vs_plain | shell_0 | shell_1 | shell_2 | shell_3 | shell_4 | shell_5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| lowpoly | 3 | 1 | 0.970884 | 0.978841 | 0.875000 | 0.924381 | 0.988099 | 0.986773 | 0.961880 | 0.919145 | 2.000000 | 1.092319 | 0.969718 | 0.941126 | 0.961245 | 0.972936 | 0.976986 | 0.988584 | 0.997234 | 0.998869 |

## Skipped meshes

- none

## What this does not say

- Counted cost only. Nothing is timed; the seconds in the measure stage feed the skip rule alone.
- Category labels are approximate: the tags select the categories roughly.
- All views are exterior.
- Panel ratios are counted cost against the default SAH. They are not speed.
- Quick runs measure the three cheapest meshes and are never a verdict.
