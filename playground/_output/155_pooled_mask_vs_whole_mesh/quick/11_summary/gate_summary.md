# 155_pooled_mask_vs_whole_mesh - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the frame cost of the pooled arm (idea 122's pooled region masks, 100 per mesh and seed, built ahead of time; per frame the lookup of the camera's region and one multi-draw of that region's stored ranges of one resident index buffer; no network at run time; the lookup and the submission run every frame inside the timed region) is below each of the same sums for (a) the whole mesh drawn with one call and the GPU's hardware back-face culling, (b) idea 125's fixed mask, and (c) a live back-face and frustum cull done on the GPU (its compute pass and indirect draw inside the timed region), each as its median over the tier's meshes, and the upper end of each comparison's 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, is below 1 as well: every ratio < 1 and every CI upper end < 1. Every arm uses the GPU's hardware back-face culling; the frame cost is max(GPU time, CPU time on the render thread) per draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes of the pooled mask and of the fixed mask on idea 96's held-out far cap views are counted and reported only; holes are not a pass/fail criterion. Reported only, never gated: the triangles sent, the time per decision (p50 / p95 / p99), and a pool that hides nothing.

DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate. Built 2026-11-18 from the owner's choice 'Yes, pooled-only variant' (owner_decisions item 111). The strongest baseline is the whole mesh or idea 125's fixed mask or the live GPU cull, whichever is fastest: each is gated (plan section 2)..

Decision: FAIL, 0/1 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1 and median_ratio_vs_fixed_mask < 1 and ci_upper_vs_fixed_mask < 1 and median_ratio_vs_gpu_cull < 1 and ci_upper_vs_gpu_cull < 1: 0/1 pass).

| tier | meshes | pooled / whole mesh (median, CI upper) | pooled / fixed mask (median, CI upper) | pooled / GPU cull (median, CI upper) | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 1 | 0.4931, 0.5103 | 2.0059, 2.0510 | 0.1981, 0.2141 | 1.0000 | 0.015 % | fail |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 120 frames each; order seed 20261550, 64 iterations per timer query, each a depth clear, the arm's per-frame work and its draw. Frame cost = max(CPU, GPU) per iteration.

Where a network ran: only in the pool stage, ahead of time, on cuda (NVIDIA GeForce RTX 3080 Laptop GPU): 700 rows in 0.097 s, 62 rows redone with the CPU session near the threshold, 128 rows checked equal to it. The tool runs no network.

## Per tier, reported with the gate (never gated)

| tier | GPU cull / whole mesh | fixed mask (idea 125) / whole mesh | pooled / GPU cull | pooled / fixed mask | reported arms at least as fast as pooled |
|---|---:|---:|---:|---:|---|
| T100k | 2.4893 | 0.2458 | 0.1981 | 2.0059 | fixed_mask |

## Holes on the held-out far cap views (idea 136's ray labels; counted, reported, never pass / fail)

| mesh | views | visible triangles / mesh | pooled: hidden share of the visible groups, worst seed | pooled: views with a hole, worst seed | pooled: triangles drawn / mesh | fixed mask: hidden share of the visible groups | fixed mask: views with a hole | fixed mask: triangles drawn / mesh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | 108 | 0.0742 | 0.072 % | 7 % | 0.4496 | 54.7 % | 100 % | 0.2295 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | pooled / whole per seed | triangles drawn / mesh: pooled per seed; fixed; GPU cull | draw ranges, pooled (mean) | lookup ns p50 / p95 / p99 (worst seed) | CPU us per frame p50 / p95 / p99: whole; pooled (worst seed); GPU cull | CPU-bound frames, pooled | pool note |
|---|---|---:|---|---|---:|---|---|---:|---|
| T100k_3 | T100k | 86431 | 0.4931 | 0.4466; 0.2295; 0.7373 | 65 | 139 / 161 / 251 | 0.53 / 0.68 / 0.72; 1.42 / 1.67 / 1.81; 5.14 / 5.38 / 5.66 | 0 % | none |

GPU cull against its CPU reference (read back once per frame, untimed): the kept groups are equal on every frame.

## What this does not say

- The pooled mask is built from idea 100's network (idea 136's files); its holes are that network's. The holes are measured on the held-out far cap views, not on the frames of the camera paths (no ray labels exist for those).
- The fixed mask is faster because it draws far fewer triangles; the holes table shows what it hides. The two masks do not answer the same question.
- The GPU cull removes only groups that the hardware culls or clips anyway (no holes by construction); it removes no occluded group. On these paths the camera looks at the mesh, so the frustum test removes little.
- A pooled mask covers its region only as far as the network's answers at 7 camera points do. A camera outside every ball uses the nearest region.
- The frame is one mesh, one draw, flat shading at 1024 x 1024: the cost is vertex work and fill. A heavier shader moves the balance.
- The paths are synthetic; the bootstrap resamples only 8 of them, so the CI is wide by construction.
- One laptop and GPU model (RTX 3080 Laptop).
- Quick runs time one real tier mesh (T100k_3), one seed and 3 timed rounds, and are never a verdict.
