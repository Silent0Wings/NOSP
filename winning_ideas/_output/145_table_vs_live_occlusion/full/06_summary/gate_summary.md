# 145_table_vs_live_occlusion - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and its held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the frame cost of idea 132's bucket table (its any-view-keeps group mask for the view, drawn as merged ranges of one resident buffer with one multi-draw, plus idea 132's recorded lookup time) / the same sum for live GPU occlusion culling (a depth pre-pass of the previous view's visible groups, one GL_ANY_SAMPLES_PASSED box query per group, or per cluster of 16 consecutive groups, front to back, each drawn under conditional rendering, no CPU read-back; per mesh the faster of the two by pooled sum) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Both arms use the GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time) per draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible groups the table removes), the share of groups drawn, the whole mesh with back-face culling only and idea 100's every-frame network are reported only.

Gate declared 2026-11-17 by the main session from the owner's goal ("network optimised strip of back faces and occluded parts vs on-the-fly occlusion culling and back-face culling = win") and the owner's two multiple-choice answers (live baseline: GPU occlusion queries as idea 101; back faces: hardware culling on both sides), before any run (plan_table_vs_live_occlusion.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1: 3/3 pass).

| tier | meshes | table / faster live (pooled, worst seed) | in plain words | CI upper | live baseline per mesh | A/A | A/A half-width | gate |
|---|---:|---:|---|---:|---|---:|---:|---|
| T100k | 3 | 0.0105 | table 98.9 % faster | 0.0111 | T100k_1: live16, T100k_2: live16, T100k_3: live16 | 0.9999 | 0.007 % | pass |
| T250k | 3 | 0.0102 | table 99.0 % faster | 0.0107 | T250k_1: live16, T250k_2: live16, T250k_3: live16 | 1.0001 | 0.012 % | pass |
| T500k | 3 | 0.0097 | table 99.0 % faster | 0.0103 | T500k_1: live16, T500k_2: live16, T500k_3: live16 | 0.9998 | 0.066 % | pass |

## Reported (never gated), pooled per tier

| tier | network (with inference) vs live | whole mesh, back-face only, vs live | table vs whole mesh | live per 16 groups vs per group |
|---|---|---|---|---|
| T100k | 91.5 % faster | 98.7 % faster | 17.9 % faster | 75.1 % faster |
| T250k | 92.7 % faster | 98.8 % faster | 15.5 % faster | 65.8 % faster |
| T500k | 92.1 % faster | 98.7 % faster | 28.6 % faster | 63.6 % faster |

Earned or not (declared before the run, reported, never gated): a tier's pass is a win only when the table also beats the whole mesh drawn with back-face culling only (table / whole mesh CI upper < 1); where the whole mesh beats the live culler as well, a pass is "PASS by the rule, not a win". T100k: earned (table vs whole mesh 17.9 % faster, CI upper 0.8259), T250k: earned (table vs whole mesh 15.5 % faster, CI upper 0.8521), T500k: earned (table vs whole mesh 28.6 % faster, CI upper 0.7207).

## Per mesh: mean frame cost per view in microseconds (max(GPU, CPU) + decision)

| mesh | groups | full | live | live16 | table (seeds) | network (seeds) | groups drawn: live, table | table holes per view (seeds) |
|---|---:|---:|---:|---:|---|---|---|---|
| T100k_1 | 1464 | 12.4 | 3929.2 | 980.1 | 12.4, 12.4, 12.0 | 83.1, 81.6, 81.4 | 65 %, 99 % | 0.000, 0.000, 0.028 |
| T100k_2 | 1902 | 16.0 | 4522.2 | 1248.6 | 12.9, 12.8, 13.2 | 96.8, 95.6, 93.8 | 82 %, 73 % | 1.009, 1.343, 0.657 |
| T100k_3 | 1372 | 10.6 | 3238.2 | 561.0 | 5.1, 5.1, 5.5 | 137.7, 80.3, 75.8 | 40 %, 45 % | 0.102, 0.111, 0.056 |
| T250k_1 | 3315 | 29.6 | 7020.6 | 2421.3 | 25.0, 24.8, 24.5 | 159.2, 162.6, 154.5 | 73 %, 80 % | 0.537, 0.556, 0.639 |
| T250k_2 | 3284 | 27.9 | 6859.0 | 2343.9 | 23.0, 23.5, 23.1 | 147.1, 209.4, 165.1 | 70 %, 82 % | 0.315, 0.278, 0.324 |
| T250k_3 | 3177 | 27.4 | 6877.9 | 2294.5 | 23.0, 23.0, 23.3 | 143.3, 137.8, 167.5 | 70 %, 82 % | 0.204, 0.204, 0.176 |
| T500k_1 | 6318 | 63.7 | 12860.3 | 4679.2 | 45.5, 45.4, 42.2 | 302.6, 306.8, 312.4 | 64 %, 71 % | 0.583, 0.648, 0.944 |
| T500k_2 | 6889 | 64.8 | 14023.5 | 5297.3 | 53.8, 52.3, 52.0 | 364.7, 354.2, 417.6 | 75 %, 80 % | 0.472, 0.741, 0.667 |
| T500k_3 | 6308 | 52.7 | 12223.7 | 4158.3 | 36.3, 36.8, 36.1 | 276.3, 299.0, 326.7 | 61 %, 63 % | 0.602, 0.370, 0.676 |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view, hot caches, one mesh resident; not a game frame.
- The live cullers query idea 79's groups (or 16 consecutive ones) with box queries; an engine with Hi-Z or a GPU-driven culling pass may be faster than both. Idea 101's level-by-level query pass (far slower) is not the baseline.
- The table's answers come from idea 132's training views; the held-out views are unseen directions served by the nearest bucket. Holes are reported from idea 132's records, raw.
- The decision times are recorded ones (idea 132's lookup, idea 100's ONNX inference), added per frame.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views; never a verdict.
