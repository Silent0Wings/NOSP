# 97_occlusion_pick_cost - gate summary (full run)

gate: for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes with idea 95's masks, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of (CPU time per view to find the entry from the camera pose and bind its kept mesh + the network kept mesh's GPU draw time) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The CPU part is timed single-thread by idea 97's tool (build-variants/x97); the GPU draw times are idea 96's. Per tier, a pooled A/A control (the same statistic for two separate uploads of the full mesh, each with its own pick time) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Gate declared 2026-11-13 by the owner in the goal (round 49), before any code or run (plan_occlusion_pick_cost.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

| tier | meshes | (pick + net GPU) / full GPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.4136 | 0.4104 | 0.4181 | 0.9998 | 0.057 % | pass |
| T250k | 3 | 0.5520 | 0.5458 | 0.5590 | 1.0000 | 0.044 % | pass |
| T500k | 3 | 0.5481 | 0.5452 | 0.5515 | 1.0001 | 0.039 % | pass |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 512 picks per sample, order seed 20261249; GPU rows: idea 96's.

## Per tier, reported with the gate

| tier | net GPU / full GPU (no pick) | (pick + back-face GPU) / full GPU | (pick + net) / (pick + back-face) | pick / full GPU | pick-only A/A | pick-only A/A half-width |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 0.4040 | 0.8180 | 0.4845 | 0.0097 | 0.9994 | 0.177 % |
| T250k | 0.5478 | 0.8120 | 0.6913 | 0.0045 | 0.9997 | 0.249 % |
| T500k | 0.5458 | 0.8058 | 0.6652 | 0.0023 | 0.9999 | 0.181 % |

## Per mesh (reported, never gated)

| mesh | tier | triangles | pick ns per view (net, mean) | net GPU ns per draw (mean) | full GPU ns per draw (mean) | worst-seed ratio | idea 89's worst hole share |
|---|---|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | 198.2 | 5529.5 | 18254.3 | 0.3178 | 0.0156 |
| T100k_1 | T100k | 92507 | 205.8 | 8613.2 | 21340.9 | 0.4136 | 0.0102 |
| T100k_2 | T100k | 120414 | 208.4 | 17235.3 | 28109.4 | 0.6265 | 0.0314 |
| T250k_3 | T250k | 202027 | 213.2 | 24270.8 | 46012.2 | 0.5799 | 0.0205 |
| T250k_2 | T250k | 208739 | 215.5 | 22666.9 | 47907.9 | 0.4962 | 0.0191 |
| T250k_1 | T250k | 210815 | 206.2 | 26669.7 | 49255.6 | 0.5520 | 0.0151 |
| T500k_3 | T500k | 402375 | 209.6 | 48952.3 | 90871.5 | 0.5481 | 0.0148 |
| T500k_1 | T500k | 403068 | 208.8 | 41878.4 | 90757.0 | 0.4703 | 0.0124 |
| T500k_2 | T500k | 439678 | 207.2 | 57211.6 | 99696.4 | 0.5821 | 0.0104 |

## What this does not say

- The pick and the draw are added, as if the CPU and the GPU never overlapped; a real frame overlaps them.
- The full mesh pays no pick in the gate's denominator, though binding it costs something too.
- The pick is timed hot: one view 512 times back to back, the bucket in cache, the branch predictor trained, the vertex array bound and unbound with no other GL state between, every mesh uploaded once. It is a floor on a real frame's pick, not a ceiling (audit S2); the NVIDIA driver's threaded optimisation setting, not recorded, can make a bind an enqueue.
- One draw per frame per mesh; a pick per frame. The GPU rows are idea 96's (one laptop, RTX 3080 Laptop).
- Holes are reported as raw data, not a caveat (owner round 45).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
