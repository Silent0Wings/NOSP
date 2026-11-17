# 140_tiled_light_lists_counted - gate summary (full run)

gate (idea 106's, copied): for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

COPIED from idea 106 2026-11-16 (owner request: does 106's gate survive with inference counted); the owner's to confirm; the counted line (inference or lookup + learned build vs exact build) is reported beside it, never gated (plan_tiled_light_lists_counted.md section 2).

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

| tier | meshes | learned build / exact (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | constant / exact | distance / exact | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| T100k | 3 | 0.3860 | 0.3851 | 0.3869 | 0.9997 | 0.059 % | 1.2347 | 1.2344 | pass | no |
| T250k | 3 | 0.3986 | 0.3974 | 0.3998 | 0.9998 | 0.056 % | 1.2344 | 1.2356 | pass | no |
| T500k | 3 | 0.4026 | 0.4014 | 0.4038 | 1.0002 | 0.074 % | 1.2341 | 1.2356 | pass | no |

## With the inference counted (reported beside the gate, never gated)

Counted = view inputs + inference (or table lookup) + fallback decision + learned build, per view, timed in the same rounds as the gate's units; pooled worst seed over the tier's meshes, same CI. 'survives' = counted CI upper < 1.

| tier | arm | counted / exact | CI lower | CI upper | survives | hole share | keeps quality |
|---|---|---:|---:|---:|---|---:|---|
| T100k | fp32 | 3.3741 | 3.3654 | 3.3912 | no | 1.18 % | yes |
| T100k | fp16 | 3.4468 | 3.4376 | 3.4563 | no | 1.18 % | yes |
| T100k | int8 | 2.4499 | 2.4406 | 2.4663 | no | 1.15 % | yes |
| T100k | table | 0.9290 | 0.8787 | 0.9836 | yes | 0.10 % | yes |
| T100k | small | 1.0309 | 1.0277 | 1.0341 | no | 0.27 % | yes |
| T250k | fp32 | 3.4127 | 3.4028 | 3.4243 | no | 0.83 % | yes |
| T250k | fp16 | 3.4769 | 3.4675 | 3.4892 | no | 0.83 % | yes |
| T250k | int8 | 2.4674 | 2.4620 | 2.4800 | no | 0.79 % | yes |
| T250k | table | 0.9696 | 0.9160 | 1.0128 | no | 0.01 % | yes |
| T250k | small | 1.0491 | 1.0461 | 1.0518 | no | 0.19 % | yes |
| T500k | fp32 | 3.3541 | 3.3456 | 3.3630 | no | 1.42 % | yes |
| T500k | fp16 | 3.4307 | 3.4222 | 3.4541 | no | 1.42 % | yes |
| T500k | int8 | 2.4452 | 2.4386 | 2.4557 | no | 1.34 % | yes |
| T500k | table | 0.9280 | 0.8927 | 0.9796 | yes | 0.09 % | yes |
| T500k | small | 1.0542 | 1.0501 | 1.0579 | no | 0.37 % | yes |

## Per mesh: inference (or lookup) + learned build vs exact build

- T100k_3 (T100k): exact 61.0 us, learned build (idea 106's network) 24.1 us, gated ratio 0.3986; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3650; per view features 0.3 us, lookup 0.0 us, infer 177.5 us, traverse 28.3 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.13 %
  - fp16: counted / exact 3.4170; per view features 0.3 us, lookup 0.0 us, infer 180.7 us, traverse 24.9 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.13 %
  - int8: counted / exact 2.4499; per view features 0.3 us, lookup 0.0 us, infer 121.7 us, traverse 25.8 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.09 %
  - table: counted / exact 0.9775; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 60.8 us; paths model 0.0 %, table 9.3 %, exact 90.7 %; holes 0.12 %
  - small: counted / exact 1.0309; per view features 0.1 us, lookup 0.0 us, infer 29.8 us, traverse 32.9 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 0.33 %
- T100k_1 (T100k): exact 60.9 us, learned build (idea 106's network) 23.4 us, gated ratio 0.3840; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3741; per view features 0.3 us, lookup 0.0 us, infer 179.2 us, traverse 26.9 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.62 %
  - fp16: counted / exact 3.4468; per view features 0.3 us, lookup 0.0 us, infer 183.5 us, traverse 23.7 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.62 %
  - int8: counted / exact 2.4455; per view features 0.3 us, lookup 0.0 us, infer 123.0 us, traverse 24.7 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.58 %
  - table: counted / exact 0.9178; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 57.0 us; paths model 0.0 %, table 16.7 %, exact 83.3 %; holes 0.12 %
  - small: counted / exact 1.0780; per view features 0.1 us, lookup 0.0 us, infer 30.5 us, traverse 34.8 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.18 %
- T100k_2 (T100k): exact 60.6 us, learned build (idea 106's network) 22.9 us, gated ratio 0.3860; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3972; per view features 0.3 us, lookup 0.0 us, infer 180.8 us, traverse 26.0 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.79 %
  - fp16: counted / exact 3.4920; per view features 0.3 us, lookup 0.0 us, infer 185.0 us, traverse 23.2 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.79 %
  - int8: counted / exact 2.4673; per view features 0.3 us, lookup 0.0 us, infer 123.7 us, traverse 23.8 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.78 %
  - table: counted / exact 0.9290; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 56.9 us; paths model 0.0 %, table 13.9 %, exact 86.1 %; holes 0.06 %
  - small: counted / exact 0.9802; per view features 0.1 us, lookup 0.0 us, infer 30.0 us, traverse 28.4 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.29 %
- T250k_3 (T250k): exact 60.8 us, learned build (idea 106's network) 24.0 us, gated ratio 0.3986; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3844; per view features 0.3 us, lookup 0.0 us, infer 179.4 us, traverse 28.3 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.08 %
  - fp16: counted / exact 3.4427; per view features 0.3 us, lookup 0.0 us, infer 181.8 us, traverse 24.7 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.08 %
  - int8: counted / exact 2.4631; per view features 0.3 us, lookup 0.0 us, infer 122.5 us, traverse 25.5 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.05 %
  - table: counted / exact 0.9696; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 60.1 us; paths model 0.0 %, table 10.2 %, exact 89.8 %; holes 0.02 %
  - small: counted / exact 1.0491; per view features 0.1 us, lookup 0.0 us, infer 29.8 us, traverse 33.9 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 0.11 %
- T250k_2 (T250k): exact 60.7 us, learned build (idea 106's network) 25.3 us, gated ratio 0.4253; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.4386; per view features 0.4 us, lookup 0.0 us, infer 180.8 us, traverse 30.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.42 %
  - fp16: counted / exact 3.5121; per view features 0.3 us, lookup 0.0 us, infer 185.4 us, traverse 26.1 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.42 %
  - int8: counted / exact 2.5139; per view features 0.3 us, lookup 0.0 us, infer 123.6 us, traverse 27.2 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.39 %
  - table: counted / exact 1.0050; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 62.1 us; paths model 0.0 %, table 4.6 %, exact 95.4 %; holes 0.00 %
  - small: counted / exact 1.0429; per view features 0.1 us, lookup 0.0 us, infer 30.1 us, traverse 33.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.14 %
- T250k_1 (T250k): exact 60.6 us, learned build (idea 106's network) 23.7 us, gated ratio 0.3926; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.4127; per view features 0.3 us, lookup 0.0 us, infer 180.5 us, traverse 27.8 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.98 %
  - fp16: counted / exact 3.4769; per view features 0.3 us, lookup 0.0 us, infer 184.1 us, traverse 24.1 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.98 %
  - int8: counted / exact 2.4674; per view features 0.3 us, lookup 0.0 us, infer 122.9 us, traverse 25.2 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.95 %
  - table: counted / exact 0.9539; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 59.3 us; paths model 0.0 %, table 12.0 %, exact 88.0 %; holes 0.00 %
  - small: counted / exact 1.0520; per view features 0.1 us, lookup 0.0 us, infer 30.4 us, traverse 33.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.33 %
- T500k_3 (T500k): exact 60.9 us, learned build (idea 106's network) 24.4 us, gated ratio 0.4152; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.4318; per view features 0.3 us, lookup 0.0 us, infer 180.7 us, traverse 29.2 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.80 %
  - fp16: counted / exact 3.4978; per view features 0.3 us, lookup 0.0 us, infer 183.9 us, traverse 24.8 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.80 %
  - int8: counted / exact 2.5166; per view features 0.3 us, lookup 0.0 us, infer 123.8 us, traverse 26.1 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.69 %
  - table: counted / exact 0.9746; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 60.3 us; paths model 0.0 %, table 12.0 %, exact 88.0 %; holes 0.08 %
  - small: counted / exact 1.0579; per view features 0.1 us, lookup 0.0 us, infer 30.0 us, traverse 34.6 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.53 %
- T500k_1 (T500k): exact 61.9 us, learned build (idea 106's network) 24.2 us, gated ratio 0.4026; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3541; per view features 0.3 us, lookup 0.0 us, infer 179.3 us, traverse 28.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.22 %
  - fp16: counted / exact 3.4307; per view features 0.3 us, lookup 0.0 us, infer 183.7 us, traverse 24.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.22 %
  - int8: counted / exact 2.4452; per view features 0.3 us, lookup 0.0 us, infer 122.7 us, traverse 25.6 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 1.16 %
  - table: counted / exact 0.9280; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 58.1 us; paths model 0.0 %, table 15.7 %, exact 84.3 %; holes 0.04 %
  - small: counted / exact 1.0542; per view features 0.1 us, lookup 0.0 us, infer 30.1 us, traverse 34.3 us; paths model 100.0 %, table 0.0 %, exact 0.0 %; holes 0.32 %
- T500k_2 (T500k): exact 61.8 us, learned build (idea 106's network) 24.0 us, gated ratio 0.4006; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1, fp32_seed2024 1, fp16_seed2024 1, int8_seed2024 1, fp32_seed7 1, fp16_seed7 1, int8_seed7 1
  - fp32: counted / exact 3.3255; per view features 0.3 us, lookup 0.0 us, infer 177.6 us, traverse 28.6 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.24 %
  - fp16: counted / exact 3.4219; per view features 0.3 us, lookup 0.0 us, infer 183.4 us, traverse 24.9 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.24 %
  - int8: counted / exact 2.4355; per view features 0.3 us, lookup 0.0 us, infer 122.6 us, traverse 26.1 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.18 %
  - table: counted / exact 0.9237; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 57.9 us; paths model 0.0 %, table 17.6 %, exact 82.4 %; holes 0.15 %
  - small: counted / exact 1.0321; per view features 0.1 us, lookup 0.0 us, infer 30.0 us, traverse 34.2 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 0.27 %

## Checks (reported)

- Tool logits vs Python ONNX Runtime and table keys: see scores.json 'verify'.
- Phase sums vs gated per-call times (shared 5 % rule): 135 of 135 counted arms consistent; phases.csv: 10_score/phases.csv.

## What this does not say

- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.
- A counted sample repeats one view's path (inner-counted calls); a real frame calls it once, so caches are warmer here than in a frame.
- ONNX Runtime at more than one thread uses more cores than the single-thread exact build.
- 'Late' answers do not exist in this synchronous tool; the fallback covers out-of-range, empty and unsure views only.
- Quick runs use the quick pair, one seed and 3 timed rounds, and are never a verdict.
