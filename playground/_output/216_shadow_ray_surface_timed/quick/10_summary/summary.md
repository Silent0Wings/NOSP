# Idea 216, shadow rays with the learned surface from the light's side (quick run)

Gate option A (owner, decision 345): faster than plain any-hit shadow rays on at least 4 of 5 statues. Wrongly shadowed lit points are reported only. Decision 347 (changed after quick numbers were seen): the frame is filled and the timed unit is one frame of 3 lights with one scoring pass.

Gate reading: not judged (quick)

Limits, stated first: point lights inside the trained distance range only (3 to 12 bounding radii); one statue per run, self-shadowing only; a light closer than 3 radii gets no saving.

Scoring pass of the surface arm: vertex. Renderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3).

## Per statue, the gated set (on_range, filled frame), over the model seeds

The largest median and the largest upper end over the seeds, each on its own; the wrong-shadow columns are of the seed with the largest median.

| statue | seeds | surface / any_hit per frame (largest median) | largest upper end of 95 % range | lit points wrongly shadowed | of the declared points | facing points that skipped the walk | median rays per light |
|---|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 1 | 0.8893 (seed 1337) | 0.9517 (seed 1337) | 0.64 % | 2.10 % | 19.49 % | 238204 |
| dragon_res1 | 1 | 0.9126 (seed 1337) | 0.9889 (seed 1337) | 0.44 % | 3.05 % | 11.15 % | 237816 |

