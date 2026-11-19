# 108_adaptive_froxels - gate summary (full run)

Gate status: REDESIGNED 2026-11-13 (owner round 51, item 5; [ambigious] [need revision]). The owner reads the gate before the run (plan_adaptive_froxels.md section 2).

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic lights and fog volumes of seed 20261108 (the same for every mesh) and on idea 96's far cap views (the same for every arm), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over whole directions of the GPU time on the RTX 3080 of the froxel fog pass (light injection and integration, N = 64 passes per timer query, per pass) with the learned per-region tile levels / the same pass on the fixed uniform froxel grid of 160 x 90 x 64 (the usual engine technique) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A learned map that is degenerate on any mesh and seed (the same map on every view, one level on every tile on every view, or no tile changed from the fixed grid on every view) ends the run INCOMPLETE, recorded BLOCKED, never a verdict. Per tier, a pooled A/A control (the fixed grid timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant-level and distance-rule arms, the image error against a 320 x 180 x 64 reference grid, the froxel count per view and the classifier's held-out accuracy are reported only.

Gate REDESIGNED 2026-11-13 by the main session (owner round 51, item 5; [ambigious] [need revision]); the owner reads it before the run (plan_adaptive_froxels.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_fixed < 1 and ci_upper_vs_fixed < 1: 3/3 pass). PASS unearned: an ablation is at least as fast in T100k:constant, T100k:distance, T250k:constant, T250k:distance, T500k:constant, T500k:distance.

| tier | meshes | learned / fixed (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.7967 | 0.7949 | 0.7982 | 0.9981 | 0.168 % | pass |
| T250k | 3 | 0.7984 | 0.7967 | 0.8001 | 0.9999 | 0.181 % | pass |
| T500k | 3 | 0.7997 | 0.7983 | 0.8017 | 0.9987 | 0.174 % | pass |

## Ablations (reported, never gated): pooled ratio to the fixed grid

| tier | constant level | distance rule |
|---|---:|---:|
| T100k | 0.7717 | 0.7720 |
| T250k | 0.7726 | 0.7726 |
| T500k | 0.7736 | 0.7736 |

## Label counts per shell (training rows, covered (view, region) pairs; never gated)

| mesh | shell distance | labels level 0 | level 1 | level 2 |
|---|---:|---:|---:|---:|
| T100k_3 | 7.943 | 11024 | 752 | 0 |
| T100k_3 | 15.886 | 176 | 2780 | 20 |
| T100k_3 | 31.773 | 15 | 2696 | 169 |
| T100k_1 | 7.587 | 10790 | 796 | 0 |
| T100k_1 | 15.174 | 152 | 2786 | 38 |
| T100k_1 | 30.348 | 23 | 2651 | 206 |
| T100k_2 | 7.942 | 11221 | 545 | 0 |
| T100k_2 | 15.883 | 207 | 2751 | 18 |
| T100k_2 | 31.766 | 30 | 2701 | 149 |
| T250k_3 | 15.760 | 11174 | 574 | 0 |
| T250k_3 | 31.520 | 171 | 2798 | 7 |
| T250k_3 | 63.041 | 15 | 2714 | 151 |
| T250k_2 | 12.633 | 11184 | 589 | 0 |
| T250k_2 | 25.265 | 161 | 2799 | 16 |
| T250k_2 | 50.531 | 14 | 2691 | 175 |
| T250k_1 | 8.596 | 11253 | 480 | 0 |
| T250k_1 | 17.192 | 223 | 2738 | 15 |
| T250k_1 | 34.384 | 23 | 2691 | 166 |
| T500k_3 | 18.014 | 11104 | 655 | 0 |
| T500k_3 | 36.029 | 151 | 2807 | 18 |
| T500k_3 | 72.058 | 16 | 2700 | 164 |
| T500k_1 | 16.385 | 11177 | 595 | 0 |
| T500k_1 | 32.771 | 187 | 2771 | 18 |
| T500k_1 | 65.541 | 20 | 2689 | 171 |
| T500k_2 | 18.520 | 11031 | 637 | 0 |
| T500k_2 | 37.040 | 165 | 2784 | 27 |
| T500k_2 | 74.079 | 23 | 2681 | 176 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | worst-seed ratio | fixed froxels | learned froxels (learned_seed1337) | image error fixed | image error learned (learned_seed1337) | covered-tile froxel ratio (learned_seed1337, proxy) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | 0.7938 | 921600 | 258816 | 0.00180 | 0.00302 | 0.795 |
| T100k_1 | T100k | 92507 | 0.7967 | 921600 | 264192 | 0.00180 | 0.00295 | 0.878 |
| T100k_2 | T100k | 120414 | 0.7981 | 921600 | 262656 | 0.00180 | 0.00298 | 0.866 |
| T250k_3 | T250k | 202027 | 0.7984 | 921600 | 265472 | 0.00180 | 0.00293 | 0.872 |
| T250k_2 | T250k | 208739 | 0.7996 | 921600 | 266368 | 0.00180 | 0.00292 | 0.846 |
| T250k_1 | T250k | 210815 | 0.7964 | 921600 | 261376 | 0.00180 | 0.00297 | 0.839 |
| T500k_3 | T500k | 402375 | 0.7997 | 921600 | 266112 | 0.00180 | 0.00292 | 0.860 |
| T500k_1 | T500k | 403068 | 0.8025 | 921600 | 266240 | 0.00180 | 0.00292 | 0.864 |
| T500k_2 | T500k | 439678 | 0.7994 | 921600 | 270464 | 0.00180 | 0.00287 | 0.882 |

## What this does not say

- The scene (lights, fog, camera paths of the poses) is synthetic and seeded; a real game's content would change the numbers.
- The froxel pass does not read the mesh's geometry: the mesh enters through the rig centre, the unit radius, the region tree and the poses (plan section 4).
- The network reads only the camera position (plan section 4).
- The real test is the constant comparison (the constant arm uses the same tile mapping). The covered-tile froxel ratio is a froxel-count proxy, reported only; it is not a timing and not gated.
- The pass is timed hot, one view repeated, a floor on a real frame's cost (as idea 97 notes).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
