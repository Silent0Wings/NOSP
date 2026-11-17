# 121_occlusion_cell_mask_one_mesh - gate summary (full run)

gate: for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 (N = 512 repeated draws per timer query) of drawing the predicted cells of the one shared mesh (one glMultiDrawElements over the cells marked 1, the network's mask) / that of exact back-face culling at the camera point alone (idea 100's backface_point arm, drawn in the same rounds on the same views) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back; per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported; the run ends INCOMPLETE, recorded BLOCKED, when on any mesh and seed the pooled hole share on the cap views exceeds 10 x idea 100's hole budget, or more than 90 % of the views share one mask, keeps or drops everything, or equals the complement of the removable cells. The ratio to the full mesh, the resident GPU bytes of the masked arm against the full mesh (against 1.10 x, reported only), the copies, the cells arm, full over full_copy, the draw ranges, the inference time and the ablations are reported, never gated.

REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision]; not yet run (plan_occlusion_cell_mask_one_mesh.md section 2).

Decision: FAIL, 0/3 tiers pass (every tier must satisfy median_ratio_vs_backface < 1 and ci_upper_vs_backface < 1: 0/3 pass).

| tier | meshes | (masked draw) / (exact back-face culling), pooled, worst seed | CI lower | CI upper | A/A | A/A half-width | reported: masked / full | reported: full / full_copy | reported: memory worst (masked / full, 1.10 x) | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 1.0897 | 1.0850 | 1.0946 | 1.0000 | 0.010 % | 0.7661 | 0.9999 | 1.0070 (within) | fail |
| T250k | 3 | 1.1764 | 1.1637 | 1.1880 | 1.0001 | 0.015 % | 0.8121 | 0.9997 | 1.0070 (within) | fail |
| T500k | 3 | 1.1213 | 1.1011 | 1.1407 | 1.0001 | 0.023 % | 0.6909 | 1.0000 | 1.0069 (within) | fail |

CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). N = 512 draws per query, order seed 20261321.

## Per mesh (the gate's baseline, and the reported comparisons)

| mesh | tier | triangles | views timed / skipped | masked / backface_point (worst seed, gate) | masked / full (worst seed) | masked / copies (worst seed) | masked / cells (worst seed: mask effect) | cells / backface_point (worst seed: back-face effect) | full / full_copy (first-upload effect) | kept triangles per view: full, backface_point, masked, cells, copies (mean of seeds) | draw ranges per view: full, masked (mean of seeds) | bytes: full, masked, copies (mean of seeds) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| T100k_3 | T100k | 86431 | 108 / 0 | 0.7063 | 0.5021 | 1.0012 | 1.2082 | 0.5845 | 1.0000 | 86431, 52076, 36811, 28893, 36811 | 1.0, 68.7 | 1565208, 1576184, 75533628 |
| T100k_1 | T100k | 92507 | 108 / 0 | 1.2551 | 0.9995 | 0.9999 | 1.2560 | 0.9994 | 0.9999 | 92507, 59593, 90739, 58789, 90739 | 1.0, 21.2 | 1669428, 1681140, 177480124 |
| T100k_2 | T100k | 120414 | 108 / 0 | 1.0897 | 0.7661 | 0.9994 | 1.1338 | 0.9611 | 0.9996 | 120414, 67531, 79316, 64626, 79316 | 1.0, 94.2 | 2172264, 2187480, 159808424 |
| T250k_3 | T250k | 202027 | 108 / 0 | 1.1904 | 0.8121 | 1.0044 | 1.3317 | 0.8939 | 1.0000 | 202027, 107721, 155474, 96294, 155474 | 1.0, 210.0 | 3658920, 3684336, 316308056 |
| T250k_2 | T250k | 208739 | 108 / 0 | 1.1387 | 0.8193 | 1.0136 | 1.3224 | 0.8611 | 0.9996 | 208739, 119935, 164604, 103124, 164604 | 1.0, 224.5 | 3763380, 3789652, 329112712 |
| T250k_1 | T250k | 210815 | 108 / 0 | 1.1764 | 0.8092 | 1.0114 | 1.3228 | 0.8893 | 0.9997 | 210815, 116274, 159358, 103109, 159358 | 1.0, 237.7 | 3798972, 3825492, 319809620 |
| T500k_3 | T500k | 402375 | 108 / 0 | 0.9197 | 0.6706 | 1.0193 | 1.1682 | 0.7872 | 1.0001 | 402375, 258635, 241928, 195994, 241928 | 1.0, 328.2 | 7271448, 7321912, 488324908 |
| T500k_1 | T500k | 403068 | 108 / 0 | 1.1213 | 0.6909 | 1.0638 | 1.3972 | 0.8030 | 1.0000 | 403068, 232573, 276061, 186127, 276061 | 1.0, 497.3 | 7280676, 7331220, 569266960 |
| T500k_2 | T500k | 439678 | 108 / 0 | 1.1760 | 0.8085 | 1.0364 | 1.3275 | 0.8859 | 0.9999 | 439678, 265104, 339846, 233736, 339846 | 1.0, 524.2 | 7938024, 7993136, 688209660 |

