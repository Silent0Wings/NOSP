# 149_gpu_resident_visibility - gate summary (quick run; timing 'middle', 256 frames per sample)

gate: DECLARED by the owner on 2026-11-18 (multiple choice): the verdict is on the BEST of the four variants V1, V2, V3 and V4. Best = the lowest worst-seed median frame-time ratio against the live baseline, per tier, chosen on the same data it is judged on (the other three are reported beside it, so the selection is visible). The verdict, for every size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views ideas 125 and 145 use, each view walked as a camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the best variant's whole frame time (max(GPU timer query, host submit) + host decision time, the rule of idea 145 applied to every arm, every cost of the method inside the frame) is below the three live GPU culls (frustum, back-face cone and depth pyramid per part, one indirect multi-draw, the pyramid of the frame) AND below the plain whole-mesh draw, and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is below 1 against each of the two baselines. Per tier, a pooled A/A control (the live baseline run twice) must be within the limits (ratio within 0.25 % of 1, CI half-width at most 0.5 %), else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible parts a variant did not draw) are reported only, never pass or fail. The verdict names the best variant of each tier; a PASS where the best differs between tiers says so per tier.

Gate declared 2026-11-18 by the owner (multiple choice: best of V1 to V4 on the same data it is judged on; plan_gpu_resident_visibility.md section 9).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1 and median_ratio_vs_whole < 1 and ci_upper_vs_whole < 1: 1/1 pass). Best variant per tier: T100k: best V3.

Where a network runs: always on the GPU, in the tool's compute shader, FP32. v1: every frame. v2: only when the camera leaves the validity ball. v3: only on a table miss. v4: only for occlusion, only on a cache miss.

## Every variant against the live baseline and the whole mesh, pooled per tier, worst seed (the best of each tier is marked; the other three are reported beside it)

| tier | variant | vs live (median) | vs live (CI upper) | vs whole mesh (median) | vs whole mesh (CI upper) | best | no room (pre-check) |
|---|---|---:|---:|---:|---:|---|---|
| T100k | V1 | 8.7 % faster | 0.9188 | 237.9 % slower | 3.4038 |  |  |
| T100k | V2 | 74.8 % faster | 0.2557 | 6.6 % faster | 0.9473 |  |  |
| T100k | V3 | 80.2 % faster | 0.2047 | 26.6 % faster | 0.7581 | best |  |
| T100k | V4 | 27.0 % faster | 0.7325 | 170.2 % slower | 2.7125 |  |  |

A/A control per tier (live twice): T100k median 1.0002, half-width 0.054 %.
Whole mesh against live: T100k 73.0 % faster.


## Per mesh (first seed): microseconds per frame, network runs per frame (cold pass, warm pass), parts drawn, holes (reported, never gated)

| mesh | parts | truly visible | arm | us per frame (cold, warm) | network runs per frame | parts drawn | visible parts wrongly hidden | their pixels |
|---|---:|---:|---|---|---|---:|---:|---:|
| T100k_1 | 1464 | 20.7 % | whole | 12.0 (12.0, 12.0) | 0.000, 0.000 | 100 % | 0 | 0 |
| T100k_1 | 1464 | 20.7 % | live | 44.5 (43.6, 45.1) | 0.000, 0.000 | 92.9 % | 0.01 % | 0.000 % |
| T100k_1 | 1464 | 20.7 % | v1_seed1337 | 40.6 (40.3, 40.4) | 1.000, 1.000 | 55.2 % | 1.23 % | 0.028 % |
| T100k_1 | 1464 | 20.7 % | v2_seed1337 | 11.2 (11.3, 11.0) | 0.105, 0.097 | 55.2 % | 1.23 % | 0.028 % |
| T100k_1 | 1464 | 20.7 % | v3_seed1337 | 8.8 (10.0, 7.5) | 0.072, 0.004 | 54.4 % | 1.35 % | 0.031 % |
| T100k_1 | 1464 | 20.7 % | v4_seed1337 | 32.5 (31.9, 32.5) | 0.072, 0.004 | 88.2 % | 0.15 % | 0.003 % |

## Networks against the per-part prior (guard, held views; holes reported, never gated)

| mesh | seed | kind | trained | cut | calibrated wrong share | hides | wrongly hidden | prior hides | prior wrongly hidden | beats prior |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---|
| T100k_1 | 1337 | all | yes | -2.647 | 0.97 % | 44.76 % | 1.16 % | 30.60 % | 0.77 % | NO (flagged) |
| T100k_1 | 1337 | occ | yes | -2.633 | 0.97 % | 45.33 % | 1.01 % | 31.58 % | 0.77 % | NO (flagged) |

Networks that do not beat the per-part prior: T100k_1 seed 1337 all, T100k_1 seed 1337 occ.


## What this does not say

- A frame here is one mesh on an offscreen 1024 x 1024 target, flat shading; not a game frame.
- The path cost of a view is the mean of a cold pass (caches empty) and a warm pass over the same path.
- The live baseline tests against the depth pyramid of the last frame (one phase); it can show a part one frame late. Its holes are counted like every arm's.
- Holes are parts with pixels in the exact render that an arm did not draw, on audited frames only.
- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views.
