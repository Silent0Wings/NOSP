# 124_occlusion_visible_part_lod - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per idea 79 group (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 dropped) / that with the per-group distance rule (level by the camera's distance to the group's box, thresholds fitted on the training views), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed: one level for every group on more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of group-views). PSNR and holes per view are reported only.

Gate DECLARED 2026-11-14 by the owner (plan_occlusion_visible_part_lod.md section 2; proposed 2026-11-13).

Decision: FAIL, 1/3 tiers pass (every tier must satisfy median_ratio_vs_distance < 1 and ci_upper_vs_distance < 1: 1/3 pass).

| tier | meshes | learned / distance (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.8071 | 0.7640 | 0.8649 | 1.0000 | 0.035 % | pass |
| T250k | 3 | 1.0065 | 0.9993 | 1.0326 | 1.0003 | 0.071 % | fail |
| T500k | 3 | 1.0948 | 1.0883 | 1.1014 | 1.0002 | 0.044 % | fail |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). 512 draws per timer query, order seed 20261320; views below 40.0 dB PSNR count at the full mesh's time for that arm.

## Per tier, reported with the gate

| tier | distance / full | learned_seed1337 / full | learned_seed2024 / full | learned_seed7 / full | constant / full | distance A/A |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 0.6210 | 0.4914 | 0.5012 | 0.4849 | 0.8059 | 1.0000 |
| T250k | 0.6974 | 0.6909 | 0.6999 | 0.7020 | 0.7838 | 1.0003 |
| T500k | 0.6332 | 0.7476 | 0.7673 | 0.7324 | 0.8802 | 1.0002 |

## Learned (worst seed) over the constant map (reported; a PASS is unearned when this is at least 1)

| tier | learned / constant | CI upper |
|---|---:|---:|
| T100k | 0.6219 | 0.6671 |
| T250k | 0.8956 | 0.9170 |
| T500k | 0.8723 | 0.8728 |

## Per mesh (reported, never gated)

| mesh | tier | triangles | cap views | PSNR mean, distance (dB) | PSNR mean, learned (dB) | PSNR min, learned (dB) | views floored, learned (share) | holes, learned (pooled / worst view) | worst-seed ratio | full-mesh arms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k_3 | T100k | 86431 | 216 | 56.29 | 54.60 | 31.02 | 6.2 % | 0.0464 / 0.1447 | 0.6538 | none |
| T100k_1 | T100k | 92507 | 216 | 46.43 | 45.38 | 30.95 | 21.9 % | 0.0444 / 0.0998 | 0.8071 | none |
| T100k_2 | T100k | 120414 | 216 | 521.13 | 33.49 | 21.72 | 78.2 % | 0.0766 / 0.1765 | 1.0686 | none |
| T250k_3 | T250k | 202027 | 216 | 363.98 | 39.40 | 29.43 | 51.4 % | 0.0500 / 0.2596 | 1.0062 | none |
| T250k_2 | T250k | 208739 | 216 | 364.94 | 38.67 | 24.36 | 54.3 % | 0.0704 / 0.2971 | 1.0065 | none |
| T250k_1 | T250k | 210815 | 216 | 363.39 | 34.79 | 24.22 | 71.3 % | 0.0668 / 0.1866 | 1.1207 | none |
| T500k_3 | T500k | 402375 | 216 | 362.76 | 35.78 | 20.21 | 65.0 % | 0.0745 / 0.2488 | 1.2119 | none |
| T500k_1 | T500k | 403068 | 216 | 202.91 | 40.33 | 29.97 | 50.0 % | 0.0539 / 0.1472 | 1.0656 | none |
| T500k_2 | T500k | 439678 | 216 | 362.16 | 36.25 | 27.58 | 66.7 % | 0.0583 / 0.2062 | 1.0948 | none |

## Level shares (reported, never gated)

Training labels are shares over the training poses; the arms are shares over the cap views.