The filled frame, per statue (the zoom is fitted from a ray count, untimed; the frame is 1 / zoom of the bounding sphere's height):

- armadillo: zoom 1.726, median 238204 rays per gated light, 17.5 % of the statue's picture cut off (median view)
- dragon_res1: zoom 1.000, median 237816 rays per gated light, 0.0 % of the statue's picture cut off (median view)

## Every arm against any_hit, per frame (reported; time ratio first, wrong answers beside it)

Light set on_range:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9979 | 0.9939 to 0.9988 | 0.9973 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.8893 | 0.6942 to 0.9517 | 0.9004 | 0.64 % | 0.00 % | 3.12 % |
| armadillo | 1337 | surface_per_light | 0.9340 | 0.7352 to 1.0083 | 0.9425 | 0.64 % | 0.00 % | 3.12 % |
| armadillo | 1337 | surface_static | 0.8559 | 0.6669 to 0.9074 | 0.8515 | 0.64 % | 0.00 % | 3.12 % |
| armadillo | 1337 | best_possible | 0.7504 | 0.5631 to 0.8960 | 0.7526 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.7059 | 0.5230 to 0.7924 | 0.7128 | 4.55 % | 0.00 % | 33.90 % |
| armadillo | 1337 | shadow_map_1024 | 0.1958 | 0.1453 to 0.2295 | 0.2505 | 2.95 % | 1.24 % | 13.39 % |
| armadillo | 1337 | shadow_map_2048 | 0.2610 | 0.1902 to 0.2976 | 0.3151 | 1.00 % | 0.76 % | 5.41 % |
| armadillo | 1337 | shadow_map_4096 | 0.5186 | 0.3706 to 0.6213 | 0.5655 | 0.33 % | 0.45 % | 1.63 % |
| dragon_res1 | 1337 | any_hit_b | 1.0002 | 0.9900 to 1.0041 | 0.9953 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 0.9126 | 0.7529 to 0.9889 | 0.9245 | 0.44 % | 0.00 % | 4.24 % |
| dragon_res1 | 1337 | surface_per_light | 0.9775 | 0.8168 to 1.0566 | 0.9867 | 0.44 % | 0.00 % | 4.24 % |
| dragon_res1 | 1337 | surface_static | 0.8690 | 0.7062 to 0.9409 | 0.8694 | 0.44 % | 0.00 % | 4.24 % |
| dragon_res1 | 1337 | best_possible | 0.7401 | 0.5832 to 0.8571 | 0.7417 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 0.6572 | 0.5272 to 0.7921 | 0.6605 | 5.06 % | 0.00 % | 46.02 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2375 | 0.2160 to 0.2866 | 0.2751 | 1.90 % | 0.93 % | 25.75 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.2778 | 0.2567 to 0.3435 | 0.3180 | 0.63 % | 0.52 % | 14.16 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.4333 | 0.3952 to 0.5198 | 0.4748 | 0.22 % | 0.29 % | 5.15 % |

Light set between:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9961 | 0.9922 to 1.0023 | 0.9978 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.8679 | 0.7490 to 0.9753 | 0.8861 | 3.78 % | 0.00 % | 18.85 % |
| armadillo | 1337 | surface_per_light | 0.9335 | 0.7797 to 1.0457 | 0.9528 | 3.78 % | 0.00 % | 18.85 % |
| armadillo | 1337 | surface_static | 0.8302 | 0.7266 to 0.9202 | 0.8347 | 3.78 % | 0.00 % | 18.85 % |
| armadillo | 1337 | best_possible | 0.7656 | 0.6591 to 0.8564 | 0.7698 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.6937 | 0.5840 to 0.8206 | 0.6992 | 5.15 % | 0.00 % | 38.22 % |
| armadillo | 1337 | shadow_map_1024 | 0.2079 | 0.1319 to 0.2976 | 0.2646 | 2.20 % | 1.18 % | 11.54 % |
| armadillo | 1337 | shadow_map_2048 | 0.2772 | 0.1672 to 0.4097 | 0.3240 | 0.73 % | 0.73 % | 4.38 % |
| armadillo | 1337 | shadow_map_4096 | 0.5678 | 0.3171 to 0.8786 | 0.6284 | 0.25 % | 0.44 % | 1.49 % |
| dragon_res1 | 1337 | any_hit_b | 0.9976 | 0.9909 to 1.0024 | 0.9970 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 0.8833 | 0.7446 to 0.9213 | 0.8930 | 3.33 % | 0.00 % | 23.26 % |
| dragon_res1 | 1337 | surface_per_light | 0.9571 | 0.8090 to 1.0184 | 0.9663 | 3.33 % | 0.00 % | 23.26 % |
| dragon_res1 | 1337 | surface_static | 0.8287 | 0.7079 to 0.8728 | 0.8358 | 3.33 % | 0.00 % | 23.26 % |
| dragon_res1 | 1337 | best_possible | 0.6471 | 0.5504 to 0.7712 | 0.6515 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 0.5666 | 0.4975 to 0.6945 | 0.5715 | 6.04 % | 0.00 % | 59.78 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2470 | 0.2179 to 0.3221 | 0.2762 | 2.32 % | 0.64 % | 17.67 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.3005 | 0.2577 to 0.3810 | 0.3264 | 0.78 % | 0.35 % | 10.95 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.4871 | 0.3794 to 0.6202 | 0.5177 | 0.26 % | 0.21 % | 3.18 % |

Light set outside:

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) | worst light, wrongly shadowed |
|---|---:|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9988 | 0.9929 to 1.0020 | 0.9977 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 1.0049 | 1.0009 to 1.0106 | 1.0090 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface_per_light | 1.0001 | 0.9986 to 1.0088 | 1.0014 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | surface_static | 1.0048 | 1.0007 to 1.0077 | 1.0034 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | best_possible | 0.8094 | 0.6306 to 0.8330 | 0.8103 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.9989 | 0.9957 to 1.0050 | 1.0001 | 0.00 % | 0.00 % | 0.00 % |
| armadillo | 1337 | shadow_map_1024 | 0.1878 | 0.1405 to 0.2486 | 0.2333 | 2.05 % | 1.60 % | 12.69 % |
| armadillo | 1337 | shadow_map_2048 | 0.2523 | 0.1807 to 0.3243 | 0.2970 | 0.71 % | 0.97 % | 3.78 % |
| armadillo | 1337 | shadow_map_4096 | 0.4785 | 0.3307 to 0.6476 | 0.5276 | 0.25 % | 0.63 % | 1.18 % |
| dragon_res1 | 1337 | any_hit_b | 0.9997 | 0.9964 to 1.0024 | 0.9981 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface | 1.0037 | 0.9999 to 1.0056 | 1.0032 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface_per_light | 1.0044 | 1.0020 to 1.0074 | 1.0070 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | surface_static | 0.9988 | 0.9966 to 1.0067 | 1.0010 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | best_possible | 0.7629 | 0.6197 to 0.7869 | 0.7632 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | stored_mask | 1.0032 | 0.9992 to 1.0046 | 1.0025 | 0.00 % | 0.00 % | 0.00 % |
| dragon_res1 | 1337 | shadow_map_1024 | 0.2645 | 0.2009 to 0.3102 | 0.3001 | 2.69 % | 1.05 % | 15.28 % |
| dragon_res1 | 1337 | shadow_map_2048 | 0.3034 | 0.2255 to 0.3504 | 0.3418 | 0.89 % | 0.60 % | 6.07 % |
| dragon_res1 | 1337 | shadow_map_4096 | 0.4684 | 0.3503 to 0.5495 | 0.5109 | 0.32 % | 0.34 % | 4.16 % |

