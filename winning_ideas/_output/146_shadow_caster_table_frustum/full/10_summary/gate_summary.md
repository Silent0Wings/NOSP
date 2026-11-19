# 146_shadow_caster_table_frustum - gate summary (full run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the shadow-map pass with the pose table (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; each listed group's box is tested against the light frustum, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the light-frustum test alone) / the same sum for light-frustum culling (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the same ratio against the box-tree light-frustum culling (the light frustum's test walked over a bounding-volume hierarchy of the group boxes, built once per mesh, keeping the same groups as the flat test) < 1, and the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The frame cost of a pose counts everything on both sides: the GPU time of one depth-only pass drawing the kept groups as merged ranges of one resident vertex buffer with one multi-draw call, plus the CPU time of the whole decision (the frustum planes, the table lookup, the box tests, merging the kept groups into ranges) and the CPU time of handing the ranges to the GPU (the multi-draw call), all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if a table changes nothing beyond the light frustum on a mesh and seed, or if the room pre-check (the frame cost of the exact visible groups, the oracle, against the light frustum's, timed before the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a one-cell table (the same groups for every pose, tested against the light frustum) is at least as fast as the pose table. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle and the split of the frame cost are reported only, never a reason to stop the run.

DECLARED: confirmed by the owner 2026-11-18 (multiple choice): the table must beat the flat and the box-tree frustum baselines. Gate first declared 2026-11-17 by the builder from the owner's brief for idea 109's fixed variant (keep list AND light frustum, a table over light poses, more light poses, every decision and hand-off cost counted, holes reported and not gated), before any run (plan_shadow_caster_table_frustum.md section 2).

Seeds of this run (each draws the training light poses of one table): 4242, 9001, 31337. Training light poses per seed: 4096 directions x 2 shells; table: 16 x 16 direction bins x 2 shell bins, at least 4 poses per filled cell; miss path: the light frustum alone.

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_frustum < 1 and ci_upper_vs_frustum < 1 and median_ratio_vs_frustum_tree < 1 and ci_upper_vs_frustum_tree < 1: 3/3 pass).

| tier | meshes | table / flat frustum | table / box tree | box tree / flat | CI upper: table / flat | CI upper: table / tree | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.5133 | 0.3268 | 1.5777 | 0.5478 | 0.3462 | 1.0001 | 0.015 % | pass |
| T250k | 3 | 0.4931 | 0.2919 | 1.8159 | 0.5195 | 0.3069 | 1.0000 | 0.013 % | pass |
| T500k | 3 | 0.4535 | 0.1901 | 2.3741 | 0.4672 | 0.1966 | 1.0001 | 0.016 % | pass |

In plain words, per tier:

- T100k: the table is 48.7 % faster than the flat frustum and 67.3 % faster than the box tree; the box tree is 57.8 % slower than the flat frustum.
- T250k: the table is 50.7 % faster than the flat frustum and 70.8 % faster than the box tree; the box tree is 81.6 % slower than the flat frustum.
- T500k: the table is 54.7 % faster than the flat frustum and 81.0 % faster than the box tree; the box tree is 137.4 % slower than the flat frustum.

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.

## Room pre-check (timed before the long stages, reported)

| tier | room: oracle cheaper than the flat frustum by | oracle / flat | room against the box tree (reported) | box tree / flat |
|---|---:|---:|---:|---:|
| T100k | 63.53 % | 0.3647 | 77.45 % | 1.5535 |
| T250k | 67.11 % | 0.3289 | 81.08 % | 1.7615 |
| T500k | 72.11 % | 0.2789 | 87.88 % | 2.2846 |

## Per tier, reported with the gate (never gated)

| tier | oracle vs flat | one-cell table vs flat | table vs flat, GPU pass only | table vs box tree, GPU pass only | table vs whole mesh | flat vs whole mesh |
|---|---|---|---|---|---|---|
| T100k | 64.5 % faster | 4.9 % slower | 36.4 % faster | 36.4 % faster | 40.9 % faster | 9.0 % slower |
| T250k | 67.9 % faster | 6.0 % slower | 44.0 % faster | 44.0 % faster | 43.8 % faster | 17.7 % slower |
| T500k | 72.7 % faster | 2.2 % faster | 53.3 % faster | 53.3 % faster | 51.7 % faster | 11.8 % slower |

## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)

