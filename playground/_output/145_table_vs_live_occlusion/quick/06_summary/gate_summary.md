# 145_table_vs_live_occlusion - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and its held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the frame cost of idea 132's bucket table (its any-view-keeps group mask for the view, drawn as merged ranges of one resident buffer with one multi-draw, plus idea 132's recorded lookup time) / the same sum for live GPU occlusion culling (a depth pre-pass of the previous view's visible groups, one GL_ANY_SAMPLES_PASSED box query per group, or per cluster of 16 consecutive groups, front to back, each drawn under conditional rendering, no CPU read-back; per mesh the faster of the two by pooled sum) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Both arms use the GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time) per draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible groups the table removes), the share of groups drawn, the whole mesh with back-face culling only and idea 100's every-frame network are reported only.

Gate declared 2026-11-17 by the main session from the owner's goal ("network optimised strip of back faces and occluded parts vs on-the-fly occlusion culling and back-face culling = win") and the owner's two multiple-choice answers (live baseline: GPU occlusion queries as idea 101; back faces: hardware culling on both sides), before any run (plan_table_vs_live_occlusion.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1: 1/1 pass).

| tier | meshes | table / faster live (pooled, worst seed) | in plain words | CI upper | live baseline per mesh | A/A | A/A half-width | gate |
|---|---:|---:|---|---:|---|---:|---:|---|
| T100k | 1 | 0.0172 | table 98.3 % faster | 0.0206 | T100k_1: live16 | 1.0003 | 0.054 % | pass |

## Reported (never gated), pooled per tier

| tier | network (with inference) vs live | whole mesh, back-face only, vs live | table vs whole mesh | live per 16 groups vs per group |
|---|---|---|---|---|
| T100k | 89.2 % faster | 98.3 % faster | 0.3 % slower | 77.8 % faster |

Earned or not (declared before the run, reported, never gated): a tier's pass is a win only when the table also beats the whole mesh drawn with back-face culling only (table / whole mesh CI upper < 1); where the whole mesh beats the live culler as well, a pass is "PASS by the rule, not a win". T100k: not earned (table vs whole mesh 0.3 % slower, CI upper 1.0038).

## Per mesh: mean frame cost per view in microseconds (max(GPU, CPU) + decision)

| mesh | groups | full | live | live16 | table (seeds) | network (seeds) | groups drawn: live, table | table holes per view (seeds) |
|---|---:|---:|---:|---:|---|---|---|---|
| T100k_1 | 1464 | 13.2 | 3483.8 | 773.9 | 13.3 | 83.9 | 77 %, 100 % | 0.000 |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view, hot caches, one mesh resident; not a game frame.
- The live cullers query idea 79's groups (or 16 consecutive ones) with box queries; an engine with Hi-Z or a GPU-driven culling pass may be faster than both. Idea 101's level-by-level query pass (far slower) is not the baseline.
- The table's answers come from idea 132's training views; the held-out views are unseen directions served by the nearest bucket. Holes are reported from idea 132's records, raw.
- The decision times are recorded ones (idea 132's lookup, idea 100's ONNX inference), added per frame.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views; never a verdict.
