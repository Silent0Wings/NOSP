# 155_pooled_mask_vs_whole_mesh - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the frame cost of the pooled arm (idea 122's pooled region masks, 100 per mesh and seed, built ahead of time; per frame the lookup of the camera's region and one multi-draw of that region's stored ranges of one resident index buffer; no network at run time; the lookup and the submission run every frame inside the timed region) is below each of the same sums for (a) the whole mesh drawn with one call and the GPU's hardware back-face culling, (b) idea 125's fixed mask, and (c) a live back-face and frustum cull done on the GPU (its compute pass and indirect draw inside the timed region), each as its median over the tier's meshes, and the upper end of each comparison's 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, is below 1 as well: every ratio < 1 and every CI upper end < 1. Every arm uses the GPU's hardware back-face culling; the frame cost is max(GPU time, CPU time on the render thread) per draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Holes of the pooled mask and of the fixed mask on idea 96's held-out far cap views are counted and reported only; holes are not a pass/fail criterion. Reported only, never gated: the triangles sent, the time per decision (p50 / p95 / p99), and a pool that hides nothing.

DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate. Built 2026-11-18 from the owner's choice 'Yes, pooled-only variant' (owner_decisions item 111). The strongest baseline is the whole mesh or idea 125's fixed mask or the live GPU cull, whichever is fastest: each is gated (plan section 2)..

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1 and median_ratio_vs_fixed_mask < 1 and ci_upper_vs_fixed_mask < 1 and median_ratio_vs_gpu_cull < 1 and ci_upper_vs_gpu_cull < 1: 0/3 pass).

| tier | meshes | pooled / whole mesh (median, CI upper) | pooled / fixed mask (median, CI upper) | pooled / GPU cull (median, CI upper) | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.8506, 0.8575 | 3.3336, 3.4703 | 0.4178, 0.4251 | 1.0003 | 0.003 % | fail |
| T250k | 3 | 0.8612, 0.8738 | 8.6398, 8.9017 | 0.5866, 0.5917 | 1.0003 | 0.005 % | fail |
| T500k | 3 | 0.7362, 0.7435 | 4.2899, 4.3187 | 0.7130, 0.7233 | 1.0001 | 0.007 % | fail |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 240 frames each; order seed 20261550, 64 iterations per timer query, each a depth clear, the arm's per-frame work and its draw. Frame cost = max(CPU, GPU) per iteration.

Where a network ran: only in the pool stage, ahead of time, on cuda (NVIDIA GeForce RTX 3080 Laptop GPU): 18900 rows in 0.392 s, 4941 rows redone with the CPU session near the threshold, 3456 rows checked equal to it. The tool runs no network.

## Per tier, reported with the gate (never gated)

| tier | GPU cull / whole mesh | fixed mask (idea 125) / whole mesh | pooled / GPU cull | pooled / fixed mask | reported arms at least as fast as pooled |
|---|---:|---:|---:|---:|---|
| T100k | 2.3936 | 0.2445 | 0.4178 | 3.3336 | fixed_mask |
| T250k | 1.4995 | 0.0997 | 0.5866 | 8.6398 | fixed_mask |
| T500k | 1.1258 | 0.1964 | 0.7130 | 4.2899 | fixed_mask |

## Holes on the held-out far cap views (idea 136's ray labels; counted, reported, never pass / fail)

