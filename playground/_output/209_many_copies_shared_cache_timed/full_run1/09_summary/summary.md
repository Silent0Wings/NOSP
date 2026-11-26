# Idea 209: many copies of one mesh, shared cache (gate: shared against whole and live at every size)

Gate verdict: FAIL (every scene size must satisfy whole_med < 1 and whole_hi < 1 and live_med < 1 and live_hi < 1: 1/2 pass).

## The four baselines (shared frame time over the baseline; median over paths; 95 % bootstrap upper end)

- whole (every copy drawn whole): beaten at both scene sizes: yes; S160: ratio 0.205, CI upper 0.358; S640: ratio 0.105, CI upper 0.320.
- live (the scene's live culling: the faster of live_frustum and live_hiz per scene size): beaten at both scene sizes: no; S160: ratio 0.592, CI upper 1.186; S640: ratio 0.289, CI upper 0.732.
- live_frustum (obj_frustum: the per-object frustum test, CPU; reported): beaten at both scene sizes: no; S160: ratio 0.592, CI upper 1.186; S640: ratio 0.289, CI upper 0.732.
- live_hiz (obj_frustum_pyr: the frustum test plus the depth pyramid, GPU; reported): beaten at both scene sizes: no; S160: ratio 0.520, CI upper 1.039; S640: ratio 0.280, CI upper 0.717.
- per_copy (one cache per copy, same rule): beaten at both scene sizes: no; S160: ratio 1.004, CI upper 1.261; S640: ratio 1.013, CI upper 1.015.
- against winner 168's tables (tables_168: stored rows per mesh, multi-draw by group): beaten at both scene sizes: no; S160: ratio 0.706, CI upper 1.527; S640: ratio 0.374, CI upper 0.899.
- The gated live baseline is the faster of live_frustum and live_hiz per scene size (pooled median frame time of this run): S160: live_frustum, S640: live_frustum.

## Reported arms (same runs; shared frame time over the arm)

- shared_fixed2 at S160: ratio 0.955, CI upper 1.023.
- shared_fixed2 at S640: ratio 0.566, CI upper 0.998.
- shared_old_net at S160: ratio 1.089, CI upper 1.242.
- shared_old_net at S640: ratio 1.023, CI upper 1.075.

## Stats per frame (medians over runs)

- S160 shared: kept 33.5, network answers 4.00, batches 0.38, hit rate 80.009 %, drawn whole 7.090 %, entries at end 32, bytes at end 937088.
- S160 per_copy: kept 33.5, network answers 4.31, batches 0.38, hit rate 79.089 %, drawn whole 8.022 %, entries at end 34, bytes at end 1010298.
- S160 shared_fixed2: kept 33.5, network answers 4.31, batches 0.44, hit rate 79.089 %, drawn whole 8.022 %, entries at end 34, bytes at end 1010298.
- S160 shared_old_net: kept 33.5, network answers 4.00, batches 0.38, hit rate 80.009 %, drawn whole 7.090 %, entries at end 32, bytes at end 937088.
- S640 shared: kept 188.8, network answers 13.62, batches 0.94, hit rate 45.937 %, drawn whole 42.682 %, entries at end 109, bytes at end 3191956.
- S640 per_copy: kept 188.8, network answers 16.00, batches 1.00, hit rate 30.231 %, drawn whole 61.921 %, entries at end 128, bytes at end 3748352.
- S640 shared_fixed2: kept 188.8, network answers 16.00, batches 1.00, hit rate 31.535 %, drawn whole 60.199 %, entries at end 128, bytes at end 3748352.
- S640 shared_old_net: kept 188.8, network answers 13.62, batches 0.94, hit rate 45.937 %, drawn whole 42.682 %, entries at end 109, bytes at end 3191956.
- S160_mixed shared: kept 37.1, network answers 4.88, batches 0.44, hit rate 77.421 %, drawn whole 9.428 %, entries at end 39, bytes at end 3154006.
- S160_mixed per_copy: kept 37.1, network answers 4.88, batches 0.44, hit rate 77.421 %, drawn whole 9.428 %, entries at end 39, bytes at end 3154006.
- S160_mixed shared_fixed2: kept 37.1, network answers 4.88, batches 0.44, hit rate 77.421 %, drawn whole 9.428 %, entries at end 39, bytes at end 3154006.
- S160_mixed shared_old_net: kept 37.1, network answers 4.88, batches 0.44, hit rate 77.421 %, drawn whole 9.428 %, entries at end 39, bytes at end 3154006.

## Time by part per frame (host ns medians over the timed rounds; shares of the sum of host parts)

- S160_mixed|per_copy: decide 73.4 %, answers (batch) 0.6 %, draw 11.6 %; GPU per frame 263104 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared: decide 73.2 %, answers (batch) 0.6 %, draw 11.6 %; GPU per frame 272064 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_fixed2: decide 73.7 %, answers (batch) 2.0 %, draw 11.7 %; GPU per frame 266560 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|shared_old_net: decide 72.8 %, answers (batch) 0.6 %, draw 11.6 %; GPU per frame 269312 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160_mixed|tables_168: decide 48.9 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 781504 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|per_copy: decide 72.7 %, answers (batch) 0.6 %, draw 11.9 %; GPU per frame 172736 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared: decide 72.6 %, answers (batch) 0.6 %, draw 11.6 %; GPU per frame 178944 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_fixed2: decide 72.5 %, answers (batch) 1.2 %, draw 12.0 %; GPU per frame 195584 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|shared_old_net: decide 72.2 %, answers (batch) 0.6 %, draw 11.8 %; GPU per frame 165184 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S160|tables_168: decide 53.2 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 303296 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|per_copy: decide 83.9 %, answers (batch) 0.2 %, draw 12.4 %; GPU per frame 537344 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared: decide 82.9 %, answers (batch) 0.2 %, draw 13.0 %; GPU per frame 524800 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_fixed2: decide 82.9 %, answers (batch) 1.6 %, draw 12.1 %; GPU per frame 575616 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|shared_old_net: decide 82.3 %, answers (batch) 0.2 %, draw 13.5 %; GPU per frame 524288 ns (the GPU timer spans the sample; there is no GPU split per answer).
- S640|tables_168: decide 53.0 %, answers (batch) 0.0 %, draw 0.0 %; GPU per frame 1250110 ns (the GPU timer spans the sample; there is no GPU split per answer).
- whole, live_frustum and live_hiz: frame time only (their decision runs before the timer; no part split).
- cold pass (empty caches at the first frame), S160_mixed|per_copy: frame 613696 ns median.
- cold pass (empty caches at the first frame), S160_mixed|shared: frame 630016 ns median.
- cold pass (empty caches at the first frame), S160|per_copy: frame 289536 ns median.
- cold pass (empty caches at the first frame), S160|shared: frame 281728 ns median.
- cold pass (empty caches at the first frame), S640|per_copy: frame 1591875 ns median.
- cold pass (empty caches at the first frame), S640|shared: frame 1247805 ns median.
- Method: frame = max(GPU, decide + submit) for the shared arms, whose decision runs inside the GPU timer; the other arms keep max(GPU, submit) + decide. The gated numbers use primed caches: the frames before each sample are replayed untimed (--prime-frames, 64), the steady state of a running application. This is an addition of the main session to the plan's method. The cold pass is reported for shared and per_copy.
- Network: one dispatch per answer, all issued before any read-back, on the GPU. There is no CPU inference for this network (owner rule).

## Holes by distance band (wrongly hidden pixels over visible pixels, weighted by screen pixels; reported only)

- S160_single shared: near_lt4 0.021 %, middle_4_to_9.5 0.137 %, far_gt9.5 0.704 %.
- S160_single per_copy: near_lt4 0.021 %, middle_4_to_9.5 0.137 %, far_gt9.5 0.709 %.
- S160_single shared_fixed2: near_lt4 0.021 %, middle_4_to_9.5 0.136 %, far_gt9.5 0.707 %.
- S160_single shared_old_net: near_lt4 0.044 %, middle_4_to_9.5 0.194 %, far_gt9.5 0.870 %.
- S640_single shared: near_lt4 0.012 %, middle_4_to_9.5 0.201 %, far_gt9.5 1.224 %.
- S640_single per_copy: near_lt4 0.012 %, middle_4_to_9.5 0.201 %, far_gt9.5 1.226 %.
- S640_single shared_fixed2: near_lt4 0.012 %, middle_4_to_9.5 0.200 %, far_gt9.5 1.228 %.
- S640_single shared_old_net: near_lt4 0.037 %, middle_4_to_9.5 0.274 %, far_gt9.5 1.513 %.
- S160_mixed shared: near_lt4 0.065 %, middle_4_to_9.5 1.322 %, far_gt9.5 1.623 %.
- S160_mixed per_copy: near_lt4 0.065 %, middle_4_to_9.5 1.322 %, far_gt9.5 1.623 %.
- S160_mixed shared_fixed2: near_lt4 0.065 %, middle_4_to_9.5 1.316 %, far_gt9.5 1.606 %.
- S160_mixed shared_old_net: near_lt4 0.065 %, middle_4_to_9.5 1.322 %, far_gt9.5 1.672 %.

- S160: the host decision (lookups, ranking, camera work) is the larger part of shared's host time (72.6 %).
- S640: the host decision (lookups, ranking, camera work) is the larger part of shared's host time (82.9 %).

Scope: copies moved and rotated; no stretch (non-uniform scale), no deformation; a copy hidden behind a different object is left to the scene's depth test.
Live is the per-object frustum culling of the tool's scene mode on the CPU; this tool has no depth-pyramid arm.