| mesh | groups | flat frustum: GPU + decision + hand-off = frame | box tree: frame | table (seed 4242): GPU + decision + hand-off = frame | table decision p95 | oracle frame | worst-seed table / flat | worst-seed table / tree |
|---|---:|---|---:|---|---:|---:|---:|---:|
| T100k_3 | 1372 | 13.17 + 8.94 + 0.37 = 22.48 | 35.46 | 7.39 + 1.65 + 0.36 = 9.40 | 1.75 | 7.46 | 0.4182 | 0.2651 |
| T100k_1 | 1464 | 8.84 + 7.88 + 0.42 = 17.14 | 26.92 | 5.63 + 2.78 + 0.39 = 8.80 | 2.92 | 6.32 | 0.5133 | 0.3268 |
| T100k_2 | 1902 | 14.51 + 11.22 + 0.51 = 26.25 | 43.45 | 9.28 + 4.98 + 0.47 = 14.73 | 5.27 | 9.31 | 0.5624 | 0.3397 |
| T250k_3 | 3177 | 33.92 + 21.70 + 0.55 = 56.17 | 101.99 | 18.99 + 10.97 + 0.68 = 30.64 | 11.33 | 18.29 | 0.5455 | 0.3004 |
| T250k_2 | 3284 | 27.38 + 20.14 + 0.63 = 48.14 | 89.89 | 14.22 + 8.08 + 0.69 = 22.98 | 8.35 | 14.60 | 0.4774 | 0.2557 |
| T250k_1 | 3315 | 19.11 + 17.56 + 0.70 = 37.36 | 63.12 | 10.90 + 6.94 + 0.57 = 18.42 | 7.18 | 12.00 | 0.4931 | 0.2919 |
| T500k_3 | 6308 | 57.98 + 40.73 + 0.90 = 99.61 | 237.63 | 27.05 + 16.97 + 1.14 = 45.17 | 17.66 | 27.23 | 0.4535 | 0.1901 |
| T500k_1 | 6318 | 48.55 + 38.39 + 1.02 = 87.97 | 208.84 | 18.04 + 12.38 + 0.99 = 31.41 | 13.51 | 18.72 | 0.3571 | 0.1504 |
| T500k_2 | 6889 | 46.17 + 39.10 + 1.18 = 86.44 | 199.43 | 23.77 + 16.48 + 1.22 = 41.46 | 17.00 | 24.14 | 0.4796 | 0.2079 |

## Per mesh: what the table keeps (reported, never gated; per seed)

| mesh | frustum keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups dropped | holes: groups per pose | table bytes |
|---|---:|---:|---|---|---|---|---|
| T100k_3 | 77.6 % | 8.5 % | 13.0 %, 12.9 %, 12.9 % | 100.0 %, 100.0 %, 100.0 % | 0.489 %, 0.724 %, 0.778 % | 0.57, 0.84, 0.91 | 378428, 378412, 377268 |
| T100k_1 | 48.4 % | 14.3 % | 19.4 %, 19.1 %, 19.2 % | 100.0 %, 100.0 %, 100.0 % | 0.284 %, 0.504 %, 0.661 % | 0.59, 1.05, 1.38 | 618620, 619248, 619748 |
| T100k_2 | 55.9 % | 19.6 % | 26.5 %, 26.5 %, 26.3 % | 100.0 %, 100.0 %, 100.0 % | 0.191 %, 0.227 %, 0.309 % | 0.71, 0.84, 1.15 | 1120424, 1122720, 1120336 |
| T250k_3 | 78.0 % | 26.6 % | 36.2 %, 36.2 %, 36.1 % | 100.0 %, 100.0 %, 100.0 % | 0.187 %, 0.195 %, 0.240 % | 1.58, 1.65, 2.03 | 2385472, 2386940, 2378580 |
| T250k_2 | 66.5 % | 17.1 % | 25.0 %, 25.0 %, 24.9 % | 100.0 %, 100.0 %, 100.0 % | 0.413 %, 0.409 %, 0.514 % | 2.32, 2.30, 2.88 | 1792444, 1792548, 1789136 |
| T250k_1 | 44.6 % | 15.6 % | 20.6 %, 20.6 %, 20.5 % | 100.0 %, 100.0 %, 100.0 % | 0.330 %, 0.463 %, 0.588 % | 1.71, 2.40, 3.05 | 1584748, 1590288, 1586892 |
| T500k_3 | 71.8 % | 20.7 % | 27.8 %, 27.6 %, 27.6 % | 100.0 %, 100.0 %, 100.0 % | 0.261 %, 0.262 %, 0.336 % | 3.41, 3.43, 4.40 | 3579084, 3577684, 3574424 |
| T500k_1 | 60.6 % | 13.2 % | 19.5 %, 19.3 %, 19.4 % | 100.0 %, 100.0 %, 100.0 % | 0.498 %, 0.505 %, 0.639 % | 4.16, 4.22, 5.34 | 2709364, 2717300, 2709952 |
| T500k_2 | 51.7 % | 16.5 % | 23.6 %, 23.5 %, 23.4 % | 100.0 %, 100.0 %, 100.0 % | 0.364 %, 0.432 %, 0.513 % | 4.13, 4.91, 5.82 | 3548232, 3554452, 3543172 |

## What this does not say

- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the table covers those shells only. A light elsewhere is a miss and costs what the light frustum costs.
- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow would be missing there. Read the holes columns beside any PASS.
- The box tree is a median split of the group boxes, built once per mesh; an engine's tuned hierarchy would make the tree baseline cheaper, and the table would have to beat that.
- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every frame would pay more for the lookup than measured.
- The pass is timed alone: one light, the same buffer bound, no other GL state between passes.
- Quick runs time one real tier mesh (T100k_1, idea 109's full run), 32 held-out poses, one seed and 12 timed rounds, and are never a verdict.

## Unearned check

- none: the one-cell table is slower than the pose table in every tier
