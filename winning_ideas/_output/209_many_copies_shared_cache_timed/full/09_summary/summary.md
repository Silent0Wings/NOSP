# Idea 209: many copies of one mesh, shared cache (gate: shared against whole and live at every size)

Gate verdict: PASS (every scene size must satisfy whole_med < 1 and whole_hi < 1 and live_med < 1 and live_hi < 1: 2/2 pass).

## The four baselines (shared frame time over the baseline; median over paths; 95 % bootstrap upper end)

- whole (every copy drawn whole): beaten at both scene sizes: yes; S160: ratio 0.193, CI upper 0.241; S640: ratio 0.126, CI upper 0.161.
- live (the scene's live culling: the faster of live_frustum and live_hiz per scene size): beaten at both scene sizes: yes; S160: ratio 0.483, CI upper 0.624; S640: ratio 0.348, CI upper 0.462.
- live_frustum (obj_frustum: the per-object frustum test, CPU; reported): beaten at both scene sizes: yes; S160: ratio 0.483, CI upper 0.624; S640: ratio 0.348, CI upper 0.462.
- live_hiz (obj_frustum_pyr: the frustum test plus the depth pyramid, GPU; reported): beaten at both scene sizes: yes; S160: ratio 0.334, CI upper 0.546; S640: ratio 0.322, CI upper 0.447.
- per_copy (one cache per copy, same rule): beaten at both scene sizes: no; S160: ratio 1.003, CI upper 1.014; S640: ratio 1.010, CI upper 1.013.
- against winner 168's tables (tables_168: stored rows per mesh, multi-draw by group): beaten at both scene sizes: yes; S160: ratio 0.620, CI upper 0.844; S640: ratio 0.449, CI upper 0.598.
- The gated live baseline is the faster of live_frustum and live_hiz per scene size (pooled median frame time of this run): S160: live_frustum, S640: live_frustum.

## Reported arms (same runs; shared frame time over the arm)

- shared_fixed2 at S160: ratio 0.828, CI upper 0.978.
- shared_fixed2 at S640: ratio 0.831, CI upper 0.905.
- shared_old_net at S160: ratio 1.086, CI upper 1.101.
- shared_old_net at S640: ratio 1.031, CI upper 1.055.

## Stats per frame (medians over runs)

- S160 shared: kept 40.2, network answers 3.62, batches 0.38, hit rate 87.054 %, drawn whole 4.348 %, entries at end 128, bytes at end 3748352.
- S160 per_copy: kept 40.2, network answers 5.12, batches 0.50, hit rate 78.571 %, drawn whole 9.006 %, entries at end 177, bytes at end 5183268.
- S160 shared_fixed2: kept 40.2, network answers 4.88, batches 0.50, hit rate 75.893 %, drawn whole 8.696 %, entries at end 190, bytes at end 5563960.
- S160 shared_old_net: kept 40.2, network answers 3.62, batches 0.38, hit rate 87.054 %, drawn whole 4.348 %, entries at end 128, bytes at end 3748352.
- S640 shared: kept 165.0, network answers 8.62, batches 0.62, hit rate 82.424 %, drawn whole 11.667 %, entries at end 259, bytes at end 7584556.
- S640 per_copy: kept 165.0, network answers 16.00, batches 1.00, hit rate 37.178 %, drawn whole 47.652 %, entries at end 394, bytes at end 11537896.
- S640 shared_fixed2: kept 165.0, network answers 15.12, batches 1.00, hit rate 55.353 %, drawn whole 31.288 %, entries at end 419, bytes at end 12269996.
- S640 shared_old_net: kept 165.0, network answers 8.62, batches 0.62, hit rate 82.424 %, drawn whole 11.667 %, entries at end 259, bytes at end 7584556.
- S160_mixed shared: kept 43.1, network answers 5.50, batches 0.50, hit rate 76.727 %, drawn whole 11.014 %, entries at end 186, bytes at end 13556484.
- S160_mixed per_copy: kept 43.1, network answers 5.50, batches 0.50, hit rate 76.312 %, drawn whole 11.014 %, entries at end 190, bytes at end 13923040.
- S160_mixed shared_fixed2: kept 43.1, network answers 5.62, batches 0.50, hit rate 72.275 %, drawn whole 11.014 %, entries at end 216, bytes at end 16417024.
- S160_mixed shared_old_net: kept 43.1, network answers 5.50, batches 0.50, hit rate 76.727 %, drawn whole 11.014 %, entries at end 186, bytes at end 13556484.

## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)

- S160_mixed|per_copy: decide 73.2 %, answers (batch) 0.5 %, draw 12.7 %; GPU per frame 333824 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared: decide 73.6 %, answers (batch) 0.5 %, draw 11.7 %; GPU per frame 327168 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_fixed2: decide 71.0 %, answers (batch) 0.4 %, draw 10.6 %; GPU per frame 356096 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_old_net: decide 73.5 %, answers (batch) 0.5 %, draw 12.3 %; GPU per frame 329344 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|tables_168: decide 48.7 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 1028610 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|per_copy: decide 76.2 %, answers (batch) 0.5 %, draw 12.1 %; GPU per frame 209280 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared: decide 76.3 %, answers (batch) 0.5 %, draw 12.5 %; GPU per frame 205440 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_fixed2: decide 70.5 %, answers (batch) 0.5 %, draw 11.1 %; GPU per frame 241408 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_old_net: decide 75.9 %, answers (batch) 0.5 %, draw 12.9 %; GPU per frame 191872 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|tables_168: decide 51.7 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 366976 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|per_copy: decide 78.5 %, answers (batch) 0.2 %, draw 12.8 %; GPU per frame 508288 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared: decide 79.3 %, answers (batch) 0.2 %, draw 13.3 %; GPU per frame 504064 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_fixed2: decide 74.3 %, answers (batch) 2.3 %, draw 12.3 %; GPU per frame 556288 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_old_net: decide 79.5 %, answers (batch) 0.2 %, draw 13.4 %; GPU per frame 490112 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|tables_168: decide 54.1 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 1128830 ns (the GPU timer spans the sample; there is no GPU split per answer).
- whole, live_frustum and live_hiz: frame time only (their decision runs before the timer; no part split).
- cold pass (empty caches at the first frame), S160_mixed|per_copy: frame 852736 ns median.
- cold pass (empty caches at the first frame), S160_mixed|shared: frame 839680 ns median.
- cold pass (empty caches at the first frame), S160|per_copy: frame 360960 ns median.
- cold pass (empty caches at the first frame), S160|shared: frame 339712 ns median.
- cold pass (empty caches at the first frame), S640|per_copy: frame 1440770 ns median.
- cold pass (empty caches at the first frame), S640|shared: frame 1091840 ns median.
- Method: frame = max(GPU, decide + submit) for the shared arms, whose decision runs inside the GPU timer; the other arms keep max(GPU, submit) + decide. The gated numbers use primed caches: the frames before each sample are replayed untimed (--prime-frames, 64), the steady state of a running application. This is an addition of the main session to the plan's method. The cold pass is reported for shared and per_copy.
- Network: one dispatch per answer, all issued before any read-back, on the GPU. There is no CPU inference for this network (owner rule).

## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)

- S160_single shared: near_lt4 0.397 %, middle_4_to_9.5 0.323 %, far_gt9.5 0.856 %.
- S160_single per_copy: near_lt4 0.397 %, middle_4_to_9.5 0.323 %, far_gt9.5 0.860 %.
- S160_single shared_fixed2: near_lt4 0.397 %, middle_4_to_9.5 0.324 %, far_gt9.5 0.859 %.
- S160_single shared_old_net: near_lt4 0.473 %, middle_4_to_9.5 0.252 %, far_gt9.5 1.244 %.
- S640_single shared: near_lt4 0.000 %, middle_4_to_9.5 0.063 %, far_gt9.5 1.244 %.
- S640_single per_copy: near_lt4 0.000 %, middle_4_to_9.5 0.063 %, far_gt9.5 1.213 %.
- S640_single shared_fixed2: near_lt4 0.000 %, middle_4_to_9.5 0.061 %, far_gt9.5 1.215 %.
- S640_single shared_old_net: near_lt4 0.000 %, middle_4_to_9.5 0.164 %, far_gt9.5 1.604 %.
- S160_mixed shared: near_lt4 0.025 %, middle_4_to_9.5 0.607 %, far_gt9.5 3.002 %.
- S160_mixed per_copy: near_lt4 0.025 %, middle_4_to_9.5 0.607 %, far_gt9.5 3.002 %.
- S160_mixed shared_fixed2: near_lt4 0.025 %, middle_4_to_9.5 0.608 %, far_gt9.5 2.996 %.
- S160_mixed shared_old_net: near_lt4 0.025 %, middle_4_to_9.5 0.522 %, far_gt9.5 3.031 %.

- S160: the host decision (lookups, ranking, camera work) is the larger part of shared's host time (76.3 %).
- S640: the host decision (lookups, ranking, camera work) is the larger part of shared's host time (79.3 %).

Scope: copies moved and rotated; no stretch (non-uniform scale), no deformation; a copy hidden behind a different object is left to the scene's depth test.
Live is the per-object frustum culling of the tool's scene mode on the CPU; this tool has no depth-pyramid arm.


## Paths

- S160_single: 27 test paths used; none skipped.
- S640_single: 27 test paths used; none skipped.
- S160_mixed: 27 test paths used; none skipped.

## Per-path median frame time, S160 (microseconds)

| path | whole | live_frustum | live_hiz (not built) | tables_168 (not built) | per_copy | shared |
|---|---:|---:|---:|---:|---:|---:|
| fast_7_o5090 | 1212.2 | - | 456.9 | 327.7 | 288.9 | 205.6 |
| fast_7_o6090 | 1343.0 | - | 842.9 | 615.9 | 2284.8 | 374.8 |
| fast_7_o7090 | 1190.5 | - | 397.8 | 257.1 | 490.2 | 216.4 |
| fast_8_o5090 | 1268.7 | - | 631.7 | 423.5 | 294.0 | 305.8 |
| fast_8_o6090 | 1191.0 | - | 410.0 | 285.6 | 205.7 | 206.7 |
| fast_8_o7090 | 1232.5 | - | 549.9 | 398.6 | 402.0 | 406.4 |
| inplace_9_o5090 | 1067.3 | - | 50.4 | 3.4 | 10.6 | 10.6 |
| inplace_9_o6090 | 1136.4 | - | 267.0 | 197.9 | 147.3 | 148.2 |
| inplace_9_o7090 | 1210.0 | - | 457.2 | 292.8 | 123.9 | 124.7 |
| mix_1_o5090 | 1361.8 | - | 892.0 | 605.7 | 258.2 | 256.1 |
| mix_1_o6090 | 1185.4 | - | 381.3 | 228.5 | 120.7 | 253.2 |
| mix_1_o7090 | 1247.1 | - | 540.4 | 373.7 | 1364.4 | 1216.6 |
| mix_2_o5090 | 1216.2 | - | 468.0 | 321.1 | 584.0 | 262.9 |
| mix_2_o6090 | 1362.3 | - | 878.8 | 664.9 | 257.4 | 261.5 |
| mix_2_o7090 | 1146.9 | - | 272.0 | 174.8 | 89.1 | 88.1 |
| mix_3_o5090 | 1083.5 | - | 108.3 | 65.9 | 67.0 | 68.3 |
| mix_3_o6090 | 1520.2 | - | 1347.5 | 961.5 | 369.7 | 372.0 |
| mix_3_o7090 | 1247.8 | - | 549.8 | 376.1 | 161.0 | 161.2 |
| mix_4_o5090 | 1535.0 | - | 1394.7 | 1021.6 | 381.1 | 381.2 |
| mix_4_o6090 | 1186.6 | - | 400.0 | 288.7 | 131.7 | 131.2 |
| mix_4_o7090 | 1211.3 | - | 460.4 | 264.0 | 430.0 | 438.5 |
| slow_5_o5090 | 1291.3 | - | 692.5 | 508.9 | 204.9 | 204.4 |
| slow_5_o6090 | 1443.7 | - | 1140.8 | 848.3 | 2294.4 | 2226.2 |
| slow_5_o7090 | 1084.4 | - | 118.3 | 57.0 | 31.6 | 32.3 |
| slow_6_o5090 | 1349.9 | - | 861.9 | 683.5 | 909.3 | 265.2 |
| slow_6_o6090 | 1434.2 | - | 1096.7 | 784.9 | 295.7 | 300.0 |
| slow_6_o7090 | 1520.2 | - | 1343.5 | 981.1 | 344.2 | 348.4 |

Shared faster on: whole 26 of 27 paths; live_frustum 0 of 27; per_copy 11 of 27. (live_hiz and tables_168: not built.)

## Per-path median frame time, S640 (microseconds)

| path | whole | live_frustum | live_hiz (not built) | tables_168 (not built) | per_copy | shared |
|---|---:|---:|---:|---:|---:|---:|
| fast_7_o5090 | 4968.2 | - | 2267.2 | 1779.2 | 7058.2 | 1389.8 |
| fast_7_o6090 | 4579.8 | - | 1105.2 | 795.1 | 9420.1 | 5345.9 |
| fast_7_o7090 | 4868.7 | - | 1885.7 | 1365.6 | 8082.8 | 619.6 |
| fast_8_o5090 | 4687.1 | - | 1326.7 | 993.1 | 1124.7 | 592.0 |
| fast_8_o6090 | 4729.1 | - | 1445.3 | 1119.7 | 3817.5 | 3765.8 |
| fast_8_o7090 | 4925.6 | - | 2061.5 | 1537.5 | 2325.5 | 740.2 |
| inplace_9_o5090 | 4494.2 | - | 808.5 | 585.6 | 205.4 | 206.1 |
| inplace_9_o6090 | 5331.4 | - | 3509.4 | 2709.1 | 811.9 | 827.0 |
| inplace_9_o7090 | 4743.0 | - | 1670.7 | 1318.5 | 377.3 | 376.6 |
| mix_1_o5090 | 4941.1 | - | 2131.0 | 1558.6 | 538.2 | 544.1 |
| mix_1_o6090 | 4594.4 | - | 1050.5 | 744.1 | 301.1 | 302.7 |
| mix_1_o7090 | 4911.2 | - | 2024.4 | 1558.5 | 9164.3 | 4222.9 |
| mix_2_o5090 | 5241.4 | - | 3262.3 | 2431.2 | 2529.0 | 3036.6 |
| mix_2_o6090 | 5058.0 | - | 2577.1 | 1923.2 | 622.1 | 637.1 |
| mix_2_o7090 | 4636.6 | - | 1202.5 | 937.1 | 328.7 | 330.9 |
| mix_3_o5090 | 4811.8 | - | 1740.4 | 1310.1 | 4764.3 | 1992.0 |
| mix_3_o6090 | 5687.1 | - | 4844.8 | 3638.3 | 5954.9 | 10336.7 |
| mix_3_o7090 | 4352.7 | - | 415.3 | 297.5 | 132.0 | 133.4 |
| mix_4_o5090 | 4316.6 | - | 298.8 | 179.6 | 98.2 | 101.1 |
| mix_4_o6090 | 4926.9 | - | 2089.5 | 1570.7 | 533.5 | 538.6 |
| mix_4_o7090 | 4868.9 | - | 1940.5 | 1303.5 | 499.7 | 508.9 |
| slow_5_o5090 | 5191.4 | - | 3302.3 | 2500.7 | 708.5 | 720.1 |
| slow_5_o6090 | 4687.6 | - | 1341.0 | 895.9 | 373.6 | 377.6 |
| slow_5_o7090 | 4666.2 | - | 1290.6 | 935.4 | 1367.2 | 1433.5 |
| slow_6_o5090 | 4531.3 | - | 899.2 | 631.8 | 272.3 | 274.2 |
| slow_6_o6090 | 4679.8 | - | 1327.4 | 987.8 | 375.4 | 377.6 |
| slow_6_o7090 | 4372.7 | - | 459.6 | 326.9 | 152.8 | 154.4 |

Shared faster on: whole 25 of 27 paths; live_frustum 0 of 27; per_copy 9 of 27. (live_hiz and tables_168: not built.)

## Wrongly hidden pixels, shared (pooled over near, middle and far; the parity path of each scene)

- S160: 0.497 % of visible pixels.
- S640: 0.827 % of visible pixels.
- S160_mixed: 0.466 % of visible pixels.

## Stats per frame: warm (as timed) and cold

- S160 shared, warm (as timed): hit rate 87.054 %, answers per frame 3.62, drawn whole 4.348 %, entries 128.00, bytes 3748352.00; cold: hit rate 73.661 %, answers per frame 4.62, drawn whole 7.453 %, entries 37.00.
- S160 per_copy, warm (as timed): hit rate 78.571 %, answers per frame 5.12, drawn whole 9.006 %, entries 177.00, bytes 5183268.00; cold: hit rate 71.429 %, answers per frame 5.25, drawn whole 9.627 %, entries 42.00.
- S640 shared, warm (as timed): hit rate 82.424 %, answers per frame 8.62, drawn whole 11.667 %, entries 259.00, bytes 7584556.00; cold: hit rate 44.625 %, answers per frame 12.88, drawn whole 35.985 %, entries 103.00.
- S640 per_copy, warm (as timed): hit rate 37.178 %, answers per frame 16.00, drawn whole 47.652 %, entries 394.00, bytes 11537896.00; cold: hit rate 28.149 %, answers per frame 16.00, drawn whole 56.364 %, entries 128.00.
