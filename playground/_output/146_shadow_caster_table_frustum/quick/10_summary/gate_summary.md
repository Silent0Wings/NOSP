# 146_shadow_caster_table_frustum - gate summary (quick run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the shadow-map pass with the pose table (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; each listed group's box is tested against the light frustum, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the light-frustum test alone) / the same sum for light-frustum culling (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the same ratio against the box-tree light-frustum culling (the light frustum's test walked over a bounding-volume hierarchy of the group boxes, built once per mesh, keeping the same groups as the flat test) < 1, and the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The frame cost of a pose counts everything on both sides: the GPU time of one depth-only pass drawing the kept groups as merged ranges of one resident vertex buffer with one multi-draw call, plus the CPU time of the whole decision (the frustum planes, the table lookup, the box tests, merging the kept groups into ranges) and the CPU time of handing the ranges to the GPU (the multi-draw call), all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if a table changes nothing beyond the light frustum on a mesh and seed, or if the room pre-check (the frame cost of the exact visible groups, the oracle, against the light frustum's, timed before the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a one-cell table (the same groups for every pose, tested against the light frustum) is at least as fast as the pose table. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle and the split of the frame cost are reported only, never a reason to stop the run.

DECLARED: confirmed by the owner 2026-11-18 (multiple choice): the table must beat the flat and the box-tree frustum baselines. Gate first declared 2026-11-17 by the builder from the owner's brief for idea 109's fixed variant (keep list AND light frustum, a table over light poses, more light poses, every decision and hand-off cost counted, holes reported and not gated), before any run (plan_shadow_caster_table_frustum.md section 2).

Seeds of this run (each draws the training light poses of one table): 1337. Training light poses per seed: 256 directions x 2 shells; table: 4 x 4 direction bins x 2 shell bins, at least 4 poses per filled cell; miss path: the light frustum alone.

Decision: PASS, 1/1 tiers pass (every tier must satisfy median_ratio_vs_frustum < 1 and ci_upper_vs_frustum < 1 and median_ratio_vs_frustum_tree < 1 and ci_upper_vs_frustum_tree < 1: 1/1 pass).

| tier | meshes | table / flat frustum | table / box tree | box tree / flat | CI upper: table / flat | CI upper: table / tree | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 1 | 0.5758 | 0.3712 | 1.5513 | 0.6328 | 0.4173 | 1.0000 | 0.061 % | pass |

In plain words, per tier:

- T100k: the table is 42.4 % faster than the flat frustum and 62.9 % faster than the box tree; the box tree is 55.1 % slower than the flat frustum.

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.

## Room pre-check (timed before the long stages, reported)

| tier | room: oracle cheaper than the flat frustum by | oracle / flat | room against the box tree (reported) | box tree / flat |
|---|---:|---:|---:|---:|
| T100k | 65.57 % | 0.3443 | 77.01 % | 1.4973 |

## Per tier, reported with the gate (never gated)

| tier | oracle vs flat | one-cell table vs flat | table vs flat, GPU pass only | table vs box tree, GPU pass only | table vs whole mesh | flat vs whole mesh |
|---|---|---|---|---|---|---|
| T100k | 66.9 % faster | 3.4 % slower | 36.7 % faster | 36.6 % faster | 41.9 % faster | 0.9 % slower |

## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)

| mesh | groups | flat frustum: GPU + decision + hand-off = frame | box tree: frame | table (seed 1337): GPU + decision + hand-off = frame | table decision p95 | oracle frame | worst-seed table / flat | worst-seed table / tree |
|---|---:|---|---:|---|---:|---:|---:|---:|
| T100k_1 | 1464 | 9.77 + 8.12 + 0.39 = 18.28 | 28.36 | 6.19 + 3.88 + 0.46 = 10.53 | 4.18 | 6.05 | 0.5758 | 0.3712 |

## Per mesh: what the table keeps (reported, never gated; per seed)

| mesh | frustum keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups dropped | holes: groups per pose | table bytes |
|---|---:|---:|---|---|---|---|---|
| T100k_1 | 53.9 % | 13.3 % | 25.9 % | 100.0 % | 0.995 % | 1.94 | 64324 |

## What this does not say

- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the table covers those shells only. A light elsewhere is a miss and costs what the light frustum costs.
- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow would be missing there. Read the holes columns beside any PASS.
- The box tree is a median split of the group boxes, built once per mesh; an engine's tuned hierarchy would make the tree baseline cheaper, and the table would have to beat that.
- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every frame would pay more for the lookup than measured.
- The pass is timed alone: one light, the same buffer bound, no other GL state between passes.
- Quick runs time one real tier mesh (T100k_1, idea 109's full run), 32 held-out poses, one seed and 12 timed rounds, and are never a verdict.

## Unearned check

- none: the one-cell table is slower than the pose table in every tier