| mesh | views | visible triangles / mesh | pooled: hidden share of the visible groups, worst seed | pooled: views with a hole, worst seed | pooled: triangles drawn / mesh | fixed mask: hidden share of the visible groups | fixed mask: views with a hole | fixed mask: triangles drawn / mesh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | 108 | 0.0742 | 0.090 % | 9 % | 0.4868 | 54.7 % | 100 % | 0.2295 |
| T100k_1 | 108 | 0.1663 | 0.004 % | 1 % | 1.0000 | 21.3 % | 100 % | 0.2629 |
| T100k_2 | 108 | 0.3304 | 0.134 % | 43 % | 0.7858 | 83.2 % | 100 % | 0.1453 |
| T250k_3 | 108 | 0.1290 | 0.031 % | 12 % | 0.8631 | 78.2 % | 100 % | 0.0781 |
| T250k_2 | 108 | 0.1283 | 0.069 % | 26 % | 0.8428 | 60.5 % | 100 % | 0.1553 |
| T250k_1 | 108 | 0.2078 | 0.066 % | 42 % | 0.8473 | 80.7 % | 100 % | 0.0910 |
| T500k_3 | 108 | 0.0883 | 0.066 % | 31 % | 0.6583 | 53.2 % | 100 % | 0.2803 |
| T500k_1 | 108 | 0.1238 | 0.113 % | 59 % | 0.7419 | 73.5 % | 100 % | 0.1622 |
| T500k_2 | 108 | 0.1193 | 0.080 % | 46 % | 0.8328 | 65.8 % | 100 % | 0.2015 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | pooled / whole per seed | triangles drawn / mesh: pooled per seed; fixed; GPU cull | draw ranges, pooled (mean) | lookup ns p50 / p95 / p99 (worst seed) | CPU us per frame p50 / p95 / p99: whole; pooled (worst seed); GPU cull | CPU-bound frames, pooled | pool note |
|---|---|---:|---|---|---:|---|---|---:|---|
| T100k_3 | T100k | 86431 | 0.4953; 0.4915; 0.5285 | 0.4525; 0.4475; 0.4898; 0.2295; 0.7457 | 59 | 139 / 153 / 278 | 0.54 / 0.55 / 0.58; 1.29 / 1.53 / 1.67; 5.23 / 5.45 / 5.67 | 0 % | none |
| T100k_1 | T100k | 92507 | 1.0000; 1.0000; 0.9928 | 1.0000; 1.0000; 0.9950; 0.2629; 0.7818 | 3 | 140 / 154 / 193 | 0.53 / 0.54 / 0.55; 0.69 / 1.13 / 1.74; 5.32 / 5.51 / 5.63 | 0 % | seed 1337: every region draws every group: the pooled arm is the whole mesh plus a lookup |
| T100k_2 | T100k | 120414 | 0.8337; 0.8281; 0.8506 | 0.7642; 0.7589; 0.7885; 0.1453; 0.7180 | 85 | 141 / 154 / 266 | 0.55 / 0.57 / 0.58; 1.57 / 1.79 / 1.96; 5.34 / 5.85 / 7.08 | 0 % | none |
| T250k_3 | T250k | 202027 | 0.8679; 0.8679; 0.8797 | 0.8555; 0.8543; 0.8697; 0.0781; 0.7597 | 168 | 139 / 153 / 273 | 0.55 / 0.57 / 0.60; 3.12 / 4.84 / 5.06; 5.44 / 7.65 / 7.93 | 0 % | none |
| T250k_2 | T250k | 208739 | 0.8324; 0.8458; 0.8377 | 0.8235; 0.8382; 0.8292; 0.1553; 0.7773 | 193 | 141 / 159 / 271 | 0.56 / 0.58 / 0.63; 4.39 / 5.15 / 5.61; 5.45 / 6.88 / 7.87 | 0 % | none |
| T250k_1 | T250k | 210815 | 0.8612; 0.8538; 0.8463 | 0.8399; 0.8297; 0.8220; 0.0910; 0.7669 | 197 | 143 / 163 / 203 | 0.56 / 0.61 / 0.64; 4.21 / 5.06 / 5.43; 5.43 / 7.40 / 8.32 | 0 % | none |
| T500k_3 | T500k | 402375 | 0.7085; 0.7135; 0.7068 | 0.6524; 0.6579; 0.6502; 0.2803; 0.7560 | 308 | 156 / 192 / 283 | 0.60 / 0.72 / 0.88; 5.17 / 6.71 / 8.11; 5.82 / 7.24 / 9.99 | 0 % | none |
| T500k_1 | T500k | 403068 | 0.7362; 0.7325; 0.6942 | 0.7475; 0.7442; 0.7059; 0.1622; 0.7065 | 497 | 147 / 168 / 244 | 0.59 / 0.65 / 0.69; 7.16 / 8.33 / 10.51; 5.86 / 7.75 / 8.23 | 0 % | none |
| T500k_2 | T500k | 439678 | 0.8424; 0.8181; 0.8171 | 0.8334; 0.8052; 0.8035; 0.2015; 0.7598 | 472 | 151 / 171 / 242 | 0.59 / 0.64 / 0.67; 7.24 / 8.30 / 10.49; 5.75 / 7.48 / 8.14 | 0 % | none |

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
