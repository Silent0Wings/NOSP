# Idea 211: many copies of one mesh, batched shared cache (gate: shared_batch against shared, live and tables_168 at every scene size; shared_async reported)

Gate verdict: PASS (every scene size must satisfy vs_shared_med < 1.015 and vs_shared_hi < 1.015 and vs_live_med < 1 and vs_live_hi < 1 and vs_tables_168_med < 1 and vs_tables_168_hi < 1: 2/2 pass).

## Gate baselines (shared_batch frame time over the baseline; median over paths; 95 % bootstrap upper end)

- against shared (idea 209's cache, one dispatch per answer): beaten at both sizes: yes; S160: ratio 0.971, CI upper 1.002; S640: ratio 0.998, CI upper 1.001.
- against live (the faster of live_frustum and live_hiz per scene size): beaten at both sizes: yes; S160: ratio 0.361, CI upper 0.404; S640: ratio 0.300, CI upper 0.336.
- against tables_168 (winner 168's stored tables): beaten at both sizes: yes; S160: ratio 0.459, CI upper 0.566; S640: ratio 0.389, CI upper 0.439.
- The gated live baseline is the faster of live_frustum and live_hiz per scene size (pooled median frame time of this run): S160: live_frustum, S640: live_frustum.

## Reported (never gated; same runs; shared_batch frame time over the arm, and shared_async over the arm)

- against draw_all (every copy drawn whole): S160: ratio 0.146, CI upper 0.192; S640: ratio 0.107, CI upper 0.123.
- against live_frustum: S160: ratio 0.361, CI upper 0.404; S640: ratio 0.300, CI upper 0.336.
- against live_hiz: S160: ratio 0.311, CI upper 0.336; S640: ratio 0.294, CI upper 0.326.
- against per_copy (one cache per copy): S160: ratio 0.973, CI upper 1.000; S640: ratio 1.004, CI upper 1.011.
- against shared_async (fence and polling; copies drawn whole while an answer is in flight): S160: ratio 0.732, CI upper 0.780; S640: ratio 0.760, CI upper 0.822.

## Per-path wins of shared_batch (counted from the raw timing rows; paths compared, worst path ratio)

- against shared: S160: 21 of 27 paths, worst path ratio 1.10; S640: 18 of 27 paths, worst path ratio 1.04.
- against live (the faster of the two live arms per size): S160: 26 of 27 paths, worst path ratio 1.02; S640: 27 of 27 paths, worst path ratio 0.40.
- against tables_168: S160: 26 of 27 paths, worst path ratio 3.06; S640: 27 of 27 paths, worst path ratio 0.54.
- against draw_all (whole): S160: 27 of 27 paths, worst path ratio 0.25; S640: 27 of 27 paths, worst path ratio 0.19.
- against per_copy: S160: 17 of 27 paths, worst path ratio 1.17; S640: 13 of 27 paths, worst path ratio 1.06.
- against shared_async (reported arm): S160: 27 of 27 paths, worst path ratio 1.00; S640: 27 of 27 paths, worst path ratio 0.93.

## 99th percentile of the per-frame host time (microseconds; every timed frame of the profile rows, all paths and seeds: decide + batch + list + draw). GPU time is not per frame (one query per sample), so it has no 99th percentile here.

- S160: per_copy 16696.3, shared 14429.4, shared_batch (gated) 829.6, shared_async (reported) 789.2, shared_b4 (diagnostic, budget 4) 21832.7, shared_batch_b4 (diagnostic, budget 4) 1357.1.
- S640: per_copy 90802.7, shared 48467.3, shared_batch (gated) 2687.5, shared_async (reported) 2925.3, shared_b4 (diagnostic, budget 4) 89170.7, shared_batch_b4 (diagnostic, budget 4) 3996.6.

## Batch arms per frame (medians over runs; shared_async copies drawn whole while an answer is in flight)

- S160 shared_batch: answers per frame 3.62, batches per frame 0.38, hit rate 87.054 %, drawn whole 4.348 %, drawn whole while waiting 0.000 % (per frame 0.00), arrivals per frame 0.00, frames of delay until arrival mean 0.00 and max 0.00, entries at end 128.00, bytes at end 3748352.00.
- S160 shared_async: answers per frame 0.00, batches per frame 0.00, hit rate 11.111 %, drawn whole 79.193 %, drawn whole while waiting 21.429 % (per frame 8.62), arrivals per frame 0.00, frames of delay until arrival mean 16.55 and max 29.00, entries at end 44.00, bytes at end 1288496.00.
- S640 shared_batch: answers per frame 8.62, batches per frame 0.62, hit rate 82.424 %, drawn whole 11.667 %, drawn whole while waiting 0.000 % (per frame 0.00), arrivals per frame 0.00, frames of delay until arrival mean 0.00 and max 0.00, entries at end 259.00, bytes at end 7584556.00.
- S640 shared_async: answers per frame 0.00, batches per frame 0.00, hit rate 0.000 %, drawn whole 84.394 %, drawn whole while waiting 21.970 % (per frame 36.25), arrivals per frame 0.00, frames of delay until arrival mean 0.00 and max 0.00, entries at end 0.00, bytes at end 0.00.

## Stats per frame (medians over runs): shared, for comparison

- S160 shared: kept 40.2, network answers 3.62, hit rate 87.054 %, entries at end 128.00, bytes at end 3748352.00.
- S640 shared: kept 165.0, network answers 8.62, hit rate 82.424 %, entries at end 259.00, bytes at end 7584556.00.

## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)

- S160_mixed|per_copy: decide 72.4 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 11.3 %; answers per frame (median) 0.00; GPU per frame 334976 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared: decide 73.4 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 11.3 %; answers per frame (median) 0.00; GPU per frame 332160 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_async: decide 19.8 %, answers (batch) 0.7 %, list (arrivals) 9.3 %, draw 1.8 %; answers per frame (median) 0.00; GPU per frame 1108480 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_b4: decide 72.9 %, answers (batch) 0.4 %, list (arrivals) 0.0 %, draw 10.3 %; answers per frame (median) 0.00; GPU per frame 371200 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_batch: decide 25.9 %, answers (batch) 0.1 %, list (arrivals) 0.0 %, draw 4.4 %; answers per frame (median) 0.00; GPU per frame 643840 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_batch_b4: decide 24.3 %, answers (batch) 0.1 %, list (arrivals) 0.0 %, draw 3.9 %; answers per frame (median) 0.00; GPU per frame 738944 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|tables_168: decide 48.2 %, answers (batch) 0.0 %, list (arrivals) 0.0 %, draw 0.0 %; answers per frame (median) -; GPU per frame 1017730 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|per_copy: decide 76.5 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 12.3 %; answers per frame (median) 0.00; GPU per frame 212992 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared: decide 76.7 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 12.0 %; answers per frame (median) 0.00; GPU per frame 208384 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_async: decide 23.4 %, answers (batch) 0.1 %, list (arrivals) 2.1 %, draw 3.0 %; answers per frame (median) 0.00; GPU per frame 264064 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_b4: decide 77.7 %, answers (batch) 0.5 %, list (arrivals) 0.0 %, draw 12.3 %; answers per frame (median) 0.00; GPU per frame 212224 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_batch: decide 72.2 %, answers (batch) 0.4 %, list (arrivals) 0.0 %, draw 12.1 %; answers per frame (median) 0.00; GPU per frame 176384 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_batch_b4: decide 73.1 %, answers (batch) 0.4 %, list (arrivals) 0.0 %, draw 12.3 %; answers per frame (median) 0.00; GPU per frame 197760 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|tables_168: decide 51.9 %, answers (batch) 0.0 %, list (arrivals) 0.0 %, draw 0.0 %; answers per frame (median) -; GPU per frame 367616 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|per_copy: decide 79.7 %, answers (batch) 0.2 %, list (arrivals) 0.0 %, draw 12.6 %; answers per frame (median) 0.00; GPU per frame 509440 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared: decide 79.5 %, answers (batch) 0.2 %, list (arrivals) 0.0 %, draw 13.3 %; answers per frame (median) 0.00; GPU per frame 504832 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_async: decide 25.5 %, answers (batch) 0.1 %, list (arrivals) 1.0 %, draw 3.7 %; answers per frame (median) 0.00; GPU per frame 611328 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_b4: decide 79.5 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 13.0 %; answers per frame (median) 0.00; GPU per frame 537088 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_batch: decide 74.7 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 13.1 %; answers per frame (median) 0.00; GPU per frame 473216 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_batch_b4: decide 73.1 %, answers (batch) 0.3 %, list (arrivals) 0.0 %, draw 11.9 %; answers per frame (median) 0.00; GPU per frame 525312 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|tables_168: decide 55.1 %, answers (batch) 0.0 %, list (arrivals) 0.0 %, draw 0.0 %; answers per frame (median) -; GPU per frame 1128830 ns (the GPU timer spans the sample; there is no GPU split per answer).
- cold pass (empty caches at the first frame), S160_mixed|per_copy: frame 861824 ns median.
- cold pass (empty caches at the first frame), S160_mixed|shared: frame 857472 ns median.
- cold pass (empty caches at the first frame), S160|per_copy: frame 362368 ns median.
- cold pass (empty caches at the first frame), S160|shared: frame 339200 ns median.
- cold pass (empty caches at the first frame), S640|per_copy: frame 1454980 ns median.
- cold pass (empty caches at the first frame), S640|shared: frame 1097220 ns median.
- Method: frame = max(GPU, decide + submit) for the cache and batch arms; the other arms keep max(GPU, submit) + decide. The gated numbers use primed caches (--prime-frames 64): the frames before each sample are replayed untimed. The cold pass is reported for shared and per_copy.
- Network: shared answers one dispatch each; shared_batch and shared_async answer the frame's ranked misses (at most 16) in one batched dispatch per mesh, on the GPU. There is no CPU inference arm (owner rule).

## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)

- S160_single shared: near_lt4 0.397 %, middle_4_to_9.5 0.323 %, far_gt9.5 0.856 %.
- S640_single shared: near_lt4 0.000 %, middle_4_to_9.5 0.063 %, far_gt9.5 1.244 %.
- S160_mixed shared: near_lt4 0.025 %, middle_4_to_9.5 0.607 %, far_gt9.5 3.002 %.
- HOLES: hole counts for the batch arms (shared_batch, shared_async, shared_batch_b4) are NOT MEASURED in this build (the holes pass covers shared only). tables_168: hole counts not measured either.

- S160 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (76.7 %).
- S160 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (72.2 %).
- S640 shared: the host decision (lookups, ranking, camera work) is the larger part of its host time (79.5 %).
- S640 shared_batch: the host decision (lookups, ranking, camera work) is the larger part of its host time (74.7 %).

Scope: copies moved and rotated; no stretch (non-uniform scale), no deformation; a copy hidden behind a different object is left to the scene's depth test.
Live is the per-object frustum culling of the tool's scene mode on the CPU (live_frustum) and the frustum test plus the depth pyramid on the GPU (live_hiz).

## Batch parity (the tool's rows against shared, first test path of each scene)

- S160_single: PASS.
- S640_single: PASS.
- S160_mixed: FAIL (shared_batch frame 0 owner 7 key 568447528337409 has no matching shared row).

## Paths

- S160_single: 27 test paths used; none skipped.
- S640_single: 27 test paths used; none skipped.
- S160_mixed: 27 test paths used; none skipped.

## Per-path median frame time, S160 (microseconds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) | shared_async (reported) | shared_b4 (diagnostic, budget 4) | shared_batch_b4 (diagnostic, budget 4) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o5090 | 1213.7 | 412.2 | 457.1 | 328.2 | 291.3 | 210.7 | 156.2 | 265.7 | 249.6 | 190.8 |
| fast_7_o6090 | 1345.4 | 790.4 | 846.3 | 608.0 | 2297.6 | 375.4 | 279.0 | 517.4 | 655.6 | 436.6 |
| fast_7_o7090 | 1191.5 | 349.2 | 398.6 | 257.1 | 443.9 | 217.2 | 141.7 | 237.6 | 287.2 | 192.0 |
| fast_8_o5090 | 1269.9 | 577.3 | 633.0 | 425.0 | 298.5 | 309.4 | 238.2 | 362.2 | 252.8 | 241.3 |
| fast_8_o6090 | 1192.6 | 361.6 | 414.4 | 285.1 | 206.7 | 208.8 | 153.1 | 227.6 | 252.3 | 191.1 |
| fast_8_o7090 | 1232.6 | 499.9 | 552.8 | 398.7 | 402.6 | 410.0 | 228.0 | 325.4 | 528.9 | 275.8 |
| inplace_9_o5090 | 1064.2 | 11.3 | 54.2 | 3.8 | 9.9 | 10.5 | 11.5 | 15.1 | 11.1 | 10.2 |
| inplace_9_o6090 | 1209.5 | 232.6 | 266.9 | 191.4 | 147.5 | 146.7 | 147.7 | 148.6 | 149.5 | 149.2 |
| inplace_9_o7090 | 1210.8 | 420.2 | 460.0 | 293.2 | 123.9 | 124.8 | 124.9 | 125.1 | 124.7 | 125.1 |
| mix_1_o5090 | 1372.2 | 846.2 | 900.3 | 610.2 | 258.4 | 259.1 | 258.6 | 345.5 | 259.5 | 257.3 |
| mix_1_o6090 | 1186.5 | 336.4 | 384.5 | 228.7 | 120.7 | 257.9 | 119.7 | 175.9 | 250.3 | 120.2 |
| mix_1_o7090 | 1248.4 | 497.0 | 543.1 | 373.2 | 1433.5 | 1226.7 | 181.8 | 276.1 | 1531.6 | 187.3 |
| mix_2_o5090 | 1216.9 | 424.7 | 471.4 | 321.0 | 580.4 | 263.4 | 210.9 | 288.3 | 259.6 | 222.7 |
| mix_2_o6090 | 1362.5 | 829.5 | 884.2 | 665.0 | 257.9 | 263.0 | 263.2 | 340.2 | 260.9 | 281.1 |
| mix_2_o7090 | 1147.4 | 231.1 | 274.9 | 174.0 | 88.8 | 89.0 | 83.2 | 126.7 | 85.1 | 81.4 |
| mix_3_o5090 | 1084.7 | 68.6 | 112.8 | 66.1 | 71.9 | 70.7 | 31.7 | 56.8 | 69.0 | 33.3 |
| mix_3_o6090 | 1520.7 | 1300.1 | 1348.3 | 962.0 | 370.0 | 373.6 | 367.1 | 449.2 | 1383.0 | 379.8 |
| mix_3_o7090 | 1248.9 | 499.9 | 552.8 | 376.1 | 161.3 | 160.9 | 160.8 | 246.1 | 161.2 | 161.3 |
| mix_4_o5090 | 1536.6 | 1342.9 | 1398.7 | 1024.8 | 380.3 | 383.1 | 380.5 | 531.3 | 381.1 | 380.9 |
| mix_4_o6090 | 1187.6 | 351.3 | 404.0 | 288.5 | 132.2 | 133.0 | 127.4 | 187.1 | 130.8 | 127.9 |
| mix_4_o7090 | 1212.0 | 413.6 | 464.1 | 264.5 | 441.4 | 435.4 | 143.6 | 211.3 | 435.1 | 143.5 |
| slow_5_o5090 | 1292.5 | 655.7 | 695.2 | 511.3 | 205.1 | 206.0 | 205.1 | 278.7 | 194.4 | 210.2 |
| slow_5_o6090 | 1444.6 | 1087.2 | 1145.0 | 848.1 | 2307.9 | 2211.5 | 329.2 | 415.1 | 3013.0 | 328.4 |
| slow_5_o7090 | 1085.8 | 81.6 | 119.4 | 56.9 | 31.7 | 32.4 | 32.0 | 49.4 | 32.6 | 31.9 |
| slow_6_o5090 | 1352.4 | 820.8 | 865.4 | 686.3 | 914.9 | 264.8 | 284.4 | 336.9 | 263.8 | 268.9 |
| slow_6_o6090 | 1435.5 | 1059.2 | 1099.9 | 784.3 | 296.1 | 300.5 | 300.0 | 379.3 | 300.3 | 301.1 |
| slow_6_o7090 | 1520.2 | 1306.0 | 1347.8 | 981.3 | 343.9 | 348.4 | 348.8 | 433.7 | 348.7 | 348.9 |

## Per-path median frame time, S640 (microseconds)

| path | draw_all (whole) | live_frustum | live_hiz | tables_168 | per_copy | shared | shared_batch (gated) | shared_async (reported) | shared_b4 (diagnostic, budget 4) | shared_batch_b4 (diagnostic, budget 4) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fast_7_o5090 | 4973.1 | 2227.1 | 2272.3 | 1783.3 | 7072.2 | 1376.6 | 660.1 | 1550.5 | 5629.1 | 1360.0 |
| fast_7_o6090 | 4578.8 | 1061.9 | 1108.0 | 795.9 | 9383.8 | 5346.4 | 424.8 | 709.2 | 7322.7 | 770.0 |
| fast_7_o7090 | 4868.9 | 1844.5 | 1887.8 | 1367.6 | 8179.2 | 620.0 | 619.3 | 1064.5 | 3822.5 | 1034.6 |
| fast_8_o5090 | 4686.7 | 1282.7 | 1327.5 | 991.4 | 1133.8 | 591.6 | 434.8 | 763.6 | 835.5 | 694.4 |
| fast_8_o6090 | 4731.7 | 1406.1 | 1451.6 | 1119.7 | 3845.9 | 3758.6 | 505.7 | 839.6 | 1149.7 | 769.4 |
| fast_8_o7090 | 4925.1 | 2019.3 | 2065.4 | 1538.8 | 2337.8 | 735.2 | 594.8 | 1098.6 | 1354.5 | 912.3 |
| inplace_9_o5090 | 4497.1 | 771.9 | 810.6 | 586.6 | 205.3 | 206.3 | 207.1 | 275.5 | 206.5 | 207.4 |
| inplace_9_o6090 | 5331.2 | 3468.4 | 3513.2 | 2712.7 | 811.5 | 827.0 | 842.8 | 1118.2 | 827.4 | 833.7 |
| inplace_9_o7090 | 4742.0 | 1633.8 | 1673.2 | 1319.1 | 376.3 | 377.0 | 381.3 | 476.3 | 377.9 | 383.2 |
| mix_1_o5090 | 4943.3 | 2089.2 | 2136.9 | 1561.0 | 537.0 | 545.2 | 568.4 | 653.2 | 546.7 | 578.3 |
| mix_1_o6090 | 4595.8 | 1013.9 | 1052.9 | 740.7 | 300.9 | 303.0 | 302.5 | 392.4 | 303.2 | 307.5 |
| mix_1_o7090 | 4913.4 | 1984.2 | 2031.4 | 1559.3 | 9204.0 | 4271.4 | 689.5 | 740.2 | 7488.1 | 760.7 |
| mix_2_o5090 | 5242.1 | 3218.1 | 3270.2 | 2433.9 | 2541.8 | 2996.6 | 904.6 | 1807.5 | 2608.7 | 1130.2 |
| mix_2_o6090 | 5061.3 | 2537.4 | 2581.9 | 1924.9 | 621.6 | 638.6 | 637.7 | 816.1 | 640.1 | 643.5 |
| mix_2_o7090 | 4639.2 | 1158.3 | 1205.3 | 935.7 | 329.9 | 330.9 | 331.1 | 435.8 | 331.1 | 332.3 |
| mix_3_o5090 | 4814.7 | 1701.1 | 1748.6 | 1312.3 | 4721.9 | 1938.4 | 519.6 | 582.4 | 5452.9 | 527.2 |
| mix_3_o6090 | 5688.2 | 4800.1 | 4848.6 | 3640.9 | 5950.2 | 10451.7 | 1106.9 | 1773.3 | 21138.2 | 1126.7 |
| mix_3_o7090 | 4354.5 | 369.6 | 419.6 | 298.5 | 132.0 | 133.8 | 137.9 | 202.0 | 137.6 | 133.5 |
| mix_4_o5090 | 4318.9 | 259.1 | 301.1 | 179.4 | 98.8 | 102.1 | 96.4 | 159.6 | 102.4 | 153.2 |
| mix_4_o6090 | 4927.3 | 2045.8 | 2089.3 | 1574.4 | 535.2 | 539.0 | 538.0 | 653.2 | 539.3 | 539.8 |
| mix_4_o7090 | 4873.1 | 1893.2 | 1944.2 | 1303.0 | 499.6 | 506.0 | 506.4 | 614.9 | 511.1 | 512.8 |
| slow_5_o5090 | 5192.2 | 3259.3 | 3305.0 | 2500.9 | 707.6 | 720.3 | 723.6 | 1087.9 | 724.5 | 741.5 |
| slow_5_o6090 | 4688.2 | 1291.6 | 1343.5 | 897.2 | 374.4 | 377.5 | 376.8 | 466.9 | 378.1 | 377.0 |
| slow_5_o7090 | 4670.0 | 1246.5 | 1293.5 | 935.9 | 1390.3 | 1557.2 | 412.7 | 462.8 | 1544.2 | 380.5 |
| slow_6_o5090 | 4532.6 | 854.0 | 900.9 | 630.2 | 272.9 | 275.6 | 273.5 | 338.8 | 270.7 | 271.5 |
| slow_6_o6090 | 4682.2 | 1287.1 | 1331.8 | 987.0 | 375.2 | 377.3 | 378.4 | 471.4 | 378.5 | 380.4 |
| slow_6_o7090 | 4375.0 | 419.5 | 465.1 | 328.0 | 152.8 | 153.9 | 150.7 | 214.8 | 154.5 | 150.3 |

## Wrongly hidden pixels, shared (pooled over near, middle and far; the parity path of each scene)

- S160: 0.497 % of visible pixels.
- S640: 0.827 % of visible pixels.
- S160_mixed: 0.466 % of visible pixels.

## A/A control and mixed scene

- A/A control (draw_all_b against draw_all): median 1.00005, half-width 0.00006, ok True.
- The mixed scene (S160_mixed) is reported only and is not gated.