## The far camera (6 radii, 45 degrees), reported only: the first version's load, first model seed

| statue | seed | arm | time ratio on_range (median) | 95 % range | ratio on wall time |
|---|---:|---|---:|---|---:|
| armadillo | 1337 | any_hit_b | 1.0012 | 0.9976 to 1.0034 | 0.9977 |
| armadillo | 1337 | surface | 0.9637 | 0.8873 to 1.0443 | 0.9891 |
| armadillo | 1337 | surface_per_light | 1.1012 | 0.9952 to 1.1937 | 1.1282 |
| armadillo | 1337 | surface_static | 0.8640 | 0.8185 to 0.9661 | 0.8691 |
| armadillo | 1337 | best_possible | 0.8169 | 0.6896 to 0.9022 | 0.8208 |
| armadillo | 1337 | stored_mask | 0.7586 | 0.6796 to 0.9120 | 0.7727 |
| armadillo | 1337 | shadow_map_1024 | 0.3469 | 0.2959 to 0.4194 | 0.4633 |
| armadillo | 1337 | shadow_map_2048 | 0.4835 | 0.4154 to 0.5768 | 0.6100 |
| armadillo | 1337 | shadow_map_4096 | 1.1552 | 0.9785 to 1.3240 | 1.2546 |
| dragon_res1 | 1337 | any_hit_b | 1.0013 | 1.0000 to 1.0035 | 1.0013 |
| dragon_res1 | 1337 | surface | 0.9796 | 0.8771 to 1.0390 | 0.9977 |
| dragon_res1 | 1337 | surface_per_light | 1.1214 | 1.0121 to 1.1761 | 1.1359 |
| dragon_res1 | 1337 | surface_static | 0.8979 | 0.7907 to 0.9653 | 0.8984 |
| dragon_res1 | 1337 | best_possible | 0.7650 | 0.6474 to 0.8731 | 0.7745 |
| dragon_res1 | 1337 | stored_mask | 0.7182 | 0.5855 to 0.8032 | 0.7261 |
| dragon_res1 | 1337 | shadow_map_1024 | 0.3728 | 0.3454 to 0.4148 | 0.4291 |
| dragon_res1 | 1337 | shadow_map_2048 | 0.4346 | 0.4179 to 0.4995 | 0.4932 |
| dragon_res1 | 1337 | shadow_map_4096 | 0.7111 | 0.6688 to 0.8786 | 0.7865 |

## Time against the ray count, on_range frames (a flat pass shows as a large fixed share)

| statue | seed | arm | microseconds per 1000 rays | fixed microseconds | fixed share of the median frame | r2 |
|---|---:|---|---:|---:|---:|---:|
| armadillo | 1337 | any_hit | 2.258 | 589.7 | 30.4 % | 0.589 |
| armadillo | 1337 | surface | 1.444 | 786.2 | 44.1 % | 0.769 |
| armadillo | 1337 | shadow_map_2048 | 0.122 | 431.7 | 81.7 % | 0.776 |
| dragon_res1 | 1337 | any_hit | 2.007 | 1625.0 | 55.7 % | 0.432 |
| dragon_res1 | 1337 | surface | 2.745 | 825.1 | 35.2 % | 0.690 |
| dragon_res1 | 1337 | shadow_map_2048 | 0.197 | 697.7 | 86.4 % | 0.613 |

## Time by part, on_range (median per frame, microseconds; share of the arm's frame)

For a ray arm: host step, scoring passes, shadow dispatches. For a shadow map: host step, depth passes, compare passes.

