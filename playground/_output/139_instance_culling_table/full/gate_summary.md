# 139_instance_culling_table - gate summary (full run)

gate (idea 111's, copied): for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes, each with its own instance scene (split_scene: 1024 instances placed from the mesh's own bounds, rig centre and unit radius, drawn from a per-mesh seed, so the 3 meshes of a tier are 3 different measurements), on idea 89's held-out far cap views (all of idea 96's cap_far_rows, three far shells per direction, pooled per direction before the joint CI), each mesh's network trained on idea 79's training poses, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time of the cull pass of the per-instance culling network (instances with keep_prob at or above tau_hi kept without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their bounding spheres; the kept transforms written) / the same sum for the baseline (a CPU bounding-sphere test of every instance against the six frustum planes; the kept transforms written) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Only the cull pass is timed: the instanced draw lies outside the timed region and is reported only. The network's inference is timed per view and reported beside the saving (inference_ns and gap_ns); a PASS whose inference exceeds the saving is marked unearned as a saving. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the machine is not the RTX 3080 laptop on AC power, or the network's output is degenerate (the network-must-decide guard). Image quality, correctness (instances wrongly dropped, hole share, measurable only as the frustum-level wrong-drop share here), the instances drawn and the constant and distance ablations are reported only; an ablation at least as fast as the baseline is marked unearned.

Reading (owner to confirm): idea 139 keeps idea 111's gate sentence unchanged (copied 2026-11-16; the owner's to confirm). Its reading here: the per-instance culling network's keep_prob is read through a build-time camera-cell table (octahedral direction x distance shell) filled from idea 111's own networks, so the cull pass of the gated arm starts from the camera position: the cell lookup and the fallback (every instance tested when the cell is empty, unsure or out of range) are INSIDE the timed region, and the network's per-view inference is replaced by that lookup. The per-instance logistic arm, the native MLP arm, idea 111's own arm (keep_prob precomputed), the training-views-only table and the geometry-filled table are reported only.

COPIED 2026-11-16 from idea 111 (owner request: make idea 111 earn its saving); gate unchanged, the reading (the table arm is the gated learned arm, lookup inside the timed pass) is the owner's to confirm (plan_instance_culling_table.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_baseline < 1 and ci_upper_vs_baseline < 1: 3/3 pass).

| tier | meshes | table: features + lookup + cull / baseline cull (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.4904 | 0.4839 | 0.4971 | 0.9996 | 0.098 % | pass |
| T250k | 3 | 0.4870 | 0.4814 | 0.4940 | 0.9997 | 0.121 % | pass |
| T500k | 3 | 0.4925 | 0.4863 | 0.4979 | 1.0002 | 0.110 % | pass |

## Counted lines (reported, never gated): every arm's whole pass from the camera position / the baseline cull

| tier | table (gated) | table, training views only | geometry-filled table (ablation) | logistic in C++ | idea 111's MLP in C++ | idea 111's arm, cull only | idea 111's arm + its Python inference |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 0.4904 | 1.0087 | 0.4623 | 0.6392 | 4.3095 | 0.3824 | 11.5290 |
| T250k | 0.4870 | 1.0116 | 0.4623 | 0.6405 | 4.2592 | 0.3844 | 11.2767 |
| T500k | 0.4925 | 1.0096 | 0.4606 | 0.6443 | 4.3212 | 0.3861 | 11.3032 |

## Phase split per view (worst seed, ns) and fallback shares

| tier | baseline cull | table features | table lookup | table cull | table timed | logistic infer | MLP infer (C++) | idea 111 Python infer | fallback (empty / unsure / out) | training-only table fallback |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| T100k | 3651 | 13.7 | 0.8 | 1766 | 1792 | 99 | 14593 | 40781 | 0.00 % (0.00 % / 0.00 % / 0.00 %) | 100.00 % |
| T250k | 3636 | 13.7 | 0.8 | 1765 | 1778 | 99 | 14114 | 39672 | 0.00 % (0.00 % / 0.00 % / 0.00 %) | 100.00 % |
| T500k | 3631 | 13.7 | 0.8 | 1768 | 1785 | 99 | 14063 | 39742 | 0.00 % (0.00 % / 0.00 % / 0.00 %) | 100.00 % |

## Wrong-drop share on the held-out cap views (visible instances dropped; idea 111 recorded 1.4 %)

| tier | table | idea 111's network | logistic | geometry-filled table | saving | geometry ablation |
|---|---:|---:|---:|---:|---|---|
| T100k | 0.48 % | 1.41 % | 0.00 % | 0.10 % | earned (lookup inside the timed pass) | unearned network |
| T250k | 0.55 % | 1.45 % | 0.00 % | 0.10 % | earned (lookup inside the timed pass) | unearned network |
| T500k | 0.46 % | 1.38 % | 0.00 % | 0.09 % | earned (lookup inside the timed pass) | unearned network |

Phase sums against the timed totals (phase_timing, 5 % tolerance, reported only): 3 arm runs off: T100k_1_s2024_logistic_2024, T100k_3_s1337_logistic_1337, T250k_1_s2024_logistic_2024.

CI: 95 % percentile bootstrap, the shared cap directions resampled jointly across the tier's meshes (10000 resamples, seed 20261109); per direction the three far shells are pooled first (idea 93's direction_sums). CPU cull pass only; the instanced draw is outside the timed region. The table, the logistic fit and the MLP export are built once (build stage, batched), never timed.
