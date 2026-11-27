# Idea 213: many copies in MIXED scenes (nine meshes), batched shared cache, judged on mean frame time and the worst path (gate: shared_batch against shared, live and tables_168 at every scene size; the worst path against live)

Gate verdict: PASS (every scene size must satisfy vs_shared_med < 1.015 and vs_shared_hi < 1.015 and vs_live_med < 1 and vs_live_hi < 1 and vs_tables_168_med < 1 and vs_tables_168_hi < 1 and worst_path_vs_live < 1: 2/2 pass).

Note (decision 324): the mixed-scene figures of ideas 209, 211 and 212 for the old shared arm are invalid (a buffer of another mesh's size, and a replay with one table for all meshes); this summary's `shared` arm is the fixed one (fix A in the tool, fix B in the replay).

## Gate: frame time saved by shared_batch (mean frame time; saved = 1 - ratio; median over paths; worst of the 3 model seeds; the 95 % bootstrap upper end beside it)

- S160 against shared (fixed; faster or equal, limit 1.015): 3.7 % less frame time (ratio 0.963; upper end 0.989, saved 1.1 %); line holds: yes.
- S160 against live (the faster of live_frustum and live_hiz: live_frustum): 50.3 % less frame time (ratio 0.497; upper end 0.519, saved 48.1 %); line holds: yes.
- S160 against tables_168 (winner 168's stored tables): 32.7 % less frame time (ratio 0.673; upper end 0.700, saved 30.0 %); line holds: yes.
- S160 worst path against live: the slowest path's ratio over the seeds is 0.91 (9.1 % less frame time on that path); line holds: yes.
- S640 against shared (fixed; faster or equal, limit 1.015): 7.4 % less frame time (ratio 0.926; upper end 0.990, saved 1.0 %); line holds: yes.
- S640 against live (the faster of live_frustum and live_hiz: live_frustum): 59.3 % less frame time (ratio 0.407; upper end 0.471, saved 52.9 %); line holds: yes.
- S640 against tables_168 (winner 168's stored tables): 43.7 % less frame time (ratio 0.563; upper end 0.661, saved 33.9 %); line holds: yes.
- S640 worst path against live: the slowest path's ratio over the seeds is 0.59 (40.9 % less frame time on that path); line holds: yes.

## Reported, never gated: the median-frame ratios (idea 211's statistic: median over rounds per path; the median over paths per seed; the worst of the 3 seeds)

- S160: against shared 0.980 (upper end 0.992); against live 0.476 (upper end 0.516); against tables_168 0.628 (upper end 0.691); against draw_all 0.174 (upper end 0.206); against per_copy 0.988 (upper end 0.998).
- S640: against shared 1.000 (upper end 1.008); against live 0.327 (upper end 0.370); against tables_168 0.446 (upper end 0.514); against draw_all 0.115 (upper end 0.137); against per_copy 1.004 (upper end 1.012).

## Reported, never gated: 99th percentile of the per-frame host time (microseconds; every timed frame of the profile rows, all paths and seeds: decide + batch + list + draw). GPU time is not per frame (one query per sample), so it has no 99th percentile here.

- S160: per_copy 72.4, shared 70.4, shared_batch (gated) 95.8.
- S640: per_copy 145320.0, shared 33317.1, shared_batch (gated) 309.5.

## Reported, never gated: per-path wins on mean frames (paths where the arm's mean is lower; counted from the raw timing rows, on the path means over the seeds)

- against shared: S160: 23 of 27 paths, worst path ratio 1.06; S640: 23 of 27 paths, worst path ratio 1.04.
- against live (the faster of the two live arms per size): S160: 27 of 27 paths, worst path ratio 0.87; S640: 27 of 27 paths, worst path ratio 0.58.
- against tables_168: S160: 27 of 27 paths, worst path ratio 0.93; S640: 27 of 27 paths, worst path ratio 0.79.
- against draw_all (whole): S160: 27 of 27 paths, worst path ratio 0.33; S640: 27 of 27 paths, worst path ratio 0.27.
- against per_copy: S160: 24 of 27 paths, worst path ratio 1.05; S640: 21 of 27 paths, worst path ratio 1.05.

## Reported: pooled mean and median frame time per arm (microseconds; every timed sample of the size, all paths and seeds)

- S160: draw_all (whole) mean 3447.2, median 3335.0, live_frustum mean 1482.6, median 1141.7, live_hiz mean 1551.0, median 1213.0, tables_168 mean 1098.4, median 863.0, per_copy mean 683.9, median 578.3, shared mean 675.4, median 572.7, shared_batch (gated) mean 637.8, median 550.5.
- S640: draw_all (whole) mean 13839.2, median 13625.5, live_frustum mean 5587.6, median 4673.7, live_hiz mean 5712.4, median 4824.2, tables_168 mean 4165.7, median 3524.6, per_copy mean 4680.1, median 1529.9, shared mean 3320.2, median 1508.9, shared_batch (gated) mean 1927.8, median 1490.7.

## Batch arm per frame (medians over runs)

- S160 shared_batch: answers per frame 4.75, batches per frame 2.12, hit rate 78.070 %, drawn whole 8.475 %, entries at end 172.00, bytes at end 13017316.00.
- S160 shared_batch: GL buffer allocations inside timed frames (per timed sample, summed over the samples): 0.00 (the reserve after priming is outside the timer).
- S160 shared: GL buffer allocations inside timed frames: 0.00.
- S640 shared_batch: answers per frame 10.25, batches per frame 4.38, hit rate 66.239 %, drawn whole 17.252 %, entries at end 363.00, bytes at end 29051472.00.
- S640 shared_batch: GL buffer allocations inside timed frames (per timed sample, summed over the samples): 0.00 (the reserve after priming is outside the timer).
- S640 shared: GL buffer allocations inside timed frames: 36.00.

## Stats per frame (medians over runs): shared, for comparison

- S160 shared: kept 36.9, network answers 4.75, hit rate 78.070 %, entries at end 172.00, bytes at end 13017316.00.
- S640 shared: kept 124.6, network answers 10.25, hit rate 66.239 %, entries at end 363.00, bytes at end 29051472.00.

## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)

- S160|per_copy: decide 80.0 %, answers (batch) 0.6 %, list (arrivals) 0.0 %, draw 12.8 %; answers per frame (median) 0.00; GPU per frame 578304 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared: decide 80.2 %, answers (batch) 0.6 %, list (arrivals) 0.0 %, draw 12.3 %; answers per frame (median) 0.00; GPU per frame 572672 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_batch: decide 75.0 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 12.8 %; answers per frame (median) 0.00; GPU per frame 550528 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|tables_168: decide 48.8 %, answers, list and draw not profiled; GPU per frame 862976 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|per_copy: decide 82.5 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 13.4 %; answers per frame (median) 0.00; GPU per frame 1529860 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared: decide 83.2 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 13.2 %; answers per frame (median) 0.00; GPU per frame 1508860 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_batch: decide 82.0 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 13.1 %; answers per frame (median) 0.00; GPU per frame 1490690 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|tables_168: decide 51.3 %, answers, list and draw not profiled; GPU per frame 3524610 ns (the GPU timer spans the sample; there is no GPU split per answer).
- cold pass (empty caches at the first frame), S160|per_copy: frame 990976 ns median.
- cold pass (empty caches at the first frame), S160|shared: frame 964608 ns median.
- cold pass (empty caches at the first frame), S640|per_copy: frame 4185220 ns median.
- cold pass (empty caches at the first frame), S640|shared: frame 4136060 ns median.
- Method: frame = max(GPU, decide + submit) for the cache, batch and tables_168 arms (their decide runs inside the GPU timer); the other arms keep max(GPU, submit) + decide. My correction, in the baseline's favour: ideas 209 and 211 charged tables_168 its decide time twice (about 1 to 2 %). The gated numbers use primed caches (--prime-frames 64): the frames before each sample are replayed untimed. The cold pass is reported for shared and per_copy.
- Inference runs on the GPU: one batched call per mesh present among the frame's misses; no CPU inference arm is timed.

## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)
- Frames: WARM caches. The holes come from a separate untimed invocation per scene, on the parity path (the first path of the scene's new paths), the 60 frames after 64 frames replayed untimed (--prime-frames, as the timed samples). The parity rows are from empty caches and are not used here.

- S160_mixed shared_batch: far_gt9.5 3.182 %, middle_4_to_9.5 0.741 %, near_lt4 0.076 %.
- S160_mixed shared: far_gt9.5 3.182 %, middle_4_to_9.5 0.741 %, near_lt4 0.076 %.
- S160_mixed tables_168: far_gt9.5 3.031 %, middle_4_to_9.5 3.716 %, near_lt4 5.077 %.
- S640_mixed shared_batch: far_gt9.5 2.952 %, middle_4_to_9.5 0.531 %, near_lt4 0.097 %.
- S640_mixed shared: far_gt9.5 2.952 %, middle_4_to_9.5 0.531 %, near_lt4 0.097 %.
- S640_mixed tables_168: far_gt9.5 2.004 %, middle_4_to_9.5 2.207 %, near_lt4 2.274 %.

## Wrongly hidden pixels by arm, pooled over the bands (screen-pixel weighted; reported only)

- S160 shared_batch: 0.799 % of visible pixels.
- S160 shared: 0.799 % of visible pixels.
- S160 tables_168: 4.390 % of visible pixels.
- S640 shared_batch: 0.807 % of visible pixels.
- S640 shared: 0.807 % of visible pixels.
- S640 tables_168: 2.198 % of visible pixels.

- S160 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (80.2 %).
- S160 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (75.0 %).
- S640 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (83.2 %).
- S640 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (82.0 %).

## Batch parity (the tool's rows: shared_batch against shared, first new path of each scene)

- S160_mixed: PASS.
- S640_mixed: PASS.

## A/A control (draw_all_b against draw_all; median over paths and seeds; must lie within 1.5 % of 1)

- S160: mean statistic 0.99857; median statistic 0.99813; each within 1.5 % of 1: True.
- S640: mean statistic 0.99958; median statistic 0.99948; each within 1.5 % of 1: True.
- A/A ok at both sizes: True.

## New camera paths

- Path seeds used: 11091, 11092, 11093, 11094, 11095, 11096, 11097, 11098, 11099, 12091, 12092, 12093, 12094, 12095, 12096, 12097, 12098, 12099, 13091, 13092, 13093, 13094, 13095, 13096, 13097, 13098, 13099; idea 209's path seeds (checked, none equal): 2091, 2092, 2093, 2094, 2095, 2096, 2097, 2098, 2099, 4091, 4092, 4093, 4094, 4095, 4096, 4097, 4098, 4099, 5091, 5092, 5093, 5094, 5095, 5096, 5097, 5098, 5099, 6091, 6092, 6093, 6094, 6095, 6096, 6097, 6098, 6099, 7091, 7092, 7093, 7094, 7095, 7096, 7097, 7098, 7099.
- S160_mixed: 27 new test paths used; none skipped.
- S640_mixed: 27 new test paths used; none skipped.

## Per-path mean frame time, S160 (microseconds, mean over the seeds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) |
|---|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o11090 | 3421.8 | 1408.5 | 1477.0 | 1038.4 | 772.6 | 766.7 | 713.1 |
| fast_7_o12090 | 3375.9 | 1273.7 | 1340.4 | 948.2 | 743.9 | 722.7 | 667.6 |
| fast_7_o13090 | 3783.6 | 2514.8 | 2589.7 | 1860.4 | 1395.2 | 1319.3 | 1238.2 |
| fast_8_o11090 | 3602.0 | 1949.8 | 2024.1 | 1435.9 | 1171.0 | 1132.1 | 1037.2 |
| fast_8_o12090 | 3422.5 | 1380.2 | 1453.2 | 1006.7 | 805.4 | 801.6 | 735.8 |
| fast_8_o13090 | 3375.9 | 1274.7 | 1340.0 | 969.8 | 676.8 | 667.2 | 643.8 |
| inplace_9_o11090 | 3115.8 | 458.4 | 511.3 | 362.5 | 191.9 | 192.3 | 191.8 |
| inplace_9_o12090 | 3096.7 | 312.7 | 355.4 | 251.2 | 165.0 | 162.4 | 172.7 |
| inplace_9_o13090 | 3785.7 | 2665.1 | 2726.4 | 1944.7 | 766.1 | 767.3 | 766.6 |
| mix_1_o11090 | 3265.7 | 920.1 | 980.9 | 687.7 | 506.3 | 504.5 | 472.4 |
| mix_1_o12090 | 3367.7 | 1228.7 | 1311.5 | 915.2 | 600.2 | 599.5 | 596.8 |
| mix_1_o13090 | 3818.0 | 2704.5 | 2781.5 | 2069.4 | 932.9 | 932.2 | 941.2 |
| mix_2_o11090 | 3359.3 | 1172.8 | 1240.5 | 853.0 | 630.5 | 630.8 | 605.6 |
| mix_2_o12090 | 3142.1 | 522.0 | 585.8 | 382.1 | 293.9 | 281.9 | 283.9 |
| mix_2_o13090 | 3590.7 | 1888.7 | 1958.6 | 1368.8 | 1285.8 | 1270.7 | 905.2 |
| mix_3_o11090 | 3412.7 | 1365.2 | 1437.2 | 1003.4 | 709.7 | 696.8 | 642.4 |
| mix_3_o12090 | 3621.4 | 1995.0 | 2060.8 | 1443.1 | 866.9 | 862.2 | 817.6 |
| mix_3_o13090 | 3169.4 | 594.3 | 671.6 | 469.4 | 300.0 | 297.8 | 276.9 |
| mix_4_o11090 | 3242.0 | 800.4 | 872.4 | 632.5 | 390.2 | 389.4 | 383.5 |
| mix_4_o12090 | 4010.7 | 3227.5 | 3300.4 | 2287.7 | 975.0 | 974.6 | 974.8 |
| mix_4_o13090 | 3201.5 | 695.8 | 761.5 | 514.9 | 429.1 | 416.2 | 389.3 |
| slow_5_o11090 | 3222.8 | 788.8 | 845.9 | 524.2 | 423.5 | 420.4 | 402.1 |
| slow_5_o12090 | 3000.9 | 108.0 | 177.7 | 101.1 | 101.2 | 99.7 | 94.5 |
| slow_5_o13090 | 3284.7 | 1045.8 | 1117.3 | 837.9 | 532.4 | 531.7 | 515.6 |
| slow_6_o11090 | 3922.0 | 3041.4 | 3119.1 | 2255.7 | 1097.8 | 1100.2 | 1086.0 |
| slow_6_o12090 | 4141.6 | 3528.7 | 3606.9 | 2619.5 | 1148.9 | 1152.3 | 1135.1 |
| slow_6_o13090 | 3320.9 | 1164.5 | 1230.5 | 874.6 | 553.0 | 543.7 | 530.0 |

## Per-path mean frame time, S640 (microseconds, mean over the seeds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) |
|---|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o11090 | 13726.8 | 5072.8 | 5191.8 | 3772.6 | 13688.3 | 7141.7 | 2789.1 |
| fast_7_o12090 | 13739.7 | 5123.6 | 5236.1 | 3807.5 | 6646.4 | 4523.0 | 2730.4 |
| fast_7_o13090 | 14086.7 | 6410.6 | 6546.6 | 4745.9 | 16081.9 | 8439.6 | 2604.3 |
| fast_8_o11090 | 14449.4 | 7625.4 | 7789.0 | 5740.5 | 17769.9 | 10355.3 | 3915.3 |
| fast_8_o12090 | 12908.7 | 2297.1 | 2379.5 | 1687.8 | 1362.1 | 1255.8 | 1186.6 |
| fast_8_o13090 | 13492.1 | 4218.6 | 4327.8 | 3110.2 | 3954.5 | 3565.8 | 2464.2 |
| inplace_9_o11090 | 14435.3 | 8143.3 | 8298.2 | 6046.7 | 1544.7 | 1521.6 | 1512.1 |
| inplace_9_o12090 | 12500.5 | 848.7 | 888.0 | 614.1 | 363.0 | 366.6 | 380.4 |
| inplace_9_o13090 | 14850.1 | 9673.7 | 9863.7 | 7053.9 | 1619.1 | 1626.4 | 1626.9 |
| mix_1_o11090 | 12697.1 | 1633.6 | 1715.0 | 1198.3 | 1176.7 | 1074.6 | 765.2 |
| mix_1_o12090 | 15931.3 | 12922.2 | 13178.7 | 9806.4 | 7832.8 | 5578.8 | 2996.8 |
| mix_1_o13090 | 13278.7 | 3620.2 | 3718.4 | 2590.8 | 1271.8 | 1268.8 | 1290.7 |
| mix_2_o11090 | 14800.7 | 9271.0 | 9455.4 | 7181.7 | 11009.3 | 7667.6 | 3106.8 |
| mix_2_o12090 | 14621.7 | 8230.7 | 8378.2 | 6276.3 | 3055.0 | 2972.3 | 2168.9 |
| mix_2_o13090 | 13631.7 | 4906.7 | 5006.7 | 3475.7 | 6553.3 | 2941.1 | 2112.1 |
| mix_3_o11090 | 13903.9 | 5713.7 | 5825.6 | 4180.8 | 5706.7 | 5306.2 | 2256.0 |
| mix_3_o12090 | 13522.5 | 4007.0 | 4119.9 | 2962.1 | 4658.7 | 4427.7 | 2203.7 |
| mix_3_o13090 | 13362.3 | 3876.5 | 3980.5 | 2938.4 | 1373.4 | 1382.6 | 1354.7 |
| mix_4_o11090 | 13277.9 | 3572.2 | 3679.7 | 2557.3 | 1290.7 | 1288.2 | 1259.8 |
| mix_4_o12090 | 12867.1 | 1939.7 | 2013.1 | 1330.2 | 842.1 | 845.7 | 807.5 |
| mix_4_o13090 | 13925.8 | 5958.5 | 6086.8 | 4479.7 | 8890.6 | 6373.5 | 2868.7 |
| slow_5_o11090 | 15229.0 | 10412.4 | 10603.5 | 7841.2 | 2319.8 | 2333.5 | 2340.1 |
| slow_5_o12090 | 14806.6 | 9010.0 | 9185.7 | 6785.2 | 2141.4 | 2162.0 | 2152.1 |
| slow_5_o13090 | 12357.5 | 629.4 | 703.8 | 463.2 | 315.4 | 326.3 | 293.1 |
| slow_6_o11090 | 14209.7 | 6793.3 | 6932.0 | 5113.6 | 1924.9 | 1943.7 | 1938.7 |
| slow_6_o12090 | 13787.3 | 5318.4 | 5416.1 | 4091.8 | 1651.2 | 1648.6 | 1631.0 |
| slow_6_o13090 | 13258.7 | 3634.8 | 3716.0 | 2622.4 | 1318.7 | 1309.5 | 1295.4 |

Scope: copies moved and rotated, uniform scale only.
A copy hidden behind a different object is left to the scene's depth test.
Live is the per-object frustum culling of the tool's scene mode on the CPU (live_frustum) and the frustum test plus the depth pyramid on the GPU (live_hiz).
