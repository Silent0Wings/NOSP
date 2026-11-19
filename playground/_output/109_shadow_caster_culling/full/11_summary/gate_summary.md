# 109_shadow_caster_culling - gate summary (full run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the held-out light poses (split_light_poses, seed 20261114, distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees, so the light frustum covers part of the mesh), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over light poses of the GPU time of the shadow-map pass drawing the learned kept mesh (its kept groups from the shadow-caster network at the light pose) / the same pass drawing the light-frustum culled mesh (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A run is BLOCKED, never a verdict, when on any mesh and seed the network keeps every group, keeps none, keeps the same groups on every view, keeps exactly the light-frustum groups, or when the light-frustum culling keeps more than 90 % on any shell of the groups. A PASS is unearned, and recorded with the PASS verdict kept, when a calibrated ablation (the constant or the distance rule, each calibrated inside the light frustum to the hole budget) is at least as fast as the network. Per tier, a pooled A/A control (two separate uploads of the full mesh, drawn in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The calibrated constant and distance ablations and the light-visible groups the network drops (holes) are reported only, never a reason to stop the run.

Gate REDESIGNED 2026-11-13 by the main session per owner round 51 item 5, tagged [ambigious] [need revision] for the owner (plan_shadow_caster_culling.md section 2).

Baseline guard limit: 90 % on every shell, loosened to shell 1.75 at 95 % (owner decision item 40e, round 51 item 9; the gate's ratio criterion and A/A control are unchanged).
Seeds of this run: 4242, 9001, 31337; seeds of the earlier BLOCKED run, kept as reported history: 1337, 2024, 7.

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_lightfrustum < 1 and ci_upper_vs_lightfrustum < 1: 0/3 pass).

| tier | meshes | net / light-frustum (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.3346 | 1.2448 | 1.3898 | 1.0000 | 0.022 % | fail |
| T250k | 3 | 0.9884 | 0.9574 | 1.0224 | 1.0001 | 0.011 % | fail |
| T500k | 3 | 1.1852 | 1.1315 | 1.2424 | 1.0001 | 0.013 % | fail |

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 draws per query. The ablations are calibrated to the hole budget on the calibration poses, then drawn with the same k on the held-out poses.

## Per tier, reported with the gate (never gated)

| tier | net / full GPU | light-frustum / full GPU | constant / light-frustum | distance / light-frustum | A/A |
|---|---:|---:|---:|---:|---:|
| T100k | 0.7293 | 0.5861 | 0.9776 | 0.9976 | 1.0000 |
| T250k | 0.6688 | 0.6759 | 0.9949 | 0.9999 | 1.0001 |
| T500k | 0.6846 | 0.6162 | 0.9626 | 0.9941 | 1.0001 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | full GPU ns per pass (mean) | light-frustum GPU ns (mean) | worst-seed ratio | baseline kept share | net kept share (seed 1) | held-out hole share (seed 1) | nodes tested (seed 1) | inference ms per pose (seed 1) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | 1060200.0 | 894464.2 | 0.7394 | 77.6 % | 31.1 % | 0.396 % | 1178.3 | 0.0052 |
| T100k_1 | T100k | 92507 | 1187347.7 | 617116.0 | 1.4033 | 48.4 % | 58.8 % | 0.078 % | 2160.6 | 0.0075 |
| T100k_2 | T100k | 120414 | 1619272.6 | 948984.2 | 1.3346 | 55.9 % | 76.3 % | 0.040 % | 3401.0 | 0.0070 |
| T250k_3 | T250k | 202027 | 2828816.0 | 2257812.2 | 0.8379 | 78.0 % | 55.3 % | 0.046 % | 4708.0 | 0.0133 |
| T250k_2 | T250k | 208739 | 2754352.0 | 1861560.4 | 0.9884 | 66.5 % | 63.4 % | 0.063 % | 5202.3 | 0.0206 |
| T250k_1 | T250k | 210815 | 2739271.6 | 1257927.9 | 1.5225 | 44.6 % | 68.7 % | 0.066 % | 5601.4 | 0.0157 |
| T500k_3 | T500k | 402375 | 5261428.1 | 3786511.9 | 0.7390 | 71.8 % | 50.8 % | 0.081 % | 8451.7 | 0.0274 |
| T500k_1 | T500k | 403068 | 5179100.5 | 3191468.3 | 1.1852 | 60.6 % | 72.1 % | 0.046 % | 10888.2 | 0.0269 |
| T500k_2 | T500k | 439678 | 5664851.7 | 2980568.2 | 1.3011 | 51.7 % | 59.6 % | 0.093 % | 10985.8 | 0.0279 |

## What this does not say

- The light poses are synthetic (split_light_poses), not the owner's real light paths.
- The shadow pass is timed hot: one light, the same mesh bound, no other GL state between passes.
- The labels are the texels of a 1024 x 1024 shadow map (a depth prepass and sample queries), not a ray grid.
- The holes (light-visible groups dropped by the network) are reported; holes never stop the run.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.


## Unearned check

- T100k: the constant ablation (0.9776) is at least as fast as the network (1.3346)
- T100k: the distance ablation (0.9976) is at least as fast as the network (1.3346)
- T500k: the constant ablation (0.9626) is at least as fast as the network (1.1852)
- T500k: the distance ablation (0.9941) is at least as fast as the network (1.1852)