| statue | seed | arm | host | prepare passes | answer passes | total | part that costs most against any_hit |
|---|---:|---|---:|---:|---:|---:|---|
| armadillo | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 1937.9 (100.0 %) | 1938.5 | none |
| armadillo | 1337 | any_hit_b | 0.5 (0.0 %) | 0.0 (0.0 %) | 1931.8 (100.0 %) | 1932.3 | none |
| armadillo | 1337 | surface | 11.6 (0.6 %) | 55.3 (3.1 %) | 1722.4 (96.3 %) | 1789.2 | gpu_score_us |
| armadillo | 1337 | surface_per_light | 11.8 (0.6 %) | 152.1 (8.0 %) | 1733.1 (91.4 %) | 1897.0 | gpu_score_us |
| armadillo | 1337 | surface_static | 0.6 (0.0 %) | 0.0 (0.0 %) | 1729.5 (100.0 %) | 1730.1 | none |
| armadillo | 1337 | best_possible | 0.6 (0.0 %) | 0.0 (0.0 %) | 1634.8 (100.0 %) | 1635.4 | none |
| armadillo | 1337 | stored_mask | 0.6 (0.0 %) | 0.0 (0.0 %) | 1436.7 (100.0 %) | 1437.3 | none |
| armadillo | 1337 | shadow_map_1024 | 1.4 (0.3 %) | 280.6 (72.1 %) | 107.0 (27.5 %) | 388.9 | gpu_score_us |
| armadillo | 1337 | shadow_map_2048 | 1.8 (0.3 %) | 394.8 (76.8 %) | 117.8 (22.9 %) | 514.3 | gpu_score_us |
| armadillo | 1337 | shadow_map_4096 | 1.1 (0.1 %) | 895.0 (87.0 %) | 133.1 (12.9 %) | 1029.2 | gpu_score_us |
| dragon_res1 | 1337 | any_hit | 0.6 (0.0 %) | 0.0 (0.0 %) | 2913.3 (100.0 %) | 2913.9 | none |
| dragon_res1 | 1337 | any_hit_b | 0.6 (0.0 %) | 0.0 (0.0 %) | 2912.3 (100.0 %) | 2912.9 | cpu_us |
| dragon_res1 | 1337 | surface | 15.8 (0.7 %) | 97.3 (4.2 %) | 2208.8 (95.1 %) | 2321.8 | gpu_score_us |
| dragon_res1 | 1337 | surface_per_light | 14.4 (0.6 %) | 291.8 (11.6 %) | 2203.6 (87.8 %) | 2509.9 | gpu_score_us |
| dragon_res1 | 1337 | surface_static | 0.8 (0.0 %) | 0.0 (0.0 %) | 2223.6 (100.0 %) | 2224.4 | cpu_us |
| dragon_res1 | 1337 | best_possible | 0.8 (0.0 %) | 0.0 (0.0 %) | 1891.8 (100.0 %) | 1892.6 | cpu_us |
| dragon_res1 | 1337 | stored_mask | 0.8 (0.0 %) | 0.0 (0.0 %) | 1723.4 (100.0 %) | 1724.2 | cpu_us |
| dragon_res1 | 1337 | shadow_map_1024 | 2.3 (0.3 %) | 566.8 (86.1 %) | 89.1 (13.5 %) | 658.2 | gpu_score_us |
| dragon_res1 | 1337 | shadow_map_2048 | 2.4 (0.3 %) | 686.1 (86.6 %) | 103.9 (13.1 %) | 792.4 | gpu_score_us |
| dragon_res1 | 1337 | shadow_map_4096 | 2.1 (0.2 %) | 1114.1 (89.5 %) | 128.5 (10.3 %) | 1244.7 | gpu_score_us |

Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; below 1 the scoring pays for itself):

- armadillo|1337: 0.307
- dragon_res1|1337: 0.160

A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):

- armadillo|1337: ratio 0.99787, half-width 0.00243, clean
- dragon_res1|1337: ratio 1.00024, half-width 0.00705, NOT clean

Gated lights against idea 183's eyes on the same distance shell (smallest and median angle, degrees):

- armadillo: training eyes 0.67 / 2.58, held eyes 5.85 / 14.17 (18 lights)
- dragon_res1: training eyes 1.01 / 3.48, held eyes 3.72 / 11.34 (18 lights)

Checks before timing (the verify stage):

- armadillo: 14279946 rays, GPU answers equal the CPU walk; on idea 197's lights 8.68 % of weighted tests skipped, not compared (quick run); 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once
- dragon_res1: 9803391 rays, GPU answers equal the CPU walk; on idea 197's lights 31.76 % of weighted tests skipped, not compared (quick run); 0 rays with other test counts than the CPU walk; 0 cells scored in a step unlike scored once

The scoring pass in its builds, the scoring on the CPU beside the GPU, and the host maths in two parts: see the profile stage (profile_shares.json). Screenshots: the shots stage; read them before accepting a result.

