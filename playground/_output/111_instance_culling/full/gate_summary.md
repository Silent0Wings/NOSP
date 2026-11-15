# 111_instance_culling - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes, each with its own instance scene (split_scene: 1024 instances placed from the mesh's own bounds, rig centre and unit radius, drawn from a per-mesh seed, so the 3 meshes of a tier are 3 different measurements), on idea 89's held-out far cap views (all of idea 96's cap_far_rows, three far shells per direction, pooled per direction before the joint CI), each mesh's network trained on idea 79's training poses, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time of the cull pass of the per-instance culling network (instances with keep_prob at or above tau_hi kept without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their bounding spheres; the kept transforms written) / the same sum for the baseline (a CPU bounding-sphere test of every instance against the six frustum planes; the kept transforms written) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Only the cull pass is timed: the instanced draw lies outside the timed region and is reported only. The network's inference is timed per view and reported beside the saving (inference_ns and gap_ns); a PASS whose inference exceeds the saving is marked unearned as a saving. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the machine is not the RTX 3080 laptop on AC power, or the network's output is degenerate (the network-must-decide guard). Image quality, correctness (instances wrongly dropped, hole share, measurable only as the frustum-level wrong-drop share here), the instances drawn and the constant and distance ablations are reported only; an ablation at least as fast as the baseline is marked unearned.

REDESIGNED 2026-11-13 (owner round 51, item 5), tagged [ambigious] [need revision]; the owner confirms it before any run (plan_instance_culling.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_baseline < 1 and ci_upper_vs_baseline < 1: 3/3 pass).

| tier | meshes | CPU cull, learned / baseline (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.3878 | 0.3844 | 0.3933 | 0.9994 | 0.057 % | pass |
| T250k | 3 | 0.3878 | 0.3837 | 0.3926 | 1.0000 | 0.089 % | pass |
| T500k | 3 | 0.3924 | 0.3874 | 0.3967 | 1.0000 | 0.053 % | pass |

## Marks and reported values (never gated)

| tier | inference ns (per pass over views) | cull-time gap ns (baseline - learned) | saving | constant / baseline | distance / baseline | wrong-drop share |
|---|---:|---:|---|---:|---:|---:|
| T100k | 4362500 | 309888 | unearned as a saving | 1.3578 | 1.3477 | 0.0141 |
| T250k | 4256100 | 311288 | unearned as a saving | 1.3342 | 1.3275 | 0.0145 |
| T500k | 4285500 | 308688 | unearned as a saving | 1.3242 | 1.3161 | 0.0138 |

Hole share on the image is not measurable by this idea (no image is rendered); the wrong-drop share above is the frustum-level stand-in: visible instances the network arm drops.

CI: 95 % percentile bootstrap, the shared cap directions resampled jointly across the tier's meshes (10000 resamples, seed 20261109); per direction the three far shells are pooled first (idea 93's direction_sums). CPU cull pass only; the instanced draw is outside the timed region.
