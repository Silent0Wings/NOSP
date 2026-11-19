# 150_shadow_caster_gpu_network - gate summary (quick run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed sets the network's initial weights and its calibration split): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the shadow-map pass with the GPU keep network (per frame the light position is sent as one uniform; one compute pass per network layer evaluates the network from weights held in a GPU buffer; a cull compute pass keeps a group when its keep probability is at least tau AND its box meets the light frustum, and writes the kept groups as indirect draw commands; one indirect multi-draw reads the commands and their count from GPU buffers; nothing is read back to the CPU) / the same sum for light-frustum culling on the CPU (every group's box tested exactly against the light's view frustum at the pose, the kept groups merged into ranges, one multi-draw call; the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; and the same two conditions against light-frustum culling on the GPU (the same cull compute pass and the same indirect multi-draw with the network switched off). The frame cost of a pose counts everything on every side: the GPU time of the frame (the network's compute passes, the cull pass and one depth-only pass of the kept groups from one resident vertex buffer) plus the CPU time of the decision (a CPU arm's planes, box tests and range merging) and the CPU time of the hand-off (issuing the uniforms, the dispatches and the draw call), all measured natively in the same rounds; the inference is inside the frame cost, and no ONNX Runtime and no Python runs in it. Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if the context is below OpenGL 4.3, if a network changes nothing beyond the light frustum on a mesh and seed, if the GPU's keep probabilities differ from the CPU reference, or if the room pre-check (the frame cost of the exact visible groups, the oracle, against the CPU light frustum's, timed before the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a constant keep list (the groups visible from any training pose, tested against the light frustum on the GPU the same way) is at least as fast as the network. The light-visible groups the network drops on the held-out poses (holes), the kept shares, the time per decision (p50, p95, p99), the oracle, the network size ladder and the split of the frame cost are reported only, never a reason to stop the run.

Gate PROPOSED 2026-11-18 by the builder from the owner's brief for todo gpu-infer-rerun-109 (the live network kept, evaluated on the GPU, its answer staying on the GPU, inference inside the gated time, a strong baseline, holes reported and not gated); NOT declared: the owner confirms it before the full run (plan_shadow_caster_gpu_network.md section 2).

Seeds of this run (each sets a network's initial weights and its calibration split): 1337. Training light poses per mesh: 256 directions x 2 shells, one pool. Network: 5 light features - 128-128 - one keep probability per group, evaluated by a compute shader in the frame; hole budget 0.1 % on the calibration poses.

Decision: FAIL, 0/1 tiers pass (every tier must satisfy median_ratio_vs_frustum < 1 and ci_upper_vs_frustum < 1 and median_ratio_vs_frustum_gpu < 1 and ci_upper_vs_frustum_gpu < 1: 0/1 pass).

| tier | meshes | network / CPU frustum (pooled, worst seed) | in plain words | CI upper | network / GPU frustum | in plain words | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---|
| T100k | 1 | 7.1248 | network 612.5 % slower | 7.6239 | 3.7389 | network 273.9 % slower | 3.8814 | 1.0001 | 0.027 % | fail |

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 frames per timed slot. Frame cost = GPU time of the frame (a GPU arm: its compute passes and its pass) + CPU decision + CPU hand-off, per frame. The inference is inside it.

## Room pre-check (timed before the long stages, reported)

| tier | room: oracle cheaper than the CPU frustum by | oracle / frustum |
|---|---:|---:|
| T100k | 62.81 % | 0.3719 |

## Per tier, reported with the gate (never gated)

| tier | oracle vs CPU frustum | constant keep list vs CPU frustum | GPU frustum vs CPU frustum | network vs CPU frustum, GPU time only | network vs whole mesh | CPU frustum vs whole mesh |
|---|---|---|---|---|---|---|
| T100k | 62.8 % faster | 87.9 % slower | 90.6 % slower | 1133.0 % slower | 581.9 % slower | 4.3 % faster |

## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)

| mesh | groups | CPU frustum: GPU + decision + hand-off = frame | GPU frustum: GPU + hand-off = frame | network (seed 1337): GPU + hand-off = frame | oracle frame | worst-seed ratio vs CPU / GPU frustum |
|---|---:|---|---|---|---:|---|
| T100k_1 | 1464 | 8.44 + 7.33 + 0.43 = 16.20 | 26.13 + 4.74 = 30.86 | 104.03 + 11.36 = 115.39 | 6.03 | 7.1248 / 3.7389 |

## Per mesh: time per decision, microseconds (p50 / p95 / p99 over light poses and timed rounds)

A CPU arm's decision is its planes, box tests and range merging. A GPU arm's decision is the GPU time of its compute passes (network layers and cull pass) plus the CPU time of issuing them.

| mesh | CPU frustum | GPU frustum | network (seed 1337) |
|---|---|---|---|
| T100k_1 | 7.07 / 9.86 / 10.35 | 9.75 / 11.88 / 12.24 | 89.19 / 112.96 / 115.70 |

## Per mesh: what the network keeps (reported, never gated; per seed, of what was drawn)

| mesh | frustum keeps | oracle keeps | network keeps | holes: share of visible groups dropped | holes: groups per pose | constant list keeps (holes) | parameters |
|---|---:|---:|---|---|---|---|---:|
| T100k_1 | 48.4 % | 14.3 % | 36.6 % | 0.078 % | 0.16 | 46.9 % (0.034 %) | 206136 |

## Network size ladder (first seed, expected keep list on the held-out poses; reported). Gated size: 128-128

| mesh | size | parameters | keeps | holes |
|---|---|---:|---:|---:|
| T100k_1 | 16-16 | 25256 | 41.2 % | 0.217 % |

## What this does not say

- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the network is trained on those shells only.
- Holes are reported, not gated (owner): a hole is a light-visible group the network drops, so a shadow would be missing there. Read the holes columns beside any PASS.
- The CPU frustum baseline is a flat loop over group boxes; an engine with a box hierarchy would make it cheaper. The GPU frustum baseline is the second gate for that reason.
- Each timed slot repeats one light pose 64 times; the GPU work does not depend on the pose, but caches are hot.
- The pass is timed alone: one light, the same buffers bound, no other GL state between passes. The network's buffers are bound before the slot, as an engine with one network would keep them bound.
- GPU time and CPU hand-off time overlap in wall time; their sum is the same formula for every arm.
- Quick runs time one real tier mesh (T100k_1), one seed, 3 timed rounds, and are never a verdict.

## Unearned check

- T100k: the constant keep list (1.8793) is at least as fast as the network (7.1248)