| mesh | arm | level 0 | level 1 | level 2 | level 3 |
|---|---|---:|---:|---:|---:|
| T100k_3 | training labels | 0.000 | 0.071 | 0.036 | 0.893 |
| T100k_3 | distance | 0.000 | 0.338 | 0.662 | 0.000 |
| T100k_3 | constant | 0.000 | 0.000 | 0.147 | 0.853 |
| T100k_3 | learned_seed1337 | 0.000 | 0.091 | 0.073 | 0.835 |
| T100k_3 | learned_seed2024 | 0.000 | 0.095 | 0.075 | 0.831 |
| T100k_3 | learned_seed7 | 0.000 | 0.096 | 0.076 | 0.829 |
| T100k_1 | training labels | 0.000 | 0.143 | 0.030 | 0.827 |
| T100k_1 | distance | 0.000 | 0.616 | 0.383 | 0.000 |
| T100k_1 | constant | 0.000 | 0.006 | 0.271 | 0.723 |
| T100k_1 | learned_seed1337 | 0.000 | 0.257 | 0.104 | 0.639 |
| T100k_1 | learned_seed2024 | 0.000 | 0.261 | 0.101 | 0.638 |
| T100k_1 | learned_seed7 | 0.000 | 0.248 | 0.088 | 0.664 |
| T100k_2 | training labels | 0.042 | 0.212 | 0.073 | 0.672 |
| T100k_2 | distance | 0.533 | 0.134 | 0.333 | 0.000 |
| T100k_2 | constant | 0.000 | 0.003 | 0.712 | 0.285 |
| T100k_2 | learned_seed1337 | 0.085 | 0.206 | 0.166 | 0.542 |
| T100k_2 | learned_seed2024 | 0.090 | 0.205 | 0.170 | 0.535 |
| T100k_2 | learned_seed7 | 0.088 | 0.204 | 0.169 | 0.539 |
| T250k_3 | training labels | 0.003 | 0.177 | 0.070 | 0.750 |
| T250k_3 | distance | 0.346 | 0.292 | 0.362 | 0.000 |
| T250k_3 | constant | 0.000 | 0.000 | 0.430 | 0.570 |
| T250k_3 | learned_seed1337 | 0.009 | 0.252 | 0.173 | 0.566 |
| T250k_3 | learned_seed2024 | 0.010 | 0.247 | 0.174 | 0.569 |
| T250k_3 | learned_seed7 | 0.009 | 0.249 | 0.171 | 0.571 |
| T250k_2 | training labels | 0.006 | 0.170 | 0.064 | 0.759 |
| T250k_2 | distance | 0.475 | 0.046 | 0.479 | 0.000 |
| T250k_2 | constant | 0.000 | 0.000 | 0.478 | 0.522 |
| T250k_2 | learned_seed1337 | 0.015 | 0.240 | 0.132 | 0.612 |
| T250k_2 | learned_seed2024 | 0.015 | 0.241 | 0.129 | 0.614 |
| T250k_2 | learned_seed7 | 0.014 | 0.236 | 0.129 | 0.620 |
| T250k_1 | training labels | 0.021 | 0.200 | 0.055 | 0.724 |
| T250k_1 | distance | 0.458 | 0.195 | 0.347 | 0.000 |
| T250k_1 | constant | 0.000 | 0.000 | 0.599 | 0.401 |
| T250k_1 | learned_seed1337 | 0.053 | 0.209 | 0.158 | 0.579 |
| T250k_1 | learned_seed2024 | 0.052 | 0.203 | 0.157 | 0.588 |
| T250k_1 | learned_seed7 | 0.053 | 0.205 | 0.161 | 0.581 |
| T500k_3 | training labels | 0.003 | 0.135 | 0.036 | 0.825 |
| T500k_3 | distance | 0.360 | 0.202 | 0.438 | 0.000 |
| T500k_3 | constant | 0.000 | 0.001 | 0.316 | 0.683 |
| T500k_3 | learned_seed1337 | 0.008 | 0.193 | 0.095 | 0.704 |
| T500k_3 | learned_seed2024 | 0.008 | 0.193 | 0.095 | 0.704 |
| T500k_3 | learned_seed7 | 0.008 | 0.194 | 0.093 | 0.705 |
| T500k_1 | training labels | 0.001 | 0.128 | 0.036 | 0.834 |
| T500k_1 | distance | 0.267 | 0.362 | 0.371 | 0.000 |
| T500k_1 | constant | 0.000 | 0.000 | 0.268 | 0.732 |
| T500k_1 | learned_seed1337 | 0.004 | 0.264 | 0.104 | 0.628 |
| T500k_1 | learned_seed2024 | 0.004 | 0.269 | 0.103 | 0.625 |
| T500k_1 | learned_seed7 | 0.004 | 0.267 | 0.104 | 0.625 |
| T500k_2 | training labels | 0.015 | 0.142 | 0.050 | 0.793 |
| T500k_2 | distance | 0.452 | 0.212 | 0.337 | 0.000 |
| T500k_2 | constant | 0.000 | 0.001 | 0.336 | 0.663 |
| T500k_2 | learned_seed1337 | 0.057 | 0.204 | 0.145 | 0.595 |
| T500k_2 | learned_seed2024 | 0.058 | 0.208 | 0.148 | 0.586 |
| T500k_2 | learned_seed7 | 0.055 | 0.203 | 0.144 | 0.598 |

## What this does not say

- The draw is timed hot: one view 512 times back to back, every mesh uploaded once; the level meshes are built before the timing, so the level choice itself is not timed in the gate (the network's inference is reported in the levels stage).
- One draw per frame per mesh. The GPU rows are one laptop's (RTX 3080 Laptop).
- PSNR and holes are measured against the full-detail render of the same view; holes are never gated.
- Estimated draw time 5.60 h against a 6 h limit (scaled from idea 102).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
