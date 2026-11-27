# Idea 212: many copies of one mesh, batched shared cache, judged on mean frame time and the worst path (gate: shared_batch against shared, live and tables_168 at every scene size; the worst path against live)

Gate verdict: PASS (every scene size must satisfy vs_shared_med < 1 and vs_shared_hi < 1 and vs_live_med < 1 and vs_live_hi < 1 and vs_tables_168_med < 1 and vs_tables_168_hi < 1 and worst_path_vs_live < 1: 2/2 pass).

## Gate: frame time saved by shared_batch (mean frame time; saved = 1 - ratio; median over paths; worst of the 3 model seeds; the 95 % bootstrap upper end beside it)

- S160 against shared (idea 209's cache): 68.8 % less frame time (ratio 0.312; upper end 0.487, saved 51.3 %); line holds: yes.
- S160 against live (the faster of live_frustum and live_hiz: live_frustum): 60.5 % less frame time (ratio 0.395; upper end 0.423, saved 57.7 %); line holds: yes.
- S160 against tables_168 (winner 168's stored tables): 46.4 % less frame time (ratio 0.536; upper end 0.559, saved 44.1 %); line holds: yes.
- S160 worst path against live: the slowest path's ratio over the seeds is 0.52 (48.5 % less frame time on that path); line holds: yes.
- S640 against shared (idea 209's cache): 67.4 % less frame time (ratio 0.326; upper end 0.488, saved 51.2 %); line holds: yes.
- S640 against live (the faster of live_frustum and live_hiz: live_frustum): 66.7 % less frame time (ratio 0.333; upper end 0.350, saved 65.0 %); line holds: yes.
- S640 against tables_168 (winner 168's stored tables): 55.5 % less frame time (ratio 0.445; upper end 0.479, saved 52.1 %); line holds: yes.
- S640 worst path against live: the slowest path's ratio over the seeds is 0.43 (56.5 % less frame time on that path); line holds: yes.

## Reported, never gated: the median-frame ratios (idea 211's statistic: median over rounds per path; the median over paths per seed; the worst of the 3 seeds)

- S160: against shared 0.937 (upper end 0.999); against live 0.382 (upper end 0.399); against tables_168 0.491 (upper end 0.544); against draw_all 0.110 (upper end 0.129); against per_copy 0.936 (upper end 0.996).
- S640: against shared 0.995 (upper end 1.002); against live 0.311 (upper end 0.341); against tables_168 0.428 (upper end 0.450); against draw_all 0.093 (upper end 0.113); against per_copy 1.009 (upper end 1.016).

## Reported, never gated: 99th percentile of the per-frame host time (microseconds; every timed frame of the profile rows, all paths and seeds: decide + batch + list + draw). GPU time is not per frame (one query per sample), so it has no 99th percentile here.

- S160: per_copy 12296.8, shared 11143.4, shared_batch (gated) 541.9.
- S640: per_copy 71781.6, shared 35215.0, shared_batch (gated) 2678.7.

## Reported, never gated: per-path wins on mean frames (paths where the arm's mean is lower; counted from the raw timing rows, on the path means over the seeds)

- against shared: S160: 26 of 27 paths, worst path ratio 1.01; S640: 27 of 27 paths, worst path ratio 0.93.
- against live (the faster of the two live arms per size): S160: 27 of 27 paths, worst path ratio 0.50; S640: 27 of 27 paths, worst path ratio 0.42.
- against tables_168: S160: 27 of 27 paths, worst path ratio 0.64; S640: 27 of 27 paths, worst path ratio 0.58.
- against draw_all (whole): S160: 27 of 27 paths, worst path ratio 0.21; S640: 27 of 27 paths, worst path ratio 0.17.
- against per_copy: S160: 26 of 27 paths, worst path ratio 1.01; S640: 27 of 27 paths, worst path ratio 0.93.

## Reported: pooled mean and median frame time per arm (microseconds; every timed sample of the size, all paths and seeds)

- S160: draw_all (whole) mean 1207.1, median 1191.1, live_frustum mean 394.5, median 349.6, live_hiz mean 441.5, median 402.5, tables_168 mean 298.7, median 254.6, per_copy mean 553.1, median 185.6, shared mean 513.3, median 188.3, shared_batch (gated) mean 149.4, median 130.4.
- S640: draw_all (whole) mean 4770.8, median 4694.9, live_frustum mean 1640.6, median 1322.5, live_hiz mean 1686.1, median 1375.0, tables_168 mean 1258.9, median 1040.3, per_copy mean 2516.7, median 539.9, shared mean 1600.5, median 549.0, shared_batch (gated) mean 503.9, median 438.1.

## Batch arm per frame (medians over runs)

- S160 shared_batch: answers per frame 3.12, batches per frame 0.38, hit rate 85.625 %, drawn whole 3.371 %, entries at end 106.00, bytes at end 3104104.00.
- S640 shared_batch: answers per frame 6.50, batches per frame 0.62, hit rate 84.754 %, drawn whole 8.435 %, entries at end 181.00, bytes at end 5300404.00.

## Stats per frame (medians over runs): shared, for comparison

- S160 shared: kept 33.4, network answers 3.12, hit rate 85.625 %, entries at end 106.00, bytes at end 3104104.00.
- S640 shared: kept 123.0, network answers 6.50, hit rate 84.754 %, entries at end 181.00, bytes at end 5300404.00.

## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)

- S160|per_copy: decide 77.7 %, answers (batch) 0.7 %, list (arrivals) 0.0 %, draw 12.8 %; answers per frame (median) 0.00; GPU per frame 145792 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared: decide 76.4 %, answers (batch) 0.7 %, list (arrivals) 0.0 %, draw 13.0 %; answers per frame (median) 0.00; GPU per frame 144256 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_batch: decide 69.3 %, answers (batch) 0.6 %, list (arrivals) 0.0 %, draw 12.8 %; answers per frame (median) 0.00; GPU per frame 130432 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|tables_168: decide 53.1 %, answers, list and draw not profiled; GPU per frame 254592 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|per_copy: decide 77.2 %, answers (batch) 0.2 %, list (arrivals) 0.0 %, draw 12.9 %; answers per frame (median) 0.00; GPU per frame 448000 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared: decide 77.0 %, answers (batch) 0.2 %, list (arrivals) 0.0 %, draw 12.3 %; answers per frame (median) 0.00; GPU per frame 446464 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_batch: decide 73.8 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 12.1 %; answers per frame (median) 0.00; GPU per frame 438144 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|tables_168: decide 55.6 %, answers, list and draw not profiled; GPU per frame 1040260 ns (the GPU timer spans the sample; there is no GPU split per answer).
- cold pass (empty caches at the first frame), S160|per_copy: frame 257152 ns median.
- cold pass (empty caches at the first frame), S160|shared: frame 247936 ns median.
- cold pass (empty caches at the first frame), S640|per_copy: frame 1288450 ns median.
- cold pass (empty caches at the first frame), S640|shared: frame 1028740 ns median.
- Method: frame = max(GPU, decide + submit) for the cache, batch and tables_168 arms (their decide runs inside the GPU timer); the other arms keep max(GPU, submit) + decide. My correction, in the baseline's favour: ideas 209 and 211 charged tables_168 its decide time twice (about 1 to 2 %). The gated numbers use primed caches (--prime-frames 64): the frames before each sample are replayed untimed. The cold pass is reported for shared and per_copy.
- Inference runs on the GPU: one batched call per frame with misses; no CPU inference arm is timed.

## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)
- Frames: WARM caches. The holes come from a separate untimed invocation per scene, on the parity path (the first path of the scene's new paths), the 60 frames after 64 frames replayed untimed (--prime-frames, as the timed samples). The parity rows are from empty caches and are not used here.

- S160_single shared_batch: far_gt9.5 1.146 %, middle_4_to_9.5 0.238 %, near_lt4 0.020 %.
- S160_single shared: far_gt9.5 1.146 %, middle_4_to_9.5 0.238 %, near_lt4 0.020 %.
- S160_single tables_168: far_gt9.5 4.344 %, middle_4_to_9.5 2.380 %, near_lt4 0.943 %.
- S640_single shared_batch: far_gt9.5 0.967 %, middle_4_to_9.5 0.093 %, near_lt4 0.014 %.
- S640_single shared: far_gt9.5 0.967 %, middle_4_to_9.5 0.093 %, near_lt4 0.014 %.
- S640_single tables_168: far_gt9.5 2.776 %, middle_4_to_9.5 1.709 %, near_lt4 11.687 %.

## Wrongly hidden pixels by arm, pooled over the bands (screen-pixel weighted; reported only)

- S160 shared_batch: 0.372 % of visible pixels.
- S160 shared: 0.372 % of visible pixels.
- S160 tables_168: 2.306 % of visible pixels.
- S640 shared_batch: 0.372 % of visible pixels.
- S640 shared: 0.372 % of visible pixels.
- S640 tables_168: 5.777 % of visible pixels.

- S160 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (76.4 %).
- S160 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (69.3 %).
- S640 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (77.0 %).
- S640 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (73.8 %).

## Batch parity (the tool's rows: shared_batch against shared, first new path of each scene)

- S160_single: PASS.
- S640_single: PASS.

## A/A control (draw_all_b against draw_all; median over paths and seeds; must lie within 1.5 % of 1)

- S160: mean statistic 0.99999; median statistic 1.00000; each within 1.5 % of 1: True.
- S640: mean statistic 1.00000; median statistic 1.00001; each within 1.5 % of 1: True.
- A/A ok at both sizes: True.

## New camera paths

- Path seeds used: 8091, 8092, 8093, 8094, 8095, 8096, 8097, 8098, 8099, 9091, 9092, 9093, 9094, 9095, 9096, 9097, 9098, 9099, 10091, 10092, 10093, 10094, 10095, 10096, 10097, 10098, 10099; idea 209's path seeds (checked, none equal): 2091, 2092, 2093, 2094, 2095, 2096, 2097, 2098, 2099, 4091, 4092, 4093, 4094, 4095, 4096, 4097, 4098, 4099, 5091, 5092, 5093, 5094, 5095, 5096, 5097, 5098, 5099, 6091, 6092, 6093, 6094, 6095, 6096, 6097, 6098, 6099, 7091, 7092, 7093, 7094, 7095, 7096, 7097, 7098, 7099.
- S160_single: 27 new test paths used; none skipped.
- S640_single: 27 new test paths used; none skipped.

## Per-path mean frame time, S160 (microseconds, mean over the seeds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) |
|---|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o10090 | 1275.0 | 592.9 | 641.5 | 456.3 | 894.4 | 959.2 | 226.8 |
| fast_7_o8090 | 1265.8 | 571.4 | 620.6 | 446.3 | 1020.5 | 822.5 | 215.3 |
| fast_7_o9090 | 1216.6 | 431.6 | 479.3 | 331.2 | 704.1 | 598.0 | 172.4 |
| fast_8_o10090 | 1191.3 | 363.1 | 409.1 | 278.7 | 581.4 | 514.5 | 148.5 |
| fast_8_o8090 | 1191.0 | 366.0 | 410.5 | 272.8 | 767.9 | 681.2 | 151.8 |
| fast_8_o9090 | 1258.0 | 554.3 | 602.5 | 420.4 | 1641.8 | 1289.3 | 214.6 |
| inplace_9_o10090 | 1114.6 | 45.0 | 89.4 | 40.9 | 24.8 | 23.5 | 21.0 |
| inplace_9_o8090 | 1278.0 | 619.0 | 656.3 | 457.0 | 336.8 | 298.1 | 191.3 |
| inplace_9_o9090 | 1096.0 | 32.5 | 81.1 | 28.6 | 16.2 | 16.2 | 16.4 |
| mix_1_o10090 | 1410.4 | 964.8 | 1010.6 | 714.9 | 314.4 | 312.5 | 292.7 |
| mix_1_o8090 | 1146.1 | 242.6 | 289.2 | 176.9 | 675.2 | 633.2 | 113.7 |
| mix_1_o9090 | 1148.8 | 241.6 | 291.5 | 187.5 | 225.5 | 238.0 | 93.6 |
| mix_2_o10090 | 1190.0 | 268.9 | 310.6 | 199.9 | 243.1 | 227.4 | 115.9 |
| mix_2_o8090 | 1207.7 | 396.0 | 447.4 | 304.5 | 1172.6 | 1092.4 | 176.6 |
| mix_2_o9090 | 1232.9 | 465.8 | 509.0 | 360.9 | 347.0 | 333.9 | 159.2 |
| mix_3_o10090 | 1221.2 | 452.1 | 502.3 | 320.1 | 578.6 | 527.8 | 171.6 |
| mix_3_o8090 | 1181.7 | 332.0 | 381.7 | 240.4 | 206.5 | 219.1 | 125.2 |
| mix_3_o9090 | 1213.8 | 425.3 | 471.9 | 334.0 | 722.3 | 727.9 | 183.2 |
| mix_4_o10090 | 1187.0 | 351.6 | 403.9 | 233.4 | 488.7 | 460.2 | 135.0 |
| mix_4_o8090 | 1305.0 | 670.7 | 722.2 | 498.5 | 991.4 | 888.0 | 253.0 |
| mix_4_o9090 | 1143.0 | 220.3 | 266.1 | 175.5 | 266.1 | 265.6 | 85.7 |
| slow_5_o10090 | 1166.8 | 257.0 | 300.8 | 213.8 | 187.5 | 182.9 | 98.7 |
| slow_5_o8090 | 1285.9 | 617.0 | 662.3 | 465.1 | 1285.5 | 1278.4 | 220.1 |
| slow_5_o9090 | 1147.4 | 252.9 | 303.6 | 200.9 | 379.8 | 411.0 | 108.0 |
| slow_6_o10090 | 1136.6 | 191.6 | 239.6 | 171.9 | 123.6 | 121.7 | 78.2 |
| slow_6_o8090 | 1182.7 | 336.7 | 383.7 | 231.2 | 413.8 | 440.6 | 130.8 |
| slow_6_o9090 | 1198.2 | 388.1 | 434.1 | 302.5 | 323.1 | 296.7 | 133.6 |

## Per-path mean frame time, S640 (microseconds, mean over the seeds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) |
|---|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o10090 | 4881.0 | 1948.9 | 1993.2 | 1503.3 | 4143.7 | 2689.9 | 655.0 |
| fast_7_o8090 | 4697.5 | 1407.0 | 1454.3 | 1058.7 | 2324.5 | 2171.6 | 485.6 |
| fast_7_o9090 | 4615.4 | 1158.6 | 1203.0 | 873.7 | 2944.6 | 1707.3 | 459.4 |
| fast_8_o10090 | 4999.8 | 2373.3 | 2418.2 | 1841.5 | 6606.4 | 2986.8 | 794.4 |
| fast_8_o8090 | 5011.4 | 2456.5 | 2501.0 | 1868.1 | 8457.6 | 3143.5 | 859.7 |
| fast_8_o9090 | 4820.5 | 1813.0 | 1857.9 | 1401.3 | 6093.3 | 2319.1 | 670.2 |
| inplace_9_o10090 | 4308.6 | 235.3 | 279.6 | 162.6 | 190.0 | 192.9 | 93.7 |
| inplace_9_o8090 | 4855.9 | 2122.9 | 2159.8 | 1714.0 | 955.2 | 849.8 | 507.7 |
| inplace_9_o9090 | 4663.5 | 1242.5 | 1286.8 | 938.2 | 539.7 | 530.8 | 357.2 |
| mix_1_o10090 | 4811.1 | 1673.5 | 1719.8 | 1279.5 | 3917.0 | 2092.6 | 498.5 |
| mix_1_o8090 | 4777.5 | 1632.2 | 1675.3 | 1235.9 | 2766.8 | 1662.3 | 574.6 |
| mix_1_o9090 | 5330.7 | 3676.5 | 3726.9 | 2878.7 | 4835.6 | 3746.1 | 896.6 |
| mix_2_o10090 | 4731.3 | 1491.3 | 1533.4 | 1134.0 | 3878.4 | 2239.2 | 488.3 |
| mix_2_o8090 | 4543.8 | 885.7 | 928.9 | 677.1 | 2597.6 | 2024.7 | 333.8 |
| mix_2_o9090 | 4692.0 | 1302.4 | 1346.0 | 1006.5 | 1304.0 | 1311.0 | 424.3 |
| mix_3_o10090 | 5377.5 | 3681.3 | 3730.2 | 2800.8 | 3543.9 | 1584.6 | 905.6 |
| mix_3_o8090 | 4848.5 | 1796.9 | 1846.3 | 1367.7 | 1923.7 | 1822.4 | 549.8 |
| mix_3_o9090 | 5022.1 | 2406.9 | 2451.6 | 1851.1 | 3599.1 | 1953.2 | 781.5 |
| mix_4_o10090 | 4692.5 | 1316.3 | 1370.2 | 943.8 | 1333.9 | 1931.8 | 433.1 |
| mix_4_o8090 | 4691.2 | 1309.8 | 1353.4 | 1033.4 | 1166.9 | 1102.8 | 420.4 |
| mix_4_o9090 | 4370.3 | 379.8 | 425.3 | 299.0 | 295.6 | 268.6 | 138.8 |
| slow_5_o10090 | 4651.2 | 1192.2 | 1243.9 | 897.8 | 837.5 | 1116.3 | 378.6 |
| slow_5_o8090 | 5341.9 | 3491.1 | 3542.2 | 2687.0 | 1667.8 | 1479.5 | 877.8 |
| slow_5_o9090 | 4292.7 | 186.1 | 228.5 | 147.9 | 197.0 | 165.6 | 78.6 |
| slow_6_o10090 | 4310.1 | 235.6 | 278.8 | 184.2 | 134.0 | 133.1 | 82.4 |
| slow_6_o8090 | 4789.4 | 1609.4 | 1653.3 | 1280.6 | 488.7 | 488.6 | 456.0 |
| slow_6_o9090 | 4684.7 | 1271.7 | 1317.1 | 923.7 | 1208.3 | 1499.3 | 404.8 |

Scope: copies moved and rotated, uniform scale only.
A copy hidden behind a different object is left to the scene's depth test.
Live is the per-object frustum culling of the tool's scene mode on the CPU (live_frustum) and the frustum test plus the depth pyramid on the GPU (live_hiz).
