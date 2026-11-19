# 147_one_mesh_table_normal_bins - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and idea 145's views (idea 96's held-out far cap views), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the frame cost of table_bins (idea 132's bucket table answer for the view, as idea 145 reads it, and inside every kept group only the normal bins that are not wholly back-facing for the camera, drawn as merged ranges of one resident index buffer with one multi-draw; the bin tests and the range building run every frame inside the timed region; plus idea 132's recorded lookup time) / the same sum for the whole mesh drawn with one call and the GPU's hardware back-face culling < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Every arm uses the GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time on the render thread) per draw, every draw starting with a depth clear, plus the recorded lookup time. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Reported only, never gated: table_bins against idea 145's table arm, idea 121's exact CPU back-face arm with its CPU build and upload time counted, the triangles sent, and the table's holes (holes are not a pass/fail criterion).

Gate declared 2026-11-17 by the main session from the owner's order for a fixed variant of idea 121 (the fair baseline is the whole mesh with the GPU's hardware back-face culling; every cost counted; holes reported, never gated), before any run (plan_one_mesh_table_normal_bins.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

| tier | meshes | table_bins / whole mesh (pooled, worst seed) | in plain words | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---|---:|---:|---:|---|
| T100k | 3 | 0.8180 | table_bins 18.2 % faster | 0.8318 | 1.0000 | 0.019 % | pass |
| T250k | 3 | 0.7760 | table_bins 22.4 % faster | 0.7877 | 1.0001 | 0.022 % | pass |
| T500k | 3 | 0.6664 | table_bins 33.4 % faster | 0.6710 | 1.0000 | 0.029 % | pass |

## Reported (never gated), pooled per tier

| tier | idea 145's table vs whole mesh | table_bins vs table (worst seed): is the new part worth it? | CI upper | idea 121's CPU back-face arm vs whole mesh, build + upload counted | the same, not counted (idea 121's reading) | table_bins vs CPU back-face (counted) |
|---|---|---|---:|---|---|---|
| T100k | 17.9 % faster | 0.5 % slower (seed 7) | 1.0189 | 12036.8 % slower | 28.9 % faster | 99.3 % faster |
| T250k | 15.5 % faster | 7.4 % faster (seed 7) | 0.9349 | 11774.4 % slower | 31.1 % faster | 99.3 % faster |
| T500k | 28.4 % faster | 4.3 % faster (seed 7) | 0.9637 | 11442.2 % slower | 31.1 % faster | 99.4 % faster |

The new part (declared before the run, reported, never gated): the normal bins are worth their cost in a tier only when table_bins also beats idea 145's table arm (worst seed, CI upper < 1); a tier that passes the gate without that passes on idea 145's table alone. T100k: bins do not earn their cost, T250k: bins earn their cost, T500k: bins earn their cost.

## Per mesh: mean frame cost per view in microseconds (max(GPU, CPU) + lookup + preparation)

| mesh | groups | bins | whole mesh | table (seeds) | table_bins (seeds) | CPU back-face (counted; its preparation alone) | triangles sent: table, table_bins, CPU back-face | table_bins CPU / GPU us; views where the CPU bounds the frame | ranges: table, table_bins | table holes per view (seeds) |
|---|---:|---:|---:|---|---|---|---|---|---|---|
| T100k_1 | 1464 | 2161 | 12.4 | 12.4, 12.4, 12.0 | 12.2, 12.2, 12.1 | 1391.5; 1381.7 | 99 %, 80 %, 64 % | 12.1 / 10.9; 91 % | 16, 207 | 0.000, 0.000, 0.028 |
| T100k_2 | 1902 | 3063 | 16.1 | 12.9, 12.9, 13.2 | 13.0, 12.9, 13.1 | 1949.4; 1938.1 | 73 %, 67 %, 56 % | 12.5 / 12.4; 46 % | 88, 189 | 1.009, 1.343, 0.657 |
| T100k_3 | 1372 | 2067 | 10.6 | 5.1, 5.1, 5.5 | 6.7, 6.7, 7.2 | 1313.9; 1306.3 | 45 %, 39 %, 60 % | 6.8 / 4.8; 100 % | 65, 100 | 0.102, 0.111, 0.056 |
| T250k_1 | 3315 | 5746 | 29.6 | 25.0, 24.7, 24.4 | 25.5, 25.2, 25.2 | 3551.6; 3531.3 | 80 %, 65 %, 55 % | 25.2 / 21.6; 100 % | 214, 482 | 0.537, 0.556, 0.639 |
| T250k_2 | 3284 | 4828 | 27.9 | 22.9, 23.4, 23.1 | 21.2, 21.6, 21.4 | 3289.6; 3269.5 | 82 %, 65 %, 57 % | 21.3 / 20.3; 92 % | 207, 412 | 0.315, 0.278, 0.324 |
| T250k_3 | 3177 | 4793 | 27.4 | 23.0, 23.0, 23.3 | 20.9, 20.9, 21.1 | 3253.4; 3234.7 | 82 %, 66 %, 53 % | 20.6 / 20.2; 54 % | 186, 378 | 0.204, 0.204, 0.176 |
| T500k_1 | 6318 | 8652 | 63.5 | 45.5, 45.4, 42.2 | 40.7, 40.7, 39.8 | 6741.8; 6702.7 | 71 %, 57 %, 58 % | 40.3 / 36.5; 97 % | 494, 721 | 0.583, 0.648, 0.944 |
| T500k_2 | 6889 | 10037 | 65.0 | 53.9, 52.5, 52.0 | 50.5, 49.9, 49.8 | 7502.1; 7457.3 | 80 %, 66 %, 60 % | 49.9 / 46.1; 98 % | 495, 851 | 0.472, 0.741, 0.667 |
| T500k_3 | 6308 | 8474 | 52.7 | 36.3, 36.8, 36.2 | 34.7, 35.1, 34.7 | 6377.9; 6339.5 | 63 %, 57 %, 64 % | 34.5 / 33.8; 69 % | 316, 471 | 0.602, 0.370, 0.676 |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view, hot caches, one mesh resident; not a game frame.
- The normal bins never remove a front-facing triangle (the tool's --self-check tests it on a built-in mesh against the exact test); every arm keeps the GPU's hardware back-face culling on, so the bins change what is sent, not the picture.
- The table's answers come from idea 132's training views; the held-out views are unseen directions served by the nearest bucket. Holes are idea 132's records, raw; reported, never a pass/fail criterion.
- The lookup time is idea 132's recorded one, added per frame; it is not re-measured here.
- The CPU back-face arm's preparation is a median of a few samples per view (CPU build + index upload, GL finished before and after), added to its frame as if it ran every frame.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views; never a verdict.