## Mask, inference and holes per mesh and seed (reported, never gated, except the guards)

| mesh | seed | tau (idea 100's record) | tau recomputed | calibration poses | views kept | views empty | ONNX inference us per view (median) | cells drawn (share) | nodes tested (mean) | hole share (pooled / worst view) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | 1337 | 0.0022662 | 0.0022662 | 50 | 108 | 0 | 60.6 | 0.412 | 1166.4 | 0.00271 / 0.02500 |
| T100k_3 | 2024 | 0.00299433 | 0.00299433 | 58 | 108 | 0 | 61.4 | 0.409 | 1153.5 | 0.00235 / 0.02041 |
| T100k_3 | 7 | 0.000197768 | 0.000197768 | 51 | 108 | 0 | 61.6 | 0.469 | 1277.9 | 0.00054 / 0.01087 |
| T100k_1 | 1337 | 1.56462e-05 | 1.56462e-05 | 56 | 108 | 0 | 63.2 | 0.999 | 2926.2 | 0.00000 / 0.00000 |
| T100k_1 | 2024 | 2.10404e-05 | 2.10404e-05 | 58 | 108 | 0 | 63.3 | 0.994 | 2921.3 | 0.00000 / 0.00000 |
| T100k_1 | 7 | 9.80496e-05 | 9.80496e-05 | 51 | 108 | 0 | 62.9 | 0.948 | 2884.0 | 0.00019 / 0.00833 |
| T100k_2 | 1337 | 0.00855428 | 0.00855428 | 50 | 108 | 0 | 75.6 | 0.656 | 3219.1 | 0.00407 / 0.01601 |
| T100k_2 | 2024 | 0.00642663 | 0.00642663 | 58 | 108 | 0 | 76.1 | 0.650 | 3212.5 | 0.00520 / 0.01935 |
| T100k_2 | 7 | 0.00393224 | 0.00393224 | 51 | 108 | 0 | 75.1 | 0.676 | 3287.8 | 0.00290 / 0.01187 |
| T250k_3 | 1337 | 0.00303537 | 0.00303537 | 50 | 108 | 0 | 108.8 | 0.765 | 5643.9 | 0.00083 / 0.00688 |
| T250k_3 | 2024 | 0.00408864 | 0.00408864 | 58 | 108 | 0 | 109.5 | 0.760 | 5618.2 | 0.00087 / 0.00501 |
| T250k_3 | 7 | 0.00237399 | 0.00237399 | 51 | 108 | 0 | 109.2 | 0.787 | 5709.3 | 0.00072 / 0.00688 |
| T250k_2 | 1337 | 0.00528547 | 0.00528547 | 50 | 108 | 0 | 114.7 | 0.778 | 5830.6 | 0.00111 / 0.00575 |
| T250k_2 | 2024 | 0.00239724 | 0.00239724 | 58 | 108 | 0 | 113.9 | 0.808 | 5938.7 | 0.00088 / 0.00580 |
| T250k_2 | 7 | 0.00735888 | 0.00735888 | 51 | 108 | 0 | 111.9 | 0.780 | 5817.9 | 0.00102 / 0.00575 |
| T250k_1 | 1337 | 0.00793907 | 0.00793907 | 50 | 108 | 0 | 115.5 | 0.770 | 6051.9 | 0.00131 / 0.00581 |
| T250k_1 | 2024 | 0.00850183 | 0.00850183 | 58 | 108 | 0 | 114.9 | 0.754 | 5993.4 | 0.00123 / 0.00442 |
| T250k_1 | 7 | 0.00579199 | 0.00579199 | 51 | 108 | 0 | 113.0 | 0.739 | 5943.7 | 0.00140 / 0.00543 |
| T500k_3 | 1337 | 0.00751048 | 0.00751048 | 50 | 108 | 0 | 245.1 | 0.597 | 8388.4 | 0.00194 / 0.00765 |
| T500k_3 | 2024 | 0.00454727 | 0.00454727 | 58 | 108 | 0 | 262.6 | 0.610 | 8534.0 | 0.00134 / 0.00574 |
| T500k_3 | 7 | 0.00712761 | 0.00712761 | 51 | 108 | 0 | 252.7 | 0.595 | 8386.6 | 0.00179 / 0.00901 |
| T500k_1 | 1337 | 0.00202507 | 0.00202507 | 50 | 108 | 0 | 244.8 | 0.706 | 10793.0 | 0.00095 / 0.00504 |
| T500k_1 | 2024 | 0.00218609 | 0.00218609 | 58 | 108 | 0 | 246.0 | 0.705 | 10796.8 | 0.00109 / 0.00631 |
| T500k_1 | 7 | 0.00268748 | 0.00268748 | 51 | 108 | 0 | 270.0 | 0.647 | 10237.2 | 0.00179 / 0.00757 |
| T500k_2 | 1337 | 0.00252581 | 0.00252581 | 50 | 108 | 0 | 311.7 | 0.797 | 12485.4 | 0.00083 / 0.00476 |
| T500k_2 | 2024 | 0.00417972 | 0.00417972 | 58 | 108 | 0 | 482.6 | 0.764 | 12222.0 | 0.00127 / 0.00476 |
| T500k_2 | 7 | 0.0033232 | 0.0033232 | 51 | 108 | 0 | 320.9 | 0.755 | 12192.1 | 0.00118 / 0.00476 |

## Ablations, the network replaced (reported, never gated; first seed's calibration poses)

| mesh | distance rule: tau, cells drawn, holes | constant 0.5: tau, cells drawn, holes | network, mean of seeds: cells drawn |
|---|---|---|---:|
| T100k_3 | 0.108205, 1.000, 0.00018 | 0.5, 1.000, 0.00000 | 0.430 |
| T100k_1 | 0.107931, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.980 |
| T100k_2 | 0.108332, 1.000, 0.00004 | 0.5, 1.000, 0.00000 | 0.661 |
| T250k_3 | 0.108212, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.771 |
| T250k_2 | 0.108061, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.788 |
| T250k_1 | 0.10803, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.754 |
| T500k_3 | 0.10789, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.601 |
| T500k_1 | 0.108121, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.686 |
| T500k_2 | 0.108018, 1.000, 0.00000 | 0.5, 1.000, 0.00000 | 0.772 |

## What this does not say

- The masked arm draws every triangle of its kept cells: it has no per-triangle back-face culling. backface_point and cells_backface cull per triangle at the camera point; the cells column above separates the cell mask from that removal. The gate compares masked with backface_point as the owner chose.
- Views whose mask draws nothing, or that the tool skipped, are left out of every arm equally and counted.
- The mask is computed offline per view; the frame would pay the network call and the walk on top, reported above and not added to the draw time.
- The timed pass is one isolated view at a time, hot caches, one mesh resident; it is not a frame.
- Holes are raw data; a pooled hole share above 10 x idea 100's hole budget ends the run INCOMPLETE. Cells that are not removable are always drawn.
- The thresholds come from idea 100's held-out poses; a new scene or a moving object needs new labels.
- One laptop and GPU model (RTX 3080 Laptop); the resident bytes are the tool's own count of what it uploads and are reported only (they hold by construction).
- A PASS with an ablation at least as fast (by cells drawn) is marked UNEARNED.
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
