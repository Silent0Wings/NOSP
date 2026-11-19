# 147_one_mesh_table_normal_bins - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and idea 145's views (idea 96's held-out far cap views), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the frame cost of table_bins (idea 132's bucket table answer for the view, as idea 145 reads it, and inside every kept group only the normal bins that are not wholly back-facing for the camera, drawn as merged ranges of one resident index buffer with one multi-draw; the bin tests and the range building run every frame inside the timed region; plus idea 132's recorded lookup time) / the same sum for the whole mesh drawn with one call and the GPU's hardware back-face culling < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Every arm uses the GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time on the render thread) per draw, every draw starting with a depth clear, plus the recorded lookup time. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Reported only, never gated: table_bins against idea 145's table arm, idea 121's exact CPU back-face arm with its CPU build and upload time counted, the triangles sent, and the table's holes (holes are not a pass/fail criterion).

Gate declared 2026-11-17 by the main session from the owner's order for a fixed variant of idea 121 (the fair baseline is the whole mesh with the GPU's hardware back-face culling; every cost counted; holes reported, never gated), before any run (plan_one_mesh_table_normal_bins.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 1/1 pass).

| tier | meshes | table_bins / whole mesh (pooled, worst seed) | in plain words | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---|---:|---:|---:|---|
| T100k | 1 | 0.9465 | table_bins 5.4 % faster | 0.9726 | 0.9996 | 0.046 % | pass |

## Reported (never gated), pooled per tier

| tier | idea 145's table vs whole mesh | table_bins vs table (worst seed): is the new part worth it? | CI upper | idea 121's CPU back-face arm vs whole mesh, build + upload counted | the same, not counted (idea 121's reading) | table_bins vs CPU back-face (counted) |
|---|---|---|---:|---|---|---|
| T100k | 0.3 % slower | 5.7 % faster (seed 1337) | 0.9691 | 9746.7 % slower | 19.0 % faster | 99.0 % faster |

The new part (declared before the run, reported, never gated): the normal bins are worth their cost in a tier only when table_bins also beats idea 145's table arm (worst seed, CI upper < 1); a tier that passes the gate without that passes on idea 145's table alone. T100k: bins earn their cost.

## Per mesh: mean frame cost per view in microseconds (max(GPU, CPU) + lookup + preparation)

| mesh | groups | bins | whole mesh | table (seeds) | table_bins (seeds) | CPU back-face (counted; its preparation alone) | triangles sent: table, table_bins, CPU back-face | table_bins CPU / GPU us; views where the CPU bounds the frame | ranges: table, table_bins | table holes per view (seeds) |
|---|---:|---:|---:|---|---|---|---|---|---|---|
| T100k_1 | 1464 | 2161 | 13.3 | 13.3 | 12.6 | 1306.3; 1295.6 | 100 %, 79 %, 64 % | 12.4 / 11.9; 67 % | 1, 192 | 0.000 |

## What this does not say

- Frame cost is max(GPU, CPU) per draw of one isolated view, hot caches, one mesh resident; not a game frame.
- The normal bins never remove a front-facing triangle (the tool's --self-check tests it on a built-in mesh against the exact test); every arm keeps the GPU's hardware back-face culling on, so the bins change what is sent, not the picture.
- The table's answers come from idea 132's training views; the held-out views are unseen directions served by the nearest bucket. Holes are idea 132's records, raw; reported, never a pass/fail criterion.
- The lookup time is idea 132's recorded one, added per frame; it is not re-measured here.
- The CPU back-face arm's preparation is a median of a few samples per view (CPU build + index upload, GL finished before and after), added to its frame as if it ran every frame.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views; never a verdict.
