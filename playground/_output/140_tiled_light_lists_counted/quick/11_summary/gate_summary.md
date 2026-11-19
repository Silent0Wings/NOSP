# 140_tiled_light_lists_counted - gate summary (quick run)

gate (idea 106's, copied): for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes, each with its own synthetic light set (128 point lights in a ball of the mesh's extent around its rig centre, drawn by a fixed seed) and its own networks (one per seed, trained on that mesh's synthetic views on its own far shells), on that mesh's held-out far cap views (idea 96's cap_far_rows, from idea 95's poses), where each view moves the light ball by a seeded offset within half the mesh's extent, so the lit tiles vary across the screen, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above the mesh's calibrated tau tested exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A run is BLOCKED, never a verdict, when on any mesh and seed the learned list is the same on every held-out view, keeps or drops every pair on every view, or skips no pair on any view, or when the exact list keeps less than 0.1 % or more than 50 % of the pairs on average. A PASS is recorded unearned when a tier's constant list or distance-rule list, each calibrated the same way, is at least as fast as the learned list. The holes (lights the exact test keeps that the learned list skips), the lit tiles and the exact kept share per shell are reported only, never gated.

COPIED from idea 106 2026-11-16 (owner request: does 106's gate survive with inference counted); the owner's to confirm; the counted line (inference or lookup + learned build vs exact build) is reported beside it, never gated (plan_tiled_light_lists_counted.md section 2).

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 1/1 pass).

| tier | meshes | learned build / exact (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | constant / exact | distance / exact | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| quick | 1 | 0.3972 | 0.3953 | 0.3991 | 0.9997 | 0.270 % | 1.2345 | 1.2337 | pass | no |

## With the inference counted (reported beside the gate, never gated)

Counted = view inputs + inference (or table lookup) + fallback decision + learned build, per view, timed in the same rounds as the gate's units; pooled worst seed over the tier's meshes, same CI. 'survives' = counted CI upper < 1.

| tier | arm | counted / exact | CI lower | CI upper | survives | hole share | keeps quality |
|---|---|---:|---:|---:|---|---:|---|
| quick | fp32 | 3.3891 | 3.3200 | 3.4554 | no | 1.34 % | yes |
| quick | fp16 | 3.4491 | 3.3885 | 3.4857 | no | 1.34 % | yes |
| quick | int8 | 2.4555 | 2.4171 | 2.4806 | no | 1.28 % | yes |
| quick | table | 0.9447 | 0.8870 | 0.9913 | yes | 0.04 % | yes |
| quick | small | 1.0729 | 1.0664 | 1.0792 | no | 0.45 % | yes |

## Per mesh: inference (or lookup) + learned build vs exact build

- quick_pair (quick): exact 60.7 us, learned build (idea 106's network) 24.1 us, gated ratio 0.3972; threads fp32_seed1337 1, fp16_seed1337 1, int8_seed1337 1
  - fp32: counted / exact 3.3891; per view features 0.3 us, lookup 0.0 us, infer 178.1 us, traverse 26.5 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.34 %
  - fp16: counted / exact 3.4491; per view features 0.3 us, lookup 0.0 us, infer 181.3 us, traverse 25.3 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.34 %
  - int8: counted / exact 2.4555; per view features 0.3 us, lookup 0.0 us, infer 120.6 us, traverse 25.8 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 1.28 %
  - table: counted / exact 0.9447; per view features 0.0 us, lookup 0.1 us, infer 0.0 us, traverse 59.0 us; paths model 0.0 %, table 13.9 %, exact 86.1 %; holes 0.04 %
  - small: counted / exact 1.0729; per view features 0.1 us, lookup 0.0 us, infer 33.0 us, traverse 32.2 us; paths model 99.1 %, table 0.0 %, exact 0.9 %; holes 0.45 %

## Checks (reported)

- Tool logits vs Python ONNX Runtime and table keys: see scores.json 'verify'.
- Phase sums vs gated per-call times (shared 5 % rule): 5 of 5 counted arms consistent; phases.csv: 10_score/phases.csv.

## What this does not say

- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.
- A counted sample repeats one view's path (inner-counted calls); a real frame calls it once, so caches are warmer here than in a frame.
- ONNX Runtime at more than one thread uses more cores than the single-thread exact build.
- 'Late' answers do not exist in this synchronous tool; the fallback covers out-of-range, empty and unsure views only.
- Quick runs use the quick pair, one seed and 3 timed rounds, and are never a verdict.
