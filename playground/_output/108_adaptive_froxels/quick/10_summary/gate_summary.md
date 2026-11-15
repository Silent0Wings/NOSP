# 108_adaptive_froxels - gate summary (quick run)

Gate status: REDESIGNED 2026-11-13 (owner round 51, item 5; [ambigious] [need revision]). The owner reads the gate before the run (plan_adaptive_froxels.md section 2).

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights and fog volumes of seed 20261108 (the same for every mesh) and on idea 96's far cap views (the same for every arm), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query, per pass) with the learned per-region tile levels / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A learned map that is degenerate on any mesh and seed (the same map on every view, one level on every tile on every view, or no tile changed from the fixed grid on every view) ends the run INCOMPLETE, recorded BLOCKED, never a verdict. Per tier, a pooled A/A control (the fixed grid timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant-level and distance-rule arms, the image error against a 320 x 180 x 64 reference grid, the froxel count per view and the classifier's held-out accuracy are reported only.

Gate REDESIGNED 2026-11-13 by the main session (owner round 51, item 5; [ambigious] [need revision]); the owner reads it before the run (plan_adaptive_froxels.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_fixed < 1 and ci_upper_vs_fixed < 1: 1/1 pass). PASS unearned: an ablation is at least as fast in quick:constant, quick:distance.

| tier | meshes | learned / fixed (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| quick | 1 | 0.7994 | 0.7966 | 0.8022 | 0.9982 | 0.349 % | pass |

## Ablations (reported, never gated): pooled ratio to the fixed grid

| tier | constant level | distance rule |
|---|---:|---:|
| quick | 0.7739 | 0.7737 |

## Label counts per shell (training rows, covered (view, region) pairs; never gated)

| mesh | shell distance | labels level 0 | level 1 | level 2 |
|---|---:|---:|---:|---:|
| quick_pair | 6.799 | 10806 | 842 | 0 |
| quick_pair | 13.598 | 221 | 2726 | 29 |
| quick_pair | 27.196 | 26 | 2645 | 209 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | worst-seed ratio | fixed froxels | learned froxels (learned_seed1337) | image error fixed | image error learned (learned_seed1337) | covered-tile froxel ratio (learned_seed1337, proxy) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| quick_pair | quick | 1160 | 0.7994 | 921600 | 261888 | 0.00180 | 0.00298 | 0.964 |

## What this does not say

- The scene (lights, fog, camera paths of the poses) is synthetic and seeded; a real game's content would change the numbers.
- The froxel pass does not read the mesh's geometry: the mesh enters through the rig centre, the unit radius, the region tree and the poses (plan section 4).
- The network reads only the camera position (plan section 4).
- The real test is the constant comparison (the constant arm uses the same tile mapping). The covered-tile froxel ratio is a froxel-count proxy, reported only; it is not a timing and not gated.
- The pass is timed hot, one view repeated, a floor on a real frame's cost (as idea 97 notes).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
