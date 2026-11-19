# 162_shadow_caster_table_tuned_baseline - gate summary (full run)

gate: for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the table arm (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; the listed groups' boxes are tested against the light frustum with the tuned test, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the tuned test over every group) is below the same sum for the tuned flat light-frustum culling (the same tuned test over every group's box at the pose) AND below the same sum for the plain whole-mesh draw, with the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, below 1. Every cost of a pose is inside the timed number on both sides: the GPU time of one depth-only pass with one multi-draw call, plus the CPU time of the whole decision and the CPU time of the hand-off, all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the tuned flat arm drawn twice, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle, idea 146's scalar flat loop and its box tree, and the split of the frame cost are reported only, never a reason to stop the run.

DECLARED under the owner's standard-gate authorisation (PLAYGROUND_RULES sections 16 and 17, owner_decisions items 138 and 140): the table must beat the tuned flat frustum AND the whole-mesh draw, per tier. The tuned loop has no data-dependent setting; it is frozen before any verdict run and tuned on no held-out pose. Declared before any run (plan_shadow_caster_table_tuned_baseline.md).

Seeds of this run (each draws the training light poses of one table): 4242, 9001, 31337. Training light poses per seed: 4096 directions x 2 shells; table: 16 x 16 direction bins x 2 shell bins, at least 4 poses per filled cell; miss path: the tuned light-frustum test alone.

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_frustum_tuned < 1 and ci_upper_vs_frustum_tuned < 1 and median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

| tier | meshes | table / tuned flat | table / whole mesh | CI upper: table / tuned flat | CI upper: table / whole mesh | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.6726 | 0.5419 | 0.7066 | 0.5681 | 0.9994 | 0.040 % | pass |
| T250k | 3 | 0.6132 | 0.4936 | 0.6414 | 0.5235 | 0.9996 | 0.025 % | pass |
| T500k | 3 | 0.5368 | 0.4167 | 0.5536 | 0.4387 | 1.0000 | 0.016 % | pass |

In plain words, per tier:

- T100k: the table is 32.7 % faster than the tuned flat frustum and 45.8 % faster than the whole-mesh draw.
- T250k: the table is 38.7 % faster than the tuned flat frustum and 50.6 % faster than the whole-mesh draw.
- T500k: the table is 46.3 % faster than the tuned flat frustum and 58.3 % faster than the whole-mesh draw.

CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Order seed 20261309, 64 frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.

## Room pre-check (timed before the long stages, reported)

| tier | room: oracle cheaper than the tuned flat frustum by | oracle / tuned flat | idea 146's scalar flat / tuned flat (reported) |
|---|---:|---:|---:|
| T100k | 47.96 % | 0.5204 | 1.3714 |
| T250k | 54.29 % | 0.4571 | 1.3576 |
| T500k | 60.56 % | 0.3944 | 1.3667 |

## Per tier, reported with the gate (never gated)

| tier | oracle vs tuned flat | tuned flat vs whole mesh | idea 146 scalar flat vs tuned flat | idea 146 box tree vs tuned flat | table vs idea 146 scalar flat | table vs tuned flat, GPU pass only | table vs whole mesh, GPU pass only |
|---|---|---|---|---|---|---|---|
| T100k | 48.1 % faster | 21.7 % faster | 38.8 % slower | 129.5 % slower | 53.9 % faster | 36.4 % faster | 61.1 % faster |
| T250k | 54.3 % faster | 14.4 % faster | 37.4 % slower | 141.1 % slower | 57.1 % faster | 44.0 % faster | 65.1 % faster |
| T500k | 60.4 % faster | 20.7 % faster | 40.4 % slower | 225.5 % slower | 60.9 % faster | 53.4 % faster | 72.3 % faster |

## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)

| mesh | groups | tuned flat: GPU + decision + hand-off = frame | whole mesh: frame | table (seed 4242): GPU + decision + hand-off = frame | table decision p95 | oracle frame | worst-seed table / tuned | worst-seed table / whole mesh |
|---|---:|---|---:|---|---:|---:|---:|---:|
| T100k_3 | 1372 | 13.25 + 2.78 + 0.38 = 16.40 | 15.97 | 7.43 + 1.08 + 0.37 = 8.87 | 1.13 | 7.83 | 0.5408 | 0.5555 |
| T100k_1 | 1464 | 8.85 + 2.53 + 0.41 = 11.80 | 17.58 | 5.63 + 1.81 + 0.39 = 7.84 | 1.91 | 6.71 | 0.6726 | 0.4512 |
| T100k_2 | 1902 | 14.53 + 3.81 + 0.50 = 18.84 | 24.07 | 9.29 + 3.14 + 0.47 = 12.90 | 3.28 | 9.78 | 0.6923 | 0.5419 |
| T250k_3 | 3177 | 33.95 + 7.28 + 0.53 = 41.75 | 41.08 | 19.02 + 6.87 + 0.68 = 26.56 | 7.10 | 19.08 | 0.6395 | 0.6499 |
| T250k_2 | 3284 | 27.56 + 7.06 + 0.62 = 35.24 | 41.19 | 14.30 + 5.15 + 0.70 = 20.15 | 5.40 | 15.52 | 0.5770 | 0.4936 |
| T250k_1 | 3315 | 19.21 + 6.21 + 0.68 = 26.09 | 41.34 | 10.96 + 4.46 + 0.58 = 16.00 | 4.70 | 12.87 | 0.6132 | 0.3870 |
| T500k_3 | 6308 | 58.55 + 14.02 + 0.88 = 73.45 | 79.82 | 27.29 + 10.98 + 1.15 = 39.43 | 11.49 | 29.11 | 0.5368 | 0.4940 |
| T500k_1 | 6318 | 48.98 + 13.06 + 0.98 = 63.02 | 79.47 | 18.19 + 8.00 + 0.98 = 27.17 | 8.40 | 20.46 | 0.4311 | 0.3419 |
| T500k_2 | 6889 | 46.87 + 13.45 + 1.16 = 61.47 | 87.22 | 24.10 + 11.03 + 1.22 = 36.35 | 11.61 | 26.20 | 0.5913 | 0.4167 |

## Per mesh: what the table keeps (reported, never gated; per seed)

| mesh | tuned flat keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups dropped | holes: groups per pose | table bytes |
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

- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the table covers those shells only. A light elsewhere is a miss and costs what the tuned light frustum costs.
- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow would be missing there. Read the holes columns beside any PASS.
- The tuned flat test has no data-dependent setting: it was written once, checked against its scalar twin, and not tuned on any held-out pose.
- The training labels were read from idea 146's full run (pinned, read only); the held-out labels were re-made by this tool and agree with idea 109's.
- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every frame would pay more for the lookup than measured.
- Quick runs time one real tier mesh (T100k_1, idea 109's full run), 32 held-out poses, one seed and 12 timed rounds, and are never a verdict.
