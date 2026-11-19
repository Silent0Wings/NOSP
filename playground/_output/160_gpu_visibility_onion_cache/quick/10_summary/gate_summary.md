# 160_gpu_visibility_onion_cache - gate summary (quick run; timing 'fast', 64 frames per sample)

gate: DECLARED under the standard gate (wave brief, 2026-11-18) and the owner's split decision of 2026-11-18: the verdict is on V2 ALONE, the network with the onion cache on the GPU (inside a stored answer's validity zone the last visible list is reused with no work; the network runs only when the camera leaves the zone). The verdict, for every size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views ideas 125 and 145 use, each view walked as a camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of V2's whole frame time (decision + draw, GPU timer query, every cost inside the query: network passes, cache test, list writes and the draw) is below the three live GPU culls (frustum, back-face cone and depth pyramid per part, one indirect multi-draw, the pyramid of the frame) AND below the plain whole-mesh draw, and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is below 1 against each of the two baselines. Per tier, a pooled A/A control (the live baseline run twice) must be within the limits (ratio within 0.25 % of 1, CI half-width at most 0.5 %), else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible parts V2 did not draw) are reported only, never pass or fail. V1, V3, V4 are reported beside it; a reported variant faster than V2 on a tier is named in the summary as not a clean pass.

Gate declared 2026-11-18 under the standard-gate authorisation and the owner's split decision: V2 alone, per tier, against the live culls and the whole mesh (plan_gpu_visibility_onion_cache.md).

Decision: FAIL, 1/1 tiers pass (only 1/3 tier rows measured; an incomplete gate cannot pass). a reported variant is faster than the gated one: not a clean pass (T100k: V3 faster than V2).

Where a network runs: always on the GPU, in the tool's compute shader, FP32. The gated V2: the network runs only when the camera leaves the validity zone of the stored list; inside the zone the stored list is drawn with no network run. v1, v3, v4 are reported beside it.

## Every variant against the live baseline and the whole mesh, pooled per tier, worst seed (V2 is the gated variant; the other three are reported beside it)

| tier | variant | vs live (median) | vs live (CI upper) | vs whole mesh (median) | vs whole mesh (CI upper) | role | no room (pre-check) |
|---|---|---:|---:|---:|---:|---|---|
| T100k | V1 | 9.8 % faster | 0.9080 | 236.9 % slower | 3.3919 | reported |  |
| T100k | V2 | 74.9 % faster | 0.2539 | 6.4 % faster | 0.9487 | gated |  |
| T100k | V3 | 80.4 % faster | 0.2018 | 26.7 % faster | 0.7539 | reported |  |
| T100k | V4 | 28.2 % faster | 0.7204 | 168.1 % slower | 2.6909 | reported |  |

## What makes V2 specific: cache hit rate (share of frames that reuse the stored list; no network run)

Camera path: 4 degrees out and back, 64 frames per cold pass and per warm pass; zone (validity ball) 2 degrees: a stored answer holds while the eye stays inside its ball (angle and distance limits of visibility_core.inside_ball).

| tier | hit rate measured, cold pass | warm pass | expected by the rule, cold | warm | at 1 deg zone, cold / warm | at 4 deg zone, cold / warm |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 89.5 % | 90.3 % | 89.6 % | 90.2 % | 78.8 % / 79.7 % | 95.7 % / 96.0 % |

The expected column is the cache rule run on the recorded camera paths (no GPU); the measured column is the tool's count for seed 1337. The sensitivity columns re-run the same rule at other zone sizes, and are not measured timings.


A/A control per tier (live twice): T100k median 1.0006, half-width 0.060 %.
Whole mesh against live: T100k 73.2 % faster.


## Per mesh (first seed): microseconds per frame, network runs per frame (cold pass, warm pass), parts drawn, holes (reported, never gated)

| mesh | parts | truly visible | arm | us per frame (cold, warm) | network runs per frame | parts drawn | visible parts wrongly hidden | their pixels |
|---|---:|---:|---|---|---|---:|---:|---:|
| T100k_1 | 1464 | 20.7 % | whole | 12.0 (12.0, 12.0) | 0.000, 0.000 | 100 % | 0 | 0 |
| T100k_1 | 1464 | 20.7 % | live | 45.0 (44.3, 45.3) | 0.000, 0.000 | 92.9 % | 0.01 % | 0.000 % |
| T100k_1 | 1464 | 20.7 % | v1_seed1337 | 40.6 (40.6, 40.1) | 1.000, 1.000 | 55.2 % | 1.23 % | 0.028 % |
| T100k_1 | 1464 | 20.7 % | v2_seed1337 | 11.3 (11.4, 11.0) | 0.105, 0.097 | 55.2 % | 1.23 % | 0.028 % |
| T100k_1 | 1464 | 20.7 % | v3_seed1337 | 8.8 (9.9, 7.5) | 0.072, 0.004 | 54.4 % | 1.35 % | 0.031 % |
| T100k_1 | 1464 | 20.7 % | v4_seed1337 | 32.3 (31.3, 32.7) | 0.072, 0.004 | 88.2 % | 0.15 % | 0.003 % |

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
- Host work (idea 149's tool, since 2026-11-18): the validity test and the decision to run the network run on the host; their time is measured per frame (host_decide_us) and is INSIDE the gated number: frame = max(GPU, host submit) + host decide, the rule of idea 145, for every arm.
